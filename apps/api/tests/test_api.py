from fastapi.testclient import TestClient
from marketgpt_api.main import app

client = TestClient(app)


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_ask_returns_decision():
    r = client.post("/api/ask", json={"question": "SPY au 2025-03-14, j'achète ou je vends ?"})
    assert r.status_code == 200
    body = r.json()
    assert body["action"] in {"buy", "sell", "hold"}
    assert body["as_of"] == "2025-03-14"
