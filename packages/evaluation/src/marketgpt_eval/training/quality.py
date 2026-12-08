"""Rebuild the dataset and measure the actual training and inference token budgets."""

import json

from .data import digest, read, save, verified
from .runtime import configuration
from .train import encode
from .validate import audit


def report(cfg, tokenizer):
    root = cfg.dataset
    audit(root)
    manifest = read(root / "manifest.json")
    result = dict(
        dataset=digest(manifest),
        source=manifest["source"],
        revision=cfg.revision,
        template_sha=digest(tokenizer.chat_template),
        splits={},
    )
    for name in ("train", "validation", "test"):
        lengths = []
        rows = verified(root, name)
        for row in rows:
            encoded = encode(row, tokenizer, cfg.max_length, cfg.news_scores)
            prompt_len = encoded["labels"].count(-100)
            if prompt_len + 384 > cfg.max_length:
                raise ValueError(f"{name} {row['session']} exceeds inference budget")
            if len(encoded["labels"]) - prompt_len > 384:
                raise ValueError(f"{name} {row['session']} reference exceeds generation budget")
            lengths.append(len(encoded["labels"]))
        stats = manifest["stats"][name]
        result["splits"][name] = dict(
            first=rows[0]["session"],
            last=rows[-1]["session"],
            count=len(rows),
            actions=stats["actions"],
            news_rows=stats["news_rows"],
            regimes=stats["regimes"],
            near_duplicate_bins=stats["near_duplicate_bins"],
            min_tokens=min(lengths),
            max_tokens=max(lengths),
        )
    save(root / "quality.json", result)
    return result


if __name__ == "__main__":
    from transformers import AutoTokenizer

    cfg = configuration()
    tokenizer = AutoTokenizer.from_pretrained(cfg.base, revision=cfg.revision)
    print(json.dumps(report(cfg, tokenizer), indent=2))
