"""Lancer : uv run uvicorn marketgpt_api.main:app --reload --port 8000

Doc interactive : http://localhost:8000/docs
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import TypeVar

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from marketgpt_contracts import ChatReply, Decision, DecisionReply, MessageReply
from marketgpt_decision import DecisionParseError
from marketgpt_llm import LLMUnavailableError, answer, reply
from marketgpt_market_data import uses_real_prices
from marketgpt_news import uses_real_news
from pydantic import BaseModel

from .research import router

app = FastAPI(title="MarketGPT API", version="0.1.0")
app.include_router(router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # serveur de dev Vite
    allow_methods=["*"],
    allow_headers=["*"],
)

T = TypeVar("T")


class AskRequest(BaseModel):
    question: str


def _run(pipeline: Callable[[str], T], question: str) -> T:
    """Appelle le pipeline et traduit ses erreurs en réponses HTTP lisibles par le front."""
    try:
        return pipeline(question)
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except DecisionParseError as exc:
        raise HTTPException(status_code=502, detail=f"Réponse du LLM invalide : {exc}") from exc
    except LLMUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/ask", response_model=Decision)
def ask(req: AskRequest) -> Decision:
    """Toujours une décision (route d'origine, conservée)."""
    return _run(answer, req.question)


@app.post("/api/chat", response_model=ChatReply)
def chat(req: AskRequest, response: Response) -> DecisionReply | MessageReply:
    """Une décision, ou un message quand la question n'appelle pas de décision."""
    prices, news = uses_real_prices(), uses_real_news()
    response.headers["X-MarketGPT-Data"] = (
        "provider" if prices and news else "prices" if prices else "fixture"
    )
    response.headers["X-MarketGPT-Inference"] = os.getenv("MARKETGPT_LLM", "fake")
    return _run(reply, req.question)
