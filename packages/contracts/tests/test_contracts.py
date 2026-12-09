from datetime import date, datetime

import pytest
from marketgpt_contracts import (
    ChatReply,
    Decision,
    DecisionReply,
    Indicators,
    MarketData,
    MessageReply,
    NewsDigest,
    NewsItem,
    PricePoint,
)
from pydantic import TypeAdapter, ValidationError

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


def test_chat_reply_is_a_decision_or_a_message():
    adapter = TypeAdapter(ChatReply)
    message = adapter.validate_python({"kind": "message", "text": "Bonjour !"})
    assert isinstance(message, MessageReply)
    decision = Decision(
        ticker="SPY",
        as_of=date(2025, 3, 3),
        horizon_days=5,
        action="hold",
        confidence=0.4,
        justification="x",
    )
    dumped = DecisionReply(decision=decision).model_dump(mode="json")
    assert dumped["kind"] == "decision"
    assert isinstance(adapter.validate_python(dumped), DecisionReply)
    with pytest.raises(ValidationError):
        adapter.validate_python({"kind": "message", "text": ""})


def test_decision_without_confidence_names_its_model():
    decision = Decision(
        ticker="SPY",
        as_of=date(2025, 6, 9),
        horizon_days=1,
        action="buy",
        justification="Tendance positive.",
        model="Qwen3-8B fine-tuné (high)",
        notes=["Séance du 6 juin 2025."],
    )
    assert decision.confidence is None
    again = Decision.model_validate_json(decision.model_dump_json())
    assert again == decision
    with pytest.raises(ValidationError):
        Decision(
            ticker="SPY", as_of=date(2025, 6, 9), horizon_days=1, action="buy",
            confidence=1.5, justification="x",
        )  # fmt: skip
