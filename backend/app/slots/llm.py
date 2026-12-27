"""Tenant model slots: one call path for Anthropic, OpenAI, OpenRouter and OpenAI-compatible endpoints.

Messages are neutral: content is a string or a list of {"type": "text", "text"} and {"type": "image", "media_type", "data"} parts.
"""
import base64
import hashlib
import json
import os
import re
import struct
import time
import zlib

import httpx
from cryptography.fernet import Fernet

from ..auth import SECRET
from ..db import connect
from . import guard

PROVIDERS = ("anthropic", "openai", "openrouter", "compatible")
DEFAULT_BASE = {"anthropic": "https://api.anthropic.com", "openai": "https://api.openai.com/v1", "openrouter": "https://openrouter.ai/api/v1"}
SLOTS = ("strong", "small", "vision")
TRANSPORT = None  # tests put an httpx.MockTransport here


class SlotUnavailable(Exception):
    pass


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"model-slot-keys:" + SECRET).digest()))


def encrypt(key: str) -> str:
    return _fernet().encrypt(key.encode()).decode()


def decrypt(cipher: str) -> str:
    return _fernet().decrypt(cipher.encode()).decode()


def scrub(text: str, key: str) -> str:
    return text.replace(key, "[key]") if key else text


def base_for(provider: str, base_url: str | None) -> str:
    return (base_url or DEFAULT_BASE[provider]).rstrip("/")


def _parts(content):
    return [{"type": "text", "text": content}] if isinstance(content, str) else content


def call(provider: str, base_url: str | None, model: str, key: str, messages: list, max_tokens: int = 512) -> tuple[str, str, int | None, int | None]:
    """One model call. Returns (text, model version as the provider reports it, input tokens, output tokens). Raises RuntimeError with the key scrubbed out."""
    base = base_for(provider, base_url)
    guard.check_url(base)
    if provider == "anthropic":
        url, headers = f"{base}/v1/messages", {"x-api-key": key, "anthropic-version": "2023-06-01"}
        msgs = [{"role": m["role"], "content": [{"type": "text", "text": p["text"]} if p["type"] == "text" else
                {"type": "image", "source": {"type": "base64", "media_type": p["media_type"], "data": p["data"]}} for p in _parts(m["content"])]} for m in messages]
        body = {"model": model, "max_tokens": max_tokens, "messages": msgs}
    else:
        url, headers = f"{base}/chat/completions", {"authorization": f"Bearer {key}"}
        msgs = [{"role": m["role"], "content": [{"type": "text", "text": p["text"]} if p["type"] == "text" else
                {"type": "image_url", "image_url": {"url": f"data:{p['media_type']};base64,{p['data']}"}} for p in _parts(m["content"])]} for m in messages]
        body = {"model": model, "max_tokens": max_tokens, "messages": msgs}
    try:
        with httpx.Client(transport=TRANSPORT, follow_redirects=False, timeout=30) as c:
            r = c.post(url, headers=headers, json=body)
    except httpx.HTTPError as e:
        raise RuntimeError(scrub(f"Request failed: {type(e).__name__}", key)) from None
    if r.status_code != 200:
        raise RuntimeError(scrub(f"Provider answered {r.status_code}: {r.text[:200]}", key))
    try:
        data = r.json()
        text = data["content"][0]["text"] if provider == "anthropic" else data["choices"][0]["message"]["content"]
        u = data.get("usage") or {}
        return text, data.get("model") or model, u.get("input_tokens", u.get("prompt_tokens")), u.get("output_tokens", u.get("completion_tokens"))
    except (ValueError, KeyError, IndexError, TypeError):
        raise RuntimeError("The provider's answer did not have the expected shape") from None


def _png_red() -> str:
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * 16 for _ in range(16))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return base64.b64encode(png).decode()


def _json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0)) if m else {}


