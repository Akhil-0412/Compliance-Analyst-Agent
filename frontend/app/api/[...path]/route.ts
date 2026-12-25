/**
 * Same-origin proxy to the Python backend. The browser never talks to the backend
 * directly: no CORS, the backend URL and optional API key stay server-side, and
 * Server-Sent Events are streamed straight through.
 */
import type { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 300; // long analyses on slower models

const BACKEND_URL = (process.env.BACKEND_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");
const ROUTES: Record<string, "GET" | "POST"> = {
  health: "GET",
  analyze: "POST",
  "analyze/stream": "POST",
  "analyze/resume": "POST",
};

async function proxy(req: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const target = (await params).path.join("/");
  if (ROUTES[target] !== req.method) {
    return Response.json({ detail: "Not found" }, { status: 404 });
  }

  const headers = new Headers({ "content-type": "application/json", accept: req.headers.get("accept") ?? "*/*" });
  const client = req.headers.get("x-forwarded-for") ?? req.headers.get("x-real-ip");
  if (client) headers.set("x-forwarded-for", client); // per-user rate limiting upstream
  if (process.env.BACKEND_API_KEY) headers.set("x-api-key", process.env.BACKEND_API_KEY);

  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND_URL}/api/${target}`, {
      method: req.method,
      headers,
      body: req.method === "POST" ? await req.text() : undefined,
      signal: req.signal,
      cache: "no-store",
    });
  } catch {
    return Response.json(
      { detail: "The analysis service is unreachable. Check that the backend is running and BACKEND_URL is correct." },
      { status: 502 },
    );
  }

  const out = new Headers({
    "content-type": upstream.headers.get("content-type") ?? "application/json",
    "cache-control": "no-cache, no-transform",
  });
  if (out.get("content-type")?.includes("text/event-stream")) out.set("x-accel-buffering", "no");
  const retryAfter = upstream.headers.get("retry-after");
  if (retryAfter) out.set("retry-after", retryAfter);
  return new Response(upstream.body, { status: upstream.status, headers: out });
}

export const GET = proxy;
export const POST = proxy;
