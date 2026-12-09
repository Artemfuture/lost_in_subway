from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Login(Input):
    username: str = Field(min_length=2, max_length=60)
    password: str = Field(min_length=8, max_length=200)


class RequestCreate(Input):
    description: str = Field(min_length=8, max_length=1200)
    lost_from: date
    lost_to: date
    station_id: str | None = Field(default=None, min_length=1, max_length=50)

    @model_validator(mode="after")
    def dates(self):
        today = datetime.now(ZoneInfo("Europe/Moscow")).date()
        if self.lost_to < self.lost_from:
            raise ValueError("Конец интервала не может быть раньше начала")
        if self.lost_to > today:
            raise ValueError("Дата потери не может быть в будущем")
        return self


class RequestEdit(RequestCreate):
    version: int = Field(ge=1)


class Version(Input):
    version: int = Field(ge=1)


class ItemCreate(Input):
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=8, max_length=1200)
    control_details: str = Field(min_length=5, max_length=1200)
    found_date: date | None = None
    station_id: str | None = Field(default=None, min_length=1, max_length=50)
    storage_location: str = Field(min_length=3, max_length=160)

    @model_validator(mode="after")
    def dates(self):
        if self.found_date and self.found_date > datetime.now(ZoneInfo("Europe/Moscow")).date():
            raise ValueError("Дата находки не может быть в будущем")
        return self


class CandidateAction(Input):
    action: Literal["review", "reject", "confirm", "reserve", "issue"]
    note: str = Field(default="", max_length=1200)


class Clarification(Input):
    message: str = Field(min_length=8, max_length=800)
