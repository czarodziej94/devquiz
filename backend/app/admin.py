"""SQLAdmin panel for browsing, editing and approving questions.

Temporary access control: a single password from ``ADMIN_PASSWORD`` until accounts exist
(stage 3). Mounted under ``/api/sqladmin`` because Next.js proxies only ``/api/*`` to this app.
"""

import json
import re
import secrets
from uuid import UUID

from fastapi import FastAPI, Request
from sqladmin import Admin, ModelView, action
from sqladmin.authentication import AuthenticationBackend
from sqladmin.filters import ForeignKeyFilter, StaticValuesFilter
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.responses import RedirectResponse
from starlette.types import ASGIApp, Receive, Scope, Send
from wtforms import SelectField

from app.config import Settings
from app.models import Category, Question, QuestionTranslation, Track
from app.models.enums import QuestionSource, QuestionStatus

BASE_URL = "/api/sqladmin"


_HOST_RE = re.compile(r"^[A-Za-z0-9.-]+(:\d{1,5})?$")


class ForwardedHostMiddleware:
    """Make SQLAdmin build links and redirects with the public host.

    Behind the Next.js rewrite the API sees its own internal host, so absolute redirects
    (e.g. to the login page) would send the browser to the internal address. Next.js passes the
    public host in ``X-Forwarded-Host``. Limited to the admin path: the header is client
    controlled, and here it can only change URLs in the caller's own response.
    """

    def __init__(self, app: ASGIApp, prefix: str, force_https: bool = False) -> None:
        self.app = app
        self.prefix = prefix
        # Cloud Run terminates TLS before the container, so the app itself sees plain HTTP.
        self.force_https = force_https

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"].startswith(self.prefix):
            scope = dict(scope)
            if self.force_https:
                scope["scheme"] = "https"
            if scope["path"] == self.prefix:
                # The admin index lives at "<prefix>/". Serve the bare path directly instead of
                # redirecting: behind the Next.js proxy the slash is stripped again, which
                # would make the two redirects loop forever.
                scope["path"] = self.prefix + "/"
                scope["raw_path"] = scope["path"].encode()
            headers = scope["headers"]
            forwarded = next((v for k, v in headers if k == b"x-forwarded-host"), None)
            if forwarded is not None and _HOST_RE.match(forwarded.decode("latin-1")):
                scope["headers"] = [(k, v) for k, v in headers if k != b"host"] + [
                    (b"host", forwarded)
                ]
        await self.app(scope, receive, send)


class PasswordAuth(AuthenticationBackend):
    def __init__(self, password: str, secret_key: str, *, https_only: bool) -> None:
        super().__init__(
            secret_key=secret_key, https_only=https_only, same_site="lax", path=BASE_URL
        )
        self._password = password.encode()

    async def login(self, request: Request) -> bool:
        form = await request.form()
        supplied = str(form.get("password", "")).encode()
        # Constant-time comparison: no timing side channel on the password.
        if secrets.compare_digest(supplied, self._password):
            request.session.update({"admin": True})
            return True
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        return request.session.get("admin") is True


def _choices(enum: type[QuestionStatus] | type[QuestionSource]) -> dict[str, object]:
    return {"choices": [(m.value, m.value) for m in enum]}


