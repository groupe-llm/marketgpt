"""Research API. Historical workers use the same durable step as the scheduled CLI."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException
from marketgpt_contracts import use_mock
from marketgpt_eval import lab
from marketgpt_eval.tape import calendar, tape
from marketgpt_market_data import get_market_data
from marketgpt_news import get_news

router = APIRouter(prefix="/api/research")


@router.get("/intelligence")
def intelligence(day: date, source: Literal["team", "archive", "fixture"] = "team"):
    if source != "team":
        try:
            feed = tape(source)
            session = calendar().date_to_session(str(day), direction="previous").date()
            return feed.snapshot(session)
        except (ValueError, OSError) as exc:
            raise HTTPException(422, str(exc)) from exc
    result = dict(
        instrument="SPY",
        cutoff=str(day),
        kind="fixture" if use_mock() else "team",
        history=[],
        news=[],
        predictions=[],
        indicators=None,
        issues=[],
        source="MarketGPT",
    )
    try:
        market = get_market_data("SPY", day)
        result["history"] = [dict(session=str(p.date), close=p.close) for p in market.history]
        result["indicators"] = market.indicators.model_dump()
        result["source"] = market.source
    except (ValueError, NotImplementedError, OSError) as exc:
        result["issues"].append(str(exc))
    try:
        news = get_news("SPY", day)
        for article in news.items:
            result["news"].append(
                dict(headline=article.title, **article.model_dump(exclude={"title"}))
            )
    except (ValueError, NotImplementedError, OSError) as exc:
        result["issues"].append(str(exc))
    return result


@router.get("/runs")
def history():
    return lab.history()


def worker(run):
    while lab.advance(run):
        pass


@router.post("/runs", status_code=201)
def start(cfg: lab.Config, tasks: BackgroundTasks):
    try:
        run = lab.create(cfg)
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc
    if cfg.mode == "historical":
        tasks.add_task(worker, run)
    return {"id": run}


@router.get("/runs/{run}")
def inspect(run: str):
    try:
        return lab.inspect(run)
    except KeyError as exc:
        raise HTTPException(404, "Expérience introuvable") from exc


@router.post("/runs/{run}/{action}")
def control(run: str, action: Literal["resume", "pause", "cancel"], tasks: BackgroundTasks):
    try:
        lab.control(run, action)
    except KeyError as exc:
        raise HTTPException(404, "Expérience introuvable") from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if action == "resume" and lab.inspect(run)["config"]["mode"] == "historical":
        tasks.add_task(worker, run)
    return {"id": run}
