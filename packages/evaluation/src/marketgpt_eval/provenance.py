"""Identity of the code that produced a result.

`source_sha` hashes the packages whose behaviour determines experiment results, so it also
covers uncommitted edits. `commit` and `dirty` are informational and degrade to "unknown"
outside a git checkout (for example an unpacked archive on the GPU machine).
"""

from __future__ import annotations

import hashlib
import subprocess
from functools import lru_cache
from pathlib import Path

PACKAGES = ("marketgpt_eval", "marketgpt_contracts")


def _git(*args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            check=True,
            cwd=Path(__file__).parent,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout


def source_sha() -> str:
    import importlib

    h = hashlib.sha256()
    for name in PACKAGES:
        root = Path(importlib.import_module(name).__file__).parent
        for path in sorted(root.rglob("*.py")):
            h.update(path.relative_to(root.parent).as_posix().encode())
            h.update(b"\0")
            h.update(path.read_bytes().replace(b"\r\n", b"\n"))
            h.update(b"\0")
    return h.hexdigest()


@lru_cache(maxsize=1)
def _cached_source_sha() -> str:
    return source_sha()


def code_identity(*, cached: bool = False) -> dict:
    commit = _git("rev-parse", "HEAD")
    status = _git("status", "--porcelain", "--untracked-files=no")
    return dict(
        commit=commit.strip() if commit else "unknown",
        dirty=None if status is None else bool(status.strip()),
        source_sha=_cached_source_sha() if cached else source_sha(),
    )


def commit() -> str:
    """Short form for records that only need the revision."""
    return code_identity()["commit"]
