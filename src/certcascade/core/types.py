"""Core domain types shared by every layer (docs/07 §3). Only pydantic is imported."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

TaskType = Literal["chat", "math", "code", "factual", "reasoning", "other"]
LengthClass = Literal["L0", "L1", "L2", "L3"]
CellStateName = Literal["CERTIFIED", "PROVISIONAL", "REVOKED", "UNCERTIFIED"]
# fallback (D-100): sent to the strongest model because the query is outside the calibrated
# domain (task not calibrated) or hit a pre-filter floor (severity, language, injection).
# Zero excess vs strong-only holds by construction, but no cheap route was certified.
Assurance = Literal["certified", "fallback", "low", "abstain"]
EnergyKind = Literal["measured", "estimate", "none"]
CostTerm = Literal[
    "router", "estimator", "verifier", "generation", "escalation", "history",
    "cache_loss", "handoff", "failsafe_overhead", "audit", "recert", "energy",
]
Source = Literal["openai_api", "mcp", "ui", "cli", "eval"]


class Message(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str


class Overrides(BaseModel):
    epsilon: float | None = None
    detailed: bool = False
    task_hint: TaskType | None = None
    depends_on: list[str] = Field(default_factory=list)  # D-106: parent answer certificates


class TaskRequest(BaseModel):
    query_id: str
    session_id: str | None = None
    turn: int = 0
    messages: list[Message] = Field(min_length=1)
    profile: str = "cascade"
    overrides: Overrides = Overrides()
    source: Source = "cli"
    # Eval-only ground truth hooks (never used for routing decisions).
    meta: dict[str, Any] = Field(default_factory=dict)

    @property
    def last_user_text(self) -> str:
        for m in reversed(self.messages):
            if m.role == "user":
                return m.content
        return self.messages[-1].content


class Estimate(BaseModel):
    score: float = Field(ge=0.0, le=10.0)
    uncertainty: float = Field(ge=0.0)
    task_type: TaskType
    verifiable: bool
    length_class: LengthClass
    severity: float = Field(ge=0.0, le=1.0)
    estimator_version: str


class CellKey(BaseModel):
    task_type: str
    executor_id: str
    verifier_id: str
    band: str
    length_class: str | None = None
    session_state: str | None = None

    @property
    def cell_id(self) -> str:
        parts = [self.task_type, self.executor_id, self.verifier_id, self.band]
        parts += [p for p in (self.length_class, self.session_state) if p]
        return "|".join(parts)


class CellState(BaseModel):
    key: CellKey
    state: CellStateName = "UNCERTIFIED"
    epsilon: float
    delta: float
    n: int = 0
    k: int = 0
    p_value: float | None = None
    threshold: float | None = None
    epoch: int = 0
    deps: dict[str, str] = Field(default_factory=dict)  # component -> fingerprint
    failsafe_target: str | None = None  # cell_id
    revoke_reason: str | None = None


class RouteDecision(BaseModel):
    cell: CellKey
    cell_state: CellStateName
    tier: str
    reason: str
    margin_bump: bool = False
    failsafe: bool = False
    escalation_index: int = 0


class ExecTask(BaseModel):
    query_id: str
    messages: list[Message]
    max_tokens: int = 1024
    style_profile: str = "concise"
    meta: dict[str, Any] = Field(default_factory=dict)


class ExecResult(BaseModel):
    executor_id: str
    text: str
    tokens_in: int = 0
    tokens_out: int = 0
    cached_tokens: int = 0
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    finish_reason: str = "stop"
    model_fingerprint: str = ""
    artifacts: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)
    energy_j: float | None = None
    energy_kind: EnergyKind = "none"


class VerifierResult(BaseModel):
    verifier_id: str
    passed: bool
    score: float | None = None
    cost_usd: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: float = 0.0
    evidence: dict[str, Any] = Field(default_factory=dict)
    audit_sampled: bool = False
    applicable: bool = True  # False: the check had nothing to test (gated as a fail)


class CostRow(BaseModel):
    """One ledger line: a single cost term for a single component of one query."""

    run_id: str
    query_id: str
    session_id: str | None = None
    turn: int = 0
    stage: str
    component: str
    cost_term: CostTerm
    executor_id: str | None = None
    model_name: str | None = None
    model_fingerprint: str | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    cached_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    energy_j: float | None = None
    energy_kind: EnergyKind = "none"
    price_version: str | None = None
    prompt_hash: str | None = None
    cell_id: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class CertificateSummary(BaseModel):
    cell_id: str
    state: CellStateName
    epsilon: float
    delta: float
    epoch: int


class TraceEvent(BaseModel):
    type: str
    ts: str
    query_id: str
    stage: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class CascadeResponse(BaseModel):
    query_id: str
    text: str
    assurance: Assurance
    certificate: CertificateSummary
    tier: str
    executor_id: str
    escalations: int
    cost_usd: float
    cost_terms: dict[str, float]
    tokens_in: int
    tokens_out: int
    latency_ms: float
    trace_id: str
    answer_certificate: dict | None = None  # D-106: signed, revocable answer certificate
