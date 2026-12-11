# Compliance Analyst

**An agent that analyses real-world scenarios against the GDPR, the California CCPA/CPRA and US FDA rules — and proves every citation.**

Describe a situation ("we emailed a customer spreadsheet to the wrong supplier"). You get a risk rating, the provisions that
apply — quoted from the official statute text — concrete next steps with legal deadlines, and a governance decision on
whether a qualified human must sign it off. Nothing the model cites is taken on trust: each citation is resolved against
the regulation itself, and anything the model quoted from memory is looked up and re-checked against the real wording.

![CI](https://github.com/Akhil-0412/Compliance-Analyst-Agent/actions/workflows/ci.yml/badge.svg)

---

## What makes it different

| | |
|---|---|
| **Grounded in the actual law** | Full GDPR (99 articles, 414 clauses — EU Publications Office) and CCPA/CPRA (46 sections, Cal. Civ. Code §1798) corpora, rebuilt reproducibly by `scripts/build_corpus.py`. FDA questions are grounded in live search restricted to fda.gov, ecfr.gov and other official sites. |
| **Citation verification, not citation theatre** | Every reasoning step names exactly one provision. The validator resolves it at clause level: hallucinated paragraphs (e.g. "Art. 17(4)") are rejected, and provisions cited from memory are fetched and the analysis re-run against their text. "Verified" means the model actually saw those words. |
| **Agentic, but bounded** | A LangGraph state machine: retrieve → assess → (ask the user) → analyse → validate → look up → re-analyse → govern, capped at 3 analysis passes. |
| **Human-in-the-loop** | When missing facts would change the outcome (was the laptop encrypted?), the graph *pauses* with LangGraph `interrupt()` and resumes from its checkpoint with your answers. |
| **Deterministic governance** | High/critical risk, confidence below 70%, unresolved citation issues, web-only sources, or reliance on breach-notification / penalty provisions → human review, with the triggering rule spelled out. A model that under-rates a notifiable breach cannot auto-approve it. |
| **Privacy by design** | Emails, phone numbers, card/IBAN/SSN numbers, IPs and titled names are redacted *before* anything reaches an LLM, a trace or a checkpoint. Finished conversations are deleted from memory immediately. |
| **Resilient model access** | One OpenAI-compatible client covers Groq, OpenRouter, OpenAI and Gemini. Revoked keys are detected at start-up, out-of-credit models are skipped, truncated outputs are retried with a larger budget — the request keeps going. |
| **Fast retrieval without PyTorch** | BM25 + ONNX embeddings (fastembed, `bge-small-en-v1.5`) + expert routing rules, fused with Reciprocal Rank Fusion. ~5–10 ms per query; vectors are cached and baked into the Docker image. |

## How a request flows

```mermaid
flowchart LR
    U([Scenario]) --> P[Redact PII] --> G{Guardrail}
    G -- evasion --> B([Declined])
    G -- small talk --> C([Chat reply])
    G -- analysis --> R[Retrieve<br/>BM25 + dense + rules]
    R --> A{Missing facts?}
    A -- yes --> Q[[Ask user ⏸ interrupt]] --> R
    A -- no --> L[Analyse<br/>structured JSON]
    L --> V{Validate citations}
    V -- cited from memory --> X[Look up provision] --> L
    V -- other issues, attempts left --> L
    V -- pass / attempts exhausted --> GOV[Governance gate] --> M([Memo: risk · actions · sources])
```

Every node streams progress to the UI over Server-Sent Events, so the user watches the agent work in real time.

## Architecture

```
backend/                     FastAPI + LangGraph (Python 3.12)
  app/main.py                HTTP API, SSE, rate limiting, optional API key
  app/agent/                 graph.py · nodes.py · prompts.py · runner.py (stream protocol, thread lifecycle)
  app/retrieval/             corpus model · hybrid index · citation parser · expert rules · FDA web search
  app/validation.py          clause-level citation verification
  app/governance.py          deterministic review policy
  app/privacy.py             PII redaction
  app/llm.py                 multi-provider failover + schema-validated JSON
  app/observability.py       optional Langfuse v4 tracing (LLM generations with token usage)
  data/corpus/               gdpr.json, ccpa.json (generated from official sources)
  scripts/build_corpus.py    rebuilds the corpora from EUR-Lex / leginfo
  tests/                     108 offline tests (scripted LLM, no keys needed)
  evals/                     live golden-set evaluation against real models

frontend/                    Next.js 16 · React 19 · Tailwind 4
  app/page.tsx               analyst workbench
  app/api/[...path]/route.ts same-origin proxy to the backend (SSE pass-through, keeps secrets server-side)
  components/                Composer · Pipeline (live trace) · Clarification · ResultView (memo) · History
  lib/                       SSE client · session reducer · Markdown export
```

## Quick start

**Backend**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                   # add at least one LLM key
uvicorn app.main:app --reload --port 8000
```

**Frontend**

```bash
cd frontend
npm install
npm run dev                                            # http://localhost:3000, proxies to :8000
```

Set `BACKEND_URL` in `frontend/.env.local` if the backend is not on `http://127.0.0.1:8000`.
The frontend needs **no** LLM keys — they belong to the backend only.

### Configuration

| Variable | Where | Purpose |
|---|---|---|
| `GROQ_API_KEY` / `OPENROUTER_API_KEY` / `OPENAI_API_KEY` / `GOOGLE_API_KEY` | backend | At least one. Tried in that order with automatic failover. |
| `LLM_BASE_URL` + `LLM_API_KEY` | backend | Optional OpenAI-compatible router. Example: `LLM_BASE_URL=https://api.tokenrouter.com/v1` (reasoning model; `max_tokens` is floored to 2048 for this provider, and empty replies fail over). |
| `GROQ_MODELS`, `OPENROUTER_MODELS`, … `*_FAST_MODELS` | backend | Override model lists (comma-separated). |
| `TAVILY_API_KEY` | backend | Enables FDA web grounding. |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | backend | Optional tracing. |
| `API_KEY` | backend | If set, every request must carry `X-API-Key`. |
| `RATE_LIMIT_PER_MINUTE` (20), `ALLOWED_ORIGINS`, `MAX_QUERY_CHARS` | backend | Public-deployment hardening. |
| `BACKEND_URL`, `BACKEND_API_KEY` | frontend | Where the proxy sends requests, and the matching key. |

See `backend/.env.example` for the full list.

## API

| Method | Path | |
|---|---|---|
| `GET` | `/api/health` | Model providers (live/disabled), corpus stats, index status |
| `POST` | `/api/analyze/stream` | `{query, domain}` → SSE stream |
| `POST` | `/api/analyze/resume` | `{thread_id, answers[], skip}` → SSE stream after clarification |
| `POST` | `/api/analyze` | Same as stream, returns the final event as JSON |

Stream events (`data:` JSON lines): `session` · `step` (`running|done|waiting|error`, with timing) · `detail` ·
`clarification` · `result` (`analysis | chat | blocked | error`) · `error` · `done`. Interactive docs at `/docs`.

## Tests and evaluation

```bash
cd backend && pytest -q                       # 108 offline tests: graph flows, validator, governance,
                                              # failover, redaction, guardrails, retrieval quality, API
python -m evals.run_evals                     # live golden set (uses your API quota)
cd frontend && npm run lint && npx tsc --noEmit && npm run build
```

CI runs the offline suite and the frontend checks on every push and pull request.

## Deployment

- **Backend → Hugging Face Space (Docker).** Add a `HF_TOKEN` secret and an `HF_SPACE` variable to the GitHub repo;
  `.github/workflows/deploy-backend.yml` publishes `backend/` on every push to `main` that touches it. The image bakes in the
  embedding model and corpus vectors, so cold starts need no downloads.
- **Frontend → Vercel.** Root directory `frontend`, set `BACKEND_URL` (and `BACKEND_API_KEY` if used).

## Design notes

- **Why no FAISS or PyTorch?** The corpus is ~600 clauses. `IndexFlatL2` is exact brute force — the same as one NumPy
  matrix product — and ONNX embeddings remove a multi-gigabyte CUDA dependency from the image.
- **Why an in-memory checkpointer?** Threads exist only to bridge a clarification round-trip. They are deleted on
  completion and expire after 30 minutes, so no user scenario persists on disk.
- **Why rules on top of the model?** Language models are good at legal reasoning and bad at knowing what they don't
  know. Retrieval rules make sure the governing provisions are on the table; the validator and governance gate make
  sure conclusions are traceable and that risky ones reach a human.

## Limitations

Decision support, not legal advice. Corpora are point-in-time snapshots (see `retrieved_at` in each JSON file; re-run
`scripts/build_corpus.py` to refresh). Recitals, delegated acts, regulator guidance and case law are not in the statute
corpora; FDA coverage depends on web search. Results depend on the configured model — larger models follow the
risk rubric more consistently.
