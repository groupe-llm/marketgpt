"""Lancer : uv run uvicorn marketgpt_api.main:app --reload --port 8000

Doc interactive : http://localhost:8000/docs
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from typing import TypeVar

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from marketgpt_contracts import ChatReply, Decision, DecisionReply, MessageReply
from marketgpt_decision import DecisionParseError
from marketgpt_llm import LLMUnavailableError, Step, answer, reply, reply_events
from pydantic import BaseModel

from .experiments import router as experiment_router
from .research import router

app = FastAPI(title="MarketGPT API", version="0.1.0")
app.include_router(router)
app.include_router(experiment_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # serveur de dev Vite
    allow_methods=["*"],
    allow_headers=["*"],
)

T = TypeVar("T")
log = logging.getLogger(__name__)
INTERNAL_ERROR = "Erreur interne : voir les logs de l'API."


class AskRequest(BaseModel):
    question: str


def _http_error(exc: Exception) -> HTTPException | None:
    """Erreurs connues du pipeline, traduites en réponses lisibles par le front."""
    if isinstance(exc, NotImplementedError):
        return HTTPException(status_code=501, detail=str(exc))
    if isinstance(exc, DecisionParseError):
        return HTTPException(status_code=502, detail=f"Réponse du LLM invalide : {exc}")
    # LLM injoignable, ou CSV des cours / fichier d'actualités pas encore collecté
    if isinstance(exc, LLMUnavailableError | FileNotFoundError):
        return HTTPException(status_code=503, detail=str(exc))
    return None


def _run(pipeline: Callable[[str], T], question: str) -> T:
    """Appelle le pipeline et traduit ses erreurs en réponses HTTP lisibles par le front."""
    try:
        return pipeline(question)
    except Exception as exc:
        if (error := _http_error(exc)) is None:
            raise
        raise error from exc


def _chat_lines(question: str) -> Iterator[str]:
    """Une ligne JSON par événement : les étapes, puis la réponse ou l'erreur.

    Le code HTTP (200) est déjà parti quand une erreur survient : elle est donc envoyée comme
    dernier événement, avec le code et le message qu'aurait renvoyés /api/chat.
    """
    try:
        for event in reply_events(question):
            if isinstance(event, Step):
                line = {"type": "step", "step": event.value}
            else:
                line = {"type": "reply", "reply": event.model_dump(mode="json")}
            yield json.dumps(line, ensure_ascii=False) + "\n"
    except Exception as exc:
        if (error := _http_error(exc)) is None:
            log.exception("Erreur inattendue pendant /api/chat/stream")
            error = HTTPException(status_code=500, detail=INTERNAL_ERROR)
        line = {"type": "error", "status": error.status_code, "detail": error.detail}
        yield json.dumps(line, ensure_ascii=False) + "\n"


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/ask", response_model=Decision)
def ask(req: AskRequest) -> Decision:
    """Toujours une décision (route d'origine, conservée)."""
    return _run(answer, req.question)


@app.post("/api/chat", response_model=ChatReply)
def chat(req: AskRequest) -> DecisionReply | MessageReply:
    """Une décision, ou un message quand la question n'appelle pas de décision."""
    return _run(reply, req.question)


@app.post("/api/chat/stream")
def chat_stream(req: AskRequest) -> StreamingResponse:
    """Comme /api/chat, mais annonce l'avancement : une ligne JSON par étape (NDJSON).

    Une question hors sujet ne produit qu'une ligne, la réponse : aucune étape à afficher.
    """
    return StreamingResponse(_chat_lines(req.question), media_type="application/x-ndjson")
