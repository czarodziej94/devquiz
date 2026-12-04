from app.models.enums import GameMode
from app.services.game.errors import ModeNotAvailable
from app.services.game.learning import LearningRules
from app.services.game.rules import GameRules

# LadderRules is registered here in stage 4.
RULES: dict[GameMode, GameRules] = {
    GameMode.LEARNING: LearningRules(),
}


def get_rules(mode: GameMode, registry: dict[GameMode, GameRules] | None = None) -> GameRules:
    try:
        return (registry or RULES)[mode]
    except KeyError:
        raise ModeNotAvailable(f"mode {mode} is not available") from None
