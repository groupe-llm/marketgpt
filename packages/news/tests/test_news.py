import json
from datetime import date, datetime

from marketgpt_contracts import NewsItem
from marketgpt_news import get_news
from marketgpt_news.api import _fetch_real, _summarize


def test_news_only_before_as_of():
    as_of = date(2025, 3, 14)
    digest = get_news("SPY", as_of)
    assert digest.items
    assert all(i.published_at.date() <= as_of for i in digest.items)


def test_max_items():
    assert len(get_news("SPY", date(2025, 3, 14), max_items=1).items) == 1


def test_summarize_uses_relevance_deduplicates_and_falls_back_to_title():
    items = [
        NewsItem(
            title="Article secondaire",
            source="test",
            published_at=datetime(2025, 6, 12, 9),
            relevance=0.4,
            summary="Les marchés restent prudents. Cette phrase est ignorée.",
        ),
        NewsItem(
            title="Décision de la Fed",
            source="test",
            published_at=datetime(2025, 6, 12, 10),
            relevance=1.0,
            summary="La Fed maintient ses taux. Les investisseurs réagissent.",
        ),
        NewsItem(
            title="Doublon",
            source="test",
            published_at=datetime(2025, 6, 12, 11),
            relevance=0.8,
            summary="  la fed maintient ses taux.  ",
        ),
        NewsItem(
            title="Repli sur le titre",
            source="test",
            published_at=datetime(2025, 6, 12, 12),
            relevance=0.7,
        ),
    ]

    assert _summarize(items) == (
        "La Fed maintient ses taux. Repli sur le titre. Les marchés restent prudents."
    )


def test_fetch_real_filters_availability_window_ticker_and_duplicates(tmp_path, monkeypatch):
    archive = tmp_path / "news.json"
    archive.write_text(
        json.dumps(
            {
                "source": "test",
                "articles": [
                    {
                        "symbol": "SPY",
                        "headline": "Doublon faible",
                        "source": "test",
                        "published_at": "2025-06-08T09:00:00+00:00",
                        "available_at": "2025-06-08T09:00:00+00:00",
                        "url": "https://example.test/duplicate",
                        "relevance": 0.4,
                    },
                    {
                        "symbol": "SPY",
                        "headline": "Doublon pertinent",
                        "source": "test",
                        "published_at": "2025-06-09T09:00:00+00:00",
                        "available_at": "2025-06-09T09:00:00+00:00",
                        "url": "https://example.test/duplicate",
                        "relevance": 0.9,
                    },
                    {
                        "symbol": "SPY",
                        "headline": "Disponible trop tard",
                        "source": "test",
                        "published_at": "2025-06-10T09:00:00+00:00",
                        "available_at": "2025-06-13T09:00:00+00:00",
                        "relevance": 1.0,
                    },
                    {
                        "symbol": "SPY",
                        "headline": "Trop ancien",
                        "source": "test",
                        "published_at": "2025-06-04T09:00:00+00:00",
                        "available_at": "2025-06-04T09:00:00+00:00",
                        "relevance": 1.0,
                    },
                    {
                        "symbol": "QQQ",
                        "headline": "Autre ticker",
                        "source": "test",
                        "published_at": "2025-06-10T09:00:00+00:00",
                        "available_at": "2025-06-10T09:00:00+00:00",
                        "relevance": 1.0,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("MARKETGPT_NEWS_FILE", str(archive))

    items = _fetch_real("spy", date(2025, 6, 12))

    assert [item.title for item in items] == ["Doublon pertinent"]
