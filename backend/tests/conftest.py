"""
Test setup: no network, no API keys. The LLM is replaced by a scripted FakeRouter so
graph behaviour (retries, look-ups, clarification) is tested deterministically.
Dense retrieval is off unless DENSE_RETRIEVAL is set explicitly.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("DENSE_RETRIEVAL", "false")
os.environ["LANGFUSE_ENABLED"] = "false"
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
for key in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY", "TAVILY_API_KEY", "API_KEY",
            "LLM_API_KEY", "LLM_BASE_URL", "LLM_MODELS", "LLM_FAST_MODELS", "LLM_PROVIDERS"):
    os.environ[key] = ""

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from app import llm  # noqa: E402
from app.llm import Completion, LLMUnavailable  # noqa: E402
from app.schemas import ClarityAssessment, ComplianceAnalysis  # noqa: E402


def make_analysis(*provisions: str, risk: str = "medium", confidence: float = 0.9, summary: str | None = None,
                  legal_basis: list[str] | None = None) -> dict:
    return {
        "summary": summary or f"Analysis relying on {', '.join(provisions)}.",
        "reasoning": [{"fact": f"fact {i}", "provision": p, "analysis": f"{p} applies."} for i, p in enumerate(provisions)],
        "legal_basis": legal_basis if legal_basis is not None else list(provisions),
        "risk_level": risk,
        "risk_rationale": "Because.",
        "recommended_actions": ["Do the thing."],
        "assumptions": "",
        "confidence": confidence,
    }


class FakeRouter:
    """Scripted stand-in for app.llm.LLMRouter."""

    configured = True

    def __init__(self, analyses=None, clarity=None, chat="Hello — I'm Compliance Analyst."):
        self.analyses = list(analyses or [make_analysis("Art. 4(1)", risk="low")])
        self.clarity = clarity or {"needs_clarification": False}
        self.chat = chat
        self.calls: list[tuple[str, str, list]] = []

    def describe(self):
        return {"configured": True, "providers": ["fake"], "disabled_providers": [], "primary_model": "fake:model"}

    async def complete(self, messages, **kw):
        self.calls.append(("complete", kw.get("name", ""), messages))
        return Completion(text=self.chat, provider="fake", model="fast")

    async def structured(self, messages, schema, **kw):
        self.calls.append(("structured", schema.__name__, messages))
        if schema is ClarityAssessment:
            return ClarityAssessment.model_validate(self.clarity), Completion("{}", "fake", "fast")
        item = self.analyses.pop(0) if len(self.analyses) > 1 else self.analyses[0]
        if isinstance(item, Exception):
            raise item
        return ComplianceAnalysis.model_validate(item), Completion("{}", "fake", "primary")

    def analysis_calls(self):
        return [c for c in self.calls if c[1] == "ComplianceAnalysis"]


@pytest.fixture
def fake_llm():
    def install(**kwargs) -> FakeRouter:
        router = FakeRouter(**kwargs)
        llm.set_router(router)
        return router

    yield install
    llm.set_router(None)


@pytest.fixture
def runner():
    from app.agent.runner import AnalysisRunner

    return AnalysisRunner()


async def collect(events) -> list[dict]:
    return [e async for e in events]


__all__ = ["FakeRouter", "make_analysis", "collect", "LLMUnavailable"]


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Fail loudly if any test tries a real network connection (LLM, search, model download)."""
    import socket

    real_connect = socket.socket.connect

    def guarded(self, address, *a, **k):
        host = address[0] if isinstance(address, tuple) else ""
        if host not in ("127.0.0.1", "::1", "localhost"):  # loopback is used internally by asyncio
            raise RuntimeError(f"network access blocked in tests: {host}")
        return real_connect(self, address, *a, **k)

    monkeypatch.setattr(socket.socket, "connect", guarded)
