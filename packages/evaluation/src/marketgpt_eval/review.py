"""Reproducibly blinded paired samples. Unassigned scores remain absent."""

import json
import random
import re

from pydantic import Field

from .portfolio import Model
from .tape import digest

RUBRIC = {
    "reasoning": "0 contradicts evidence / 1 partial / 2 reconciles conflicts",
    "grounding": "0 material inventions / 1 partial support / 2 all claims traceable",
    "risk": "0 ignores risk / 1 generic risk / 2 specific risk and calibrated uncertainty",
}


class Score(Model):
    id: str
    reasoning: int = Field(ge=0, le=2, strict=True)
    grounding: int = Field(ge=0, le=2, strict=True)
    risk: int = Field(ge=0, le=2, strict=True)
    notes: str = Field(min_length=1, max_length=2000)


# Sentences the rule-based teacher writes verbatim. A fine-tuned model reproduces them, which
# would reveal its identity to the reviewer; they carry no reasoning, so they are removed.
TEMPLATE = re.compile(
    r"(Variation -?[\d.,]+ ?%\.|Dernière ouverture à clôture [+-][\d.,]+ ?%\.|"
    r"Sentiment moyen des articles disponibles [+-][\d.,]+\.|"
    r"(MLP|Transformer) implique une variation de [+-][\d.,]+ ?%\.|"
    r"La politique vise [\d.,]+ ?% d.exposition\.)\s*"
)


def blind(raw):
    """Response shown to reviewers: templated teacher sentences removed, structure kept."""
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return raw
    if isinstance(value, dict) and isinstance(value.get("justification"), str):
        text = TEMPLATE.sub("", value["justification"]).strip()
        value["justification"] = text or "(justification limitée aux phrases du modèle de règles)"
        return json.dumps(value, ensure_ascii=False)
    return raw


def sample(report):
    dates = report["days"].copy()
    random.Random(42).shuffle(dates)
    rows = []
    for d in dates[:20]:
        for model in ("original", "specialized"):
            key = digest([report["id"], model, d["day"]])[:20]
            rows.append(
                dict(id=key, context=d["fixed_input"], response=blind(d["fixed"][model]["raw"]))
            )
    return dict(rubric=RUBRIC, items=sorted(rows, key=lambda x: x["id"]))


def assign(report, rows):
    valid = {x["id"] for x in sample(report)["items"]}
    result = {}
    for raw in rows:
        score = Score.model_validate(raw)
        if score.id not in valid or score.id in result:
            raise ValueError("Unknown or duplicate blinded review ID")
        result[score.id] = score.model_dump()
    return result
