"""Admin API. Every route needs ``is_admin`` (401 without a session, 403 for a plain user);
the dependency sits on the router, so a new route cannot forget it."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import admin_user
from app.models.enums import QuestionStatus, ReportStatus
from app.schemas import admin as schemas
from app.services import admin_content as content

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_user)])

Db = Annotated[AsyncSession, Depends(get_session)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


async def _run(coro):  # noqa: ANN001, ANN202
    try:
        return await coro
    except content.AdminError as exc:
        raise HTTPException(exc.status_code, detail=exc.code) from None


# --- questions ------------------------------------------------------------------------------


@router.get("/questions")
async def list_questions(
    session: Db,
    status: QuestionStatus | None = None,
    category_id: UUID | None = None,
    difficulty: Annotated[int | None, Query(ge=1, le=5)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    has_open_reports: bool | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> schemas.QuestionList:
    return await content.list_questions(
        session,
        status=status,
        category_id=category_id,
        difficulty=difficulty,
        search=q,
        has_open_reports=has_open_reports,
        limit=limit,
        offset=offset,
    )


@router.get("/questions/{question_id}")
async def get_question(question_id: UUID, session: Db) -> schemas.QuestionDetail:
    return await _run(content.question_detail(session, question_id))


@router.patch("/questions/{question_id}")
async def patch_question(
    question_id: UUID, body: schemas.QuestionPatch, session: Db
) -> schemas.QuestionDetail:
    return await _run(content.patch_question(session, question_id, body))


@router.put("/questions/{question_id}/translations/{locale}")
async def put_translation(
    question_id: UUID,
    locale: Annotated[str, Path(pattern=r"^[a-z]{2}$")],
    body: schemas.TranslationIn,
    session: Db,
) -> schemas.QuestionDetail:
    return await _run(content.put_translation(session, question_id, locale, body))


@router.post("/questions/{question_id}/status")
async def set_question_status(
    question_id: UUID, body: schemas.StatusIn, session: Db
) -> schemas.QuestionDetail:
    return await _run(content.set_status(session, question_id, body.status))


# --- reports --------------------------------------------------------------------------------


@router.get("/reports")
async def list_reports(
    session: Db,
    status: ReportStatus | None = ReportStatus.OPEN,
    question_id: UUID | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> schemas.ReportList:
    return await content.list_reports(
        session, status=status, question_id=question_id, limit=limit, offset=offset
    )


@router.post("/reports/{report_id}/status")
async def resolve_report(
    report_id: UUID, body: schemas.ReportResolveIn, session: Db
) -> schemas.ReportItem:
    return await _run(content.resolve_report(session, report_id, body.status))


# --- users ---------------------------------------------------------------------------------


@router.post("/users/reset-nickname", status_code=204)
async def reset_nickname(body: schemas.NicknameReset, session: Db) -> None:
    await _run(content.reset_nickname(session, body.display_name))


# --- categories -----------------------------------------------------------------------------


@router.get("/categories")
async def list_categories(session: Db) -> list[schemas.AdminCategory]:
    return await content.list_categories(session)


@router.post("/categories", status_code=201)
async def create_category(body: schemas.CategoryCreate, session: Db) -> schemas.AdminCategory:
    return await _run(content.create_category(session, body))


@router.patch("/categories/{category_id}")
async def patch_category(
    category_id: UUID, body: schemas.CategoryPatch, session: Db
) -> schemas.AdminCategory:
    return await _run(content.patch_category(session, category_id, body))
