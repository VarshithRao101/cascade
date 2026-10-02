"""`cascade` command line (docs/10 §6). P0 commands: init, serve, ask, eval, report, doctor."""

from __future__ import annotations

import json
import platform
import sys

import typer

from certcascade import __version__
from certcascade.config.loader import init_config, load_config
from certcascade.core.errors import CascadeError
from certcascade.core.ids import new_id
from certcascade.core.types import Message, TaskRequest

app = typer.Typer(add_completion=False, help="CASCADE: self-healing, risk-certified LLM routing")


@app.command()
def init(config_dir: str = "config", overwrite: bool = False) -> None:
    """Write config templates into ./config (never overwrites unless asked)."""
    written = init_config(config_dir, overwrite=overwrite)
    typer.echo(f"wrote {len(written)} file(s) to {config_dir}/" if written else "config exists")


@app.command()
def ask(question: str, config_dir: str | None = None, detailed: bool = False,
        as_json: bool = typer.Option(False, "--json")) -> None:
    """Ask one question through the pipeline."""
    from certcascade.runtime import build_runtime

    rt = build_runtime(config_dir)
    try:
        req = TaskRequest(query_id=new_id("q"), source="cli",
                          messages=[Message(role="user", content=question)])
        req.overrides.detailed = detailed
        resp = rt.pipeline.handle(req)
    finally:
        rt.close()
    if as_json:
        typer.echo(resp.model_dump_json(indent=2))
    else:
        typer.echo(resp.text)
        typer.echo(f"[{resp.tier}/{resp.executor_id} | {resp.assurance} | "
                   f"${resp.cost_usd:.6f} | {resp.latency_ms:.0f} ms]", err=True)


@app.command(name="eval")
def eval_(suite: str = "smoke", config_dir: str | None = None) -> None:
    """Run an evaluation suite (P0: smoke)."""
    from certcascade.runtime import build_runtime

    if suite != "smoke":
        raise typer.BadParameter("P0 provides only --suite smoke")
    from certcascade.evalkit.smoke import run_smoke

    rt = build_runtime(config_dir)
    try:
        s = run_smoke(rt)
    finally:
        rt.close()
    typer.echo(s["text"])
    typer.echo(f"report: {s['report_path']}")


@app.command()
def report(run_id: str, config_dir: str | None = None) -> None:
    """Print the itemized summary of a past run."""
    from certcascade.ledger.report import format_summary, run_summary
    from certcascade.storage.db import Database

    cfg = load_config(config_dir)
    db = Database(cfg.settings.db_path)
    try:
        typer.echo(format_summary(run_summary(db, run_id)))
    finally:
        db.close()


@app.command()
def serve(config_dir: str | None = None, host: str | None = None, port: int | None = None) -> None:
    """Start the OpenAI-compatible API (UI arrives in U0/U1)."""
    import uvicorn

    from certcascade.runtime import build_runtime
    from certcascade.server.app import create_app

    rt = build_runtime(config_dir)
    rt.pipeline.start_run(meta={"mode": "serve"})
    try:
        uvicorn.run(create_app(rt), host=host or rt.cfg.settings.host,
                    port=port or rt.cfg.settings.port)
    finally:
        rt.close()


@app.command()
def doctor(config_dir: str | None = None) -> None:
    """Check environment and config without printing secrets."""
    checks: dict[str, str] = {"python": sys.version.split()[0], "platform": platform.platform(),
                              "certcascade": __version__}
    try:
        cfg = load_config(config_dir)
        checks["config"] = "ok"
        checks["submodels"] = ", ".join(sm.id for _, sm in cfg.models.all_submodels())
        import os
        for name, p in cfg.models.providers.items():
            if p.api_key_env:
                checks[f"key:{name}"] = "set" if os.environ.get(p.api_key_env) else "MISSING"
    except CascadeError as e:
        checks["config"] = f"ERROR: {e}"
    try:
        import pynvml  # type: ignore[import-not-found]
        pynvml.nvmlInit()
        checks["nvml"] = pynvml.nvmlDeviceGetName(pynvml.nvmlDeviceGetHandleByIndex(0))
    except Exception:
        checks["nvml"] = "not available (install extra 'gpu' for Stage B)"
    typer.echo(json.dumps(checks, indent=2))


if __name__ == "__main__":
    app()
