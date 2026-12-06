from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from marketgpt_contracts import NewsDigest, NewsItem

WINDOW_DAYS = 7

def get_news(ticker: str, as_of: date, max_items: int = 10) -> NewsDigest:
    """Actualités pertinentes pour `ticker`, publiées au plus tard le jour `as_of`."""
    items = _fetch_real(ticker, as_of)
    items = sorted(items, key=lambda i: i.relevance, reverse=True)[:max_items]
    return NewsDigest(ticker=ticker, as_of=as_of, items=items, summary=_summarize(items))


def _summarize(items: list[NewsItem]) -> str:
    """Build a compact, deterministic extractive digest for prompt context."""
    if not items:
        return ""

    snippets: list[str] = []
    seen: set[str] = set()
    for item in sorted(items, key=lambda item: item.relevance, reverse=True):
        text = (item.summary or item.title).strip()
        if not text:
            continue
        sentence = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0].strip()
        key = " ".join(sentence.casefold().split())
        if key and key not in seen:
            seen.add(key)
            snippets.append(sentence.rstrip(".?!") + ".")
        if len(snippets) == 3:
            break

    return " ".join(snippets)


def _fetch_real(ticker: str, as_of: date) -> list[NewsItem]:
    """Read the collected news archive without exposing articles from the future."""
    # Articles are fetched until 7 days before the `as_of` date,
    # This frametime can be adjusted with the "WINDOW_DAYS" global variable.

    path = Path(
        os.getenv(
            "MARKETGPT_NEWS_FILE",
            Path(__file__).resolve().parents[4] / "data" / "news" / "spy-news.json",
        )
    )
    payload = json.loads(path.read_text(encoding="utf-8"))
    source = payload.get("source", "The Guardian")
    normalized_ticker = ticker.strip().upper()
    unique: dict[str, NewsItem] = {}

    start = as_of - timedelta(days=WINDOW_DAYS)
    for article in payload.get("articles", []):
        if not isinstance(article, dict):
            continue
        symbol = article.get("symbol")
        if symbol and str(symbol).strip().upper() != normalized_ticker:
            continue
        try:
            published_at = datetime.fromisoformat(
                str(article["published_at"]).replace("Z", "+00:00"))
            available_at = datetime.fromisoformat(
                str(article["available_at"]).replace("Z", "+00:00"))
            if not start <= available_at.date() <= as_of:
                continue
            item = NewsItem(
                title=str(article.get("headline") or article["title"]),
                source=str(article.get("source") or source),
                published_at=published_at,
                url=article.get("url"),
                summary=str(article.get("summary") or ""),
                relevance=float(article.get("relevance", 0.0)),
                sentiment=article.get("sentiment"),
            )
        except (KeyError, TypeError, ValueError):
            continue

        key = item.url or "\x1f".join(
            (item.title.casefold().strip(), 
             item.source.casefold().strip(), 
             item.published_at.date().isoformat()
            )
        )
        previous = unique.get(key)
        if previous is None or item.relevance > previous.relevance:
            unique[key] = item

    return sorted(unique.values(), key=lambda item: item.published_at,)


"""def _mock_items(ticker: str, as_of: date) -> list[NewsItem]:
    def at(days_before: int) -> datetime:
        return datetime.combine(as_of - timedelta(days=days_before), time(9, 0))

    return [
        NewsItem(
            title=f"{ticker} : les marchés attendent la prochaine décision de la Fed",
            source="mock",
            published_at=at(0),
            relevance=0.9,
            sentiment=0.0,
        ),
        NewsItem(
            title="Inflation américaine légèrement sous les attentes",
            source="mock",
            published_at=at(2),
            relevance=0.7,
            sentiment=0.3,
        ),
        NewsItem(
            title="Résultats trimestriels mitigés dans la tech",
            source="mock",
            published_at=at(4),
            relevance=0.5,
            sentiment=-0.2,
        ),
    ]"""
