from datetime import UTC, date, datetime, timedelta

import pytest
from marketgpt_eval import lab
from marketgpt_eval.portfolio import Account, Allocation
from marketgpt_eval.tape import Article, Bar, Forecast, Tape, digest, sessions, times
from pydantic import ValidationError


def make_feed():
    """Archive de test : neuf séances de juin 2025 aux prix fixés."""
    bars = [
        Bar(
            session=d,
            open=100 + i,
            close=100 + i + (1 if i % 2 else -0.5),
            available_at=times(d)[1],
        )
        for i, d in enumerate(sessions(date(2025, 6, 2), date(2025, 6, 13)))
    ]
    return Tape(
        symbol="SPY",
        kind="archive",
        methodology="raw-price-return-no-splits",
        source="test double",
        version="test-1",
        bars=bars,
    )


def policy(snapshot, engine):
    """Doublure du modèle : achète 50 % puis conserve."""
    exposure = snapshot["exposure"]
    return Allocation(
        action="buy" if exposure == 0 else "hold",
        target=0.5 if exposure == 0 else exposure,
        direction="up",
        justification="test",
        evidence=[],
        risks=[],
    )


@pytest.fixture
def config(monkeypatch, tmp_path):
    monkeypatch.setenv("MARKETGPT_LAB_DB", str(tmp_path / "lab.db"))
    return lab.Config(start="2025-06-02", end="2025-06-13")


@pytest.fixture
def engine(monkeypatch):
    feed = make_feed()
    monkeypatch.setattr(lab, "tape", lambda: feed)
    monkeypatch.setattr(lab, "identity", lambda _: {"model": "test-double"})
    monkeypatch.setattr(lab, "decision", policy)
    return feed


def test_account():
    a, fill = Account(cash=10000).fill("buy", 1, 100, 5, 2)
    assert a.cash == pytest.approx(0, abs=1e-10)
    assert a.shares == pytest.approx(10000 / (100.02 * 1.0005))
    assert fill["price"] == pytest.approx(100.02)
    assert a.fill("hold", 0.9, 120, 5, 2) == (a, None)
    b, fill = a.fill("sell", 0.3, 120, 5, 2)
    assert b.shares * 120 / b.equity(120) == pytest.approx(0.3)
    c, _ = b.fill("sell", 0, 130, 5, 2)
    assert c.cash - 10000 == pytest.approx(c.realized)
    assert c.shares == pytest.approx(0)


@pytest.mark.parametrize(
    ("action", "target"),
    [("buy", 0.2), ("sell", 0.8), ("buy", 2), ("sell", float("nan")), ("short", 0)],
)
def test_invalid(action, target):
    with pytest.raises(ValueError):
        Allocation(
            action=action,
            target=target,
            justification="test",
            direction="up",
            evidence=[],
            risks=[],
        ).validate_exposure(0.5)


def test_hold_ignores_target_and_band_skips_small_trades():
    hold = Allocation(
        action="hold", target=0, direction="flat", justification="t", evidence=[], risks=[]
    )
    hold.validate_exposure(0.5)
    a, _ = Account(cash=10000).fill("buy", 0.5, 100, 5, 2)
    assert a.fill("buy", 0.51, 100, 5, 2, min_trade=0.02) == (a, None)
    assert a.fill("buy", 0.6, 100, 5, 2, min_trade=0.02)[1] is not None
    paid = a.credit(a.shares * 1.5)
    assert paid.dividends == pytest.approx(a.shares * 1.5) and paid.cash > a.cash


def test_calendar():
    assert sessions("2025-07-03", "2025-07-07") == [date(2025, 7, 3), date(2025, 7, 7)]
    assert times("2025-07-03")[1] == datetime(2025, 7, 3, 17, tzinfo=UTC)
    assert times("2025-12-01")[0].hour == 14


def test_point_in_time():
    feed = make_feed()
    day = feed.bars[2].session
    close = times(day)[1]
    article = Article(
        symbol="SPY",
        headline="delayed",
        source="test",
        published_at=close,
        available_at=close + timedelta(minutes=16),
    )
    with pytest.raises(ValidationError):
        Article.model_validate({**article.model_dump(), "available_at": close - timedelta(days=1)})
    with pytest.raises(ValidationError):
        Article.model_validate({**article.model_dump(), "published_at": "2025-06-04T20:00:00"})
    sha = "a" * 64
    forecast = Forecast(
        family="MLP",
        version="v1",
        session=day,
        artifact_sha256=sha,
        fit_until=close - timedelta(days=10),
        features_until=close,
        available_at=close,
        horizon="next-session-close",
        predicted_close_usd=123,
    )
    feed = feed.model_copy(update={"news": [article], "forecasts": [forecast]})
    snapshot = feed.snapshot(day)
    assert not snapshot["news"] and not snapshot["predictions"]
    assert snapshot["history"][-1]["session"] == str(day)
    assert feed.snapshot(day, [sha])["predictions"][0]["version"] == "v1"
    assert not feed.snapshot(day, [sha], "2025-05-01")["predictions"]
    late = forecast.model_copy(update={"available_at": close + timedelta(hours=1)})
    assert not feed.model_copy(update={"forecasts": [late]}).snapshot(day, [sha])["predictions"]


