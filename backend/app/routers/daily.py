from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import Clock
from app.ratelimit import limit
from app.schemas.daily import DailyAnswerIn, DailyAnswerOut, DailyQuestionOut
from app.services import daily

router = APIRouter(prefix="/api/daily-question", tags=["daily"])

Db = Annotated[AsyncSession, Depends(get_session)]


@router.get("", dependencies=[Depends(limit("daily"))])
async def get_daily_question(session: Db, clock: Clock) -> DailyQuestionOut:
    try:
        q = await daily.pick(session, clock())
    except daily.NoDailyQuestion:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="NoDailyQuestion") from None
    return DailyQuestionOut(
        date=q.day,
        question_id=q.question_id,
        category_name=q.category_name,
        difficulty=q.difficulty,
        body_md=q.body_md,
        options=q.options,
    )


@router.post("/answer", dependencies=[Depends(limit("daily"))])
async def answer_daily_question(body: DailyAnswerIn, session: Db, clock: Clock) -> DailyAnswerOut:
    """Checked by the server, like every answer. No points, no state: anyone may try again."""
    try:
        result = await daily.check(session, clock(), body.question_id, body.chosen_index)
    except daily.NoDailyQuestion:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="NoDailyQuestion") from None
    except daily.DailyQuestionExpired:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="DailyQuestionExpired") from None
    return DailyAnswerOut(
        is_correct=result.is_correct,
        correct_index=result.correct_index,
        explanation_md=result.explanation_md,
    )
