"use client";

import { History, Trash2 } from "lucide-react";
import type { HistoryItem } from "@/lib/history";
import { RISK_META, relativeTime } from "@/lib/format";
import { SectionTitle, cn } from "@/components/ui";

function Marker({ item }: { item: HistoryItem }) {
  const r = item.result;
  if (r.type === "analysis") {
    const risk = RISK_META[r.analysis.risk_level];
    return <span className={cn("size-2 shrink-0 rounded-full", risk.dot)} title={`${risk.label} risk`} role="img" aria-label={`${risk.label} risk`} />;
  }
  return <span className={cn("size-2 shrink-0 rounded-full", r.type === "blocked" ? "bg-bad" : "bg-line-strong")} />;
}

export function HistoryPanel({ items, onOpen, onClear }: { items: HistoryItem[]; onOpen: (item: HistoryItem) => void; onClear: () => void }) {
  if (!items.length) return null;
  return (
    <div className="card p-4">
      <SectionTitle
        icon={<History />}
        aside={
          <button onClick={onClear} className="flex items-center gap-1 text-[11px] text-faint hover:text-bad" aria-label="Clear history">
            <Trash2 className="size-3" aria-hidden /> Clear
          </button>
        }
      >
        Recent
      </SectionTitle>
      <ul className="-mx-2 space-y-0.5">
        {items.slice(0, 8).map((item) => (
          <li key={item.id}>
            <button
              onClick={() => onOpen(item)}
              className="flex w-full items-center gap-2.5 rounded-sm px-2 py-1.5 text-left transition-[background-color,transform] duration-200 hover:translate-x-0.5 hover:bg-surface-2 active:scale-[0.99]"
            >
              <Marker item={item} />
              <span className="min-w-0 flex-1 truncate text-[13px] text-muted">{item.query}</span>
              <span className="shrink-0 font-mono text-[10px] font-medium text-faint">{item.domain}</span>
              <span className="w-12 shrink-0 text-right text-[10px] text-faint">{relativeTime(item.at)}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
