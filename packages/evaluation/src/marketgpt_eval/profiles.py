"""Operator-registered study paths, scoped to one request or worker context."""

import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

active = ContextVar("study_profile", default=None)


def profiles():
    result = {"default": None}
    path = os.getenv("MARKETGPT_STUDY_PROFILES")
    if path:
        registry = Path(path).resolve()
        for name, entry in json.loads(registry.read_text()).items():
            if name == "default" or not name.strip():
                raise ValueError("Invalid study profile name")
            result[name] = {
                k: str((registry.parent / entry[k]).resolve()) for k in ("archive", "train_config")
            }
    return result


@contextmanager
def select(name):
    choices = profiles()
    if name not in choices:
        raise ValueError("Unknown study profile")
    token = active.set(choices[name])
    try:
        yield
    finally:
        active.reset(token)


def setting(key, env, default=None):
    selected = active.get()
    return selected[key] if selected else os.environ.get(env, default)
