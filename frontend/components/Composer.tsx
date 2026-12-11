"use client";

import { ArrowUp, CornerDownLeft, Lock, Square } from "lucide-react";
import { useRef } from "react";
import { DOMAINS, EXAMPLES } from "@/lib/format";
import type { Domain } from "@/types/api";
import { Button, cn } from "@/components/ui";

const MAX_CHARS = 4000;

const PLACEHOLDERS: Record<Domain, string> = {
  GDPR: "Describe what happened, e.g. “We emailed a customer list to the wrong supplier…”",
  CCPA: "Describe the practice, e.g. “We share browsing data with an ad network…”",
  FDA: "Describe the product or situation, e.g. “Our app calculates insulin doses…”",
};

interface Props {
  query: string;
  domain: Domain;
  busy: boolean;
  onQuery: (q: string) => void;
  onDomain: (d: Domain) => void;
  onSubmit: () => void;
  onCancel: () => void;
}

export function Composer({ query, domain, busy, onQuery, onDomain, onSubmit, onCancel }: Props) {
  const textarea = useRef<HTMLTextAreaElement>(null);
  const tooShort = query.trim().length < 3;
  const tooLong = query.length > MAX_CHARS;

  return (
    <div className="card p-3">
      <div role="radiogroup" aria-label="Regulation" className="grid grid-cols-3 gap-1 rounded-sm bg-surface-2 p-1">
        {DOMAINS.map((d) => (
          <button
            key={d.id}
            role="radio"
            tabIndex={domain === d.id ? 0 : -1}
            onKeyDown={(e) => {
              const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
              if (!step) return;
              e.preventDefault();
              const next = DOMAINS[(DOMAINS.findIndex((x) => x.id === d.id) + step + DOMAINS.length) % DOMAINS.length];
              onDomain(next.id);
              (e.currentTarget.parentElement?.querySelector(`[data-domain="${next.id}"]`) as HTMLElement | null)?.focus();
            }}
            data-domain={d.id}
            aria-checked={domain === d.id}
            aria-label={`${d.name} — ${d.blurb}`}
            disabled={busy}
            onClick={() => onDomain(d.id)}
            className={cn(
              "rounded-sm px-2 py-1.5 text-left transition-colors disabled:cursor-not-allowed",
              domain === d.id ? "bg-surface ring-1 ring-line-strong" : "text-muted hover:text-ink",
            )}
          >
            <span className="block text-[13px] font-semibold leading-tight">{d.name}</span>
            <span className="block text-[11px] leading-tight text-faint">{d.blurb}</span>
          </button>
        ))}
      </div>

      <label htmlFor="scenario" className="sr-only">
        Scenario
      </label>
      <textarea
        id="scenario"
        ref={textarea}
        value={query}
        onChange={(e) => onQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && !busy && !tooShort && !tooLong) {
            e.preventDefault();
            onSubmit();
          }
        }}
        rows={5}
        name="scenario"
        autoComplete="off"
        spellCheck
        maxLength={MAX_CHARS + 500}
        placeholder={PLACEHOLDERS[domain]}
        className="prose-serif mt-3 block w-full resize-y rounded-sm border border-line bg-surface px-2.5 py-2 text-[16px] leading-relaxed placeholder:text-faint focus-visible:border-accent"
      />

      <div className="mt-2 flex items-center justify-between gap-3 border-t border-line pt-3">
        <p className="flex items-center gap-1.5 text-[11px] text-faint">
          <Lock className="size-3" aria-hidden />
          Personal identifiers are redacted before analysis
        </p>
        <div className="flex items-center gap-2">
          <span className={cn("text-[11px] tabular-nums", tooLong ? "text-bad" : "text-faint")}>
            {query.length > MAX_CHARS * 0.8 && `${query.length}/${MAX_CHARS}`}
          </span>
          {busy ? (
            <Button variant="danger" onClick={onCancel} aria-label="Stop analysis">
              <Square className="size-3.5 fill-current" aria-hidden /> Stop
            </Button>
          ) : (
            <Button variant="primary" onClick={onSubmit} disabled={tooShort || tooLong} title="Analyse (Ctrl/⌘ + Enter)">
              Analyse
              <span aria-hidden className="hidden items-center gap-0.5 rounded-sm bg-white/15 px-1 text-[10px] sm:inline-flex">
                <CornerDownLeft className="size-2.5" aria-hidden />
              </span>
              <ArrowUp className="size-4 sm:hidden" aria-hidden />
            </Button>
          )}
        </div>
      </div>

      {!busy && (
        <div className="mt-3 border-t border-line pt-3">
          <p className="eyebrow mb-2">Example scenarios</p>
          <div className="flex flex-col gap-1.5">
            {EXAMPLES[domain].slice(0, 3).map((example) => (
              <button
                key={example}
                onClick={() => {
                  onQuery(example);
                  textarea.current?.focus();
                }}
                className="rounded-sm border border-line px-2.5 py-1.5 text-left text-[13px] leading-snug text-muted transition-colors hover:border-line-strong hover:bg-surface-2 hover:text-ink"
              >
                <span className="line-clamp-2">{example}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
