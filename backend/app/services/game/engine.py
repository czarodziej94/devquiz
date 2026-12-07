"""Authoritative game engine: all I/O and transactions live here, decisions live in the rules.

Concurrency: every operation that changes a game locks its session row (``SELECT ... FOR UPDATE``),
so parallel requests on one game are serialized. Together with the unique (session_id, position)
constraint this makes serving a question and answering it idempotent. The one thing a row lock
cannot guard is "start a second ladder": no row exists yet, so a partial unique index does that.

Time: only the server clock (``clock``) is ever used. The client sends no timestamps, so there is
nothing for a manipulated client to forge. Expired ladder questions are settled lazily, on the next
request that touches the game, instead of by a background job.
"""

import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Category,
    GameAnswer,
    GameSession,
    Question,
    QuestionTranslation,
    Track,
    User,
)
from app.models.enums import GameMode, Lifeline, SessionStatus
from app.services import entitlements, leitner
from app.services.game import ladder
from app.services.game import options as opts
from app.services.game.errors import (
    ActiveLadderExists,
    CategoryNotFound,
    GameFinished,
    GameNotFound,
    InvalidPosition,
    LifelineAlreadyUsed,
    LifelineNotAvailable,
    LoginRequired,
    NicknameRequired,
    NothingToReview,
)
from app.services.game.ladder import LadderRules
from app.services.game.pool import QuestionPool
from app.services.game.registry import get_rules
from app.services.game.review import ReviewRules
from app.services.game.rules import AnsweredTurn, GameRules, Outcome, PickContext, Turn

DEFAULT_LOCALE = "pl"


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Owner:
    """Who a game belongs to: a logged-in user, or an anonymous browser (hashed cookie token)."""

    user_id: UUID | None = None
    token_hash: str | None = None


@dataclass(frozen=True)
class GameState:
    id: UUID
    mode: GameMode
    status: SessionStatus
    total_questions: int
    answered_count: int
    correct_count: int
    score: int
    lifelines_available: tuple[Lifeline, ...] = ()


@dataclass(frozen=True)
class ServedQuestion:
    """What the client may see before answering. No correct index, no explanation."""

    position: int
    # Lets the client report this question (POST /questions/{id}/report). Says nothing about
    # which option is correct.
    question_id: UUID
    total_questions: int
    difficulty: int
    body_md: str
    options: list[str]
    # Ladder only: the nominal limit and what is left of it (the 2 s network tolerance is hidden).
    time_limit_s: int | None = None
    seconds_left: float | None = None
    # Displayed indices removed by a 50/50 on this very question.
    hidden_options: tuple[int, ...] = ()


@dataclass(frozen=True)
class AnswerResult:
    position: int
    is_correct: bool
    chosen_index: int | None  # displayed index as the client sent it; None after a timeout
    correct_index: int  # displayed index
    explanation_md: str
    state: GameState


