"""Both variants share one HF base, tokenizer, prompt, and greedy decoding policy."""

import hashlib
import json
import os
from contextlib import nullcontext
from functools import lru_cache
from pathlib import Path
from threading import RLock

from marketgpt_eval.portfolio import Allocation

from .data import digest, inputs, read
from .train import Settings, load_base, prefix

LOCK = RLock()
VARIANTS = ("original", "specialized")


def configuration():
    root = next(
        (p for p in (Path.cwd(), *Path.cwd().parents) if (p / "uv.lock").exists()), Path.cwd()
    )
    cfg = Settings.model_validate(
        read(os.environ.get("MARKETGPT_TRAIN_CONFIG", root / "configs/training/standard.json"))
    )
    return cfg.model_copy(update={"output": root / cfg.output, "dataset": root / cfg.dataset})


def identity(variant):
    if variant not in VARIANTS:
        raise ValueError("Unknown variant")
    cfg = configuration()
    identity = dict(
        variant=variant,
        base=cfg.base,
        revision=cfg.revision,
        backend="transformers-peft",
        nf4=cfg.nf4,
        precision=cfg.precision,
        max_length=cfg.max_length,
        max_new_tokens=384,
        max_seconds=180,
    )
    if variant == "specialized":
        record = read(cfg.output / "summary.json")
        if record["smoke"] or any(
            record["config"][k] != v
            for k, v in cfg.model_dump(mode="json").items()
            if k not in ("output", "dataset")
        ):
            raise ValueError("Missing matching full training record")
        identity.update(adapter=record["adapter_sha256"], dataset=record["dataset"])
    return identity


@lru_cache(maxsize=1)
def runtime(config_json, adapter_sha):
    from peft import PeftModel
    from transformers import AutoTokenizer

    cfg = Settings.model_validate_json(config_json)
    tokenizer = AutoTokenizer.from_pretrained(cfg.base, revision=cfg.revision)
    model, _ = load_base(cfg)
    if adapter_sha:
        path = cfg.output / "adapter"
        with (path / "adapter_model.safetensors").open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != adapter_sha:
                raise ValueError("Adapter digest mismatch")
        model = PeftModel.from_pretrained(model, path)
    return tokenizer, model.eval()


def infer(context, variant):
    import torch

    cfg = configuration()
    ident = identity(variant)
    with LOCK, torch.inference_mode():
        # Load the shared adapter once during paired evaluation.
        sha = identity("specialized")["adapter"] if (cfg.output / "summary.json").exists() else ""
        tokenizer, model = runtime(cfg.model_dump_json(), sha)
        ids = prefix(tokenizer, context)
        if len(ids) + ident["max_new_tokens"] > cfg.max_length:
            raise ValueError("Model input exceeds frozen inference budget")
        tokens = torch.tensor([ids], device=model.device)
        with model.disable_adapter() if sha and variant == "original" else nullcontext():
            result = model.generate(
                tokens,
                attention_mask=torch.ones_like(tokens),
                do_sample=False,
                max_new_tokens=ident["max_new_tokens"],
                max_time=ident["max_seconds"],
                pad_token_id=tokenizer.eos_token_id,
            )
        return tokenizer.decode(result[0, len(ids) :], skip_special_tokens=True).strip()


def model_context(snapshot, *, forward=False):
    manifest = read(configuration().dataset / "manifest.json")
    receipts = manifest["receipts"]
    if forward:
        path = Path(os.environ["MARKETGPT_ARCHIVE"]).with_name("forward-news-receipts.json")
        receipts = read(path) if path.is_file() else {}
    return inputs(snapshot, receipts)


def lab_allocation(snapshot, engine):
    variant = engine["variant"]
    if engine != identity(variant):
        raise ValueError("Frozen model changed")
    context = snapshot["model_input"]
    allocation = Allocation.model_validate_json(infer(context, variant))
    if not allocation.evidence or not set(allocation.evidence) <= context["signals"].keys():
        raise ValueError("Decision cites absent evidence")
    if not any(r.strip() for r in allocation.risks):
        raise ValueError("Decision lacks a risk assessment")
    allocation.validate_exposure(context["exposure"])
    return allocation


def assess(raw, context):
    try:
        obj = json.loads(raw)
    except ValueError:
        return {"json": False, "schema": False}
    result = dict(json=True, schema=False)
    if not isinstance(obj, dict):
        return result
    result.update(
        missing=sorted(
            k for k, v in Allocation.model_fields.items() if v.is_required() and k not in obj
        ),
        invalid_action=obj.get("action") not in ("buy", "sell", "hold"),
        invalid_allocation=type(obj.get("target")) not in (int, float)
        or not 0 <= obj["target"] <= 1,
    )
    try:
        a = Allocation.model_validate(obj)
    except ValueError:
        return result
    result.update(
        schema=True,
        grounded_ids=bool(a.evidence) and set(a.evidence) <= context["signals"].keys(),
        risk_present=bool(a.risks),
        direction=a.direction,
    )
    try:
        a.validate_exposure(context["exposure"])
        result["coherent"] = True
    except ValueError:
        result["coherent"] = False
    return result


def frozen_manifest(cfg):
    manifest = read(cfg.dataset / "manifest.json")
    if digest(manifest) != identity("specialized")["dataset"]:
        raise ValueError("Training dataset manifest changed")
    return manifest
