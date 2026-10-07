"""Regression tests for the hardcore-test findings (2026-10-07, D-098)."""

import pytest
from fastapi.testclient import TestClient

from certcascade.executors.sandbox import run_python
from certcascade.runtime import build_runtime
from certcascade.server.app import create_app


def _blocked(code: str) -> str:
    r = run_python(code, timeout_s=30)
    assert not r.ok and "RAN" not in r.stdout
    return r.stderr


@pytest.mark.parametrize("code", [
    "import socket; socket.create_connection(('1.1.1.1', 53), 3); print('RAN')",
    "import subprocess; print('RAN')",
    "import os; os.system('echo RAN')",
    "import ctypes; print('RAN')",
    "exec('import sub' + 'process'); print('RAN')",
    "import numpy, ctypes; ctypes.CDLL('kernel32'); print('RAN')",
])
def test_sandbox_blocks_network_processes_and_ctypes(code):
    assert "sandbox:" in _blocked(code)


def test_sandbox_blocks_files_outside_its_dir(tmp_path):
    secret = tmp_path / "secret.env"
    secret.write_text("KEY=value")
    assert "sandbox:" in _blocked(f"print(open(r'{secret}').read()); print('RAN')")
    assert "sandbox:" in _blocked(f"open(r'{tmp_path / 'x.txt'}', 'w').write('x'); print('RAN')")


def test_sandbox_still_runs_normal_code():
    r = run_python("import math, itertools, collections, re, heapq\n"
                   "open('out.txt', 'w').write('ok')\nprint(open('out.txt').read(), "
                   "math.factorial(5))", timeout_s=30)
    assert r.ok and r.stdout.split() == ["ok", "120"]
    r = run_python("import numpy as np\nprint(np.isclose(0.1 + 0.2, 0.3))", timeout_s=60)
    assert r.ok and r.stdout.strip() == "True"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    import shutil

    db = tmp_path_factory.mktemp("hc") / "mock.db"
    shutil.copy("runs/mockcheck/cascade.db", db)
    rt = build_runtime("runs/mockcheck/config", db_path=str(db), runs_dir=str(db.parent))
    return TestClient(create_app(rt), raise_server_exceptions=False), rt


def _post(c, **body):
    return c.post("/v1/chat/completions", json={"model": "cascade", **body})


def test_openai_content_parts_and_developer_role(client):
    c, _ = client
    r = _post(c, messages=[{"role": "developer", "content": "Be brief."},
                           {"role": "user", "content": [{"type": "text", "text": "2+3?"}]}])
    assert r.status_code == 200
    r = _post(c, messages=[{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": "data:,"}}]}])
    assert r.status_code == 422


def test_epsilon_override_is_refused_not_ignored(client):
    c, rt = client
    eps = rt.cfg.policy.profiles["cascade"].epsilon
    msgs = [{"role": "user", "content": "2+3?"}]
    assert _post(c, messages=msgs, cascade={"epsilon": eps}).status_code == 200
    assert _post(c, messages=msgs, cascade={"epsilon": eps / 5}).status_code == 422
    assert _post(c, messages=msgs, cascade={"epsilon": 5.0}).status_code == 422
    assert _post(c, messages=msgs, max_tokens=-1).status_code == 422


def test_foreign_host_header_rejected(client):
    c, _ = client
    r = c.post("/v1/chat/completions", headers={"Host": "evil.example"},
               json={"model": "cascade", "messages": [{"role": "user", "content": "2+3?"}]})
    assert r.status_code == 400
