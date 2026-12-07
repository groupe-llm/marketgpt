"""Refresh a dedicated prospective SPY tape, then advance pending paper portfolios."""

import argparse
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from marketgpt_market_data import collect
from marketgpt_news import collect as news

from . import lab
from .tape import Article, Bar, Opening, Tape, digest, times
from .training.data import read, save


def update_prices(feed, frame, observed):
    bars = list(feed.bars)
    opening = feed.opening
    for day, row in frame.sort_index().iterrows():
        if day <= bars[-1].session:
            continue
        start, close = times(day)
        if observed < start:
            continue
        if row["Stock Splits"] != 0:
            raise ValueError(f"{day}: split requires a new accounting methodology")
        if not opening or opening.session != day:
            opening = Opening(session=day, price=row.Open, available_at=observed)
        elif opening.price != row.Open:
            raise ValueError(f"{day}: provider revised the observed opening")
        if observed >= close + collect.PUBLICATION_DELAY:
            dividend = float(row.get("Dividends", 0) or 0) if feed.dividends else 0
            bars.append(
                Bar(
                    session=day,
                    open=row.Open,
                    close=row.Close,
                    available_at=observed,
                    dividend=dividend,
                )
            )
    return Tape.model_validate({**feed.model_dump(), "bars": bars, "opening": opening})


def collect_news(day, score):
    key = news.api_key()
    page, pages, items = 1, 1, []
    while page <= pages:
        batch = news.fetch_page(day.year, page, key, since=day - timedelta(days=1), until=day)
        items.extend(batch["results"])
        pages = batch["pages"]
        page += 1
        if page <= pages:
            import time

            time.sleep(news.REQUEST_PAUSE_S)
    articles = news.select(items)
    scorer = None
    if score and articles:
        values, scorer = news.finbert_scores([f"{a['headline']}. {a['summary']}" for a in articles])
        for a, value in zip(articles, values, strict=True):
            a["sentiment"] = value
    return articles, scorer


def refresh(path, include_news=False, sentiment=False):
    feed = Tape.model_validate(read(path))
    if feed.kind != "archive":
        raise ValueError("A separate real-data archive is required")
    if feed.news and not feed.version.startswith("forward+observed-news-"):
        raise ValueError("Initialize the forward collector from a prices-only seed")
    day = datetime.now(ZoneInfo("America/New_York")).date()
    if include_news:
        articles, scorer = collect_news(day, sentiment)
        observed = datetime.now(UTC)
        versions = {a.url: a for a in feed.news}
        receipts_path = path.with_name("forward-news-receipts.json")
        receipts = read(receipts_path) if receipts_path.exists() else {}
        for raw in articles:
            article = Article.model_validate(raw)
            prior = versions.get(article.url)
            known = prior and digest(prior.model_dump(mode="json")) in receipts
            if known and prior.model_dump(exclude={"available_at"}) == article.model_dump(
                exclude={"available_at"}
            ):
                continue
            versions[article.url] = article.model_copy(
                update={"available_at": max(article.available_at, observed)}
            )
        feed = feed.model_copy(update={"news": list(versions.values())})
        for raw in articles:
            a = versions[raw["url"]]
            receipts[digest(a.model_dump(mode="json"))] = a.available_at.isoformat()
        save(receipts_path, receipts)
        if scorer:
            save(path.with_name("forward-news-scorer.json"), scorer)
    start = feed.bars[-1].session
    frame = collect.download(start=start, end=day + timedelta(days=1))
    feed = update_prices(feed, frame, datetime.now(UTC))
    raw = feed.model_dump(mode="json")
    fingerprint = digest([raw["bars"], raw["opening"], raw["news"]])
    raw["version"] = "forward+observed-news-" + fingerprint[:16]
    save(path, raw)
    return raw["version"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--news", action="store_true")
    parser.add_argument("--sentiment", action="store_true")
    args = parser.parse_args()
    path = Path(os.environ["MARKETGPT_ARCHIVE"])
    if path.name != "forward.json":
        parser.error("Use a dedicated copy named forward.json; keep the research archive frozen")
    if args.sentiment and not args.news:
        parser.error("--sentiment requires --news")
    version = refresh(path, args.news, args.sentiment)
    lab.tick()
    failed = [r["id"] for r in lab.history() if r["status"] == "failed"]
    print(f"{version} | {datetime.now(UTC).isoformat()} | failed={failed}", flush=True)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
