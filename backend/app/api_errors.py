from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.services.game import errors

_STATUS: dict[type[errors.GameError], int] = {
    errors.GameNotFound: 404,
    errors.CategoryNotFound: 404,
    errors.ModeNotAvailable: 400,
    errors.NotEnoughQuestions: 409,
    errors.GameFinished: 409,
    errors.InvalidPosition: 409,
    errors.LoginRequired: 401,
    errors.NicknameRequired: 403,
    errors.ActiveLadderExists: 409,
    errors.LifelineNotAvailable: 400,
    errors.LifelineAlreadyUsed: 409,
    errors.NothingToReview: 409,
    errors.CategoryLocked: 403,
}


def register_error_handlers(app: FastAPI) -> None:
    async def handle(_request: Request, exc: Exception) -> JSONResponse:
        # Stable machine-readable code; no internal details leak to the client.
        return JSONResponse(
            {"detail": type(exc).__name__, **getattr(exc, "extra", {})},
            status_code=_STATUS[type(exc)],  # type: ignore[index]
        )

    for exc_type in _STATUS:
        app.add_exception_handler(exc_type, handle)
