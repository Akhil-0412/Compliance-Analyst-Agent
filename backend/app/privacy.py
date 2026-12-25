"""
PII redaction applied before any text reaches an LLM provider, trace or checkpoint.

A compliance tool should practise data minimisation (GDPR Art. 5(1)(c)) itself:
identifiers are swapped for stable placeholders such as [EMAIL_1], which keeps the
scenario analysable ("an email address was exposed") without disclosing it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


def _luhn_ok(digits: str) -> bool:
    total, parity = 0, len(digits) % 2
    for i, ch in enumerate(digits):
        d = int(ch)
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _digit_count(s: str) -> int:
    return sum(ch.isdigit() for ch in s)


# (label, pattern, extra predicate) — order matters: earlier labels win overlaps.
_PATTERNS: list[tuple[str, re.Pattern, callable]] = [
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), lambda m: True),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b"), lambda m: _digit_count(m) >= 8),
    ("CARD", re.compile(r"\b(?:\d[ -]?){12,18}\d\b"), lambda m: _luhn_ok(re.sub(r"\D", "", m))),
    ("SSN", re.compile(r"\b(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b"), lambda m: True),
    ("PHONE", re.compile(
        # not part of a dotted statute number such as 1798.100, but may end a sentence
        r"(?<![\w§])(?<!\d\.)(?:\+\d{1,3}[ -]?(?:\(\d{1,4}\)[ -]?)?\d{1,4}(?:[ -]?\d{2,4}){1,4}"
        r"|\(\d{3}\)[ -]?\d{3}[ -]\d{4}"
        r"|\b\d{3}[ -]\d{3}[ -]\d{4}"
        r"|\b0\d{2,4}[ -]?\d{3,4}[ -]?\d{3,4})(?!\w|\.\d)"
    ), lambda m: 9 <= _digit_count(m) <= 15),
    ("IP", re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"), lambda m: True),
    ("PERSON", re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Mx|Dr|Prof)\.? [A-Z][a-zA-Z'’-]+(?: [A-Z][a-zA-Z'’-]+)?"), lambda m: True),
]


@dataclass
class Redaction:
    text: str
    counts: dict[str, int] = field(default_factory=dict)
    _values: dict[str, str] = field(default_factory=dict, repr=False)

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    def describe(self) -> str:
        if not self.total:
            return "No personal identifiers detected."
        parts = [f"{n} {label.lower()}{'s' if n > 1 else ''}" for label, n in sorted(self.counts.items())]
        return "Redacted before analysis: " + ", ".join(parts) + "."


def redact(text: str, seen: dict[str, str] | None = None) -> Redaction:
    """Replaces identifiers with numbered placeholders; identical values share one placeholder."""
    values: dict[str, str] = dict(seen or {})
    counts: dict[str, int] = {}

    for label, pattern, accept in _PATTERNS:
        def _sub(match: re.Match) -> str:
            raw = match.group(0)
            if "[" in raw or not accept(raw):
                return raw
            if raw not in values:
                n = sum(1 for p in values.values() if p.startswith(f"[{label}_")) + 1
                values[raw] = f"[{label}_{n}]"
            counts[label] = counts.get(label, 0) + 1
            return values[raw]

        text = pattern.sub(_sub, text)

    return Redaction(text=text, counts=counts, _values=values)
