"""Rebuild references from archived inputs and produce a repeatable, blinded review sample."""

import argparse
import random
from pathlib import Path

from marketgpt_eval.tape import digest, tape

from .data import generate, read, save, validate, verified


def audit(root):
    manifest = read(root / "manifest.json")
    feed = tape("archive")
    if manifest["archive_sha"] != digest(feed.model_dump(mode="json")):
        raise ValueError("Source archive changed")
    built = generate(manifest["protocol"], feed, manifest["receipts"])
    for split, rows in built.items():
        if rows != verified(root, split):
            raise ValueError("Stored rows differ from independently rebuilt examples")
    validate(built)
    pool = list(built["train"])
    random.Random(42).shuffle(pool)
    save(root / "review-sample.json", [dict(**r, review=None) for r in pool[:20]])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("dataset", type=Path)
    audit(p.parse_args().dataset)
