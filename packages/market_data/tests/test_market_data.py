from datetime import date

import pytest
from marketgpt_market_data import compute_indicators, get_market_data
from marketgpt_market_data.indicators import rsi


def test_get_market_data_respects_as_of():
    md = get_market_data("SPY", date(2025, 3, 14))
    assert md.history[-1].date <= md.as_of
    assert 0 <= md.indicators.rsi_14 <= 100


def test_weekend_as_of_uses_last_trading_day():
    md = get_market_data("SPY", date(2025, 3, 16))  # dimanche
    assert md.history[-1].date == date(2025, 3, 14)


def test_rsi_matches_wilder_reference():
    """StockCharts' published Wilder example (their table rounds intermediate averages)."""
    closes = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03]
    closes += [45.61, 46.28, 46.28]
    assert rsi(closes) == pytest.approx(70.53, abs=0.1)
    assert rsi([*closes, 46.00]) == pytest.approx(66.32, abs=0.1)
    assert rsi([*closes, 46.00, 46.03, 46.41, 46.22, 45.64]) == pytest.approx(57.97, abs=0.1)


def test_rsi_all_up_is_100():
    closes = [float(i) for i in range(1, 60)]
    assert compute_indicators(closes).rsi_14 == 100.0
