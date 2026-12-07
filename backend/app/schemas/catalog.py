from pydantic import BaseModel


class TrackOut(BaseModel):
    slug: str
    name: str


class CategoryOut(BaseModel):
    slug: str
    name: str
    # Approved questions available in the default locale.
    question_count: int
    # Locked for the caller: the category needs an entitlement they do not have (anonymous
    # callers see every locked category as locked).
    locked: bool
    # Permanent points that unlock it; null when points cannot unlock it.
    unlock_points: int | None
    # Not locked for the caller and has enough approved questions to start a learning session.
    playable: bool
