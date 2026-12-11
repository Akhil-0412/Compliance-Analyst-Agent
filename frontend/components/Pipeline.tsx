"use client";

import { AnimatePresence, motion } from "framer-motion";
import { CircleCheck, CirclePause, CircleX, LoaderCircle, Workflow } from "lucide-react";
import { useEffect, useState } from "react";
import { formatMs } from "@/lib/format";
import type { StepEntry } from "@/lib/useAnalysis";
import { SectionTitle, cn } from "@/components/ui";
import { EASE } from "@/components/motion";

function StatusIcon({ status }: { status: StepEntry["status"] }) {
  // Each status swaps in with a small pop, so a node visibly "completes".
  const icon =
    status === "running" ? <LoaderCircle className="size-4 animate-spin text-accent" aria-hidden /> :
    status === "waiting" ? <CirclePause className="size-4 text-warn" aria-hidden /> :
    status === "error" ? <CircleX className="size-4 text-bad" aria-hidden /> :
    <CircleCheck className="size-4 text-ok" aria-hidden />;
  return (
    <AnimatePresence mode="popLayout" initial={false}>
      <motion.span
        key={status}
        className="relative grid"
        initial={{ scale: 0.4, opacity: 0, rotate: -40 }}
        animate={{ scale: 1, opacity: 1, rotate: 0 }}
        exit={{ scale: 0.6, opacity: 0 }}
        transition={{ type: "spring", stiffness: 500, damping: 22 }}
      >
        {status === "running" && <span aria-hidden className="absolute inset-0 animate-ping rounded-full bg-accent/25" />}
        {icon}
      </motion.span>
    </AnimatePresence>
  );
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
  const live = finishedAt === null && startedAt !== null;
  return (
    <motion.div layout="position" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: EASE }} className="card relative overflow-hidden p-4">
      <div aria-hidden className="absolute inset-x-0 top-0 h-[2px] overflow-hidden">
        {live ? (
          <motion.div className="h-full w-1/3 bg-accent" animate={{ x: ["-100%", "300%"] }} transition={{ duration: 1.4, repeat: Infinity, ease: "easeInOut" }} />
        ) : (
          <motion.div className="h-full bg-accent" initial={{ width: 0 }} animate={{ width: "100%" }} transition={{ duration: 0.6, ease: EASE }} />
        )}
      </div>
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
                layout="position"
                initial={{ opacity: 0, x: -8, height: 0 }}
                animate={{ opacity: 1, x: 0, height: "auto" }}
                transition={{ duration: 0.35, ease: EASE }}
                className="relative flex gap-3 pb-2"
              >
                {i < steps.length - 1 && (
                  <motion.span
                    aria-hidden
                    className="absolute left-[7.5px] top-5 h-[calc(100%-12px)] w-px origin-top bg-line-strong/70"
                    initial={{ scaleY: 0 }}
                    animate={{ scaleY: 1 }}
                    transition={{ duration: 0.4, ease: EASE }}
                  />
                )}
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
    </motion.div>
  );
}
