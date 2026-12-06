from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import OptionalUser
from app.models.enums import GameMode
from app.schemas.game import AnswerIn, AnswerOut, GameCreate, GameStateOut, QuestionOut
from app.services import anon_session
from app.services.game.engine import GameEngine, GameState, Owner
from app.services.game.errors import GameNotFound

router = APIRouter(prefix="/api/games", tags=["games"])


def get_engine(session: Annotated[AsyncSession, Depends(get_session)]) -> GameEngine:
    return GameEngine(session)


Engine = Annotated[GameEngine, Depends(get_engine)]


def get_owner(request: Request, user: OptionalUser) -> Owner:
    """A logged-in user owns games by id; otherwise by the anonymous token (none = not found)."""
    if user is not None:
        return Owner(user_id=user.id)
    token = anon_session.token_from_request(request)
    if token is None:
        raise GameNotFound("missing owner token")
    return Owner(token_hash=anon_session.hash_token(token))


OwnerDep = Annotated[Owner, Depends(get_owner)]


def state_out(state: GameState) -> GameStateOut:
    return GameStateOut(
        id=state.id,
        mode=state.mode,
        status=state.status,
        total_questions=state.total_questions,
        answered_count=state.answered_count,
        correct_count=state.correct_count,
        score=state.score if state.mode == GameMode.LADDER else None,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_game(
    body: GameCreate, request: Request, response: Response, engine: Engine, user: OptionalUser
) -> GameStateOut:
    if user is not None:
        owner = Owner(user_id=user.id)
    else:
        token = anon_session.token_from_request(request) or anon_session.new_token()
        owner = Owner(token_hash=anon_session.hash_token(token))
        anon_session.set_token_cookie(response, token)
    state = await engine.start(body.mode, body.track_slug, body.category_slug, owner)
    return state_out(state)


@router.get("/{game_id}")
async def get_game(game_id: UUID, owner: OwnerDep, engine: Engine) -> GameStateOut:
    return state_out(await engine.get_state(game_id, owner))


@router.get("/{game_id}/question")
async def get_question(game_id: UUID, owner: OwnerDep, engine: Engine) -> QuestionOut:
    q = await engine.current_question(game_id, owner)
    return QuestionOut(
        position=q.position,
        total_questions=q.total_questions,
        body_md=q.body_md,
        options=q.options,
    )


@router.post("/{game_id}/answer")
async def post_answer(game_id: UUID, body: AnswerIn, owner: OwnerDep, engine: Engine) -> AnswerOut:
    r = await engine.answer(game_id, owner, body.position, body.chosen_index)
    return AnswerOut(
        position=r.position,
        is_correct=r.is_correct,
        chosen_index=r.chosen_index,
        correct_index=r.correct_index,
        explanation_md=r.explanation_md,
        state=state_out(r.state),
    )
