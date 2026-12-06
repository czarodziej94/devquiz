from enum import StrEnum


class QuestionStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    RETIRED = "retired"


class QuestionSource(StrEnum):
    AI = "ai"
    MANUAL = "manual"


class GameMode(StrEnum):
    LEARNING = "learning"
    LADDER = "ladder"


class SessionStatus(StrEnum):
    ACTIVE = "active"
    FINISHED = "finished"
    ABANDONED = "abandoned"


class Lifeline(StrEnum):
    FIFTY_FIFTY = "fifty_fifty"
    SWAP = "swap"
