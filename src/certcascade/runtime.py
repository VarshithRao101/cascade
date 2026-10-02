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

    def close(self) -> None:
        self.pipeline.finish_run()
        self.db.close()


def build_runtime(config_dir: str | Path | None = None, db_path: str | None = None,
                  runs_dir: str | None = None) -> Runtime:
    load_dotenv(".env")  # gitignored; real environment variables take precedence
    cfg = load_config(config_dir)
    db = Database(db_path or cfg.settings.db_path)
    ledger = Ledger(db, runs_dir or cfg.settings.runs_dir)
    default = cfg.policy.profiles["cascade"]
    registry = SqliteCellRegistry(db, default.epsilon, default.delta)
    trace = TraceCollector()
    pricer = Pricer(cfg.prices)
    executors = build_executors(cfg)
    pipeline = Pipeline(cfg, db, executors, build_verifiers(cfg, executors, pricer), registry,
                        ledger, pricer, trace)
    return Runtime(cfg=cfg, db=db, pipeline=pipeline, trace=trace, ledger=ledger)
