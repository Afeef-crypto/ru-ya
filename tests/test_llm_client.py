import json

import httpx
import pytest

from ru_ya.llm.client import LLMClient, LLMError

ASK = {"system": "s", "user": "u", "schema": {"type": "object"}, "name": "n"}


def client(url: str, status: int, text: str = "", **kw) -> tuple[LLMClient, list[dict]]:
    sent: list[dict] = []

    def handle(request: httpx.Request) -> httpx.Response:
        sent.append({"body": json.loads(request.content), "headers": request.headers})
        ok = {"choices": [{"message": {"content": json.dumps({"from": url})}}]}
        return httpx.Response(status, json=ok) if status == 200 else httpx.Response(status, text=text)

    c = LLMClient(base_url=url, api_key="k", model="m", **kw)
    c._http = httpx.Client(transport=httpx.MockTransport(handle), headers=c._http.headers)
    return c, sent


def test_the_fallback_answers_only_when_the_main_model_fails():
    gemini, asked = client("https://google.example/v1", 200)
    main, _ = client("https://openrouter.ai/api/v1", 200, fallback=gemini)
    assert main.chat_json(**ASK) == {"from": "https://openrouter.ai/api/v1"} and not asked
    main, _ = client("https://openrouter.ai/api/v1", 402, "no credit", fallback=gemini)
    assert main.chat_json(**ASK) == {"from": "https://google.example/v1"}


def test_a_pinned_model_is_never_swapped_for_another():
    gemini, asked = client("https://google.example/v1", 200)
    main, _ = client("https://openrouter.ai/api/v1", 402, "no credit", fallback=gemini)
    with pytest.raises(LLMError):
        main.chat_json(**ASK, model="extractor")
    assert not asked


def test_openrouter_only_settings_stay_with_openrouter():
    main, a = client("https://openrouter.ai/api/v1", 200)
    other, b = client("https://google.example/v1", 200)
    main.chat_json(**ASK)
    other.chat_json(**ASK)
    assert a[0]["body"]["provider"]["data_collection"] == "deny"
    assert "provider" not in b[0]["body"] and "x-title" not in b[0]["headers"]


def test_a_daily_limit_is_not_retried():
    c, sent = client("https://google.example/v1", 429, "GenerateRequestsPerDayPerProjectPerModel-FreeTier")
    with pytest.raises(LLMError, match="daily"):
        c.chat_json(**ASK)
    assert len(sent) == 1
