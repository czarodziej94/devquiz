import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Question
from app.models.enums import QuestionStatus
from app.services.content_import import ContentFile, import_content, load_content_file


def question(external_id: str, **overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "external_id": external_id,
        "difficulty": 2,
        "time_limit_s": 30,
        "body_md": "Which isolation level is the default?",
        "options": ["Read Uncommitted", "Read Committed", "Repeatable Read", "Serializable"],
        "correct_index": 1,
        "explanation_md": "Read Committed is the default.",
        "source_url": "https://example.com/docs",
        "video_hook": "Two queries, two different results?",
    }
    return base | overrides


def content(track: str, *questions: dict[str, object]) -> ContentFile:
    return ContentFile.model_validate(
        {"track": track, "category": "databases", "locale": "pl", "questions": list(questions)}
    )


def test_options_must_have_exactly_four_items() -> None:
    with pytest.raises(ValidationError):
        content("t", question("q1", options=["a", "b", "c"]))


def test_options_must_be_distinct() -> None:
    with pytest.raises(ValidationError):
        content("t", question("q1", options=["a", "a", "b", "c"]))


@pytest.mark.parametrize("correct_index", [-1, 4])
def test_correct_index_must_be_in_range(correct_index: int) -> None:
    with pytest.raises(ValidationError):
        content("t", question("q1", correct_index=correct_index))


@pytest.mark.parametrize("difficulty", [0, 6])
def test_difficulty_must_be_in_range(difficulty: int) -> None:
    with pytest.raises(ValidationError):
        content("t", question("q1", difficulty=difficulty))


def test_duplicate_external_ids_are_rejected() -> None:
    with pytest.raises(ValidationError):
        content("t", question("q1"), question("q1"))


def test_unknown_fields_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps(
            {
                "track": "t",
                "category": "c",
                "locale": "pl",
                "questions": [question("q1", correct_answer=1)],
            }
        )
    )
    with pytest.raises(ValidationError):
        load_content_file(path)


async def get_question(session: AsyncSession, external_id: str) -> Question:
    # Eager-load translations: lazy loading is not possible in async code, and the identity map
    # holds objects weakly, so a previously loaded Question may be reloaded without them.
    return await session.scalar(  # type: ignore[return-value]
        select(Question)
        .where(Question.external_id == external_id)
        .options(selectinload(Question.translations))
        .execution_options(populate_existing=True)
    )


@pytest.mark.db
async def test_import_creates_questions_as_draft(db_session: AsyncSession) -> None:
    report = await import_content(db_session, content("imp-1", question("imp-1-a")))
    assert report.created == 1
    q = await get_question(db_session, "imp-1-a")
    assert q.status == QuestionStatus.DRAFT
    assert q.translations[0].options[1] == "Read Committed"


@pytest.mark.db
async def test_reimport_is_idempotent(db_session: AsyncSession) -> None:
    data = content("imp-2", question("imp-2-a"))
    await import_content(db_session, data)
    report = await import_content(db_session, data)
    assert (report.created, report.updated, report.unchanged) == (0, 0, 1)
    count = await db_session.scalar(
        select(func.count()).select_from(Question).where(Question.external_id == "imp-2-a")
    )
    assert count == 1


@pytest.mark.db
async def test_reimport_updates_a_draft(db_session: AsyncSession) -> None:
    await import_content(db_session, content("imp-3", question("imp-3-a")))
    changed = content("imp-3", question("imp-3-a", body_md="New body", correct_index=3))
    report = await import_content(db_session, changed)
    assert report.updated == 1
    q = await get_question(db_session, "imp-3-a")
    assert q.correct_index == 3
    assert q.translations[0].body_md == "New body"


@pytest.mark.db
async def test_reimport_never_overwrites_an_approved_question(db_session: AsyncSession) -> None:
    await import_content(db_session, content("imp-4", question("imp-4-a")))
    q = await get_question(db_session, "imp-4-a")
    q.status = QuestionStatus.APPROVED
    q.translations[0].body_md = "Edited by hand in the admin"
    await db_session.flush()

    report = await import_content(db_session, content("imp-4", question("imp-4-a")))

    assert report.protected_differs == ["imp-4-a"]
    q = await get_question(db_session, "imp-4-a")
    assert q.status == QuestionStatus.APPROVED
    assert q.translations[0].body_md == "Edited by hand in the admin"
