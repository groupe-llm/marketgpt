"""Pipeline de bout en bout : question -> données -> prompt -> LLM -> Decision."""

from __future__ import annotations

from datetime import date

from marketgpt_contracts import Decision, LLMClient, MarketDataFn, NewsFn, Query
from marketgpt_decision import build_messages, parse_decision
from marketgpt_market_data import get_market_data
from marketgpt_news import get_news

from .clients import get_client
from .query_parser import parse_query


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


def answer(question: str, *, today: date | None = None, **kwargs) -> Decision:
    """Point d'entrée utilisé par l'interface de chat."""
    return decide(parse_query(question, today), **kwargs)
