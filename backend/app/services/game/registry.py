from app.models.enums import GameMode
from app.services.game.errors import ModeNotAvailable
from app.services.game.ladder import LadderRules
from app.services.game.learning import LearningRules
from app.services.game.rules import GameRules

RULES: dict[GameMode, GameRules] = {
    GameMode.LEARNING: LearningRules(),
    GameMode.LADDER: LadderRules(),
}


def get_rules(mode: GameMode, registry: dict[GameMode, GameRules] | None = None) -> GameRules:
    try:
        return (registry or RULES)[mode]
    except KeyError:
        raise ModeNotAvailable(f"mode {mode} is not available") from None
