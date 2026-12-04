from __future__ import annotations

from datetime import date, datetime, time, timedelta

from marketgpt_contracts import NewsDigest, NewsItem, use_mock


def get_news(ticker: str, as_of: date, max_items: int = 10) -> NewsDigest:
    """Actualités pertinentes pour `ticker`, publiées au plus tard le jour `as_of`."""
    items = _mock_items(ticker, as_of) if use_mock() else _fetch_real(ticker, as_of)
    items = sorted(items, key=lambda i: i.relevance, reverse=True)[:max_items]
    return NewsDigest(ticker=ticker, as_of=as_of, items=items, summary=_summarize(items))


def _summarize(items: list[NewsItem]) -> str:
    # TODO @Macéo : vrai résumé (LLM, extractif...) ou passage en RAG.
    return " ".join(f"- {i.title}." for i in items)


def _fetch_real(ticker: str, as_of: date) -> list[NewsItem]:
    # TODO @Macéo : source(s) d'articles, dédoublonnage, filtre date (≤ as_of !) et pertinence.
    raise NotImplementedError("Source d'actualités réelle pas encore branchée (tâche 2)")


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
