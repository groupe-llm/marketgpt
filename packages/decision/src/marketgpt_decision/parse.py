from __future__ import annotations

import json
import re

from marketgpt_contracts import Decision, Query
from pydantic import ValidationError

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


class DecisionParseError(ValueError):
    """Le LLM a répondu quelque chose qui n'est pas une décision valide."""


def parse_decision(raw: str, query: Query) -> Decision:
    """Extrait le JSON de la réponse brute du LLM (tolère ```json ... ``` et texte autour)."""
    match = _JSON_RE.search(raw)
    if not match:
        raise DecisionParseError(f"Aucun JSON trouvé dans la réponse : {raw[:200]!r}")
    try:
        data = json.loads(match.group(0))
        return Decision(
            ticker=query.ticker,
            as_of=query.as_of,
            horizon_days=query.horizon_days,
            action=str(data["action"]).strip().lower(),
            confidence=float(data["confidence"]),
            justification=data["justification"],
            key_factors=data.get("key_factors", []),
        )
    except (json.JSONDecodeError, KeyError, TypeError, ValueError, ValidationError) as exc:
        raise DecisionParseError(f"Réponse invalide : {exc}") from exc
