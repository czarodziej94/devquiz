from pydantic import BaseModel


class TrackOut(BaseModel):
    slug: str
    name: str


class CategoryOut(BaseModel):
    slug: str
    name: str
    # Approved questions available in the default locale.
    question_count: int
    # Not locked and has enough approved questions to start a learning session.
    playable: bool
