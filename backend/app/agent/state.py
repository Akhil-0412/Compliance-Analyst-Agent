"""State carried between graph nodes. Holds only redacted text."""
from __future__ import annotations

from typing import TypedDict


class AnalysisState(TypedDict, total=False):
    query: str                        # PII-redacted scenario
    domain: str                       # "GDPR" | "CCPA" | "FDA"
    route: str                        # guardrail outcome: "blocked" | "general" | "analysis"
    sources: list[dict]               # provisions/documents the analyst may cite
    clarification: dict | None        # questions to put to the user, if any
    clarifications: list[str]         # the user's answers (redacted)
    clarified: bool                   # clarification round done (answered or skipped)
    analysis: dict | None             # latest ComplianceAnalysis
    model: str                        # provider:model that produced the analysis
    issues: list[str]                 # validator feedback for the next attempt
    missing: dict[str, list[str]]     # cited-but-not-retrieved provisions to look up
    attempts: int                     # analysis attempts so far
    result: dict | None               # final payload returned to the client
