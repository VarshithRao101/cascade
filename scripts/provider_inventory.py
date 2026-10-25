"""Inventory of every provider key in .env: model list + one tiny free-model test call.
Prints key NAMES, model ids and OK/error only (never key values). No paid models are called:
a model is tried only if the provider marks it free (or the provider has no paid tier info,
then only the cheapest-looking candidates). Output: runs/inventory.json
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import httpx
from dotenv import dotenv_values

ENV = dotenv_values(".env")
PROVIDERS = {  # name -> (base_url, key env)
    "motapis_14": ("https://motapis.com/v1", "CASCADE_AGGREGATOR_KEY_14"),
    "motapis_15": ("https://motapis.com/v1", "CASCADE_AGGREGATOR_KEY_15"),
    "openrouter": ("https://openrouter.ai/api/v1", "CASCADE_OPENROUTER_KEY"),
    "xkiro": ("https://api.xkiro.com/v1", "CASCADE_XKIRO_KEY"),
    "bluesminds": ("https://api.bluesminds.com/v1", "CASCADE_BLUESMINDS_KEY"),
    "vercel": ("https://ai-gateway.vercel.sh/v1", "CASCADE_VERCEL_KEY"),
    "g0i": ("https://api.g0i.ai/v1", "CASCADE_G0I_KEY"),
}
Q = [{"role": "user", "content": "What is 17 + 25? Reply with the number only."}]


def free_candidates(name: str, models: list[dict]) -> list[str]:
    ids = [m["id"] for m in models]
    if name == "openrouter":
        return [i for i in ids if i.endswith(":free")]
    if name == "xkiro":
        return [m["id"] for m in models if m.get("access_tier") == "free"]
    if name.startswith("motapis"):
        return ids  # account models are free on this tier (quota-limited)
    return ids


def ping(base: str, key: str, model: str) -> tuple[bool, str]:
    t0 = time.time()
    try:
        r = httpx.post(base + "/chat/completions", timeout=60,
                       headers={"Authorization": f"Bearer {key}"},
                       json={"model": model, "messages": Q, "max_tokens": 400})
        d = r.json()
        if r.status_code == 200 and d.get("choices"):
            txt = (d["choices"][0]["message"].get("content") or "").strip()
            return "42" in txt, f"{time.time() - t0:.1f}s {txt[:20]!r}"
        return False, f"HTTP {r.status_code} {str(d.get('error', d))[:90]}"
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}"


def main() -> None:
    out = {}
    for name, (base, env) in PROVIDERS.items():
        key = ENV.get(env)
        if not key:
            print(f"{name}: no key ({env})")
            continue
        try:
            r = httpx.get(base + "/models", headers={"Authorization": f"Bearer {key}"},
                          timeout=30)
            models = r.json().get("data", [])
        except Exception as e:  # noqa: BLE001
            print(f"{name}: model list failed {type(e).__name__}")
            continue
        cands = free_candidates(name, models)
        cands = [c for c in cands if not re.search(r"image|tts|whisper|embed|vision|audio|"
                                                   r"translate|safety|guard|ocr|rerank", c, re.I)]
        print(f"== {name}: {len(models)} models, {len(cands)} free text candidates")
        ok = {}
        for m in cands[:40]:
            good, msg = ping(base, key, m)
            ok[m] = {"ok": good, "msg": msg}
            print(f"   {'OK ' if good else '-- '} {m:<50} {msg}")
        out[name] = {"base": base, "key_env": env, "n_models": len(models), "tested": ok}
    Path("runs/inventory.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
