"""
Governance gate: decides whether an analysis may be relied on as-is or needs a
qualified human to sign it off. Deterministic and explainable — every review
decision lists the rule(s) that triggered it.
"""
from __future__ import annotations

from app.config import settings
from app.retrieval.corpus import get_corpus
from app.schemas import ComplianceAnalysis, Domain, RiskLevel
from app.validation import ValidationReport

AUTO_APPROVED = "auto_approved"
REVIEW_REQUIRED = "review_required"

# Provisions whose application always needs a human: breach notification to regulators
# or individuals, and fines / enforcement. Deterministic, so a model that under-rates
# the risk of a notifiable breach cannot talk its way to auto-approval.
SIGN_OFF_PROVISIONS = {
    Domain.GDPR: {"33": "breach notification", "34": "breach notification", "83": "fines", "84": "penalties"},
    Domain.CCPA: {"1798.150": "breach liability", "1798.155": "administrative fines", "1798.199.90": "civil penalties"},
}


def decide(analysis: ComplianceAnalysis, report: ValidationReport, domain: Domain, sources: list[dict]) -> dict:
    reasons: list[str] = []
    threshold = settings.review_confidence_threshold

    if analysis.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
        reasons.append(f"{analysis.risk_level.value.title()}-risk determinations require sign-off by a qualified compliance professional.")
    sensitive = SIGN_OFF_PROVISIONS.get(domain, {})
    triggered = {s["article"]: sensitive[s["article"]] for s in report.steps if s.get("article") in sensitive}
    if triggered and analysis.risk_level not in (RiskLevel.HIGH, RiskLevel.CRITICAL):
        prefix = "Art. " if domain == Domain.GDPR else "§"
        cited = ", ".join(f"{prefix}{a}" for a in triggered)
        topics = " and ".join(sorted(set(triggered.values())))
        reasons.append(f"Relies on {cited} ({topics}); these determinations always require sign-off.")
    if analysis.confidence < threshold:
        reasons.append(f"Model confidence ({analysis.confidence:.0%}) is below the {threshold:.0%} auto-approval threshold.")
    if report.issues:
        reasons.append(f"Automated citation checks left {len(report.issues)} unresolved issue(s).")
    if not sources:
        reasons.append("No authoritative sources were retrieved, so the analysis relies on model knowledge.")
    elif get_corpus(domain) is None:
        reasons.append("Sources are web search results rather than a verified statute corpus.")
    elif report.grounding is not None and report.grounding < 1.0 and not report.issues:
        reasons.append(f"Only {report.grounding:.0%} of reasoning steps cite provisions verified against source text.")

    if reasons:
        return {"status": REVIEW_REQUIRED, "reasons": reasons}
    return {
        "status": AUTO_APPROVED,
        "reasons": [
            f"{analysis.risk_level.value.title()} risk at {analysis.confidence:.0%} confidence, and every citation "
            "was verified against the statute text."
        ],
    }
