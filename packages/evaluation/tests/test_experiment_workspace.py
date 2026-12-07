"""Integration tests use explicit synthetic archives and scripted generators."""

import json
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import pytest
from marketgpt_eval import experiments as exp
from marketgpt_eval import portable
from marketgpt_eval.tape import Bar, Tape, sessions, times
from marketgpt_eval.training import data, runtime

EX_DATE, DIVIDEND = "2025-03-21", 1.75


def install_fixture(root, patcher):
    from math import sin

    days = sessions("2025-01-02", "2025-04-30")
    bars = [
        Bar(
            session=d,
            open=100 + i * 0.15 + 2 * sin(i / 3),
            close=100 + i * 0.16 + 2.2 * sin((i + 1) / 3),
            available_at=times(d)[1],
            dividend=DIVIDEND if str(d) == EX_DATE else 0,
        )
        for i, d in enumerate(days)
    ]
    feed = Tape(
        symbol="SPY",
        kind="archive",
        methodology="price-return-cash-dividends",
        version="Synthetic validation fixture",
        source="Synthetic prices and scripted inference",
        bars=bars,
    )
    root = Path(root)
    patcher.setenv("MARKETGPT_ARCHIVE", str(root / "tape.json"))
    patcher.setenv("MARKETGPT_LAB_DB", str(root / "lab.sqlite3"))
    (root / "tape.json").write_text(feed.model_dump_json())
    protocol = dict(
        train=["2025-01-01", "2025-01-31"],
        validation=["2025-02-01", "2025-02-28"],
        test=["2025-03-01", "2025-04-30"],
    )
    data.save(root / "protocol.json", protocol)
    data.build(root / "protocol.json", root / "dataset")
    cfg = runtime.configuration().model_copy(update={"dataset": root / "dataset"})
    patcher.setattr(runtime, "configuration", lambda: cfg)
    patcher.setattr(
        exp,
        "prerequisites",
        lambda _: (
            {v: {"variant": v, "backend": "scripted test double"} for v in runtime.VARIANTS},
            {"template_sha256": "synthetic fixture; no training"},
            [],
        ),
    )

    def generate(c, v, budget=384):
        label = data.reference(c)
        if v == "original":
            target = 0.25
            label.update(
                target=target,
                action="buy"
                if c["exposure"] < target
                else "hold"
                if c["exposure"] == target
                else "sell",
            )
        label["justification"] = "Scripted response for software validation."
        return dict(raw=json.dumps(label), tokens_in=1, tokens_out=1, gpu_bytes=None)

    patcher.setattr(runtime, "infer_measured", generate)
    return cfg, feed


@pytest.fixture
def study(tmp_path, monkeypatch):
    return install_fixture(tmp_path, monkeypatch)


def test_lifecycle_and_offline_bundle(study, monkeypatch):
    cfg = exp.Design(name="Synthetic validation fixture", sessions=20)
    key = exp.create(cfg)
    exp.control(key, "pause")
    exp.work(key)
    assert exp.inspect(key)["status"] == "paused"
    exp.control(key, "resume")
    generate = runtime.infer_measured
    calls = []

    def interrupt(context, v, budget):
        calls.append(v)
        if len(calls) == 7:
            raise RuntimeError("Interrupted fixture")
        return generate(context, v)

    monkeypatch.setattr(runtime, "infer_measured", interrupt)
    with pytest.raises(RuntimeError, match="Interrupted fixture"):
        exp.work(key)
    partial = exp.inspect(key)
    assert partial["status"] == "failed" and partial["days"] and partial["logs"]
    exp.control(key, "resume")
    monkeypatch.setattr(runtime, "infer_measured", generate)
    exp.work(key)
    run = exp.inspect(key)
    assert run["days"][: len(partial["days"])] == partial["days"]
    assert run["status"] == "completed" and len(run["days"]) == 20
    assert run["performance"]["failures"] == 1 and run["performance"]["hits"] > 0
    assert run["metrics"]["teacher"]["final"] == run["metrics"]["specialized"]["final"]
    assert run["metrics"]["original"]["final"] != run["metrics"]["specialized"]["final"]
    assert run["metrics"]["passive"]["transactions"] == 1
    for d in run["days"]:
        assert d["history"][-1]["session"] == d["day"] < d["next_session"]
        assert d["reference"] == data.reference(d["fixed_input"])
        assert "next_session" not in d["fixed_input"]
        assert set(d["strategies"]) == set(exp.STRATEGIES)
    doc = exp.bundle(key)
    with (
        patch.object(runtime, "infer_measured", side_effect=AssertionError),
        patch.object(exp, "tape", side_effect=AssertionError),
    ):
        imported = portable.restore(portable.Envelope(**doc))
        assert portable.restore(portable.Envelope(**doc)) == imported
        assert exp.table(imported) == exp.table(key)
        assert exp.bundle(imported) == doc
    with pytest.raises(ValueError, match="checksum"):
        portable.restore(portable.Envelope(**{**doc, "payload": doc["payload"] + " "}))
    run["days"][0]["strategies"]["teacher"]["equity"] += 1
    corrupt = json.dumps(run)
    with pytest.raises(ValueError, match="reconciliation"):
        portable.restore(
            portable.Envelope(
                schema=exp.VERSION, payload=corrupt, sha256=sha256(corrupt.encode()).hexdigest()
            )
        )
    cached = exp.create(cfg)
    exp.work(cached)
    assert exp.inspect(cached)["performance"]["calls"] == 0


