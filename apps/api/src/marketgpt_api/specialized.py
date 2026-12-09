"""Le chat en mode « Qwen fine-tuné » : la même inférence que le Trading Lab, pour une date.

Le modèle spécialisé n'a appris qu'un format : trois signaux de prix et un portefeuille en entrée,
une `Allocation` en sortie. On lui pose donc la question comme à l'entraînement et comme
`/api/research/interpret` (portefeuille neutre, 50 % exposé), avec les mêmes contrôles que le
Trading Lab (`lab_allocation`), puis on traduit son allocation en carte `Decision`.

Tout ce qui touche au modèle est importé à l'appel : sur un PC sans GPU ni adaptateur, l'API
démarre normalement et ce mode répond par une erreur explicite.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from importlib.util import find_spec

from filelock import Timeout
from marketgpt_contracts import Decision, Query
from marketgpt_eval.store import lock
from marketgpt_eval.tape import tape
from marketgpt_llm import Step

from .research import GPU_BUSY, release_model

BASE = "Qwen3-8B fine-tuné"
# Portefeuille de départ neutre, identique à /api/research/interpret et à l'exemple d'entraînement.
NEUTRAL = dict(exposure=0.5, portfolio={"cash": 5000}, equity=10000)
GPU_PACKAGES = ("torch", "transformers", "peft")

DIRECTIONS = {"up": "hausse", "down": "baisse", "flat": "stable"}
SIGNALS = {
    "price_return": "Variation sur 5 séances",
    "daily_volatility": "Volatilité quotidienne",
    "last_open_to_close": "Dernière séance, de l'ouverture à la clôture",
}
SPLITS = {
    "train": "Cette séance fait partie des données d'entraînement : le modèle a déjà vu la "
    "réponse attendue.",
    "validation": "Cette séance fait partie de la validation, utilisée pour régler l'entraînement.",
    "test": "Séance de la période de test, jamais vue pendant l'entraînement.",
}


class SessionUnavailable(ValueError):
    """La date demandée n'a pas de séance dans l'archive (réponse 422)."""


class SpecializedUnavailable(RuntimeError):
    """Modèle, adaptateur, dataset ou GPU absent sur cette machine (réponse 503)."""


class GpuBusy(RuntimeError):
    """Une expérience du Trading Lab occupe le GPU (réponse 409)."""


def _fr(day: date) -> str:
    months = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre"
    return f"{day.day} {months.split()[day.month - 1]} {day.year}"


def _pct(value: float) -> str:
    return f"{value * 100:+.2f} %".replace(".", ",")


def _session(feed, asked: date) -> date:
    """Dernière séance de l'archive à la date demandée (un samedi donne le vendredi)."""
    known = [bar.session for bar in feed.bars if bar.session <= asked]
    if not known:
        first, last = feed.bars[0].session, feed.bars[-1].session
        raise SessionUnavailable(
            f"Pas de séance dans l'archive au {_fr(asked)} : elle couvre du {_fr(first)} "
            f"au {_fr(last)}."
        )
    return known[-1]


def _split(protocol: dict, day: date) -> str | None:
    for name in ("train", "validation", "test"):
        start, end = map(date.fromisoformat, protocol[name])
        if start <= day <= end:
            return name
    return None


def _label(engine: dict, output) -> str:
    profile = output.name.removeprefix("adapter-").removeprefix("adapter") or "standard"
    return f"{BASE} ({profile}, adaptateur {engine['adapter'][:8]})"


def _factors(allocation, context: dict) -> list[str]:
    signals = context["signals"]
    factors = [
        f"Exposition visée : {allocation.target:.0%} (portefeuille neutre de départ : "
        f"{context['exposure']:.0%})".replace("%", " %"),
        f"Direction prévue pour la séance suivante : {DIRECTIONS[allocation.direction]}",
    ]
    for key in allocation.evidence:
        value = signals[key]
        if isinstance(value, dict):  # actualité : titre et sentiment
            factors.append(f"Actualité : {value.get('headline', key)}")
        elif key == "daily_volatility":  # un écart-type n'a pas de signe
            factors.append(f"{SIGNALS[key]} : {_pct(value).lstrip('+')}")
        else:
            factors.append(f"{SIGNALS.get(key, key)} : {_pct(value)}")
    factors += [f"Risque : {risk.strip()}" for risk in allocation.risks if risk.strip()]
    return factors


def _engine(runtime) -> dict:
    try:
        return runtime.identity("specialized")
    except (OSError, ValueError, KeyError) as exc:
        raise SpecializedUnavailable(
            f"Qwen fine-tuné indisponible : aucun entraînement complet enregistré pour "
            f"cette configuration ({exc}). Vérifie MARKETGPT_TRAIN_CONFIG."
        ) from exc


def availability() -> tuple[bool, str, str | None]:
    """(disponible, libellé, raison) sans charger le modèle : pour griser le choix dans le chat."""
    from marketgpt_eval.training import runtime

    try:
        label = _label(_engine(runtime), runtime.configuration().output)
    except SpecializedUnavailable as exc:
        return False, BASE, str(exc)
    missing = [name for name in GPU_PACKAGES if find_spec(name) is None]
    if missing:
        return False, label, f"Dépendances GPU absentes sur cette machine : {', '.join(missing)}."
    return True, label, None


def specialized_events(query: Query) -> Iterator[Step | Decision]:
    """Décideur du chat : étapes réelles (marché, modèle), puis la `Decision`."""
    from marketgpt_eval.portfolio import InvalidOutput
    from marketgpt_eval.training import runtime
    from marketgpt_eval.training.data import read

    yield Step.MARKET
    try:
        cfg = runtime.configuration()
        manifest = read(cfg.dataset / "manifest.json")
        feed = tape()
    except (OSError, ValueError, KeyError) as exc:
        raise SpecializedUnavailable(f"Archive ou dataset du modèle introuvable : {exc}") from exc
    protocol = manifest["protocol"]
    day = _session(feed, query.as_of)
    try:
        snap = feed.snapshot(day, protocol.get("approved_models", []), protocol["test"][0])
        snap.update(NEUTRAL)
        snap["model_input"] = runtime.model_context(snap)
    except ValueError as exc:  # ex. première séance de l'archive : pas assez d'historique
        raise SessionUnavailable(f"Séance du {_fr(day)} inutilisable : {exc}") from exc
    engine = _engine(runtime)

    yield Step.MODEL
    try:
        gpu = lock("gpu").acquire(timeout=0)
    except Timeout as exc:
        raise GpuBusy(GPU_BUSY) from exc
    with gpu:
        try:
            allocation = runtime.lab_allocation(snap, engine)
        except InvalidOutput:
            raise
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            raise SpecializedUnavailable(f"Qwen fine-tuné indisponible : {exc}") from exc
        finally:
            release_model()

    notes = []
    if day != query.as_of:
        notes.append(f"Séance utilisée : {_fr(day)}, la dernière connue au {_fr(query.as_of)}.")
    if (split := _split(protocol, day)) is not None:
        notes.append(SPLITS[split])
    yield Decision(
        ticker=query.ticker,
        as_of=day,
        horizon_days=1,
        action=allocation.action,
        confidence=allocation.confidence,
        justification=allocation.justification,
        key_factors=_factors(allocation, snap["model_input"]),
        model=_label(engine, cfg.output),
        notes=notes,
    )
