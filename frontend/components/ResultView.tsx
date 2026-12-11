"use client";

import { AnimatePresence, motion } from "framer-motion";
import {
  Ban,
  BookOpen,
  Check,
  CircleAlert,
  CircleCheck,
  Copy,
  Download,
  ExternalLink,
  FileText,
  Gavel,
  ListChecks,
  Lock,
  MessageSquare,
  Plus,
  Printer,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  TriangleAlert,
} from "lucide-react";
import { Fragment, useState, type ReactNode } from "react";
import { RISK_META, RISK_ORDER, STATUS_META, domainName } from "@/lib/format";
import { downloadText, toMarkdown } from "@/lib/report";
import type { AnalysisResult, BlockedResult, ChatResult, ErrorResult, ReasoningStep, Result, Source } from "@/types/api";
import { Badge, Button, SectionTitle, cn } from "@/components/ui";
import { EASE, item, list } from "@/components/motion";

// ------------------------------------------------------------ citations ----

const CITATION = /(\bArt(?:icle)?s?\.?\s*(\d{1,2})(?!\d)(?:\s?\([0-9a-zA-Z]{1,4}\))*|§\s*(1798\.\d{2,3}(?:\.\d{1,3})?)(?:\([0-9a-zA-Z]{1,4}\))*)/g;

function openSource(id: string) {
  const el = document.getElementById(`src-${id}`) as HTMLDetailsElement | null;
  if (!el) return false;
  el.open = true;
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  el.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "center" });
  el.classList.remove("src-flash");
  void el.offsetWidth; // restart the animation if it was just played
  el.classList.add("src-flash");
  setTimeout(() => el.classList.remove("src-flash"), 1500);
  return true;
}

/** Renders prose with every statute citation turned into a link to its source text. */
function CitedText({ text, sources }: { text: string; sources: Source[] }) {
  const ids = new Set(sources.map((s) => s.id));
  const parts: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(CITATION)) {
    const id = m[2] ?? m[3];
    parts.push(text.slice(last, m.index));
    parts.push(
      ids.has(id) ? (
        <button
          key={m.index}
          onClick={() => openSource(id)}
          className="cite"
          title="Show the source text"
        >
          {m[0]}
        </button>
      ) : (
        <span key={m.index} className="font-mono text-[0.86em] font-medium">
          {m[0]}
        </span>
      ),
    );
    last = (m.index ?? 0) + m[0].length;
  }
  parts.push(text.slice(last));
  return <>{parts.map((p, i) => <Fragment key={i}>{p}</Fragment>)}</>;
}

