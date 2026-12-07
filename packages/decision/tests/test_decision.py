from datetime import date

import pytest
from marketgpt_contracts import Action, Query
from marketgpt_decision import DecisionParseError, parse_decision

Q = Query(question="?", as_of=date(2025, 3, 14))


def test_parse_fenced_json():
    raw = '```json\n{"action": "BUY", "confidence": 0.7, "justification": "ok"}\n```'
    d = parse_decision(raw, Q)
    assert d.action is Action.BUY and d.confidence == 0.7


def test_parse_rejects_bad_action():
    with pytest.raises(DecisionParseError):
        parse_decision('{"action": "yolo", "confidence": 0.5, "justification": "x"}', Q)


def test_parse_rejects_no_json():
    with pytest.raises(DecisionParseError):
        parse_decision("je pense qu'il faut acheter", Q)


def test_schema_and_untrusted_news_rule():
    from marketgpt_decision import DECISION_SCHEMA, SYSTEM_PROMPT

    assert DECISION_SCHEMA["properties"]["action"]["enum"] == ["buy", "sell", "hold"]
    assert set(DECISION_SCHEMA["required"]) == {
        "action",
        "confidence",
        "justification",
        "key_factors",
    }
    assert "non vérifiées" in SYSTEM_PROMPT
