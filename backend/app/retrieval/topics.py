"""
Expert routing rules: scenario cues -> provisions a practitioner would always check.

These act as a third ranker alongside BM25 and dense retrieval (fused with RRF), so
"we lost a laptop" reliably pulls in the breach-notification articles even when the
wording shares no vocabulary with them.
"""
from __future__ import annotations

import re

from app.schemas import Domain

_RULES: dict[Domain, list[tuple[str, list[str]]]] = {
    Domain.GDPR: [
        (r"breach|leak|hack|ransomware|exfiltrat|unauthori[sz]ed (access|disclosure)|"
         r"\b(lost|stolen|misplaced|left)\b.{0,40}\b(laptop|device|phone|usb|drive|records|files|database|backup)|"
         r"misdirected|\b(sent|emailed|e-mailed|mailed|posted|shared|disclosed|uploaded)\b.{0,100}\bwrong\b|"
         r"accidental(ly)? (sent|emailed|disclosed|shared|published|exposed)|publicly (exposed|accessible)", ["33", "34", "32"]),
        (r"\bfines?\b|penalt|sanction|administrative fine|how much .* (fine|pay)", ["83"]),
        (r"\bconsent|opt[- ]?in|cookie", ["6", "7"]),
        (r"\bchild|minor|under 1[3-6]|parental|teen", ["8"]),
        (r"health|medical|patient|biometric|genetic|religio|ethnic|racial|sexual|trade union|political", ["9"]),
        (r"criminal (record|conviction|offen)", ["10"]),
        (r"eras(e|ure)|delet|right to be forgotten|forget", ["17"]),
        (r"access request|subject access|\bdsar\b|\bsar\b|copy of (my|their|his|her) (personal )?data|right of access", ["15", "12"]),
        (r"rectif|correct(ion)? (of|to) (my|their|the) data|inaccurate", ["16"]),
        (r"portab", ["20"]),
        (r"\bobject(ion)?\b|direct marketing|newsletter|marketing (email|message|campaign)", ["21"]),
        (r"automated decision|automatic(ally)?\b.{0,40}\b(reject|decid|approv|declin|den(y|ies)|scor|hir|fir)|"
         r"profiling|algorithm|credit scor|\bai\b|\bml\b|machine learning", ["22"]),
        (r"processor|vendor|sub-?processor|outsourc|saas|cloud provider|service provider", ["28"]),
        (r"\bdpia\b|impact assessment|high[- ]risk processing|large[- ]scale monitoring", ["35"]),
        (r"\bdpo\b|data protection officer", ["37", "38", "39"]),
        (r"transfer|third countr|outside the (eu|eea)|adequacy|standard contractual|\bsccs?\b|\bus\b servers?|united states|india|china", ["44", "46", "49"]),
        (r"retain|retention|how long|storage limitation|keep (the )?data", ["5"]),
        (r"what is|definition|define|meaning of|personal data\?|count as personal|considered (as )?personal|pseudonym|anonymi", ["4"]),
        (r"territorial|outside the eu|non-eu|established in|offer(ing)? goods|monitor(ing)? (the )?behaviou?r", ["3"]),
        (r"legitimate interest|lawful basis|legal basis|lawful(ly|ness)?|legal obligation|contract(ual)? necessity", ["6"]),
        (r"privacy notice|privacy policy|transparen|inform (the )?(users|customers|data subjects)", ["13", "14"]),
        (r"security|encrypt|password|access control|mfa|two[- ]factor", ["32"]),
        (r"records? of processing|\bropa\b", ["30"]),
        (r"by design|by default", ["25"]),
        (r"joint controller", ["26"]),
        (r"compensation|damages|\bsue\b|lawsuit|liabilit", ["82"]),
        (r"complain|supervisory authority|\bico\b|\bcnil\b|\bdpc\b|regulator", ["77"]),
    ],
    Domain.CCPA: [
        (r"\bsell|\bsale\b|\bsold\b|data broker", ["1798.120", "1798.135"]),
        (r"\bshar(e|es|ing)\b|cross[- ]context|targeted advertising|behavio(u)?ral advertising|retargeting|ad network", ["1798.120", "1798.140"]),
        (r"delet|eras(e|ure)", ["1798.105"]),
        (r"correct|rectif|inaccurate", ["1798.106"]),
        (r"right to know|access request|what (personal )?information|disclos|categories of (personal )?information", ["1798.110", "1798.115"]),
        (r"opt[- ]?out|do not sell|global privacy control|\bgpc\b|preference signal", ["1798.120", "1798.135"]),
        (r"sensitive|precise geolocation|geolocation|biometric|health|racial|religio|sexual orientation|union membership|social security", ["1798.121", "1798.140"]),
        (r"\bminor|child|under 1[36]|teen", ["1798.120"]),
        (r"discriminat|retaliat|loyalty|financial incentive|discount|price difference", ["1798.125"]),
        (r"breach|hack|leak|stolen|unauthori[sz]ed|exfiltrat", ["1798.150"]),
        (r"\bfines?\b|penalt|enforce|attorney general|damages|lawsuit|\bsue\b|private right of action|statutory damages", ["1798.155", "1798.199.90", "1798.150"]),
        (r"exempt|exception|hipaa|employee|b2b|glba|fcra|de-?identified|aggregate|publicly available", ["1798.145", "1798.146"]),
        (r"service provider|contractor|vendor|third[- ]part", ["1798.100", "1798.140"]),
        (r"notice at collection|privacy policy|privacy notice|inform (the )?consumers", ["1798.100", "1798.130"]),
        (r"what is|definition|define|meaning of|considered|count as|qualif", ["1798.140"]),
        (r"appl(y|ies)|threshold|annual (gross )?revenue|\$25|covered business", ["1798.140"]),
        (r"retain|retention|how long", ["1798.100"]),
        (r"response time|45 days|how long .* respond|verif", ["1798.130"]),
        (r"\bagency\b|\bcppa\b|rulemaking", ["1798.185", "1798.199.40"]),
    ],
}

_COMPILED = {d: [(re.compile(p, re.I), arts) for p, arts in rules] for d, rules in _RULES.items()}


def topic_articles(domain: Domain, query: str, limit: int = 5) -> list[str]:
    """Articles suggested by expert rules, most specific (first-matching) rule first."""
    out: list[str] = []
    for pattern, articles in _COMPILED.get(domain, []):
        if pattern.search(query):
            for a in articles:
                if a not in out:
                    out.append(a)
    return out[:limit]
