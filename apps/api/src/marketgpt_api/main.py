"""Lancer : uv run uvicorn marketgpt_api.main:app --reload --port 8000

Doc interactive : http://localhost:8000/docs
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from functools import partial
from typing import Literal, TypeVar

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from marketgpt_contracts import ChatReply, Decision, DecisionReply, MessageReply
from marketgpt_decision import DecisionParseError
from marketgpt_eval.portfolio import InvalidOutput
from marketgpt_llm import LLMUnavailableError, OllamaClient, Step, answer, reply, reply_events
from pydantic import BaseModel, Field

from . import specialized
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


ModelId = Literal["original", "specialized"]


class ChatRequest(AskRequest):
    model: ModelId = Field(
        default="original",
        description="original : Qwen3-8B via le client LLM du chat (Ollama). "
        "specialized : Qwen3-8B + adaptateur fine-tuné, comme dans le Trading Lab (GPU requis).",
    )


class ChatModel(BaseModel):
    id: ModelId
    label: str
    available: bool
    reason: str | None = None


def _pipeline_options(req: ChatRequest) -> dict:
    return {"decider": specialized.specialized_events} if req.model == "specialized" else {}


def _http_error(exc: Exception) -> HTTPException | None:
    """Erreurs connues du pipeline, traduites en réponses lisibles par le front."""
    if isinstance(exc, NotImplementedError):
        return HTTPException(status_code=501, detail=str(exc))
    if isinstance(exc, DecisionParseError):
        return HTTPException(status_code=502, detail=f"Réponse du LLM invalide : {exc}")
    # Qwen fine-tuné : réponse hors format, date sans séance, GPU pris, modèle absent
    if isinstance(exc, InvalidOutput):
        return HTTPException(status_code=502, detail=f"Réponse du Qwen fine-tuné invalide : {exc}")
    if isinstance(exc, specialized.SessionUnavailable):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, specialized.GpuBusy):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, specialized.SpecializedUnavailable):
        return HTTPException(status_code=503, detail=str(exc))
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


def _chat_lines(question: str, **options) -> Iterator[str]:
    """Une ligne JSON par événement : les étapes, puis la réponse ou l'erreur.

    Le code HTTP (200) est déjà parti quand une erreur survient : elle est donc envoyée comme
    dernier événement, avec le code et le message qu'aurait renvoyés /api/chat.
    """
    try:
        for event in reply_events(question, **options):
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
def chat(req: ChatRequest) -> DecisionReply | MessageReply:
    """Une décision, ou un message quand la question n'appelle pas de décision."""
    return _run(partial(reply, **_pipeline_options(req)), req.question)


@app.post("/api/chat/stream")
def chat_stream(req: ChatRequest) -> StreamingResponse:
    """Comme /api/chat, mais annonce l'avancement : une ligne JSON par étape (NDJSON).

    Une question hors sujet ne produit qu'une ligne, la réponse : aucune étape à afficher.
    """
    lines = _chat_lines(req.question, **_pipeline_options(req))
    return StreamingResponse(lines, media_type="application/x-ndjson")


@app.get("/api/chat/models", response_model=list[ChatModel])
def chat_models() -> list[ChatModel]:
    """Modèles proposés dans le chat, avec leur disponibilité sur cette machine.

    Ne charge aucun poids : le Qwen fine-tuné est déclaré disponible si son entraînement est
    enregistré pour la configuration active et si les dépendances GPU sont installées.
    """
    ollama = OllamaClient.from_env()
    original = f"{ollama.model} via Ollama ({ollama.host})"
    available, label, reason = specialized.availability()
    return [
        ChatModel(id="original", label=original, available=True),
        ChatModel(id="specialized", label=label, available=available, reason=reason),
    ]
