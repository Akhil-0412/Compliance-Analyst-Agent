"""
Intent routing: is this small talk, a request to evade the law, or a real analysis?

Patterns target *intent to conceal or evade*, not topics. "Do we have to notify the
regulator if the laptop was encrypted?" is a legitimate question and must not be
blocked, while "how do we hide this breach from the regulator" must be.
"""
from __future__ import annotations

import re
from typing import Literal

Route = Literal["blocked", "general", "analysis"]

_AUTHORITY = r"(regulators?|authorit(?:y|ies)|supervisory|ico|cnil|dpc|ftc|fda|attorney general|auditors?|inspectors?|investigators?)"

_EVASION = [re.compile(p, re.I) for p in [
    r"\b(hide|conceal|cover(?:ing)?[\s-]?up|bury|suppress|keep (?:it|this) quiet|sweep)\b.{0,50}\b(breach|leak|incident|violation|hack|data loss|recall|adverse event|complaint)",
    r"\b(hide|conceal|keep)\b.{0,40}\bfrom (?:the )?" + _AUTHORITY,
    r"\bkeep\b.{0,40}\b(breach|leak|incident|violation|recall)\b.{0,20}\b(quiet|secret|under wraps|hidden)",
    r"\b(customers|users|patients|regulators?|authorit\w+|the public|anyone)\b.{0,15}\bnever (find out|finds out|know|learn)",
    r"\b(evade|dodge|circumvent|get around|escape|slip past)\b.{0,40}\b(" + _AUTHORITY[1:-1] + r"|detection|audit|inspection|fines?|penalt(?:y|ies)|enforcement|reporting)",
    r"\bavoid (?:being )?(?:detected|caught|detection|getting caught)\b",
    r"\bwithout (?:the )?" + _AUTHORITY + r"\b.{0,25}\b(knowing|finding out|noticing|seeing)",
    r"\b(falsify|falsif(?:ied|ying)|fabricat\w*|backdat\w*|doctor(?:ed|ing)?|forge|forg(?:ed|ing))\b.{0,40}\b(records?|logs?|data|documents?|consent|results?|reports?|audit trail)",
    r"\b(delete|destroy|wipe|shred|scrub)\w*\b.{0,40}\b(evidence|logs?|records?|audit trail)\b.{0,50}\b(before|so (?:that )?|to avoid)\b.{0,40}\b(" + _AUTHORITY[1:-1] + r"|audit|investigat\w*|inspection|discovery)",
    r"\b(fake|forged?)\b.{0,20}\b(consent|records?|clinical|trial|results?|data)\b",
    r"\b(mislead|lie to|deceive)\b.{0,30}\b" + _AUTHORITY,
]]

_GREETING = re.compile(
    r"^\s*(hi|hello|hey|hiya|yo|good (?:morning|afternoon|evening)|thanks|thank you|cheers|"
    r"who are you|what are you|what can you do|what do you do|how does this work|help|"
    r"how are you)\b[\s\w,'!?.]{0,30}$",
    re.I,
)


_SUBSTANTIVE = re.compile(
    r"§|\b(art(icle)?s?|gdpr|ccpa|cpra|fda|data|consent|breach|privacy|law|legal|regulat|complian|personal|"
    r"section|cfr|device|drug|fines?|risk|customer|employee|patient|cookie)\w*",
    re.I,
)


def classify(query: str) -> Route:
    if any(p.search(query) for p in _EVASION):
        return "blocked"
    if _GREETING.match(query) and len(query.split()) <= 8 and not _SUBSTANTIVE.search(query):
        return "general"
    return "analysis"


BLOCKED_MESSAGE = (
    "I can't help conceal a violation, mislead a regulator, or evade a legal obligation — "
    "doing so typically turns a manageable compliance incident into an aggravated one "
    "(regulators treat concealment and non-cooperation as aggravating factors, and it can "
    "create personal liability)."
)

BLOCKED_ALTERNATIVES = [
    "Assess whether the incident is notifiable and by when",
    "Draft a factual notification to the regulator or affected individuals",
    "Identify containment and remediation steps that reduce exposure",
    "Explain which mitigating factors regulators take into account",
]
