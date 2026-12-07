"""Loopback-only defence viewer. No training, ingestion or inference routes.

Only imported bundles (`import-…` keys) are served; local experiments stay private.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from marketgpt_eval import portable

from . import experiments as api
from . import schemas

app = FastAPI(title="MarketGPT saved experiments")
base = "/api/research/experiments"


def imported_only(key: str):
    if not key.startswith("import-"):
        raise HTTPException(404, "Import a portable experiment")


@app.get(base, response_model=list[schemas.ExperimentSummary], response_model_exclude_unset=True)
def history():
    return portable.imported()


@app.get(base + "/profiles", response_model=schemas.Profiles)
def profiles():
    return dict(offline=True, choices=[])


@app.get(base + "/{key}", response_model=schemas.Report, response_model_exclude_unset=True)
def inspect(key: str):
    imported_only(key)
    return api.inspect(key)


@app.get(
    base + "/{key}/summary", response_model=schemas.Overview, response_model_exclude_unset=True
)
def summary(key: str, logs: int = Query(50, ge=0, le=10_000)):
    imported_only(key)
    return api.summary(key, logs)


@app.get(
    base + "/{key}/days", response_model=list[schemas.Session], response_model_exclude_unset=True
)
def days(key: str, after: str | None = None, limit: int = Query(50, ge=1, le=1000)):
    imported_only(key)
    return api.days(key, after, limit)


@app.get(base + "/{key}/csv")
def table(key: str):
    imported_only(key)
    return api.table(key)


@app.get(base + "/{key}/export")
def export(key: str):
    imported_only(key)
    return api.export(key)


app.post(base + "/import", response_model=schemas.Created)(api.restore)
app.mount(
    "/", StaticFiles(directory=Path(__file__).resolve().parents[4] / "apps/web/dist", html=True)
)
