"""Loopback-only defence viewer. No training, ingestion or inference routes."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from marketgpt_eval import experiments, portable

from . import experiments as api

app = FastAPI(title="MarketGPT saved experiments")
base = "/api/research/experiments"


@app.get(base)
def history():
    experiments.setup()
    return portable.imported()


@app.get(base + "/profiles")
def profiles():
    return dict(offline=True, choices=[])


@app.get(base + "/{key}")
def inspect(key: str):
    if not key.startswith("import-"):
        raise HTTPException(404, "Import a portable experiment")
    return api.inspect(key)


app.post(base + "/import")(api.restore)
app.get(base + "/{key}/csv")(api.table)
app.get(base + "/{key}/export")(api.export)
app.mount(
    "/", StaticFiles(directory=Path(__file__).resolve().parents[4] / "apps/web/dist", html=True)
)
