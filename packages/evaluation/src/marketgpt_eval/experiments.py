"""Frozen historical cohorts. Only committed session barriers affect portfolio state."""

import argparse
import csv
import hashlib
import io
import json
import subprocess
import sys
import time
from datetime import UTC, date, datetime
from fnmatch import fnmatch
from functools import lru_cache
from pathlib import Path
from statistics import mean, stdev
from typing import Literal
from uuid import uuid4

from filelock import Timeout
from pydantic import Field, model_validator

from . import profiles, provenance, review
from .portfolio import MIN_TRADE, Account, Allocation, Model, fallback, metrics
from .store import database
from .store import lock as store_lock
from .tape import digest, tape, times
from .training import data, runtime

STRATEGIES = (*runtime.VARIANTS, "teacher", "passive")
SCENARIOS = ("continuous", "bullish", "bearish", "sideways", "volatile")
CHECKS = ("schema", "coherent", "grounded_ids", "risk_present")
LIMITATIONS = [
    "Pretraining may contain historical events. Instrument and price patterns can be identifiable.",
    "Teacher agreement measures policy imitation. It does not establish investment skill.",
    "Cash dividends are credited at the ex-date close; they are not reinvested. "
    "Small, overlapping samples limit inference.",
    "Regime windows are retrospective descriptions. Continuous-window results are primary.",
    "An invalid model answer keeps the position (fallback); its rate is reported per model.",
]
VERSION = "marketgpt.experiment/2"
LEGACY_VERSIONS = ("marketgpt.experiment/1",)
# Manifest paths that never block a resume: the commit is informational, `source_sha` decides.
BENIGN_DRIFT = ("code.commit", "code.dirty")
# Paths an operator may accept explicitly (`resume --accept-drift`): environment, not method.
TOLERABLE_DRIFT = ("models.*.packages", "models.*.packages.*", "models.*.gpu")


class Design(Model):
    profile: str = Field(default="default", min_length=1, max_length=120)
    name: str = Field(default="SPY historical comparison", min_length=1, max_length=120)
    sessions: int = Field(default=60, ge=1, le=5000)
    start: date | None = None
    end: date | None = None
    scenario: Literal["continuous", "bullish", "bearish", "sideways", "volatile"] = "continuous"
    initial: float = Field(default=10000, gt=0, le=1e12)
    fee_bps: float = Field(default=5, ge=0, le=100)
    slip_bps: float = Field(default=2, ge=0, le=100)
    min_trade: float = Field(default=MIN_TRADE, ge=0, le=0.5)
    output_tokens: int = Field(default=384, ge=32, le=384)
    allow_reconstructed: bool = False

    @model_validator(mode="after")
    def window(self):
        if bool(self.start) != bool(self.end) or (self.start and self.end < self.start):
            raise ValueError("Supply both dates of an ordered decision window")
        return self


def revision():
    return provenance.code_identity()


def source(manifest):
    """Code identity that decides comparability (v1 manifests stored a bare commit)."""
    code = manifest.get("code")
    return code.get("source_sha") if isinstance(code, dict) else code


@lru_cache(maxsize=1)
def hardware():
    from .training.train import preflight

    return preflight()


def prerequisites(profile):
    hw = hardware()
    issues = []
    if not hw["gpus"]:
        issues.append("CUDA GPU unavailable for the pinned inference profile")
    for pkg in ("peft", "accelerate", "torch", *(["bitsandbytes"] if profile.nf4 else [])):
        if not hw["versions"][pkg]:
            issues.append(f"Missing GPU dependency: {pkg}")
    if (
        profile.base != "Qwen/Qwen3-8B"
        or profile.revision != "90bb9b8a6d426ebaed1861fda9e5435d2f0984c0"
    ):
        issues.append("The comparative protocol requires the approved Qwen3-8B revision")
    models = {"original": runtime.identity("original")}
    training = None
    try:
        models["specialized"] = runtime.identity("specialized")
        runtime.frozen_manifest(profile)
        training = data.read(profile.output / "summary.json")
        with (profile.output / "adapter/adapter_model.safetensors").open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != models["specialized"]["adapter"]:
                raise ValueError("Adapter digest mismatch")
        adapter_config = digest(data.read(profile.output / "adapter/adapter_config.json"))
        for model in models.values():
            model.update(
                tokenizer_revision=profile.revision,
                greedy=True,
                thinking=False,
                packages=hw["versions"],
                gpu=[g["name"] for g in hw["gpus"]],
            )
        models["specialized"]["adapter_config_sha"] = adapter_config
    except (OSError, ValueError, KeyError) as exc:
        issues.append(str(exc))
    return models, training, issues


