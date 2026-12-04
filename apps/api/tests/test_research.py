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
