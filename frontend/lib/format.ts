import type { CitationStatus, Domain, RiskLevel } from "@/types/api";

export const DOMAINS: { id: Domain; name: string; blurb: string }[] = [
  { id: "GDPR", name: "GDPR", blurb: "EU data protection" },
  { id: "CCPA", name: "CCPA / CPRA", blurb: "California privacy" },
  { id: "FDA", name: "FDA", blurb: "US medical & food" },
];

export const domainName = (d: Domain) => DOMAINS.find((x) => x.id === d)?.name ?? d;

// Full class names (not built dynamically) so Tailwind can see them.
export const RISK_META: Record<RiskLevel, { label: string; level: number; dot: string; text: string; soft: string; border: string }> = {
  low: { label: "Low", level: 1, dot: "bg-risk-low", text: "text-risk-low", soft: "bg-risk-low/10", border: "border-risk-low/40" },
  medium: { label: "Medium", level: 2, dot: "bg-risk-medium", text: "text-risk-medium", soft: "bg-risk-medium/10", border: "border-risk-medium/40" },
  high: { label: "High", level: 3, dot: "bg-risk-high", text: "text-risk-high", soft: "bg-risk-high/10", border: "border-risk-high/40" },
  critical: { label: "Critical", level: 4, dot: "bg-risk-critical", text: "text-risk-critical", soft: "bg-risk-critical/10", border: "border-risk-critical/40" },
};

export const RISK_ORDER: RiskLevel[] = ["low", "medium", "high", "critical"];

export const STATUS_META: Record<CitationStatus, { label: string; tone: "ok" | "warn" | "bad"; hint: string }> = {
  verified: { label: "Verified", tone: "ok", hint: "Quoted text was in the sources the analyst used." },
  not_in_sources: { label: "From memory", tone: "warn", hint: "Real provision, but cited without its text." },
  nonexistent: { label: "Not found", tone: "bad", hint: "No such provision exists in the regulation." },
  unrecognised: { label: "Unclear", tone: "bad", hint: "Not a recognisable citation for this regulation." },
  external: { label: "Outside corpus", tone: "warn", hint: "Refers to law outside this corpus; not verified." },
  unverified: { label: "Unverified", tone: "warn", hint: "Not found in the retrieved documents." },
};

export const EXAMPLES: Record<Domain, string[]> = {
  GDPR: [
    "We emailed a spreadsheet with 2,300 customers' names and home addresses to the wrong supplier. What are our obligations?",
    "Is an IP address personal data?",
    "A former customer asked us to erase their data, but tax law requires us to keep invoices for 7 years. Can we refuse?",
    "We want to move our EU customer database to servers in India.",
    "Our ML model automatically rejects loan applications without human review.",
  ],
  CCPA: [
    "We let an ad network drop a pixel on our site to retarget visitors. Do we need a “Do Not Sell or Share” link?",
    "Is precise geolocation sensitive personal information?",
    "Can we offer a discount to customers who let us sell their data?",
    "Hackers stole unencrypted customer names and SSNs. Can customers sue us?",
  ],
  FDA: [
    "Can we market a Class II blood glucose monitoring app without 510(k) clearance if it is similar to an existing device?",
    "What design control documentation is required for a Class II medical device?",
    "Our dietary supplement label says it 'supports immune health'. Do we need FDA approval?",
  ],
};

export function relativeTime(ts: number): string {
  const s = Math.round((Date.now() - ts) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return new Date(ts).toLocaleDateString();
}

export function formatMs(ms?: number): string {
  if (ms === undefined) return "";
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}
