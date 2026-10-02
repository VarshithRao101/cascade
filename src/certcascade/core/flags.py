"""Ablation flags (docs/05). Unknown flags default to True so features are on unless ablated."""

from __future__ import annotations

from collections.abc import Mapping


class Flags:
    def __init__(self, values: Mapping[str, bool] | None = None) -> None:
        self._v = dict(values or {})

    def on(self, name: str) -> bool:
        return self._v.get(name, True)

    def snapshot(self) -> dict[str, bool]:
        return dict(sorted(self._v.items()))
