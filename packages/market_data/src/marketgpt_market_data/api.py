from __future__ import annotations

from datetime import date, timedelta

from marketgpt_contracts import MarketData, PricePoint, use_mock

from . import mock
from .indicators import compute_indicators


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
        source="mock" if use_mock() else "real",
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
    if use_mock():
        return mock.synthetic_series(ticker, end)
    return _load_real_series(ticker, end)


def _load_real_series(ticker: str, end: date) -> list[tuple[date, float]]:
    # TODO @Thomas : choisir l'API (yfinance, Stooq, Alpha Vantage...), mettre en cache
    # localement (data/cache/), et renvoyer [(date, close), ...] trié par date croissante.
    raise NotImplementedError("Source de données réelle pas encore branchée (tâche 1)")