function sourceIdFor(step: ReasoningStep, sources: Source[]): string | null {
  const label = step.citation ?? step.provision;
  const m = label.match(/(?:Art\.\s*(\d{1,2}))|(?:§\s*(1798\.[\d.]+?))(?:\(|$)|\b(W\d{1,2})\b/i);
  const id = m?.[1] ?? m?.[2] ?? m?.[3];
  if (id && sources.some((s) => s.id === id)) return id;
  const web = sources.find((s) => step.url && s.url === step.url);
  return web?.id ?? null;
}

// ---------------------------------------------------------------- pieces ----

function RiskGauge({ level }: { level: AnalysisResult["analysis"]["risk_level"] }) {
  const meta = RISK_META[level];
  return (
    <div>
      <p className="eyebrow">Risk</p>
      <p className={cn("display mt-1 text-3xl font-semibold", meta.text)}>{meta.label}</p>
      <div className="mt-2 flex gap-1" aria-hidden>
        {RISK_ORDER.map((r) => (
          <motion.span
            key={r}
            initial={{ scaleX: 0 }}
            animate={{ scaleX: 1 }}
            transition={{ delay: 0.3 + RISK_META[r].level * 0.09, duration: 0.4, ease: EASE }}
            className={cn("h-1.5 w-7 origin-left rounded-sm", RISK_META[r].level <= meta.level ? meta.dot : "bg-surface-3")}
          />
        ))}
      </div>
    </div>
  );
}

function Meter({ label, value, hint }: { label: string; value: number | null; hint?: string }) {
  const pct = value === null ? null : Math.round(value * 100);
  return (
    <div title={hint}>
      <p className="eyebrow">{label}</p>
      <p className="display mt-1 text-3xl font-semibold tabular-nums">{pct === null ? "—" : `${pct}%`}</p>
      <div className="mt-2 h-1.5 w-28 overflow-hidden rounded-sm bg-surface-3">
        <motion.div className="h-full rounded-sm bg-accent" initial={{ width: 0 }} animate={{ width: `${pct ?? 0}%` }} transition={{ delay: 0.35, duration: 0.9, ease: EASE }} />
      </div>
    </div>
  );
}

function GovernanceBanner({ r }: { r: AnalysisResult }) {
  const approved = r.governance.status === "auto_approved";
  return (
    <div className={cn("flex gap-3 rounded-sm border px-4 py-3", approved ? "border-ok/30 bg-ok-soft" : "border-warn/30 bg-warn-soft")}>
      {approved ? <ShieldCheck className="mt-0.5 size-5 shrink-0 text-ok" aria-hidden /> : <ShieldAlert className="mt-0.5 size-5 shrink-0 text-warn" aria-hidden />}
      <div className="min-w-0">
        <p className={cn("text-sm font-semibold", approved ? "text-ok" : "text-warn")}>
          {approved ? "Auto-approved" : "Human review required"}
        </p>
        <ul className="mt-0.5 space-y-0.5 text-[13px] text-ink/80">
          {r.governance.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function ProvisionChip({ step, sources }: { step: ReasoningStep; sources: Source[] }) {
  const status = step.status ? STATUS_META[step.status] : null;
  const id = sourceIdFor(step, sources);
  const Icon = status?.tone === "ok" ? CircleCheck : status?.tone === "bad" ? CircleAlert : TriangleAlert;
  const body = (
    <>
      <span className="font-mono text-[12.5px] font-semibold">{step.citation ?? step.provision}</span>
      {status && (
        <span className={cn("inline-flex items-center gap-1 text-[11px]", status.tone === "ok" ? "text-ok" : status.tone === "bad" ? "text-bad" : "text-warn")}>
          <Icon className="size-3" aria-hidden />
          {status.label}
        </span>
      )}
    </>
  );
  const cls = "press inline-flex items-center gap-2 rounded-sm border border-line-strong bg-surface px-2 py-1 hover:bg-accent-soft";
  if (id) {
    return (
      <button onClick={() => openSource(id)} className={cls} title={status?.hint}>
        {body}
      </button>
    );
  }
  return step.url ? (
    <a href={step.url} target="_blank" rel="noreferrer" className={cls} title={status?.hint}>
      {body}
    </a>
  ) : (
    <span className={cls} title={status?.hint}>
      {body}
    </span>
  );
}

const REASON_LABEL: Record<Source["reason"], { text: string; tone: "neutral" | "accent" | "warn" }> = {
  retrieved: { text: "retrieved", tone: "neutral" },
  "expert rule": { text: "expert rule", tone: "accent" },
  "looked up": { text: "looked up by agent", tone: "warn" },
  "web search": { text: "web", tone: "neutral" },
};

function SourceItem({ s }: { s: Source }) {
  const reason = REASON_LABEL[s.reason];
  return (
    <details id={`src-${s.id}`} className="group rounded-sm border border-line bg-surface transition-colors open:border-line-strong open:shadow-[var(--elev-1)]">
      <summary className="flex cursor-pointer items-center gap-3 rounded-sm px-3.5 py-2.5 transition-colors hover:bg-surface-2">
        <span className="w-[86px] shrink-0 font-mono text-[12.5px] font-semibold text-accent-text">{s.kind === "web" ? s.id : s.label}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13px] font-medium">{s.title || s.label}</span>
          <span className="block truncate text-[11px] text-faint">{s.kind === "web" ? s.label : s.chapter}</span>
        </span>
        <Badge tone={reason.tone} className="hidden sm:inline-flex">{reason.text}</Badge>
        <span aria-hidden className="text-faint transition-transform duration-300 group-open:rotate-90">›</span>
      </summary>
      <div className="border-t border-line px-4 pb-4 pt-3">
        {s.matched.length > 0 && (
          <p className="mb-2 text-[11px] text-faint">
            Excerpt: {s.matched.map((m) => m.replace(s.id, "")).join(", ")}
          </p>
        )}
        <p className="statute text-ink/90">{s.excerpt}</p>
        <a href={s.url} target="_blank" rel="noreferrer noopener" className="mt-3 inline-flex items-center gap-1 text-[12px] font-medium text-accent-text hover:underline">
          {s.kind === "web" ? "Open source" : "Official text"} <ExternalLink className="size-3" aria-hidden />
        </a>
      </div>
    </details>
  );
}

function ExportBar({ r }: { r: AnalysisResult }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(toMarkdown(r));
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      downloadText("compliance-analysis.md", toMarkdown(r));
    }
  };
  const stamp = new Date().toISOString().slice(0, 10);
  return (
    <div className="flex flex-wrap gap-1.5 print:hidden">
      <Button variant="ghost" onClick={copy} aria-label="Copy report as Markdown">
        {copied ? <Check className="size-4 text-ok" aria-hidden /> : <Copy className="size-4" aria-hidden />}
        <span className="hidden sm:inline" aria-live="polite">{copied ? "Copied" : "Copy"}</span>
      </Button>
      <Button variant="ghost" onClick={() => downloadText(`compliance-${r.domain.toLowerCase()}-${stamp}.md`, toMarkdown(r))} aria-label="Download report">
        <Download className="size-4" aria-hidden />
        <span className="hidden sm:inline">Download</span>
      </Button>
      <Button variant="ghost" onClick={() => window.print()} aria-label="Print or save as PDF">
        <Printer className="size-4" aria-hidden />
        <span className="hidden sm:inline">Print</span>
      </Button>
    </div>
  );
}

// ------------------------------------------------------------- analysis ----

function AnalysisMemo({ r, onNew }: { r: AnalysisResult; onNew: () => void }) {
  const a = r.analysis;
  const privacyCount = Object.values(r.privacy ?? {}).reduce((n, x) => n + x, 0);
  return (
    <motion.div variants={list(0.09, 0.05)} initial="hidden" animate="show" className="space-y-4">
      <motion.section variants={item} className="card overflow-hidden">
        <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-3">
          <div className="flex items-center gap-2">
            <Badge tone="accent">{domainName(r.domain)}</Badge>
            <h2 className="display text-[17px] font-semibold">Determination</h2>
          </div>
          <ExportBar r={r} />
        </div>
        <div className="space-y-5 p-5">
          <blockquote className="prose-serif border-l-2 border-line-strong pl-3 text-[15px] italic leading-relaxed text-muted">
            {r.query}
            {r.clarifications.length > 0 && (
              <ul className="mt-2 space-y-0.5">
                {r.clarifications.map((c) => (
                  <li key={c} className="text-[12px]">↳ {c}</li>
                ))}
              </ul>
            )}
          </blockquote>
          <div className="flex flex-wrap gap-x-10 gap-y-4">
            <RiskGauge level={a.risk_level} />
            <Meter label="Confidence" value={a.confidence} hint="The analyst's confidence that the sources support the conclusion." />
            <Meter label="Citations verified" value={r.validation.grounding} hint="Share of reasoning steps whose provision was verified against source text." />
          </div>
          <GovernanceBanner r={r} />
        </div>
      </motion.section>

      <motion.section variants={item} className="card p-5">
        <SectionTitle icon={<FileText />}>Summary</SectionTitle>
        <p className="prose-serif max-w-[68ch] text-[18px] leading-[1.65]">
          <CitedText text={a.summary} sources={r.sources} />
        </p>
        <p className="prose-serif mt-3 max-w-[68ch] text-[15px] leading-relaxed text-muted">
          <span className="font-medium text-ink">Why {RISK_META[a.risk_level].label.toLowerCase()} risk: </span>
          <CitedText text={a.risk_rationale} sources={r.sources} />
        </p>
      </motion.section>

      {a.recommended_actions.length > 0 && (
        <motion.section variants={item} className="card p-5">
          <SectionTitle icon={<ListChecks />}>Recommended actions</SectionTitle>
          <motion.ol variants={list(0.08, 0.1)} initial="hidden" whileInView="show" viewport={{ once: true }} className="space-y-2">
            {a.recommended_actions.map((action, i) => (
              <motion.li variants={item} key={i} className="prose-serif flex gap-3 text-[16px] leading-relaxed">
                <span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-sm bg-accent-soft font-mono text-[11px] font-semibold text-accent-text">{i + 1}</span>
                <span>
                  <CitedText text={action} sources={r.sources} />
                </span>
              </motion.li>
            ))}
          </motion.ol>
        </motion.section>
      )}

      <motion.section variants={item} className="card p-5">
        <SectionTitle icon={<Gavel />} aside={<span className="text-[11px] text-faint">fact → provision → application</span>}>
          Reasoning
        </SectionTitle>
        <motion.ol variants={list(0.12, 0.1)} initial="hidden" whileInView="show" viewport={{ once: true, margin: "-40px" }} className="space-y-3">
          {a.reasoning.map((step, i) => (
            <motion.li variants={item} key={i} className="relative rounded-sm border border-line bg-surface-2/50 p-3.5 transition-[border-color,background-color] duration-300 hover:border-line-strong hover:bg-surface-2">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <p className="text-[13px] text-muted">
                  <span className="mr-2 font-mono text-[11px] text-faint">{String(i + 1).padStart(2, "0")}</span>
                  {step.fact}
                </p>
                <ProvisionChip step={step} sources={r.sources} />
              </div>
              <p className="prose-serif mt-2 max-w-[68ch] text-[15.5px] leading-relaxed">{step.analysis}</p>
            </motion.li>
          ))}
        </motion.ol>
        {a.assumptions && (
          <div className="mt-4 rounded-sm border border-dashed border-line-strong px-3.5 py-3">
            <p className="eyebrow mb-1">Assumptions &amp; what would change this</p>
            <p className="text-[13px] leading-relaxed text-muted">{a.assumptions}</p>
          </div>
        )}
      </motion.section>

      <motion.section variants={item} className="card p-5">
        <SectionTitle icon={<ShieldCheck />} aside={r.model && <span className="truncate text-[11px] text-faint">{r.model}</span>}>
          Verification
        </SectionTitle>
        <ul className="grid gap-2 sm:grid-cols-2">
          {r.validation.checks.map((c) => (
            <li key={c.name} className="flex gap-2.5 rounded-sm bg-surface-2/60 px-3 py-2">
              {c.passed ? <CircleCheck className="mt-0.5 size-4 shrink-0 text-ok" aria-hidden /> : <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warn" aria-hidden />}
              <span>
                <span className="block text-[13px] font-medium">{c.name}</span>
                <span className="block text-[12px] text-muted">{c.detail}</span>
              </span>
            </li>
          ))}
          <li className="flex gap-2.5 rounded-sm bg-surface-2/60 px-3 py-2">
            <Lock className="mt-0.5 size-4 shrink-0 text-ok" aria-hidden />
            <span>
              <span className="block text-[13px] font-medium">Personal data minimised</span>
              <span className="block text-[12px] text-muted">
                {privacyCount ? `${privacyCount} identifier${privacyCount > 1 ? "s" : ""} redacted before analysis.` : "No identifiers detected in the scenario."}
              </span>
            </span>
          </li>
          <li className="flex gap-2.5 rounded-sm bg-surface-2/60 px-3 py-2">
            <RotateCcw className="mt-0.5 size-4 shrink-0 text-faint" aria-hidden />
            <span>
              <span className="block text-[13px] font-medium">
                {r.validation.attempts} analysis pass{r.validation.attempts > 1 ? "es" : ""}
              </span>
              <span className="block text-[12px] text-muted">
                {r.validation.attempts > 1 ? "Revised after the validator flagged issues." : "Passed validation first time."}
              </span>
            </span>
          </li>
        </ul>
        {r.validation.issues.length > 0 && (
          <div className="mt-3 rounded-sm border border-warn/30 bg-warn-soft px-3 py-2 text-[12px] text-ink/80">
            <p className="font-medium text-warn">Unresolved after {r.validation.attempts} attempts</p>
            <ul className="mt-1 list-disc space-y-0.5 pl-4">
              {r.validation.issues.map((issue) => (
                <li key={issue}>{issue}</li>
              ))}
            </ul>
          </div>
        )}
      </motion.section>

      <motion.section variants={item} className="card p-5">
        <SectionTitle icon={<BookOpen />} aside={<span className="text-[11px] text-faint">{r.sources.length} sources given to the analyst</span>}>
          Sources
        </SectionTitle>
        <div className="space-y-2">
          {r.sources.map((s) => (
            <SourceItem key={s.id} s={s} />
          ))}
          {!r.sources.length && <p className="text-sm text-muted">No sources were retrieved for this analysis.</p>}
        </div>
      </motion.section>

      <motion.p variants={item} className="px-1 text-center text-[11px] text-faint">
        Decision support, not legal advice. Verify conclusions with qualified counsel before acting.
      </motion.p>
      <motion.div variants={item} className="flex justify-center print:hidden">
        <Button onClick={onNew}>
          <Plus className="size-4" aria-hidden /> New analysis
        </Button>
      </motion.div>
    </motion.div>
  );
}

// --------------------------------------------------------------- others ----

function Notice({ icon, tone, title, children }: { icon: ReactNode; tone: "neutral" | "bad"; title: string; children: ReactNode }) {
  return (
    <section className={cn("card overflow-hidden", tone === "bad" && "border-bad/30")}>
      <div className={cn("flex items-start gap-3 px-5 py-4", tone === "bad" ? "bg-bad-soft/60" : "bg-surface-2/60")}>
        <span className={cn("mt-0.5 [&>svg]:size-5", tone === "bad" ? "text-bad" : "text-accent")}>{icon}</span>
        <h2 className="display text-[18px] font-semibold">{title}</h2>
      </div>
      <div className="px-5 py-4 text-[14px] leading-relaxed">{children}</div>
    </section>
  );
}

function ChatReply({ r }: { r: ChatResult }) {
  return (
    <Notice icon={<MessageSquare />} tone="neutral" title="Compliance Analyst">
      <p className="whitespace-pre-line">{r.message}</p>
    </Notice>
  );
}

function BlockedNotice({ r }: { r: BlockedResult }) {
  return (
    <Notice icon={<Ban />} tone="bad" title="Request declined">
      <p>{r.message}</p>
      <p className="mt-3 text-[13px] font-medium">I can help you instead to:</p>
      <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[13px] text-muted">
        {r.alternatives.map((alt) => (
          <li key={alt}>{alt}</li>
        ))}
      </ul>
    </Notice>
  );
}

function ErrorNotice({ r, onRetry }: { r: ErrorResult; onRetry?: () => void }) {
  return (
    <Notice icon={<CircleAlert />} tone="bad" title="The analysis couldn't be completed">
      <p>{r.message}</p>
      {r.detail && (
        <details className="mt-3 text-[12px] text-muted">
          <summary className="cursor-pointer text-faint hover:text-ink">Technical details</summary>
          <p className="mt-1 break-words font-mono">{r.detail}</p>
        </details>
      )}
      {onRetry && (
        <Button className="mt-4" onClick={onRetry}>
          <RotateCcw className="size-4" aria-hidden /> Try again
        </Button>
      )}
    </Notice>
  );
}

export function ResultView({ result, onRetry, onNew }: { result: Result; onRetry?: () => void; onNew: () => void }) {
  return (
    <div>
      {result.type === "analysis" && <AnalysisMemo r={result} onNew={onNew} />}
      {result.type === "chat" && <ChatReply r={result} />}
      {result.type === "blocked" && <BlockedNotice r={result} />}
      {result.type === "error" && <ErrorNotice r={result} onRetry={onRetry} />}
    </div>
  );
}

export function WorkingSkeleton({ label }: { label: string }) {
  return (
    <div className="space-y-4" aria-busy="true">
      <div className="card p-5">
        <div className="flex items-center gap-3">
          <span aria-hidden className="relative flex size-2.5">
            <span className="absolute inline-flex size-full animate-ping rounded-full bg-accent opacity-60" />
            <span className="relative inline-flex size-2.5 rounded-full bg-accent" />
          </span>
          <AnimatePresence mode="wait" initial={false}>
            <motion.p key={label} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.18 }} className="prose-serif text-[17px] italic">
              {label}
            </motion.p>
          </AnimatePresence>
        </div>
        <div className="mt-5 flex gap-10">
          {[0, 1, 2].map((i) => (
            <div key={i} className="space-y-2">
              <div className="h-2.5 w-16 shimmer rounded-sm" />
              <div className="h-6 w-20 shimmer rounded-sm" />
            </div>
          ))}
        </div>
      </div>
      <div className="card space-y-2.5 p-5">
        {[92, 100, 85, 60].map((w, i) => (
          <div key={i} className="h-3 shimmer rounded-sm" style={{ width: `${w}%` }} />
        ))}
      </div>
    </div>
  );
}
