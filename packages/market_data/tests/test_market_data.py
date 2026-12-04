from datetime import date

from marketgpt_market_data import compute_indicators, get_forward_return, get_market_data


def test_get_market_data_respects_as_of():
    md = get_market_data("SPY", date(2025, 3, 14))
    assert md.history[-1].date <= md.as_of
    assert 0 <= md.indicators.rsi_14 <= 100


def test_weekend_as_of_uses_last_trading_day():
    md = get_market_data("SPY", date(2025, 3, 16))  # dimanche
    assert md.history[-1].date == date(2025, 3, 14)


def test_forward_return_is_finite():
    r = get_forward_return("SPY", date(2025, 3, 14), 5)
    assert -0.5 < r < 0.5


def test_rsi_all_up_is_100():
    closes = [float(i) for i in range(1, 60)]
    assert compute_indicators(closes).rsi_14 == 100.0
