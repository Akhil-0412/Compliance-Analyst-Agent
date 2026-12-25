"use client";

import { AnimatePresence, motion } from "framer-motion";
import { ArrowUp, ChevronDown, CornerDownLeft, Lock, Square } from "lucide-react";
import { useRef } from "react";
import { DOMAINS, EXAMPLES } from "@/lib/format";
import type { Domain } from "@/types/api";
import { Button, cn } from "@/components/ui";
import { EASE, item, list, spring } from "@/components/motion";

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
  compact: boolean;
  onQuery: (q: string) => void;
  onDomain: (d: Domain) => void;
  onSubmit: () => void;
  onCancel: () => void;
}

export function Composer({ query, domain, busy, compact, onQuery, onDomain, onSubmit, onCancel }: Props) {
  const textarea = useRef<HTMLTextAreaElement>(null);
  const tooShort = query.trim().length < 3;
  const tooLong = query.length > MAX_CHARS;

  const examples = (
    <motion.div key={domain} variants={list(0.05, 0)} initial="hidden" animate="show" className="flex flex-col gap-1.5">
      {EXAMPLES[domain].slice(0, 3).map((example) => (
        <motion.button
          variants={item}
          key={example}
          onClick={() => {
            onQuery(example);
            textarea.current?.focus();
          }}
          className="press rounded-sm border border-line bg-surface/60 px-2.5 py-1.5 text-left text-[13px] leading-snug text-muted hover:border-line-strong hover:bg-surface-2 hover:text-ink"
        >
          <span className="line-clamp-2">{example}</span>
        </motion.button>
      ))}
    </motion.div>
  );

  return (
    <div className="card p-3 backdrop-blur-sm">
      <div role="radiogroup" aria-label="Regulation" className="relative grid grid-cols-3 gap-1 rounded-sm bg-surface-2 p-1 shadow-[inset_0_1px_2px_rgb(20_40_34/0.08)]">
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
              "relative rounded-sm px-2 py-1.5 text-left transition-colors disabled:cursor-not-allowed",
              domain === d.id ? "text-ink" : "text-muted hover:text-ink",
            )}
          >
            {domain === d.id && (
              <motion.span
                layoutId="domain-pill"
                transition={spring}
                className="absolute inset-0 rounded-sm bg-surface shadow-[var(--elev-1)] ring-1 ring-line-strong"
              />
            )}
            <span className="relative block text-[13px] font-semibold leading-tight">{d.name}</span>
            {!compact && <span className="relative block text-[11px] leading-tight text-faint">{d.blurb}</span>}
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
        rows={compact ? 6 : 5}
        name="scenario"
        autoComplete="off"
        spellCheck
        maxLength={MAX_CHARS + 500}
        placeholder={PLACEHOLDERS[domain]}
        className="field prose-serif mt-3 block w-full resize-y rounded-sm border border-line bg-surface px-3 py-2.5 text-[16px] leading-relaxed placeholder:text-faint"
      />

      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
        <p className="flex items-center gap-1.5 text-[11px] text-faint">
          <Lock className="size-3" aria-hidden />
          Personal identifiers are redacted before analysis
        </p>
        <div className="ml-auto flex items-center gap-2">
          <span className={cn("text-[11px] tabular-nums", tooLong ? "text-bad" : "text-faint")}>
            {query.length > MAX_CHARS * 0.8 && `${query.length}/${MAX_CHARS}`}
          </span>
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={busy ? "stop" : "go"}
              initial={{ opacity: 0, scale: 0.9, y: 4 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.9, y: -4 }}
              transition={{ duration: 0.16, ease: EASE }}
            >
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
            </motion.div>
          </AnimatePresence>
        </div>
      </div>

      <AnimatePresence initial={false}>
        {!busy && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.3, ease: EASE }}
            className="overflow-hidden"
          >
            <div className="mt-3 border-t border-line pt-3">
              {compact ? (
                <details className="group">
                  <summary className="eyebrow flex min-h-8 cursor-pointer items-center justify-between gap-2">
                    Example scenarios
                    <ChevronDown className="size-4 transition-transform group-open:rotate-180" aria-hidden />
                  </summary>
                  <div className="pt-2">{examples}</div>
                </details>
              ) : (
                <>
                  <p className="eyebrow mb-2">Example scenarios</p>
                  {examples}
                </>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
