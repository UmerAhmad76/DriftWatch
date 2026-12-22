from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, str_strip_whitespace=True
    )


Number = Annotated[float, Field(ge=-1e9, le=1e9)]
Name = Annotated[str, Field(pattern="^[a-zA-Z][a-zA-Z0-9_.-]{0,62}$")]


class Event(Input):
    id: str = Field(min_length=1, max_length=100)
    features: dict[Name, Number | None]
    score: Number | None = None
    label: Number | None = None
