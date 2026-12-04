"""Public observation shape for both team modules and archived experiments."""

from datetime import date, datetime
from typing import Literal

from marketgpt_eval.tape import Forecast
from pydantic import BaseModel


class Price(BaseModel):
    session: date
    close: float
    open: float | None = None
    available_at: datetime | None = None


class Story(BaseModel):
    headline: str
    source: str
    published_at: datetime
    available_at: datetime | None = None
    summary: str
    url: str | None = None
    sentiment: float | None = None
    relevance: float | None = None


class Observation(BaseModel):
    instrument: Literal["SPY"]
    cutoff: str
    source: str
    version: str | None = None
    kind: Literal["fixture", "archive", "team"]
    history: list[Price]
    news: list[Story]
    predictions: list[Forecast]
    indicators: dict[str, float] | None = None
    issues: list[str] = []
