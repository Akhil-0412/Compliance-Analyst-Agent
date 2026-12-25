"use client";

import { useCallback, useReducer, useRef } from "react";
import { resumeAnalysis, startAnalysis } from "@/lib/api";
import type { ClarificationQuestion, Domain, Result, StepStatus, StreamEvent } from "@/types/api";

export interface StepEntry {
  key: string;
  node: string;
  label: string;
  status: StepStatus;
  ms?: number;
  details: string[];
}

export type Phase = "idle" | "running" | "clarifying" | "done";

export interface SessionState {
  phase: Phase;
  query: string;
  domain: Domain;
  threadId: string | null;
  steps: StepEntry[];
  clarification: { reason: string; questions: ClarificationQuestion[] } | null;
  result: Result | null;
  startedAt: number | null;
  finishedAt: number | null;
}

type Action =
  | { type: "start"; query: string; domain: Domain }
  | { type: "resume" }
  | { type: "event"; event: StreamEvent }
  | { type: "fail"; message: string }
  | { type: "restore"; query: string; domain: Domain; result: Result }
  | { type: "reset" };

const initial: SessionState = {
  phase: "idle",
  query: "",
  domain: "GDPR",
  threadId: null,
  steps: [],
  clarification: null,
  result: null,
  startedAt: null,
  finishedAt: null,
};

function lastIndex<T>(items: T[], predicate: (item: T) => boolean): number {
  for (let i = items.length - 1; i >= 0; i--) if (predicate(items[i])) return i;
  return -1;
}

function settleRunning(steps: StepEntry[], status: StepStatus): StepEntry[] {
  return steps.map((s) => (s.status === "running" ? { ...s, status } : s));
}

function applyEvent(state: SessionState, e: StreamEvent): SessionState {
  switch (e.type) {
    case "session":
      return { ...state, threadId: e.thread_id };
    case "step": {
      if (e.status === "running") {
        // A paused step (waiting for the user) resumes in place rather than appearing twice.
        const paused = lastIndex(state.steps, (s) => s.node === e.node && s.status === "waiting");
        if (paused !== -1) {
          const steps = state.steps.slice();
          steps[paused] = { ...steps[paused], status: "running" };
          return { ...state, steps };
        }
        const n = state.steps.filter((s) => s.node === e.node).length;
        return { ...state, steps: [...state.steps, { key: `${e.node}-${n}`, node: e.node, label: e.label, status: "running", details: [] }] };
      }
      const idx = lastIndex(state.steps, (s) => s.node === e.node && s.status === "running");
      if (idx === -1) {
        const n = state.steps.filter((s) => s.node === e.node).length;
        return { ...state, steps: [...state.steps, { key: `${e.node}-${n}`, node: e.node, label: e.label, status: e.status, ms: e.ms, details: [] }] };
      }
      const steps = state.steps.slice();
      steps[idx] = { ...steps[idx], status: e.status, ms: e.ms };
      return { ...state, steps };
    }
    case "detail": {
      const idx = lastIndex(state.steps, (s) => s.node === e.node);
      if (idx === -1) return state;
      const steps = state.steps.slice();
      steps[idx] = { ...steps[idx], details: [...steps[idx].details, e.text] };
      return { ...state, steps };
    }
    case "clarification":
      return { ...state, phase: "clarifying", threadId: e.thread_id, clarification: { reason: e.reason, questions: e.questions } };
    case "result":
      return { ...state, phase: "done", result: e.result, finishedAt: Date.now(), steps: settleRunning(state.steps, e.result.type === "error" ? "error" : "done") };
    case "error":
      return { ...state, phase: "done", result: { type: "error", message: e.message }, finishedAt: Date.now(), steps: settleRunning(state.steps, "error") };
    case "done":
      if (state.phase !== "running") return state;
      return { ...state, phase: "done", finishedAt: Date.now(), result: state.result ?? { type: "error", message: "The analysis ended unexpectedly." } };
  }
}

function reducer(state: SessionState, action: Action): SessionState {
  switch (action.type) {
    case "start":
      return { ...initial, phase: "running", query: action.query, domain: action.domain, startedAt: Date.now() };
    case "resume":
      return { ...state, phase: "running", clarification: null };
    case "event":
      return applyEvent(state, action.event);
    case "fail":
      return {
        ...state,
        phase: "done",
        clarification: null,
        finishedAt: Date.now(),
        steps: settleRunning(state.steps, "error"),
        result: { type: "error", message: action.message },
      };
    case "restore":
      return { ...initial, phase: "done", query: action.query, domain: action.domain, result: action.result };
    case "reset":
      return { ...initial, domain: state.domain };
  }
}

/**
 * Drives one analysis session: streaming, clarification round-trips and cancellation.
 * `onResult` fires once per completed analysis (used to record history).
 */
export function useAnalysis(onResult?: (query: string, domain: Domain, result: Result) => void) {
  const [state, dispatch] = useReducer(reducer, initial);
  const controller = useRef<AbortController | null>(null);

  const run = useCallback(
    async (query: string, domain: Domain, call: (onEvent: (e: StreamEvent) => void, signal: AbortSignal) => Promise<void>) => {
      controller.current?.abort();
      const ctrl = new AbortController();
      controller.current = ctrl;
      try {
        await call((event) => {
          dispatch({ type: "event", event });
          if (event.type === "result") onResult?.(query, domain, event.result);
        }, ctrl.signal);
        // A stream that closes silently must not leave the spinner running (no-op once a result/clarification arrived).
        if (controller.current === ctrl && !ctrl.signal.aborted) dispatch({ type: "event", event: { type: "done" } });
      } catch (err) {
        if (controller.current !== ctrl) return; // superseded by reset/restore/a newer run
        if (ctrl.signal.aborted) dispatch({ type: "fail", message: "Analysis cancelled." });
        else dispatch({ type: "fail", message: err instanceof Error ? err.message : "Something went wrong." });
      }
    },
    [onResult],
  );

  const analyze = useCallback(
    (query: string, domain: Domain) => {
      dispatch({ type: "start", query, domain });
      return run(query, domain, (onEvent, signal) => startAnalysis(query, domain, onEvent, signal));
    },
    [run],
  );

  const answer = useCallback(
    (answers: string[], skip: boolean) => {
      if (!state.threadId) return;
      const threadId = state.threadId;
      dispatch({ type: "resume" });
      return run(state.query, state.domain, (onEvent, signal) => resumeAnalysis(threadId, answers, skip, onEvent, signal));
    },
    [run, state.threadId, state.query, state.domain],
  );

  const cancel = useCallback(() => controller.current?.abort(), []);
  const reset = useCallback(() => {
    controller.current?.abort();
    controller.current = null;
    dispatch({ type: "reset" });
  }, []);
  const restore = useCallback((query: string, domain: Domain, result: Result) => {
    controller.current?.abort();
    controller.current = null;
    dispatch({ type: "restore", query, domain, result });
  }, []);

  return { state, analyze, answer, cancel, reset, restore };
}