def test_freeze_windows_and_cancel(study):
    with pytest.raises(ValueError, match="held-out"):
        exp.prepare(exp.Design(start="2025-01-01", end="2025-01-23"))
    cfg = exp.Design(sessions=250)
    manifest, *_ = exp.prepare(cfg)
    assert len(manifest["dates"]) == manifest["eligible"] < 250
    cfg = exp.Design(sessions=2)
    key = exp.create(cfg)
    exp.control(key, "cancel")
    exp.work(key)
    assert exp.inspect(key)["status"] == "cancelled"
    with pytest.raises(ValueError, match="Transition"):
        exp.control(key, "resume")
    root, _ = study
    path = root.dataset / "train.json"
    changed = data.read(path)
    changed.append(changed[0])
    data.save(path, changed)
    with pytest.raises(ValueError, match="changed"):
        exp.prepare(cfg)


def test_blinded_review_and_profiles(study, tmp_path, monkeypatch):
    cfg, feed = study
    path = tmp_path / "profiles.json"
    data.save(path, {"alternative": {"archive": "tape.json", "train_config": "config.json"}})
    monkeypatch.setenv("MARKETGPT_STUDY_PROFILES", str(path))
    with exp.profiles.select("alternative"):
        assert exp.profiles.setting("archive", "MARKETGPT_ARCHIVE") == str(tmp_path / "tape.json")
    with pytest.raises(ValueError, match="Unknown study"):
        exp.prepare(exp.Design(profile="../other"))
    key = exp.create(exp.Design(sessions=2))
    exp.work(key)
    report = exp.inspect(key)
    sample = exp.review.sample(report)
    assert len(sample["items"]) == 4 and not report["human"]
    assert all("variant" not in row and "model" not in row for row in sample["items"])
    score = dict(id=sample["items"][0]["id"], reasoning=1, grounding=2, risk=0, notes="Test rubric")
    assert exp.review.assign(report, [score])[score["id"]]["risk"] == 0
    with pytest.raises(ValueError):
        exp.review.assign(report, [score, score])
    assert exp.estimate(report["manifest"]) > 0


def test_invalid_answers_fall_back_and_are_measured(study, monkeypatch):
    key = exp.create(exp.Design(sessions=3))
    monkeypatch.setattr(
        runtime,
        "infer_measured",
        lambda *_: dict(raw="bad JSON", tokens_in=3, tokens_out=2, gpu_bytes=None),
    )
    exp.work(key)
    report = exp.inspect(key)
    assert report["status"] == "completed" and len(report["days"]) == 3
    for v in runtime.VARIANTS:
        assert report["intelligence"][v]["fallback_rate"] == 1
        assert report["metrics"][v]["transactions"] == 0
    for d in report["days"]:
        row = d["strategies"]["original"]
        assert row["fallback"] and row["fill"] is None and row["allocation"]["action"] == "hold"
        assert not row["correct"]
    assert report["performance"]["failures"] == 12
    assert any("bad JSON" in item["message"] for item in report["logs"])
    doc = exp.bundle(key)
    assert portable.imported(portable.restore(portable.Envelope(**doc)))["verified"]


def test_dividend_credited_to_holders(study):
    cfg, feed = study
    dates = [str(b.session) for b in feed.bars]
    i = dates.index(EX_DATE)
    key = exp.create(exp.Design(start=dates[i - 3], end=dates[i - 1]))
    exp.work(key)
    report = exp.inspect(key)
    day = report["days"][-1]
    assert day["next_session"] == EX_DATE and day["dividend"] == DIVIDEND
    passive = day["strategies"]["passive"]
    assert passive["account"]["dividends"] == pytest.approx(passive["before"]["shares"] * DIVIDEND)
    assert report["metrics"]["passive"]["dividends"] > 0
    assert all(not d["dividend"] for d in report["days"][:-1])


def test_teacher_respects_rebalance_band(study):
    key = exp.create(exp.Design(sessions=20, min_trade=0.5))
    exp.work(key)
    report = exp.inspect(key)
    assert report["metrics"]["teacher"]["transactions"] <= 2
    for d in report["days"]:
        row = d["strategies"]["teacher"]
        if abs(row["allocation"]["target"] - row["previous_exposure"]) < 0.5:
            assert row["allocation"]["action"] == "hold"


def test_resume_reports_drift(study, monkeypatch):
    key = exp.create(exp.Design(sessions=2))
    with exp.database() as db:
        row = exp.entry(db, key)
        frozen = json.loads(row["manifest"])
        frozen["code"]["commit"] = "0" * 40
        frozen["models"]["original"]["packages"] = {"torch": "0.0"}
        db.execute("UPDATE cohorts SET manifest=? WHERE id=?", (json.dumps(frozen), key))
    with pytest.raises(ValueError, match=r"changed: models\.original\.packages"):
        exp.work(key)
    exp.control(key, "resume")
    exp.work(key, accept_drift=True)
    report = exp.inspect(key)
    assert report["status"] == "completed"
    assert any("Accepted manifest drift" in log["message"] for log in report["logs"])


def test_worker_liveness(study):
    key = exp.create(exp.Design(sessions=1))
    assert not exp.inspect(key)["worker_alive"]
    with exp.lock(key):
        assert exp.alive(key)
        with pytest.raises(ValueError, match="still active"):
            exp.control(key, "resume")
    assert not exp.alive(key)


def test_summary_and_pages(study):
    key = exp.create(exp.Design(sessions=5))
    exp.work(key)
    full = exp.inspect(key)
    light = exp.summary(key)
    assert "days" not in light and light["checkpoints"] == 5 and light["metrics"] == full["metrics"]
    first = exp.page(key, limit=2)
    rest = exp.page(key, after=first[-1]["day"])
    assert first + rest == full["days"]
    with pytest.raises(KeyError):
        exp.page("missing")
