from __future__ import annotations

import json
import os
import re

from marketgpt_contracts import LLMClient, Message

_RSI = re.compile(r"rsi_14:\s*([0-9.]+)")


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


def get_client() -> LLMClient:
    name = os.getenv("MARKETGPT_LLM", "fake").lower()
    if name == "fake":
        return FakeLLM()
    # TODO @Xayma : ajouter le(s) vrai(s) client(s) ici, ex. "claude", "openai", "ollama"...
    raise NotImplementedError(f"Client LLM inconnu : {name!r}")
