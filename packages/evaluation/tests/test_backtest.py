from datetime import date

from marketgpt_contracts import Action, Decision, Query
from marketgpt_eval import run_backtest, trading_dates


def always(action: Action):
    def decide(q: Query) -> Decision:
        return Decision(
            ticker=q.ticker, as_of=q.as_of, horizon_days=q.horizon_days,
            action=action, confidence=1, justification="test",
        )
    return decide


def test_always_buy_equals_buy_and_hold():
    dates = trading_dates(date(2025, 1, 6), date(2025, 3, 28), every=5)
    model, bh, _ = run_backtest(always(Action.BUY), dates)
    assert model.cumulative_return == bh.cumulative_return


def test_known_returns():
    returns = iter([0.10, -0.10])
    results = run_backtest(
        always(Action.SELL), [date(2025, 1, 6), date(2025, 1, 13)],
        forward_return_fn=lambda *_: next(returns),
    )
    model = results[0]
    assert model.hit_rate == 0.5
    assert abs(model.cumulative_return - (0.9 * 1.1 - 1)) < 1e-12
