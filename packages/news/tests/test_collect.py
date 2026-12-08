import json
from datetime import date, datetime, timedelta

import pytest
from marketgpt_news import collect, get_news


def item(title, when="2025-06-10T14:32:05Z", tags=("business/stock-markets",), **extra):
    """Article au format de l'API Guardian (search, show-fields et show-tags)."""
    base = dict(
        id=f"business/{abs(hash((title, when)))}",
        type="article",
        webTitle=title,
        webPublicationDate=when,
        webUrl=f"https://www.theguardian.com/business/{abs(hash((title, when)))}",
        fields={"trailText": "", "firstPublicationDate": when},
        tags=[{"id": t} for t in tags],
    )
    return base | extra


def test_us_market_story_gets_full_relevance():
    assert collect.relevance(item("Wall Street slides as tariffs bite")) == 1.0


def test_us_macro_story_gets_medium_relevance():
    assert collect.relevance(item("Powell signals patience on rate cuts")) == 0.7


def test_us_economy_tag_needs_economic_vocabulary():
    tags = ("business/useconomy",)
    assert collect.relevance(item("US jobs growth slows sharply", tags=tags)) == 0.7
    assert collect.relevance(item("Americans brace for a harsh winter", tags=tags)) is None


def test_other_market_story_needs_market_vocabulary():
    assert collect.relevance(item("FTSE 100 shares hit record high")) == 0.4
    assert collect.relevance(item("Water regulator to be abolished")) is None


def test_opinion_and_letters_are_dropped():
    tags = ("business/stock-markets", "tone/comment")
    assert collect.relevance(item("Wall Street is in a bubble", tags=tags)) is None


def test_trail_text_html_is_cleaned():
    article = item("Stocks rise", fields={"trailText": "<strong>Dow</strong> up &amp; away"})
    assert collect.summary(article) == "Dow up & away"


def test_republished_article_is_available_at_last_version():
    article = item(
        "Stocks rise",
        when="2025-06-11T15:00:00Z",
        fields={"firstPublicationDate": "2025-06-10T13:00:00Z"},
    )
    published, available = collect.timestamps(article)
    assert published.isoformat() == "2025-06-10T09:00:00-04:00"
    assert available.isoformat() == "2025-06-11T11:00:00-04:00"


def test_live_blog_is_available_only_at_end_of_day():
    blog = item("Stocks fall – as it happened", when="2025-06-10T07:00:00Z", type="liveblog")
    published, available = collect.timestamps(blog)
    assert published.isoformat() == "2025-06-10T03:00:00-04:00"
    assert available.isoformat() == "2025-06-10T23:59:59-04:00"


def test_select_deduplicates_and_sorts():
    first = item("Stocks fall", when="2025-06-10T15:00:00Z")
    items = [item("Stocks rise", when="2025-06-11T15:00:00Z"), first, first, item("Gardening")]
    assert [a["headline"] for a in collect.select(items)] == ["Stocks fall", "Stocks rise"]


@pytest.fixture
def news_file(tmp_path):
    items = [
        item("Wall Street slides on tariff fears", when="2025-06-09T15:00:00Z"),
        item("Fed holds rates steady", when="2025-06-11T18:30:00Z"),
        item("US stocks rebound", when="2025-06-13T20:00:00Z"),
    ]
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "2025.json").write_text(
        json.dumps(dict(year=2025, tags=[], fetched_at="x", page_sha256=[], results=items))
    )
    out = tmp_path / "spy-news.json"
    collect.build(raw_dir=raw, output=out, sentiment=False)
    return out


def test_get_news_reads_collected_file_without_future(news_file, monkeypatch):
    monkeypatch.setenv("MARKETGPT_NEWS_FILE", str(news_file))
    titles = [i.title for i in get_news("SPY", date(2025, 6, 12)).items]
    assert titles == ["Wall Street slides on tariff fears", "Fed holds rates steady"]


def price_archive(tmp_path, tape):
    """Archive Tape de prix seuls, du 2 au 13 juin 2025."""
    bars = [
        dict(
            session=str(s),
            open=100.0 + i,
            close=101.0 + i,
            available_at=tape.times(s)[1].isoformat(),
        )
        for i, s in enumerate(tape.sessions(date(2025, 6, 2), date(2025, 6, 13)))
    ]
    archive = tmp_path / "archive.json"
    archive.write_text(
        json.dumps(
            dict(
                symbol="SPY",
                kind="archive",
                methodology="raw-price-return-no-splits",
                source="test",
                version="v1",
                bars=bars,
            )
        )
    )
    return archive


def test_merge_feeds_training_receipts(news_file, tmp_path):
    tape = pytest.importorskip("marketgpt_eval.tape")
    data = pytest.importorskip("marketgpt_eval.training.data")
    archive = price_archive(tmp_path, tape)
    receipts = tmp_path / "first-seen.json"
    collect.merge(news_file, archive, receipts)
    feed = tape.Tape.model_validate_json(archive.read_text(encoding="utf-8"))
    assert len(feed.news) == 3
    snapshot = feed.snapshot(date(2025, 6, 12))
    snapshot.update(exposure=0.5, portfolio={"cash": 5000}, equity=10000)
    context = data.inputs(snapshot, json.loads(receipts.read_text(encoding="utf-8")))
    news = [v["headline"] for k, v in context["signals"].items() if k.startswith("news_")]
    assert news == []
    assert snapshot["news"] == []
    built = json.loads(news_file.read_text())["built_at"]
    assert all(a.available_at >= datetime.fromisoformat(built) for a in feed.news)
    assert "observed-news" in feed.version


def test_merge_can_assume_availability_at_publication(news_file, tmp_path):
    tape = pytest.importorskip("marketgpt_eval.tape")
    data = pytest.importorskip("marketgpt_eval.training.data")
    archive = price_archive(tmp_path, tape)
    receipts = tmp_path / "first-seen.json"
    collect.merge(news_file, archive, receipts, assume_published=timedelta(minutes=15))
    feed = tape.Tape.model_validate_json(archive.read_text(encoding="utf-8"))
    assert (
        feed.version
        == f"v1+assumed-news-{json.loads(news_file.read_text())['built_at'][:10]}-pub15m"
    )
    assert "non attestée" in feed.source
    assert all(a.available_at == a.published_at + timedelta(minutes=15) for a in feed.news)
    snapshot = feed.snapshot(date(2025, 6, 12))
    snapshot.update(exposure=0.5, portfolio={"cash": 5000}, equity=10000)
    context = data.inputs(snapshot, json.loads(receipts.read_text(encoding="utf-8")))
    news = [v["headline"] for k, v in context["signals"].items() if k.startswith("news_")]
    # The 2025-06-13 story is published after the 2025-06-12 decision cutoff.
    assert news == ["Wall Street slides on tariff fears", "Fed holds rates steady"]
    with pytest.raises(ValueError):
        collect.merge(news_file, archive, receipts, assume_published=timedelta(minutes=-1))