def prepare(cfg):
    with profiles.select(cfg.profile):
        return prepare_selected(cfg)


def prepare_selected(cfg):
    profile = runtime.configuration()
    manifest = data.read(profile.dataset / "manifest.json")
    rows = data.verified(profile.dataset, "test")
    feed = tape()
    if digest(feed.model_dump(mode="json")) != manifest["archive_sha"]:
        raise ValueError("Archive differs from the training manifest")
    protocol = manifest["protocol"]
    for split in ("train", "validation"):
        data.verified(profile.dataset, split)
    regenerated = data.generate(protocol, feed, manifest["receipts"])
    if any(digest(v) != manifest["hashes"][k] for k, v in regenerated.items()):
        raise ValueError("Cannot reproduce chronological split and teacher labels")
    if cfg.start:
        if str(cfg.start) < rows[0]["session"] or str(cfg.end) > rows[-1]["session"]:
            raise ValueError("Window exceeds eligible held-out decision dates")
        rows = [r for r in rows if str(cfg.start) <= r["session"] <= str(cfg.end)]
    if not rows:
        raise ValueError("No eligible sessions")
    indices = {str(b.session): i for i, b in enumerate(feed.bars)}
    length = len(rows) if cfg.start else min(cfg.sessions, len(rows))
    for offset in range(0, len(rows) - length + 1, length):
        window = rows[offset : offset + length]
        first = indices[window[0]["session"]]
        last = indices[window[-1]["session"]] + 1
        closes = [b.close for b in feed.bars[first : last + 1]]
        change = closes[-1] / closes[0] - 1
        returns = [b / a - 1 for a, b in zip(closes, closes[1:], strict=False)]
        regimes = ["bullish" if change >= 0.03 else "bearish" if change <= -0.03 else "sideways"]
        if len(returns) > 1 and stdev(returns) * 252**0.5 >= 0.25:
            regimes.append("volatile")
        if cfg.scenario == "continuous" or cfg.scenario in regimes:
            break
    else:
        raise ValueError("No eligible complete block matches this frozen regime definition")
    if last >= len(feed.bars):
        raise ValueError("The archive ends before the last execution session")
    issues = []
    if times(feed.bars[last].session)[1] > datetime.now(UTC):
        issues.append("Historical outcome is in the future")
    if feed.source.startswith("Yahoo Finance via yfinance") and not cfg.allow_reconstructed:
        issues.append("Acknowledge reconstructed Yahoo price vintages")
    if not feed.dividends:
        issues.append(
            "Archive excludes dividends: rebuild it with "
            "`uv run python -m marketgpt_market_data.collect`"
        )
    models, training, model_issues = prerequisites(profile)
    issues.extend(model_issues)
    for model in models.values():
        model.update(max_new_tokens=cfg.output_tokens, max_seconds=None)
    frozen = dict(
        version=VERSION,
        design=cfg.model_dump(mode="json"),
        code=revision(),
        asset="SPY",
        archive=manifest["archive_sha"],
        dataset=digest(manifest),
        source=feed.source,
        dataset_version=feed.version,
        methodology=feed.methodology,
        teacher=data.POLICY,
        prompt=manifest["prompt_sha"],
        models=models,
        limitations=LIMITATIONS,
        dates=[r["session"] for r in window],
        eligible=len(rows),
        max_calls=4 * length,
        training=training,
        split=protocol["test"],
        regime=cfg.scenario,
        cutoff="XNYS close + 15 min",
        execution="next XNYS open",
    )
    return frozen, issues, window, feed, indices, manifest


def setup():
    """Kept for callers; the schema is created by store.migrate on first connection."""
    with database(False):
        pass


def now():
    return datetime.now(UTC).isoformat()


def create(cfg):
    frozen, issues, *_ = prepare(cfg)
    if issues:
        raise ValueError(" · ".join(issues))
    key = uuid4().hex
    with database() as db:
        db.execute(
            "INSERT INTO cohorts(id, manifest, status, detail, created) VALUES(?,?,?,?,?)",
            (key, json.dumps(frozen), "queued", "Dataset validated", now()),
        )
    return key


