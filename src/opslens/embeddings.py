"""Embedding backends and an incremental on-disk cache.

Backends (pick with env OPSLENS_EMBEDDER=fastembed|ollama|hashing):
  fastembed  BAAI/bge-small-en-v1.5 via ONNX (default; needs the `ml` extra, no torch)
  ollama     nomic-embed-text over HTTP at localhost:11434 (stdlib only, optional)
  hashing    deterministic char n-gram hashing, dependency-free (offline tests)

All backends return L2-normalised vectors, so cosine similarity is a dot product.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import urllib.request
from pathlib import Path
from typing import Protocol


class Embedder(Protocol):
    name: str  # identifies the model; part of the cache key

    def embed(self, texts: list[str]) -> list[list[float]]: ...


def _normalize(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n else v


class HashingEmbedder:
    """Char n-gram (3-5) feature hashing with sign trick. Deterministic, no dependencies."""

    def __init__(self, dim: int = 512) -> None:
        self.dim = dim
        self.name = f"hashing-{dim}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vec = [0.0] * self.dim
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                w = f" {word} "
                for n in (3, 4, 5):
                    for i in range(max(len(w) - n + 1, 0)):
                        h = int.from_bytes(
                            hashlib.blake2b(w[i : i + n].encode(), digest_size=8).digest(), "big")
                        vec[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
            out.append(_normalize(vec))
        return out


class FastEmbedEmbedder:
    """fastembed ONNX model, lazily loaded so importing opslens stays light."""

    def __init__(self, model: str = "BAAI/bge-small-en-v1.5") -> None:
        self.name = model
        self._model = None

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self._model is None:
            from fastembed import TextEmbedding  # lazy: heavy optional dependency

            self._model = TextEmbedding(model_name=self.name)
        return [_normalize([float(x) for x in v]) for v in self._model.embed(texts)]


class OllamaEmbedder:
    def __init__(self, model: str = "nomic-embed-text",
                 url: str = "http://localhost:11434/api/embed") -> None:
        self.name = f"ollama:{model}"
        self._model, self._url = model, url

    def embed(self, texts: list[str]) -> list[list[float]]:
        body = json.dumps({"model": self._model, "input": texts}).encode()
        req = urllib.request.Request(self._url, body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.load(resp)
        return [_normalize(v) for v in data["embeddings"]]


def make_embedder(kind: str | None = None) -> Embedder:
    kind = (kind or os.environ.get("OPSLENS_EMBEDDER", "fastembed")).lower()
    if kind == "hashing":
        return HashingEmbedder()
    if kind == "ollama":
        return OllamaEmbedder()
    if kind == "fastembed":
        return FastEmbedEmbedder()
    raise ValueError(f"unknown OPSLENS_EMBEDDER: {kind!r}")


class EmbeddingCache:
    """Cache of chunk vectors keyed by (model, sha256(text)); one JSON file per model."""

    def __init__(self, embedder: Embedder, cache_dir: Path | None = None) -> None:
        self.embedder = embedder
        root = cache_dir or Path(os.environ.get("OPSLENS_CACHE_DIR", ".opslens_cache"))
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", embedder.name)
        self.path = root / f"{safe}.json"
        self.hits = 0
        self.misses = 0

    def _load(self) -> dict[str, list[float]]:
        try:
            return json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}

    def embed(self, texts: list[str]) -> list[list[float]]:
        store = self._load()
        keys = [hashlib.sha256(t.encode()).hexdigest() for t in texts]
        missing = list(dict.fromkeys(k for k in keys if k not in store))
        self.hits += sum(1 for k in keys if k in store)
        if missing:
            by_key = dict(zip(keys, texts, strict=True))
            vecs = self.embedder.embed([by_key[k] for k in missing])
            store.update(zip(missing, vecs, strict=True))
            self.misses += len(missing)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(store))
            tmp.replace(self.path)
        return [store[k] for k in keys]
