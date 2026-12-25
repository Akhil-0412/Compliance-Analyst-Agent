"""
HTTP API.

  GET  /api/health            service, model and corpus status
  POST /api/analyze/stream    start an analysis (Server-Sent Events)
  POST /api/analyze/resume    answer clarification questions and continue (SSE)
  POST /api/analyze           same as /stream, but returns the final event as JSON

Run locally:  uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse

from app import __version__, observability
from app.agent.runner import get_runner
from app.config import settings
from app.llm import get_router
from app.retrieval import web
from app.retrieval.corpus import get_corpus
from app.retrieval.index import get_index, index_status
from app.schemas import DOMAIN_INFO, AnalyzeRequest, Domain, ResumeRequest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


def _warm_indexes() -> None:
    for domain in (Domain.GDPR, Domain.CCPA):
        corpus = get_corpus(domain)
        if corpus:
            get_index(corpus)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Build retrieval indexes in the background so the port opens immediately.
    warmup = asyncio.create_task(asyncio.to_thread(_warm_indexes))
    router = get_router()
    if hasattr(router, "verify_keys"):
        try:
            await asyncio.wait_for(router.verify_keys(), timeout=10)
        except asyncio.TimeoutError:
            log.info("LLM key check timed out; continuing")
    llm = router.describe()
    log.info("LLM providers: %s (disabled: %s)", llm["providers"] or "NONE CONFIGURED", llm["disabled_providers"] or "none")
    yield
    warmup.cancel()
    observability.flush()


app = FastAPI(
    title="Compliance Analyst API",
    version=__version__,
    description="Grounded GDPR / CCPA / FDA compliance analysis with verified citations.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)


# ---------------------------------------------------------- dependencies ----

def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(request: Request) -> None:
    """Sliding one-minute window per client IP — protects the LLM quota on a public deployment."""
    if settings.rate_limit_per_minute <= 0:
        return
    now = time.monotonic()
    if len(_hits) > 5000:  # forget idle clients so the table cannot grow without bound
        for ip in [ip for ip, w in _hits.items() if not w or now - w[-1] > 60]:
            del _hits[ip]
    window = _hits[client_ip(request)]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= settings.rate_limit_per_minute:
        retry = int(60 - (now - window[0])) + 1
        raise HTTPException(429, f"Rate limit reached ({settings.rate_limit_per_minute}/min). Try again in {retry}s.",
                            headers={"Retry-After": str(retry)})
    window.append(now)


def require_api_key(request: Request) -> None:
    if settings.api_key and request.headers.get("x-api-key") != settings.api_key:
        raise HTTPException(401, "Missing or invalid API key.")


guarded = [Depends(require_api_key), Depends(rate_limit)]


# --------------------------------------------------------------- routes ----

@app.get("/")
def root() -> dict:
    return {"name": "Compliance Analyst API", "version": __version__, "docs": "/docs", "health": "/api/health"}


@app.get("/api/health")
def health() -> dict:
    ready = index_status()
    domains = {}
    for domain in Domain:
        corpus = get_corpus(domain)
        info = {"name": DOMAIN_INFO[domain]["name"], "title": DOMAIN_INFO[domain]["title"]}
        if corpus:
            info.update(
                grounding="statute",
                articles=len(corpus.articles),
                clauses=len(corpus.clauses),
                source=corpus.source_url,
                retrieved_at=corpus.retrieved_at,
                index_ready=domain.value in ready,
                dense_retrieval=ready.get(domain.value, False),
            )
        else:
            info.update(grounding="web", web_search=web.web_search_available())
        domains[domain.value] = info
    llm = get_router().describe()
    return {
        "status": "ok" if llm["configured"] else "degraded",
        "version": __version__,
        "llm": llm,
        "domains": domains,
        "tracing": observability.enabled(),
        "pending_clarifications": get_runner().pending_count(),
    }


async def _sse(events: AsyncIterator[dict]):
    async for event in events:
        yield {"data": json.dumps(event, ensure_ascii=False)}
    yield {"data": json.dumps({"type": "done"})}


def _stream(events: AsyncIterator[dict]) -> EventSourceResponse:
    return EventSourceResponse(_sse(events), ping=15, headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/analyze/stream", dependencies=guarded)
async def analyze_stream(req: AnalyzeRequest) -> EventSourceResponse:
    return _stream(get_runner().start(req.query, req.domain))


@app.post("/api/analyze/resume", dependencies=guarded)
async def analyze_resume(req: ResumeRequest) -> EventSourceResponse:
    return _stream(get_runner().resume(req.thread_id, req.answers, req.skip))


@app.post("/api/analyze", dependencies=guarded)
async def analyze(req: AnalyzeRequest) -> dict:
    """Non-streaming variant: returns the terminal event (result, clarification or error) plus the step trace."""
    steps, final = [], None
    async for event in get_runner().start(req.query, req.domain):
        if event["type"] == "step" and event["status"] != "running":
            steps.append({k: event[k] for k in ("node", "status", "ms") if k in event})
        elif event["type"] in ("result", "clarification", "error"):
            final = event
    return {**(final or {"type": "error", "message": "No result."}), "steps": steps}
