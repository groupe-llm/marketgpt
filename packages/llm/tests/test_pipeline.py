from datetime import date

from marketgpt_contracts import Action
from marketgpt_llm import FakeLLM, answer, parse_query


def test_parse_query_iso_and_fr_dates():
    assert parse_query("SPY au 2025-03-14 ?").as_of == date(2025, 3, 14)
    assert parse_query("SPY le 14/03/2025 ?").as_of == date(2025, 3, 14)


def test_parse_query_horizon():
    assert parse_query("et demain ?", today=date(2025, 1, 2)).horizon_days == 1


def test_end_to_end_with_mocks():
    d = answer("SPY au 2025-03-14, j'achète ou je vends ?", llm=FakeLLM())
    assert d.ticker == "SPY"
    assert d.as_of == date(2025, 3, 14)
    assert d.action in set(Action)
