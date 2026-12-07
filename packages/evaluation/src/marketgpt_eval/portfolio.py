"""Fractional long-only SPY portfolio, valued in USD."""

from __future__ import annotations

from math import isclose, sqrt
from statistics import mean, stdev
from typing import Literal

from marketgpt_contracts import Action
from pydantic import BaseModel, ConfigDict, Field

# Smallest rebalance, as a fraction of equity. Below it a decision keeps the current shares,
# so mark-to-market drift does not generate a stream of tiny, fee-paying trades.
MIN_TRADE = 0.02


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)


class InvalidOutput(ValueError):
    """A model answer that is not a valid allocation. Deterministic: retrying repeats it."""

    def __init__(self, message: str, raw: str | None = None):
        super().__init__(message)
        self.raw = raw


class Allocation(Model):
    action: Action
    target: float = Field(ge=0, le=1)
    direction: Literal["up", "down", "flat"]
    justification: str = Field(min_length=1, max_length=2000)
    evidence: list[str]
    risks: list[str]
    confidence: float | None = Field(default=None, ge=0, le=1)

    def validate_exposure(self, exposure: float):
        """BUY raises and SELL lowers exposure. HOLD keeps the shares; its target is ignored."""
        if self.action == Action.BUY and self.target <= exposure:
            raise ValueError("BUY must increase target exposure")
        if self.action == Action.SELL and self.target >= exposure:
            raise ValueError("SELL must reduce target exposure")


class Account(Model):
    cash: float = Field(ge=0)
    shares: float = Field(default=0, ge=0)
    basis: float = Field(default=0, ge=0)
    realized: float = 0
    fees: float = 0
    slippage: float = 0
    traded: float = 0
    dividends: float = 0

    def equity(self, mark):
        return self.cash + self.shares * mark

    def mark(self, price):
        equity = self.equity(price)
        return dict(
            account=self.model_dump(),
            equity=equity,
            exposure=self.shares * price / equity,
            unrealized=self.shares * (price - self.basis),
        )

    def credit(self, amount):
        """Cash dividend received; `amount` is the total paid on the entitled shares."""
        if not amount:
            return self
        return self.model_copy(
            update={"cash": self.cash + amount, "dividends": self.dividends + amount}
        )

    def fill(self, action, target, opening, fee_bps, slip_bps, min_trade=0.0):
        """Solve target weight after costs, subject to direction and available inventory.

        No trade when the change is smaller than `min_trade` of equity (rebalance band).
        """
        eq = self.equity(opening)
        delta = target * eq - self.shares * opening
        if action == Action.HOLD or (action == Action.BUY) != (delta > 0) or delta == 0:
            return self, None
        if abs(delta) < min_trade * eq:
            return self, None
        sign = 1 if delta > 0 else -1
        price = opening * (1 + sign * slip_bps / 10000)
        unit_fee = price * fee_bps / 10000
        impact = abs(price - opening) + unit_fee
        quantity = delta / (opening + sign * target * impact)
        quantity = max(-self.shares, min(quantity, self.cash / (price + unit_fee)))
        fee = abs(quantity) * unit_fee
        cash = self.cash - quantity * price - fee
        shares = self.shares + quantity
        basis = self.basis
        realized = self.realized
        if quantity > 0:
            basis = (self.basis * self.shares + quantity * price + fee) / shares
        else:
            realized += -quantity * (price - basis) - fee
        result = Account(
            cash=max(0, cash),
            shares=shares,
            basis=basis if shares else 0,
            realized=realized,
            fees=self.fees + fee,
            slippage=self.slippage + abs(quantity * (price - opening)),
            traded=self.traded + abs(quantity * price),
            dividends=self.dividends,
        )
        if not isclose(result.equity(opening), eq - abs(quantity) * impact, abs_tol=1e-8):
            raise ArithmeticError("Fill reconciliation failed")
        return result, dict(
            quantity=quantity, price=price, fee=fee, slippage=abs(quantity * (price - opening))
        )


def metrics(initial, rows):
    values = [initial, *(r["equity"] for r in rows)]
    returns = [b / a - 1 for a, b in zip(values, values[1:], strict=False)]
    peak = initial
    drawdowns = []
    for value in values[1:]:
        peak = max(peak, value)
        drawdowns.append(value / peak - 1)
    last = rows[-1] if rows else {}
    benchmark = last.get("benchmark", initial) / initial - 1
    total = values[-1] / initial - 1
    sigma = stdev(returns) if len(returns) >= 20 else None
    return dict(
        initial=initial,
        final=values[-1],
        total_return=total,
        benchmark_return=benchmark,
        excess=total - benchmark,
        max_drawdown=min(drawdowns, default=0),
        drawdowns=drawdowns,
        returns=returns,
        volatility=sigma * sqrt(252) if sigma is not None else None,
        sharpe=mean(returns) * sqrt(252) / sigma if sigma else None,
        sessions=len(rows),
        accuracy=mean(r["correct"] for r in rows) if rows else None,
        turnover=last.get("account", {}).get("traded", 0) / mean(values),
        fees=last.get("account", {}).get("fees", 0),
        total_costs=last.get("account", {}).get("fees", 0)
        + last.get("account", {}).get("slippage", 0),
        slippage=last.get("account", {}).get("slippage", 0),
        dividends=last.get("account", {}).get("dividends", 0),
    )


def fallback(exposure: float) -> dict:
    """Allocation substituted for an invalid model answer: keep the shares, flag the failure."""
    return Allocation(
        action=Action.HOLD,
        target=min(1.0, max(0.0, exposure)),
        direction="flat",
        justification="Réponse du modèle invalide : position conservée.",
        evidence=[],
        risks=["Sortie du modèle invalide ; la décision n'a pas été appliquée."],
    ).model_dump(mode="json")
