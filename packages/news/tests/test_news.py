from datetime import date

from marketgpt_news import get_news


def test_news_only_before_as_of():
    as_of = date(2025, 3, 14)
    digest = get_news("SPY", as_of)
    assert digest.items
    assert all(i.published_at.date() <= as_of for i in digest.items)


def test_max_items():
    assert len(get_news("SPY", date(2025, 3, 14), max_items=1).items) == 1
