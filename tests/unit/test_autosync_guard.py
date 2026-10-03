"""The auto-push guard must block credential values but not env-var names (D-021)."""

import importlib.util
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("autosync", ROOT / "scripts" / "autosync.py")
autosync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(autosync)

# Fake credential-shaped values, built at runtime so this source file itself never matches.
FAKE = "abcd1234" + "efgh5678ijkl"
FAKE2 = "Zx9yQ8wR7v" + "T6uS5pO4nM3"


@pytest.mark.parametrize("line,blocked", [
    (f"CASCADE_AGGREGATOR_KEY={FAKE}", True),
    ("api_key: 'sk-" + "proj-ABCDEFGHIJKLMNOPQRSTUV'", True),
    (f'OPENAI_API_KEY="{FAKE2}"', True),
    ("CASCADE_AGGREGATOR_KEY=", False),
    ("api_key_env: CASCADE_AGGREGATOR_KEY", False),
    ("    api_key_env: CASCADE_AGGREGATOR_KEY_2   # comment", False),
    ("extra_key_envs: [CASCADE_AGGREGATOR_KEY_2]", False),
    (f"CASCADE_AGGREGATOR_KEY_2={FAKE}", True),
    ("TOKEN=" + "ABCDEFGH" + "12345678abc", True),
    ("aws_key=" + "AKIAQWERTY" + "1234567890", True),  # all-caps secret, no underscore
    ("token budget is 16 tokens", False),
    ("max_tokens = 1024", False),
    ("prompt_hash=TEMPLATE_HASH", False),
    # minified JS: the value has no digit; a digit later on the same line must not count
    ("{tokensIn:e.result.usage.prompt_tokens,x:1234}", False),
])
def test_secret_content_regex(line, blocked):
    assert bool(autosync.SECRET_CONTENT.search(line)) is blocked


def test_no_tracked_file_trips_the_guard():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True,
                           text=True).stdout.split()
    hits = []
    for f in files:
        try:
            text = (ROOT / f).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        hits += [f"{f}:{i}" for i, line in enumerate(text.splitlines(), 1)
                 if autosync.SECRET_CONTENT.search(line)]
    assert hits == []


def test_env_example_paths():
    assert autosync.looks_secret(".env") and not autosync.looks_secret(".env.example")
