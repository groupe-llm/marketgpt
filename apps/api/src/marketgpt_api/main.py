"""Lancer : uv run uvicorn marketgpt_api.main:app --reload --port 8000

Doc interactive : http://localhost:8000/docs
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from marketgpt_contracts import Decision
from marketgpt_decision import DecisionParseError
from marketgpt_llm import answer
from pydantic import BaseModel

app = FastAPI(title="MarketGPT API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # serveur de dev Vite
    allow_methods=["*"],
    allow_headers=["*"],
)


class AskRequest(BaseModel):
    question: str


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/ask", response_model=Decision)
def ask(req: AskRequest) -> Decision:
    try:
        return answer(req.question)
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except DecisionParseError as exc:
        raise HTTPException(status_code=502, detail=f"Réponse du LLM invalide : {exc}") from exc
