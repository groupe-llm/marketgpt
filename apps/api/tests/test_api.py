import json

import pytest
from fastapi.testclient import TestClient
from marketgpt_api.main import app

client = TestClient(app)


class _Hold:
    """Doublure d'Ollama : décision fixe, pas de classification d'intention."""

    def complete(self, messages):
        return json.dumps({"action": "hold", "confidence": 0.5, "justification": "test"})


@pytest.fixture(autouse=True)
def _no_ollama(monkeypatch):
    import marketgpt_llm.pipeline as pipeline

    monkeypatch.setattr(pipeline, "get_client", lambda: _Hold())


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_ask_returns_decision():
    r = client.post("/api/ask", json={"question": "SPY au 2025-03-14, j'achète ou je vends ?"})
    assert r.status_code == 200
    body = r.json()
    assert body["action"] in {"buy", "sell", "hold"}
    assert body["as_of"] == "2025-03-14"


def test_chat_returns_a_decision():
    r = client.post("/api/chat", json={"question": "SPY au 2025-03-14, j'achète ou je vends ?"})
    assert r.status_code == 200
    body = r.json()
    assert body["kind"] == "decision" and body["decision"]["as_of"] == "2025-03-14"


def test_missing_price_file_is_a_503_with_its_reason(monkeypatch, tmp_path):
    monkeypatch.setenv("MARKETGPT_SPY_CSV", str(tmp_path / "absent.csv"))
    r = client.post("/api/chat", json={"question": "SPY au 2025-03-14 ?"})
    assert r.status_code == 503 and "marketgpt_market_data.collect" in r.json()["detail"]


class _Greeting:
    """Faux client « à la Ollama » qui classe tout message comme hors sujet."""

    def complete_json(self, messages, schema):
        return '{"intention": "hors_sujet", "ticker": "SPY", "as_of": "", "horizon_days": 0}'

    def complete(self, messages):
        raise AssertionError("aucune décision ne doit être demandée pour un message hors sujet")


class _Down:
    def complete(self, messages):
        from marketgpt_llm import LLMUnavailableError

        raise LLMUnavailableError("Ollama injoignable à http://localhost:11434")


def test_chat_returns_a_message_for_off_topic_questions(monkeypatch):
    import marketgpt_llm.pipeline as pipeline

    monkeypatch.setattr(pipeline, "get_client", lambda: _Greeting())
    r = client.post("/api/chat", json={"question": "Hello"})
    assert r.status_code == 200
    body = r.json()
    assert body["kind"] == "message" and "S&P 500" in body["text"]


def test_unreachable_llm_is_a_503_with_its_reason(monkeypatch):
    import marketgpt_llm.pipeline as pipeline

    monkeypatch.setattr(pipeline, "get_client", lambda: _Down())
    for route in ("/api/chat", "/api/ask"):
        r = client.post(route, json={"question": "SPY au 2025-03-14 ?"})
        assert r.status_code == 503 and "injoignable" in r.json()["detail"]
