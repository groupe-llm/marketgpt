from __future__ import annotations

import csv
import os
from datetime import date, timedelta
from pathlib import Path

from marketgpt_contracts import MarketData, PricePoint, use_mock

from . import mock
from .indicators import compute_indicators

CSV_PATH = Path(__file__).resolve().parents[4] / "data" / "raw" / "spy_daily.csv"


def uses_real_prices() -> bool:
    """Cours réels si MARKETGPT_MARKET_DATA=yahoo, sinon on suit MARKETGPT_MOCK.

    Permet d'utiliser les vrais cours SPY alors que les actualités restent synthétiques.
    """
    source = os.getenv("MARKETGPT_MARKET_DATA", "").strip().lower()
    if source:
        return source == "yahoo"
    return not use_mock()


def get_market_data(ticker: str, as_of: date, lookback: int = 60) -> MarketData:
    """État de l'indice et indicateurs, en n'utilisant QUE les données ≤ as_of."""
    series = [(d, c) for d, c in _load_series(ticker, as_of) if d <= as_of]
    closes = [c for _, c in series]
    return MarketData(
        ticker=ticker,
        as_of=as_of,
        close=closes[-1],
        indicators=compute_indicators(closes),
        history=[PricePoint(date=d, close=c) for d, c in series[-lookback:]],
        source="yahoo" if uses_real_prices() else "mock",
    )


def get_forward_return(ticker: str, as_of: date, horizon_days: int) -> float:
    """Rendement réalisé entre as_of et as_of + horizon_days jours de bourse.

    ⚠ Regarde le futur : réservé à l'ÉVALUATION (tâche 5), jamais au pipeline de décision.
    """
    end = as_of + timedelta(days=horizon_days * 2 + 10)
    series = _load_series(ticker, end)
    idx = max(i for i, (d, _) in enumerate(series) if d <= as_of)
    if idx + horizon_days >= len(series):
        raise ValueError(f"Pas assez de données après {as_of} pour un horizon de {horizon_days}j")
    return series[idx + horizon_days][1] / series[idx][1] - 1


def _load_series(ticker: str, end: date) -> list[tuple[date, float]]:
    if uses_real_prices():
        return _load_real_series(ticker, end)
    return mock.synthetic_series(ticker, end)


def _load_real_series(ticker: str, end: date) -> list[tuple[date, float]]:
    """Clôtures brutes Yahoo lues dans le CSV produit par `marketgpt_market_data.collect`."""
    if ticker.upper() != "SPY":
        raise ValueError(f"Seul SPY est collecté, reçu {ticker}")
    path = Path(os.getenv("MARKETGPT_SPY_CSV", CSV_PATH))
    if not path.exists():
        raise FileNotFoundError(
            f"{path} absent : lancer `uv run python -m marketgpt_market_data.collect`"
        )
    with path.open(newline="", encoding="utf-8") as f:
        rows = [(date.fromisoformat(r["session"]), float(r["Close"])) for r in csv.DictReader(f)]
    return [(d, c) for d, c in rows if d <= end]
