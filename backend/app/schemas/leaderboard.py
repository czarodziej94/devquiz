from datetime import datetime

from pydantic import BaseModel


class LeaderboardEntryOut(BaseModel):
    rank: int
    # The only player data exposed publicly: never the e-mail.
    display_name: str
    score: int
    finished_at: datetime


class LeaderboardOut(BaseModel):
    scope: str
    # "YYYY-MM" for the season board, null for all-time.
    season: str | None
    entries: list[LeaderboardEntryOut]
    has_more: bool
    limit: int
    offset: int
