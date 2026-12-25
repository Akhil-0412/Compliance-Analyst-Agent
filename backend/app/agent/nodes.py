"""
Graph nodes. Each is `async (state) -> partial state update` and may emit progress
details to the client through LangGraph's custom stream channel.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re

from langgraph.config import get_stream_writer
from langgraph.types import interrupt

from app import guardrails
from app.agent import prompts
from app.agent.state import AnalysisState
from app.config import settings
from app.governance import decide
from app.llm import LLMUnavailable, get_router
from app.retrieval import expand, format_sources, retrieve
from app.schemas import ClarityAssessment, ComplianceAnalysis, Domain
from app.validation import validate

log = logging.getLogger(__name__)


def _emit(node: str, text: str, **extra) -> None:
    try:
        get_stream_writer()({"node": node, "text": text, **extra})
    except Exception:  # not running under a streaming call
        pass


# ---------------------------------------------------------------- intake ----

async def guardrail(state: AnalysisState) -> dict:
    route = guardrails.classify(state["query"])
    if route == "blocked":
        _emit("guardrail", "Request seeks to conceal a violation or evade an obligation — declined.")
        return {
            "route": route,
            "result": {"type": "blocked", "message": guardrails.BLOCKED_MESSAGE, "alternatives": guardrails.BLOCKED_ALTERNATIVES},
        }
    _emit("guardrail", "Conversational message." if route == "general" else "Compliance scenario accepted.")
    return {"route": route}


async def chat(state: AnalysisState) -> dict:
    try:
        completion = await get_router().complete(
            [{"role": "system", "content": prompts.CHAT_SYSTEM}, {"role": "user", "content": state["query"]}],
            tier="fast", temperature=0.4, max_tokens=1500, name="chat",
        )
        message = completion.text.strip() if not completion.truncated else ""
    except LLMUnavailable:
        message = ""
    return {"result": {"type": "chat", "message": message or prompts.CHAT_FALLBACK}}


# ------------------------------------------------------------- retrieval ----

async def retrieve_sources(state: AnalysisState) -> dict:
    domain = Domain(state["domain"])
    answers = "\n".join(state.get("clarifications") or [])
    sources = await asyncio.to_thread(retrieve, domain, state["query"], answers)
    if sources:
        _emit("retrieve", f"{len(sources)} sources: " + ", ".join(s["label"] for s in sources))
    else:
        _emit("retrieve", "No sources retrieved — the analysis will rely on model knowledge.")
    return {"sources": sources}


_DEFINITIONAL = re.compile(
    r"^\s*(what (is|are|does|counts as)|define|definition of|meaning of|explain|"
    r"(is|are) (an?|the)? ?.{1,60}\b(considered|classed as|counted as|personal data|personal information|sensitive)|"
    r"does .{1,60} count as)\b",
    re.I,
)
_SPECIFIC_PROVISION = re.compile(r"\b(art(icle)?\.?\s*\d|§\s*1798|section\s+1798|21\s*cfr)", re.I)


async def assess(state: AnalysisState) -> dict:
    if state.get("clarified"):
        return {"clarification": None}
    query = state["query"]
    if _DEFINITIONAL.search(query) or (_SPECIFIC_PROVISION.search(query) and len(query.split()) < 25):
        _emit("assess", "Self-contained question — no clarification needed.")
        return {"clarification": None}

    domain = Domain(state["domain"])
    labels = ", ".join(s["label"] for s in state.get("sources", [])) or "none"
    try:
        verdict, _ = await get_router().structured(
            [
                {"role": "system", "content": prompts.clarity_system(domain)},
                {"role": "user", "content": f"Scenario:\n{query}\n\nProvisions likely to apply: {labels}"},
            ],
            ClarityAssessment, tier="fast", max_tokens=2000, name="assess",
        )
    except LLMUnavailable as exc:
        log.warning("Clarity check skipped: %s", exc)
        return {"clarification": None}

    questions = [q.strip() for q in verdict.questions if q.strip()][:4]
    if verdict.needs_clarification and questions:
        _emit("assess", f"The outcome depends on {len(questions)} fact(s) not in the scenario.")
        return {"clarification": {
            "reason": verdict.reason or "A few facts would change the legal outcome.",
            "questions": [{"id": f"q{i}", "text": text} for i, text in enumerate(questions, start=1)],
        }}
    _emit("assess", "Enough facts to proceed.")
    return {"clarification": None}


async def ask_user(state: AnalysisState) -> dict:
    """Pauses the graph (human-in-the-loop) until the client resumes it with answers."""
    reply = interrupt(state["clarification"]) or {}
    answers = [a for a in reply.get("answers", []) if a]
    _emit("ask_user", f"Received {len(answers)} answer(s)." if answers else "Skipped — proceeding on stated assumptions.")
    return {"clarifications": answers, "clarified": True, "clarification": None}


# -------------------------------------------------------------- analysis ----

async def analyze(state: AnalysisState) -> dict:
    domain = Domain(state["domain"])
    attempts = state.get("attempts", 0) + 1
    answers = state.get("clarifications") or []
    clarifications = ("\nCLARIFICATIONS FROM THE USER\n" + "\n".join(f"- {a}" for a in answers)) if answers else ""
    messages = [
        {"role": "system", "content": prompts.analyst_system(domain)},
        {"role": "user", "content": prompts.ANALYST_USER.format(
            sources=format_sources(state.get("sources", [])), query=state["query"], clarifications=clarifications)},
    ]
    if state.get("issues") and state.get("analysis"):
        messages += [
            {"role": "assistant", "content": json.dumps(state["analysis"])},
            {"role": "user", "content": prompts.RETRY_FEEDBACK.format(issues="\n".join(f"- {i}" for i in state["issues"]))},
        ]
        _emit("analyze", f"Revising with validator feedback (attempt {attempts} of {settings.max_analysis_attempts}).")

    try:
        analysis, completion = await get_router().structured(
            messages, ComplianceAnalysis, tier="primary", max_tokens=6000, name="analyze")
    except LLMUnavailable as exc:
        log.error("Analysis failed: %s", exc)
        return {"attempts": attempts, "result": {
            "type": "error",
            "message": "The analysis service is temporarily unavailable — every configured language model failed. "
                       "Please try again in a moment.",
            "detail": str(exc)[:400],
        }}

    _emit("analyze", f"{len(analysis.reasoning)} reasoning steps · {analysis.risk_level.value} risk · "
                     f"{analysis.confidence:.0%} confidence", model=completion.model_id)
    return {"analysis": analysis.model_dump(mode="json"), "model": completion.model_id, "attempts": attempts}


async def check(state: AnalysisState) -> dict:
    report = validate(ComplianceAnalysis.model_validate(state["analysis"]), Domain(state["domain"]), state.get("sources", []))
    if report.passed:
        _emit("validate", "All citation checks passed.")
    else:
        _emit("validate", f"{len(report.issues)} issue(s): " + " ".join(report.issues)[:280])
    return {"issues": report.issues, "missing": report.missing}


async def look_up(state: AnalysisState) -> dict:
    """Agentic step: fetch the text of provisions the analyst cited from memory."""
    before = state.get("sources", [])
    sources = expand(Domain(state["domain"]), state.get("missing", {}), before)
    added = [s["label"] for s in sources[len(before):]]
    widened = [new["label"] for old, new in zip(before, sources) if old["matched"] != new["matched"]]
    parts = ([f"Added {', '.join(added)}"] if added else []) + ([f"widened {', '.join(widened)}"] if widened else [])
    _emit("expand", ("; ".join(parts) + " — now in the sources.") if parts else "Nothing to add.")
    return {"sources": sources, "missing": {}}


async def govern(state: AnalysisState) -> dict:
    domain = Domain(state["domain"])
    sources = state.get("sources", [])
    analysis = ComplianceAnalysis.model_validate(state["analysis"])
    report = validate(analysis, domain, sources)
    decision = decide(analysis, report, domain, sources)

    payload = analysis.model_dump(mode="json")
    if not payload["legal_basis"]:
        payload["legal_basis"] = list(dict.fromkeys(s["label"] for s in report.steps))
    urls = {s["id"]: s["url"] for s in sources}
    for step, meta in zip(payload["reasoning"], report.steps):
        step.update(citation=meta["label"], status=meta["status"], url=urls.get(meta["article"]))

    _emit("govern", "Auto-approved." if decision["status"] == "auto_approved" else "Human review required.")
    return {"result": {
        "type": "analysis",
        "domain": domain.value,
        "query": state["query"],
        "clarifications": state.get("clarifications") or [],
        "analysis": payload,
        "governance": decision,
        "validation": {
            "checks": report.checks,
            "issues": report.issues,
            "grounding": report.grounding,
            "attempts": state.get("attempts", 1),
        },
        "sources": sources,
        "model": state.get("model"),
    }}


# --------------------------------------------------------------- routing ----

def after_guardrail(state: AnalysisState) -> str:
    return {"blocked": "end", "general": "chat"}.get(state.get("route", ""), "retrieve")


def after_assess(state: AnalysisState) -> str:
    return "ask_user" if state.get("clarification") else "analyze"


def after_analyze(state: AnalysisState) -> str:
    return "end" if state.get("result") else "validate"


def after_validate(state: AnalysisState) -> str:
    if not state.get("issues") or state.get("attempts", 0) >= settings.max_analysis_attempts:
        return "govern"
    return "expand" if state.get("missing") else "analyze"