def estimate(frozen):
    with database(False) as db:
        rows = db.execute("""SELECT manifest,sum(end-start)/count(*) seconds_per_day
            FROM cohorts JOIN cohort_timing USING(id) WHERE status='completed'
            GROUP BY id ORDER BY created DESC LIMIT 20""").fetchall()
    for r in rows:
        prior = json.loads(r["manifest"])
        if (
            prior["models"] == frozen["models"]
            and prior["dataset"] == frozen["dataset"]
            and source(prior) == source(frozen)
            and prior["design"]["output_tokens"] == frozen["design"]["output_tokens"]
        ):
            return r["seconds_per_day"] * len(frozen["dates"])
    return None


def entry(db, key):
    row = db.execute("SELECT * FROM cohorts WHERE id=?", (key,)).fetchone()
    if row is None:
        raise KeyError(key)
    return row


def message(db, key, msg):
    db.execute("INSERT INTO cohort_log(id, at, message) VALUES(?,?,?)", (key, now(), msg))


def lock(key):
    return store_lock(key)


def alive(key):
    """Whether a worker process currently holds this cohort."""
    try:
        with lock(key).acquire(timeout=0):
            return False
    except Timeout:
        return True


def progress(key, detail):
    with database() as db:
        row = entry(db, key)
        if row["status"] != "running":
            raise InterruptedError(row["status"])
        db.execute("UPDATE cohorts SET detail=? WHERE id=?", (detail, key))


def meter(db, key, variant, seconds, cached=False, failed=False, result=None):
    counts = result or {}
    db.execute(
        "INSERT INTO cohort_calls(id, variant, seconds, cached, failed, tokens_in, tokens_out,"
        " gpu_bytes) VALUES(?,?,?,?,?,?,?,?)",
        (
            key,
            variant,
            seconds,
            cached,
            failed,
            counts.get("tokens_in", 0),
            counts.get("tokens_out", 0),
            counts.get("gpu_bytes") or 0,
        ),
    )


def valid(checks):
    return all(checks.get(k) for k in CHECKS)


def prediction(key, frozen, context, variant):
    fingerprint = digest(
        [
            VERSION,
            source(frozen),
            frozen["models"][variant],
            frozen["prompt"],
            frozen["design"]["output_tokens"],
            frozen["training"]["template_sha256"],
            context,
        ]
    )
    with database(False) as db:
        cached = db.execute("SELECT body FROM cohort_cache WHERE key=?", (fingerprint,)).fetchone()
    if cached:
        with database() as db:
            meter(db, key, variant, 0, cached=True)
        return {**json.loads(cached[0]), "cached": True}
    started = time.monotonic()
    try:
        result = runtime.infer_measured(context, variant, frozen["design"]["output_tokens"])
    except Exception as exc:
        with database() as db:
            meter(db, key, variant, time.monotonic() - started, failed=True)
            message(db, key, f"Inference failed · {variant} · {exc}")
        raise
    result.update(seconds=time.monotonic() - started, cached=False)
    result["checks"] = runtime.assess(result["raw"], context)
    # Invalid generations stay inspectable in the log; the portfolio applies the fallback.
    with database() as db:
        ok = valid(result["checks"])
        meter(db, key, variant, result["seconds"], failed=not ok, result=result)
        if ok:
            db.execute(
                "INSERT OR IGNORE INTO cohort_cache(key, body) VALUES(?,?)",
                (fingerprint, json.dumps(result)),
            )
        else:
            message(
                db, key, json.dumps(dict(variant=variant, request=fingerprint, response=result))
            )
    return result


