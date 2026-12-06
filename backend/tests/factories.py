import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, Question, QuestionTranslation, Track, User
from app.models.enums import QuestionStatus


@dataclass
class Seeded:
    track_slug: str
    category_slug: str
    category: Category
    # body_md -> (canonical options, correct canonical index, explanation)
    by_body: dict[str, tuple[list[str], int, str]]


async def seed_category(
    session: AsyncSession,
    *,
    approved: int = 12,
    drafts: int = 0,
    locked: bool = False,
    difficulties: list[int] | None = None,
) -> Seeded:
    """Create a unique track/category so tests never collide with data already in the database."""
    suffix = uuid.uuid4().hex[:8]
    track = Track(slug=f"t-{suffix}", name="Test track")
    session.add(track)
    await session.flush()
    category = Category(
        track_id=track.id, slug=f"c-{suffix}", name="Test category", is_locked_by_default=locked
    )
    session.add(category)
    await session.flush()

    by_body: dict[str, tuple[list[str], int, str]] = {}
    for i in range(approved + drafts):
        status = QuestionStatus.APPROVED if i < approved else QuestionStatus.DRAFT
        correct = i % 4
        body = f"BODY-{suffix}-{i}"
        options = [f"OPT-{suffix}-{i}-{k}" for k in range(4)]
        explanation = f"EXPLANATION-{suffix}-{i}"
        question = Question(
            category_id=category.id,
            external_id=f"{suffix}-{i}",
            difficulty=difficulties[i] if difficulties else 1 + i % 5,
            correct_index=correct,
            status=status,
        )
        question.translations = [
            QuestionTranslation(
                locale="pl", body_md=body, options=options, explanation_md=explanation
            )
        ]
        session.add(question)
        by_body[body] = (options, correct, explanation)
    await session.flush()
    return Seeded(track.slug, category.slug, category, by_body)


async def make_user(
    session: AsyncSession,
    *,
    display_name: str | None = None,
    is_admin: bool = False,
    email: str | None = None,
) -> tuple["User", str]:
    """Create a user with a login session; returns the user and the raw session token."""
    from app.services import auth

    user = User(
        email=email or f"u-{uuid.uuid4().hex[:10]}@example.com",
        display_name=display_name,
        is_admin=is_admin,
    )
    session.add(user)
    await session.flush()
    token = await auth.create_session(session, user)
    return user, token
