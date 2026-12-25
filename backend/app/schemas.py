"""Pydantic models: what the LLM must return, and what the API accepts."""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator

from app.config import settings


class Domain(str, Enum):
    GDPR = "GDPR"
    CCPA = "CCPA"
    FDA = "FDA"


DOMAIN_INFO = {
    Domain.GDPR: {
        "name": "GDPR",
        "title": "EU General Data Protection Regulation",
        "citation_format": "Art. 33(1)",
    },
    Domain.CCPA: {
        "name": "CCPA / CPRA",
        "title": "California Consumer Privacy Act",
        "citation_format": "§1798.105(d)",
    },
    Domain.FDA: {
        "name": "FDA",
        "title": "US Food & Drug Administration regulations",
        "citation_format": "21 CFR 820.30",
    },
}


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            normalized = value.strip().lower()
            for member in cls:
                if member.value == normalized:
                    return member
        return None


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, str):
        parts = [p.strip(" -•\t") for p in value.replace(";", "\n").splitlines()]
        return [p for p in parts if p]
    return value


# ------------------------------------------------------------- LLM output ----

class ReasoningStep(BaseModel):
    fact: str = Field(description="A material fact taken from the scenario (quote or paraphrase it; never invent one).")
    provision: str = Field(description="The single most specific provision that governs this fact, e.g. 'Art. 33(1)'.")
    analysis: str = Field(description="One or two sentences on how the provision applies to the fact.")


class ComplianceAnalysis(BaseModel):
    summary: str = Field(description="Direct answer first, then the key reasoning, in 3-6 plain-English sentences.")
    reasoning: list[ReasoningStep] = Field(min_length=1, description="Fact -> provision -> analysis chain.")
    legal_basis: list[str] = Field(description="Provisions relied on; every one must appear in `reasoning`.")
    risk_level: RiskLevel = Field(description="low | medium | high | critical, per the rubric.")
    risk_rationale: str = Field(description="Why this risk level, in one or two sentences.")
    recommended_actions: list[str] = Field(description="Concrete next steps, each tied to a provision where possible.")
    assumptions: str = Field(default="", description="Assumptions made and facts that would change the outcome.")
    confidence: float = Field(ge=0.0, le=1.0, description="0-1: how well the sources support the conclusion.")

    _lists = field_validator("legal_basis", "recommended_actions", mode="before")(_as_list)

    @field_validator("confidence", mode="before")
    @classmethod
    def _percent_to_fraction(cls, v):
        if isinstance(v, (int, float)) and 1 < v <= 100:
            return v / 100
        return v


class ClarityAssessment(BaseModel):
    needs_clarification: bool = Field(description="True only if missing facts would change the legal outcome.")
    reason: str = Field(default="", description="One sentence: what is missing and why it matters.")
    questions: list[str] = Field(default_factory=list, description="2-4 short questions, most important first.")

    _questions = field_validator("questions", mode="before")(_as_list)


# -------------------------------------------------------------- API input ----

class AnalyzeRequest(BaseModel):
    query: str = Field(min_length=3, max_length=settings.max_query_chars)
    domain: Domain = Domain.GDPR

    @field_validator("query")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("query is too short")
        return v


class ResumeRequest(BaseModel):
    thread_id: str = Field(min_length=8, max_length=64)
    answers: list[str] = Field(default_factory=list, max_length=8)
    skip: bool = False

    @field_validator("answers")
    @classmethod
    def _clean_answers(cls, v: list[str]) -> list[str]:
        cleaned = [a.strip()[:1000] for a in v if a and a.strip()]
        return cleaned
