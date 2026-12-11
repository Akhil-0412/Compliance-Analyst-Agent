import pytest
from conftest import make_analysis

from app.governance import decide
from app.retrieval import retrieve
from app.retrieval.citations import find_citations, parse_provision
from app.schemas import ComplianceAnalysis, Domain
from app.validation import validate


@pytest.mark.parametrize("text,label", [
    ("Art. 17(3)(b)", "Art. 17(3)(b)"),
    ("Article 4(1)", "Art. 4(1)"),
    ("GDPR Article 33", "Art. 33"),
    ("33(1)", "Art. 33(1)"),
    ("Art 6 (1) (f)", "Art. 6(1)(f)"),
])
def test_parse_gdpr_provisions(text, label):
    assert parse_provision(Domain.GDPR, text).label == label


@pytest.mark.parametrize("text", ["Recital 26", "Directive 2002/58/EC", "Art. 104", "the regulation"])
def test_non_gdpr_provisions_are_rejected(text):
    assert parse_provision(Domain.GDPR, text) is None


@pytest.mark.parametrize("text,label,in_scope", [
    ("Cal. Civ. Code §1798.140(v)(1)", "§1798.140(v)(1)", True),
    ("Section 1798.105(d)", "§1798.105(d)", True),
    ("§1798.199.90(a)", "§1798.199.90(a)", True),
    ("Civil Code §1798.81.5", "§1798.81.5", False),
])
def test_parse_ccpa_provisions(text, label, in_scope):
    cite = parse_provision(Domain.CCPA, text)
    assert cite.label == label and cite.in_scope is in_scope


def test_find_citations_in_prose():
    found = find_citations(Domain.GDPR, "Under Article 33(1) and Art. 34, but see Recital 85 and 72 hours.")
    assert [c.label for c in found] == ["Art. 33(1)", "Art. 34"]


def _sources(query="We lost a laptop with customer data; must we notify?"):
    return retrieve(Domain.GDPR, query)


def test_fully_grounded_analysis_passes():
    a = ComplianceAnalysis.model_validate(make_analysis("Art. 33(1)", "Art. 34(1)"))
    report = validate(a, Domain.GDPR, _sources())
    assert report.passed and report.grounding == 1.0
    assert all(c["passed"] for c in report.checks)


def test_citation_from_memory_triggers_lookup():
    a = ComplianceAnalysis.model_validate(make_analysis("Art. 33(1)", "Art. 82(1)"))
    report = validate(a, Domain.GDPR, _sources())
    assert report.missing == {"82": ["82(1)"]}
    assert not report.passed and report.grounding == 0.5


def test_clause_outside_an_excerpt_is_not_counted_as_verified():
    from app.retrieval import expand

    sources = retrieve(Domain.CCPA, "Is precise geolocation sensitive personal information?")
    excerpt = {s["id"]: s for s in sources}["1798.140"]["matched"]
    assert excerpt and "1798.140(d)" not in excerpt  # the definitions article is excerpted
    a = ComplianceAnalysis.model_validate(make_analysis("§1798.140(ae)", "§1798.140(d)(1)"))
    report = validate(a, Domain.CCPA, sources)
    assert [s["status"] for s in report.steps] == ["verified", "not_in_sources"]
    assert report.missing == {"1798.140": ["1798.140(d)"]}

    widened = expand(Domain.CCPA, report.missing, sources)
    assert "1798.140(d)" in {s["id"]: s for s in widened}["1798.140"]["matched"]
    assert validate(a, Domain.CCPA, widened).passed


def test_hallucinated_paragraph_is_caught():
    a = ComplianceAnalysis.model_validate(make_analysis("Art. 17(4)"))
    report = validate(a, Domain.GDPR, retrieve(Domain.GDPR, "erasure request"))
    assert any("has no such subdivision" in i for i in report.issues)
    assert report.steps[0]["status"] == "nonexistent"


def test_unrecognised_provision_is_caught():
    a = ComplianceAnalysis.model_validate(make_analysis("the accountability principle"))
    report = validate(a, Domain.GDPR, _sources())
    assert report.steps[0]["status"] == "unrecognised" and not report.passed


