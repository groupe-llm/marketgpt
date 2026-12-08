import json
from datetime import timedelta

import pytest
from marketgpt_eval import lab
from marketgpt_eval.tape import Article, Bar, Tape, digest, sessions, times
from marketgpt_eval.training import data, evaluate, runtime
from marketgpt_eval.training.train import Settings, encode
from marketgpt_eval.training.validate import audit


@pytest.fixture
def study(tmp_path, monkeypatch):
    days = sessions("2025-01-02", "2025-03-31")
    bars = [
        Bar(session=d, open=100 + i, close=101 + i + i % 3 / 5, available_at=times(d)[1])
        for i, d in enumerate(days)
    ]
    news = Article(
        symbol="SPY",
        headline="unit test",
        source="fixture",
        published_at=times(days[9])[1],
        available_at=times(days[9])[1],
        sentiment=-1,
    )
    feed = Tape(
        symbol="SPY",
        kind="archive",
        methodology="raw-price-return-no-splits",
        version="test",
        source="synthetic test double",
        bars=bars,
        news=[news],
    )
    protocol = {
        "train": ["2025-01-01", "2025-01-31"],
        "validation": ["2025-02-01", "2025-02-28"],
        "test": ["2025-03-01", "2025-03-31"],
    }
    for module in (data, evaluate, lab):
        monkeypatch.setattr(module, "tape", lambda: feed)
    monkeypatch.setattr("marketgpt_eval.training.validate.tape", lambda: feed)
    data.save(tmp_path / "protocol", protocol)
    root = tmp_path / "dataset"
    data.build(tmp_path / "protocol", root)
    return root, feed, protocol


def test_audit_and_receipts(study):
    root, feed, protocol = study
    audit(root)
    manifest = data.read(root / "manifest.json")
    assert manifest["stats"]["train"]["news_rows"] == 0
    article = feed.news[0]
    receipts = {digest(article.model_dump(mode="json")): article.available_at.isoformat()}
    rows = data.generate(protocol, feed, receipts)
    assert data.validate(rows)["train"]["news_rows"] > 0
    late = {k: (article.available_at + timedelta(days=100)).isoformat() for k in receipts}
    assert data.validate(data.generate(protocol, feed, late))["train"]["news_rows"] == 0
    rows["validation"].append(rows["train"][0])
    with pytest.raises(ValueError, match="Duplicate"):
        data.validate(rows)
    changed = data.verified(root, "train")
    changed[0]["label"]["target"] = 2
    data.save(root / "train.json", changed)
    with pytest.raises(ValueError):
        audit(root)


def test_purge_and_prompt_mask(study):
    root, feed, protocol = study
    for name in protocol:
        rows = data.verified(root, name)
        for row in rows:
            i = next(i for i, b in enumerate(feed.bars) if str(b.session) == row["session"])
            assert str(feed.bars[i - 5].session) >= protocol[name][0]
            assert str(feed.bars[i + 1].session) <= protocol[name][1]

    class Tokenizer:
        eos_token_id = 9

        def apply_chat_template(self, messages, **kwargs):
            assert not kwargs["enable_thinking"]
            assert len(messages) == 2
            return [1, 2, 3]

        def encode(self, text, **kwargs):
            assert "target" in json.loads(text)
            return [4, 5]

    assert encode(rows[0], Tokenizer(), 6)["labels"] == [-100, -100, -100, 4, 5, 9]
    with pytest.raises(ValueError, match="truncation"):
        encode(rows[0], Tokenizer(), 5)


