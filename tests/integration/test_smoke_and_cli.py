import json
import subprocess
import sys
import sysconfig
from pathlib import Path

from typer.testing import CliRunner

from certcascade.cli.main import app
from certcascade.config.loader import templates_dir
from certcascade.evalkit.smoke import SMOKE_QUERIES, run_smoke
from certcascade.runtime import build_runtime


def test_smoke_suite_20_queries(tmp_path):
    rt = build_runtime(templates_dir(), db_path=str(tmp_path / "s.db"),
                       runs_dir=str(tmp_path / "runs"))
    try:
        s = run_smoke(rt)
    finally:
        rt.close()
    assert len(SMOKE_QUERIES) == 20 and s["queries"] == 20
    # >= 1 row per query; model-answered queries add generation rows (rule answers do not)
    assert s["ledger_reconciled"] and s["ledger_rows"] >= 36
    assert s["total_usd"] > 0 and Path(s["report_path"]).exists()
    assert 0.5 <= s["accuracy"] <= 1.0


def test_cli_init_and_doctor(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["init"])
    assert r.exit_code == 0 and (tmp_path / "config" / "models.yaml").exists()
    r = CliRunner().invoke(app, ["doctor"])
    assert r.exit_code == 0 and json.loads(r.stdout)["config"] == "ok"


def test_cli_entry_point_eval(tmp_path):
    # the scripts dir is next to python.exe in a venv but not in a system install (CI Windows)
    exe = Path(sysconfig.get_path("scripts")) / ("cascade.exe" if sys.platform == "win32"
                                                  else "cascade")
    subprocess.run([str(exe), "init"], cwd=tmp_path, check=True, capture_output=True)
    out = subprocess.run([str(exe), "eval", "--suite", "smoke"], cwd=tmp_path, check=True,
                         capture_output=True, text=True).stdout
    assert "queries=20" in out and "reconciled" in out
