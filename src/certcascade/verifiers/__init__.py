"""Verifier adapters and factory (N1, P4)."""

from __future__ import annotations

from certcascade.config.schema import CascadeConfig, SubModelConfig
from certcascade.core.errors import ConfigError
from certcascade.core.interfaces import Executor, Verifier
from certcascade.ledger.costs import Pricer
from certcascade.verifiers.mock import MockVerifier


def build_verifiers(cfg: CascadeConfig, executors: dict[str, Executor] | None = None,
                    pricer: Pricer | None = None) -> dict[str, Verifier]:
    if executors is None:
        from certcascade.executors import build_executors

        executors = build_executors(cfg)
    pricer = pricer or Pricer(cfg.prices)
    out: dict[str, Verifier] = {}
    for v in cfg.verifiers.verifiers:
        if v.kind == "all":
            continue  # built below, from its members
        if v.kind == "mock":
            out[v.id] = MockVerifier(v.id, v.false_accept, v.false_reject,
                                     v.false_accept_by_executor, v.difficulty_corr)
        elif v.kind == "code_tests":
            from certcascade.verifiers.code_tests import VisibleTestsVerifier

            out[v.id] = VisibleTestsVerifier(v.id, v.timeout_s)
        elif v.kind == "sympy":
            from certcascade.verifiers.sympy_check import ArithmeticVerifier

            out[v.id] = ArithmeticVerifier(v.id)
        elif v.kind == "agreement":
            if v.executor not in executors:
                raise ConfigError(f"verifier {v.id}: executor '{v.executor}' not built")
            from certcascade.verifiers.agreement import AgreementVerifier

            out[v.id] = AgreementVerifier(v.id, executors[v.executor], pricer, v.max_tokens)
            from certcascade.calibration import fit

            fit.AGREE_PARTNERS[v.id] = v.executor  # lets calibration find redundant checks (D-086)
        elif v.kind == "judge":
            from certcascade.executors import build_executor

            sm = SubModelConfig(id=v.id, provider=v.provider, model=v.model,
                                family=v.family)
            judge_model = build_executor(sm, cfg.models.providers[v.provider])
            from certcascade.verifiers.judge import JudgeVerifier

            out[v.id] = JudgeVerifier(v.id, judge_model, pricer, v.max_tokens)
        else:
            raise ConfigError(f"verifier kind '{v.kind}' is not implemented ({v.id})")
    for v in cfg.verifiers.verifiers:
        if v.kind == "all":
            from certcascade.verifiers.composite import AllVerifier

            out[v.id] = AllVerifier(v.id, [out[m] for m in v.members])
    return out


def verifier_family(cfg: CascadeConfig, verifier_id: str) -> str:
    """Model family behind a verifier ('tool' for solvers/tests; used to avoid pairing a
    generator with a same-family checker)."""
    v = next(x for x in cfg.verifiers.verifiers if x.id == verifier_id)
    if v.kind == "agreement":
        return cfg.models.submodel(v.executor)[1].family
    if v.kind == "judge":
        return v.family
    if v.kind == "all":  # inherits the first model family among its members
        fams = [verifier_family(cfg, m) for m in v.members]
        return next((f for f in fams if f != "tool"), "tool")
    return "tool"
