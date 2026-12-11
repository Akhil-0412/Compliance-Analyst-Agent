# Compliance Analyst — frontend

Next.js 16 workbench for the Compliance Analyst agent: scenario composer, live agent trace (Server-Sent Events),
clarification round-trips, and a verifiable analysis memo with clickable citations, sources, Markdown export and print.

```bash
npm install
npm run dev        # http://localhost:3000
```

All browser calls go to same-origin `/api/*`; `app/api/[...path]/route.ts` forwards them to the Python backend at
`BACKEND_URL` (default `http://127.0.0.1:8000`), streaming responses straight through. Set `BACKEND_API_KEY` if the
backend requires one. No LLM keys are needed here.

Checks: `npm run lint`, `npx tsc --noEmit`, `npm run build`.
