"use client";

import { motion } from "framer-motion";
import { CircleHelp, SkipForward } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ClarificationQuestion } from "@/types/api";
import { Button, cn } from "@/components/ui";

const QUICK = ["Yes", "No", "Not sure"];

interface Props {
  reason: string;
  questions: ClarificationQuestion[];
  onSubmit: (answers: string[]) => void;
  onSkip: () => void;
}

export function Clarification({ reason, questions, onSubmit, onSkip }: Props) {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [extra, setExtra] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []); // move focus to the new question set
  const set = (id: string, value: string) => setAnswers((a) => ({ ...a, [id]: value }));

  const answered = questions.filter((q) => answers[q.id]?.trim());
  const submit = () =>
    onSubmit([
      ...answered.map((q) => `${q.text} — ${answers[q.id].trim()}`),
      ...(extra.trim() ? [`Additional context: ${extra.trim()}`] : []),
    ]);

  return (
    <motion.section
      initial={{ y: 8 }}
      animate={{ y: 0 }}
      className="card overflow-hidden"
      aria-labelledby="clarify-title"
    >
      <div className="border-b border-line bg-warn-soft/60 px-5 py-4">
        <div className="flex items-start gap-3">
          <CircleHelp className="mt-0.5 size-5 shrink-0 text-warn" aria-hidden />
          <div>
            <h2 id="clarify-title" ref={heading} tabIndex={-1} className="display text-[19px] font-semibold">A few facts would change the answer</h2>
            <p className="mt-1 text-sm text-muted">{reason}</p>
          </div>
        </div>
      </div>

      <form
        className="space-y-5 p-5"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        {questions.map((q, i) => (
          <fieldset key={q.id}>
            <legend className="mb-2 flex gap-2 text-sm font-medium">
              <span className="grid size-5 shrink-0 place-items-center rounded-sm bg-surface-2 font-mono text-[11px] text-muted">{i + 1}</span>
              {q.text}
            </legend>
            <div className="flex flex-wrap items-center gap-2 pl-7">
              {QUICK.map((option) => (
                <button
                  type="button"
                  key={option}
                  onClick={() => set(q.id, answers[q.id] === option ? "" : option)}
                  aria-pressed={answers[q.id] === option}
                  className={cn(
                    "rounded-sm border px-3 py-1 text-[13px] transition-colors",
                    answers[q.id] === option ? "border-accent bg-accent-soft text-accent-text" : "border-line text-muted hover:border-line-strong hover:text-ink",
                  )}
                >
                  {option}
                </button>
              ))}
              <input
                value={QUICK.includes(answers[q.id] ?? "") ? "" : (answers[q.id] ?? "")}
                onChange={(e) => set(q.id, e.target.value)}
                placeholder="or type an answer…" name={`answer-${q.id}`} autoComplete="off"
                aria-label={`Answer to: ${q.text}`}
                className="min-w-[180px] flex-1 rounded-sm border border-line bg-surface px-2.5 py-1 text-[13px] placeholder:text-faint focus-visible:border-accent"
              />
            </div>
          </fieldset>
        ))}

        <div>
          <label htmlFor="extra" className="mb-1.5 block text-sm font-medium">
            Anything else relevant? <span className="font-normal text-faint">(optional)</span>
          </label>
          <textarea
            id="extra"
            value={extra}
            onChange={(e) => setExtra(e.target.value)}
            rows={2}
            className="w-full resize-y rounded-sm border border-line bg-surface px-3 py-2 text-sm placeholder:text-faint focus-visible:border-accent"
            name="extra" autoComplete="off" placeholder="e.g. the recipient confirmed deletion within an hour…"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
          <Button type="button" variant="ghost" onClick={onSkip}>
            <SkipForward className="size-4" aria-hidden /> Skip — analyse with stated assumptions
          </Button>
          <Button type="submit" variant="primary" disabled={!answered.length && !extra.trim()}>
            Continue analysis
          </Button>
        </div>
      </form>
    </motion.section>
  );
}
