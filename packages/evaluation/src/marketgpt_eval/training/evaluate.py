"""Frozen fixed-input assessment and paired Trading Lab replay with recoverable phase barriers."""

import argparse
import csv
import os
import random
import time
from pathlib import Path
from statistics import mean

from marketgpt_eval import lab
from marketgpt_eval.provenance import code_identity
from marketgpt_eval.store import lock
from marketgpt_eval.tape import digest, tape

from .data import read, reference, save, verified
from .runtime import VARIANTS, assess, configuration, frozen_manifest, identity, infer


def evaluate(output, baseline=False, allow_reconstructed=False):
    cfg = configuration()
    manifest = read(cfg.dataset / "manifest.json") if baseline else frozen_manifest(cfg)
    split = "validation" if baseline else "test"
    rows = verified(cfg.dataset, split)
    feed = tape()
    if digest(feed.model_dump(mode="json")) != manifest["archive_sha"]:
        raise ValueError("Evaluation archive differs from frozen dataset")
    reconstructed = feed.source.startswith("Yahoo Finance via yfinance")
    if reconstructed and not baseline and not allow_reconstructed:
        raise ValueError(
            "Yahoo price vintages are unverified. Use --allow-reconstructed "
            "only for an explicitly retrospective comparison."
        )
    variants = ("original",) if baseline else VARIANTS
    frozen = dict(
        models=[identity(v) for v in variants],
        dataset=digest(manifest),
        split=split,
        source=feed.source,
        reconstructed_prices=reconstructed,
        code=code_identity(),
    )
    output.mkdir(parents=True, exist_ok=True)
    path = output / "protocol.json"
    if path.exists() and read(path) != frozen:
        raise ValueError("Protocol changed; use a new experiment directory")
    save(path, frozen)
    fixed = output / "fixed"
    fixed.mkdir(exist_ok=True)
    bars = {str(b.session): feed.bars[i + 1] for i, b in enumerate(feed.bars[:-1])}
    records = []
    for row in rows:
        day = row["session"]
        actual = bars[day]
        for v in variants:
            path = fixed / f"{day}-{v}.json"
            if not path.exists():
                started = time.monotonic()
                r = dict(
                    day=day,
                    variant=v,
                    context=row["context"],
                    snapshot=row["snapshot_id"],
                    observed="up"
                    if actual.close > actual.open
                    else "down"
                    if actual.close < actual.open
                    else "flat",
                )
                try:
                    r["raw"] = infer(row["context"], v)
                    r.update(assess(r["raw"], row["context"]))
                except (ImportError, OSError, ValueError, RuntimeError) as exc:
                    r["error"] = str(exc)
                r["latency_s"] = time.monotonic() - started
                save(path, r)
            records.append(read(path))
    summary = {}
    for v in variants:
        group = [r for r in records if r["variant"] == v]
        scores = {
            k: sum(bool(r.get(k)) for r in group) / len(group)
            for k in ("json", "schema", "coherent", "grounded_ids", "risk_present", "error")
        }
        predicted = [r for r in group if "direction" in r]
        scores["directional_accuracy"] = (
            sum(r["direction"] == r["observed"] for r in predicted) / len(predicted)
            if predicted
            else None
        )
        scores["prediction_coverage"] = len(predicted) / len(group)
        scores["mean_latency_s"] = mean(r["latency_s"] for r in group)
        recalls = []
        for direction in ("up", "down", "flat"):
            truth = [r for r in predicted if r["observed"] == direction]
            positives = [r for r in predicted if r["direction"] == direction]
            hits = sum(r["observed"] == direction for r in positives)
            scores[direction] = {
                "precision": hits / len(positives) if positives else None,
                "recall": hits / len(truth) if truth else None,
            }
            if truth:
                recalls.append(hits / len(truth))
        scores["balanced_accuracy"] = mean(recalls) if recalls else None
        scores["by_regime"] = {}
        for regime in ("up", "down", "flat"):
            regime_rows = [r for r in predicted if reference(r["context"])["direction"] == regime]
            scores["by_regime"][regime] = dict(
                n=len(regime_rows),
                accuracy=mean(r["direction"] == r["observed"] for r in regime_rows)
                if regime_rows
                else None,
            )
        scores["count"] = len(group)
        summary[v] = scores
    save(output / "fixed-summary.json", summary)
    with (output / "fixed.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["day", "variant", "observed", "direction", "schema", "latency_s", "error"],
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(records)
    rng = random.Random(42)
    review_days = sorted({r["day"] for r in records})
    rng.shuffle(review_days)
    sample = [r for r in records if r["day"] in review_days[:20]]
    rng.shuffle(sample)
    save(
        output / "review-blind.json",
        [
            dict(
                id=i, context=r["context"], response=r.get("raw"), error=r.get("error"), scores=None
            )
            for i, r in enumerate(sample)
        ],
    )
    save(
        output / "review-key.json",
        [dict(id=i, variant=r["variant"], day=r["day"]) for i, r in enumerate(sample)],
    )
    if baseline:
        return
    os.environ["MARKETGPT_LAB_DB"] = str(output.resolve() / "paired.sqlite3")
    os.environ["MARKETGPT_APPROVED_MODELS"] = " ".join(
        manifest["protocol"].get("approved_models", [])
    )
    path = output / "pair.json"
    ids = read(path) if path.exists() else {}
    for v in variants:
        if v not in ids:
            ids[v] = lab.create(
                lab.Config(kind="archive", variant=v, start=rows[0]["session"], end=actual.session),
                frozen_feed=feed,
            )
            save(path, ids)
    while True:
        reports = {v: lab.inspect(ids[v]) for v in variants}
        save(output / "portfolio.json", reports)
        if any(r["status"] not in ("running", "completed") for r in reports.values()):
            raise ValueError(
                "Paired replay stopped; inspect portfolio.json for the failed decision"
            )
        if all(r["status"] == "completed" for r in reports.values()):
            break
        counts = {v: sum(len(e) for e in r["journal"].values()) for v, r in reports.items()}
        for v in variants:
            if counts[v] == min(counts.values()):
                lab.advance(ids[v])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--baseline", action="store_true")
    p.add_argument("--allow-reconstructed", action="store_true")
    args = p.parse_args()
    # The same single GPU slot as Trading Lab workers and the API's interpret route.
    with lock("gpu"):
        evaluate(args.output, args.baseline, args.allow_reconstructed)
