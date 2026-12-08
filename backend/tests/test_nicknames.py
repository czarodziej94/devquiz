import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.nicknames import is_allowed, normalize
from tests.factories import make_user
from tests.test_auth import login_as

# --- the list (pure) -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "nick",
    [
        "Kurwa123",
        "xx_CHUJ_xx",
        "j3bac-pis",
        "Hitler",
        "H1tl3r",
        "F u c k",
        "pierdolnik",
        "Łukasz_kurwiarz",
    ],
)
def test_slurs_are_refused_also_when_disguised(nick: str) -> None:
    assert not is_allowed(nick)


@pytest.mark.parametrize(
    "nick", ["Admin", "ADM1N", "dev-quiz", "Moderator", "support", "S_y_s_t_e_m"]
)
def test_names_that_pass_for_staff_are_reserved(nick: str) -> None:
    assert not is_allowed(nick)


@pytest.mark.parametrize(
    "nick",
    [
        "Ala",
        "Łukasz",
        "Zażółć",
        "python_dev",
        "Recipe-Fan",
        "pedal_biker",
        "Admiral",
        "Jan-Kowalski",
    ],
)
def test_ordinary_nicks_pass(nick: str) -> None:
    assert is_allowed(nick)


def test_normalization_strips_diacritics_and_separators() -> None:
    assert normalize("Ł-ó_dź") == "lodz"


# --- through the API -----------------------------------------------------------------------


async def test_choosing_a_blocked_nick_is_refused(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    user, token = await make_user(db_session)
    login_as(api, token)

    resp = await api.patch("/api/me", json={"display_name": "H1tler"})

    assert resp.status_code == 422
    assert resp.json() == {"detail": "NicknameNotAllowed"}
    assert user.display_name is None


async def test_admin_can_reset_a_nick_and_the_player_must_choose_again(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    nick = f"Offend-{uuid.uuid4().hex[:6]}"
    player, _ = await make_user(db_session, display_name=nick)
    _, admin_token = await make_user(db_session, display_name="adm-x", is_admin=True)
    login_as(api, admin_token)

    resp = await api.post("/api/admin/users/reset-nickname", json={"display_name": nick.upper()})

    assert resp.status_code == 204
    await db_session.refresh(player)
    assert player.display_name is None
    again = await api.post("/api/admin/users/reset-nickname", json={"display_name": nick})
    assert again.status_code == 404


async def test_a_deleted_account_cannot_be_reset(
    api: AsyncClient, db_session: AsyncSession
) -> None:
    _, admin_token = await make_user(db_session, display_name="adm-y", is_admin=True)
    login_as(api, admin_token)

    resp = await api.post(
        "/api/admin/users/reset-nickname", json={"display_name": f"nobody-{uuid.uuid4().hex}"}
    )

    assert resp.status_code == 404
