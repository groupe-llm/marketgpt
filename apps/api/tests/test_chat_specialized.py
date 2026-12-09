"""Chat en mode Qwen fine-tuné, sans GPU : l'inférence est scriptée par la fixture du lab.

La fixture (packages/evaluation/tests/test_experiment_workspace.py) installe une archive
synthétique de janvier à avril 2025 (entraînement en janvier, validation en février, test en
mars-avril) et remplace l'inférence par la règle du professeur.
"""

import importlib.util
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from marketgpt_api import specialized
from marketgpt_api.main import app
from marketgpt_eval.store import lock
from marketgpt_eval.training import runtime

ROOT = Path(__file__).resolve().parents[3]
ADAPTER = "b0b7ce7e" + "0" * 56
client = TestClient(app)


def _install_fixture():
    path = ROOT / "packages/evaluation/tests/test_experiment_workspace.py"
    spec = importlib.util.spec_from_file_location("workspace_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.install_fixture


@pytest.fixture
def study(tmp_path, monkeypatch):
    _install_fixture()(tmp_path, monkeypatch)
    identities = {v: {"variant": v, "backend": "scripted test double"} for v in runtime.VARIANTS}
    identities["specialized"]["adapter"] = ADAPTER
    monkeypatch.setattr(runtime, "identity", lambda v: identities[v])


def _stream(question, model="specialized"):
    r = client.post("/api/chat/stream", json={"question": question, "model": model})
    assert r.status_code == 200
    return [json.loads(line) for line in r.text.splitlines()]


def test_specialized_mode_shows_market_then_model_then_the_card(study):
    events = _stream("SPY au 2025-03-14, j'achète ou je vends ?")
    assert [e["step"] for e in events if e["type"] == "step"] == ["market", "model"]
    decision = events[-1]["reply"]["decision"]
    assert decision["as_of"] == "2025-03-14" and decision["horizon_days"] == 1
    assert decision["confidence"] is None
    assert decision["model"] == "Qwen3-8B fine-tuné (standard, adaptateur b0b7ce7e)"
    assert decision["key_factors"][0].startswith("Exposition visée : ")
    assert "neutre de départ : 50 %" in decision["key_factors"][0]
    assert any(f.startswith("Variation sur 5 séances : ") for f in decision["key_factors"])
    volatility = [f for f in decision["key_factors"] if f.startswith("Volatilité")]
    assert volatility and "+" not in volatility[0]
    assert any(f.startswith("Risque : ") for f in decision["key_factors"])
    assert decision["notes"] == [specialized.SPLITS["test"]]


def test_a_weekend_uses_the_previous_session_and_says_so(study):
    decision = _stream("SPY au 2025-03-15 ?")[-1]["reply"]["decision"]  # un samedi
    assert decision["as_of"] == "2025-03-14"
    assert decision["notes"][0] == (
        "Séance utilisée : 14 mars 2025, la dernière connue au 15 mars 2025."
    )


def test_training_dates_are_flagged(study):
    decision = _stream("SPY au 2025-01-15 ?")[-1]["reply"]["decision"]
    assert decision["notes"] == [specialized.SPLITS["train"]]


def test_dates_before_the_archive_are_a_422_with_the_covered_range(study):
    last = _stream("SPY au 2024-12-20 ?")[-1]
    assert last["type"] == "error" and last["status"] == 422
    assert "du 2 janvier 2025 au 30 avril 2025" in last["detail"]


def test_the_first_session_lacks_history_and_is_a_422(study):
    last = _stream("SPY au 2025-01-02 ?")[-1]
    assert last["status"] == 422 and "inutilisable" in last["detail"]


def test_an_invalid_answer_is_a_502_with_its_reason(study, monkeypatch):
    def broken(context, variant, budget=384):
        return dict(raw='{"action": "buy", "risks": ["boucle", "boucle"', tokens_in=1)

    monkeypatch.setattr(runtime, "infer_measured", broken)
    last = _stream("SPY au 2025-03-14 ?")[-1]
    assert last["status"] == 502 and "Qwen fine-tuné invalide" in last["detail"]


def test_a_busy_gpu_is_a_409(study):
    with lock("gpu"):
        last = _stream("SPY au 2025-03-14 ?")[-1]
    assert last["status"] == 409 and "GPU" in last["detail"]


def test_without_a_training_record_the_mode_is_unavailable(tmp_path, monkeypatch):
    _install_fixture()(tmp_path, monkeypatch)  # pas de summary.json pour la config active
    last = _stream("SPY au 2025-03-14 ?")[-1]
    assert last["status"] == 503 and "MARKETGPT_TRAIN_CONFIG" in last["detail"]


def test_the_plain_route_also_accepts_the_model(study):
    r = client.post("/api/chat", json={"question": "SPY au 2025-03-14 ?", "model": "specialized"})
    assert r.status_code == 200 and r.json()["decision"]["model"].startswith("Qwen3-8B fine-tuné")


def test_off_topic_questions_never_load_the_model(study, monkeypatch):
    import marketgpt_llm.pipeline as pipeline

    class Greeting:
        def complete_json(self, messages, schema):
            return json.dumps({"intention": "hors_sujet", "ticker": "SPY", "as_of": ""})

    monkeypatch.setattr(pipeline, "get_client", lambda: Greeting())
    monkeypatch.setattr(runtime, "infer_measured", None)  # tout appel échouerait
    events = _stream("Hello")
    assert len(events) == 1 and events[0]["reply"]["kind"] == "message"


def test_models_route_reports_availability(study, monkeypatch):
    monkeypatch.setenv("MARKETGPT_LLM_MODEL", "qwen3:8b")
    monkeypatch.setenv("OLLAMA_HOST", "http://localhost:11434")
    models = {m["id"]: m for m in client.get("/api/chat/models").json()}
    assert models["original"]["available"] is True
    assert models["original"]["label"] == "qwen3:8b via Ollama (http://localhost:11434)"
    monkeypatch.setattr(specialized, "find_spec", lambda name: None)
    model = client.get("/api/chat/models").json()[1]
    assert model["available"] is False and "torch" in model["reason"]
    monkeypatch.setattr(specialized, "find_spec", lambda name: object())
    model = client.get("/api/chat/models").json()[1]
    assert model == {
        "id": "specialized",
        "label": "Qwen3-8B fine-tuné (standard, adaptateur b0b7ce7e)",
        "available": True,
        "reason": None,
    }


def test_unknown_models_are_rejected():
    r = client.post("/api/chat/stream", json={"question": "SPY ?", "model": "gpt"})
    assert r.status_code == 422
