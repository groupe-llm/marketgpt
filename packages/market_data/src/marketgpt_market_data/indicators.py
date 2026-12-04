"""Indicateurs techniques calculés à partir d'une liste de clôtures (la plus récente en dernier).

Implémentation de base en pur Python.
TODO @Thomas : vérifier / remplacer (pandas, RSI de Wilder...).
"""

from __future__ import annotations

import math
from statistics import fmean, pstdev

from marketgpt_contracts import Indicators

MIN_HISTORY = 51  # il faut 50 clôtures + 1 pour la SMA 50 et les rendements


def simple_return(closes: list[float], n: int) -> float:
    return closes[-1] / closes[-1 - n] - 1


def sma(closes: list[float], n: int) -> float:
    return fmean(closes[-n:])


def volatility(closes: list[float], n: int = 20) -> float:
    rets = [closes[i] / closes[i - 1] - 1 for i in range(len(closes) - n, len(closes))]
    return pstdev(rets) * math.sqrt(252)


def rsi(closes: list[float], n: int = 14) -> float:
    deltas = [closes[i] - closes[i - 1] for i in range(len(closes) - n, len(closes))]
    gain = sum(d for d in deltas if d > 0) / n
    loss = sum(-d for d in deltas if d < 0) / n
    if loss == 0:
        return 100.0
    return 100 - 100 / (1 + gain / loss)


def compute_indicators(closes: list[float]) -> Indicators:
    if len(closes) < MIN_HISTORY:
        raise ValueError(f"Il faut au moins {MIN_HISTORY} clôtures, reçu {len(closes)}")
    return Indicators(
        return_1d=simple_return(closes, 1),
        return_5d=simple_return(closes, 5),
        return_20d=simple_return(closes, 20),
        sma_20=sma(closes, 20),
        sma_50=sma(closes, 50),
        volatility_20d=volatility(closes, 20),
        rsi_14=rsi(closes, 14),
    )