def test_restart(config, engine):
    run = lab.create(config)
    assert lab.step(run)
    journal = lab.inspect(run)["journal"]
    first = journal["2025-06-02"]
    assert set(first) == {"decision"}
    assert first["decision"]["snapshot_id"] == digest(first["decision"]["snapshot"])
    lab.control(run, "pause")
    assert not lab.step(run)
    lab.control(run, "resume")
    assert lab.step(run)
    assert set(lab.inspect(run)["journal"]["2025-06-02"]) == {"decision", "execution"}
    lab.tick()
    report = lab.inspect(run)
    lab.tick()
    assert lab.inspect(run) == report
    assert report["status"] == "completed" and report["metrics"]["sessions"] == 9
    assert report["metrics"]["sharpe"] is None
    assert report["metrics"]["benchmark_return"] == pytest.approx(110 / (101 * 1.0002 * 1.0005) - 1)
    for entry in report["journal"].values():
        o = entry["outcome"]
        assert o["equity"] == pytest.approx(
            config.initial + o["account"]["realized"] + o["unrealized"]
        )
    assert report["journal"]["2025-06-03"]["outcome"]["fill"] is None


def test_invalid_output_recoverable(config, engine, monkeypatch):
    run = lab.create(config)

    def invalid(*args):
        return Allocation.model_validate_json('{"action":"invalid"}')

    with monkeypatch.context() as m:
        m.setattr(lab, "decision", invalid)
        assert not lab.advance(run)
    report = lab.inspect(run)
    assert report["status"] == "failed" and report["journal"] == {}
    lab.control(run, "resume")
    lab.tick()
    assert lab.inspect(run)["status"] == "completed"


def test_forward_clock(config, engine, monkeypatch):
    feed = engine
    monkeypatch.setattr(lab, "tape", lambda: feed)

    class Clock(datetime):
        instant = times("2025-06-02")[1]

        @classmethod
        def now(cls, tz=None):
            return cls.instant

    monkeypatch.setattr(lab, "datetime", Clock)
    run = lab.create(config.model_copy(update={"mode": "forward"}))
    assert not lab.step(run)
    Clock.instant += timedelta(minutes=15)
    assert lab.step(run)
    lab.tick()
    assert set(lab.inspect(run)["journal"]["2025-06-02"]) == {"decision"}
    Clock.instant = times("2025-06-03")[0]
    from marketgpt_eval.tape import Opening

    quote = Opening(session="2025-06-03", available_at=Clock.instant, price=101)
    feed = feed.model_copy(update={"opening": quote})
    lab.tick()
    assert set(lab.inspect(run)["journal"]["2025-06-02"]) == {"decision", "execution"}
    Clock.instant = times("2025-06-03")[1]
    lab.tick()
    assert lab.inspect(run)["metrics"]["sessions"] == 1
    Clock.instant = times("2025-06-04")[0]
    lab.tick()
    assert lab.inspect(run)["status"] == "failed"


def test_ollama_adapter_uses_only_snapshot_and_pins_digest(config, monkeypatch):
    from marketgpt_llm.clients import OllamaClient

    client = OllamaClient()
    observed = []

    def transport(url, payload, timeout):
        observed.append(payload)
        return {
            "message": {
                "content": '{"action":"hold","target":0,"direction":"flat",'
                '"justification":"no signal","evidence":[],"risks":[]}'
            }
        }

    client.transport = transport
    monkeypatch.setattr(OllamaClient, "from_env", classmethod(lambda cls: client))
    identity = {"model": "qwen3:8b", "digest": "test-double-only"}
    monkeypatch.setattr(lab, "identity", lambda _: identity)
    snap = make_feed().snapshot(date(2025, 6, 3))
    snap["exposure"] = 0
    assert lab.decision(snap, identity).action == "hold"
    import json

    assert json.loads(observed[0]["messages"][1]["content"]) == snap
    assert "tools" not in observed[0] and observed[0]["format"]["type"] == "object"
    with pytest.raises(ValueError, match="changed"):
        lab.decision(snap, {**identity, "digest": "different"})


def test_failure_history_survives_resume(tmp_path, monkeypatch, engine):
    monkeypatch.setenv("MARKETGPT_LAB_DB", str(tmp_path / "fail.sqlite3"))
    run = lab.create(lab.Config(start="2025-06-02", end="2025-06-04"))
    with monkeypatch.context() as patch:

        def unavailable(*_):
            raise OSError("inference unavailable")

        patch.setattr(lab, "decision", unavailable)
        assert not lab.advance(run)
    lab.control(run, "resume")
    assert lab.advance(run)
    report = lab.inspect(run)
    assert report["error"] is None
    assert [r["message"] for r in report["failures"]] == ["inference unavailable"]


