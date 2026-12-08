"""One-GPU assistant-only supervised fine-tuning; heavy imports are isolated from the app."""

import argparse
import importlib.metadata
import json
import shutil
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from marketgpt_eval.provenance import code_identity

from .data import PROMPT, answer, digest, messages, read, save, verified


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base: str
    revision: str = Field(pattern="^[0-9a-f]{40}$")
    dataset: Path
    output: Path
    max_length: int = Field(ge=128)
    lr: float = Field(gt=0, lt=1)
    epochs: int = Field(ge=1)
    batch: int = Field(ge=1)
    accumulation: int = Field(ge=1)
    rank: int = Field(ge=1)
    alpha: int = Field(ge=1)
    dropout: float = Field(ge=0, lt=1)
    modules: list[str] = Field(min_length=1)
    nf4: bool
    precision: Literal["auto", "bf16", "fp16"]
    seed: int
    interval: int = Field(ge=1)
    # False: articles reach the model without their FinBERT score (text only).
    news_scores: bool = True


def preflight():
    versions = {}
    for pkg in ("torch", "transformers", "accelerate", "bitsandbytes", "peft"):
        try:
            versions[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            versions[pkg] = None
    info = dict(versions=versions, free_disk_bytes=shutil.disk_usage(".").free, gpus=[])
    if versions["torch"]:
        import torch

        info.update(cuda=torch.cuda.is_available(), torch_cuda=torch.version.cuda)
        for i in range(torch.cuda.device_count()):
            with torch.cuda.device(i):
                info["gpus"].append(
                    dict(
                        name=torch.cuda.get_device_name(i),
                        memory=torch.cuda.mem_get_info(i),
                        bf16=torch.cuda.is_bf16_supported(),
                    )
                )
    return info


def prefix(tokenizer, context, scores=True):
    return tokenizer.apply_chat_template(
        messages(context, scores),
        tokenize=True,
        add_generation_prompt=True,
        enable_thinking=False,
    )


def encode(row, tokenizer, limit, scores=True):
    prompt = prefix(tokenizer, row["context"], scores)
    reply = tokenizer.encode(
        json.dumps(answer(row["label"], scores), ensure_ascii=False), add_special_tokens=False
    )
    reply.append(tokenizer.eos_token_id)
    if len(prompt) + len(reply) > limit:
        raise ValueError(
            f"Example {row['session']} exceeds max_length; evidence truncation refused"
        )
    return dict(
        input_ids=prompt + reply,
        attention_mask=[1] * (len(prompt) + len(reply)),
        labels=[-100] * len(prompt) + reply,
    )


def load_base(cfg):
    import torch
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig

    if not torch.cuda.is_available():
        raise ValueError("CUDA GPU required for this profile")
    bf16 = cfg.precision == "bf16" or (cfg.precision == "auto" and torch.cuda.is_bf16_supported())
    if bf16 and not torch.cuda.is_bf16_supported():
        raise ValueError("Device lacks BF16 support")
    dtype = torch.bfloat16 if bf16 else torch.float16
    quant = (
        BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=dtype,
            bnb_4bit_use_double_quant=True,
        )
        if cfg.nf4
        else None
    )
    return AutoModelForCausalLM.from_pretrained(
        cfg.base,
        revision=cfg.revision,
        device_map={"": 0},
        torch_dtype=dtype,
        quantization_config=quant,
    ), bf16


