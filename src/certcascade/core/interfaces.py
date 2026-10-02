"""Interfaces that domain services depend on; adapters implement them (docs/07 §4)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from certcascade.core.types import (
    CellKey,
    CellState,
    CostRow,
    ExecResult,
    ExecTask,
    TraceEvent,
    VerifierResult,
)


@runtime_checkable
class Executor(Protocol):
    id: str

    def run(self, task: ExecTask) -> ExecResult: ...

    def fingerprint(self) -> str:
        """Behavioral fingerprint used by N5 change detection."""
        ...


@runtime_checkable
class Verifier(Protocol):
    id: str

    def verify(self, task: ExecTask, result: ExecResult) -> VerifierResult: ...


@runtime_checkable
class CellRegistry(Protocol):
    def lookup(self, key: CellKey) -> CellState: ...

    def upsert(self, state: CellState) -> None: ...

    def revoke(self, component: str, new_fingerprint: str, reason: str) -> list[str]: ...


@runtime_checkable
class LedgerSink(Protocol):
    def write(self, rows: list[CostRow]) -> None: ...


@runtime_checkable
class TraceSink(Protocol):
    def emit(self, event: TraceEvent) -> None: ...


@runtime_checkable
class Equivalence(Protocol):
    """N5 carry-over: must be *sound* for the task's correctness function (docs/08 §7)."""

    def equivalent(self, task_type: str, a_old: str, a_new: str) -> bool: ...
