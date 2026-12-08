"""Both variants share one HF base, tokenizer, prompt, and greedy decoding policy."""

import hashlib
import json
from contextlib import nullcontext
from functools import lru_cache
from pathlib import Path
from threading import RLock

from marketgpt_eval.portfolio import Allocation, InvalidOutput
from marketgpt_eval.profiles import setting

from .data import digest, inputs, read
from .train import Settings, load_base, prefix

LOCK = RLock()
VARIANTS = ("original", "specialized")


def configuration():
    root = next(
        (p for p in (Path.cwd(), *Path.cwd().parents) if (p / "uv.lock").exists()), Path.cwd()
    )
    cfg = Settings.model_validate(
        read(
            setting(
                "train_config", "MARKETGPT_TRAIN_CONFIG", root / "configs/training/standard.json"
            )
        )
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
    if not cfg.news_scores:
        # Only recorded when set, so existing engine identities stay unchanged.
        identity.update(news_scores=False)
    if variant == "specialized":
        record = read(cfg.output / "summary.json")
        if record["smoke"] or any(
            record["config"].get(k, Settings.model_fields[k].default) != v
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
    return infer_measured(context, variant)["raw"]


def infer_measured(context, variant, max_tokens=None):
    import torch

    cfg = configuration()
    ident = identity(variant)
    with LOCK, torch.inference_mode():
        # Load the shared adapter once during paired evaluation.
        sha = identity("specialized")["adapter"] if (cfg.output / "summary.json").exists() else ""
        tokenizer, model = runtime(cfg.model_dump_json(), sha)
        ids = prefix(tokenizer, context, cfg.news_scores)
        budget = ident["max_new_tokens"] if max_tokens is None else max_tokens
        if not 1 <= budget <= ident["max_new_tokens"]:
            raise ValueError("Invalid inference budget")
        if len(ids) + budget > cfg.max_length:
            raise ValueError("Model input exceeds frozen inference budget")
        tokens = torch.tensor([ids], device=model.device)
        if (
            sha
            and digest(tokenizer.chat_template)
            != read(cfg.output / "summary.json")["template_sha256"]
        ):
            raise ValueError("Tokenizer template differs from training")
        with model.disable_adapter() if sha and variant == "original" else nullcontext():
            result = model.generate(
                tokens,
                attention_mask=torch.ones_like(tokens),
                do_sample=False,
                use_cache=True,
                max_new_tokens=budget,
                max_time=ident["max_seconds"] if max_tokens is None else None,
                pad_token_id=tokenizer.eos_token_id,
            )
        output = result[0, len(ids) :]
        return dict(
            raw=tokenizer.decode(output, skip_special_tokens=True).strip(),
            tokens_in=len(ids),
            tokens_out=len(output),
            gpu_bytes=torch.cuda.memory_allocated() if torch.cuda.is_available() else None,
        )


def model_context(snapshot, *, forward=False):
    manifest = read(configuration().dataset / "manifest.json")
    receipts = manifest["receipts"]
    if forward:
        archive = setting("archive", "MARKETGPT_ARCHIVE")
        if not archive:
            raise ValueError("MARKETGPT_ARCHIVE absent : archive horodatée requise")
        path = Path(archive).with_name("forward-news-receipts.json")
        receipts = read(path) if path.is_file() else {}
    return inputs(snapshot, receipts)


def lab_allocation(snapshot, engine):
    variant = engine["variant"]
    if engine != identity(variant):
        raise ValueError("Frozen model changed")
    context = snapshot["model_input"]
    raw = infer(context, variant)
    try:
        allocation = Allocation.model_validate_json(raw)
        if not allocation.evidence or not set(allocation.evidence) <= context["signals"].keys():
            raise ValueError("Decision cites absent evidence")
        if not any(r.strip() for r in allocation.risks):
            raise ValueError("Decision lacks a risk assessment")
        allocation.validate_exposure(context["exposure"])
    except ValueError as exc:
        raise InvalidOutput(str(exc), raw) from exc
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
        risk_present=any(r.strip() for r in a.risks),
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
