"""Trace events for the UI Route Rail and for debugging (docs/09 §8)."""

from __future__ import annotations

import threading
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from certcascade.core.ids import now_iso
from certcascade.core.types import TraceEvent


class TraceCollector:
    """Keeps events per query in memory and fans them out to subscribers (e.g. SSE)."""

    def __init__(self, max_queries: int = 1000) -> None:
        self._events: dict[str, list[TraceEvent]] = defaultdict(list)
        self._order: list[str] = []
        self._subs: list[Callable[[TraceEvent], None]] = []
        self._lock = threading.Lock()
        self.max_queries = max_queries

    def emit(self, event: TraceEvent) -> None:
        with self._lock:
            if event.query_id not in self._events:
                self._order.append(event.query_id)
                if len(self._order) > self.max_queries:
                    self._events.pop(self._order.pop(0), None)
            self._events[event.query_id].append(event)
            subs = list(self._subs)
        for s in subs:
            s(event)

    def event(self, query_id: str, type_: str, stage: str | None = None, **data: Any) -> None:
        self.emit(TraceEvent(type=type_, ts=now_iso(), query_id=query_id, stage=stage, data=data))

    def events(self, query_id: str) -> list[TraceEvent]:
        with self._lock:
            return list(self._events.get(query_id, []))

    def subscribe(self, fn: Callable[[TraceEvent], None]) -> Callable[[], None]:
        with self._lock:
            self._subs.append(fn)

        def unsubscribe() -> None:
            with self._lock:
                if fn in self._subs:
                    self._subs.remove(fn)

        return unsubscribe
