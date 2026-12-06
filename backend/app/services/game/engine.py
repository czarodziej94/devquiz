"""Authoritative game engine: all I/O and transactions live here, decisions live in the rules.

Concurrency: every operation locks the game session row (``SELECT ... FOR UPDATE``), so two
parallel requests on one game are serialized. Together with the unique (session_id, position)
constraint this makes serving a question and answering it idempotent.
"""

import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, GameAnswer, GameSession, Question, QuestionTranslation, Track
from app.models.enums import GameMode, SessionStatus
from app.services.game import options as opts
from app.services.game.errors import (
    CategoryNotFound,
    GameFinished,
    GameNotFound,
    InvalidPosition,
)
from app.services.game.pool import QuestionPool
from app.services.game.registry import get_rules
from app.services.game.rules import AnsweredTurn, GameRules, PickContext, Turn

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


@dataclass(frozen=True)
class ServedQuestion:
    """What the client may see before answering. No correct index, no explanation."""

    position: int
    total_questions: int
    body_md: str
    options: list[str]


@dataclass(frozen=True)
class AnswerResult:
    position: int
    is_correct: bool
    chosen_index: int  # displayed index, as the client sent it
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

    async def start(
        self,
        mode: GameMode,
        track_slug: str,
        category_slug: str,
        owner: Owner,
    ) -> GameState:
        rules = self._rules(mode)
        category = await self._session.scalar(
            select(Category)
            .join(Track, Track.id == Category.track_id)
            .where(Track.slug == track_slug, Category.slug == category_slug)
        )
        if category is None:
            raise CategoryNotFound(f"{track_slug}/{category_slug}")
        await rules.validate_start(self._pool, category.id)

        game = GameSession(
            mode=mode,
            category_id=category.id,
            user_id=owner.user_id,
            owner_token_hash=None if owner.user_id else owner.token_hash,
            status=SessionStatus.ACTIVE,
            score=0,
            lifelines_used={},
        )
        self._session.add(game)
        await self._session.flush()
        state = await self._state(game, rules)
        await self._session.commit()
        return state

    async def get_state(self, game_id: UUID, owner: Owner) -> GameState:
        game = await self._load_game(game_id, owner)
        return await self._state(game, self._rules(game.mode))

    async def current_question(self, game_id: UUID, owner: Owner) -> ServedQuestion:
        """Serve the pending question; repeated calls return the same question and order."""
        game = await self._load_game(game_id, owner, lock=True)
        rules = self._rules(game.mode)
        if game.status != SessionStatus.ACTIVE:
            raise GameFinished()

        answers = list(
            await self._session.scalars(
                select(GameAnswer)
                .where(GameAnswer.session_id == game.id)
                .order_by(GameAnswer.position)
            )
        )
        pending = next((a for a in answers if a.answered_at is None), None)
        if pending is None:
            position = len(answers) + 1
            question_id = await rules.pick_question(
                PickContext(
                    position=position,
                    category_id=game.category_id,
                    used_ids=frozenset(a.question_id for a in answers),
                    user_id=game.user_id,
                    pool=self._pool,
                    now=self._clock(),
                )
            )
            pending = GameAnswer(
                session_id=game.id,
                position=position,
                question_id=question_id,
                option_order=opts.shuffled_order(self._rng),
                served_at=self._clock(),
            )
            self._session.add(pending)
            await self._session.flush()
            await self._session.commit()

        translation = await self._translation(pending.question_id)
        return ServedQuestion(
            position=pending.position,
            total_questions=rules.total_questions,
            body_md=translation.body_md,
            options=opts.arrange(translation.options, pending.option_order),
        )

    async def answer(
        self,
        game_id: UUID,
        owner: Owner,
        position: int,
        displayed_index: int,
    ) -> AnswerResult:
        """Record the answer. Answering an already answered position returns the first result."""
        game = await self._load_game(game_id, owner, lock=True)
        rules = self._rules(game.mode)

        turn_row = await self._session.scalar(
            select(GameAnswer).where(
                GameAnswer.session_id == game.id, GameAnswer.position == position
            )
        )
        if turn_row is None:
            raise InvalidPosition(position)
        question = await self._session.get_one(Question, turn_row.question_id)

        if turn_row.answered_at is None:
            now = self._clock()
            canonical = opts.to_canonical(turn_row.option_order, displayed_index)
            verdict = rules.judge(
                Turn(
                    position=turn_row.position,
                    difficulty=question.difficulty,
                    time_limit_s=question.time_limit_s,
                    served_at=turn_row.served_at,
                    correct_index=question.correct_index,
                ),
                canonical,
                now,
            )
            turn_row.answered_at = now
            turn_row.chosen_index = canonical
            turn_row.is_correct = verdict.is_correct
            await self._session.flush()

            outcome = rules.evaluate(await self._history(game.id))
            game.status = outcome.status
            game.score = outcome.score
            if outcome.status == SessionStatus.FINISHED:
                game.finished_at = now
            await self._session.flush()

        assert turn_row.chosen_index is not None and turn_row.is_correct is not None
        translation = await self._translation(turn_row.question_id)
        result = AnswerResult(
            position=turn_row.position,
            is_correct=turn_row.is_correct,
            chosen_index=opts.to_displayed(turn_row.option_order, turn_row.chosen_index),
            correct_index=opts.to_displayed(turn_row.option_order, question.correct_index),
            explanation_md=translation.explanation_md,
            state=await self._state(game, rules),
        )
        await self._session.commit()
        return result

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
                turn=Turn(
                    position=a.position,
                    difficulty=q.difficulty,
                    time_limit_s=q.time_limit_s,
                    served_at=a.served_at,
                    correct_index=q.correct_index,
                ),
                answered_at=a.answered_at,  # type: ignore[arg-type]
                is_correct=bool(a.is_correct),
            )
            for a, q in rows
        ]

    async def _state(self, game: GameSession, rules: GameRules) -> GameState:
        history = await self._history(game.id)
        return GameState(
            id=game.id,
            mode=GameMode(game.mode),
            status=SessionStatus(game.status),
            total_questions=rules.total_questions,
            answered_count=len(history),
            correct_count=sum(1 for h in history if h.is_correct),
            score=game.score,
        )
