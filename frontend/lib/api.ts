import type { Domain, Health, StreamEvent } from "@/types/api";

// Same-origin calls; app/api/[...path]/route.ts forwards them to the Python backend.
const BASE = "/api";

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function describeError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) {
      const first = body.detail[0];
      if (first?.loc?.includes("query")) {
        return first.type === "string_too_long" ? "That scenario is too long — please shorten it." : "Please describe the scenario in a little more detail.";
      }
      return first?.msg ?? "The request was rejected.";
    }
  } catch {
    /* fall through */
  }
  return res.status === 502 ? "The analysis service is unreachable." : `Request failed (${res.status}).`;
}

async function* readEvents(res: Response): AsyncGenerator<StreamEvent> {
  if (!res.body) throw new ApiError("The server returned an empty response.", res.status);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n?/g, "\n");
    let boundary: number;
    while ((boundary = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const data = block
        .split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).replace(/^ /, ""))
        .join("\n");
      if (!data) continue; // keep-alive comment
      try {
        yield JSON.parse(data) as StreamEvent;
      } catch {
        /* ignore malformed frame */
      }
    }
  }
}

async function stream(path: string, body: unknown, onEvent: (e: StreamEvent) => void, signal?: AbortSignal) {
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) throw new ApiError(await describeError(res), res.status);
  for await (const event of readEvents(res)) onEvent(event);
}

export function startAnalysis(query: string, domain: Domain, onEvent: (e: StreamEvent) => void, signal?: AbortSignal) {
  return stream("/analyze/stream", { query, domain }, onEvent, signal);
}

export function resumeAnalysis(
  threadId: string,
  answers: string[],
  skip: boolean,
  onEvent: (e: StreamEvent) => void,
  signal?: AbortSignal,
) {
  return stream("/analyze/resume", { thread_id: threadId, answers, skip }, onEvent, signal);
}

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const res = await fetch(`${BASE}/health`, { signal, cache: "no-store" });
  if (!res.ok) throw new ApiError(await describeError(res), res.status);
  return res.json();
}
