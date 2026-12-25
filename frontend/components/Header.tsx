"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import type { Health } from "@/types/api";
import { cn } from "@/components/ui";

type ThemeChoice = "system" | "light" | "dark";
const NEXT: Record<ThemeChoice, ThemeChoice> = { system: "light", light: "dark", dark: "system" };

function applyTheme(choice: ThemeChoice) {
  const dark = choice === "dark" || (choice === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}

function readTheme(): ThemeChoice {
  try {
    const saved = window.localStorage.getItem("theme");
    return saved === "light" || saved === "dark" ? saved : "system";
  } catch {
    return "system";
  }
}

function ThemeToggle() {
  const [choice, setChoice] = useState<ThemeChoice>("system");

  useEffect(() => {
    // Sync with the value the pre-paint script applied; follow OS changes in "system" mode.
    const saved = readTheme();
    setChoice(saved); // eslint-disable-line react-hooks/set-state-in-effect -- client-only preference
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => readTheme() === "system" && applyTheme("system");
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, []);

  const cycle = () => {
    const next = NEXT[choice];
    setChoice(next);
    try {
      window.localStorage.setItem("theme", next);
    } catch {
      /* preference just won't persist */
    }
    applyTheme(next);
  };

  const Icon = choice === "light" ? Sun : choice === "dark" ? Moon : Monitor;
  return (
    <button
      onClick={cycle}
      className="press grid size-8 place-items-center rounded-sm text-muted hover:bg-surface-2 hover:text-ink"
      aria-label={`Theme: ${choice}. Switch to ${NEXT[choice]}.`}
      title={`Theme: ${choice}`}
    >
      <Icon className="size-4" aria-hidden />
    </button>
  );
}

function StatusPill({ health, offline }: { health: Health | null; offline: boolean }) {
  const state = offline ? "offline" : !health ? "checking" : health.llm.configured ? "online" : "degraded";
  // "openrouter:nvidia/nemotron-3-super-120b-a12b:free" -> "nemotron-3-super-120b-a12b:free"
  const model = health?.llm.primary_model?.replace(/^[^:]+:/, "").split("/").pop();
  const label = {
    online: model ? `Online · ${model}` : "Online",
    degraded: "No model configured",
    offline: "Backend offline",
    checking: "Connecting…",
  }[state];
  const short = { online: "Online", degraded: "No model", offline: "Offline", checking: "Connecting" }[state];
  return (
    <span
      role="status"
      className="inline-flex shrink-0 items-center gap-2 rounded-full border border-line bg-surface/60 px-3 py-1 text-xs text-muted shadow-[var(--elev-1)] backdrop-blur transition-colors"
      title={health ? `Providers: ${health.llm.providers.join(", ") || "none"}` : undefined}
    >
      <span
        aria-hidden
        className={cn(
          "size-1.5 rounded-full",
          state === "online" && "bg-ok shadow-[0_0_0_3px_color-mix(in_oklab,var(--ok)_22%,transparent)]",
          state === "degraded" && "bg-warn",
          state === "offline" && "bg-bad",
          state === "checking" && "animate-pulse bg-faint",
        )}
      />
      <span className="sm:hidden">{short}</span>
      <span className="hidden max-w-[220px] truncate sm:inline">{label}</span>
    </span>
  );
}

export function Header({ health, offline, onHome }: { health: Health | null; offline: boolean; onHome: () => void }) {
  const [stuck, setStuck] = useState(false);
  useEffect(() => {
    const onScroll = () => setStuck(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  return (
    <header data-stuck={stuck} className="glass sticky top-0 z-30 print:hidden">
      <div className="mx-auto flex h-14 max-w-[1500px] items-center justify-between gap-4 px-4 sm:px-6">
        <button onClick={onHome} className="group flex items-center gap-2.5 rounded-sm text-left" aria-label="Compliance Analyst — start a new analysis">
          <span className="grid size-8 place-items-center rounded-sm bg-ink text-bg shadow-[0_6px_14px_-6px_rgb(20_40_34/0.6)] transition-transform duration-300 ease-out group-hover:-rotate-6 group-active:scale-95">
            <svg viewBox="0 0 64 64" className="size-5" aria-hidden>
              <path d="M32 13 17 19v11c0 10.2 6.4 18.6 15 21 8.6-2.4 15-10.8 15-21V19L32 13Z" fill="none" stroke="currentColor" strokeWidth="4" strokeLinejoin="round" />
              <path d="m24.5 32 5 5 10-10.5" fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
          <span className="leading-tight">
            <span className="display block text-[18px] font-semibold">Compliance Analyst</span>
            <span className="hidden text-[11px] text-faint min-[400px]:block">Grounded regulatory analysis</span>
          </span>
        </button>
        <div className="flex items-center gap-2">
          <StatusPill health={health} offline={offline} />
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
