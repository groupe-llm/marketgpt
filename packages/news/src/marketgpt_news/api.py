from __future__ import annotations

import json
import os
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from pathlib import Path

from marketgpt_contracts import NewsDigest, NewsItem, use_mock

NEWS_PATH = Path(__file__).resolve().parents[4] / "data" / "news" / "spy-news.json"
WINDOW_DAYS = 7  # même fenêtre que le laboratoire


def uses_real_news() -> bool:
    """Actualités du Guardian si MARKETGPT_NEWS=guardian, sinon on suit MARKETGPT_MOCK."""
    source = os.getenv("MARKETGPT_NEWS", "").strip().lower()
    if source:
        return source == "guardian"
    return not use_mock()


def get_news(ticker: str, as_of: date, max_items: int = 10) -> NewsDigest:
    """Actualités pertinentes pour `ticker`, publiées au plus tard le jour `as_of`."""
    items = _fetch_real(ticker, as_of) if uses_real_news() else _mock_items(ticker, as_of)
    items = sorted(items, key=lambda i: i.relevance, reverse=True)[:max_items]
    return NewsDigest(ticker=ticker, as_of=as_of, items=items, summary=_summarize(items))


def _summarize(items: list[NewsItem]) -> str:
    # TODO @Macéo : vrai résumé (LLM, extractif...) ou passage en RAG.
    return " ".join(f"- {i.title}." for i in items)


@lru_cache(maxsize=2)
def _load_articles(path: str, mtime: float) -> tuple[dict, ...]:
    return tuple(json.loads(Path(path).read_text(encoding="utf-8"))["articles"])


def _fetch_real(ticker: str, as_of: date) -> list[NewsItem]:
    """Articles du Guardian disponibles au plus tard le jour `as_of`, sur les 7 derniers jours.

    Fichier produit par `python -m marketgpt_news.collect build`.
    """
    if ticker.upper() != "SPY":
        raise ValueError(f"Seul SPY est couvert, reçu {ticker}")
    path = Path(os.getenv("MARKETGPT_NEWS_FILE", NEWS_PATH))
    if not path.exists():
        raise FileNotFoundError(
            f"{path} absent : lancer `python -m marketgpt_news.collect fetch` puis `build`"
        )
    start = as_of - timedelta(days=WINDOW_DAYS)
    items = []
    for a in _load_articles(str(path), path.stat().st_mtime):
        available = datetime.fromisoformat(a["available_at"]).date()
        if start <= available <= as_of:
            items.append(
                NewsItem(
                    title=a["headline"],
                    source=a["source"],
                    published_at=datetime.fromisoformat(a["published_at"]),
                    url=a.get("url"),
                    summary=a.get("summary", ""),
                    relevance=a["relevance"],
                    sentiment=a.get("sentiment"),
                )
            )
    # À pertinence égale, les plus récents d'abord (le tri par pertinence est stable).
    return sorted(items, key=lambda i: i.published_at, reverse=True)


def _mock_items(ticker: str, as_of: date) -> list[NewsItem]:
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
    ]
