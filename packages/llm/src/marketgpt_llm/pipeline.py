"""Pipeline de bout en bout : question -> données -> prompt -> LLM -> Decision.

Deux points d'entrée pour une question en langage naturel :

- `reply(question)` : utilisé par le chat. Renvoie une décision, ou un message quand la question
  n'appelle pas de décision (salutation, hors sujet, actif non couvert).
- `answer(question)` : renvoie toujours une décision (ligne de commande, route /api/ask).

`decide(query)` sert à l'évaluation, avec une Query déjà construite.
"""

from __future__ import annotations

from datetime import date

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
from marketgpt_decision import build_messages, parse_decision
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


def decide(
    query: Query,
    *,
    llm: LLMClient | None = None,
    market_fn: MarketDataFn = get_market_data,
    news_fn: NewsFn = get_news,
) -> Decision:
    """Point d'entrée utilisé par l'évaluation (Query déjà construite)."""
    market = market_fn(query.ticker, query.as_of)
    news = news_fn(query.ticker, query.as_of)
    messages = build_messages(query, market, news)
    raw = (llm or get_client()).complete(messages)
    return parse_decision(raw, query)


def reply(question: str, *, today: date | None = None, **kwargs) -> DecisionReply | MessageReply:
    """Point d'entrée du chat : une décision, ou un message si la question n'en appelle pas.

    Le même client sert deux fois : pour comprendre la question (si le client sait répondre
    selon un schéma JSON, comme `OllamaClient`), puis pour décider.
    """
    llm = kwargs.pop("llm", None) or get_client()
    understood = understand(question, today, llm=llm)
    if understood.intent is not Intent.DECISION:
        return MessageReply(text=message_for(understood))
    return DecisionReply(decision=decide(understood.query, llm=llm, **kwargs))


def answer(question: str, *, today: date | None = None, **kwargs) -> Decision:
    """Toujours une décision, même pour une question hors sujet (comportement d'origine)."""
    llm = kwargs.pop("llm", None) or get_client()
    return decide(understand(question, today, llm=llm).query, llm=llm, **kwargs)
