"use client";

import { History, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import type { HistoryItem } from "@/lib/history";
import { RISK_META, relativeTime } from "@/lib/format";
import { SectionTitle, cn } from "@/components/ui";

function Meta({ item }: { item: HistoryItem }) {
  const r = item.result;
  const risk = r.type === "analysis" ? RISK_META[r.analysis.risk_level] : null;
  const label = risk ? `${risk.label} risk` : r.type === "blocked" ? "Declined" : r.type === "chat" ? "Reply" : "Error";
  return (
    <span className="mt-1 flex flex-wrap items-center gap-x-2.5 text-[11px] text-faint">
      <span className="font-mono font-medium">{item.domain}</span>
      <span className="flex items-center gap-1">
        <span aria-hidden className={cn("size-2 rounded-full", risk ? risk.dot : r.type === "blocked" ? "bg-bad" : "bg-line-strong")} />
        {label}
      </span>
      {r.type === "analysis" && r.governance.status === "review_required" && <span className="font-medium text-warn">Review required</span>}
      <span className="ml-auto">{relativeTime(item.at)}</span>
    </span>
  );
}

export function HistoryPanel({ items, onOpen, onClear }: { items: HistoryItem[]; onOpen: (item: HistoryItem) => void; onClear: () => void }) {
  const [confirming, setConfirming] = useState(false);
  useEffect(() => {
    if (!confirming) return;
    const id = setTimeout(() => setConfirming(false), 4000);
    return () => clearTimeout(id);
  }, [confirming]);
  if (!items.length) return null;
  return (
    <div className="card p-4">
      <SectionTitle
        icon={<History />}
        aside={
          <button
            onClick={() => {
              if (confirming) onClear();
              setConfirming(!confirming);
            }}
            onBlur={() => setConfirming(false)}
            className={cn("flex min-h-8 items-center gap-1 rounded-sm px-2 text-xs hover:text-bad", confirming ? "bg-bad-soft font-medium text-bad" : "text-faint")}
            aria-label={confirming ? "Confirm clear history" : "Clear history"}
          >
            <Trash2 className="size-3" aria-hidden /> {confirming ? "Confirm clear" : "Clear"}
          </button>
        }
      >
        Recent
      </SectionTitle>
      <ul className="-mx-2 divide-y divide-line">
        {items.slice(0, 8).map((item) => (
          <li key={item.id}>
            <button onClick={() => onOpen(item)} className="block w-full rounded-sm px-2 py-2 text-left transition-colors hover:bg-surface-2">
              <span className="line-clamp-2 text-[13px] leading-snug text-ink [overflow-wrap:anywhere]">{item.query}</span>
              <Meta item={item} />
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
