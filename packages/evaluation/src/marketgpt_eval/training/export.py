"""Export a locally verifiable PEFT deployment record; no lossy backend conversion."""

import argparse
import hashlib
from pathlib import Path

from .data import read, save
from .runtime import configuration, identity


def export(path):
    cfg = configuration()
    model = identity("specialized")
    folder = cfg.output / "adapter"
    with (folder / "adapter_model.safetensors").open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != model["adapter"]:
            raise ValueError("Adapter contents differ from training record")
    save(
        path,
        dict(
            original=identity("original"),
            specialized=model,
            adapter_path=str(folder),
            training=read(cfg.output / "summary.json"),
            evaluation_status="unverified",
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    export(p.parse_args().output)
