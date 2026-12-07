from __future__ import annotations

import csv
import os
from datetime import date
from pathlib import Path

from marketgpt_contracts import MarketData, PricePoint

from .indicators import compute_indicators

CSV_PATH = Path(__file__).resolve().parents[4] / "data" / "raw" / "spy_daily.csv"


def get_market_data(ticker: str, as_of: date, lookback: int = 60) -> MarketData:
    """État de l'indice et indicateurs, en n'utilisant QUE les données ≤ as_of."""
    series = [(d, c) for d, c in _load_series(ticker, as_of) if d <= as_of]
    if not series:
        raise ValueError(f"Aucune clôture {ticker} disponible au {as_of}")
    closes = [c for _, c in series]
    return MarketData(
        ticker=ticker,
        as_of=as_of,
        close=closes[-1],
        indicators=compute_indicators(closes),
        history=[PricePoint(date=d, close=c) for d, c in series[-lookback:]],
        source="yahoo",
    )


def _load_series(ticker: str, end: date) -> list[tuple[date, float]]:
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
