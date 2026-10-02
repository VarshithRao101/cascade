import shutil
from pathlib import Path

import pytest
import yaml

from certcascade.config import config_hash, init_config, load_config
from certcascade.config.loader import templates_dir
from certcascade.core.errors import ConfigError


@pytest.fixture
def cfg_dir(tmp_path: Path) -> Path:
    d = tmp_path / "config"
    shutil.copytree(templates_dir(), d)
    return d


def _edit(d: Path, name: str, fn) -> None:
    p = d / f"{name}.yaml"
    data = yaml.safe_load(p.read_text())
    fn(data)
    p.write_text(yaml.safe_dump(data))


def test_templates_load():
    cfg = load_config(templates_dir())
    assert cfg.policy.strong_tier == "T3"
    ids = [sm.id for _, sm in cfg.models.all_submodels()]
    assert ids == ["mock-small", "mock-mid", "mock-strong"]
    assert cfg.models.submodel("mock-strong")[0] == "T3"


def test_hash_is_stable(cfg_dir):
    assert config_hash(load_config(cfg_dir)) == config_hash(load_config(cfg_dir))


def test_missing_price_refused(cfg_dir):
    _edit(cfg_dir, "prices", lambda d: d["models"].pop("mock-mid"))
    with pytest.raises(ConfigError, match="no entry for submodels"):
        load_config(cfg_dir)


def test_unknown_provider_rejected(cfg_dir):
    _edit(cfg_dir, "models", lambda d: d["tiers"]["T1"]["submodels"][0].update(provider="nope"))
    with pytest.raises(ConfigError, match="unknown provider"):
        load_config(cfg_dir)


def test_extra_keys_forbidden(cfg_dir):
    _edit(cfg_dir, "settings", lambda d: d.update(api_key="sk-should-not-be-here"))
    with pytest.raises(ConfigError, match="api_key"):
        load_config(cfg_dir)


def test_non_mock_provider_needs_url(cfg_dir):
    _edit(cfg_dir, "models", lambda d: d["providers"].update(agg={"kind": "openai_compatible"}))
    with pytest.raises(ConfigError, match="requires base_url"):
        load_config(cfg_dir)


def test_epsilon_bounds(cfg_dir):
    _edit(cfg_dir, "policy", lambda d: d["profiles"]["cascade"].update(epsilon=1.5))
    with pytest.raises(ConfigError, match="epsilon"):
        load_config(cfg_dir)


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="missing config file"):
        load_config(tmp_path)


def test_init_config_does_not_overwrite(tmp_path):
    first = init_config(tmp_path / "c")
    assert len(first) == 5
    assert init_config(tmp_path / "c") == []
