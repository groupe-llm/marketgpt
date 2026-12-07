"""Portable, inert result documents. Imported content never enters a model or worker."""

import hashlib
import json
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from . import experiments as exp
from .portfolio import Account, Allocation, fallback
from .store import database
from .training import data


class Envelope(BaseModel):
    schema_id: Literal["marketgpt.experiment/1", "marketgpt.experiment/2"] = Field(alias="schema")
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    payload: str = Field(max_length=100_000_000)


def restore(envelope: Envelope):
    if hashlib.sha256(envelope.payload.encode()).hexdigest() != envelope.sha256:
        raise ValueError("Bundle checksum mismatch")
    body = json.loads(envelope.payload)
    if envelope.schema_id in exp.LEGACY_VERSIONS:
        return store(envelope, body, verified=legacy(envelope, body))
    verify(body)
    return store(envelope, body, verified=True)


def legacy(envelope, body):
    """Older protocols cannot be replayed with today's rules: check shape, keep read-only."""
    try:
        if (
            body["status"] != "completed"
            or body["manifest"]["version"] != envelope.schema_id
            or not body["days"]
            or not isinstance(body["metrics"], dict)
            or not isinstance(body["id"], str)
        ):
            raise ValueError("Incomplete legacy bundle")
    except (TypeError, KeyError) as exc:
        raise ValueError("Invalid experiment bundle") from exc
    return False


def store(envelope, body, verified):
    key = "import-" + envelope.sha256
    with database() as db:
        db.execute(
            "INSERT OR IGNORE INTO imported_cohorts(id, source, payload, verified) VALUES(?,?,?,?)",
            (key, body["id"], envelope.payload, int(verified)),
        )
    return key


