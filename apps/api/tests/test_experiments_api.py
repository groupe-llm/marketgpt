"""Experiment routes: status mapping, typed responses that keep every field, GPU exclusivity."""

import importlib.util
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from marketgpt_api.main import app
from marketgpt_eval import experiments as exp
from marketgpt_eval.store import lock

URL = "/api/research/experiments"
ROOT = Path(__file__).resolve().parents[3]


def _workspace_fixture():
    path = ROOT / "packages/evaluation/tests/test_experiment_workspace.py"
    spec = importlib.util.spec_from_file_location("workspace_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.install_fixture


@pytest.fixture
def study(tmp_path, monkeypatch):
    return _workspace_fixture()(tmp_path, monkeypatch)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETGPT_LAB_DB", str(tmp_path / "lab.sqlite3"))
    return TestClient(app)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/missing"),
        ("get", "/missing/summary"),
        ("get", "/missing/days"),
        ("get", "/missing/csv"),
        ("get", "/missing/export"),
        ("post", "/missing/pause"),
        ("post", "/missing/resume"),
    ],
)
def test_unknown_experiment_is_404(client, method, path):
    assert getattr(client, method)(URL + path).status_code == 404


def test_lab_routes_map_errors(client):
    assert client.get("/api/research/runs/missing").status_code == 404
    assert client.post("/api/research/runs/missing/pause").status_code == 404


def test_typed_responses_keep_every_field(study, client):
    key = exp.create(exp.Design(sessions=4))
    exp.work(key)
    expected = json.loads(json.dumps(exp.inspect(key)))
    body = client.get(f"{URL}/{key}").json()
    assert body == expected
    summary = client.get(f"{URL}/{key}/summary").json()
    assert "days" not in summary and summary["checkpoints"] == 4
    assert summary["metrics"] == expected["metrics"]
    first = client.get(f"{URL}/{key}/days", params={"limit": 3}).json()
    rest = client.get(f"{URL}/{key}/days", params={"after": first[-1]["day"]}).json()
    assert first + rest == expected["days"]
    assert client.post(f"{URL}/{key}/pause").status_code == 409
    assert client.get(f"{URL}/{key}/csv").text.startswith("strategy,")
    history = client.get(URL).json()
    assert history[0]["id"] == key and history[0]["checkpoints"] == 4


def test_interpret_refuses_when_gpu_is_busy(study, client):
    with lock("gpu"):
        response = client.post("/api/research/interpret", params={"day": "2025-03-14"})
    assert response.status_code == 409 and "GPU" in response.json()["detail"]


def test_offline_viewer_serves_only_imports(study, tmp_path, monkeypatch):
    (ROOT / "apps/web/dist").mkdir(parents=True, exist_ok=True)
    from marketgpt_api.offline import app as offline

    key = exp.create(exp.Design(sessions=2))
    exp.work(key)
    viewer = TestClient(offline)
    for suffix in ("", "/summary", "/days", "/csv", "/export"):
        assert viewer.get(f"{URL}/{key}{suffix}").status_code == 404
    doc = exp.bundle(key)
    imported = viewer.post(URL + "/import", json=doc).json()["id"]
    assert viewer.get(f"{URL}/{imported}/summary").json()["verified"] is True
    assert [row["id"] for row in viewer.get(URL).json()] == [imported]