def _log(conn, tenant_id, slot, provider, model, version, purpose, ok, ms, error=None, tin=None, tout=None):
    conn.execute("insert into slot_call (tenant_id, slot, provider, model, model_version, purpose, ok, latency_ms, error, tokens_in, tokens_out) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                 (tenant_id, slot, provider, model, version, purpose, ok, ms, error, tin, tout))


def capability_check(conn, tenant_id: int, slot: str, provider: str, base_url: str | None, model: str, key: str) -> tuple[bool, str]:
    """Calls the model once: structured output for strong and small, a picture to describe for vision."""
    if slot == "vision":
        messages = [{"role": "user", "content": [{"type": "text", "text": 'What single colour fills this image? Reply with only JSON like {"colour": "blue"}.'},
                                                  {"type": "image", "media_type": "image/png", "data": _png_red()}]}]
        passed = lambda d: "red" in str(d.get("colour", "")).lower()
        what = "image input"
    else:
        messages = [{"role": "user", "content": 'Reply with only this JSON and nothing else: {"ok": true, "n": 7}'}]
        passed = lambda d: d.get("ok") is True and d.get("n") == 7
        what = "structured output"
    t = time.perf_counter()
    try:
        text, version, tin, tout = call(provider, base_url, model, key, messages)
        ok = passed(_json(text))
        detail = f"{what} works" if ok else f"The model answered, but not with usable {what}"
        error = None if ok else detail
    except (RuntimeError, guard.Refused, ValueError) as e:
        text, version, ok, error, tin, tout = "", model, False, scrub(str(e), key), None, None
        detail = f"Check failed: {error}"
    _log(conn, tenant_id, slot, provider, model, version, "capability_check", ok, round((time.perf_counter() - t) * 1000), error, tin, tout)
    return ok, detail


def app_slot(slot: str) -> dict | None:
    """The key the app's owner provides for every company that has set up nothing itself. Used through an OpenAI-compatible address."""
    env = os.environ.get
    model = env("APP_AI_MODEL_STRONG") if slot == "strong" else env("APP_AI_MODEL")
    if not env("APP_AI_KEY") or not model:
        return None
    return {"provider": "compatible", "base_url": env("APP_AI_BASE_URL") or "https://generativelanguage.googleapis.com/v1beta/openai", "model": model, "key": env("APP_AI_KEY")}


def _reserve(tenant_id: int, slot: str, provider: str, model: str, purpose: str, limit: int | None, shared: bool) -> int:
    """Counts and records a call before it is made, and commits at once: calls running side by side cannot all pass the limit,
    and a request that fails afterwards cannot erase what was spent."""
    with connect() as c:
        c.execute("select pg_advisory_xact_lock(hashtext('slot_call'))")  # held only for this count and insert
        today = "select count(*)::int as n from slot_call where created_at >= date_trunc('day', now()) and "
        if limit is not None and c.execute(today + "tenant_id = %s", (tenant_id,)).fetchone()["n"] >= limit:
            raise SlotUnavailable("The daily limit on model calls for this company has been reached")
        if shared and c.execute(today + "shared").fetchone()["n"] >= int(os.environ.get("APP_AI_DAILY_CALLS_TOTAL") or 500):
            raise SlotUnavailable("Today's limit on model calls for this service has been reached")
        return c.execute("insert into slot_call (tenant_id, slot, provider, model, model_version, purpose, ok, latency_ms, error, shared) values (%s,%s,%s,%s,%s,%s,false,0,'did not finish',%s) returning id",
                         (tenant_id, slot, provider, model, model, purpose, shared)).fetchone()["id"]


def _finish(call_id: int, version: str, ok: bool, ms: int, error=None, tin=None, tout=None):
    with connect() as c:
        c.execute("update slot_call set model_version = %s, ok = %s, latency_ms = %s, error = %s, tokens_in = %s, tokens_out = %s where id = %s", (version, ok, ms, error, tin, tout, call_id))


def ready(conn, tenant_id: int, slot: str) -> bool:
    row = conn.execute("select enabled from model_slot where tenant_id = %s and slot = %s", (tenant_id, slot)).fetchone()
    return row["enabled"] if row else app_slot(slot) is not None


def complete(conn, tenant_id: int, slot: str, messages: list, purpose: str, max_tokens: int = 512) -> dict:
    """Runs an enabled slot. Every result carries the slot and the model version the provider reported, and is logged."""
    row = conn.execute("select provider, base_url, model, key_cipher, enabled from model_slot where tenant_id = %s and slot = %s", (tenant_id, slot)).fetchone()
    shared = app_slot(slot) if not row else None  # a company that set up a slot and turned it off has said no
    if not shared and (not row or not row["enabled"]):
        raise SlotUnavailable(f"The {slot} model slot is not enabled for this tenant")
    row = shared or row
    cap = conn.execute("select daily_slot_calls as c from ops_setting where tenant_id = %s", (tenant_id,)).fetchone()
    limit = cap["c"] if cap else None
    if shared:  # somebody else pays for these calls, so there is always a limit and a company cannot raise it
        most = int(os.environ.get("APP_AI_DAILY_CALLS") or 50)
        limit = most if limit is None else min(limit, most)
    call_id = _reserve(tenant_id, slot, row["provider"], row["model"], purpose, limit, bool(shared))
    key = row["key"] if shared else decrypt(row["key_cipher"])
    t = time.perf_counter()
    try:
        text, version, tin, tout = call(row["provider"], row["base_url"], row["model"], key, messages, max_tokens)
    except (RuntimeError, guard.Refused) as e:
        _finish(call_id, row["model"], False, round((time.perf_counter() - t) * 1000), scrub(str(e), key))
        raise
    _finish(call_id, version, True, round((time.perf_counter() - t) * 1000), None, tin, tout)
    return {"text": text, "slot": slot, "provider": row["provider"], "model": row["model"], "model_version": version, "tokens_in": tin, "tokens_out": tout}
