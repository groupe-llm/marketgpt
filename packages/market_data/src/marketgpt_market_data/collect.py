"""Collecte des cours quotidiens SPY (Yahoo Finance via yfinance).

Produit deux fichiers :

* un CSV brut avec tout l'historique Yahoo (Open, High, Low, Close, Adj Close, Volume) ;
* l'archive horodatée au format ``Tape`` attendue par ``marketgpt_eval`` (MARKETGPT_ARCHIVE).

Usage depuis la racine du dépôt :

    uv run python -m marketgpt_market_data.collect
    uv run python -m marketgpt_market_data.collect --archive-start 2022-01-03 --archive-end 2026-11-30

(sans argument, l'archive va du 2022-01-03 à la dernière séance clôturée).
"""  # noqa: E501

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import exchange_calendars as xc
import pandas as pd

from .api import CSV_PATH

ARCHIVE_PATH = CSV_PATH.parents[1] / "archive" / "spy-point-in-time.json"

FIRST_SESSION = date(1993, 1, 29)  # première cotation de SPY
COLUMNS = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]
# Le prix de clôture officiel (enchère de clôture) est publié quelques minutes après 16h.
# Doit rester < 15 min : le snapshot du laboratoire coupe à clôture + 15 min.
PUBLICATION_DELAY = timedelta(minutes=10)
DECIMALS = 4  # efface le bruit float32 de Yahoo sans perdre les cotations en 1/64 d'avant 2001


def calendar():
    return xc.get_calendar("XNYS", start="1990-01-01")


def available_at(session: date) -> datetime:
    """Instant où la clôture de la séance est connue (heure de New York, avec fuseau)."""
    close = calendar().session_close(str(session)) + PUBLICATION_DELAY
    return close.tz_convert("America/New_York").to_pydatetime()


def download(ticker: str = "SPY", start: date = FIRST_SESSION, end: date | None = None):
    import yfinance as yf

    end = end or date.today() + timedelta(days=1)  # borne de fin exclusive chez yfinance
    df = yf.download(
        ticker,
        start=str(start),
        end=str(end),
        interval="1d",
        auto_adjust=False,  # Open/Close bruts : pas d'ajustement des dividendes
        actions=True,
        multi_level_index=False,
        progress=False,
    )
    if df is None or df.empty:
        raise RuntimeError(f"Aucune donnée renvoyée par Yahoo pour {ticker}")
    df = df[[*COLUMNS, "Dividends", "Stock Splits"]].copy()
    df.index = pd.to_datetime(df.index).date
    df.index.name = "session"
    df[COLUMNS[:-1]] = df[COLUMNS[:-1]].round(DECIMALS)
    df["Volume"] = df["Volume"].astype("int64")
    return df


def drop_incomplete(df, now: datetime | None = None):
    """Retire les séances dont la clôture n'est pas encore publiée (barre en cours de journée)."""
    now = now or datetime.now(UTC)
    return df[[available_at(d) <= now for d in df.index]]


def check(df) -> list[str]:
    """Contrôles d'intégrité. Renvoie la liste des problèmes (vide = OK)."""
    problems = []
    if df.index.has_duplicates:
        problems.append("séances en double")
    if df[COLUMNS].isna().any().any():
        problems.append(f"valeurs manquantes : {df[df[COLUMNS].isna().any(axis=1)].index.tolist()}")
    expected = [s.date() for s in calendar().sessions_in_range(str(df.index[0]), str(df.index[-1]))]
    missing = sorted(set(expected) - set(df.index))
    extra = sorted(set(df.index) - set(expected))
    if missing:
        problems.append(f"{len(missing)} séances XNYS absentes : {missing[:10]}")
    if extra:
        problems.append(f"{len(extra)} dates hors calendrier XNYS : {extra[:10]}")
    if not df.index.is_monotonic_increasing:
        problems.append("séances hors ordre")
    prices = df[["Open", "High", "Low", "Close"]]
    if (prices <= 0).any().any():
        problems.append("prix nuls ou négatifs")
    body = df[["Open", "Close"]]
    bad = df[(df.High < body.max(axis=1)) | (df.Low > body.min(axis=1))]
    if len(bad):
        problems.append(f"{len(bad)} barres incohérentes (High/Low) : {bad.index.tolist()[:10]}")
    if (df.Volume <= 0).any():
        problems.append(f"volume nul : {df[df.Volume <= 0].index.tolist()[:10]}")
    return problems


def to_tape(df, start: date, end: date, version: str) -> dict:
    window = df[(df.index >= start) & (df.index <= end)]
    if len(window) < 2:
        raise ValueError(f"Moins de deux séances entre {start} et {end}")
    expected = [s.date() for s in calendar().sessions_in_range(str(start), str(end))]
    if list(window.index) != expected:
        raise ValueError("Couverture XNYS incomplète sur la période demandée")
    if "Stock Splits" in window and (window["Stock Splits"] != 0).any():
        raise ValueError("Split incompatible avec la méthodologie de rendement brut")
    problems = check(window)
    if problems:
        raise ValueError("Archive refusée : " + " ; ".join(problems))
    import yfinance as yf

    dividends = window["Dividends"] if "Dividends" in window else None
    if dividends is not None and (dividends.isna().any() or (dividends < 0).any()):
        raise ValueError("Archive refusée : dividendes manquants ou négatifs")
    return dict(
        symbol="SPY",
        kind="archive",
        methodology="price-return-cash-dividends",
        source=(
            f"Yahoo Finance via yfinance {yf.__version__}, auto_adjust=False "
            "(reconstruction rétrospective, révisions possibles ; dividendes en espèces "
            "à la date de détachement, non réinvestis). "
            "Disponibilité estimée : clôture XNYS + "
            f"{int(PUBLICATION_DELAY.total_seconds() // 60)} min."
        ),
        version=version,
        bars=[
            dict(
                session=str(d),
                open=float(row.Open),
                close=float(row.Close),
                available_at=available_at(d).isoformat(),
                **(
                    {"dividend": float(row.Dividends)}
                    if dividends is not None and row.Dividends
                    else {}
                ),
            )
            for d, row in window.iterrows()
        ],
        news=[],
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--csv", type=Path, default=CSV_PATH)
    p.add_argument("--archive", type=Path, default=ARCHIVE_PATH)
    p.add_argument("--archive-start", type=date.fromisoformat, default=date(2022, 1, 3))
    p.add_argument("--archive-end", type=date.fromisoformat, default=None)
    args = p.parse_args(argv)

    df = drop_incomplete(download())
    for problem in check(df):
        print(f"[avertissement historique complet] {problem}")
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.csv)
    print(f"CSV : {args.csv} ({len(df)} séances, {df.index[0]} -> {df.index[-1]})")

    end = args.archive_end or df.index[-1]
    fetched = datetime.now(UTC).strftime("%Y%m%dT%H%MZ")
    tape = to_tape(df, args.archive_start, end, version=f"yahoo-{fetched}")
    args.archive.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.archive.with_suffix(".tmp")
    tmp.write_text(json.dumps(tape, indent=1), encoding="utf-8")
    tmp.replace(args.archive)
    print(
        f"Archive : {args.archive} ({len(tape['bars'])} séances, "
        f"{tape['bars'][0]['session']} -> {tape['bars'][-1]['session']})\n"
        f"SHA-256 : {sha256(args.archive)}"
    )


if __name__ == "__main__":
    main()
