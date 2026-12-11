"""
Deterministic checks on the analyst's output — the part of the pipeline that does
not trust the model.

For statute domains (GDPR, CCPA) every reasoning step's provision is resolved
against the corpus:

  verified        exists, and its article was in the sources the model was given
  not_in_sources  exists, but the model cited it from memory -> look it up, re-analyse
  nonexistent     no such article/paragraph (hallucinated) -> ask the model to fix
  unrecognised    not a citation for this regulation -> ask the model to fix
  external        outside this corpus (e.g. another part of the Civil Code) -> flagged

and every citation in the summary / legal basis must be backed by a reasoning step.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.retrieval.citations import find_citations, parse_provision
from app.retrieval.corpus import get_corpus
from app.schemas import DOMAIN_INFO, ComplianceAnalysis, Domain


@dataclass
class ValidationReport:
    checks: list[dict] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)            # feedback for a retry; empty = pass
    missing: dict[str, list[str]] = field(default_factory=dict)  # article -> cited clause ids to look up
    steps: list[dict] = field(default_factory=list)            # per reasoning step: label, article, status
    grounding: float | None = None                             # share of steps verified against sources

    @property
    def passed(self) -> bool:
        return not self.issues


def validate(analysis: ComplianceAnalysis, domain: Domain, sources: list[dict]) -> ValidationReport:
    if get_corpus(domain) is None:
        return _validate_web(analysis, domain, sources)
    return _validate_statute(analysis, domain, sources)


def _validate_statute(analysis: ComplianceAnalysis, domain: Domain, sources: list[dict]) -> ValidationReport:
    corpus = get_corpus(domain)
    fmt = DOMAIN_INFO[domain]["citation_format"]
    source_ids = {s["id"] for s in sources}
    # Sources that carry only some clauses of a long article: a citation to a clause
    # outside the excerpt was not actually seen by the model.
    excerpted = {s["id"]: set(s["matched"]) for s in sources if s.get("matched")}
    report = ValidationReport()
    reasoning_articles: set[str] = set()

    for i, step in enumerate(analysis.reasoning, start=1):
        cite = parse_provision(domain, step.provision)
        entry = {"label": step.provision, "article": None, "status": "unrecognised"}
        if cite is None:
            report.issues.append(
                f"Reasoning step {i} cites '{step.provision}', which is not a {domain.value} provision. "
                f"Cite exactly one provision per step in the form {fmt}."
            )
        elif not cite.in_scope:
            entry.update(label=cite.label, article=cite.article, status="external")
        else:
            entry.update(label=cite.label, article=cite.article)
            article = corpus.article(cite.article)
            paragraph_level = bool(article) and not (len(article.clauses) == 1 and article.clauses[0].id == article.id)
            if article is None:
                entry["status"] = "nonexistent"
                report.issues.append(f"Reasoning step {i} cites {cite.label}, which does not exist in the {domain.value}.")
            elif cite.clause_id and paragraph_level and not corpus.has_clause(cite.clause_id):
                entry["status"] = "nonexistent"
                valid = ", ".join(c.id for c in article.clauses[:12])
                report.issues.append(
                    f"Reasoning step {i} cites {cite.label}, but {corpus.label(article.id)} has no such subdivision "
                    f"(valid: {valid}). Correct the citation."
                )
            elif cite.article not in source_ids or (
                cite.clause_id and cite.article in excerpted and cite.clause_id not in excerpted[cite.article]
            ):
                entry["status"] = "not_in_sources"
                report.missing.setdefault(cite.article, [])
                if cite.clause_id:
                    report.missing[cite.article].append(cite.clause_id)
                reasoning_articles.add(cite.article)
            else:
                entry["status"] = "verified"
                reasoning_articles.add(cite.article)
        report.steps.append(entry)

    if report.missing:
        prefix = "Art. " if domain == Domain.GDPR else "§"
        labels = ", ".join(", ".join(prefix + c for c in dict.fromkeys(clauses)) if clauses else corpus.label(a)
                           for a, clauses in report.missing.items())
        report.issues.append(
            f"You cited {labels} without its text being in SOURCES. The text has now been added to SOURCES: "
            "re-check those steps against the actual wording."
        )

    prose = " ".join([analysis.summary, *analysis.recommended_actions])
    prose_cites = find_citations(domain, prose)
    prose_cites += [c for item in analysis.legal_basis if (c := parse_provision(domain, item))]
    unsupported = sorted({c.label.split("(")[0] for c in prose_cites
                          if c.in_scope and c.article not in reasoning_articles})
    if unsupported:
        report.issues.append(
            f"The summary, legal basis or actions cite {', '.join(unsupported)}, but no reasoning step supports it. "
            "Add a reasoning step that applies it to a fact, or remove the citation."
        )

    statuses = [s["status"] for s in report.steps]
    total = len(statuses) or 1
    report.grounding = round(statuses.count("verified") / total, 2)
    report.checks = [
        _check("Citations exist in the regulation",
               not any(s in ("nonexistent", "unrecognised") for s in statuses),
               "Every cited provision resolves to real text in the corpus." if not any(s in ("nonexistent", "unrecognised") for s in statuses)
               else f"{sum(s in ('nonexistent', 'unrecognised') for s in statuses)} citation(s) do not resolve."),
        _check("Citations grounded in retrieved text",
               "not_in_sources" not in statuses,
               f"{statuses.count('verified')}/{len(statuses)} reasoning steps cite text the analyst was given."),
        _check("Conclusions backed by reasoning", not unsupported,
               "Summary and legal basis only cite provisions applied in the reasoning chain." if not unsupported
               else f"Unsupported: {', '.join(unsupported)}."),
    ]
    if "external" in statuses:
        report.checks.append(_check("Citations within corpus scope", False,
                                    f"{statuses.count('external')} citation(s) reference law outside this corpus and could not be verified."))
    return report


def _validate_web(analysis: ComplianceAnalysis, domain: Domain, sources: list[dict]) -> ValidationReport:
    """A step is verified if it names a retrieved document ([W2]) or its citation appears in one."""
    by_id = {s["id"].upper(): s for s in sources}
    haystack = " ".join(f"{s['title']} {s['excerpt']}" for s in sources).lower()
    report = ValidationReport()
    for step in analysis.reasoning:
        refs = [r.upper() for r in re.findall(r"\b(W\d{1,2})\b", step.provision, re.I) if r.upper() in by_id]
        citation = re.sub(r"\s*[\[(]?\bW\d{1,2}\b[\])]?", "", step.provision, flags=re.I).strip(" ,;") or step.provision
        tokens = [t.strip(".,") for t in citation.lower().replace("§", " ").replace("(", " ").split() if any(ch.isdigit() for ch in t)]
        found = bool(refs) or (bool(tokens) and all(t in haystack for t in tokens))
        report.steps.append({"label": citation, "article": refs[0] if refs else None,
                             "status": "verified" if found else "unverified"})
    verified = sum(s["status"] == "verified" for s in report.steps)
    report.grounding = round(verified / max(len(report.steps), 1), 2) if sources else 0.0
    report.checks = [
        _check("Authoritative sources retrieved", bool(sources),
               f"{len(sources)} result(s) from fda.gov, ecfr.gov and other official sites." if sources
               else "Web search unavailable — analysis relies on model knowledge."),
        _check("Citations found in source text", verified == len(report.steps) and bool(sources),
               f"{verified}/{len(report.steps)} cited provisions appear in the retrieved documents."),
    ]
    return report


def _check(name: str, passed: bool, detail: str) -> dict:
    return {"name": name, "passed": bool(passed), "detail": detail}
