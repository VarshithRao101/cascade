"""Query features: sentence embedding + a few cheap handcrafted signals (docs/03, docs/07).

The embedding model is loaded lazily, once per process. Embeddings are cached by text hash
on disk so training and evaluation never embed the same text twice.
"""

from __future__ import annotations

import math
import re
import threading
from pathlib import Path

import numpy as np

from certcascade.core.ids import sha

EMBED_MODEL = "BAAI/bge-small-en-v1.5"  # MIT license (HF card, checked 2026-10-02)
_model = None
_lock = threading.Lock()


def _embedder():
    global _model
    with _lock:
        if _model is None:
            from sentence_transformers import SentenceTransformer

            try:  # cached copy first: avoids slow Hub round-trips on every start
                _model = SentenceTransformer(EMBED_MODEL, device="cpu", local_files_only=True)
            except Exception:
                _model = SentenceTransformer(EMBED_MODEL, device="cpu")
        return _model


def handcrafted(text: str) -> np.ndarray:
    return np.array([
        math.log1p(len(text)) / 8.0,
        min(1.0, sum(c.isdigit() for c in text) / 40.0),
        float("```" in text or bool(re.search(r"\bdef |\bclass |\breturn\b", text))),
        min(1.0, text.count("\n") / 30.0),
        float("$" in text or "\\frac" in text or "^" in text),
        float(bool(re.search(r"\n[A-J]\. ", text))),
    ], dtype=np.float32)


class Featurizer:
    def __init__(self, cache_path: str | Path | None = None) -> None:
        self.cache_path = Path(cache_path) if cache_path else None
        self._cache: dict[str, np.ndarray] = {}
        if self.cache_path and self.cache_path.exists():
            data = np.load(self.cache_path)
            self._cache = {k: data[k] for k in data.files}

    def embed(self, texts: list[str]) -> np.ndarray:
        keys = [sha(t, 24) for t in texts]
        todo = [(k, t) for k, t in zip(keys, texts, strict=True) if k not in self._cache]
        if todo:
            vecs = _embedder().encode([t for _, t in todo], batch_size=32,
                                      normalize_embeddings=True, show_progress_bar=False)
            for (k, _), v in zip(todo, vecs, strict=True):
                self._cache[k] = np.asarray(v, dtype=np.float32)
            self._dirty = True
        return np.stack([self._cache[k] for k in keys])

    def save(self) -> None:
        """Persist the embedding cache (batch jobs call this once; serving never does)."""
        if self.cache_path and getattr(self, "_dirty", False):
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(self.cache_path, **self._cache)
            self._dirty = False

    def transform(self, texts: list[str]) -> np.ndarray:
        emb = self.embed(texts)
        hand = np.stack([handcrafted(t) for t in texts])
        return np.hstack([emb, hand])
