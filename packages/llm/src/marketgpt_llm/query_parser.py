"""Question en langage naturel -> Query.

Deux sources, dans cet ordre de priorité :

1. Les expressions régulières lisent les dates écrites en clair (`2025-03-14`, `14/03/2025`).
   Elles sont déterministes : quand elles trouvent une date, c'est elle qui compte.
2. Si le client LLM sait répondre selon un schéma JSON (`OllamaClient.complete_json`), le
   modèle extrait le reste : dates relatives (« hier », « vendredi dernier »), désignations de
   l'indice (« le S&P 500 ») et horizon. Si sa réponse est inutilisable, les règles simples
   prennent le relais.

Une date de décision ne peut pas être dans le futur : elle est ramenée à aujourd'hui.

Le LLM classe aussi l'intention : demande de décision, actif non couvert, ou hors sujet
(salutation, question sans rapport). Hors décision, il écrit une courte phrase qui réagit au
message ; le pipeline y ajoute un texte fixe qui rappelle le périmètre. Sans LLM, toute
question est traitée comme une demande de décision, comme avant.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Any

from marketgpt_contracts import DEFAULT_HORIZON_DAYS, DEFAULT_TICKER, SUPPORTED_TICKERS, Query

from .clients import LLMUnavailableError

_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_FR = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
# Demande de décision explicite sur l'indice : la question se comprend sans appeler le LLM.
_DECISION_WORDS = re.compile(
    r"\b(ach[eè]t|vend|conserv|gard|position|invest|buy|sell|hold)", re.IGNORECASE
)
_INDEX_WORDS = re.compile(r"\bSPY\b|S&P|l['’]indice", re.IGNORECASE)
_WEEKDAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MAX_REACTION_CHARS = 150


class Intent(StrEnum):
    DECISION = "decision"
    OUT_OF_SCOPE = "hors_perimetre"
    OFF_TOPIC = "hors_sujet"


@dataclass(frozen=True)
class Understanding:
    """Ce que le système a compris de la question."""

    intent: Intent
    query: Query
    reaction: str = ""  # phrase du LLM qui réagit au message, vide si absente ou rejetée


QUERY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "intention": {"type": "string", "enum": [i.value for i in Intent]},
        "ticker": {"type": "string", "enum": list(SUPPORTED_TICKERS)},
        "as_of": {"type": "string"},
        "horizon_days": {"type": "integer"},
        "reponse": {"type": "string"},
    },
    "required": ["intention", "ticker", "as_of", "horizon_days", "reponse"],
}

EXTRACTION_PROMPT = """Tu lis un message adressé à un assistant d'aide à la décision sur un indice
boursier, et tu en extrais cinq champs.
Date du jour : {today} ({weekday}).

- intention :
  « decision » si la personne demande quoi faire sur le marché (acheter, vendre, conserver,
  attendre, quelle position), même brièvement (« et demain ? », « on fait quoi ? ») ;
  « hors_perimetre » si elle demande une décision sur un autre actif que {tickers} (une action,
  une cryptomonnaie, un autre indice) ;
  « hors_sujet » pour tout le reste : salutation, remerciement, question générale ou sans
  rapport avec une décision de marché.

- ticker : l'un de {tickers}. « S&P 500 », « S&P » ou « l'indice » désignent SPY.
- as_of : date de la décision, au format AAAA-MM-JJ. Une date relative (« hier »,
  « vendredi dernier », « il y a une semaine ») se calcule à partir de la date du jour.
  « demain » ou « la semaine prochaine » désignent l'horizon, pas la date : as_of reste
  alors la date du jour. Sans aucune date dans la question, renvoie "".
- horizon_days : horizon en jours de bourse. « demain » donne 1, « une semaine » 5,
  « un mois » 20. Sans précision, renvoie 0.
