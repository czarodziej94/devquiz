from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import CurrentUser
from app.ratelimit import limit
from app.schemas.reports import ReportIn, ReportOut
from app.services import reports

router = APIRouter(prefix="/api/questions", tags=["questions"])

Db = Annotated[AsyncSession, Depends(get_session)]


@router.post(
    "/{question_id}/report",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit("report"))],
)
async def report_question(
    question_id: UUID, body: ReportIn, user: CurrentUser, session: Db
) -> ReportOut:
    try:
        report = await reports.create_report(
            session, user.id, question_id, body.reason, body.comment
        )
    except reports.QuestionNotReportable:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="QuestionNotFound") from None
    except reports.ReportAlreadyOpen:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="ReportAlreadyOpen") from None
    return ReportOut(id=report.id, status=report.status)
