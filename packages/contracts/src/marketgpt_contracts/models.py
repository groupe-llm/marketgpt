"""Modèles de données échangés entre les packages.

⚠ Ce fichier est le contrat de toute l'équipe : toute modification passe par une PR
relue par au moins une personne de chaque package concerné.

Les validateurs "anti-fuite du futur" sont ici exprès : si un package renvoie une donnée
postérieure à `as_of`, l'objet refuse de se construire.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

SUPPORTED_TICKERS: tuple[str, ...] = ("SPY",)
DEFAULT_TICKER = "SPY"
DEFAULT_HORIZON_DAYS = 5  # en jours de bourse (1 semaine). À confirmer en équipe.

DISCLAIMER = (
    "Aide à la décision expérimentale issue d'un projet étudiant. "
    "Ceci n'est pas un conseil financier."
)


# --------------------------------------------------------------------------- entrée


class Query(BaseModel):
    """Question utilisateur une fois interprétée (sortie du parseur de la tâche 3)."""

    question: str
    ticker: str = DEFAULT_TICKER
    as_of: date = Field(description="Date de décision : rien après cette date ne doit être vu")
    horizon_days: int = Field(DEFAULT_HORIZON_DAYS, ge=1, le=30)


# --------------------------------------------------------------- tâche 1 : marché


class PricePoint(BaseModel):
    date: date
    close: float = Field(gt=0)
    volume: int | None = None


class Indicators(BaseModel):
    return_1d: float = Field(description="Rendement simple sur 1 jour de bourse")
    return_5d: float
    return_20d: float
    sma_20: float = Field(description="Moyenne mobile simple des clôtures sur 20 jours")
    sma_50: float
    volatility_20d: float = Field(description="Écart-type annualisé des rendements sur 20 jours")
    rsi_14: float = Field(ge=0, le=100)


class MarketData(BaseModel):
    ticker: str
    as_of: date
    close: float = Field(gt=0, description="Dernière clôture connue à as_of")
    indicators: Indicators
    history: list[PricePoint] = Field(default_factory=list, description="Clôtures récentes ≤ as_of")
    source: str = Field(description="Ex : 'yahoo'")

    @model_validator(mode="after")
    def _no_future_leak(self) -> MarketData:
        late = [p.date for p in self.history if p.date > self.as_of]
        if late:
            raise ValueError(f"Fuite du futur : historique au {late[0]} > as_of={self.as_of}")
        return self


# ------------------------------------------------------------- tâche 2 : actualités


class NewsItem(BaseModel):
    title: str
    source: str
    published_at: datetime
    url: str | None = None
    summary: str = ""
    relevance: float = Field(1.0, ge=0, le=1)
    sentiment: float | None = Field(None, ge=-1, le=1)


class NewsDigest(BaseModel):
    ticker: str
    as_of: date
    items: list[NewsItem] = Field(default_factory=list)
    summary: str = Field("", description="Résumé global des actualités, prêt pour le prompt")

    @model_validator(mode="after")
    def _no_future_leak(self) -> NewsDigest:
        # Règle simple : publié au plus tard le jour as_of. (À affiner : avant la clôture ?)
        late = [i for i in self.items if i.published_at.date() > self.as_of]
        if late:
            raise ValueError(
                f"Fuite du futur : article '{late[0].title}' publié le "
                f"{late[0].published_at.date()} > as_of={self.as_of}"
            )
        return self


# ------------------------------------------------------------ tâche 4 : décision


class Action(StrEnum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


class Decision(BaseModel):
    ticker: str
    as_of: date
    horizon_days: int
    action: Action
    # Absente quand le modèle n'en donne pas (Qwen fine-tuné) : on n'invente pas de chiffre.
    confidence: float | None = Field(default=None, ge=0, le=1)
    justification: str
    key_factors: list[str] = Field(default_factory=list)
    # Modèle qui a répondu, affiché sur la carte (« Qwen3-8B fine-tuné (high) »). None : original.
    model: str | None = None
    # Remarques ajoutées par le système, pas par le modèle (séance utilisée, date déjà vue…).
    notes: list[str] = Field(default_factory=list)
    disclaimer: str = DISCLAIMER


# ------------------------------------------------------------ réponses du chat


class DecisionReply(BaseModel):
    """Réponse du chat sous forme de décision (carte de recommandation)."""

    kind: Literal["decision"] = "decision"
    decision: Decision


class MessageReply(BaseModel):
    """Réponse du chat sous forme de texte simple.

    Sert quand la question n'appelle pas de décision : salutation, hors sujet, actif non couvert.
    Servira aussi pour l'analyse d'une période.
    """

    kind: Literal["message"] = "message"
    text: str = Field(min_length=1)


ChatReply = Annotated[DecisionReply | MessageReply, Field(discriminator="kind")]
