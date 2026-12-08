"""Collecte des actualités de marché historiques (The Guardian Open Platform).

Trois étapes, depuis la racine du dépôt :

    # 1. Télécharger les articles des rubriques marchés (cache par année dans data/raw/guardian/)
    uv run python -m marketgpt_news.collect fetch --start 2022 --end 2026

    # 2. Filtrer, noter la pertinence, calculer le sentiment FinBERT, écrire data/news/
    uv run --with transformers --with torch python -m marketgpt_news.collect build

    # 3. Ajouter les news et le fichier de reçus à l'archive SPY du laboratoire
    uv run python -m marketgpt_news.collect merge

La clé est lue dans GUARDIAN_API_KEY (variable d'environnement ou fichier .env).
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[4]
RAW_DIR = ROOT / "data" / "raw" / "guardian"
NEWS_PATH = ROOT / "data" / "news" / "spy-news.json"
ARCHIVE_PATH = ROOT / "data" / "archive" / "spy-point-in-time.json"
RECEIPTS_PATH = ROOT / "data" / "archive" / "first-seen.json"

NEW_YORK = ZoneInfo("America/New_York")
SOURCE = "The Guardian"
API = "https://content.guardianapis.com/search"
TAGS = ("business/stock-markets", "business/useconomy", "business/federal-reserve")
PAGE_SIZE = 200
REQUEST_PAUSE_S = 1.1  # clé développeur : 1 requête par seconde
FINBERT = "ProsusAI/finbert"

# --------------------------------------------------------------------------- sélection

# Mention explicite du marché actions américain : pertinence maximale.
US_MARKET = re.compile(
    r"\b(Wall Street|S&P|Standard & Poor|Dow Jones|Dow|Nasdaq|US stocks?|US shares|"
    r"US markets?|American stocks)\b",
    re.IGNORECASE,
)
# Macroéconomie américaine qui fait bouger l'indice.
US_MACRO = re.compile(
    r"\b(Fed|Federal Reserve|Powell|US (inflation|economy|jobs|interest rates?|recession|"
    r"GDP|tariffs?)|Treasur(y|ies)|non-farm payrolls)\b",
    re.IGNORECASE,
)
# Vocabulaire économique : exigé pour les rubriques larges (useconomy couvre aussi la société).
ECONOMY = re.compile(
    r"\b(inflation|interest rates?|rate (cut|hike)s?|tariffs?|jobs|unemployment|recession|"
    r"GDP|growth|economy|economic|markets?|stocks?|shares|bonds?|yields?|banks?|banking|"
    r"dollar|debt|deficit|earnings|profits?)\b",
    re.IGNORECASE,
)
# Vocabulaire de marché : exigé pour les articles marchés non américains.
MARKETS = re.compile(
    r"\b(stocks?|shares|markets?|sell-?off|rally|indices|index|oil|crude|gold|bitcoin|"
    r"bonds?|yields?|investors?)\b",
    re.IGNORECASE,
)
EXCLUDED_TONES = {"tone/letters", "tone/obituaries", "tone/comment", "tone/quizzes"}
LIVE_BLOG = "tone/minutebyminute"


def _tags(item: dict) -> set[str]:
    return {t["id"] for t in item.get("tags") or []}


def _clean(text: str | None) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def summary(item: dict) -> str:
    return _clean((item.get("fields") or {}).get("trailText"))[:500]


def relevance(item: dict) -> float | None:
    """Pertinence pour SPY, None si l'article est écarté.

    1.0 : marché actions américain cité ; 0.7 : macro américaine (rubrique ou mention) ;
    0.4 : autres articles marchés (souvent Londres ou Europe).
    """
    tags = _tags(item)
    if item.get("type") not in {"article", "liveblog"} or tags & EXCLUDED_TONES:
        return None
    text = f"{item.get('webTitle', '')} {summary(item)}"
    if US_MARKET.search(text):
        return 1.0
    us_tags = tags & {"business/useconomy", "business/federal-reserve"}
    if US_MACRO.search(text) or (us_tags and ECONOMY.search(text)):
        return 0.7
    if "business/stock-markets" in tags and MARKETS.search(text):
        return 0.4
    return None


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(NEW_YORK)


def timestamps(item: dict) -> tuple[datetime, datetime]:
    """(published_at, available_at) en heure de New York.

    Le texte récupéré est la dernière version de l'article : il n'est considéré disponible
    qu'à sa dernière date de publication affichée. Le titre final d'un live blog
    (« … – as it happened ») est écrit en fin de journée : disponible à 23:59:59 seulement,
    donc utilisable à partir de la séance suivante.
    """
    fields = item.get("fields") or {}
    shown = _parse(item["webPublicationDate"])
    first = _parse(fields["firstPublicationDate"]) if fields.get("firstPublicationDate") else shown
    published = min(first, shown)
    available = max(first, shown)
    if item.get("type") == "liveblog" or LIVE_BLOG in _tags(item):
        available = max(available, available.replace(hour=23, minute=59, second=59))
    return published, available


def to_article(item: dict, score: float) -> dict:
    published, available = timestamps(item)
    return dict(
        symbol="SPY",
        headline=_clean(item["webTitle"]),
        source=SOURCE,
        published_at=published.isoformat(),
        available_at=available.isoformat(),
        summary=summary(item),
        url=item.get("webUrl"),
        sentiment=None,
        relevance=score,
    )


def select(items: list[dict]) -> list[dict]:
    """Articles retenus, dédoublonnés par identifiant, triés chronologiquement."""
    articles, seen = [], set()
    for item in items:
        score = relevance(item)
        if score is None or item["id"] in seen:
            continue
        seen.add(item["id"])
        articles.append(to_article(item, score))
    return sorted(articles, key=lambda a: a["published_at"])


# --------------------------------------------------------------------------- collecte


def api_key() -> str:
    key = os.getenv("GUARDIAN_API_KEY")
    env_file = ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "GUARDIAN_API_KEY":
                key = value.strip().strip("\"'")
    if not key:
        raise RuntimeError("GUARDIAN_API_KEY absente : l'ajouter dans .env")
    return key


def fetch_page(year: int, page: int, key: str, *, since=None, until=None) -> dict:
    params = {
        "tag": "|".join(TAGS),  # « | » = OU
        "from-date": str(since or f"{year}-01-01"),
        "to-date": str(until or f"{year}-12-31"),
        "use-date": "published",
        "order-by": "oldest",
        "page-size": PAGE_SIZE,
        "page": page,
        "show-fields": "trailText,firstPublicationDate,lastModified",
        "show-tags": "keyword,tone,type",
        "api-key": key,
    }
    try:
        with urllib.request.urlopen(f"{API}?{urllib.parse.urlencode(params)}", timeout=60) as r:
            raw = r.read()
    except urllib.error.HTTPError as exc:  # ne jamais afficher l'URL : elle contient la clé
        raise RuntimeError(f"Guardian {year} page {page} : HTTP {exc.code} {exc.reason}") from None
    return dict(raw_sha256=hashlib.sha256(raw).hexdigest(), **json.loads(raw)["response"])


def fetch(start: int, end: int, raw_dir: Path = RAW_DIR, refresh: bool = False) -> None:
    key = api_key()
    raw_dir.mkdir(parents=True, exist_ok=True)
    for year in range(start, end + 1):
        path = raw_dir / f"{year}.json"
        if path.exists() and not refresh and year < date.today().year:
            print(f"{year} : déjà en cache")
            continue
        results, hashes, page, pages = [], [], 1, 1
        while page <= pages:
            response = fetch_page(year, page, key)
            results += response["results"]
            hashes.append(response["raw_sha256"])
            pages = response["pages"]
            page += 1
            time.sleep(REQUEST_PAUSE_S)
        path.write_text(
            json.dumps(
                dict(
                    year=year,
                    tags=TAGS,
                    fetched_at=datetime.now(UTC).isoformat(),
                    page_sha256=hashes,
                    results=results,
                ),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        print(f"{year} : {len(results)} articles ({pages} pages)")


# --------------------------------------------------------------------------- sentiment


def finbert_scores(texts: list[str], batch_size: int = 32) -> tuple[list[float], dict]:
    """Score signé P(positif) - P(négatif), même convention que la branche feat/news."""
    import torch
    import transformers
    from huggingface_hub import model_info

    revision = model_info(FINBERT).sha  # révision épinglée et enregistrée
    classify = transformers.pipeline(
        "text-classification", model=FINBERT, revision=revision, top_k=None, device=-1
    )
    scores = []
    for i in range(0, len(texts), batch_size):
        for result in classify(texts[i : i + batch_size], truncation=True, max_length=512):
            p = {r["label"].lower(): r["score"] for r in result}
            scores.append(round(p.get("positive", 0.0) - p.get("negative", 0.0), 4))
        print(f"  sentiment {min(i + batch_size, len(texts))}/{len(texts)}", end="\r")
    print()
    meta = dict(
        model=FINBERT,
        revision=revision,
        transformers=transformers.__version__,
        torch=torch.__version__,
        text="headline + '. ' + summary",
    )
    return scores, meta


def build(raw_dir: Path = RAW_DIR, output: Path = NEWS_PATH, sentiment: bool = True) -> list:
    files = sorted(raw_dir.glob("*.json"))
    if not files:
        raise SystemExit(f"Aucune année dans {raw_dir} : lancer d'abord `fetch`")
    years, items = [], []
    for path in files:
        year = json.loads(path.read_text(encoding="utf-8"))
        items += year["results"]
        years.append({k: year[k] for k in ("year", "tags", "fetched_at", "page_sha256")})
    articles = select(items)
    sentiment_meta = None
    if sentiment:
        texts = [f"{a['headline']}. {a['summary']}" for a in articles]
        scores, sentiment_meta = finbert_scores(texts)
        for article, score in zip(articles, scores, strict=True):
            article["sentiment"] = score
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            dict(
                source=f"{SOURCE} Open Platform ({', '.join(TAGS)})",
                built_at=datetime.now(UTC).isoformat(),
                timestamps=(
                    "published_at = première publication. available_at = dernière date de "
                    "publication affichée (texte récupéré = dernière version) ; live blogs : "
                    "23:59:59 New York. Horodatages déclarés par l'éditeur."
                ),
                sentiment=sentiment_meta,
                years=years,
                articles=articles,
            ),
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    by_score = {s: sum(a["relevance"] == s for a in articles) for s in (1.0, 0.7, 0.4)}
    print(f"{len(articles)} articles retenus sur {len(items)} {by_score} -> {output}")
    return articles


# --------------------------------------------------------------------------- archive


def merge(
    news_path: Path = NEWS_PATH,
    archive_path: Path = ARCHIVE_PATH,
    receipts_path: Path = RECEIPTS_PATH,
    assume_published: timedelta | None = None,
) -> None:
    """Ajoute les articles à l'archive Tape et écrit le fichier de reçus de training.data.

    Par défaut, la construction locale atteste la disponibilité de cette version du texte et
    du score : une reconstruction récente exclut donc les articles des décisions anciennes.
    Avec assume_published, chaque article est supposé disponible à sa date normalisée
    (dernière version, fin de journée pour un direct) plus ce délai. Cette hypothèse n'est
    pas attestée ; elle est inscrite dans la source et la version de l'archive.
    """
    from marketgpt_eval.tape import Article, Tape, digest  # validation au format du laboratoire

    news = json.loads(news_path.read_text(encoding="utf-8"))
    if news["sentiment"] is None:
        print("Attention : articles sans sentiment (build lancé avec --no-sentiment)")
    tape = json.loads(archive_path.read_text(encoding="utf-8"))
    first, last = tape["bars"][0]["session"], tape["bars"][-1]["session"]
    articles = [
        Article.model_validate(a)
        for a in news["articles"]
        if first <= a["published_at"][:10] <= last
    ]
    observed = datetime.fromisoformat(news["built_at"])
    if observed.utcoffset() is None:
        raise ValueError("Horodatage de construction sans fuseau")
    if assume_published is None:
        label = f"observed-news-{news['built_at'][:10]}"
        note = ""
        articles = [
            a.model_copy(update={"available_at": max(a.available_at, observed)}) for a in articles
        ]
    else:
        if assume_published < timedelta(0):
            raise ValueError("Le délai de disponibilité ne peut pas être négatif")
        minutes = int(assume_published.total_seconds() // 60)
        label = f"assumed-news-{news['built_at'][:10]}-pub{minutes}m"
        note = f", disponibilité supposée publication + {minutes} min (non attestée)"
        articles = [
            a.model_copy(update={"available_at": a.available_at + assume_published})
            for a in articles
        ]
    tape["news"] = [a.model_dump(mode="json") for a in articles]
    model = news["sentiment"]
    scorer = f"{model['model']}@{model['revision'][:12]}" if model else "absent"
    prices = tape["source"].split(" | News :")[0]
    tape["source"] = f"{prices} | News : {news['source']}, sentiment {scorer}{note}"
    tape["version"] = tape["version"].split("+")[0] + f"+{label}"
    Tape.model_validate(tape)
    receipts = {digest(a.model_dump(mode="json")): a.available_at.isoformat() for a in articles}
    for path, value in ((archive_path, tape), (receipts_path, receipts)):
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
    sha = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    print(f"{len(articles)} articles ajoutés à {archive_path}")
    print(f"Reçus : {receipts_path}")
    print(f"SHA-256 : {sha}")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch", help="télécharger les articles des rubriques marchés")
    f.add_argument("--start", type=int, default=2022)
    f.add_argument("--end", type=int, default=date.today().year)
    f.add_argument("--refresh", action="store_true", help="retélécharger les années en cache")
    b = sub.add_parser("build", help="filtrer les articles et calculer le sentiment")
    b.add_argument("--no-sentiment", action="store_true")
    m = sub.add_parser("merge", help="ajouter les news à l'archive SPY et écrire les reçus")
    m.add_argument(
        "--assume-published",
        type=int,
        metavar="MINUTES",
        help="supposer chaque article disponible à sa publication + MINUTES "
        "(hypothèse non attestée, inscrite dans l'archive)",
    )
    args = p.parse_args(argv)
    if args.command == "fetch":
        fetch(args.start, args.end, refresh=args.refresh)
    elif args.command == "build":
        build(sentiment=not args.no_sentiment)
    else:
        delay = None if args.assume_published is None else timedelta(minutes=args.assume_published)
        merge(assume_published=delay)


if __name__ == "__main__":
    main()