- reponse : si l'intention est « decision », renvoie "". Sinon, une seule phrase courte en
  français, en tutoyant, qui réagit au message : rendre une salutation, accueillir un
  remerciement, ou dire ce que tu ne peux pas traiter (« Je ne couvre pas encore Tesla. »).
  Ne réponds jamais à la question elle-même et ne donne aucune information de marché.
  La présentation de l'assistant et un exemple de question seront ajoutés après ta phrase :
  ne les écris pas.

Réponds uniquement par un objet JSON contenant ces cinq champs."""


def understand(question: str, today: date | None = None, llm: Any = None) -> Understanding:
    """Intention et paramètres de la question."""
    today = today or date.today()
    if _obvious_decision(question):
        # Date écrite, indice nommé et verbe de décision : une seule requête au LLM au lieu
        # de deux (sur CPU, l'extraction coûte autant que la décision).
        llm = None
    fields = _llm_fields(question, today, llm) if hasattr(llm, "complete_json") else {}
    as_of = _explicit_date(question) or fields.get("as_of") or today
    query = Query(
        question=question,
        ticker=fields.get("ticker") or _rule_ticker(question),
        as_of=min(as_of, today),
        horizon_days=fields.get("horizon_days") or _rule_horizon(question),
    )
    return Understanding(fields.get("intent", Intent.DECISION), query, fields.get("reaction", ""))


def _obvious_decision(question: str) -> bool:
    return bool(
        _explicit_date(question)
        and _DECISION_WORDS.search(question)
        and _INDEX_WORDS.search(question)
    )


def parse_query(question: str, today: date | None = None, llm: Any = None) -> Query:
    return understand(question, today, llm).query


def _llm_fields(question: str, today: date, llm: Any) -> dict[str, Any]:
    """Champs extraits par le LLM ; un champ absent ou invalide est simplement omis."""
    system = EXTRACTION_PROMPT.format(
        today=today.isoformat(),
        weekday=_WEEKDAYS[today.weekday()],
        tickers=", ".join(SUPPORTED_TICKERS),
    )
    messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
    try:
        data = json.loads(llm.complete_json(messages, QUERY_SCHEMA))
    except (ValueError, TypeError):
        return {}
    except LLMUnavailableError:
        # Ollama absent : les règles suffisent à lire la question. Utile au mode fine-tuné,
        # qui décide sans Ollama ; en mode original, la décision échouera ensuite avec ce message.
        return {}
    if not isinstance(data, dict):
        return {}
    fields: dict[str, Any] = {}
    if data.get("intention") in set(Intent):
        fields["intent"] = Intent(data["intention"])
    if data.get("ticker") in SUPPORTED_TICKERS:
        fields["ticker"] = data["ticker"]
    try:
        if data.get("as_of"):
            fields["as_of"] = date.fromisoformat(str(data["as_of"]))
    except ValueError:
        pass
    horizon = data.get("horizon_days")
    if isinstance(horizon, int) and not isinstance(horizon, bool) and 1 <= horizon <= 30:
        fields["horizon_days"] = horizon
    if reaction := _reaction(data.get("reponse")):
        fields["reaction"] = reaction
    return fields


def _reaction(text: Any) -> str:
    """Phrase du LLM, ramenée sur une ligne ; vide si elle manque ou dépasse la limite."""
    if not isinstance(text, str):
        return ""
    text = " ".join(text.split())
    if not text or len(text) > MAX_REACTION_CHARS:
        return ""
    return text if text[-1] in ".!?…" else text + "."


def _explicit_date(question: str) -> date | None:
    try:
        if m := _ISO.search(question):
            return date(int(m[1]), int(m[2]), int(m[3]))
        if m := _FR.search(question):
            return date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:  # 2025-02-30, 31/13/2025...
        return None
    return None


def _rule_ticker(question: str) -> str:
    upper = question.upper()
    return next((t for t in SUPPORTED_TICKERS if re.search(rf"\b{t}\b", upper)), DEFAULT_TICKER)


def _rule_horizon(question: str) -> int:
    lower = question.lower()
    if "demain" in lower or "1 jour" in lower:
        return 1
    if "mois" in lower:
        return 20
    return DEFAULT_HORIZON_DAYS