def test_invalid_answer_falls_back(config, engine, monkeypatch):
    from marketgpt_eval.portfolio import InvalidOutput

    run = lab.create(config)

    def invalid(*_):
        raise InvalidOutput("not an allocation", '{"action":"invalid"}')

    monkeypatch.setattr(lab, "decision", invalid)
    assert lab.work(run)
    report = lab.inspect(run)
    assert report["status"] == "completed" and report["fallbacks"] == 9
    first = report["journal"]["2025-06-02"]
    assert first["decision"]["fallback"] and first["decision"]["invalid"]["raw"]
    assert first["decision"]["allocation"]["action"] == "hold"
    assert first["outcome"]["fill"] is None and not first["outcome"]["correct"]
    assert report["metrics"]["final"] == config.initial


def test_pause_is_not_blocked_by_inference(config, engine, monkeypatch):
    import threading
    import time

    run = lab.create(config)
    started, release = threading.Event(), threading.Event()

    def slow(snapshot, engine):
        started.set()
        release.wait(10)
        return policy(snapshot, engine)

    monkeypatch.setattr(lab, "decision", slow)
    worker = threading.Thread(target=lab.step, args=(run,))
    worker.start()
    assert started.wait(5)
    began = time.monotonic()
    lab.control(run, "pause")
    assert time.monotonic() - began < 2
    release.set()
    worker.join(10)
    report = lab.inspect(run)
    assert report["status"] == "paused" and report["journal"] == {}


def test_worker_lock_and_dead_worker_resume(config, engine):
    from marketgpt_eval.store import lock

    run = lab.create(config)
    with lock("run-" + run):
        assert lab.inspect(run)["worker_alive"]
        assert not lab.work(run)
        with pytest.raises(ValueError, match="Worker actif"):
            lab.control(run, "resume")
    assert not lab.inspect(run)["worker_alive"]
    lab.control(run, "resume")  # a "running" run whose worker died can be restarted
    assert lab.work(run) and lab.inspect(run)["status"] == "completed"


def test_dividends_paid_on_entitled_shares(config, monkeypatch):
    feed = make_feed()
    bars = [
        b.model_copy(update={"dividend": 2.0}) if i == 3 else b for i, b in enumerate(feed.bars)
    ]
    feed = Tape.model_validate(
        {**feed.model_dump(), "methodology": "price-return-cash-dividends", "bars": bars}
    )
    monkeypatch.setattr(lab, "tape", lambda: feed)
    monkeypatch.setattr(lab, "identity", lambda _: {"model": "test-double"})
    monkeypatch.setattr(lab, "decision", policy)
    run = lab.create(config)
    lab.work(run)
    journal = lab.inspect(run)["journal"]
    ex = str(feed.bars[3].session)
    day = next(e for e in journal.values() if e["outcome"]["session"] == ex)
    shares = day["execution"]["entitled"]["account"]
    assert day["outcome"]["dividend"] == 2.0
    assert day["outcome"]["account"]["dividends"] == pytest.approx(2.0 * shares)
    assert lab.inspect(run)["metrics"]["dividends"] == pytest.approx(2.0 * shares)


def test_price_only_tape_rejects_dividends():
    feed = make_feed()
    bars = [b.model_copy(update={"dividend": 1.0}) for b in feed.bars]
    with pytest.raises(ValidationError, match="Price-only"):
        Tape.model_validate({**feed.model_dump(), "bars": bars})
    assert "dividend" not in feed.bars[0].model_dump()


def test_migration_moves_inline_feeds(tmp_path, monkeypatch):
    import json
    import sqlite3

    from marketgpt_eval import store

    path = tmp_path / "old.sqlite3"
    feed = make_feed().model_dump(mode="json")
    old = sqlite3.connect(path)
    old.execute("""CREATE TABLE runs(id TEXT PRIMARY KEY, config TEXT, manifest TEXT,
        days TEXT, feed TEXT, status TEXT, error TEXT)""")
    old.execute("CREATE TABLE imported_cohorts (id TEXT PRIMARY KEY, source TEXT, payload TEXT)")
    old.execute("INSERT INTO runs VALUES('r','{}','{}','[]',?,'paused',NULL)", (json.dumps(feed),))
    old.execute("INSERT INTO imported_cohorts VALUES('import-x','src','{}')")
    old.commit()
    old.close()
    monkeypatch.setenv("MARKETGPT_LAB_DB", str(path))
    with store.database(False) as db:
        sha = db.execute("SELECT feed FROM runs").fetchone()[0]
        assert sha == digest(feed)
        assert json.loads(db.execute("SELECT body FROM feeds").fetchone()[0]) == feed
        assert db.execute("SELECT verified FROM imported_cohorts").fetchone()[0] == 1
        assert db.execute("PRAGMA user_version").fetchone()[0] == len(store.MIGRATIONS)
    assert (tmp_path / "old.sqlite3.v0.bak").exists()
