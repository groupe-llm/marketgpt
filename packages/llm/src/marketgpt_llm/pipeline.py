"""Pipeline de bout en bout : question -> données -> prompt -> LLM -> Decision.

Deux points d'entrée pour une question en langage naturel :

- `reply(question)` : utilisé par le chat. Renvoie une décision, ou un message quand la question
  n'appelle pas de décision (salutation, hors sujet, actif non couvert).
- `reply_events(question)` : comme `reply`, mais annonce chaque étape (marché, actualités, modèle)
  au moment où elle commence, pour que l'interface affiche l'avancement réel. Une question hors
  sujet ne produit aucune étape, seulement le message.
- `answer(question)` : renvoie toujours une décision (ligne de commande, route /api/ask).

`decide(query)` sert à l'évaluation, avec une Query déjà construite.

L'étape de décision est remplaçable (`decider=`) : l'API s'en sert pour interroger le Qwen
fine-tuné, qui a son propre format d'entrée. Ce paquet ne connaît pas ce modèle : c'est
`marketgpt_eval` qui le charge, et il dépend déjà de `marketgpt_llm`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import date
from enum import StrEnum

from marketgpt_contracts import (
    SUPPORTED_TICKERS,
    Decision,
    DecisionReply,
    LLMClient,
    MarketDataFn,
    MessageReply,
    NewsFn,
    Query,
)
from marketgpt_decision import DECISION_SCHEMA, build_messages, parse_decision
from marketgpt_market_data import get_market_data
from marketgpt_news import get_news

from .clients import get_client
from .query_parser import Intent, Understanding, understand

_EXAMPLE = "« SPY au 12 juin 2025, j'achète ou je vends ? »"
_COVERED = " et ".join(SUPPORTED_TICKERS)

# Partie fixe du message : elle suit la phrase écrite par le LLM et garantit que l'utilisateur
# sait toujours ce que l'outil couvre et comment poser sa question.
MESSAGES: dict[Intent, str] = {
    Intent.OFF_TOPIC: (
        f"Je suis un assistant d'aide à la décision sur le S&P 500 ({_COVERED}). "
        f"Donne-moi une date et je te propose une position argumentée, par exemple : {_EXAMPLE}"
    ),
    Intent.OUT_OF_SCOPE: (
        f"Pour l'instant, je couvre uniquement le S&P 500 ({_COVERED}). "
        f"Tu peux reformuler ta question sur cet indice, par exemple : {_EXAMPLE}"
    ),
}

# Utilisée quand le LLM n'a pas écrit de phrase exploitable.
DEFAULT_REACTIONS: dict[Intent, str] = {Intent.OFF_TOPIC: "Bonjour !", Intent.OUT_OF_SCOPE: ""}


def message_for(understood: Understanding) -> str:
    """Phrase du LLM (ou phrase par défaut) suivie de la partie fixe."""
    reaction = understood.reaction or DEFAULT_REACTIONS[understood.intent]
    return f"{reaction} {MESSAGES[understood.intent]}".strip()


class Step(StrEnum):
    """Étapes d'une décision, annoncées juste avant d'être exécutées."""

    MARKET = "market"  # lecture des cours et des indicateurs
    NEWS = "news"  # tri des actualités
    MODEL = "model"  # appel au LLM qui décide


ChatEvent = Step | DecisionReply | MessageReply

# Autre façon de décider : reçoit la question comprise, annonce ses étapes et finit par la décision.
Decider = Callable[[Query], Iterator[Step | Decision]]


def _decision_events(
    query: Query,
    *,
    llm: LLMClient,
    market_fn: MarketDataFn = get_market_data,
    news_fn: NewsFn = get_news,
) -> Iterator[Step | DecisionReply]:
    yield Step.MARKET
    market = market_fn(query.ticker, query.as_of)
    yield Step.NEWS
    news = news_fn(query.ticker, query.as_of)
    yield Step.MODEL
    messages = build_messages(query, market, news)
    # Génération contrainte par le schéma quand le client le permet (Ollama) : moins de 502.
    structured = getattr(llm, "complete_json", None)
    raw = structured(messages, DECISION_SCHEMA) if structured else llm.complete(messages)
    yield DecisionReply(decision=parse_decision(raw, query))


def _last(events: Iterator[ChatEvent]) -> ChatEvent:
    """Déroule les étapes sans les afficher et renvoie le résultat final."""
    *_, final = events
    return final


def decide(
    query: Query,
    *,
    llm: LLMClient | None = None,
    market_fn: MarketDataFn = get_market_data,
    news_fn: NewsFn = get_news,
) -> Decision:
    """Point d'entrée utilisé par l'évaluation (Query déjà construite)."""
    events = _decision_events(query, llm=llm or get_client(), market_fn=market_fn, news_fn=news_fn)
    return _last(events).decision


def reply_events(
    question: str, *, today: date | None = None, decider: Decider | None = None, **kwargs
) -> Iterator[ChatEvent]:
    """Comme `reply`, en annonçant les étapes. Le dernier événement est toujours la réponse.

    Le même client sert deux fois : pour comprendre la question (si le client sait répondre
    selon un schéma JSON, comme `OllamaClient`), puis pour décider. Avec `decider`, seule la
    compréhension passe par ce client ; la décision et ses étapes viennent du décideur.
    """
    llm = kwargs.pop("llm", None) or get_client()
    understood = understand(question, today, llm=llm)
    if understood.intent is not Intent.DECISION:
        yield MessageReply(text=message_for(understood))
        return
    if decider is None:
        yield from _decision_events(understood.query, llm=llm, **kwargs)
        return
    for event in decider(understood.query):
        yield event if isinstance(event, Step) else DecisionReply(decision=event)


def reply(question: str, *, today: date | None = None, **kwargs) -> DecisionReply | MessageReply:
    """Point d'entrée du chat : une décision, ou un message si la question n'en appelle pas."""
    return _last(reply_events(question, today=today, **kwargs))


def answer(question: str, *, today: date | None = None, **kwargs) -> Decision:
    """Toujours une décision, même pour une question hors sujet (comportement d'origine)."""
    llm = kwargs.pop("llm", None) or get_client()
    return decide(understand(question, today, llm=llm).query, llm=llm, **kwargs)
