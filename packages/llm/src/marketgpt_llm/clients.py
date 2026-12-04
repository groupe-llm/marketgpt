"""Clients LLM. Tâche 3 : le modèle retenu est Qwen3-8B, servi par Ollama.

Choix du client dans `.env` :

- `MARKETGPT_LLM=fake` (défaut) : `FakeLLM`, règles simples sur le RSI, pour les tests et la CI.
- `MARKETGPT_LLM=ollama` : `OllamaClient`, qui appelle un serveur Ollama par HTTP.

Variables lues par `OllamaClient.from_env()` (toutes facultatives) :

- `OLLAMA_HOST` : adresse du serveur, `http://localhost:11434` par défaut ;
- `MARKETGPT_LLM_MODEL` : nom du modèle dans Ollama, `qwen3:8b` par défaut ;
- `MARKETGPT_NUM_CTX` : taille du contexte en tokens, 16384 par défaut ;
- `MARKETGPT_LLM_TIMEOUT` : délai maximal d'une réponse en secondes, 120 par défaut.

Aucune dépendance externe : le client utilise `urllib` de la bibliothèque standard.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from marketgpt_contracts import LLMClient, Message

_RSI = re.compile(r"rsi_14:\s*([0-9.]+)")
_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)

DEFAULT_HOST = "http://localhost:11434"
DEFAULT_MODEL = "qwen3:8b"
DEFAULT_NUM_CTX = 16384
DEFAULT_TIMEOUT = 120.0

Transport = Callable[[str, dict[str, Any], float], dict[str, Any]]


class FakeLLM:
    """Faux LLM à règles (RSI) pour tester le pipeline sans clé d'API ni coût.

    Sert aussi de baseline "naïve" pour l'évaluation.
    """

    def complete(self, messages: list[Message]) -> str:
        m = _RSI.search(messages[-1]["content"])
        rsi = float(m[1]) if m else 50.0
        if rsi > 70:
            action, why = "sell", f"RSI élevé ({rsi:.0f}) : marché suracheté."
        elif rsi < 30:
            action, why = "buy", f"RSI bas ({rsi:.0f}) : marché survendu."
        else:
            action, why = "hold", f"RSI neutre ({rsi:.0f}) : pas de signal clair."
        return json.dumps(
            {"action": action, "confidence": 0.5, "justification": why, "key_factors": ["RSI"]},
            ensure_ascii=False,
        )


class LLMUnavailableError(RuntimeError):
    """Le serveur Ollama est injoignable, ou le modèle n'y est pas installé."""


def _urllib_post(url: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    """POST JSON -> JSON. Transport par défaut, remplaçable dans les tests."""
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def normalize_host(host: str) -> str:
    """`127.0.0.1:11434` (format d'Ollama) -> `http://127.0.0.1:11434`, sans `/` final."""
    host = host.strip().rstrip("/")
    return host if host.startswith(("http://", "https://")) else f"http://{host}"


@dataclass
class OllamaClient:
    """Client de l'API `/api/chat` d'Ollama, conforme au protocole `LLMClient`.

    Réglages fixes, pour des réponses reproductibles et rapides :

    - température 0 : même question, même réponse ;
    - raisonnement de Qwen3 désactivé (`think=False`) : beaucoup plus rapide ;
    - `num_ctx` explicite : sans lui, Ollama tronque sans prévenir au-delà de 4096 tokens ;
    - sortie JSON imposée : Ollama contraint la génération, la réponse est toujours du JSON.
    """

    host: str = DEFAULT_HOST
    model: str = DEFAULT_MODEL
    num_ctx: int = DEFAULT_NUM_CTX
    timeout: float = DEFAULT_TIMEOUT
    temperature: float = 0.0
    think: bool = False
    keep_alive: str = "30m"
    transport: Transport = field(default=_urllib_post, repr=False)

    def __post_init__(self) -> None:
        self.host = normalize_host(self.host)

    @classmethod
    def from_env(cls) -> OllamaClient:
        return cls(
            host=os.getenv("OLLAMA_HOST", DEFAULT_HOST),
            model=os.getenv("MARKETGPT_LLM_MODEL", DEFAULT_MODEL),
            num_ctx=int(os.getenv("MARKETGPT_NUM_CTX", DEFAULT_NUM_CTX)),
            timeout=float(os.getenv("MARKETGPT_LLM_TIMEOUT", DEFAULT_TIMEOUT)),
        )

    def complete(self, messages: list[Message]) -> str:
        """Réponse libre au format JSON (utilisée pour la décision, tâche 4)."""
        return self._chat(messages, "json")

    def complete_json(self, messages: list[Message], schema: dict[str, Any]) -> str:
        """Réponse contrainte à un schéma JSON (utilisée pour comprendre la question)."""
        return self._chat(messages, schema)

    def _chat(self, messages: list[Message], fmt: str | dict[str, Any]) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "format": fmt,
            "think": self.think,
            "keep_alive": self.keep_alive,
            "options": {"temperature": self.temperature, "num_ctx": self.num_ctx},
        }
        url = f"{self.host}/api/chat"
        try:
            data = self.transport(url, payload, self.timeout)
        except urllib.error.HTTPError as exc:
            raise LLMUnavailableError(self._explain_http(exc)) from exc
        except OSError as exc:  # URLError, délai dépassé, connexion refusée
            raise LLMUnavailableError(
                f"Ollama injoignable à {self.host} ({exc}). Lancer « ollama serve », "
                "ou ouvrir le tunnel SSH vers le serveur."
            ) from exc
        if "error" in data:
            raise LLMUnavailableError(f"Ollama a répondu une erreur : {data['error']}")
        try:
            content = data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise LLMUnavailableError(f"Réponse d'Ollama inattendue : {str(data)[:200]}") from exc
        return _THINK.sub("", content).strip()

    def _explain_http(self, exc: urllib.error.HTTPError) -> str:
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("error", "")
        except (ValueError, AttributeError, OSError):
            detail = ""
        if exc.code == 404 or "not found" in detail:
            return (
                f"Modèle {self.model!r} absent du serveur Ollama {self.host}. "
                f"L'installer avec « ollama pull {self.model} »."
            )
        return f"Erreur HTTP {exc.code} d'Ollama ({self.host}) : {detail or exc.reason}"


def get_client() -> LLMClient:
    name = os.getenv("MARKETGPT_LLM", "fake").strip().lower()
    if name == "fake":
        return FakeLLM()
    if name == "ollama":
        return OllamaClient.from_env()
    raise NotImplementedError(f"Client LLM inconnu : {name!r} (attendu : 'fake' ou 'ollama')")