class QuestionAdmin(ModelView, model=Question):
    name = "Question"
    name_plural = "Questions"
    icon = "fa-solid fa-circle-question"
    # Games reference questions; retire instead of deleting to keep history intact.
    can_delete = False

    column_list = [
        Question.external_id,
        Question.category,
        Question.difficulty,
        Question.status,
        Question.source,
    ]
    page_size = 50
    page_size_options = [25, 50, 100, 250]
    column_searchable_list = [Question.external_id]
    column_default_sort = [(Question.external_id, False)]
    column_filters = [
        StaticValuesFilter(Question.status, [(m.value, m.value) for m in QuestionStatus]),
        ForeignKeyFilter(Question.category_id, Category.name, title="Category"),
    ]
    form_columns = [
        Question.category,
        Question.external_id,
        Question.status,
        Question.difficulty,
        Question.correct_index,
        Question.time_limit_s,
        Question.source,
        Question.source_url,
    ]
    form_overrides = {"status": SelectField, "source": SelectField}
    form_args = {
        "status": _choices(QuestionStatus),
        "source": _choices(QuestionSource),
    }

    async def _set_status(self, request: Request, status: QuestionStatus) -> RedirectResponse:
        ids = []
        for raw in request.query_params.get("pks", "").split(","):
            try:
                ids.append(UUID(raw))
            except ValueError:
                continue
        if ids:
            async with self.session_maker() as session:
                await session.execute(
                    update(Question).where(Question.id.in_(ids)).values(status=status)
                )
                await session.commit()
        return RedirectResponse(
            request.headers.get("Referer") or request.url_for("admin:list", identity=self.identity)
        )

    @action(
        name="approve",
        label="Approve",
        confirmation_message="Approve the selected questions? They will appear in games.",
    )
    async def approve(self, request: Request) -> RedirectResponse:
        return await self._set_status(request, QuestionStatus.APPROVED)

    @action(
        name="retire",
        label="Retire",
        confirmation_message="Retire the selected questions? They will leave the game pool.",
    )
    async def retire(self, request: Request) -> RedirectResponse:
        return await self._set_status(request, QuestionStatus.RETIRED)


class QuestionTranslationAdmin(ModelView, model=QuestionTranslation):
    name = "Question text"
    name_plural = "Question texts"
    icon = "fa-solid fa-language"

    column_list = [QuestionTranslation.question, QuestionTranslation.locale]
    column_details_list = [
        QuestionTranslation.question,
        QuestionTranslation.locale,
        QuestionTranslation.body_md,
        QuestionTranslation.options,
        QuestionTranslation.explanation_md,
    ]
    form_columns = [
        QuestionTranslation.question,
        QuestionTranslation.locale,
        QuestionTranslation.body_md,
        QuestionTranslation.options,
        QuestionTranslation.explanation_md,
    ]

    async def on_model_change(
        self, data: dict, model: QuestionTranslation, is_created: bool, request: Request
    ) -> None:
        # ``options`` arrives as JSON text or an already parsed list, depending on the widget.
        options = data.get("options")
        if isinstance(options, str):
            options = json.loads(options)
        if (
            not isinstance(options, list)
            or len(options) != 4
            or not all(isinstance(o, str) and o.strip() for o in options)
            or len(set(options)) != 4
        ):
            raise ValueError("options must be a JSON list of exactly 4 distinct non-empty strings")


class CategoryAdmin(ModelView, model=Category):
    name = "Category"
    name_plural = "Categories"
    icon = "fa-solid fa-folder"
    can_delete = False
    column_list = [Category.track, Category.slug, Category.name, Category.is_locked_by_default]
    form_columns = [Category.track, Category.slug, Category.name, Category.is_locked_by_default]


class TrackAdmin(ModelView, model=Track):
    name = "Track"
    name_plural = "Tracks"
    icon = "fa-solid fa-route"
    can_delete = False
    column_list = [Track.slug, Track.name]
    form_columns = [Track.slug, Track.name]


def setup_admin(app: FastAPI, engine: AsyncEngine, settings: Settings) -> Admin | None:
    """Mount the panel; do nothing when ADMIN_PASSWORD / SESSION_SECRET are not configured."""
    if settings.admin_password is None or settings.session_secret is None:
        return None
    auth = PasswordAuth(
        settings.admin_password, settings.session_secret, https_only=settings.env == "prod"
    )
    app.add_middleware(ForwardedHostMiddleware, prefix=BASE_URL, force_https=settings.env == "prod")
    admin = Admin(app, engine, authentication_backend=auth, base_url=BASE_URL, title="DevQuiz")
    for view in (QuestionAdmin, QuestionTranslationAdmin, CategoryAdmin, TrackAdmin):
        admin.add_view(view)
    return admin
