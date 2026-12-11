"""
Runs the graph and translates LangGraph's stream into the client event protocol:

  {"type": "session",       "thread_id"}
  {"type": "step",          "node", "label", "status": running|done|waiting|error, "ms"?}
  {"type": "detail",        "node", "text"}
  {"type": "clarification", "thread_id", "reason", "questions": [{id, text}]}
  {"type": "result",        "result": {...}}          # analysis | chat | blocked | error
  {"type": "error",         "message"}

Every analysis gets its own thread id. Threads paused for clarification are kept
(in memory, with a TTL) so the client can resume them; finished threads are deleted
immediately — nothing about a user's scenario outlives the request.
"""
from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app import observability
from app.agent.graph import build_graph
from app.config import settings
from app.privacy import redact
from app.schemas import Domain

log = logging.getLogger(__name__)

STEP_LABELS = {
    "privacy": "Redacting personal data",
    "guardrail": "Screening intent",
    "chat": "Composing reply",
    "retrieve": "Retrieving provisions",
    "assess": "Checking for missing facts",
    "ask_user": "Waiting for your answers",
    "analyze": "Analysing against the sources",
    "validate": "Verifying citations",
    "expand": "Looking up cited provisions",
    "govern": "Applying governance policy",
}

MAX_PENDING_THREADS = 500


class AnalysisRunner:
    def __init__(self) -> None:
        self.saver = InMemorySaver()
        self.graph = build_graph(self.saver)
        self._pending: dict[str, float] = {}

    async def start(self, query: str, domain: Domain) -> AsyncIterator[dict]:
        thread_id = uuid.uuid4().hex
        redaction = redact(query)
        yield {"type": "session", "thread_id": thread_id}
        yield {"type": "step", "node": "privacy", "label": STEP_LABELS["privacy"], "status": "done", "ms": 0}
        yield {"type": "detail", "node": "privacy", "text": redaction.describe()}
        state = {
            "query": redaction.text,
            "domain": domain.value,
            "clarifications": [],
            "clarified": False,
            "attempts": 0,
            "issues": [],
            "missing": {},
            "result": None,
        }
        async for event in self._run(state, thread_id, domain, privacy=redaction.counts, trace_input=redaction.text):
            yield event

    async def resume(self, thread_id: str, answers: list[str], skip: bool) -> AsyncIterator[dict]:
        await self._prune()
        if thread_id not in self._pending:
            yield {"type": "error", "message": "This clarification has expired or was already answered. Please run the analysis again."}
            return
        del self._pending[thread_id]
        snapshot = await self.graph.aget_state({"configurable": {"thread_id": thread_id}})
        domain = Domain(snapshot.values.get("domain", "GDPR"))
        redacted = [redact(a).text for a in answers]
        yield {"type": "session", "thread_id": thread_id}
        command = Command(resume={"answers": [] if skip else redacted})
        async for event in self._run(command, thread_id, domain, privacy=None, trace_input={"answers": redacted, "skip": skip}):
            yield event

    async def _run(self, graph_input, thread_id: str, domain: Domain, *, privacy: dict | None, trace_input) -> AsyncIterator[dict]:
        await self._prune()
        config = {"configurable": {"thread_id": thread_id}}
        started: dict[str, float] = {}
        interrupt_value = None

        try:
            with observability.trace("compliance-analysis", session_id=thread_id, input=trace_input,
                                     metadata={"domain": domain.value}):
                try:
                    async for mode, chunk in self.graph.astream(graph_input, config, stream_mode=["tasks", "custom", "updates"]):
                        if mode == "tasks":
                            yield self._step_event(chunk, started)
                        elif mode == "custom":
                            yield {"type": "detail", **chunk}
                        elif mode == "updates" and "__interrupt__" in chunk:
                            interrupt_value = chunk["__interrupt__"][0].value
                except Exception:
                    log.exception("Analysis run %s failed", thread_id)
                    await self._forget(thread_id)
                    yield {"type": "error", "message": "Something went wrong while running the analysis. Please try again."}
                    return

                if interrupt_value is not None:
                    self._pending[thread_id] = time.time()
                    yield {"type": "clarification", "thread_id": thread_id, **interrupt_value}
                    return

                snapshot = await self.graph.aget_state(config)
                result = snapshot.values.get("result") or {"type": "error", "message": "The analysis produced no result."}
                result = {**result, "query": result.get("query") or snapshot.values.get("query", "")}  # always the redacted text
                if privacy is not None and result.get("type") == "analysis":
                    result["privacy"] = privacy
                observability.record_trace_output({k: result.get(k) for k in ("type", "governance", "model")})
                await self._forget(thread_id)
                yield {"type": "result", "result": result}
        finally:
            # Client disconnect / cancellation lands here as CancelledError/GeneratorExit: drop the checkpoint
            # unless the run is parked on a clarification. Sync delete, so nothing awaits during cancellation.
            if thread_id not in self._pending:
                self._forget_now(thread_id)

    @staticmethod
    def _step_event(chunk: dict, started: dict[str, float]) -> dict:
        name = chunk["name"]
        label = STEP_LABELS.get(name, name)
        if "result" not in chunk and "error" not in chunk:
            started[chunk["id"]] = time.perf_counter()
            return {"type": "step", "node": name, "label": label, "status": "running"}
        ms = round((time.perf_counter() - started.pop(chunk["id"], time.perf_counter())) * 1000)
        status = "error" if chunk.get("error") else "waiting" if chunk.get("interrupts") else "done"
        return {"type": "step", "node": name, "label": label, "status": status, "ms": ms}

    def _forget_now(self, thread_id: str) -> None:
        self._pending.pop(thread_id, None)
        try:
            self.saver.delete_thread(thread_id)
        except Exception:
            pass

    async def _forget(self, thread_id: str) -> None:
        self._forget_now(thread_id)

    async def _prune(self) -> None:
        now = time.time()
        stale = [t for t, ts in self._pending.items() if now - ts > settings.thread_ttl_seconds]
        overflow = sorted(self._pending, key=self._pending.get)[: max(0, len(self._pending) - MAX_PENDING_THREADS)]
        for thread_id in {*stale, *overflow}:
            await self._forget(thread_id)

    def pending_count(self) -> int:
        return len(self._pending)


_runner: AnalysisRunner | None = None


def get_runner() -> AnalysisRunner:
    global _runner
    if _runner is None:
        _runner = AnalysisRunner()
    return _runner
