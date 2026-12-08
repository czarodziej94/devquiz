"""Content management for the admin panel: questions, translations, reports, categories.

Rules worth knowing:
- Questions are never deleted (games reference them); ``retired`` removes them from new games.
  Answers already stored in ``game_answers`` keep their ``is_correct`` snapshot, so editing
  ``correct_index`` later does not rewrite history.
- A question can be approved only if it has a valid translation in the default locale, because
  the game pool serves nothing else.
"""

from uuid import UUID

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload

from app.models import (
    Category,
    Question,
    QuestionReport,
    QuestionTranslation,
    Track,
    User,
)
from app.models.enums import QuestionStatus, ReportStatus
from app.schemas import admin as schemas
from app.services.game.engine import DEFAULT_LOCALE

PREVIEW_LENGTH = 140


class AdminError(Exception):
    """Base class; ``code`` becomes the ``detail`` of the HTTP error."""

    status_code = 400

    @property
    def code(self) -> str:
        return type(self).__name__


class QuestionNotFound(AdminError):
    status_code = 404


class CategoryNotFound(AdminError):
    status_code = 404


class TrackNotFound(AdminError):
    status_code = 404


class ReportNotFound(AdminError):
    status_code = 404


class UserNotFound(AdminError):
    status_code = 404


class ReportNotOpen(AdminError):
    status_code = 409


class MissingTranslation(AdminError):
    """Approving needs a translation in the default locale."""

    status_code = 409


class SlugTaken(AdminError):
    status_code = 409


class InvalidUnlockPoints(AdminError):
    """A threshold only makes sense on a locked category."""

    status_code = 422


def _preview(body: str | None) -> str | None:
    if body is None:
        return None
    flat = " ".join(body.split())
    return flat if len(flat) <= PREVIEW_LENGTH else flat[: PREVIEW_LENGTH - 1] + "…"


def _category_ref(category: Category, track_slug: str) -> schemas.CategoryRef:
    return schemas.CategoryRef(
        id=category.id, slug=category.slug, name=category.name, track_slug=track_slug
    )


def _open_reports_count():  # noqa: ANN202
    return (
        select(func.count())
        .where(
            QuestionReport.question_id == Question.id,
            QuestionReport.status == ReportStatus.OPEN,
        )
        .correlate(Question)
        .scalar_subquery()
    )


# ------------------------------------------------------------------------------------ questions


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def list_questions(
    session: AsyncSession,
    *,
    status: QuestionStatus | None,
    category_id: UUID | None,
    difficulty: int | None,
    search: str | None,
    has_open_reports: bool | None,
    limit: int,
    offset: int,
) -> schemas.QuestionList:
    open_reports = _open_reports_count()
    stmt = (
        select(Question, Category, Track.slug, QuestionTranslation.body_md, open_reports)
        .join(Category, Category.id == Question.category_id)
        .join(Track, Track.id == Category.track_id)
        .outerjoin(
            QuestionTranslation,
            and_(
                QuestionTranslation.question_id == Question.id,
                QuestionTranslation.locale == DEFAULT_LOCALE,
            ),
        )
    )
    if status is not None:
        stmt = stmt.where(Question.status == status)
    if category_id is not None:
        stmt = stmt.where(Question.category_id == category_id)
    if difficulty is not None:
        stmt = stmt.where(Question.difficulty == difficulty)
    if search:
        pattern = f"%{_escape_like(search.strip())}%"
        # An alias: the outer query already joins ``question_translations`` for the preview.
        any_locale = aliased(QuestionTranslation)
        stmt = stmt.where(
            or_(
                Question.external_id.ilike(pattern, escape="\\"),
                exists().where(
                    any_locale.question_id == Question.id,
                    any_locale.body_md.ilike(pattern, escape="\\"),
                ),
            )
        )
    if has_open_reports is not None:
        stmt = stmt.where(open_reports > 0 if has_open_reports else open_reports == 0)
    rows = (
        await session.execute(
            stmt.order_by(Question.external_id, Question.id).limit(limit + 1).offset(offset)
        )
    ).all()
    items = [
        schemas.QuestionListItem(
            id=q.id,
            external_id=q.external_id,
            category=_category_ref(c, track_slug),
            difficulty=q.difficulty,
            status=QuestionStatus(q.status),
            source=q.source,  # type: ignore[arg-type]
            body_preview=_preview(body),
            open_reports=reports,
        )
        for q, c, track_slug, body, reports in rows[:limit]
    ]
    return schemas.QuestionList(items=items, has_more=len(rows) > limit)