def verify(body):
    """Replay the journal with the current rules; any divergence rejects the bundle."""
    try:
        frozen = body["manifest"]
        cfg = exp.Design.model_validate(frozen["design"])
        days = body["days"]
        if (
            body["status"] != "completed"
            or frozen["version"] != exp.VERSION
            or not days
            or frozen["dates"] != [d["day"] for d in days]
            or frozen["dates"] != sorted(set(frozen["dates"]))
            or set(frozen["models"]) != set(exp.runtime.VARIANTS)
        ):
            raise ValueError("Incomplete or incompatible manifest")
        if not isinstance(body["performance"], dict) or not all(
            k in body["performance"]
            for k in (
                "calls",
                "hits",
                "failures",
                "seconds",
                "tokens_in",
                "tokens_out",
                "gpu_bytes",
                "elapsed_seconds",
            )
        ):
            raise ValueError("Missing execution telemetry")
        if not all(
            k in frozen
            for k in ("dataset", "asset", "split", "teacher", "code", "source", "limitations")
        ):
            raise ValueError("Missing scientific provenance")
        if frozen["teacher"] != data.POLICY or frozen["asset"] != "SPY":
            raise ValueError("Unsupported policy or instrument")
        accounts = {s: Account(cash=cfg.initial) for s in exp.STRATEGIES}
        min_trade = cfg.min_trade
        for i, d in enumerate(days):
            if date.fromisoformat(d["day"]) >= date.fromisoformat(d["next_session"]) or set(
                d["strategies"]
            ) != set(accounts):
                raise ValueError("Invalid session or strategy membership")
            if set(d["fixed"]) != set(exp.runtime.VARIANTS) or not d["history"]:
                raise ValueError("Missing fixed-input results or market snapshot")
            if (i and days[i - 1]["next_session"] != d["day"]) or d["history"][-1]["session"] != d[
                "day"
            ]:
                raise ValueError("Nonconsecutive replay")
            if not frozen["split"][0] <= d["day"] < d["next_session"] <= frozen["split"][1]:
                raise ValueError("Session outside held-out split")
            if any(
                b["session"] > d["day"]
                or datetime.fromisoformat(b["available_at"]) > datetime.fromisoformat(d["cutoff"])
                for b in d["history"]
            ):
                raise ValueError("Future market snapshot")
            observed = (
                "up" if d["close"] > d["open"] else "down" if d["close"] < d["open"] else "flat"
            )
            if observed != d["observed"] or d["reference"] != data.reference(d["fixed_input"]):
                raise ValueError("Outcome or reference mismatch")
            for fixed in d["fixed"].values():
                if fixed["checks"] != exp.runtime.assess(fixed["raw"], d["fixed_input"]):
                    raise ValueError("Fixed-input validation mismatch")
            for s, account in accounts.items():
                r = d["strategies"][s]
                allocation = r["allocation"]
                mark = d["history"][-1]["close"]
                equity = account.equity(mark)
                context = {
                    **d["fixed_input"],
                    "cash": account.cash,
                    "equity": equity,
                    "exposure": account.shares * mark / equity,
                }
                if r["previous_exposure"] != context["exposure"]:
                    raise ValueError("Starting exposure mismatch")
                if s == "teacher" and allocation != data.reference(context, min_trade):
                    raise ValueError("Teacher decision mismatch")
                if s in exp.runtime.VARIANTS:
                    inference = r["inference"]
                    checks = exp.runtime.assess(inference["raw"], context)
                    if inference["checks"] != checks:
                        raise ValueError("Model allocation mismatch")
                    if exp.valid(checks):
                        expected = Allocation.model_validate_json(inference["raw"]).model_dump(
                            mode="json"
                        )
                    else:
                        expected = fallback(context["exposure"])
                    if expected != allocation or r["fallback"] != (not exp.valid(checks)):
                        raise ValueError("Model allocation mismatch")
                if s == "passive" and (
                    allocation["action"] != ("buy" if not i else "hold")
                    or allocation["target"] != (1 if not i else context["exposure"])
                ):
                    raise ValueError("Passive decision mismatch")
                if s != "passive":
                    Allocation.model_validate(allocation).validate_exposure(r["previous_exposure"])
                updated, fill = account.fill(
                    allocation["action"],
                    allocation["target"],
                    d["open"],
                    cfg.fee_bps,
                    cfg.slip_bps,
                    min_trade,
                )
                updated = updated.credit(account.shares * d["dividend"])
                if (
                    r["before"] != account.model_dump()
                    or r["account"] != updated.model_dump()
                    or fill != r["fill"]
                    or updated.equity(d["close"]) != r["equity"]
                ):
                    raise ValueError("Portfolio reconciliation failed")
                accounts[s] = updated
        for s in accounts:
            if body["metrics"][s]["final"] != accounts[s].equity(days[-1]["close"]):
                raise ValueError("Terminal metric mismatch")
        exp.review.assign(body, list(body.get("human", {}).values()))
        metrics, intelligence = exp.summarize(days, frozen)
        if body["metrics"] != metrics or body["intelligence"] != intelligence:
            raise ValueError("Comparative metrics differ from journal")
        if not isinstance(body["id"], str) or not isinstance(body["logs"], list):
            raise ValueError("Invalid source identity or logs")
    except (TypeError, KeyError, IndexError, ArithmeticError) as exc:
        raise ValueError("Invalid experiment bundle") from exc


def imported(key=None):
    with database(False) as db:
        if key:
            row = db.execute(
                "SELECT payload, verified FROM imported_cohorts WHERE id=?", (key,)
            ).fetchone()
            if not row:
                raise KeyError(key)
            return {**json.loads(row[0]), "verified": bool(row[1])}
        return [
            dict(
                id=r["id"],
                name=r["name"]
                + (" · importée" if r["verified"] else " · importée, non revérifiée"),
                status="completed",
                created=r["created"],
                verified=bool(r["verified"]),
            )
            for r in db.execute("""SELECT id,verified,
                    json_extract(payload,'$.manifest.design.name') name,
                    json_extract(payload,'$.created') created FROM imported_cohorts
                    ORDER BY rowid DESC""")
        ]
