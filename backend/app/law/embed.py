"""Embedders: an offline hashing stand-in (the default), bge-m3 through OpenRouter, and bge-m3 run locally (dense and sparse).

The stand-in matches words and word pieces, not meaning. Retrieval numbers measured with it are NOT bge-m3 numbers and the eval report says so.
"""
import math
import os
import re
import zlib
from dataclasses import dataclass

import httpx

TRANSPORT = None  # tests put an httpx.MockTransport here


@dataclass
class Vec:
    dense: list[float]
    sparse: dict[int, float]


class EmbedderUnavailable(Exception):
    pass


def normalise(text: str) -> str:
    """Writes a section number with or without spaces and brackets the same way, so exact section numbers match."""
    return re.sub(r"(?<!\d)(\d+[a-z]*)\s*\(\s*(\w+)\s*\)", r"\1_\2 \1", text.lower())


def tokens(text: str) -> list[str]:
    return re.findall(r"\w+", normalise(text))


class Hashing:
    name, dim, standin = "hashing-256-standin", 256, True
    SPARSE_SPACE = 1 << 22

    def _dense(self, toks: list[str]) -> list[float]:
        v = [0.0] * self.dim
        for t in toks:
            w = f"<{t}>"
            for n in (3, 4, 5):
                for i in range(max(len(w) - n + 1, 1)):
                    g = w[i:i + n]
                    h = zlib.crc32(g.encode())
                    v[h % self.dim] += 1.0 if zlib.crc32(g.encode() + b"#") & 1 else -1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]

    def _sparse(self, toks: list[str], query: bool) -> dict[int, float]:
        tf: dict[int, int] = {}
        for t in toks:
            i = zlib.crc32(t.encode()) % self.SPARSE_SPACE
            tf[i] = tf.get(i, 0) + 1
        return {i: (1.0 if query else 1.0 + math.log(c)) for i, c in tf.items()}

    def embed(self, texts: list[str], query: bool = False) -> list[Vec]:
        return [Vec(self._dense(t := tokens(x)), self._sparse(t, query)) for x in texts]


class BgeM3:
    name, dim, standin = "bge-m3", 1024, False

    def __init__(self):
        try:
            from FlagEmbedding import BGEM3FlagModel  # not installed by default: it needs torch and a 2 GB model download
        except ImportError as e:
            raise EmbedderUnavailable("bge-m3 needs the FlagEmbedding package and its model files; install them or set EMBEDDER=hashing for the offline stand-in") from e
        self.model = BGEM3FlagModel("BAAI/bge-m3", use_fp16=False)

    def embed(self, texts: list[str], query: bool = False) -> list[Vec]:
        out = self.model.encode(texts, return_dense=True, return_sparse=True, return_colbert_vecs=False)
        return [Vec([float(x) for x in d], {int(k): float(v) for k, v in s.items()}) for d, s in zip(out["dense_vecs"], out["lexical_weights"])]


class OpenRouterBgeM3:
    """bge-m3 over the network. OpenRouter returns only the dense half, so keywords are matched the way the stand-in does it."""
    name, dim, standin = "bge-m3-openrouter", 1024, False
    BATCH = 64

    def __init__(self):
        self.key = os.environ.get("EMBEDDER_KEY")
        if not self.key:
            raise EmbedderUnavailable("EMBEDDER=bge-m3-openrouter needs EMBEDDER_KEY, an OpenRouter key")
        self.words = Hashing()

    def _dense(self, c: httpx.Client, texts: list[str]) -> list[list[float]]:
        # zdr: only providers that keep nothing; company policy text goes through here
        body = {"model": "baai/bge-m3", "input": texts, "encoding_format": "float", "provider": {"data_collection": "deny", "zdr": True}}
        try:
            r = c.post("https://openrouter.ai/api/v1/embeddings", headers={"authorization": f"Bearer {self.key}"}, json=body)
        except httpx.HTTPError as e:
            raise EmbedderUnavailable(f"The embedding service could not be reached ({type(e).__name__}). Try again.") from None
        if r.status_code != 200:
            raise EmbedderUnavailable(f"The embedding service answered {r.status_code}. " + ("Check EMBEDDER_KEY and its credit." if r.status_code in (401, 402, 403) else "Try again in a minute."))
        try:
            vecs = [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]
            ok = len(vecs) == len(texts) and all(len(v) == self.dim for v in vecs)
        except (ValueError, KeyError, TypeError):
            ok = False
        if not ok:
            raise EmbedderUnavailable("The embedding service's answer did not have the expected shape")
        return vecs

    def embed(self, texts: list[str], query: bool = False) -> list[Vec]:
        with httpx.Client(transport=TRANSPORT, timeout=30) as c:
            dense = [v for i in range(0, len(texts), self.BATCH) for v in self._dense(c, texts[i:i + self.BATCH])]
        return [Vec(d, self.words._sparse(tokens(t), query)) for d, t in zip(dense, texts)]


EMBEDDERS = {"hashing": Hashing, "bge-m3": BgeM3, "bge-m3-openrouter": OpenRouterBgeM3}
_cache: dict = {}


def get_embedder():
    which = os.environ.get("EMBEDDER") or "hashing"
    if which not in EMBEDDERS:
        raise EmbedderUnavailable(f"EMBEDDER must be one of: {', '.join(EMBEDDERS)}")
    if which not in _cache:
        _cache[which] = EMBEDDERS[which]()
    return _cache[which]