def train(cfg, smoke=False, resume=False):
    import torch
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import (
        AutoTokenizer,
        DataCollatorForSeq2Seq,
        Trainer,
        TrainingArguments,
        set_seed,
    )
    from transformers.trainer_utils import get_last_checkpoint

    set_seed(cfg.seed)
    out = cfg.output if not smoke else cfg.output.with_name(cfg.output.name + "-smoke")
    manifest = read(cfg.dataset / "manifest.json")
    freeze = dict(
        config=cfg.model_dump(mode="json"),
        dataset=digest(manifest),
        prompt=digest(PROMPT),
        code=code_identity(),
        smoke=smoke,
    )
    checkpoint = None
    if resume:
        checkpoint = get_last_checkpoint(str(out))
        if not checkpoint or freeze != read(out / "freeze.json"):
            raise ValueError("Matching frozen configuration and checkpoint required")
        if (out / "summary.json").is_file() and (out / "loss.png").is_file():
            raise ValueError("Training already completed; use the existing adapter")
    elif out.exists():
        raise ValueError(f"Training output already exists: {out}")
    tokenizer = AutoTokenizer.from_pretrained(cfg.base, revision=cfg.revision)
    sets = []
    for split in ("train", "validation"):
        rows = verified(cfg.dataset, split)
        sets.append([encode(row, tokenizer, cfg.max_length, cfg.news_scores) for row in rows])
    model, bf16 = load_base(cfg)
    model.config.use_cache = False
    if cfg.nf4:
        model = prepare_model_for_kbit_training(model)
    model = get_peft_model(
        model,
        LoraConfig(
            task_type="CAUSAL_LM",
            r=cfg.rank,
            lora_alpha=cfg.alpha,
            lora_dropout=cfg.dropout,
            target_modules=cfg.modules,
        ),
    )
    interval = 1 if smoke else cfg.interval
    args = TrainingArguments(
        output_dir=str(out),
        learning_rate=cfg.lr,
        num_train_epochs=cfg.epochs,
        per_device_train_batch_size=cfg.batch,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=cfg.accumulation,
        max_steps=2 if smoke else -1,
        bf16=bf16,
        fp16=not bf16,
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        logging_steps=1,
        eval_strategy="steps",
        eval_steps=interval,
        save_steps=interval,
        save_total_limit=2,
        seed=cfg.seed,
        include_num_input_tokens_seen=True,
        report_to=[],
    )
    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=sets[0],
        eval_dataset=sets[1][:4] if smoke else sets[1],
        data_collator=DataCollatorForSeq2Seq(tokenizer, padding=True, label_pad_token_id=-100),
    )
    if not resume:
        out.mkdir(parents=True, exist_ok=True)
        save(out / "freeze.json", freeze)
    started = time.monotonic()
    result = trainer.train(resume_from_checkpoint=checkpoint)
    evaluation = trainer.evaluate()
    duration = time.monotonic() - started
    adapter = out / "adapter"
    trainer.save_model(str(adapter))
    tokenizer.save_pretrained(adapter)
    trained, total = model.get_nb_trainable_parameters()
    summary = dict(
        **freeze,
        hardware=preflight(),
        trainable=trained,
        total=total,
        elapsed_s=duration,
        peak_bytes=torch.cuda.max_memory_allocated(),
        tokens=trainer.state.num_input_tokens_seen,
        steps=trainer.state.global_step,
        training_loss=result.training_loss,
        validation=evaluation,
        train_examples=len(sets[0]),
        validation_examples=len(sets[1]),
        logs=trainer.state.log_history,
        estimated_full_seconds=duration
        / 2
        * cfg.epochs
        * max(1, len(sets[0]) / (cfg.batch * cfg.accumulation))
        if smoke
        else None,
    )
    import hashlib

    with (adapter / "adapter_model.safetensors").open("rb") as f:
        summary["adapter_sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
    summary["template_sha256"] = digest(tokenizer.chat_template)
    save(out / "summary.json", summary)
    import matplotlib.pyplot as plt

    for metric in ("loss", "eval_loss"):
        points = [(r["step"], r[metric]) for r in summary["logs"] if metric in r]
        if points:
            x, y = zip(*points, strict=True)
            plt.plot(x, y, label=metric)
    plt.legend()
    plt.xlabel("Optimizer step")
    plt.savefig(out / "loss.png")
    plt.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.preflight:
        print(json.dumps(preflight(), indent=2))
    else:
        train(Settings.model_validate(read(args.config)), args.smoke, args.resume)
