"use client";

import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { Clarification } from "@/components/Clarification";
import { Composer } from "@/components/Composer";
import { EmptyState } from "@/components/EmptyState";
import { Header } from "@/components/Header";
import { HistoryPanel } from "@/components/HistoryPanel";
import { stage } from "@/components/motion";
import { Pipeline } from "@/components/Pipeline";
import { ResultView, WorkingSkeleton } from "@/components/ResultView";
import { getHealth } from "@/lib/api";
import { type HistoryItem, loadHistory, saveHistory } from "@/lib/history";
import { useAnalysis } from "@/lib/useAnalysis";
import { cn } from "@/components/ui";
import type { Domain, Health, Result } from "@/types/api";

const WIDE = "(min-width: 1024px)"; // Tailwind lg
const subscribeWide = (onChange: () => void) => {
  const media = window.matchMedia(WIDE);
  media.addEventListener("change", onChange);
  return () => media.removeEventListener("change", onChange);
};

export default function Home() {
  const [query, setQuery] = useState("");
  const [domain, setDomain] = useState<Domain>("GDPR");
  const [health, setHealth] = useState<Health | null>(null);
  const [offline, setOffline] = useState(false);
  const [history, setHistory] = useState<HistoryItem[]>([]);

  const refreshHealth = useCallback((signal?: AbortSignal) => {
    getHealth(signal)
      .then((h) => {
        setHealth(h);
        setOffline(false);
      })
      .catch(() => !signal?.aborted && setOffline(true));
  }, []);

  useEffect(() => {
    setHistory(loadHistory()); // eslint-disable-line react-hooks/set-state-in-effect -- browser-only storage
    const ctrl = new AbortController();
    refreshHealth(ctrl.signal);
    return () => ctrl.abort();
  }, [refreshHealth]);

  const record = useCallback((q: string, d: Domain, result: Result) => {
    refreshHealth(); // the status pill then shows the model that actually answered
    if (result.type === "error") return;
    // Store the server-redacted scenario, so history never keeps identifiers the user typed.
    const query = result.query ?? q;
    setHistory((prev) => {
      const next = [{ id: crypto.randomUUID(), query, domain: d, at: Date.now(), result }, ...prev].slice(0, 25);
      saveHistory(next);
      return next;
    });
  }, [refreshHealth]);

  const { state, analyze, answer, cancel, reset, restore } = useAnalysis(record);
  const busy = state.phase === "running";

  const submit = () => {
    if (query.trim().length >= 3 && !busy) analyze(query.trim(), domain);
  };
  const startOver = () => {
    reset();
    setQuery("");
  };
  const open = (item: HistoryItem) => {
    setDomain(item.domain);
    setQuery(item.query);
    restore(item.query, item.domain, item.result);
  };

  const running = state.steps.findLast((s) => s.status === "running");
  const idle = state.phase === "idle";
  const wide = useSyncExternalStore(subscribeWide, () => window.matchMedia(WIDE).matches, () => false);
  const traceBelow = !wide && state.phase === "done";
  const historyBelow = !wide && !idle;

  const trace = (
    <AnimatePresence initial={false}>
      {state.steps.length > 0 && <Pipeline key="trace" steps={state.steps} startedAt={state.startedAt} finishedAt={state.finishedAt} />}
    </AnimatePresence>
  );
  const recent = history.length > 0 && (
    <HistoryPanel
      items={history}
      onOpen={open}
      onClear={() => {
        setHistory([]);
        saveHistory([]);
      }}
    />
  );

  return (
    <MotionConfig reducedMotion="user">
      <div className="min-h-dvh">
        <Header health={health} offline={offline} onHome={startOver} />
        {offline && (
          <p role="alert" className="border-b border-bad/40 bg-bad-soft px-4 py-2 text-center text-sm font-medium text-bad print:hidden">
            The analysis service is not reachable, so new analyses will fail. Saved results still open.
          </p>
        )}
        {/* The rail narrows once an answer needs room for its margin. On phones the finished trace and history are rendered after the answer, so focus order matches what is seen. */}
        <main
          id="main"
          className={cn(
            "mx-auto flex max-w-[1500px] flex-col gap-5 px-4 py-5 sm:px-6 lg:grid lg:items-start lg:gap-6 lg:py-7",
            idle ? "lg:grid-cols-[minmax(340px,400px)_minmax(0,1fr)]" : "lg:grid-cols-[minmax(340px,400px)_minmax(0,1fr)] xl:grid-cols-[300px_minmax(0,1fr)]",
          )}
        >
          <div
            className={cn(
              "flex min-w-0 flex-col gap-4 print:hidden *:shrink-0",
              !idle && "scrollbar-thin lg:sticky lg:top-20 lg:max-h-[calc(100dvh-6rem)] lg:self-start lg:overflow-y-auto lg:p-1",
            )}
          >
            <Composer
              query={query}
              domain={domain}
              busy={busy}
              compact={!idle}
              onQuery={setQuery}
              onDomain={setDomain}
              onSubmit={submit}
              onCancel={cancel}
            />
            {!traceBelow && trace}
            {!historyBelow && recent}
          </div>

          <section className="min-w-0" aria-label="Analysis">
            <p className="sr-only" role="status" aria-live="polite">
              {state.phase === "running" ? (running ? `${running.label}…` : "Starting analysis…") : state.phase === "clarifying" ? "More information needed." : state.phase === "done" ? (state.result?.type === "error" ? "The analysis couldn't be completed." : "Analysis complete.") : ""}
            </p>
            <AnimatePresence mode="wait" initial={false}>
              <motion.div key={state.phase === "clarifying" ? `c-${state.threadId}` : state.phase} variants={stage} initial="initial" animate="animate" exit="exit">
                {state.phase === "idle" && <EmptyState health={health} />}
                {state.phase === "running" && <WorkingSkeleton label={running ? `${running.label}…` : "Starting analysis…"} />}
                {state.phase === "clarifying" && state.clarification && (
                  <Clarification
                    reason={state.clarification.reason}
                    questions={state.clarification.questions}
                    onSubmit={(answers) => answer(answers, false)}
                    onSkip={() => answer([], true)}
                  />
                )}
                {state.phase === "done" && state.result && (
                  <ResultView
                    result={state.result}
                    onNew={startOver}
                    onRetry={state.query ? () => analyze(state.query, state.domain) : undefined}
                  />
                )}
              </motion.div>
            </AnimatePresence>
          </section>
          {(traceBelow || historyBelow) && (
            <div className="flex min-w-0 flex-col gap-4 print:hidden">
              {traceBelow && trace}
              {historyBelow && recent}
            </div>
          )}
        </main>
      </div>
    </MotionConfig>
  );
}
