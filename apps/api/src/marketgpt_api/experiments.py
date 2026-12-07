from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from marketgpt_eval import experiments as exp
from marketgpt_eval import portable

router = APIRouter(prefix="/api/research/experiments")


@router.get("")
def history():
    return exp.history() + portable.imported()


@router.get("/profiles")
def profiles():
    return dict(offline=False, choices=list(exp.profiles.profiles()))


@router.post("/plan")
def plan(cfg: exp.Design):
    try:
        frozen, issues, *_ = exp.prepare(cfg)
        return dict(manifest=frozen, issues=issues, estimated_seconds=exp.estimate(frozen))
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("")
def create(cfg: exp.Design):
    try:
        key = exp.create(cfg)
        exp.launch(key)
        return {"id": key}
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/import")
def restore(doc: portable.Envelope):
    try:
        return {"id": portable.restore(doc)}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/{key}")
def inspect(key: str):
    try:
        return portable.imported(key) if key.startswith("import-") else exp.inspect(key)
    except KeyError as exc:
        raise HTTPException(404, "Unknown experiment") from exc


@router.get("/{key}/export")
def export(key: str):
    try:
        return exp.bundle(key)
    except (ValueError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/{key}/csv")
def table(key: str):
    return Response(
        exp.table(key),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=portfolio.csv"},
    )


@router.post("/{key}/{action}")
def control(key: str, action: Literal["pause", "resume", "cancel"]):
    try:
        exp.control(key, action)
        if action == "resume":
            exp.launch(key)
        return {"id": key}
    except (ValueError, KeyError) as exc:
        raise HTTPException(409, str(exc)) from exc
