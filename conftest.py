"""Doublures de test partagées : les tests tournent hors ligne, sans collecte ni Ollama.

Le code applicatif ne contient plus de données factices. Ici, on écrit un petit CSV de cours et
un fichier d'actualités au format produit par les collecteurs, et on y pointe les modules.
"""

import csv
import json
import math
from datetime import date, datetime, time, timedelta, timezone

import pytest

NEW_YORK = timezone(timedelta(hours=-5))


def _weekdays(start: date, end: date):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


@pytest.fixture(scope="session")
def offline_sources(tmp_path_factory):
    root = tmp_path_factory.mktemp("sources")
    prices = root / "spy_daily.csv"
    with prices.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["session", "Close"])
        for i, d in enumerate(_weekdays(date(2024, 1, 1), date(2026, 12, 31))):
            writer.writerow([d.isoformat(), round(500 + 20 * math.sin(i / 9) + i * 0.05, 2)])
    articles = []
    for i, d in enumerate(_weekdays(date(2025, 1, 1), date(2025, 12, 31))):
        published = datetime.combine(d, time(9, 0), NEW_YORK).isoformat()
        articles.append(
            dict(
                headline=f"Test article {i}",
                source="test",
                published_at=published,
                available_at=published,
                relevance=(0.4, 0.7, 1.0)[i % 3],
                sentiment=0.0,
                summary="",
                url=None,
            )
        )
    news = root / "spy-news.json"
    news.write_text(json.dumps({"articles": articles}), encoding="utf-8")
    return prices, news


@pytest.fixture(autouse=True)
def _offline_sources(offline_sources, monkeypatch):
    prices, news = offline_sources
    monkeypatch.setenv("MARKETGPT_SPY_CSV", str(prices))
    monkeypatch.setenv("MARKETGPT_NEWS_FILE", str(news))
