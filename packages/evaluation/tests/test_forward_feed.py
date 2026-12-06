from datetime import timedelta

import pandas as pd
import pytest
from marketgpt_eval.forward import update_prices
from marketgpt_eval.tape import tape, times


def test_prospective_open_close_and_retry():
    feed = tape("fixture")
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