class GameEngine:
    def __init__(
        self,
        session: AsyncSession,
        *,
        clock: Callable[[], datetime] = utcnow,
        rng: random.Random | None = None,
        registry: dict[GameMode, GameRules] | None = None,
        locale: str = DEFAULT_LOCALE,
    ) -> None:
        self._session = session
        self._clock = clock
        self._rng = rng or random.Random()
        self._registry = registry
        self._locale = locale
        self._pool = QuestionPool(session, locale)

    def _rules(self, mode: GameMode | str) -> GameRules:
        return get_rules(GameMode(mode), self._registry)

    def _rules_for(self, game: GameSession) -> GameRules:
        """Rules for an existing game. Review is sized per game, so it is built from the row."""
        if game.mode == GameMode.REVIEW:
            assert game.total_questions is not None
            return ReviewRules(game.total_questions)
        return self._rules(game.mode)

    # ------------------------------------------------------------------ starting and reading

    async def start(
        self,
        mode: GameMode,
        track_slug: str | None,
        category_slug: str | None,
        owner: Owner,
    ) -> GameState:
        """Start a game. ``category_slug=None`` means mixed categories (ladder only)."""
        if mode == GameMode.REVIEW:
            return await self._start_review(owner)
        rules = self._rules(mode)
        if isinstance(rules, LadderRules):
            await self._require_ladder_player(owner)
            assert owner.user_id is not None
            await self._reject_or_settle_active_ladder(owner.user_id, rules)

        category_id: UUID | None = None
        if category_slug is not None:
            category = await self._session.scalar(
                select(Category)
                .join(Track, Track.id == Category.track_id)
                .where(Track.slug == track_slug, Category.slug == category_slug)
            )
            if category is None:
                raise CategoryNotFound(f"{track_slug}/{category_slug}")
            await entitlements.require_category_access(self._session, owner.user_id, category)
            category_id = category.id
        await rules.validate_start(self._pool.for_user(owner.user_id), category_id)

        game = GameSession(
            mode=mode,
            category_id=category_id,
            user_id=owner.user_id,
            owner_token_hash=None if owner.user_id else owner.token_hash,
            status=SessionStatus.ACTIVE,
            score=0,
            lifelines_used={},
        )
        try:
            # A savepoint keeps the session usable if the unique index rejects a racing start.
            async with self._session.begin_nested():
                self._session.add(game)
                await self._session.flush()
        except IntegrityError:
            existing = await self._active_ladder(owner.user_id) if owner.user_id else None
            if existing is None:
                raise
            raise ActiveLadderExists(existing.id) from None
        state = await self._state(game, rules)
        await self._session.commit()
        return state

    async def _start_review(self, owner: Owner) -> GameState:
        """Review the questions that are due for this user (needs an account: state is per user)."""
        if owner.user_id is None:
            raise LoginRequired()
        size = await ReviewRules.plan_size(
            self._pool.for_user(owner.user_id), owner.user_id, self._clock()
        )
        if size == 0:
            raise NothingToReview()
        game = GameSession(
            mode=GameMode.REVIEW,
            category_id=None,
            user_id=owner.user_id,
            owner_token_hash=None,
            status=SessionStatus.ACTIVE,
            score=0,
            total_questions=size,
            lifelines_used={},
        )
        self._session.add(game)
        await self._session.flush()
        state = await self._state(game, ReviewRules(size))
        await self._session.commit()
        return state

    async def get_state(self, game_id: UUID, owner: Owner) -> GameState:
        game = await self._load_game(game_id, owner)
        rules = self._rules_for(game)
        if isinstance(rules, LadderRules) and game.status == SessionStatus.ACTIVE:
            # Lazy settlement: a game whose question ran out of time ends here, not in a cron job.
            game = await self._load_game(game_id, owner, lock=True)
            await self._settle_if_expired(game, rules)
            state = await self._state(game, rules)
            await self._session.commit()
            return state
        return await self._state(game, rules)

    async def current_question(self, game_id: UUID, owner: Owner) -> ServedQuestion:
        """Serve the pending question; repeated calls return the same question and order.

        The clock of a ladder question starts here (``served_at``) and is never restarted by
        asking again.
        """
        game = await self._load_game(game_id, owner, lock=True)
        rules = self._rules_for(game)
        if game.status != SessionStatus.ACTIVE:
            raise GameFinished()
        if isinstance(rules, LadderRules) and await self._settle_if_expired(game, rules):
            await self._session.commit()
            raise GameFinished()

        pending = await self._pending_row(game.id)
        if pending is None:
            answers = await self._answers(game.id)
            now = self._clock()
            position = len(answers) + 1
            question_id = await rules.pick_question(
                PickContext(
                    position=position,
                    category_id=game.category_id,
                    used_ids=self._used_ids(game, answers),
                    user_id=game.user_id,
                    pool=self._pool.for_user(game.user_id),
                    now=now,
                )
            )
            pending = GameAnswer(
                session_id=game.id,
                position=position,
                question_id=question_id,
                option_order=opts.shuffled_order(self._rng),
                served_at=now,
            )
            self._session.add(pending)
            await self._session.flush()
            await self._session.commit()
        return await self._served(game, rules, pending)

    # ------------------------------------------------------------------------------ answering

    async def answer(
        self,
        game_id: UUID,
        owner: Owner,
        position: int,
        displayed_index: int,
    ) -> AnswerResult:
        """Record the answer. Answering an already answered position returns the first result."""
        game = await self._load_game(game_id, owner, lock=True)
        rules = self._rules_for(game)

        turn_row = await self._session.scalar(
            select(GameAnswer).where(
                GameAnswer.session_id == game.id, GameAnswer.position == position
            )
        )
        if turn_row is None:
            raise InvalidPosition(position)
        question = await self._session.get_one(Question, turn_row.question_id)

        if turn_row.answered_at is None:
            if game.status != SessionStatus.ACTIVE:
                raise GameFinished()  # e.g. the player resigned while this question was pending
            now = self._clock()
            canonical = opts.to_canonical(turn_row.option_order, displayed_index)
            verdict = rules.judge(self._turn(turn_row, question), canonical, now)
            turn_row.answered_at = now
            turn_row.chosen_index = canonical
            turn_row.is_correct = verdict.is_correct
            await self._session.flush()
            await self._record_review(game, turn_row, now)
            await self._apply_outcome(game, rules.evaluate(await self._history(game.id)), now)

        assert turn_row.is_correct is not None
        translation = await self._translation(turn_row.question_id)
        result = AnswerResult(
            position=turn_row.position,
            is_correct=turn_row.is_correct,
            chosen_index=(
                None
                if turn_row.chosen_index is None
                else opts.to_displayed(turn_row.option_order, turn_row.chosen_index)
            ),
            correct_index=opts.to_displayed(turn_row.option_order, question.correct_index),
            explanation_md=translation.explanation_md,
            state=await self._state(game, rules),
        )
        await self._session.commit()
        return result

    # ----------------------------------------------------------- ladder-only: lifelines, resign

    async def use_lifeline(
        self, game_id: UUID, owner: Owner, lifeline: Lifeline, position: int
    ) -> ServedQuestion:
        """Use 50/50 or swap on the pending question. Each works once per game.

        Idempotent per position: repeating the same call returns the same result, while using
        the same lifeline on another position is rejected. The state is kept in
        ``game_sessions.lifelines_used`` so a page refresh cannot re-roll the 50/50.
        """
        game = await self._load_game(game_id, owner, lock=True)
        rules = self._rules_for(game)
        if not isinstance(rules, LadderRules):
            raise LifelineNotAvailable()
        if game.status != SessionStatus.ACTIVE:
            raise GameFinished()
        if await self._settle_if_expired(game, rules):
            await self._session.commit()
            raise GameFinished()

        pending = await self._pending_row(game.id)
        if pending is None or pending.position != position:
            raise InvalidPosition(position)

        used = dict(game.lifelines_used or {})
        record = used.get(lifeline.value)
        if record is not None:
            if record["position"] != position:
                raise LifelineAlreadyUsed(lifeline.value)
            return await self._served(game, rules, pending)  # a retry: same result

        now = self._clock()
        if lifeline == Lifeline.FIFTY_FIFTY:
            question = await self._session.get_one(Question, pending.question_id)
            correct_displayed = opts.to_displayed(pending.option_order, question.correct_index)
            wrong = [i for i in range(4) if i != correct_displayed]
            used[lifeline.value] = {
                "position": position,
                "question_id": str(pending.question_id),
                "hidden": sorted(self._rng.sample(wrong, 2)),
            }
        else:
            answers = await self._answers(game.id)
            new_id = await rules.pick_question(
                PickContext(
                    position=position,
                    category_id=game.category_id,
                    # Includes the pending question itself, so it cannot come back.
                    used_ids=self._used_ids(game, answers),
                    user_id=game.user_id,
                    pool=self._pool.for_user(game.user_id),
                    now=now,
                )
            )
            used[lifeline.value] = {
                "position": position,
                "discarded_question_id": str(pending.question_id),
            }
            # Same position, new question and a fresh clock (the swap is once per game anyway).
            pending.question_id = new_id
            pending.option_order = opts.shuffled_order(self._rng)
            pending.served_at = now
        game.lifelines_used = used  # a new dict, so SQLAlchemy sees the JSONB change
        await self._session.flush()
        served = await self._served(game, rules, pending)
        await self._session.commit()
        return served

    async def resign(self, game_id: UUID, owner: Owner) -> GameState:
        """End the ladder and keep everything earned so far.

        If the pending question has already run out of time, the game is settled as a timeout
        instead: resigning after the deadline must not be a way to look at a question for free.
        """
        game = await self._load_game(game_id, owner, lock=True)
        rules = self._rules_for(game)
        if not isinstance(rules, LadderRules):
            raise LifelineNotAvailable()
        if game.status != SessionStatus.ACTIVE:
            raise GameFinished()
        if not await self._settle_if_expired(game, rules):
            score = rules.resign_score(await self._history(game.id))
            await self._apply_outcome(game, Outcome(SessionStatus.FINISHED, score), self._clock())
        state = await self._state(game, rules)
        await self._session.commit()
        return state

    # ---------------------------------------------------------------------------------- helpers

    async def _require_ladder_player(self, owner: Owner) -> None:
        if owner.user_id is None:
            raise LoginRequired()
        user = await self._session.get(User, owner.user_id)
        if user is None or user.deleted_at is not None or not user.display_name:
            raise NicknameRequired()

    async def _active_ladder(self, user_id: UUID, *, lock: bool = False) -> GameSession | None:
        stmt = select(GameSession).where(
            GameSession.user_id == user_id,
            GameSession.mode == GameMode.LADDER,
            GameSession.status == SessionStatus.ACTIVE,
        )
        if lock:
            stmt = stmt.with_for_update()
        return await self._session.scalar(stmt)

    async def _reject_or_settle_active_ladder(self, user_id: UUID, rules: LadderRules) -> None:
        """An abandoned game (tab closed on a question) must not block the player forever."""
        active = await self._active_ladder(user_id, lock=True)
        if active is None:
            return
        if not await self._settle_if_expired(active, rules):
            raise ActiveLadderExists(active.id)

    async def _settle_if_expired(self, game: GameSession, rules: LadderRules) -> bool:
        """Finish the game as a timeout if the pending question is past its deadline.

        The caller holds the row lock and commits. Returns True if the game was settled.
        """
        if game.status != SessionStatus.ACTIVE:
            return False
        pending = await self._pending_row(game.id)
        if pending is None:
            return False
        question = await self._session.get_one(Question, pending.question_id)
        now = self._clock()
        if now <= ladder.deadline(self._turn(pending, question)):
            return False
        pending.answered_at = now
        pending.chosen_index = None
        pending.is_correct = False
        await self._session.flush()
        await self._record_review(game, pending, now)
        await self._apply_outcome(game, rules.evaluate(await self._history(game.id)), now)
        return True

    async def _record_review(self, game: GameSession, turn: GameAnswer, now: datetime) -> None:
        """Feed the answer into the Leitner state. Anonymous players have no state to keep."""
        if game.user_id is not None and turn.is_correct is not None:
            await leitner.record_answer(
                self._session, game.user_id, turn.question_id, turn.is_correct, now
            )

    async def _apply_outcome(self, game: GameSession, outcome: Outcome, now: datetime) -> None:
        """Store status and score; on the transition to finished, credit permanent points.

        Callers hold the row lock and call this only while the game is active, so the credit
        happens exactly once per game.
        """
        game.status = outcome.status
        game.score = outcome.score
        if outcome.status != SessionStatus.FINISHED:
            return
        game.finished_at = now
        if game.mode == GameMode.LADDER and game.user_id is not None and outcome.score > 0:
            await self._session.execute(
                update(User)
                .where(User.id == game.user_id)
                .values(permanent_points=User.permanent_points + outcome.score)
            )
            await entitlements.sync_points_entitlements(self._session, game.user_id)
        await self._session.flush()

    async def _served(
        self, game: GameSession, rules: GameRules, pending: GameAnswer
    ) -> ServedQuestion:
        question = await self._session.get_one(Question, pending.question_id)
        translation = await self._translation(pending.question_id)
        time_limit: int | None = None
        seconds_left: float | None = None
        hidden: tuple[int, ...] = ()
        if isinstance(rules, LadderRules):
            time_limit = question.time_limit_s
            remaining = pending.served_at.timestamp() + time_limit - self._clock().timestamp()
            seconds_left = max(0.0, remaining)
            record = (game.lifelines_used or {}).get(Lifeline.FIFTY_FIFTY.value)
            if record and record["question_id"] == str(pending.question_id):
                hidden = tuple(record["hidden"])
        return ServedQuestion(
            position=pending.position,
            question_id=pending.question_id,
            total_questions=rules.total_questions,
            difficulty=question.difficulty,
            body_md=translation.body_md,
            options=opts.arrange(translation.options, pending.option_order),
            time_limit_s=time_limit,
            seconds_left=seconds_left,
            hidden_options=hidden,
        )

    @staticmethod
    def _turn(row: GameAnswer, question: Question) -> Turn:
        return Turn(
            position=row.position,
            difficulty=question.difficulty,
            time_limit_s=question.time_limit_s,
            served_at=row.served_at,
            correct_index=question.correct_index,
        )

    async def _answers(self, game_id: UUID) -> list[GameAnswer]:
        return list(
            await self._session.scalars(
                select(GameAnswer)
                .where(GameAnswer.session_id == game_id)
                .order_by(GameAnswer.position)
            )
        )

    @staticmethod
    def _used_ids(game: GameSession, answers: list[GameAnswer]) -> frozenset[UUID]:
        """Questions this game must not serve again, including the one swapped out.

        A swap overwrites the pending row in place, so the discarded question is no longer in
        ``game_answers`` and has to be remembered from ``lifelines_used``.
        """
        used = {a.question_id for a in answers}
        swap = (game.lifelines_used or {}).get(Lifeline.SWAP.value)
        if swap:
            used.add(UUID(swap["discarded_question_id"]))
        return frozenset(used)

    async def _pending_row(self, game_id: UUID) -> GameAnswer | None:
        return await self._session.scalar(
            select(GameAnswer)
            .where(GameAnswer.session_id == game_id, GameAnswer.answered_at.is_(None))
            .order_by(GameAnswer.position)
            .limit(1)
        )

    async def _load_game(self, game_id: UUID, owner: Owner, *, lock: bool = False) -> GameSession:
        if owner.user_id is not None:
            owned = GameSession.user_id == owner.user_id
        elif owner.token_hash is not None:
            owned = GameSession.owner_token_hash == owner.token_hash
        else:
            raise GameNotFound(game_id)
        stmt = select(GameSession).where(GameSession.id == game_id, owned)
        if lock:
            stmt = stmt.with_for_update()
        game = await self._session.scalar(stmt)
        if game is None:
            raise GameNotFound(game_id)
        return game

    async def _translation(self, question_id: UUID) -> QuestionTranslation:
        return await self._session.scalar(
            select(QuestionTranslation).where(
                QuestionTranslation.question_id == question_id,
                QuestionTranslation.locale == self._locale,
            )
        )  # type: ignore[return-value]

    async def _history(self, game_id: UUID) -> list[AnsweredTurn]:
        rows = await self._session.execute(
            select(GameAnswer, Question)
            .join(Question, Question.id == GameAnswer.question_id)
            .where(GameAnswer.session_id == game_id, GameAnswer.answered_at.is_not(None))
            .order_by(GameAnswer.position)
        )
        return [
            AnsweredTurn(
                turn=self._turn(a, q),
                answered_at=a.answered_at,  # type: ignore[arg-type]
                is_correct=bool(a.is_correct),
            )
            for a, q in rows
        ]

    async def _state(self, game: GameSession, rules: GameRules) -> GameState:
        history = await self._history(game.id)
        available: tuple[Lifeline, ...] = ()
        if isinstance(rules, LadderRules) and game.status == SessionStatus.ACTIVE:
            used = game.lifelines_used or {}
            available = tuple(lf for lf in Lifeline if lf.value not in used)
        return GameState(
            id=game.id,
            mode=GameMode(game.mode),
            status=SessionStatus(game.status),
            total_questions=rules.total_questions,
            answered_count=len(history),
            correct_count=sum(1 for h in history if h.is_correct),
            score=game.score,
            lifelines_available=available,
        )
