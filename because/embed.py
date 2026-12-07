"""Offline, deterministic text embeddings: no API key, no model download.

Signed feature hashing over normalised word unigrams, bigrams and character
trigrams, with stop-word removal, light stemming and a small software
vocabulary of synonyms. Crude next to a neural model, but it ships in the repo,
runs anywhere, and never sends your decisions to a third party.

To use a real model, set BECAUSE_EMBEDDER=fastembed (pip install fastembed);
vectors are derived at query time, so switching needs no migration.
"""
from __future__ import annotations

import hashlib
import math
import os
import re

DIM = 384
_TOKEN = re.compile(r"[a-z0-9]+")

_STOP = set("""a an the and or but of to in on at for from by with without into onto over under
is are was were be been being it its this that these those we our us you your they them their
i me my do does did done use using used should would could can will just than then so such as
not no nor very also all any each every some via per vs before after while when where which
who what how why add adding make making new""".split())

_SYN = {
    "one": "1", "two": "2", "three": "3", "sec": "second", "secs": "second", "s": "second",
    "ms": "millisecond", "bldc": "brushless", "db": "database", "postgresql": "postgres",
    "mongo": "mongodb", "sync": "synchronous", "synchronously": "synchronous",
    "async": "asynchronous", "asynchronously": "asynchronous", "retrying": "retry",
    "retries": "retry", "retried": "retry", "immediate": "immediately", "inmemory": "memory",
    "cache": "cache", "caching": "cache", "cached": "cache", "print": "print",
    "logging": "log", "logger": "log", "logs": "log", "auth": "authentication",
    "authn": "authentication", "k8s": "kubernetes", "env": "environment", "config": "configuration",
    "deps": "dependency", "dependencies": "dependency", "req": "request", "resp": "response",
}


def _stem(w: str) -> str:
    for suf in ("ations", "ation", "ingly", "ing", "edly", "ed", "ies", "es", "ly", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def _tokens(text: str) -> list[str]:
    text = re.sub(r"(\d+)\s*(s|sec|secs|ms)\b", r"\1 \2", text.lower())
    out = []
    for w in _TOKEN.findall(text):
        w = _SYN.get(w, w)
        if w in _STOP:
            continue
        out.append(_stem(w))
    return out


def _features(text: str):
    words = _tokens(text)
    for w in words:
        yield "w:" + w, 1.0
    for a, b in zip(words, words[1:]):
        yield "b:" + a + "_" + b, 0.6
    for w in words:
        padded = f"#{w}#"
        for i in range(len(padded) - 2):
            yield "c:" + padded[i : i + 3], 0.15


def _hash_embed(text: str) -> list[float]:
    vec = [0.0] * DIM
    for feat, weight in _features(text):
        h = int.from_bytes(hashlib.md5(feat.encode()).digest()[:8], "little")
        vec[h % DIM] += (1.0 if (h >> 63) & 1 else -1.0) * weight
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


_model = None


_CACHE: dict = {}


def embed(text: str) -> list[float]:
    """Cached: the same decision text is embedded once per process (MCP servers live long)."""
    key = (os.environ.get("BECAUSE_EMBEDDER", ""), text)
    v = _CACHE.get(key)
    if v is None:
        if len(_CACHE) > 50000:
            _CACHE.clear()
        v = _CACHE[key] = _embed(text)
    return v


def _embed(text: str) -> list[float]:
    global _model, DIM
    if os.environ.get("BECAUSE_EMBEDDER") == "fastembed":
        try:
            if _model is None:
                from fastembed import TextEmbedding  # optional dependency
                _model = TextEmbedding("BAAI/bge-small-en-v1.5")
            v = list(next(iter(_model.embed([text]))))
            DIM = len(v)
            return [float(x) for x in v]
        except ImportError:
            pass
    return _hash_embed(text)
