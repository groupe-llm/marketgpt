from datetime import date, datetime

import pytest
from marketgpt_contracts import Indicators, MarketData, NewsDigest, NewsItem, PricePoint
from pydantic import ValidationError

IND = Indicators(
    return_1d=0, return_5d=0, return_20d=0, sma_20=1, sma_50=1, volatility_20d=0.1, rsi_14=50
)


def test_market_data_rejects_future_prices():
    with pytest.raises(ValidationError, match="Fuite du futur"):
        MarketData(
            ticker="SPY",
            as_of=date(2025, 3, 3),
            close=500,
            indicators=IND,
            history=[PricePoint(date=date(2025, 3, 4), close=501)],
            source="test",
        )


def test_news_rejects_future_articles():
    with pytest.raises(ValidationError, match="Fuite du futur"):
        NewsDigest(
            ticker="SPY",
            as_of=date(2025, 3, 3),
            items=[NewsItem(title="x", source="t", published_at=datetime(2025, 3, 5, 9))],
        )
