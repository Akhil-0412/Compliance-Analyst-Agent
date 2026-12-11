import { BookOpen, EyeOff, Gavel, SearchCheck, UserCheck } from "lucide-react";
import type { Health } from "@/types/api";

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

export function EmptyState({ health }: { health: Health | null }) {
  const gdpr = health?.domains.GDPR;
  const ccpa = health?.domains.CCPA;
  return (
    <div className="mx-auto max-w-3xl py-6 lg:py-14">
      <h1 className="display text-[2.1rem] font-medium leading-[1.1] sm:text-5xl">
        Every conclusion points to the provision it rests on, quoted from the official text.
      </h1>
      <p className="prose-serif mt-5 max-w-[60ch] text-[17px] leading-relaxed text-muted">
        Describe a real situation. You get a risk rating, the provisions that apply quoted from the official text,
        recommended actions, and a clear signal on whether a human needs to sign it off.
      </p>

      <ol className="mt-10 grid gap-x-10 sm:grid-cols-2">
        {STEPS.map(({ icon: Icon, title, body }, i) => (
          <li key={title} className={i === STEPS.length - 1 ? "border-t border-line py-4 sm:col-span-2" : "border-t border-line py-4"}>
            <div className="flex items-center gap-2.5">
              <span className="grid size-7 place-items-center rounded-sm bg-accent-soft text-accent-text">
                <Icon className="size-4" aria-hidden />
              </span>
              <span className="text-sm font-semibold">
                <span className="mr-1.5 font-mono text-faint">{i + 1}.</span>
                {title}
              </span>
            </div>
            <p className="mt-2 text-[13px] leading-relaxed text-muted">{body}</p>
          </li>
        ))}
      </ol>

      <dl className="mt-8 grid grid-cols-3 divide-x divide-line border-y border-line-strong text-center">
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
      </dl>
    </div>
  );
}
