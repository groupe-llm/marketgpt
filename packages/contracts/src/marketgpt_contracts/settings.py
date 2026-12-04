import os


def use_mock() -> bool:
    """True tant que MARKETGPT_MOCK n'est pas mis à 0 : tout le monde peut avancer sans API."""
    return os.getenv("MARKETGPT_MOCK", "1").strip().lower() not in {"0", "false", "no"}
