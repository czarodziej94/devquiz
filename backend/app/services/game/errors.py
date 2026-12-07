"""Domain errors raised by the game engine. Routers translate them to HTTP statuses."""

from uuid import UUID


class GameError(Exception):
    """Base class for all game domain errors."""


class GameNotFound(GameError):
    """Unknown game, or the caller does not own it (deliberately indistinguishable)."""


class CategoryNotFound(GameError):
    pass


class ModeNotAvailable(GameError):
    pass


class NotEnoughQuestions(GameError):
    """The pool has too few approved questions to start or continue a game."""


class GameFinished(GameError):
    pass


class InvalidPosition(GameError):
    """The client tried to answer a position that was never served."""


class LoginRequired(GameError):
    """The mode awards points, so it needs an account."""


class NicknameRequired(GameError):
    """The public ranking shows ``display_name``; the player has to choose one first."""


class ActiveLadderExists(GameError):
    """One active ladder per user; ``extra`` tells the client which game to continue."""

    def __init__(self, game_id: UUID) -> None:
        super().__init__(str(game_id))
        self.extra = {"game_id": str(game_id)}


class LifelineNotAvailable(GameError):
    """Lifelines and resigning exist only in ladder mode."""


class LifelineAlreadyUsed(GameError):
    pass


class NothingToReview(GameError):
    """A review game was requested but no question is due."""


class CategoryLocked(GameError):
    """The category is locked and the player has no entitlement for it."""

    def __init__(self, unlock_points: int | None) -> None:
        super().__init__("category is locked")
        self.extra = {"unlock_points": unlock_points}
