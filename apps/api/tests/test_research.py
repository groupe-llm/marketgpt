from fastapi.testclient import TestClient
from marketgpt_api.main import app


def test_api_flow(monkeypatch, tmp_path):
    monkeypatch.setenv("MARKETGPT_LAB_DB", str(tmp_path / "lab.db"))
    monkeypatch.delenv("MARKETGPT_ARCHIVE", raising=False)
    client = TestClient(app)
    url = "/api/research"
    assert (
        client.get(url + "/intelligence", params={"day": "2025-06-03"}).json()["kind"] == "fixture"
    )
    assert client.get(url + "/runs/missing").status_code == 404
    config = dict(kind="archive", start="2025-06-02", end="2025-06-13")
    assert client.post(url + "/runs", json=config).status_code == 422
    config["kind"] = "fixture"
    response = client.post(url + "/runs", json=config)
    assert response.status_code == 201
    run = response.json()["id"]
    report = client.get(url + "/runs/" + run).json()
    assert report["status"] == "completed"
    assert client.post(url + "/runs/" + run + "/resume").status_code == 409
    assert len(client.get(url + "/runs").json()) == 1


def test_specialization_absent_artifacts(monkeypatch, tmp_path):
    import json
    from pathlib import Path

    config = json.loads(Path("configs/training/standard.json").read_text())
    cfg = tmp_path / "settings.json"
    cfg.write_text(
        json.dumps(
            {**config, "dataset": str(tmp_path / "data"), "output": str(tmp_path / "weights")}
        )
    )
    monkeypatch.setenv("MARKETGPT_TRAIN_CONFIG", str(cfg))
    monkeypatch.delenv("MARKETGPT_COMPARISON_DIR", raising=False)
    monkeypatch.delenv("MARKETGPT_ARCHIVE", raising=False)
    client = TestClient(app)
    info = client.get("/api/research/specialization")
    assert info.status_code == 200 and info.json()["training"] is None
    assert client.post("/api/research/interpret?day=2025-06-02").status_code == 422