async def _load_question(session: AsyncSession, question_id: UUID) -> Question:
    question = await session.scalar(
        select(Question)
        .where(Question.id == question_id)
        .options(selectinload(Question.translations), selectinload(Question.category))
        .execution_options(populate_existing=True)
    )
    if question is None:
        raise QuestionNotFound()
    return question


async def question_detail(session: AsyncSession, question_id: UUID) -> schemas.QuestionDetail:
    question = await _load_question(session, question_id)
    track_slug = await session.scalar(
        select(Track.slug).where(Track.id == question.category.track_id)
    )
    open_reports = (
        await session.scalar(
            select(func.count())
            .select_from(QuestionReport)
            .where(
                QuestionReport.question_id == question.id,
                QuestionReport.status == ReportStatus.OPEN,
            )
        )
        or 0
    )
    return schemas.QuestionDetail(
        id=question.id,
        external_id=question.external_id,
        category=_category_ref(question.category, track_slug or ""),
        difficulty=question.difficulty,
        correct_index=question.correct_index,
        time_limit_s=question.time_limit_s,
        status=QuestionStatus(question.status),
        source=question.source,  # type: ignore[arg-type]
        source_url=question.source_url,
        open_reports=open_reports,
        translations=[
            schemas.TranslationOut(
                locale=t.locale,
                body_md=t.body_md,
                options=list(t.options),
                explanation_md=t.explanation_md,
            )
            for t in sorted(question.translations, key=lambda t: t.locale)
        ],
    )


async def patch_question(
    session: AsyncSession, question_id: UUID, patch: schemas.QuestionPatch
) -> schemas.QuestionDetail:
    question = await _load_question(session, question_id)
    changes = patch.model_dump(exclude_unset=True, exclude_none=True)
    if "category_id" in changes:
        if await session.get(Category, changes["category_id"]) is None:
            raise CategoryNotFound()
    for field, value in changes.items():
        setattr(question, field, value)
    await session.commit()
    return await question_detail(session, question_id)


async def put_translation(
    session: AsyncSession, question_id: UUID, locale: str, body: schemas.TranslationIn
) -> schemas.QuestionDetail:
    question = await _load_question(session, question_id)
    existing = next((t for t in question.translations if t.locale == locale), None)
    if existing is None:
        session.add(
            QuestionTranslation(
                question_id=question.id,
                locale=locale,
                body_md=body.body_md,
                options=body.options,
                explanation_md=body.explanation_md,
            )
        )
    else:
        existing.body_md = body.body_md
        existing.options = body.options
        existing.explanation_md = body.explanation_md
    await session.commit()
    return await question_detail(session, question_id)


async def set_status(
    session: AsyncSession, question_id: UUID, status: QuestionStatus
) -> schemas.QuestionDetail:
    question = await _load_question(session, question_id)
    if status == QuestionStatus.APPROVED and not any(
        t.locale == DEFAULT_LOCALE for t in question.translations
    ):
        raise MissingTranslation()
    question.status = status
    await session.commit()
    return await question_detail(session, question_id)


# --------------------------------------------------------------------------------------- reports


def _report_item(
    report: QuestionReport,
    question: Question,
    category: Category,
    body: str | None,
    nick: str | None,
) -> schemas.ReportItem:
    return schemas.ReportItem(
        id=report.id,
        question=schemas.QuestionRef(
            id=question.id,
            external_id=question.external_id,
            status=QuestionStatus(question.status),
            category_name=category.name,
            body_preview=_preview(body),
        ),
        reason=report.reason,  # type: ignore[arg-type]
        comment=report.comment,
        status=ReportStatus(report.status),
        created_at=report.created_at,
        reporter=nick,
    )


def _reports_select():  # noqa: ANN202
    return (
        select(QuestionReport, Question, Category, QuestionTranslation.body_md, User.display_name)
        .join(Question, Question.id == QuestionReport.question_id)
        .join(Category, Category.id == Question.category_id)
        .join(User, User.id == QuestionReport.user_id)
        .outerjoin(
            QuestionTranslation,
            and_(
                QuestionTranslation.question_id == Question.id,
                QuestionTranslation.locale == DEFAULT_LOCALE,
            ),
        )
    )


