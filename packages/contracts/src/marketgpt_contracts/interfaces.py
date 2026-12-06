"""Signatures que chaque package doit respecter (permet d'injecter des doublures en test)."""

from __future__ import annotations

from datetime import date
from typing import Protocol

from .models import MarketData, NewsDigest

Message = dict[str, str]  # {"role": "system" | "user" | "assistant", "content": "..."}


class MarketDataFn(Protocol):
    def __call__(self, ticker: str, as_of: date) -> MarketData: ...


class NewsFn(Protocol):
    def __call__(self, ticker: str, as_of: date) -> NewsDigest: ...


class LLMClient(Protocol):
    """N'importe quel modèle : renvoie le texte brut de la réponse."""

    def complete(self, messages: list[Message]) -> str: ...
