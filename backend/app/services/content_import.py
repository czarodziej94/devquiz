"""Import questions from ``content/*.json`` (format: QUESTION_PIPELINE.md).

Rules:
- new questions are created as ``draft``;
- an existing ``draft`` is updated from the file;
- ``approved`` / ``retired`` questions are never overwritten, because they may have been
  edited by hand in the admin panel. Differences are reported instead.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Category, Question, QuestionTranslation, Track
from app.models.enums import QuestionSource, QuestionStatus

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class QuestionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    external_id: NonEmpty
    difficulty: int = Field(ge=1, le=5)
    time_limit_s: int = Field(default=30, gt=0)
    body_md: NonEmpty
    options: list[NonEmpty]
    correct_index: int = Field(ge=0, le=3)
    explanation_md: NonEmpty
    source_url: str = ""
    # Used only for video scripts; not stored.
    video_hook: str | None = None

    @field_validator("options")
    @classmethod
    def exactly_four_distinct(cls, v: list[str]) -> list[str]:
        if len(v) != 4:
            raise ValueError("options must contain exactly 4 items")
        if len(set(v)) != 4:
            raise ValueError("options must be distinct")
        return v


class ContentFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    track: NonEmpty
    category: NonEmpty
    locale: NonEmpty
    questions: list[QuestionIn]

    @field_validator("questions")
    @classmethod
    def unique_external_ids(cls, v: list[QuestionIn]) -> list[QuestionIn]:
        ids = [q.external_id for q in v]
        duplicates = {i for i in ids if ids.count(i) > 1}
        if duplicates:
            raise ValueError(f"duplicate external_id: {sorted(duplicates)}")
        return v


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    # external_ids of non-draft questions whose file content differs from the database.
    protected_differs: list[str] = field(default_factory=list)


def load_content_file(path: Path) -> ContentFile:
    return ContentFile.model_validate(json.loads(path.read_text(encoding="utf-8")))


def find_content_files(root: Path) -> list[Path]:
    if root.is_file():
        return [root]
    return sorted(root.rglob("*.json"))


def _title(slug: str) -> str:
    return slug.replace("-", " ").replace("_", " ").title()


async def _get_or_create_category(session: AsyncSession, track_slug: str, slug: str) -> Category:
    track = await session.scalar(select(Track).where(Track.slug == track_slug))
    if track is None:
        track = Track(slug=track_slug, name=_title(track_slug))
        session.add(track)
        await session.flush()
    category = await session.scalar(
        select(Category).where(Category.track_id == track.id, Category.slug == slug)
    )
    if category is None:
        category = Category(track_id=track.id, slug=slug, name=_title(slug))
        session.add(category)
        await session.flush()
    return category


def _differs(question: Question, data: QuestionIn, category: Category, locale: str) -> bool:
    translation = next((t for t in question.translations if t.locale == locale), None)
    return (
        translation is None
        or question.category_id != category.id
        or question.difficulty != data.difficulty
        or question.time_limit_s != data.time_limit_s
        or question.correct_index != data.correct_index
        or question.source_url != data.source_url
        or translation.body_md != data.body_md
        or translation.options != data.options
        or translation.explanation_md != data.explanation_md
    )


def _apply(question: Question, data: QuestionIn, category: Category, locale: str) -> None:
    question.category_id = category.id
    question.difficulty = data.difficulty
    question.time_limit_s = data.time_limit_s
    question.correct_index = data.correct_index
    question.source_url = data.source_url
    translation = next((t for t in question.translations if t.locale == locale), None)
    if translation is None:
        translation = QuestionTranslation(locale=locale)
        question.translations.append(translation)
    translation.body_md = data.body_md
    translation.options = list(data.options)
    translation.explanation_md = data.explanation_md


async def import_content(session: AsyncSession, content: ContentFile) -> ImportReport:
    """Upsert one content file. The caller owns the transaction (commit/rollback)."""
    report = ImportReport()
    category = await _get_or_create_category(session, content.track, content.category)

    ids = [q.external_id for q in content.questions]
    existing = {
        q.external_id: q
        for q in await session.scalars(
            select(Question)
            .where(Question.external_id.in_(ids))
            .options(selectinload(Question.translations))
        )
    }

    for data in content.questions:
        question = existing.get(data.external_id)
        if question is None:
            question = Question(
                external_id=data.external_id,
                status=QuestionStatus.DRAFT,
                source=QuestionSource.AI,
                category_id=category.id,
                difficulty=data.difficulty,
                correct_index=data.correct_index,
            )
            question.translations = []
            _apply(question, data, category, content.locale)
            session.add(question)
            report.created += 1
        elif not _differs(question, data, category, content.locale):
            report.unchanged += 1
        elif question.status == QuestionStatus.DRAFT:
            _apply(question, data, category, content.locale)
            report.updated += 1
        else:
            report.protected_differs.append(data.external_id)
    await session.flush()
    return report
