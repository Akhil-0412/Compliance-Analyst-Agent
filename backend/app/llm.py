"""
Provider-agnostic LLM access with failover and schema-validated JSON output.

Groq, OpenRouter, OpenAI and Gemini all expose OpenAI-compatible endpoints, so one
client covers them. Every provider with a key is tried in priority order:

  * 401/403 on a provider -> provider disabled for the process (bad/revoked key)
  * 402/404 on a model    -> model disabled (no credits / model retired)
  * 429/5xx/timeouts      -> move on to the next candidate for this call
  * invalid JSON/schema   -> one repair round-trip on the same model, then move on

Model lists are configurable, e.g. GROQ_MODELS="llama-3.3-70b-versatile,openai/gpt-oss-120b".
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass, field, replace
from typing import Literal, TypeVar

import openai
from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError

from app import observability
from app.config import env_list, secret

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)
Tier = Literal["primary", "fast"]


@dataclass
class Provider:
    name: str
    base_url: str | None
    key_env: str
    models: list[str]
    fast_models: list[str]
    headers: dict[str, str] = field(default_factory=dict)


PROVIDERS: list[Provider] = [
    # Generic OpenAI-compatible token router; enabled only when LLM_BASE_URL and LLM_API_KEY are set.
    Provider("custom", None, "LLM_API_KEY", ["deepseek/deepseek-v4.1-flash-1017-free"], []),
    Provider("groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY",
             ["llama-3.3-70b-versatile", "openai/gpt-oss-120b"], ["llama-3.1-8b-instant"]),
    Provider("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY",
             ["meta-llama/llama-3.3-70b-instruct", "openai/gpt-oss-120b", "nvidia/nemotron-3-super-120b-a12b:free"],
             ["meta-llama/llama-3.1-8b-instruct", "nvidia/nemotron-3-super-120b-a12b:free"],
             headers={"HTTP-Referer": "https://github.com/Akhil-0412/Compliance-Analyst-Agent", "X-Title": "Compliance Analyst"}),
    Provider("openai", None, "OPENAI_API_KEY", ["gpt-4.1-mini"], ["gpt-4.1-nano"]),
    Provider("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "GOOGLE_API_KEY",
             ["gemini-3.8-flash", "gemini-3.6-flash"], ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]),
]


CUSTOM_MIN_TOKENS = 2048


class LLMUnavailable(RuntimeError):
    """Every configured provider/model failed for this call."""


@dataclass
class Completion:
    text: str
    provider: str
    model: str
    usage: dict | None = None
    truncated: bool = False

    @property
    def model_id(self) -> str:
        return f"{self.provider}:{self.model}"


_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def extract_json(text: str) -> str:
    """Strips reasoning tags and code fences, returning the outermost JSON object."""
    text = _THINK.sub("", text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        return fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text


def _compact_schema(model: type[BaseModel]) -> str:
    schema = model.model_json_schema()

    def strip(node):
        if isinstance(node, dict):
            return {k: strip(v) for k, v in node.items() if k != "title"}
        if isinstance(node, list):
            return [strip(v) for v in node]
        return node

    return json.dumps(strip(schema), separators=(",", ":"))


class LLMRouter:
    def __init__(self, providers: list[Provider] | None = None):
        order = env_list("LLM_PROVIDERS", [p.name for p in PROVIDERS])
        # Priority: gemini, then custom router, then the rest in listed order. custom is always eligible;
        # gemini only if LLM_PROVIDERS (when set) includes it. Unconfigured providers are skipped below.
        head = [n for n in ("gemini", "custom") if n == "custom" or n in order]
        order = head + [n for n in order if n not in head]
        by_name = {p.name: p for p in providers or PROVIDERS}
        self.providers: list[Provider] = []
        self._clients: dict[str, AsyncOpenAI] = {}
        for name in order:
            p = by_name.get(name)
            key = secret(p.key_env) if p else None
            if not p or not key:
                continue
            if name == "custom":
                base_url = (os.getenv("LLM_BASE_URL") or "").strip()
                if not base_url:
                    continue
                models = env_list("LLM_MODELS", p.models)
                p = replace(p, base_url=base_url, models=models, fast_models=env_list("LLM_FAST_MODELS", models))
            else:
                p = replace(p, models=env_list(f"{name.upper()}_MODELS", p.models),
                            fast_models=env_list(f"{name.upper()}_FAST_MODELS", p.fast_models))
            self.providers.append(p)
            self._clients[name] = AsyncOpenAI(
                api_key=key, base_url=p.base_url, timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", "60")),
                max_retries=0, default_headers=p.headers or None,
            )
        self._dead_providers: set[str] = set()
        self._dead_models: set[str] = set()
        self._no_json_mode: set[str] = set()
        self._last_model: str | None = None  # last provider:model that answered

    @property
    def configured(self) -> bool:
        return any(p.name not in self._dead_providers for p in self.providers)

    async def verify_keys(self) -> None:
        """Startup check: listing models costs nothing and exposes revoked keys before a user hits them."""
        for p in self.providers:
            if p.name == "custom":  # gateways often restrict /models; only a chat 401/403 disables it
                continue
            try:
                # Gemini's OpenAI endpoint returns ids as "models/<id>"; only auth errors matter here, never the names.
                await self._clients[p.name].models.list()
            except (openai.AuthenticationError, openai.PermissionDeniedError) as exc:
                self._dead_providers.add(p.name)
                log.warning("Provider %s disabled at startup: key rejected (%s)", p.name, _short(exc))
            except Exception as exc:  # network hiccup: keep the provider, failover will handle it
                log.info("Could not verify %s key at startup: %s", p.name, _short(exc))

    def describe(self) -> dict:
        live = [p for p in self.providers if p.name not in self._dead_providers]
        return {
            "configured": self.configured,
            "providers": [p.name for p in live],
            "disabled_providers": sorted(self._dead_providers),
            "primary_model": self._last_model or (f"{live[0].name}:{live[0].models[0]}" if live and live[0].models else None),
        }

    def _candidates(self, tier: Tier) -> list[tuple[Provider, str]]:
        out = []
        for p in self.providers:
            if p.name in self._dead_providers:
                continue
            models = p.fast_models + p.models if tier == "fast" else p.models
            for m in dict.fromkeys(models):
                if f"{p.name}:{m}" not in self._dead_models:
                    out.append((p, m))
        return out

    async def complete(self, messages: list[dict], *, tier: Tier = "primary", json_mode: bool = False,
                       temperature: float = 0.0, max_tokens: int = 2000, name: str = "llm") -> Completion:
        result = await self._run(messages, tier=tier, json_mode=json_mode, temperature=temperature,
                                 max_tokens=max_tokens, name=name, schema=None)
        return result[1]

    async def structured(self, messages: list[dict], schema: type[T], *, tier: Tier = "primary",
                         temperature: float = 0.0, max_tokens: int = 2500, name: str = "llm") -> tuple[T, Completion]:
        instruction = (
            "\n\nRespond with ONLY a JSON object (no prose, no code fences) that validates against this JSON Schema:\n"
            + _compact_schema(schema)
        )
        messages = [{**messages[0], "content": messages[0]["content"] + instruction}, *messages[1:]]
        return await self._run(messages, tier=tier, json_mode=True, temperature=temperature,
                               max_tokens=max_tokens, name=name, schema=schema)

    async def _run(self, messages, *, tier, json_mode, temperature, max_tokens, name, schema):
        candidates = self._candidates(tier)
        if not candidates:
            raise LLMUnavailable("No LLM provider is configured. Set LLM_BASE_URL + LLM_API_KEY, or GROQ_API_KEY, OPENROUTER_API_KEY, OPENAI_API_KEY or GOOGLE_API_KEY.")
        errors: list[str] = []
        for provider, model in candidates:
            if provider.name in self._dead_providers:
                continue
            convo, budget = list(messages), max_tokens
            for attempt in range(2 if schema else 1):
                try:
                    completion = await self._call(provider, model, convo, json_mode, temperature, budget, name)
                except _SkipModel as exc:
                    errors.append(f"{provider.name}:{model}: {exc}")
                    break
                if schema is None:
                    return None, completion
                raw = extract_json(completion.text)
                try:
                    return schema.model_validate_json(raw), completion
                except (ValidationError, ValueError) as exc:
                    detail = str(exc)[:1200]
                    log.info("Schema validation failed on %s (attempt %d): %s", completion.model_id, attempt + 1, detail[:200])
                    errors.append(f"{provider.name}:{model}: invalid JSON ({detail[:120]})")
                    if completion.truncated:
                        # Out of tokens (reasoning models spend budget on hidden thinking): retry bigger, not "repair".
                        convo, budget = list(messages), min(budget * 2, 16000)
                    else:
                        convo = [*messages, {"role": "assistant", "content": completion.text[:6000]},
                                 {"role": "user", "content": f"That JSON did not validate:\n{detail}\nReturn the corrected JSON object only."}]
        raise LLMUnavailable("All language-model providers failed. " + " | ".join(errors[-4:]))

    async def _call(self, provider: Provider, model: str, messages, json_mode, temperature, max_tokens, name) -> Completion:
        model_key = f"{provider.name}:{model}"
        if provider.name == "custom":  # reasoning models burn small budgets on hidden thinking and return null content
            max_tokens = max(max_tokens, CUSTOM_MIN_TOKENS)
        kwargs: dict = {"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        if json_mode and model_key not in self._no_json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        gen = observability.generation(name, model=model_key, input=messages)
        started = time.perf_counter()
        try:
            resp = await self._clients[provider.name].chat.completions.create(**kwargs)
        except openai.AuthenticationError as exc:
            self._dead_providers.add(provider.name)
            log.warning("Disabling provider %s: authentication failed (%s)", provider.name, _short(exc))
            gen.finish(error=f"auth: {_short(exc)}")
            raise _SkipModel("authentication failed") from exc
        except openai.PermissionDeniedError as exc:
            self._dead_providers.add(provider.name)
            gen.finish(error=_short(exc))
            raise _SkipModel("permission denied") from exc
        except (openai.NotFoundError, openai.UnprocessableEntityError) as exc:
            self._dead_models.add(model_key)
            gen.finish(error=_short(exc))
            raise _SkipModel(f"model unavailable ({_short(exc)})") from exc
        except openai.BadRequestError as exc:
            if "response_format" in str(exc) and "response_format" in kwargs:
                self._no_json_mode.add(model_key)
                gen.finish(error="json mode unsupported; retrying without it")
                return await self._call(provider, model, messages, False, temperature, max_tokens, name)
            gen.finish(error=_short(exc))
            raise _SkipModel(f"bad request ({_short(exc)})") from exc
        except openai.APIStatusError as exc:
            if exc.status_code == 402:
                self._dead_models.add(model_key)
            gen.finish(error=_short(exc))
            raise _SkipModel(f"HTTP {exc.status_code}") from exc
        except (openai.APIConnectionError, openai.APITimeoutError) as exc:
            gen.finish(error=_short(exc))
            raise _SkipModel("connection error / timeout") from exc

        choice = resp.choices[0] if resp.choices else None
        text = (choice.message.content or "") if choice else ""
        truncated = bool(choice) and choice.finish_reason == "length"
        usage = None
        if getattr(resp, "usage", None):
            usage = {"input": resp.usage.prompt_tokens or 0, "output": resp.usage.completion_tokens or 0}
        gen.finish(output=text, model=model_key, usage=usage)
        log.info("LLM %s %s in %.1fs (%s)", model_key, "TRUNCATED" if truncated else "ok", time.perf_counter() - started, usage)
        if not text.strip():
            # null/blank content (e.g. a reasoning model that spent its whole budget thinking): fail over.
            reason = "empty content (finish_reason=length: token budget spent on reasoning)" if truncated else "empty content"
            log.warning("LLM %s returned %s; trying next candidate", model_key, reason)
            raise _SkipModel(reason)
        if not truncated:
            self._last_model = model_key
        return Completion(text=text, provider=provider.name, model=model, usage=usage, truncated=truncated)


class _SkipModel(Exception):
    pass


def _short(exc: Exception) -> str:
    return re.sub(r"\s+", " ", str(exc))[:160]


_router: LLMRouter | None = None


def get_router() -> LLMRouter:
    global _router
    if _router is None:
        _router = LLMRouter()
    return _router


def set_router(router) -> None:
    """Test hook: swap in a fake router."""
    global _router
    _router = router
