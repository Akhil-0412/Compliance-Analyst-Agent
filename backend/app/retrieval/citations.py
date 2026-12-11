"""
Citation parsing and normalisation.

    "Art. 17(3)(b)"           -> Citation(article="17", path=("3", "b"))
    "GDPR Article 4(1)"       -> Citation(article="4", path=("1",))
    "Cal. Civ. Code §1798.140(v)(1)" -> Citation(article="1798.140", path=("v", "1"))
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.schemas import Domain

_PATH = r"((?:\s?\([0-9a-zA-Z]{1,4}\))*)"

# Strict forms used to find citations inside prose.
_GDPR_PROSE = re.compile(r"\bArt(?:icle)?s?\.?\s*(\d{1,2})(?!\d)" + _PATH, re.I)
_CCPA_PROSE = re.compile(r"(1798\.\d{2,3}(?:\.\d{1,3})?)" + _PATH)

# Lenient forms used for a reasoning step's `provision` field, which may be bare ("33(1)").
_GDPR_FIELD = re.compile(r"^\s*(?:GDPR\s*,?\s*)?(?:Art(?:icle)?\.?\s*)?(\d{1,2})(?!\d)" + _PATH, re.I)
_CCPA_FIELD = re.compile(r"(1798\.\d{2,3}(?:\.\d{1,3})?)" + _PATH)

CCPA_RANGE = (100, 199)  # §1798.100 – §1798.199.100 is the CCPA title


@dataclass(frozen=True)
class Citation:
    domain: Domain
    article: str
    path: tuple[str, ...] = ()

    @property
    def clause_id(self) -> str | None:
        """First-level subdivision, which is the granularity the corpus stores."""
        return f"{self.article}({self.path[0]})" if self.path else None

    @property
    def label(self) -> str:
        suffix = "".join(f"({p})" for p in self.path)
        prefix = "Art. " if self.domain == Domain.GDPR else "§"
        return f"{prefix}{self.article}{suffix}"

    @property
    def in_scope(self) -> bool:
        """False for CCPA-domain citations to other parts of the Civil Code (e.g. §1798.81.5)."""
        if self.domain != Domain.CCPA:
            return True
        major = int(self.article.split(".")[1])
        return CCPA_RANGE[0] <= major <= CCPA_RANGE[1]


def _path(raw: str) -> tuple[str, ...]:
    return tuple(re.findall(r"\(([0-9a-zA-Z]{1,4})\)", raw or ""))


def parse_provision(domain: Domain, text: str) -> Citation | None:
    """Parses a single provision reference. Returns None if it is not a citation for `domain`."""
    if domain == Domain.GDPR:
        if re.search(r"\b(recital|directive)\b", text, re.I):
            return None
        m = _GDPR_FIELD.match(text)
        if m and 1 <= int(m.group(1)) <= 99:
            return Citation(domain, m.group(1), _path(m.group(2)))
        return None
    if domain == Domain.CCPA:
        m = _CCPA_FIELD.search(text)
        return Citation(domain, m.group(1), _path(m.group(2))) if m else None
    return None


def find_citations(domain: Domain, text: str) -> list[Citation]:
    """All citations mentioned in free text, de-duplicated, in order of appearance."""
    pattern = {Domain.GDPR: _GDPR_PROSE, Domain.CCPA: _CCPA_PROSE}.get(domain)
    if not pattern:
        return []
    seen, out = set(), []
    for m in pattern.finditer(text):
        if domain == Domain.GDPR and not 1 <= int(m.group(1)) <= 99:
            continue
        cite = Citation(domain, m.group(1), _path(m.group(2)))
        if cite.label not in seen:
            seen.add(cite.label)
            out.append(cite)
    return out
