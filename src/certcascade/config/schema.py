"""Validated configuration models. See docs/07 §6.

No secrets live here: providers name the environment variable holding a key,
never the key itself.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

TIER_ORDER = ("T0", "T1", "T2", "T3")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- settings.yaml ----------
class SettingsConfig(_Strict):
    host: str = "127.0.0.1"
    port: int = Field(8787, ge=1, le=65535)
    db_path: str = "runs/cascade.db"
    runs_dir: str = "runs"
    ui_enabled: bool = True
    mcp_enabled: bool = False
    log_content: bool = True  # store prompts/answers locally (docs/22 §4)
    artifacts_dir: str = "runs/artifacts"  # estimator.joblib, policy.json (P2)
    workspace_ttl_s: int = Field(86400, ge=0)  # S8 answer reuse window (P5)
    # D-120: benchmark datasets of this world (label matrix, recertification replay, votes).
    datasets: list[str] = Field(default_factory=lambda: [
        "gsm8k", "math500", "mmlu_pro", "humanevalplus", "mbppplus"])


# ---------- models.yaml ----------
class ProviderConfig(_Strict):
    kind: Literal["mock", "openai_compatible", "openai_responses", "ollama"]
    base_url: str | None = None
    api_key_env: str | None = None  # name of env var / keyring entry, never the value
    # Provider protection (measured 2026-10-03: motapis answers "Too many requests at once"
    # and 503 when ~40 calls run in parallel). Limits apply per process.
    # Extra keys of the same account/provider (names only). Calls go to whichever key has a
    # free slot; each key has its own `max_concurrency` gate (D-066).
    extra_key_envs: list[str] = Field(default_factory=list)
    # Keys used IN ORDER after the current one is retired (quota used up, or it keeps
    # refusing even at one call at a time). Retired keys are remembered for the day (D-069).
    fallback_key_envs: list[str] = Field(default_factory=list)
    max_concurrency: int = Field(4, ge=1, le=256)
    retries: int = Field(5, ge=0, le=20)  # on 429 / 5xx / connection errors
    backoff_s: float = Field(4.0, ge=0.0)  # base of exponential backoff (+ jitter)

    @model_validator(mode="after")
    def _needs_url(self) -> ProviderConfig:
        if self.kind != "mock" and not self.base_url:
            raise ValueError(f"provider kind '{self.kind}' requires base_url")
        return self


class MockParams(_Strict):
    skill: float = Field(0.8, ge=0.0, le=1.0)  # P(correct) at difficulty 0
    difficulty_slope: float = Field(0.05, ge=0.0, le=1.0)  # skill lost per score point
    latency_ms: float = Field(50.0, ge=0.0)
    out_tokens: int = Field(60, ge=1)
    truncate_rate: float = Field(0.0, ge=0.0, le=1.0)  # P(finish_reason=length)


class SubModelConfig(_Strict):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_\-]*$")
    provider: str
    model: str
    ctx: int = Field(8192, ge=256)
    family: str = "unknown"
    mock: MockParams | None = None
    # Sampling: 0 = deterministic where possible (default). Reasoning models may reject 0;
    # set `temperature: null` to send none (provider default) and record it (D-064).
    temperature: float | None = Field(0.0, ge=0.0, le=2.0)
    reasoning_effort: Literal["none", "minimal", "low", "medium", "high"] | None = None
    timeout_s: float = Field(180.0, gt=0.0)


class TierConfig(_Strict):
    submodels: list[SubModelConfig] = Field(min_length=1)


class ModelsConfig(_Strict):
    providers: dict[str, ProviderConfig]
    tiers: dict[Literal["T0", "T1", "T2", "T3"], TierConfig]
    # D-089: optional free local model that breaks ties between the two cheap answers. Not
    # a tier: it never answers alone, so it is not in the label matrix or the ladder.
    tiebreak: SubModelConfig | None = None

    @model_validator(mode="after")
    def _check_refs(self) -> ModelsConfig:
        if self.tiebreak is not None and self.tiebreak.provider not in self.providers:
            raise ValueError(f"tiebreak: unknown provider '{self.tiebreak.provider}'")
        seen: set[str] = set()
        for tier, cfg in self.tiers.items():
            for sm in cfg.submodels:
                if sm.provider not in self.providers:
                    raise ValueError(f"{tier}/{sm.id}: unknown provider '{sm.provider}'")
                if sm.id in seen:
                    raise ValueError(f"duplicate submodel id '{sm.id}'")
                seen.add(sm.id)
                if self.providers[sm.provider].kind == "mock" and sm.mock is None:
                    sm.mock = MockParams()
        return self

    def all_submodels(self) -> list[tuple[str, SubModelConfig]]:
        return [
            (t, sm) for t in TIER_ORDER if t in self.tiers for sm in self.tiers[t].submodels
        ]

    def submodel(self, submodel_id: str) -> tuple[str, SubModelConfig]:
        for tier, sm in self.all_submodels():
            if sm.id == submodel_id:
                return tier, sm
        raise KeyError(submodel_id)


# ---------- prices.yaml ----------
class PriceEntry(_Strict):
    input_per_mtok: float = Field(ge=0.0)
    output_per_mtok: float = Field(ge=0.0)
    cached_input_per_mtok: float = Field(0.0, ge=0.0)
    source: str = "unset"
    checked: str = "unset"


class LocalCosts(_Strict):
    electricity_per_kwh: float = Field(0.0, ge=0.0)  # ASSUMPTION, set by owner
    gpu_hourly_amortized: float = Field(0.0, ge=0.0)  # ASSUMPTION


class PricesConfig(_Strict):
    version: str
    currency: str = "USD"
    models: dict[str, PriceEntry]
    local: LocalCosts = LocalCosts()
    cpu_per_second: float = Field(0.0, ge=0.0)


# ---------- policy.yaml ----------
class ProfileConfig(_Strict):
    epsilon: float = Field(gt=0.0, lt=1.0)
    delta: float = Field(gt=0.0, lt=1.0)
    setup: Literal["A", "D"] = "A"  # A = strong-only; D = CASCADE (P2: D-lite)


class PolicyConfig(_Strict):
    guarantee: Literal["G-rel", "G-abs"] = "G-rel"
    max_escalations: int = Field(2, ge=0, le=5)
    strong_tier: Literal["T1", "T2", "T3"] = "T3"
    length_epsilon: float = Field(0.05, gt=0.0, lt=1.0)  # N4 ε_len (excess omission vs L3)
    length_delta: float = Field(0.10, gt=0.0, lt=1.0)
    # N2 (P5): session-level certificate. Handoff drift after a switch must come from a
    # measured switch matrix; None = unknown, so N2 is not calibrated (per-turn routing).
    session_delta: float = Field(0.10, gt=0.0, lt=1.0)
    # Break-even (P5): $ value of one second of added latency (0 = latency is free).
    latency_value_per_s: float = Field(0.0, ge=0.0)
    # N5 monitoring (P6): share of certified traffic audited (targeted allocation scales it
    # per cell) and the e-process false-alarm level α.
    audit_rate: float = Field(0.05, ge=0.0, le=1.0)
    monitor_alpha: float = Field(0.05, gt=0.0, lt=1.0)
    session_drift_down: float | None = Field(None, ge=0.0, le=1.0)
    session_drift_up: float | None = Field(None, ge=0.0, le=1.0)
    session_drift_source: str = "unset"  # "switch-matrix <date>" or "SYNTHETIC"
    profiles: dict[str, ProfileConfig]
    flags: dict[str, bool] = Field(default_factory=dict)  # ablation flags, docs/05

    @model_validator(mode="after")
    def _has_default_profile(self) -> PolicyConfig:
        if "cascade" not in self.profiles:
            raise ValueError("policy.profiles must define 'cascade'")
        return self


# ---------- verifiers.yaml ----------
class VerifierConfig(_Strict):
    id: str
    kind: Literal["mock", "rule", "sympy", "code_tests", "retrieval", "agreement", "judge",
                  "all"]
    false_accept: float = Field(0.1, ge=0.0, le=1.0)  # mock only: blind spot β
    false_reject: float = Field(0.05, ge=0.0, le=1.0)  # mock only: φ
    # mock only: β per generator (tier-conditional blind spot, "Cheap Verifiers" C4) and how
    # strongly misses track the SYNTHETIC item difficulty (0 = independent of difficulty).
    false_accept_by_executor: dict[str, float] = Field(default_factory=dict)
    difficulty_corr: float = Field(0.0, ge=0.0, le=1.0)
    executor: str | None = None  # agreement: the submodel that solves a second time
    members: list[str] = Field(default_factory=list)  # all: passes iff every member passes
    provider: str | None = None  # judge: provider + model (from config, never hardcoded)
    model: str | None = None
    family: str = "unknown"  # model family of the judge (pairing prefers a different one)
    max_tokens: int = Field(512, ge=16)
    timeout_s: float = Field(30.0, gt=0.0)

    @model_validator(mode="after")
    def _kind_fields(self) -> VerifierConfig:
        if self.kind == "agreement" and not self.executor:
            raise ValueError(f"verifier {self.id}: kind 'agreement' needs 'executor'")
        if self.kind == "judge" and not (self.provider and self.model):
            raise ValueError(f"verifier {self.id}: kind 'judge' needs 'provider' and 'model'")
        if self.kind == "all" and len(self.members) < 2:
            raise ValueError(f"verifier {self.id}: kind 'all' needs at least two members")
        return self


class VerifiersConfig(_Strict):
    verifiers: list[VerifierConfig]
    pairing: dict[str, str] = Field(default_factory=dict)  # submodel id -> verifier id

    @model_validator(mode="after")
    def _check_pairing(self) -> VerifiersConfig:
        ids = {v.id for v in self.verifiers}
        kinds = {v.id: v.kind for v in self.verifiers}
        for v in self.verifiers:
            for m in v.members:
                if m not in ids or kinds[m] == "all":
                    raise ValueError(f"verifier {v.id}: member '{m}' must be a configured, "
                                     "non-composite verifier")
        for sm, vid in self.pairing.items():
            if vid not in ids:
                raise ValueError(f"pairing {sm} -> unknown verifier '{vid}'")
        return self


# ---------- aggregate ----------
class CascadeConfig(_Strict):
    settings: SettingsConfig
    models: ModelsConfig
    prices: PricesConfig
    policy: PolicyConfig
    verifiers: VerifiersConfig

    @model_validator(mode="after")
    def _cross_checks(self) -> CascadeConfig:
        ids = {sm.id for _, sm in self.models.all_submodels()}
        missing = sorted(i for i in ids if i not in self.prices.models)
        if missing:
            raise ValueError(f"prices.yaml has no entry for submodels {missing} (refusing)")
        if self.policy.strong_tier not in self.models.tiers:
            raise ValueError(f"policy.strong_tier {self.policy.strong_tier} not in models.yaml")
        unknown = [k for k in self.verifiers.pairing if k not in ids]
        if unknown:
            raise ValueError(f"verifiers.pairing references unknown submodels {unknown}")
        for v in self.verifiers.verifiers:
            if v.kind == "agreement" and v.executor not in ids:
                raise ValueError(f"verifier {v.id}: unknown agreement executor '{v.executor}'")
            if v.kind == "judge":
                if v.provider not in self.models.providers:
                    raise ValueError(f"verifier {v.id}: unknown provider '{v.provider}'")
                if v.id not in self.prices.models:
                    raise ValueError(f"prices.yaml has no entry for judge verifier '{v.id}'")
            bad = [e for e in v.false_accept_by_executor if e not in ids]
            if bad:
                raise ValueError(f"verifier {v.id}: false_accept_by_executor names {bad}")
        return self
