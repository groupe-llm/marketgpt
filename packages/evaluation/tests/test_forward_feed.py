from datetime import date, timedelta

import pandas as pd
import pytest
from marketgpt_eval.forward import update_prices
from marketgpt_eval.tape import Bar, Tape, sessions, times


def test_prospective_open_close_and_retry():
    bars = [
        Bar(session=d, open=100 + i, close=101 + i, available_at=times(d)[1])
        for i, d in enumerate(sessions(date(2025, 6, 2), date(2025, 6, 13)))
    ]
    feed = Tape(
        symbol="SPY",
        kind="archive",
        methodology="raw-price-return-no-splits",
        source="test double",
        version="test-1",
        bars=bars,
    )
    day = feed.bars[-1].session + timedelta(days=3)
    start, close = times(day)
    frame = pd.DataFrame([{"Open": 110, "Close": 111, "Stock Splits": 0}], index=[day])
    opened = update_prices(feed, frame, start)
    assert opened.opening.price == 110 and opened.bars == feed.bars
    seen = close + timedelta(minutes=11)
    closed = update_prices(opened, frame, seen)
    assert closed.bars[-1].available_at == seen
    assert closed.snapshot(day)["history"][-1]["close"] == 111
    assert update_prices(closed, frame, seen) == closed
    late = update_prices(opened, frame, close + timedelta(hours=2))
    with pytest.raises(ValueError, match="unavailable"):
        late.snapshot(day)
    frame["Open"] = 109
    with pytest.raises(ValueError, match="revised"):
        update_prices(opened, frame, seen)
    frame["Stock Splits"] = 2
    with pytest.raises(ValueError, match="split"):
        update_prices(opened, frame, seen)
