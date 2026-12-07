"""One mapping from domain errors to HTTP statuses for the research routers."""

from __future__ import annotations

from contextlib import contextmanager

from fastapi import HTTPException
from filelock import Timeout

NOT_FOUND = "Expérience introuvable"


@contextmanager
def translate(*, conflict: bool = False):
    """KeyError → 404, busy lock → 409, ValueError/OSError → 409 (`conflict`) or 422."""
    try:
        yield
    except HTTPException:
        raise
    except KeyError as exc:
        raise HTTPException(404, NOT_FOUND) from exc
    except Timeout as exc:  # subclass of OSError: test it first
        raise HTTPException(
            409, "Ressource occupée : réessayer après la décision en cours"
        ) from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(409 if conflict else 422, str(exc)) from exc
