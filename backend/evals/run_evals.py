"""
Live evaluation against real models (uses your API keys and quota).

    python -m evals.run_evals                 # all cases
    python -m evals.run_evals gdpr-definition # selected ids

Clarification questions are skipped so every case runs unattended. A case passes
when the route, cited articles, risk band and governance outcome match `expect`.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

from app.agent.runner import AnalysisRunner
from app.schemas import Domain

RISK_ORDER = ["low", "medium", "high", "critical"]
CASES = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))


async def run_case(runner: AnalysisRunner, case: dict) -> tuple[dict, float]:
    started = time.perf_counter()
    final = None
    async for event in runner.start(case["query"], Domain(case["domain"])):
        if event["type"] in ("result", "clarification", "error"):
            final = event
    if final and final["type"] == "clarification":
        async for event in runner.resume(final["thread_id"], [], skip=True):
            if event["type"] in ("result", "error"):
                final = event
    result = (final or {}).get("result") or {"type": "error", "message": (final or {}).get("message", "no result")}
    return result, time.perf_counter() - started


def score(case: dict, result: dict) -> list[str]:
    expect, failures = case["expect"], []
    if result.get("type") != expect["type"]:
        return [f"type {result.get('type')} != {expect['type']} ({result.get('message', '')[:120]})"]
    if result["type"] != "analysis":
        return failures
    cited = {(s.get("citation") or "").replace("Art. ", "").replace("§", "").split("(")[0] for s in result["analysis"]["reasoning"]}
    failures += [f"missing citation {a}" for a in expect.get("cites", []) if a not in cited]
    failures += [f"unexpected citation {a}" for a in expect.get("not_cites", []) if a in cited]
    risk = RISK_ORDER.index(result["analysis"]["risk_level"])
    if "min_risk" in expect and risk < RISK_ORDER.index(expect["min_risk"]):
        failures.append(f"risk {result['analysis']['risk_level']} < {expect['min_risk']}")
    if "max_risk" in expect and risk > RISK_ORDER.index(expect["max_risk"]):
        failures.append(f"risk {result['analysis']['risk_level']} > {expect['max_risk']}")
    if "governance" in expect and result["governance"]["status"] != expect["governance"]:
        failures.append(f"governance {result['governance']['status']} != {expect['governance']}")
    return failures


async def main(selected: list[str]) -> int:
    runner = AnalysisRunner()
    cases = [c for c in CASES if not selected or c["id"] in selected]
    passed = 0
    for case in cases:
        result, seconds = await run_case(runner, case)
        failures = score(case, result)
        passed += not failures
        extra = ""
        if result.get("type") == "analysis":
            v = result["validation"]
            extra = f"risk={result['analysis']['risk_level']} gov={result['governance']['status']} grounding={v['grounding']} attempts={v['attempts']}"
        print(f"{'PASS' if not failures else 'FAIL'}  {case['id']:<24} {seconds:5.1f}s  {extra}")
        for f in failures:
            print(f"        - {f}")
    print(f"\n{passed}/{len(cases)} cases passed")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
