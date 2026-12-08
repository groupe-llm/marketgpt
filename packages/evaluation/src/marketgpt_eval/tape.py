"""A versioned, local point-in-time feed. Only observations enter the model payload."""

from __future__ import annotations

import hashlib
import json
import os
from bisect import bisect_left, bisect_right
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Literal

import exchange_calendars as xc
from pydantic import AwareDatetime, Field, PrivateAttr, model_serializer, model_validator

from .portfolio import Model
from .profiles import setting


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
    # Cash dividend per share with this session as ex-date: holders at the previous close
    # receive it. Omitted from dumps when zero, so price-only archives keep their digests.
    dividend: float = Field(default=0, ge=0)

    @model_validator(mode="after")
    def check_time(self):
        if self.available_at < times(self.session)[1]:
            raise ValueError("Closing price predates the exchange close")
        return self

    @model_serializer(mode="wrap")
    def _omit_zero_dividend(self, handler):
        data = handler(self)
        if not data.get("dividend"):
            data.pop("dividend", None)
        return data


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


PRICE_ONLY = "raw-price-return-no-splits"
WITH_DIVIDENDS = "price-return-cash-dividends"


class Tape(Model):
    symbol: Literal["SPY"]
    kind: Literal["archive"]
    methodology: Literal["raw-price-return-no-splits", "price-return-cash-dividends"]
    source: str = Field(min_length=1)
    version: str = Field(min_length=1)
    bars: list[Bar] = Field(min_length=2)
    news: list[Article] = []
    forecasts: list[Forecast] = []
    opening: Opening | None = None
    _sessions: list[date] = PrivateAttr(default_factory=list)
    _news: list[Article] = PrivateAttr(default_factory=list)
    _published: list = PrivateAttr(default_factory=list)

    @model_validator(mode="after")
    def ordered(self):
        dates = [b.session for b in self.bars]
        if dates != sessions(dates[0], dates[-1]):
            raise ValueError("Expected one raw bar per consecutive exchange session")
        if self.methodology == PRICE_ONLY and any(b.dividend for b in self.bars):
            raise ValueError("Price-only methodology cannot carry dividends")
        return self

    def model_post_init(self, _context):
        # Indexes for snapshot(): bars are ordered by session; news is sorted once (stable).
        self._sessions = [b.session for b in self.bars]
        self._news = sorted(self.news, key=lambda n: n.published_at)
        self._published = [n.published_at for n in self._news]

    @property
    def dividends(self) -> bool:
        return self.methodology == WITH_DIVIDENDS

    def bar(self, day) -> Bar | None:
        day = date.fromisoformat(day) if isinstance(day, str) else day
        i = bisect_left(self._sessions, day)
        return self.bars[i] if i < len(self.bars) and self.bars[i].session == day else None

    def snapshot(self, day, approved=(), evaluation_start=None):
        day = date.fromisoformat(day) if isinstance(day, str) else day
        cutoff = times(day)[1] + timedelta(minutes=15)
        history = []
        for b in reversed(self.bars[: bisect_right(self._sessions, day)]):
            if b.available_at <= cutoff:
                history.append(b)
                if len(history) == 60:
                    break
        history.reverse()
        if not history or history[-1].session != day:
            raise ValueError("Session close unavailable at decision cutoff")
        lo = bisect_left(self._published, cutoff - timedelta(days=7))
        hi = bisect_right(self._published, cutoff)
        news = [n for n in self._news[lo:hi] if n.available_at <= cutoff]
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
            news=[n.model_dump(mode="json") for n in news[-10:]],
            predictions=[p.model_dump(mode="json") for p in eligible.values()],
        )


@lru_cache(maxsize=4)
def _load(path: str, mtime_ns: int, size: int) -> Tape:
    return Tape.model_validate_json(Path(path).read_bytes())


def tape():
    """The configured archive. Parsed once per file version (path, mtime, size)."""
    path = setting("archive", "MARKETGPT_ARCHIVE")
    if not path:
        raise ValueError("MARKETGPT_ARCHIVE absent : archive horodatée requise")
    resolved = Path(path).resolve()
    stat = resolved.stat()
    feed = _load(str(resolved), stat.st_mtime_ns, stat.st_size)
    # Guardian timestamps must be either attested by the local build (observed) or an
    # explicit, labelled assumption of availability at publication (assumed).
    if (
        feed.news
        and " | News : The Guardian" in feed.source
        and "+observed-news-" not in feed.version
        and "+assumed-news-" not in feed.version
    ):
        raise ValueError("Legacy Guardian timestamps are publisher estimates; rebuild the archive")
    return feed


def approved_models():
    return sorted(set(os.getenv("MARKETGPT_APPROVED_MODELS", "").split()) - {""})
