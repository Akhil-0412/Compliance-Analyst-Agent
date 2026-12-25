---
title: Compliance Analyst API
emoji: ⚖️
colorFrom: indigo
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
license: mit
---

# Compliance Analyst — backend API

FastAPI + LangGraph service that analyses scenarios against the GDPR, CCPA/CPRA and FDA rules, with clause-level
citation verification, human-in-the-loop clarification and a deterministic governance gate.

- `GET /api/health` — providers, corpora, index status
- `POST /api/analyze/stream` — `{ "query": "...", "domain": "GDPR" | "CCPA" | "FDA" }` → Server-Sent Events
- `POST /api/analyze/resume` — `{ "thread_id": "...", "answers": [...], "skip": false }` → Server-Sent Events
- Interactive docs: `/docs`

**Space secrets:** at least one of `GOOGLE_API_KEY` (Gemini, tried first; optional `GEMINI_MODELS`, `GEMINI_FAST_MODELS`), `LLM_BASE_URL` + `LLM_API_KEY` (any OpenAI-compatible router, tried second; optional `LLM_MODELS`, `LLM_FAST_MODELS`), `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `OPENAI_API_KEY` (fallbacks);
optionally `TAVILY_API_KEY` (FDA grounding), `LANGFUSE_PUBLIC_KEY`/`LANGFUSE_SECRET_KEY` (tracing) and `API_KEY`
(require `X-API-Key` on requests).

Full documentation: see the repository README.
