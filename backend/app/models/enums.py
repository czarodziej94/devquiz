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
    REVIEW = "review"


class SessionStatus(StrEnum):
    ACTIVE = "active"
    FINISHED = "finished"
    ABANDONED = "abandoned"


class Lifeline(StrEnum):
    FIFTY_FIFTY = "fifty_fifty"
    SWAP = "swap"


class EntitlementResource(StrEnum):
    CATEGORY = "category"


class EntitlementSource(StrEnum):
    POINTS = "points"
    PURCHASE = "purchase"
    PROMO = "promo"


class ReportReason(StrEnum):
    WRONG_ANSWER = "wrong_answer"
    UNCLEAR = "unclear"
    OUTDATED = "outdated"
    TYPO = "typo"
    OTHER = "other"


class ReportStatus(StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"
