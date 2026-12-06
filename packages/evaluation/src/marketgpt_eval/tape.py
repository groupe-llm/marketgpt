"""A versioned, local point-in-time feed. Only observations enter the model payload."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Literal

import exchange_calendars as xc
from pydantic import AwareDatetime, Field, model_validator

from .portfolio import Model


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@lru_cache
def calendar():
    return xc.get_calendar("XNYS")


def sessions(start, end):
    return [s.date() for s in calendar().sessions_in_range(str(start), str(end))]


def times(day):
    cal = calendar()
    return cal.session_open(str(day)).to_pydatetime(), cal.session_close(str(day)).to_pydatetime()


class Bar(Model):
    session: date
    open: float = Field(gt=0)
    close: float = Field(gt=0)
    available_at: AwareDatetime

    @model_validator(mode="after")
    def check_time(self):
        if self.available_at < times(self.session)[1]:
            raise ValueError("Closing price predates the exchange close")
        return self


class Article(Model):
    symbol: Literal["SPY"]
    headline: str
    source: str
    published_at: AwareDatetime
    available_at: AwareDatetime
    summary: str = ""
    url: str | None = None
    sentiment: float | None = Field(None, ge=-1, le=1)
    relevance: float | None = Field(None, ge=0, le=1)

    @model_validator(mode="after")
    def check_time(self):
        if self.available_at < self.published_at:
            raise ValueError("Article availability precedes publication")
        return self


class Forecast(Model):
    family: Literal["MLP", "Transformer"]
    artifact_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    version: str
    session: date
    fit_until: AwareDatetime
    features_until: AwareDatetime
    available_at: AwareDatetime
    horizon: Literal["next-session-close"]
    predicted_close_usd: float = Field(gt=0)


class Opening(Model):
    session: date
    price: float = Field(gt=0)
    available_at: AwareDatetime

    @model_validator(mode="after")
    def check_time(self):
        if self.available_at < times(self.session)[0]:
            raise ValueError("Opening print predates exchange open")
        return self


class Tape(Model):
    symbol: Literal["SPY"]
    kind: Literal["fixture", "archive"]
    methodology: Literal["raw-price-return-no-splits"]
    source: str = Field(min_length=1)
    version: str = Field(min_length=1)
    bars: list[Bar] = Field(min_length=2)
    news: list[Article] = []
    forecasts: list[Forecast] = []
    opening: Opening | None = None

    @model_validator(mode="after")
    def ordered(self):
        dates = [b.session for b in self.bars]
        if dates != sessions(dates[0], dates[-1]):
            raise ValueError("Expected one raw bar per consecutive exchange session")
        return self

    def snapshot(self, day, approved=(), evaluation_start=None):
        cutoff = times(day)[1] + timedelta(minutes=15)
        history = [b for b in self.bars if b.session <= day and b.available_at <= cutoff][-60:]
        if not history or history[-1].session != day:
            raise ValueError("Session close unavailable at decision cutoff")
        news = [
            n
            for n in self.news
            if cutoff - timedelta(days=7) <= n.published_at and n.available_at <= cutoff
        ]
        fit_session = calendar().date_to_session(str(evaluation_start or day), direction="next")
        fit_boundary = times(fit_session.date())[0]
        eligible = {
            p.family: p
            for p in sorted(self.forecasts, key=lambda p: p.available_at)
            if p.session == day
            and p.artifact_sha256 in approved
            and p.fit_until < fit_boundary
            and p.fit_until <= p.features_until
            and p.features_until <= p.available_at <= cutoff
        }
        return dict(
            instrument=self.symbol,
            cutoff=cutoff.isoformat(),
            source=self.source,
            version=self.version,
            kind=self.kind,
            history=[b.model_dump(mode="json") for b in history],
            news=[
                n.model_dump(mode="json") for n in sorted(news, key=lambda n: n.published_at)[-10:]
            ],
            predictions=[p.model_dump(mode="json") for p in eligible.values()],
        )


def tape(kind):
    if kind == "archive":
        path = os.getenv("MARKETGPT_ARCHIVE")
        if not path:
            raise ValueError("MARKETGPT_ARCHIVE absent : archive horodatée requise")
        feed = Tape.model_validate_json(Path(path).read_bytes())
        if feed.kind != "archive":
            raise ValueError("Scientific runs require archive data")
        if (
            feed.news
            and " | News : The Guardian" in feed.source
            and "+observed-news-" not in feed.version
        ):
            raise ValueError(
                "Legacy Guardian timestamps are publisher estimates; rebuild the archive"
            )
        return feed
    days = sessions(date(2025, 6, 2), date(2025, 6, 13))
    bars = [
        Bar(
            session=d,
            open=100 + i,
            close=100 + i + (1 if i % 2 else -0.5),
            available_at=times(d)[1],
        )
        for i, d in enumerate(days)
    ]
    return Tape(
        symbol="SPY",
        kind="fixture",
        methodology="raw-price-return-no-splits",
        source="Série pédagogique synthétique",
        version="fixture-1",
        bars=bars,
    )


def approved_models():
    return sorted(set(os.getenv("MARKETGPT_APPROVED_MODELS", "").split()) - {""})


def archive_article(item):
    """Adapt Macéo's normalized NewsItem or ScoredNews without importing his feature branch."""
    raw = getattr(item, "item", item)
    values = {
        key: getattr(raw, key) for key in ("symbol", "published_at", "available_at", "headline")
    }
    return Article(
        **values,
        source=raw.source or raw.provider_id,
        summary=raw.summary or "",
        url=raw.url,
        sentiment=item.sentiment.value if raw is not item else None,
    )
