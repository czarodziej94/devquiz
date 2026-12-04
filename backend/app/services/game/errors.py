"""Domain errors raised by the game engine. Routers translate them to HTTP statuses."""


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
