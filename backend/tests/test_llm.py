"""Provider failover and structured-output handling, against fake OpenAI-compatible clients."""
import asyncio
from types import SimpleNamespace

import httpx
import openai
import pytest

from app.llm import LLMRouter, LLMUnavailable, extract_json
from app.schemas import ClarityAssessment

VALID = '{"needs_clarification": false, "reason": "", "questions": []}'


def _status_error(cls, code):
    request = httpx.Request("POST", "https://example.test")
    return cls("boom", response=httpx.Response(code, request=request), body=None)


def _reply(text, finish="stop"):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text), finish_reason=finish)],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
    )


class FakeClient:
    """Plays back a script of responses/exceptions and records each request."""

    def __init__(self, script):
        self.script, self.requests = list(script), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.requests.append(kwargs)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def router(monkeypatch):
    for key in ("GROQ_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.setenv(key, "test-key-0123456789")
    monkeypatch.setenv("LLM_PROVIDERS", "groq,openrouter")
    monkeypatch.setenv("GROQ_MODELS", "g-big")
    monkeypatch.setenv("OPENROUTER_MODELS", "or-paid,or-free")

    def build(groq_script, openrouter_script):
        r = LLMRouter()
        r._clients = {"groq": FakeClient(groq_script), "openrouter": FakeClient(openrouter_script)}
        return r

    return build


def run(coro):
    return asyncio.run(coro)


def test_revoked_key_disables_provider_and_fails_over(router):
    r = router([_status_error(openai.AuthenticationError, 401)], [_reply(VALID)])
    result, completion = run(r.structured([{"role": "system", "content": "s"}], ClarityAssessment))
    assert completion.model_id == "openrouter:or-paid" and result.needs_clarification is False
    assert r.describe()["disabled_providers"] == ["groq"]
    # second call skips groq entirely
    r._clients["openrouter"].script.append(_reply(VALID))
    run(r.structured([{"role": "system", "content": "s"}], ClarityAssessment))
    assert len(r._clients["groq"].requests) == 1


def test_model_without_credits_is_skipped_for_good(router):
    r = router([_status_error(openai.RateLimitError, 429)],
               [_status_error(openai.APIStatusError, 402), _reply(VALID), _reply(VALID)])
    _, completion = run(r.structured([{"role": "system", "content": "s"}], ClarityAssessment))
    assert completion.model == "or-free"
    r._clients["groq"].script.append(_status_error(openai.RateLimitError, 429))
    run(r.structured([{"role": "system", "content": "s"}], ClarityAssessment))
    assert [q["model"] for q in r._clients["openrouter"].requests] == ["or-paid", "or-free", "or-free"]


def test_truncated_output_is_retried_with_a_bigger_budget(router):
    r = router([_reply('{"needs_clarification": fal', finish="length"), _reply(VALID)], [])
    result, _ = run(r.structured([{"role": "system", "content": "s"}], ClarityAssessment, max_tokens=1000))
    requests = r._clients["groq"].requests
    assert [q["max_tokens"] for q in requests] == [1000, 2000]
    assert len(requests[1]["messages"]) == 1  # a clean retry, not a "repair" conversation
    assert result.needs_clarification is False


def test_invalid_json_gets_one_repair_round(router):
    r = router([_reply('{"needs_clarification": "maybe"}'), _reply(VALID)], [])
    run(r.structured([{"role": "system", "content": "s"}], ClarityAssessment))
    repair = r._clients["groq"].requests[1]["messages"]
    assert repair[-1]["role"] == "user" and "did not validate" in repair[-1]["content"]


def test_all_candidates_failing_raises(router):
    r = router([_status_error(openai.InternalServerError, 500)],
               [_status_error(openai.APIStatusError, 402), openai.APITimeoutError(request=httpx.Request("POST", "https://x"))])
    with pytest.raises(LLMUnavailable):
        run(r.structured([{"role": "system", "content": "s"}], ClarityAssessment))


def test_schema_is_appended_to_system_prompt_and_json_mode_requested(router):
    r = router([_reply(VALID)], [])
    run(r.structured([{"role": "system", "content": "base"}, {"role": "user", "content": "q"}], ClarityAssessment))
    sent = r._clients["groq"].requests[0]
    assert sent["response_format"] == {"type": "json_object"}
    assert sent["messages"][0]["content"].startswith("base") and '"needs_clarification"' in sent["messages"][0]["content"]


def test_startup_key_check_disables_revoked_provider(router):
    r = router([], [])
    async def rejected():
        raise _status_error(openai.AuthenticationError, 401)
    async def ok():
        return SimpleNamespace(data=[])
    r._clients["groq"].models = SimpleNamespace(list=rejected)
    r._clients["openrouter"].models = SimpleNamespace(list=ok)
    run(r.verify_keys())
    assert r.describe()["providers"] == ["openrouter"] and r.configured


def test_placeholder_keys_are_ignored(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    monkeypatch.setenv("LLM_PROVIDERS", "openai")
    assert not LLMRouter().configured


@pytest.mark.parametrize("raw", [
    '<think>let me think {"no": 1}</think>{"a": 1}',
    'Here you go:\n```json\n{"a": 1}\n```',
    'prefix {"a": 1} suffix',
])
def test_extract_json(raw):
    assert extract_json(raw) == '{"a": 1}'


def test_provider_order_gemini_custom_then_rest(monkeypatch):
    for key in ("GROQ_API_KEY", "GOOGLE_API_KEY", "LLM_API_KEY"):
        monkeypatch.setenv(key, "test-key-0123456789")
    monkeypatch.setenv("LLM_BASE_URL", "https://router.example.test/v1")
    r = LLMRouter()
    assert [p.name for p in r.providers] == ["gemini", "custom", "groq"]
    gemini, custom = r.providers[0], r.providers[1]
    assert gemini.models[0].startswith("gemini-") and "preview" not in "".join(gemini.models)
    assert custom.base_url == "https://router.example.test/v1"
    assert custom.models == ["deepseek/deepseek-v4.1-flash-1017-free"]
    assert custom.fast_models == custom.models


def test_gemini_models_configurable(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-0123456789")
    monkeypatch.setenv("GEMINI_MODELS", "m-a,m-b")
    monkeypatch.setenv("GEMINI_FAST_MODELS", "m-fast")
    p = LLMRouter().providers[0]
    assert (p.name, p.models, p.fast_models) == ("gemini", ["m-a", "m-b"], ["m-fast"])


def test_custom_first_when_gemini_unconfigured(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key-0123456789")
    monkeypatch.setenv("LLM_PROVIDERS", "groq")
    monkeypatch.setenv("LLM_BASE_URL", "https://router.example.test/v1")
    monkeypatch.setenv("LLM_API_KEY", "test-key-0123456789")
    assert [p.name for p in LLMRouter().providers] == ["custom", "groq"]


def _custom_router(monkeypatch, custom_script, groq_script):
    monkeypatch.setenv("GROQ_API_KEY", "test-key-0123456789")
    monkeypatch.setenv("LLM_PROVIDERS", "groq")
    monkeypatch.setenv("GROQ_MODELS", "g-big")
    monkeypatch.setenv("LLM_BASE_URL", "https://router.example.test/v1")
    monkeypatch.setenv("LLM_API_KEY", "test-key-0123456789")
    r = LLMRouter()
    r._clients = {"custom": FakeClient(custom_script), "groq": FakeClient(groq_script)}
    return r


@pytest.mark.parametrize("content", [None, "   "])
def test_null_content_from_custom_falls_through_to_next_provider(monkeypatch, content):
    r = _custom_router(monkeypatch, [_reply(content, finish="length")], [_reply("hello")])
    completion = run(r.complete([{"role": "user", "content": "hi"}]))
    assert completion.model_id == "groq:g-big" and completion.text == "hello"
    assert len(r._clients["custom"].requests) == 1


def test_max_tokens_floor_applies_to_custom_only(monkeypatch):
    r = _custom_router(monkeypatch, [_reply(None, finish="length")], [_reply("ok")])
    run(r.complete([{"role": "user", "content": "hi"}], max_tokens=50))
    assert r._clients["custom"].requests[0]["max_tokens"] == 2048
    assert r._clients["groq"].requests[0]["max_tokens"] == 50
    # a larger request is never lowered
    r._clients["custom"].script.append(_reply("fine"))
    run(r.complete([{"role": "user", "content": "hi"}], max_tokens=6000))
    assert r._clients["custom"].requests[1]["max_tokens"] == 6000


def test_custom_provider_skipped_without_url_or_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key-0123456789")
    monkeypatch.setenv("LLM_PROVIDERS", "groq")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.setenv("LLM_API_KEY", "test-key-0123456789")
    assert [p.name for p in LLMRouter().providers] == ["groq"]
    monkeypatch.setenv("LLM_BASE_URL", "https://router.example.test/v1")
    monkeypatch.delenv("LLM_API_KEY")
    assert [p.name for p in LLMRouter().providers] == ["groq"]