def test_paired_experiment(study, tmp_path, monkeypatch):
    root, feed, protocol = study
    cfg = Settings.model_validate(data.read("configs/training/standard.json")).model_copy(
        update={"dataset": root, "output": tmp_path / "untrained"}
    )
    monkeypatch.setattr(evaluate, "configuration", lambda: cfg)
    monkeypatch.setattr(runtime, "configuration", lambda: cfg)

    def ident(v):
        return dict(variant=v, dataset=digest(data.read(root / "manifest.json")))

    monkeypatch.setattr(evaluate, "identity", ident)
    monkeypatch.setattr(runtime, "identity", ident)
    seen = []

    def infer(context, v):
        seen.append((v, digest(context)))
        target = 1 if v == "original" else 0
        exp = context["exposure"]
        action = "hold" if exp == target else "buy" if exp < target else "sell"
        return json.dumps(
            dict(
                action=action,
                target=target,
                justification="test",
                direction="up",
                evidence=["price_return"],
                risks=["test"],
            )
        )

    monkeypatch.setattr(runtime, "infer", infer)
    monkeypatch.setattr(evaluate, "infer", infer)
    out = tmp_path / "paired"
    evaluate.evaluate(out)
    n = len(data.verified(root, "test"))
    assert [x[1] for x in seen[: 2 * n : 2]] == [x[1] for x in seen[1 : 2 * n : 2]]
    result = data.read(out / "portfolio.json")
    a, b = result["original"], result["specialized"]
    assert a["status"] == b["status"] == "completed"
    assert a["metrics"]["sessions"] == b["metrics"]["sessions"] == n
    assert a["metrics"]["benchmark_return"] == b["metrics"]["benchmark_return"]
    assert b["metrics"]["final"] == 10000 < a["metrics"]["final"]
    count = len(seen)
    evaluate.evaluate(out)
    assert len(seen) == count


def test_reject_invalid_contract():
    scores = runtime.assess('{"target":5,"action":"short"}', {"signals": {}, "exposure": 0})
    assert scores["invalid_allocation"] and scores["invalid_action"] and scores["missing"]
    assert not runtime.assess("invalid", {})["json"]
    with pytest.raises(ValueError):
        Settings.model_validate({**data.read("configs/training/standard.json"), "revision": "main"})


def test_replay_rejects_invented_evidence(monkeypatch):
    context = {"signals": {"price_return": 0.02, "daily_volatility": 0.01}, "exposure": 0.5}
    response = data.reference(context)
    response["evidence"] = ["future_price"]
    monkeypatch.setattr(runtime, "identity", lambda v: {"variant": v})
    monkeypatch.setattr(runtime, "infer", lambda *_: json.dumps(response))
    with pytest.raises(ValueError, match="absent evidence"):
        runtime.lab_allocation({"model_input": context}, {"variant": "original"})


def test_text_only_news_hides_scores_from_model(study):
    root, feed, protocol = study
    article = feed.news[0]
    receipts = {digest(article.model_dump(mode="json")): article.available_at.isoformat()}
    rows = data.generate(protocol, feed, receipts)["train"]
    row = next(r for r in rows if any(k.startswith("news_") for k in r["context"]["signals"]))
    # The teacher labels from the score; the stored context keeps it for audit.
    assert "Sentiment moyen" in row["label"]["justification"]
    assert row["label"] == data.reference(row["context"])

    shown = json.loads(data.messages(row["context"], scores=False)[1]["content"])
    news = [v for k, v in shown["signals"].items() if k.startswith("news_")]
    assert news and all("sentiment" not in v and v["headline"] == "unit test" for v in news)
    assert shown["signals"]["price_return"] == row["context"]["signals"]["price_return"]
    assert data.messages(row["context"]) == data.messages(row["context"], scores=True)

    hidden = data.answer(row["label"], scores=False)
    assert "Sentiment moyen" not in hidden["justification"]
    assert hidden["justification"].startswith("Variation")
    assert {k: v for k, v in hidden.items() if k != "justification"} == {
        k: v for k, v in row["label"].items() if k != "justification"
    }

    class Tokenizer:
        eos_token_id = 9

        def apply_chat_template(self, messages, **kwargs):
            assert "sentiment" not in messages[1]["content"]
            return [1]

        def encode(self, text, **kwargs):
            assert "Sentiment moyen" not in text
            return [2]

    assert encode(row, Tokenizer(), 10, scores=False)["labels"] == [-100, 2, 9]


def test_text_only_profile_differs_only_by_scores():
    news = data.read("configs/training/news.json")
    text = data.read("configs/training/news-text.json")
    assert Settings.model_validate(text).news_scores is False
    assert Settings.model_validate(news).news_scores is True
    assert {k for k in text if text.get(k) != news.get(k)} == {"output", "news_scores"}
