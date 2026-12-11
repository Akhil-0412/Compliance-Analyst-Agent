"use client";

import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import { useCallback, useEffect, useState } from "react";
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
import type { Domain, Health, Result } from "@/types/api";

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

  return (
    <MotionConfig reducedMotion="user">
      <div className="min-h-dvh">
        <Header health={health} offline={offline} onHome={startOver} />
        <main id="main" className="mx-auto grid max-w-[1440px] grid-cols-1 gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[minmax(340px,400px)_minmax(0,1fr)]">
          <aside className="min-w-0 space-y-4 lg:sticky lg:top-20 lg:max-h-[calc(100dvh-6rem)] lg:self-start lg:overflow-y-auto lg:pb-4 scrollbar-thin print:hidden">
            <Composer
              query={query}
              domain={domain}
              busy={busy}
              onQuery={setQuery}
              onDomain={setDomain}
              onSubmit={submit}
              onCancel={cancel}
            />
            <AnimatePresence initial={false}>
              {state.steps.length > 0 && <Pipeline key="trace" steps={state.steps} startedAt={state.startedAt} finishedAt={state.finishedAt} />}
            </AnimatePresence>
            <HistoryPanel
              items={history}
              onOpen={open}
              onClear={() => {
                setHistory([]);
                saveHistory([]);
              }}
            />
          </aside>

          <section className="min-w-0" aria-label="Analysis">
            <p className="sr-only" role="status" aria-live="polite">
              {state.phase === "running" ? (running ? `${running.label}…` : "Starting analysis…") : state.phase === "clarifying" ? "More information needed." : state.phase === "done" ? "Analysis complete." : ""}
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
        </main>
      </div>
    </MotionConfig>
  );
}
