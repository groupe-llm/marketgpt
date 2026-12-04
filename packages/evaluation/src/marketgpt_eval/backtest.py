"""Backtest simple : à chaque date, on prend une position pendant `horizon_days` jours.

Position : buy = +1 (long), hold = 0 (rien), sell = -1 (short).
Les dates sont espacées de `horizon_days` pour que les périodes ne se chevauchent pas.

TODO @Saad : choisir les métriques finales (Sharpe, drawdown, matrice de confusion...),
tester sur des dates APRÈS la date de coupure du LLM choisi.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from marketgpt_contracts import Action, Decision, Query
from marketgpt_market_data import get_forward_return

POSITION = {Action.BUY: 1, Action.HOLD: 0, Action.SELL: -1}
HOLD_BAND = 0.005  # "hold" est jugé correct si |rendement| < 0.5 %


@dataclass
class StrategyResult:
    name: str
    n: int
    hit_rate: float
    cumulative_return: float


def trading_dates(start: date, end: date, every: int) -> list[date]:
    """Un jour ouvré sur `every` entre start et end."""
    days, d = [], start
    while d <= end:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days[::every]


def _is_hit(position: int, ret: float) -> bool:
    if position == 0:
        return abs(ret) < HOLD_BAND
    return position * ret > 0


def _score(name: str, positions: list[int], returns: list[float]) -> StrategyResult:
    hits = sum(_is_hit(p, r) for p, r in zip(positions, returns, strict=True))
    equity = 1.0
    for p, r in zip(positions, returns, strict=True):
        equity *= 1 + p * r
    n = len(returns)
    return StrategyResult(name, n, hits / n if n else 0.0, equity - 1)


def run_backtest(
    decide_fn: Callable[[Query], Decision],
    dates: Iterable[date],
    ticker: str = "SPY",
    horizon_days: int = 5,
    seed: int = 0,
    forward_return_fn: Callable[[str, date, int], float] = get_forward_return,
) -> list[StrategyResult]:
    rng = random.Random(seed)
    model, returns = [], []
    for d in dates:
        q = Query(question="backtest", ticker=ticker, as_of=d, horizon_days=horizon_days)
        model.append(POSITION[decide_fn(q).action])
        returns.append(forward_return_fn(ticker, d, horizon_days))

    n = len(returns)
    return [
        _score("modèle", model, returns),
        _score("buy & hold", [1] * n, returns),
        _score("hasard", [rng.choice([1, 0, -1]) for _ in range(n)], returns),
    ]


def format_report(results: list[StrategyResult]) -> str:
    lines = [f"{'stratégie':<12} {'n':>4} {'hit rate':>9} {'rendement cumulé':>17}"]
    for r in results:
        lines.append(f"{r.name:<12} {r.n:>4} {r.hit_rate:>9.1%} {r.cumulative_return:>17.2%}")
    return "\n".join(lines)
