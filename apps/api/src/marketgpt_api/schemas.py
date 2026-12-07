"""Response shapes of the research API, exported to TypeScript (`npm run gen:api`).

Every model allows extra fields: the journal is append-only and older records carry fields
that newer code no longer writes, so a response model must never drop data.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class Open(BaseModel):
    model_config = ConfigDict(extra="allow")


Metrics = dict[str, float | list[float] | None]
Scores = dict[str, float | None]


class Created(BaseModel):
    id: str


class AccountState(Open):
    cash: float
    shares: float = 0
    basis: float = 0
    realized: float = 0
    fees: float = 0
    slippage: float = 0
    traded: float = 0
    dividends: float = 0


class Fill(Open):
    quantity: float
    price: float
    fee: float
    slippage: float


class AllocationOut(Open):
    action: str
    target: float
    justification: str
    direction: str | None = None
    evidence: list[str] = []
    risks: list[str] = []
    confidence: float | None = None


class Prediction(Open):
    raw: str
    seconds: float
    cached: bool
    checks: dict[str, Any]
    tokens_in: int | None = None
    tokens_out: int | None = None


class StrategyRow(Open):
    before: AccountState
    account: AccountState
    allocation: AllocationOut
    previous_exposure: float
    equity: float
    exposure: float
    pnl: float
    fill: Fill | None
    inference: Prediction | None
    fallback: bool = False
    correct: bool | None = None


class PricePoint(Open):
    session: str
    close: float
    open: float | None = None
    available_at: str | None = None


class Session(Open):
    day: str
    next_session: str
    cutoff: str
    history: list[PricePoint]
    signals: dict[str, Any]
    sources: list[dict[str, Any]]
    fixed_input: dict[str, Any]
    reference: dict[str, Any]
    fixed: dict[str, Prediction]
    strategies: dict[str, StrategyRow]
    open: float
    close: float
    dividend: float = 0
    observed: str
    human: dict[str, Any] | None = None


class FrozenDesign(Open):
    profile: str = "default"
    name: str
    sessions: int
    start: str | None = None
    end: str | None = None
    scenario: str
    initial: float
    fee_bps: float
    slip_bps: float
    min_trade: float = 0
    output_tokens: int
    allow_reconstructed: bool = False


class Manifest(Open):
    version: str | None = None
    design: FrozenDesign
    asset: str
    dates: list[str]
    eligible: int
    max_calls: int
    dataset: str
    dataset_version: str
    teacher: str
    source: str
    code: dict[str, Any] | str
    models: dict[str, Any]
    training: dict[str, Any] | None
    limitations: list[str]


class LogLine(Open):
    at: str
    message: str


class Performance(Open):
    elapsed_seconds: float
    checkpoint_seconds: float | None = None
    eta_seconds: float | None = None
    failures: int
    calls: int
    hits: int
    seconds: float
    tokens_in: int
    tokens_out: int
    gpu_bytes: int


class ExperimentSummary(Open):
    id: str
    name: str
    status: str
    created: str | None = None
    detail: str | None = None
    checkpoints: int | None = None
    first: str | None = None
    last: str | None = None
    dataset: str | None = None
    verified: bool | None = None


class Overview(Open):
    """A cohort without its session journal (polled while it runs)."""

    id: str
    status: str
    detail: str | None = None
    created: str
    manifest: Manifest
    metrics: dict[str, Metrics]
    intelligence: dict[str, Scores]
    logs: list[LogLine]
    performance: Performance
    human: dict[str, Any] = {}
    worker_alive: bool = False
    verified: bool | None = None
    checkpoints: int
    last_day: str | None = None


class Report(Open):
    id: str
    status: str
    detail: str | None = None
    created: str
    manifest: Manifest
    days: list[Session]
    metrics: dict[str, Metrics]
    intelligence: dict[str, Scores]
    logs: list[LogLine]
    performance: Performance
    human: dict[str, Any] = {}
    worker_alive: bool = False
    verified: bool | None = None


class Plan(BaseModel):
    manifest: dict[str, Any]
    issues: list[str]
    estimated_seconds: float | None


class Profiles(BaseModel):
    offline: bool
    choices: list[str]


class RunConfig(Open):
    kind: str = "archive"
    variant: str | None = None
    mode: str
    start: str
    end: str
    initial: float
    fee_bps: float
    slip_bps: float
    min_trade: float = 0


class RunInfo(Open):
    id: str
    status: str
    config: RunConfig


class Failure(Open):
    recorded: str
    message: str


class JournalEntry(Open):
    decision: dict[str, Any] | None = None
    execution: dict[str, Any] | None = None
    outcome: dict[str, Any] | None = None


class Run(RunInfo):
    error: str | None = None
    failures: list[Failure] = []
    manifest: dict[str, Any]
    total: int
    decisions: int
    fallbacks: int = 0
    metrics: Metrics
    journal: dict[str, JournalEntry]
    worker_alive: bool = False


class Synthesis(BaseModel):
    text: str
    model: str
    cutoff: str


class Specialization(BaseModel):
    base: str
    revision: str
    training: dict[str, Any] | None
    fixed: dict[str, Any] | None
    portfolios: dict[str, Any] | None


class Interpretation(BaseModel):
    cutoff: str
    evidence: dict[str, Any]
    answers: dict[str, dict[str, Any]]
