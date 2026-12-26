"""OpenAI-compatible chat client with JSON-schema output, retries and cost tracking."""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import httpx

from ru_ya.config import get_settings

log = logging.getLogger(__name__)

MIN_AFFORDABLE = 1500  # below this an answer is likely to be cut off, and is still paid for
_RETRYABLE = {408, 409, 425, 429, 500, 502, 503, 504, 524, 529}


class LLMError(RuntimeError):
    """The model could not be reached or did not return usable output."""


@dataclass
class Usage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add(self, raw: dict[str, Any]) -> None:
        with self._lock:
            self.calls += 1
            self.prompt_tokens += int(raw.get("prompt_tokens") or 0)
            self.completion_tokens += int(raw.get("completion_tokens") or 0)
            self.cost += float(raw.get("cost") or 0.0)


class LLMClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        http_referer: str = "http://localhost:3000",
        app_title: str = "Ru-ya",
        timeout: float = 120.0,
        max_retries: int = 4,
        extra: dict[str, Any] | None = None,
        fallback: LLMClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.max_retries = max_retries
        self.extra = extra or {}  # merged into every request, e.g. a provider's reasoning switch
        self.fallback = fallback  # asked when this one fails, unless the caller pinned a model
        self.openrouter = "openrouter.ai" in self.base_url
        self.usage = Usage()
        self._http = httpx.Client(
            timeout=timeout,
            limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
            headers={"Authorization": f"Bearer {api_key}"}
            | ({"HTTP-Referer": http_referer, "X-Title": app_title} if self.openrouter else {}),
        )

    def allow_free_models(self) -> None:
        """Permit providers that may keep prompts, and switch reasoning off so output is not cut short.

        For book text and invented dreams only. Never call this where a user's dream is sent.
        """
        self.extra = {"provider": {"require_parameters": True}, "reasoning": {"enabled": False}}

    @property
    def enabled(self) -> bool:
        return bool(self.api_key and self.base_url)

    def chat_json(
        self,
        *,
        system: str,
        user: str,
        schema: dict[str, Any],
        name: str,
        max_tokens: int = 4000,
        model: str | None = None,
    ) -> dict[str, Any]:
        """One structured-output call. Raises LLMError rather than returning partial data."""
        ask = {"system": system, "user": user, "schema": schema, "name": name, "max_tokens": max_tokens}
        try:
            return self._chat_json(**ask, model=model)
        except LLMError as exc:
            if self.fallback is None or model:
                raise
            log.warning("%s failed on %s, using %s: %s", name, self.model, self.fallback.model, exc)
            return self.fallback.chat_json(**ask)

    def _chat_json(
        self, *, system: str, user: str, schema: dict[str, Any], name: str, max_tokens: int, model: str | None
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model or self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": schema},
            },
        }
        if self.openrouter:
            # Dreams are private: use only providers that honour the schema and do not keep prompts.
            payload["provider"] = {"require_parameters": True, "data_collection": "deny"}
            payload["usage"] = {"include": True}
        payload |= self.extra
        last = ""
        attempts = 4 if model else self.max_retries  # no other model answers for a pinned one, so be patient
        for _ in range(attempts):
            body = self._post("/chat/completions", payload, attempts)
            choice = (body.get("choices") or [{}])[0]
            text = (choice.get("message") or {}).get("content") or ""
            if choice.get("finish_reason") == "length":
                raise LLMError(f"{name}: output truncated at {payload['max_tokens']} tokens")
            try:
                return parse_json_object(text)
            except ValueError as exc:
                last = str(exc)
        raise LLMError(f"{name}: no valid JSON after {attempts} attempts ({last})")

    def _post(self, path: str, payload: dict[str, Any], attempts: int) -> dict[str, Any]:
        if not self.enabled:
            raise LLMError("LLM API key is not configured")
        detail = ""
        for attempt in range(attempts):
            if attempt:
                time.sleep(min(2**attempt, 20))
            try:
                resp = self._http.post(self.base_url + path, json=payload)
            except httpx.HTTPError as exc:
                detail = type(exc).__name__
                continue
            if resp.status_code == 429 and re.search("per-day|PerDay", resp.text):  # OpenRouter, Google
                raise LLMError("daily request limit reached; wait for the reset, or add credit")
            # On a low balance OpenRouter also refuses calls while others are still in flight.
            if resp.status_code in _RETRYABLE or (resp.status_code == 402 and "in_flight" in resp.text):
                detail = f"HTTP {resp.status_code}"
                continue
            # OpenRouter reserves max_tokens up front. Few answers need that many, so ask for what the balance covers.
            affordable = re.search(r"can only afford (\d+)", resp.text) if resp.status_code == 402 else None
            if affordable and MIN_AFFORDABLE <= int(affordable[1]) < payload["max_tokens"]:
                payload["max_tokens"] = int(affordable[1])
                detail = "HTTP 402"
                continue
            if resp.status_code >= 400:
                raise LLMError(f"LLM HTTP {resp.status_code}: {resp.text[:300]}")
            try:
                body = resp.json()
            except ValueError:
                detail = "non-JSON response"
                continue
            if body.get("error"):  # OpenRouter reports some upstream failures with HTTP 200
                detail = str(body["error"])[:300]
                continue
            self.usage.add(body.get("usage") or {})
            return body
        raise LLMError(f"LLM unreachable after {attempts} attempts: {detail}")


def parse_json_object(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise ValueError("no JSON object in output") from None
        data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")  # noqa: TRY004 - callers retry on ValueError
    return data


@lru_cache
def get_llm_client() -> LLMClient:
    s = get_settings()
    fallback = None
    if s.ruya_fallback_api_key:
        # Several models, comma separated, are tried in order: Google's free allowance is counted per model.
        for model in reversed([m.strip() for m in s.ruya_fallback_model.split(",") if m.strip()]):
            fallback = LLMClient(
                base_url=s.ruya_fallback_base_url, api_key=s.ruya_fallback_api_key, model=model,
                max_retries=2 if fallback else 4, fallback=fallback,
            )
    return LLMClient(
        base_url=s.ruya_llm_base_url,
        api_key=s.ruya_llm_api_key,
        model=s.ruya_llm_model,
        http_referer=s.ruya_llm_http_referer,
        app_title=s.ruya_llm_app_title,
        max_retries=2 if fallback else 4,  # do not keep the dreamer waiting when there is another model
        fallback=fallback,
    )
