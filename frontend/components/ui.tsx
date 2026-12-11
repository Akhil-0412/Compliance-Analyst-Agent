import clsx, { type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import type { ButtonHTMLAttributes, ReactNode } from "react";

export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs));

type Tone = "neutral" | "accent" | "ok" | "warn" | "bad";

const TONES: Record<Tone, string> = {
  neutral: "bg-surface-2 text-muted border-line",
  accent: "bg-accent-soft text-accent-text border-transparent",
  ok: "bg-ok-soft text-ok border-transparent",
  warn: "bg-warn-soft text-warn border-transparent",
  bad: "bg-bad-soft text-bad border-transparent",
};

export function Badge({ tone = "neutral", className, children, title }: { tone?: Tone; className?: string; children: ReactNode; title?: string }) {
  return (
    <span
      title={title}
      className={cn("inline-flex items-center gap-1 rounded-sm border px-1.5 py-0.5 text-[11px] font-medium leading-4 whitespace-nowrap", TONES[tone], className)}
    >
      {children}
    </span>
  );
}

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-ink text-bg shadow-[0_1px_0_rgb(255_255_255/0.15)_inset,0_6px_14px_-6px_rgb(20_40_34/0.5)] hover:brightness-125 disabled:bg-surface-3 disabled:text-faint disabled:shadow-none",
  secondary: "bg-surface border border-line text-ink shadow-[var(--elev-1)] hover:bg-surface-2 hover:border-line-strong",
  ghost: "text-muted hover:text-ink hover:bg-surface-2",
  danger: "bg-bad-soft text-bad hover:brightness-95",
};

export function Button({ variant = "secondary", className, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      {...props}
      className={cn(
        "press inline-flex items-center justify-center gap-1.5 rounded-sm px-3 py-1.5 text-sm font-medium disabled:cursor-not-allowed",
        VARIANTS[variant],
        className,
      )}
    />
  );
}

export function SectionTitle({ icon, children, aside }: { icon?: ReactNode; children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="mb-3 flex items-center justify-between gap-3 border-b border-line pb-2">
      <h2 className="display flex items-center gap-2 text-[17px] font-semibold text-ink">
        {icon && <span aria-hidden className="text-faint [&>svg]:size-4">{icon}</span>}
        {children}
      </h2>
      {aside}
    </div>
  );
}
