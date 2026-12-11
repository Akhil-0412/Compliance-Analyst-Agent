"use client";

import { AnimatePresence, motion } from "framer-motion";
import { CircleCheck, CirclePause, CircleX, LoaderCircle, Workflow } from "lucide-react";
import { useEffect, useState } from "react";
import { formatMs } from "@/lib/format";
import type { StepEntry } from "@/lib/useAnalysis";
import { SectionTitle, cn } from "@/components/ui";

function StatusIcon({ status }: { status: StepEntry["status"] }) {
  if (status === "running") return <LoaderCircle className="size-4 animate-spin text-accent" aria-hidden />;
  if (status === "waiting") return <CirclePause className="size-4 text-warn" aria-hidden />;
  if (status === "error") return <CircleX className="size-4 text-bad" aria-hidden />;
  return <CircleCheck className="size-4 text-ok" aria-hidden />;
}

function Elapsed({ since, until }: { since: number; until: number | null }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (until) return;
    const id = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(id);
  }, [until]);
  return <span className="tabular-nums">{(((until ?? now) - since) / 1000).toFixed(1)} s</span>;
}

export function Pipeline({ steps, startedAt, finishedAt }: { steps: StepEntry[]; startedAt: number | null; finishedAt: number | null }) {
  const attempts: Record<string, number> = {};
  return (
    <div className="card p-4">
      <SectionTitle
        icon={<Workflow />}
        aside={startedAt && <span className="font-mono text-xs text-faint"><Elapsed since={startedAt} until={finishedAt} /></span>}
      >
        Agent trace
      </SectionTitle>
      <ol className="relative space-y-0.5" >
        <AnimatePresence initial={false}>
          {steps.map((step, i) => {
            attempts[step.node] = (attempts[step.node] ?? 0) + 1;
            const repeat = attempts[step.node] > 1 && step.node === "analyze" ? ` · attempt ${attempts[step.node]}` : "";
            return (
              <motion.li
                key={step.key}
                initial={{ y: -4 }}
                animate={{ y: 0 }}
                transition={{ duration: 0.18 }}
                className="relative flex gap-3 pb-2"
              >
                {i < steps.length - 1 && <span className="absolute left-[7.5px] top-5 h-[calc(100%-12px)] w-px bg-line" aria-hidden />}
                <span className="relative z-10 mt-0.5 rounded-full bg-surface"><span className="sr-only">{step.status}: </span>
                  <StatusIcon status={step.status} />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-2">
                    <span className={cn("text-[13px] font-medium", step.status === "running" ? "text-ink" : "text-ink/90")}>
                      {step.label}
                      {repeat && <span className="font-normal text-warn">{repeat}</span>}
                    </span>
                    <span className="shrink-0 text-[11px] tabular-nums text-faint">{step.status !== "running" && formatMs(step.ms)}</span>
                  </div>
                  {step.details.map((d, j) => (
                    <p key={j} className="mt-0.5 text-[12px] leading-snug text-muted break-words">
                      {d}
                    </p>
                  ))}
                </div>
              </motion.li>
            );
          })}
        </AnimatePresence>
      </ol>
    </div>
  );
}
