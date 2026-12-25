"use client";

import { motion } from "framer-motion";
import { BookOpen, EyeOff, Gavel, SearchCheck, UserCheck } from "lucide-react";
import type { Health } from "@/types/api";
import { EASE, item, list } from "@/components/motion";
import { Badge } from "@/components/ui";
import { STATUS_META } from "@/lib/format";

const STEPS = [
  {
    icon: EyeOff,
    title: "Redact",
    body: "Emails, phone numbers, card and account numbers and names are swapped for placeholders before any model sees your scenario.",
  },
  {
    icon: BookOpen,
    title: "Retrieve",
    body: "Hybrid search (keywords + meaning + expert rules) pulls the governing articles from the official statute text.",
  },
  {
    icon: Gavel,
    title: "Analyse",
    body: "The analyst maps each fact to one provision, rates the risk and drafts concrete next steps — asking you first if a key fact is missing.",
  },
  {
    icon: SearchCheck,
    title: "Verify",
    body: "Every citation is resolved against the corpus. Provisions cited from memory are looked up and the analysis is re-run against their real text.",
  },
  {
    icon: UserCheck,
    title: "Govern",
    body: "High-risk, low-confidence or unverifiable results are routed to human review, with the reasons spelled out.",
  },
];

const KEY = ["verified", "not_in_sources", "nonexistent"] as const;

/** Annotated folio: a statute page with ruled text, a bracketed passage and a verification seal. */
function Folio() {
  const draw = (delay: number) => ({
    initial: { pathLength: 0, opacity: 0 },
    animate: { pathLength: 1, opacity: 1 },
    transition: { duration: 0.9, delay, ease: EASE },
  });
  return (
    <div aria-hidden className="pointer-events-none hidden w-[210px] shrink-0 lg:block">
      <motion.svg viewBox="0 0 210 250" className="w-full overflow-visible" fill="none" initial={{ y: 10, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ duration: 0.7, ease: EASE }}>
        <rect x="26" y="22" width="150" height="206" rx="3" className="fill-surface-2 stroke-line" transform="rotate(4 100 125)" />
        <rect x="18" y="14" width="150" height="206" rx="3" className="fill-surface stroke-line-strong" strokeWidth="1" style={{ filter: "drop-shadow(0 14px 18px rgb(20 40 34 / 0.16))" }} />
        <text x="34" y="48" className="fill-faint" style={{ fontFamily: "var(--font-newsreader)", fontSize: 15, fontStyle: "italic" }}>Article 33</text>
        {[66, 80, 94, 108, 150, 164, 178, 192].map((y, i) => (
          <motion.path key={y} d={`M34 ${y}H${i % 3 === 2 ? 120 : 152}`} className="stroke-line-strong" strokeWidth="2" strokeLinecap="round" {...draw(0.35 + i * 0.07)} />
        ))}
        <motion.path d="M28 120v24M28 120h5M28 144h5" className="stroke-accent" strokeWidth="1.8" strokeLinecap="round" {...draw(1)} />
        <motion.path d="M34 124H138M34 140H112" className="stroke-accent" strokeWidth="5" strokeLinecap="round" style={{ opacity: 0.22 }} {...draw(1.1)} />
        <motion.g initial={{ scale: 0.5, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ delay: 1.5, type: "spring", stiffness: 300, damping: 18 }} style={{ transformOrigin: "160px 188px" }}>
          <circle cx="160" cy="188" r="22" className="fill-surface stroke-accent" strokeWidth="1.6" />
          <circle cx="160" cy="188" r="17" className="stroke-accent" strokeWidth="0.8" strokeDasharray="2 2.5" />
          <path d="m151 188 7 7 12-14" className="stroke-accent" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
        </motion.g>
      </motion.svg>
    </div>
  );
}

export function EmptyState({ health }: { health: Health | null }) {
  const gdpr = health?.domains.GDPR;
  const ccpa = health?.domains.CCPA;
  return (
    <div className="mx-auto max-w-4xl py-6 lg:py-12">
      <div className="flex items-start gap-10">
        <motion.div variants={list(0.12, 0.05)} initial="hidden" animate="show" className="min-w-0 flex-1">
          <motion.h1 variants={item} className="display text-[2.1rem] font-medium leading-[1.1] sm:text-5xl">
            Every conclusion points to the provision it rests on, quoted from the official text.
          </motion.h1>
          <motion.p variants={item} className="prose-serif mt-5 max-w-[60ch] text-[17px] leading-relaxed text-muted">
            Describe a real situation. You get a risk rating, the provisions that apply quoted from the official text,
            recommended actions, and a clear signal on whether a human needs to sign it off.
          </motion.p>
        </motion.div>
        <Folio />
      </div>

      <section aria-labelledby="key-title" className="mt-9">
        <h2 id="key-title" className="display text-lg font-semibold">How to read a citation</h2>
        <ul className="mt-3 grid gap-4 sm:grid-cols-3">
          {KEY.map((status) => {
            const { label, tone, hint } = STATUS_META[status];
            return (
              <li key={status} data-tone={tone} className="tie pl-3">
                <Badge tone={tone}>{label}</Badge>
                <p className="mt-1 text-[13px] leading-relaxed text-muted">{hint}</p>
              </li>
            );
          })}
        </ul>
      </section>

      <motion.ol variants={list(0.08, 0.5)} initial="hidden" animate="show" className="mt-10 grid gap-x-10 sm:grid-cols-2">
        {STEPS.map(({ icon: Icon, title, body }, i) => (
          <motion.li variants={item} key={title} className={i === STEPS.length - 1 ? "group border-t border-line py-4 sm:col-span-2" : "group border-t border-line py-4"}>
            <div className="flex items-center gap-2.5">
              <span className="grid size-7 place-items-center rounded-sm bg-accent-soft text-accent-text transition-transform duration-300 group-hover:-translate-y-0.5 group-hover:rotate-[-4deg]">
                <Icon className="size-4" aria-hidden />
              </span>
              <span className="text-sm font-semibold">
                <span className="mr-1.5 font-mono text-faint">{i + 1}.</span>
                {title}
              </span>
            </div>
            <p className="mt-2 text-[13px] leading-relaxed text-muted">{body}</p>
          </motion.li>
        ))}
      </motion.ol>

      <motion.dl initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 1, duration: 0.5, ease: EASE }} className="mt-8 grid grid-cols-3 divide-x divide-line border-y border-line-strong text-center">
        <div className="p-4">
          <dt className="eyebrow">GDPR</dt>
          <dd className="mt-1 text-sm font-medium">{gdpr?.articles ?? 99} articles</dd>
          <dd className="text-[11px] text-faint">EU Publications Office</dd>
        </div>
        <div className="p-4">
          <dt className="eyebrow">CCPA / CPRA</dt>
          <dd className="mt-1 text-sm font-medium">{ccpa?.articles ?? 46} sections</dd>
          <dd className="text-[11px] text-faint">Cal. Civ. Code §1798</dd>
        </div>
        <div className="p-4">
          <dt className="eyebrow">FDA</dt>
          <dd className="mt-1 text-sm font-medium">Live search</dd>
          <dd className="text-[11px] text-faint">{health?.domains.FDA.web_search === false ? "search key not set" : "fda.gov · ecfr.gov"}</dd>
        </div>
      </motion.dl>
    </div>
  );
}
