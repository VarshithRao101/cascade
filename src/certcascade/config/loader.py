"""Load and validate the five YAML config files into one CascadeConfig."""

from __future__ import annotations

import hashlib
import json
import shutil
from importlib import resources
from pathlib import Path

import yaml
from pydantic import ValidationError

from certcascade.config.schema import CascadeConfig
from certcascade.core.errors import ConfigError

FILES = ("settings", "models", "prices", "policy", "verifiers")


def templates_dir() -> Path:
    return Path(str(resources.files("certcascade.config") / "templates"))


def _read_yaml(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(f"missing config file: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ConfigError(f"{path.name}: invalid YAML: {e}") from e
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name}: top level must be a mapping")
    return data


def load_config(config_dir: str | Path | None = None) -> CascadeConfig:
    """Load from `config_dir` (default ./config, falling back to bundled templates)."""
    d = Path(config_dir) if config_dir else Path("config")
    if config_dir is None and not d.exists():
        d = templates_dir()
    raw = {name: _read_yaml(d / f"{name}.yaml") for name in FILES}
    try:
        return CascadeConfig(**raw)
    except ValidationError as e:
        lines = [f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in e.errors()]
        raise ConfigError("invalid config in " + str(d) + ":\n  " + "\n  ".join(lines)) from e


def config_hash(cfg: CascadeConfig) -> str:
    """Stable hash of the full config, recorded in every run (docs/21)."""
    blob = json.dumps(cfg.model_dump(mode="json"), sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def init_config(target: str | Path = "config", overwrite: bool = False) -> list[Path]:
    """Copy bundled templates into `target`. Returns the files written."""
    t = Path(target)
    t.mkdir(parents=True, exist_ok=True)
    written = []
    for name in FILES:
        dst = t / f"{name}.yaml"
        if dst.exists() and not overwrite:
            continue
        shutil.copyfile(templates_dir() / f"{name}.yaml", dst)
        written.append(dst)
    return written