def session(key, frozen, row, snap, following, accounts):
    cfg = frozen["design"]
    min_trade = cfg.get("min_trade", 0)
    close = snap["history"][-1]["close"]
    day = dict(
        day=row["session"],
        cutoff=snap["cutoff"],
        history=snap["history"],
        signals=row["context"]["signals"],
        fixed_input=row["context"],
        reference=row["label"],
        sources=snap.get("sources", []),
        fixed={},
        strategies={},
    )
    observed = (
        "up"
        if following.close > following.open
        else "down"
        if following.close < following.open
        else "flat"
    )
    for variant in STRATEGIES:
        progress(key, f"{row['session']} · {variant}")
        account = accounts[variant]
        equity = account.equity(close)
        exposure = account.shares * close / equity
        context = {**row["context"], "cash": account.cash, "equity": equity, "exposure": exposure}
        run = None
        fell_back = False
        if variant in runtime.VARIANTS:
            day["fixed"][variant] = prediction(key, frozen, row["context"], variant)
            run = prediction(key, frozen, context, variant)
            if valid(run["checks"]):
                allocation = Allocation.model_validate_json(run["raw"]).model_dump(mode="json")
            else:
                # Greedy decoding would repeat this answer on retry: keep the position.
                allocation = fallback(exposure)
                fell_back = True
        elif variant == "teacher":
            allocation = data.reference(context, min_trade)
        else:
            allocation = dict(
                action="hold" if account.shares else "buy",
                target=exposure if account.shares else 1,
                justification="Buy at the first eligible open and retain all shares.",
            )
        updated, fill = account.fill(
            allocation["action"],
            allocation["target"],
            following.open,
            cfg["fee_bps"],
            cfg["slip_bps"],
            min_trade,
        )
        # Holders at the decision-day close are entitled to an ex-date dividend.
        updated = updated.credit(account.shares * following.dividend)
        mark = updated.mark(following.close)
        day["strategies"][variant] = dict(
            before=account.model_dump(),
            previous_exposure=exposure,
            allocation=allocation,
            inference=run,
            fallback=fell_back,
            fill=fill,
            **mark,
            pnl=mark["equity"] - equity,
            correct=not fell_back and observed == allocation.get("direction"),
        )
    day.update(
        next_session=str(following.session),
        open=following.open,
        close=following.close,
        dividend=following.dividend,
        observed=observed,
    )
    return day


def changes(a, b, prefix=""):
    """Dotted paths where two manifests differ."""
    if isinstance(a, dict) and isinstance(b, dict):
        found = []
        for k in sorted(set(a) | set(b), key=str):
            found += changes(a.get(k, ...), b.get(k, ...), f"{prefix}{k}.")
        return found
    return [] if a == b else [prefix.rstrip(".")]


def drift(frozen, rebuilt, accept=False):
    """(blocking, accepted) manifest differences for a resume."""
    blocking, accepted = [], []
    for path in changes(frozen, rebuilt):
        if path in BENIGN_DRIFT or accept and any(fnmatch(path, p) for p in TOLERABLE_DRIFT):
            accepted.append(path)
        else:
            blocking.append(path)
    return blocking, accepted


def worker(key, accept_drift=False):
    with lock(key).acquire(timeout=0):
        with database() as db:
            row = entry(db, key)
            if row["status"] != "queued":
                return
            frozen = json.loads(row["manifest"])
            message(db, key, "Started worker · verifying dataset and model identities")
            db.execute(
                "UPDATE cohorts SET status='running', detail='Validating frozen inputs' WHERE id=?",
                (key,),
            )
        try:
            rebuilt, issues, rows, feed, indices, manifest = prepare(Design(**frozen["design"]))
            if issues:
                raise ValueError("Frozen experiment prerequisites changed: " + " · ".join(issues))
            blocking, accepted = drift(frozen, rebuilt, accept_drift)
            if blocking:
                raise ValueError(
                    "Frozen experiment prerequisites changed: " + ", ".join(blocking[:12])
                )
            if accepted:
                with database() as db:
                    message(db, key, "Accepted manifest drift: " + ", ".join(accepted[:12]))
            with database(False) as db:
                last = db.execute(
                    "SELECT body FROM cohort_days WHERE id=? ORDER BY day DESC LIMIT 1", (key,)
                ).fetchone()
            prev = json.loads(last[0]) if last else None
            for row in rows:
                started = time.time()
                if prev and row["session"] <= prev["day"]:
                    continue
                i = indices[row["session"]]
                snap = feed.snapshot(
                    feed.bars[i].session,
                    manifest["protocol"].get("approved_models", []),
                    frozen["split"][0],
                )
                snap["sources"] = [
                    dict(
                        source=a["source"],
                        available_at=a["available_at"],
                        published_at=a["published_at"],
                    )
                    for a in snap["news"]
                    if digest(a) in manifest["receipts"]
                    and manifest["receipts"][digest(a)] <= snap["cutoff"]
                ]
                snap["sources"].extend(
                    dict(
                        family=p["family"],
                        artifact=p["artifact_sha256"],
                        available_at=p["available_at"],
                        features_until=p["features_until"],
                        fit_until=p["fit_until"],
                    )
                    for p in snap["predictions"]
                )
                accounts = {
                    s: Account(**prev["strategies"][s]["account"])
                    if prev
                    else Account(cash=frozen["design"]["initial"])
                    for s in STRATEGIES
                }
                day = session(key, frozen, row, snap, feed.bars[i + 1], accounts)
                with database() as db:
                    if entry(db, key)["status"] != "running":
                        return
                    db.execute(
                        "INSERT INTO cohort_days(id, day, body) VALUES(?,?,?)",
                        (key, row["session"], json.dumps(day)),
                    )
                    db.execute(
                        "INSERT INTO cohort_timing(id, start, end, days) VALUES(?,?,?,1)",
                        (key, started, time.time()),
                    )
                prev = day
            with database() as db:
                message(
                    db, key, "Historical simulation finished; all session checkpoints committed"
                )
                db.execute(
                    "UPDATE cohorts SET status='completed', detail='Results available' "
                    "WHERE id=? AND status='running'",
                    (key,),
                )
        except InterruptedError:
            return
        except Exception as exc:
            with database() as db:
                db.execute(
                    "UPDATE cohorts SET status='failed',detail=? WHERE id=? AND status='running'",
                    (str(exc), key),
                )
                message(db, key, str(exc))
            raise