def test_unsupported_prose_citation_is_caught():
    a = ComplianceAnalysis.model_validate(make_analysis("Art. 33(1)", summary="Notify under Art. 33(1); fines under Art. 83 apply."))
    report = validate(a, Domain.GDPR, _sources())
    assert any("Art. 83" in i and "no reasoning step" in i for i in report.issues)


def test_ccpa_external_reference_is_flagged_not_retried():
    sources = retrieve(Domain.CCPA, "Hackers stole unencrypted customer names and SSNs; can customers sue us?")
    a = ComplianceAnalysis.model_validate(make_analysis("§1798.150(a)", "Civil Code §1798.81.5"))
    report = validate(a, Domain.CCPA, sources)
    assert report.passed
    assert [s["status"] for s in report.steps] == ["verified", "external"]
    assert any(c["name"] == "Citations within corpus scope" and not c["passed"] for c in report.checks)


def test_governance_auto_approves_low_risk_grounded_analysis():
    a = ComplianceAnalysis.model_validate(make_analysis("Art. 32(1)", risk="low", confidence=0.92))
    decision = decide(a, validate(a, Domain.GDPR, _sources()), Domain.GDPR, _sources())
    assert decision["status"] == "auto_approved"


def test_breach_notification_always_needs_sign_off_even_if_model_says_medium():
    a = ComplianceAnalysis.model_validate(make_analysis("Art. 32(1)", "Art. 33(1)", "Art. 34(1)", risk="medium", confidence=0.95))
    decision = decide(a, validate(a, Domain.GDPR, _sources()), Domain.GDPR, _sources())
    assert decision["status"] == "review_required"
    assert decision["reasons"] == ["Relies on Art. 33, Art. 34 (breach notification); these determinations always require sign-off."]


@pytest.mark.parametrize("kwargs,needle", [
    ({"risk": "high"}, "High-risk"),
    ({"risk": "critical"}, "Critical-risk"),
    ({"confidence": 0.5}, "below the 70%"),
])
def test_governance_requires_review(kwargs, needle):
    a = ComplianceAnalysis.model_validate(make_analysis("Art. 33(1)", **kwargs))
    decision = decide(a, validate(a, Domain.GDPR, _sources()), Domain.GDPR, _sources())
    assert decision["status"] == "review_required"
    assert any(needle in r for r in decision["reasons"])


def test_governance_requires_review_for_web_sourced_domain():
    a = ComplianceAnalysis.model_validate(make_analysis("21 CFR 820.30", risk="low"))
    sources = [{"id": "W1", "label": "fda.gov", "title": "Design controls", "url": "https://fda.gov",
                "excerpt": "21 CFR 820.30 design controls", "kind": "web", "matched": []}]
    report = validate(a, Domain.FDA, sources)
    assert report.grounding == 1.0
    assert decide(a, report, Domain.FDA, sources)["status"] == "review_required"


def test_web_citations_resolve_to_retrieved_documents():
    sources = [{"id": "W1", "label": "fda.gov", "title": "Premarket Notification 510(k)", "url": "https://fda.gov/510k",
                "excerpt": "A 510(k) is a premarket submission ...", "kind": "web", "matched": []}]
    a = ComplianceAnalysis.model_validate(make_analysis("21 CFR 807.81 [W1]", "21 CFR 999.1"))
    report = validate(a, Domain.FDA, sources)
    assert report.steps[0] == {"label": "21 CFR 807.81", "article": "W1", "status": "verified"}
    assert report.steps[1]["status"] == "unverified" and report.grounding == 0.5


def test_schema_coerces_common_llm_quirks():
    a = ComplianceAnalysis.model_validate({**make_analysis("Art. 6(1)(f)"), "risk_level": "HIGH", "confidence": 85,
                                           "legal_basis": "Art. 6(1)(f); Art. 21(2)"})
    assert a.risk_level.value == "high" and a.confidence == 0.85 and a.legal_basis == ["Art. 6(1)(f)", "Art. 21(2)"]
