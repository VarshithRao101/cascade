"""Composition root: builds every component from config. Used by CLI, server and eval."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from certcascade.certificate.registry import SqliteCellRegistry
from certcascade.config.dotenv import load_dotenv
from certcascade.config.loader import load_config
from certcascade.config.schema import CascadeConfig
from certcascade.executors import build_executors
from certcascade.ledger.costs import Pricer
from certcascade.ledger.ledger import Ledger
from certcascade.pipeline.orchestrator import Pipeline
from certcascade.pipeline.trace import TraceCollector
from certcascade.storage.db import Database
from certcascade.verifiers import build_verifiers


@dataclass
class Runtime:
    cfg: CascadeConfig
    db: Database
    pipeline: Pipeline
    trace: TraceCollector
    ledger: Ledger
    config_dir: Path | None = None  # None = bundled templates (read-only)

    def close(self) -> None:
        self.pipeline.finish_run()
        self.db.close()


def build_runtime(config_dir: str | Path | None = None, db_path: str | None = None,
                  runs_dir: str | None = None) -> Runtime:
    load_dotenv(".env")  # gitignored; real environment variables take precedence
    cfg = load_config(config_dir)
    from certcascade.evalkit.matrix import set_active_datasets

    set_active_datasets(cfg.settings.datasets)
    db = Database(db_path or cfg.settings.db_path)
    ledger = Ledger(db, runs_dir or cfg.settings.runs_dir)
    default = cfg.policy.profiles["cascade"]
    registry = SqliteCellRegistry(db, default.epsilon, default.delta)
    trace = TraceCollector()
    pricer = Pricer(cfg.prices)
    executors = build_executors(cfg)
    pipeline = Pipeline(cfg, db, executors, build_verifiers(cfg, executors, pricer), registry,
                        ledger, pricer, trace)
    from certcascade.calibration import fit
    from certcascade.verifiers.tiebreak import build_tiebreaker

    pipeline.tiebreaker = build_tiebreaker(cfg, pricer)  # D-089 (None if not configured)
    fit.TIEBREAK_DEFAULT = pipeline.tiebreaker is not None
    from certcascade.config.loader import templates_dir

    d = Path(config_dir) if config_dir else Path("config")
    editable = d.exists() and d.resolve() != Path(templates_dir()).resolve()
    return Runtime(cfg=cfg, db=db, pipeline=pipeline, trace=trace, ledger=ledger,
                   config_dir=d.resolve() if editable else None)