def work(key, accept_drift=False):
    # A single local GPU slot across web and CLI workers. SQLite stays readable during inference.
    with lock("gpu"):
        with database(False) as db:
            cfg = Design(**json.loads(entry(db, key)["manifest"])["design"])
        with profiles.select(cfg.profile):
            worker(key, accept_drift)


_children: list[subprocess.Popen] = []


def launch(key, accept_drift=False):
    """Start a detached worker; its output goes to cohort-<key>.log next to the lab database."""
    # Reap finished workers so long-lived API processes accumulate no zombies.
    _children[:] = [p for p in _children if p.poll() is None]
    path = lock(key).lock_file.replace(".lock", ".log")
    command = [sys.executable, "-m", __name__, "worker", key]
    if accept_drift:
        command.append("--accept-drift")
    with open(path, "ab") as log:
        _children.append(
            subprocess.Popen(
                command,
                stdout=log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
        )


def control(key, action):
    with database() as db:
        row = entry(db, key)
        allowed = {
            "pause": ("running", "queued"),
            "cancel": ("running", "queued", "paused", "failed"),
            "resume": ("failed", "paused", "running", "queued"),
        }
        if row["status"] not in allowed[action]:
            raise ValueError("Transition unavailable")
        if action == "resume" and alive(key):
            raise ValueError("Worker is still active; wait for its current decision")
        state = {"pause": "paused", "cancel": "cancelled", "resume": "queued"}[action]
        db.execute("UPDATE cohorts SET status=?,detail=? WHERE id=?", (state, state, key))
        message(db, key, action)


def history():
    with database(False) as db:
        return [
            dict(r)
            for r in db.execute("""SELECT id,status,detail,created,
                json_extract(manifest,'$.design.name') name,
                json_extract(manifest,'$.dates[0]') first,
                json_extract(manifest,'$.dates[#-1]') last,
                json_extract(manifest,'$.dataset_version') dataset,
                (SELECT count(*) FROM cohort_days d WHERE d.id=cohorts.id) checkpoints
                FROM cohorts ORDER BY rowid DESC""")
        ]


def humans(key, days, assigned):
    for d in days:
        d["human"] = {
            v: assigned[k]
            for v in runtime.VARIANTS
            if (k := digest([key, v, d["day"]])[:20]) in assigned
        }
    return days


def inspect(key):
    with database(False) as db:
        row = dict(entry(db, key))
        days = [
            json.loads(r[0])
            for r in db.execute("SELECT body FROM cohort_days WHERE id=? ORDER BY day", (key,))
        ]
        logs = [
            dict(r)
            for r in db.execute(
                "SELECT at,message FROM cohort_log WHERE id=? ORDER BY rowid", (key,)
            )
        ]
        scores = db.execute("SELECT body FROM cohort_reviews WHERE id=?", (key,)).fetchone()
        totals = dict(
            db.execute(
                """SELECT count(*)-coalesce(sum(cached),0) calls,
            coalesce(sum(cached),0) hits,coalesce(sum(seconds),0) seconds,
            coalesce(sum(failed),0) failures,coalesce(sum(tokens_in),0) tokens_in,
            coalesce(sum(tokens_out),0) tokens_out,coalesce(max(gpu_bytes),0) gpu_bytes
            FROM cohort_calls WHERE id=?""",
                (key,),
            ).fetchone()
        )
        wall = db.execute("SELECT sum(end-start) FROM cohort_timing WHERE id=?", (key,)).fetchone()[
            0
        ]
    manifest = json.loads(row.pop("manifest"))
    totals.update(
        checkpoint_seconds=wall,
        eta_seconds=(len(manifest["dates"]) - len(days)) * wall / len(days)
        if days and wall
        else None,
    )
    stats, intelligence = summarize(days, manifest)
    assigned = json.loads(scores[0]) if scores else {}
    humans(key, days, assigned)
    end = (
        logs[-1]["at"]
        if row["status"] in ("completed", "cancelled", "failed", "paused") and logs
        else now()
    )
    totals["elapsed_seconds"] = max(
        0, (datetime.fromisoformat(end) - datetime.fromisoformat(row["created"])).total_seconds()
    )
    return dict(
        **row,
        manifest=manifest,
        days=days,
        metrics=stats,
        intelligence=intelligence,
        logs=logs,
        performance=totals,
        human=assigned,
        worker_alive=row["status"] in ("running", "queued") and alive(key),
    )


def summarize(days, manifest):
    initial = manifest["design"]["initial"]
    stats = {}
    for s in STRATEGIES:
        records = [
            {**d["strategies"][s], "benchmark": d["strategies"]["passive"]["equity"]} for d in days
        ]
        result = metrics(initial, records)
        result.update(
            pnl=result["final"] - initial,
            average_exposure=mean(r["exposure"] for r in records) if records else None,
            transactions=sum(r["fill"] is not None for r in records),
        )
        result.pop("accuracy")
        stats[s] = result
    intelligence = {}
    for v in runtime.VARIANTS:
        values = [d["fixed"][v] for d in days]
        checks = [r["checks"] for r in values]
        predicted = [
            (d["observed"], c["direction"])
            for d, c in zip(days, checks, strict=True)
            if c.get("direction")
        ]
        intelligence[v] = {
            k: mean(bool(c.get(k)) for c in checks) if checks else None
            for k in ("json", "schema", "coherent", "grounded_ids", "risk_present")
        }
        adherence = [valid(c) for c in checks]
        intelligence[v].update(
            adherence=mean(adherence) if adherence else None,
            error_rate=1 - mean(adherence) if adherence else None,
            fallback_rate=mean(bool(d["strategies"][v].get("fallback")) for d in days)
            if days
            else None,
            coverage=len(predicted) / len(days) if days else None,
            accuracy=mean(a == b for a, b in predicted) if predicted else None,
            latency=mean(r["seconds"] for r in values) if values else None,
        )
    return stats, intelligence


def result(key):
    if key.startswith("import-"):
        from .portable import imported

        return imported(key)
    return inspect(key)


def summary(key, logs=50):
    """Everything but the session journal: what the UI polls while a cohort runs."""
    body = result(key)
    days = body.pop("days")
    body["checkpoints"] = len(days)
    body["last_day"] = days[-1]["day"] if days else None
    body["logs"] = body.get("logs", [])[-logs:]
    return body


def page(key, after=None, limit=50):
    """Session records after `after` (exclusive), in date order."""
    if key.startswith("import-"):
        days = result(key)["days"]
        return [d for d in days if after is None or d["day"] > after][:limit]
    with database(False) as db:
        entry(db, key)
        rows = db.execute(
            "SELECT body FROM cohort_days WHERE id=? AND day>? ORDER BY day LIMIT ?",
            (key, after or "", limit),
        ).fetchall()
        scores = db.execute("SELECT body FROM cohort_reviews WHERE id=?", (key,)).fetchone()
    return humans(key, [json.loads(r[0]) for r in rows], json.loads(scores[0]) if scores else {})


def bundle(key):
    body = result(key)
    if body["status"] != "completed":
        raise ValueError("Only completed comparisons are portable")
    body.pop("worker_alive", None)
    body.pop("verified", None)
    payload = json.dumps(body, allow_nan=False, separators=(",", ":"))
    return dict(
        schema=body["manifest"].get("version", VERSION),
        sha256=hashlib.sha256(payload.encode()).hexdigest(),
        payload=payload,
    )


def table(key):
    rows = result(key)["metrics"]
    out = io.StringIO()
    writer = csv.DictWriter(
        out,
        fieldnames=[
            "strategy",
            *(k for k in rows["original"] if k not in ("drawdowns", "returns", "accuracy")),
        ],
    )
    writer.writeheader()
    for s, r in rows.items():
        writer.writerow({k: (s if k == "strategy" else r.get(k)) for k in writer.fieldnames})
    return out.getvalue()


def cli():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="action", required=True)
    for action in ("plan", "run", "batch"):
        c = sub.add_parser(action)
        c.add_argument("--profile", default="default")
        c.add_argument("--sessions", type=int, default=60)
        c.add_argument("--output-tokens", type=int, default=384)
        c.add_argument("--min-trade", type=float, default=MIN_TRADE)
        c.add_argument("--scenario", choices=SCENARIOS, default="continuous")
        c.add_argument("--allow-reconstructed", action="store_true")
    for action in ("worker", "resume", "export", "inspect"):
        c = sub.add_parser(action)
        c.add_argument("id")
        if action == "export":
            c.add_argument("--output", type=Path, required=True)
        if action in ("worker", "resume"):
            c.add_argument(
                "--accept-drift",
                action="store_true",
                help="accept changed package versions or GPU names (logged in the cohort)",
            )
    sub.add_parser("smoke-inference")
    for action in ("review", "score"):
        c = sub.add_parser(action)
        c.add_argument("id")
        c.add_argument("file", type=Path)
    args = p.parse_args()
    if args.action == "smoke-inference":
        profile = runtime.configuration()
        _, _, issues = prerequisites(profile)
        if issues:
            raise ValueError(" · ".join(issues))
        context = data.verified(profile.dataset, "validation")[0]["context"]
        for v in runtime.VARIANTS:
            value = runtime.infer_measured(context, v)
            checks = runtime.assess(value["raw"], context)
            print(v, json.dumps({**value, "checks": checks}))
            if not valid(checks):
                raise ValueError(f"{v} failed validation smoke")
        return
    if args.action in ("review", "score"):
        report = inspect(args.id)
        if report["status"] != "completed":
            raise ValueError("Complete the experiment before review")
        if args.action == "review":
            data.save(args.file, review.sample(report))
        else:
            assigned = review.assign(report, data.read(args.file))
            with database() as db:
                db.execute(
                    "INSERT OR REPLACE INTO cohort_reviews(id, body) VALUES(?,?)",
                    (args.id, json.dumps(assigned)),
                )
                message(db, args.id, f"Recorded {len(assigned)} blinded human assessments")
        return
    if args.action in ("run", "plan", "batch"):
        scenarios = SCENARIOS if args.action == "batch" else [args.scenario]
        jobs = []
        for scenario in scenarios:
            cfg = Design(
                name=f"SPY {scenario} · {args.sessions}",
                profile=args.profile,
                sessions=args.sessions,
                output_tokens=args.output_tokens,
                min_trade=args.min_trade,
                scenario=scenario,
                allow_reconstructed=args.allow_reconstructed,
            )
            try:
                frozen, issues, *_ = prepare(cfg)
            except ValueError as exc:
                if args.action == "batch" and str(exc).startswith("No eligible complete block"):
                    print(scenario, exc)
                    continue
                raise
            print(
                scenario,
                frozen["dates"][0],
                frozen["dates"][-1],
                len(frozen["dates"]),
                issues,
                flush=True,
            )
            if args.action != "plan":
                jobs.append(create(cfg))
        for key in jobs:
            print(key, flush=True)
            work(key)
    elif args.action == "export":
        data.save(args.output, bundle(args.id))
        args.output.with_suffix(".csv").write_text(table(args.id))
    elif args.action == "inspect":
        print(json.dumps(inspect(args.id), indent=2))
    else:
        if args.action == "resume":
            control(args.id, "resume")
        work(args.id, args.accept_drift)


if __name__ == "__main__":
    cli()
