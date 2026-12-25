import { CircleAlert, CircleCheck, ExternalLink, TriangleAlert } from "lucide-react";
import { STATUS_META } from "@/lib/format";
import type { CitationStatus, ReasoningStep, Source } from "@/types/api";
import { Badge, cn } from "@/components/ui";

export const REASON_LABEL: Record<Source["reason"], { text: string; tone: "neutral" | "accent" | "warn" }> = {
  retrieved: { text: "retrieved", tone: "neutral" },
  "expert rule": { text: "expert rule", tone: "accent" },
  "looked up": { text: "looked up by agent", tone: "warn" },
  "web search": { text: "web", tone: "neutral" },
};

export function sourceIdFor(step: ReasoningStep, sources: Source[]): string | null {
  const label = step.citation ?? step.provision;
  const m = label.match(/(?:Art(?:icle)?\.?\s*(\d{1,2}))|(?:§\s*(1798\.[\d.]+?))(?:\(|$)|\b(W\d{1,2})\b/i);
  const id = m?.[1] ?? m?.[2] ?? m?.[3];
  if (id && sources.some((s) => s.id === id)) return id;
  const web = sources.find((s) => step.url && s.url === step.url);
  return web?.id ?? null;
}

export function StatusTag({ status }: { status: CitationStatus }) {
  const { tone, label } = STATUS_META[status];
  const Icon = tone === "ok" ? CircleCheck : tone === "bad" ? CircleAlert : TriangleAlert;
  return (
    <span className={cn("inline-flex items-center gap-1 text-[12px] font-medium", tone === "ok" ? "text-ok" : tone === "bad" ? "text-bad" : "text-warn")}>
      <Icon className="size-3 shrink-0" aria-hidden />
      {label}
    </span>
  );
}

export function SourceLink({ s }: { s: Source }) {
  return (
    <a href={s.url} target="_blank" rel="noreferrer noopener" className="mt-2 inline-flex min-h-8 items-center gap-1 text-[13px] font-medium text-accent-text hover:underline">
      {s.kind === "web" ? "Open source" : "Official text"} <ExternalLink className="size-3" aria-hidden />
    </a>
  );
}

export function Excerpt({ s }: { s: Source }) {
  return (
    <>
      {s.matched.length > 0 && <p className="mb-2 text-[12px] text-faint">Excerpt: {s.matched.map((m) => m.replace(s.id, "")).join(", ")}</p>}
      <p className="statute wrap-anywhere text-ink">{s.excerpt}</p>
    </>
  );
}

/** The provision in the margin: its text, and how far each step citing it could be verified. */
export function Gloss({ source: s, sources, steps, onSelect }: { source: Source; sources: Source[]; steps: ReasoningStep[]; onSelect: (id: string) => void }) {
  const reason = REASON_LABEL[s.reason];
  const citing = steps.map((step, i) => ({ step, i })).filter(({ step }) => sourceIdFor(step, sources) === s.id);
  return (
    <div className="min-w-0 space-y-4 p-4 wrap-anywhere">
      {sources.length > 1 && (
        <div role="group" aria-label="Switch source" className="flex flex-wrap gap-1">
          {sources.map((x) => (
            <button
              key={x.id}
              type="button"
              onClick={() => onSelect(x.id)}
              aria-pressed={x.id === s.id}
              title={x.title || x.label}
              className="press min-h-8 min-w-8 rounded-sm border border-line px-2 text-[12px] font-medium hover:bg-surface-2 aria-pressed:border-line-strong"
            >
              <span className={x.id === s.id ? "marker" : undefined}>{x.kind === "web" ? x.id : x.label}</span>
            </button>
          ))}
        </div>
      )}
      <div>
        <p className="text-[13px] font-semibold">
          <span key={s.id} className="marker font-mono">{s.kind === "web" ? s.id : s.label}</span>
        </p>
        <h3 className="display mt-1.5 text-[16px] font-semibold">{s.title || s.label}</h3>
        <p className="mt-0.5 text-[12px] text-faint">{s.kind === "web" ? s.label : s.chapter}</p>
        <Badge tone={reason.tone} className="mt-1.5">{reason.text}</Badge>
      </div>
      <div>
        <Excerpt s={s} />
        <SourceLink s={s} />
      </div>
      <div className="border-t border-line pt-3">
        <h4 className="mb-2 text-[13px] font-semibold">Cited in this analysis</h4>
        {citing.length === 0 && <p className="text-[13px] text-muted">No reasoning step cites this source.</p>}
        <ul className="space-y-3">
          {citing.map(({ step, i }) => (
            <li key={i} className="tie pl-3" data-tone={step.status && STATUS_META[step.status].tone}>
              <p className="text-[13px] font-medium">
                Step {i + 1}: {step.citation ?? step.provision}
              </p>
              {step.status ? <StatusTag status={step.status} /> : <span className="text-[12px] text-warn">Not verified</span>}
              {step.status && <p className="text-[12px] text-muted">{STATUS_META[step.status].hint}</p>}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
