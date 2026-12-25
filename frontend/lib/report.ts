import type { AnalysisResult } from "@/types/api";
import { RISK_META, STATUS_META, domainName } from "@/lib/format";

/** Renders an analysis as a self-contained Markdown memo for sharing or filing. */
export function toMarkdown(r: AnalysisResult, when = new Date()): string {
  const a = r.analysis;
  const lines: string[] = [];
  lines.push(`# Compliance analysis — ${domainName(r.domain)}`, "");
  lines.push(`_Generated ${when.toLocaleString()} by Compliance Analyst${r.model ? ` (${r.model})` : ""}. Decision support, not legal advice._`, "");
  lines.push("## Scenario", "", `> ${r.query.replace(/\n/g, "\n> ")}`, "");
  if (r.clarifications.length) {
    lines.push("**Clarifications provided:**", ...r.clarifications.map((c) => `- ${c}`), "");
  }
  lines.push("## Determination", "");
  lines.push(`- **Risk:** ${RISK_META[a.risk_level].label} — ${a.risk_rationale}`);
  lines.push(`- **Confidence:** ${Math.round(a.confidence * 100)}%`);
  lines.push(`- **Governance:** ${r.governance.status === "auto_approved" ? "Auto-approved" : "Human review required"}`);
  r.governance.reasons.forEach((reason) => lines.push(`  - ${reason}`));
  lines.push("", "## Summary", "", a.summary, "");
  if (a.recommended_actions.length) {
    lines.push("## Recommended actions", "", ...a.recommended_actions.map((x, i) => `${i + 1}. ${x}`), "");
  }
  lines.push("## Reasoning", "", "| Fact | Provision | Analysis | Check |", "|---|---|---|---|");
  a.reasoning.forEach((s) => {
    const cell = (t: string) => t.replace(/\|/g, "\\|").replace(/\n/g, " ");
    const status = s.status ? STATUS_META[s.status].label : "";
    lines.push(`| ${cell(s.fact)} | ${cell(s.citation ?? s.provision)} | ${cell(s.analysis)} | ${status} |`);
  });
  lines.push("");
  if (a.assumptions) lines.push("## Assumptions & limits", "", a.assumptions, "");
  lines.push("## Verification", "");
  r.validation.checks.forEach((c) => lines.push(`- ${c.passed ? "✅" : "⚠️"} **${c.name}** — ${c.detail}`));
  if (r.privacy && Object.keys(r.privacy).length) {
    lines.push(`- 🔒 Personal data redacted before analysis: ${Object.entries(r.privacy).map(([k, n]) => `${n} ${k.toLowerCase()}`).join(", ")}`);
  }
  lines.push("", "## Sources", "");
  r.sources.forEach((s) => lines.push(`- [${s.label}${s.title ? ` — ${s.title}` : ""}](${s.url})`));
  return lines.join("\n") + "\n";
}

export function downloadText(filename: string, text: string, type = "text/markdown") {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  const link = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