async def list_reports(
    session: AsyncSession,
    *,
    status: ReportStatus | None,
    question_id: UUID | None,
    limit: int,
    offset: int,
) -> schemas.ReportList:
    stmt = _reports_select()
    if status is not None:
        stmt = stmt.where(QuestionReport.status == status)
    if question_id is not None:
        stmt = stmt.where(QuestionReport.question_id == question_id)
    rows = (
        await session.execute(
            stmt.order_by(QuestionReport.created_at, QuestionReport.id)
            .limit(limit + 1)
            .offset(offset)
        )
    ).all()
    return schemas.ReportList(
        items=[_report_item(*row) for row in rows[:limit]], has_more=len(rows) > limit
    )


async def resolve_report(
    session: AsyncSession, report_id: UUID, status: ReportStatus
) -> schemas.ReportItem:
    report = await session.scalar(
        select(QuestionReport).where(QuestionReport.id == report_id).with_for_update()
    )
    if report is None:
        raise ReportNotFound()
    if report.status != ReportStatus.OPEN:
        raise ReportNotOpen()
    report.status = status
    await session.commit()
    row = (await session.execute(_reports_select().where(QuestionReport.id == report_id))).one()
    return _report_item(*row)


# ------------------------------------------------------------------------------------ categories


async def list_categories(session: AsyncSession) -> list[schemas.AdminCategory]:
    counts: dict[UUID, schemas.QuestionCounts] = {}
    for category_id, status, n in await session.execute(
        select(Question.category_id, Question.status, func.count()).group_by(
            Question.category_id, Question.status
        )
    ):
        counts.setdefault(category_id, schemas.QuestionCounts())
        setattr(counts[category_id], status, n)
    rows = await session.execute(
        select(Category, Track.slug)
        .join(Track, Track.id == Category.track_id)
        .order_by(Track.slug, Category.name)
    )
    return [_admin_category(c, track_slug, counts.get(c.id)) for c, track_slug in rows]


def _admin_category(
    category: Category, track_slug: str, counts: schemas.QuestionCounts | None
) -> schemas.AdminCategory:
    return schemas.AdminCategory(
        id=category.id,
        track_slug=track_slug,
        slug=category.slug,
        name=category.name,
        is_locked_by_default=category.is_locked_by_default,
        unlock_points=category.unlock_points,
        questions=counts or schemas.QuestionCounts(),
    )


async def create_category(
    session: AsyncSession, body: schemas.CategoryCreate
) -> schemas.AdminCategory:
    if body.unlock_points is not None and not body.is_locked_by_default:
        raise InvalidUnlockPoints()
    track = await session.scalar(select(Track).where(Track.slug == body.track_slug))
    if track is None:
        raise TrackNotFound()
    category = Category(
        track_id=track.id,
        slug=body.slug,
        name=body.name,
        is_locked_by_default=body.is_locked_by_default,
        unlock_points=body.unlock_points,
    )
    try:
        async with session.begin_nested():
            session.add(category)
            await session.flush()
    except IntegrityError:
        raise SlugTaken() from None
    await session.commit()
    return _admin_category(category, track.slug, None)


async def patch_category(
    session: AsyncSession, category_id: UUID, patch: schemas.CategoryPatch
) -> schemas.AdminCategory:
    category = await session.scalar(
        select(Category).where(Category.id == category_id).with_for_update()
    )
    if category is None:
        raise CategoryNotFound()
    sent = patch.model_dump(exclude_unset=True)
    if "name" in sent and sent["name"] is not None:
        category.name = sent["name"]
    if "is_locked_by_default" in sent and sent["is_locked_by_default"] is not None:
        category.is_locked_by_default = sent["is_locked_by_default"]
    if "unlock_points" in sent:
        category.unlock_points = sent["unlock_points"]
    if category.unlock_points is not None and not category.is_locked_by_default:
        raise InvalidUnlockPoints()
    await session.commit()
    track_slug = await session.scalar(select(Track.slug).where(Track.id == category.track_id))
    counts = next(
        (c.questions for c in await list_categories(session) if c.id == category.id), None
    )
    return _admin_category(category, track_slug or "", counts)


# ------------------------------------------------------------------------------------------ users


async def reset_nickname(session: AsyncSession, nick: str) -> None:
    """Clear a public nick that should not be shown (the player picks a new one at next login).

    The account stays; without a nick it leaves the leaderboard and cannot start a ladder.
    """
    user = await session.scalar(
        select(User).where(func.lower(User.display_name) == nick.lower(), User.deleted_at.is_(None))
    )
    if user is None:
        raise UserNotFound()
    user.display_name = None
    await session.commit()
