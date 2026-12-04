"""Question en langage naturel -> Query. Version à base de regex.

TODO @Xayma : gérer plus de formulations (ou faire extraire ces champs par le LLM).
"""

from __future__ import annotations

import re
from datetime import date

from marketgpt_contracts import DEFAULT_HORIZON_DAYS, DEFAULT_TICKER, SUPPORTED_TICKERS, Query

_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_FR = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")


def parse_query(question: str, today: date | None = None) -> Query:
    if m := _ISO.search(question):
        as_of = date(int(m[1]), int(m[2]), int(m[3]))
    elif m := _FR.search(question):
        as_of = date(int(m[3]), int(m[2]), int(m[1]))
    else:
        as_of = today or date.today()

    upper = question.upper()
    ticker = next((t for t in SUPPORTED_TICKERS if re.search(rf"\b{t}\b", upper)), DEFAULT_TICKER)

    lower = question.lower()
    if "demain" in lower or "1 jour" in lower:
        horizon = 1
    elif "mois" in lower:
        horizon = 20
    else:
        horizon = DEFAULT_HORIZON_DAYS

    return Query(question=question, ticker=ticker, as_of=as_of, horizon_days=horizon)
