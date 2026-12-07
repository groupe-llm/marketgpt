from typing import Literal

from fastapi import APIRouter, Query, Response
from marketgpt_eval import experiments as exp
from marketgpt_eval import portable

from . import schemas
from .errors import translate

router = APIRouter(prefix="/api/research/experiments")


@router.get("", response_model=list[schemas.ExperimentSummary], response_model_exclude_unset=True)
def history():
    return exp.history() + portable.imported()


@router.get("/profiles", response_model=schemas.Profiles)
def profiles():
    return dict(offline=False, choices=list(exp.profiles.profiles()))


@router.post("/plan", response_model=schemas.Plan)
def plan(cfg: exp.Design):
    with translate():
        frozen, issues, *_ = exp.prepare(cfg)
        return dict(manifest=frozen, issues=issues, estimated_seconds=exp.estimate(frozen))


@router.post("", response_model=schemas.Created)
def create(cfg: exp.Design):
    with translate():
        key = exp.create(cfg)
        exp.launch(key)
        return {"id": key}


@router.post("/import", response_model=schemas.Created)
def restore(doc: portable.Envelope):
    with translate():
        return {"id": portable.restore(doc)}


@router.get("/{key}", response_model=schemas.Report, response_model_exclude_unset=True)
def inspect(key: str):
    with translate():
        return exp.result(key)


@router.get("/{key}/summary", response_model=schemas.Overview, response_model_exclude_unset=True)
def summary(key: str, logs: int = Query(50, ge=0, le=10_000)):
    with translate():
        return exp.summary(key, logs)


@router.get("/{key}/days", response_model=list[schemas.Session], response_model_exclude_unset=True)
def days(key: str, after: str | None = None, limit: int = Query(50, ge=1, le=1000)):
    with translate():
        return exp.page(key, after, limit)


@router.get("/{key}/export")
def export(key: str):
    with translate():
        return exp.bundle(key)


@router.get("/{key}/csv")
def table(key: str):
    with translate():
        body = exp.table(key)
    return Response(
        body,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=portfolio.csv"},
    )


@router.post("/{key}/{action}", response_model=schemas.Created)
def control(key: str, action: Literal["pause", "resume", "cancel"]):
    with translate(conflict=True):
        exp.control(key, action)
        if action == "resume":
            exp.launch(key)
        return {"id": key}
