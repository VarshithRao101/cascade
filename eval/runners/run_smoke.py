"""Thin research-repo entry point: `python -m eval.runners.run_smoke` (same as `cascade eval`)."""

from certcascade.evalkit.smoke import run_smoke
from certcascade.runtime import build_runtime

if __name__ == "__main__":
    rt = build_runtime()
    try:
        s = run_smoke(rt)
    finally:
        rt.close()
    print(s["text"])
    print("report:", s["report_path"])
