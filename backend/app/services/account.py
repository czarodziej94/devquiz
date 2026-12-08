"""Account deletion (GDPR erasure): anonymize the user and sever every link to the person.

We anonymize instead of deleting the ``users`` row because game history references it
(``game_sessions.user_id``) and per-question statistics must stay intact. What remains is a row
with no e-mail, no nick, no provider identity and no sessions, so nothing ties the games to a
real person, and the leaderboard skips it (``deleted_at`` is set).
"""

from datetime import datetime

from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Entitlement,
    GameSession,
    OAuthAccount,
    QuestionReport,
    User,
    UserQuestionState,
    UserSession,
)
from app.models.enums import SessionStatus
from app.services.auth import utcnow

# ".invalid" is reserved (RFC 2606): the placeholder can never be a real, deliverable address,
# and it is unique per user, so the UNIQUE constraint on ``users.email`` still holds.
PLACEHOLDER_DOMAIN = "deleted.invalid"


async def anonymize_user(session: AsyncSession, user: User, now: datetime | None = None) -> None:
    """Erase the person behind ``user``. The caller commits (one transaction)."""
    user_id = user.id
    # Sessions first: the account stops working immediately, on every device.
    await session.execute(delete(UserSession).where(UserSession.user_id == user_id))
    # The provider identity is the other way back to the person (and to a re-login).
    await session.execute(delete(OAuthAccount).where(OAuthAccount.user_id == user_id))
    await session.execute(delete(Entitlement).where(Entitlement.user_id == user_id))
    await session.execute(delete(UserQuestionState).where(UserQuestionState.user_id == user_id))
    # Free text can contain anything (names, e-mails), so the comment goes; the report stays
    # because it is feedback about a question, not about the person.
    await session.execute(
        update(QuestionReport).where(QuestionReport.user_id == user_id).values(comment=None)
    )
    # A game left active would hold the "one active ladder" slot of a user nobody can be.
    await session.execute(
        update(GameSession)
        .where(GameSession.user_id == user_id, GameSession.status == SessionStatus.ACTIVE)
        .values(status=SessionStatus.ABANDONED)
    )

    user.email = f"deleted-{user_id}@{PLACEHOLDER_DOMAIN}"
    user.display_name = None
    user.is_admin = False
    user.deleted_at = now or utcnow()
    await session.flush()
