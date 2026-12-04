"""Série de prix synthétique et déterministe (marche aléatoire) pour avancer sans API."""

from __future__ import annotations

import hashlib
import math
import random
from datetime import date, timedelta

ORIGIN = date(2015, 1, 2)


def synthetic_series(ticker: str, end: date) -> list[tuple[date, float]]:
    """Clôtures quotidiennes (jours ouvrés) de ORIGIN à `end` inclus. Même ticker = même série."""
    seed = int(hashlib.sha256(ticker.encode()).hexdigest()[:8], 16)
    rng = random.Random(seed)
    price, out, d = 100.0, [], ORIGIN
    while d <= end:
        if d.weekday() < 5:
            price *= math.exp(rng.gauss(0.0003, 0.011))
            out.append((d, round(price, 2)))
        d += timedelta(days=1)
    return out
