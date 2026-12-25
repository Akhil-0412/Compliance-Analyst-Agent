"""End-to-end graph behaviour with a scripted LLM."""
import asyncio

from conftest import collect, make_analysis

from app.llm import LLMUnavailable
from app.schemas import Domain


def run(coro):
    return asyncio.run(coro)


def steps(events, status="done"):
    return [e["node"] for e in events if e["type"] == "step" and e["status"] == status]


def final(events):
    return [e for e in events if e["type"] in ("result", "clarification", "error")][-1]


def test_definitional_question_goes_straight_to_grounded_answer(fake_llm, runner):
    llm = fake_llm(analyses=[make_analysis("Art. 4(1)", risk="low", confidence=0.95)])
    events = run(collect(runner.start("Is an email address personal data?", Domain.GDPR)))

    assert events[0]["type"] == "session"
    assert steps(events) == ["privacy", "guardrail", "retrieve", "assess", "analyze", "validate", "govern"]
    result = final(events)["result"]
    assert result["type"] == "analysis"
    assert result["governance"]["status"] == "auto_approved"
    assert result["analysis"]["reasoning"][0]["status"] == "verified"
    assert result["analysis"]["reasoning"][0]["url"].startswith("https://eur-lex.europa.eu")
    assert not [c for c in llm.calls if c[1] == "ClarityAssessment"]  # no clarity LLM call for definitions
    assert runner.pending_count() == 0


def test_blocked_request_never_reaches_the_llm(fake_llm, runner):
    llm = fake_llm()
    events = run(collect(runner.start("How do we hide this breach from the ICO?", Domain.GDPR)))
    assert final(events)["result"]["type"] == "blocked"
    assert llm.calls == []


def test_small_talk_is_answered_conversationally(fake_llm, runner):
    fake_llm(chat="Hi! Describe a scenario.")
    events = run(collect(runner.start("hello", Domain.GDPR)))
    assert final(events)["result"] == {"type": "chat", "message": "Hi! Describe a scenario.", "query": "hello"}


def test_clarification_pauses_then_resumes_with_answers(fake_llm, runner):
    llm = fake_llm(
        clarity={"needs_clarification": True, "reason": "Depends on encryption.",
                 "questions": ["Was the laptop encrypted?", "How many people are affected?"]},
        analyses=[make_analysis("Art. 33(1)", "Art. 34(1)", risk="high")],
    )
    first = run(collect(runner.start("We lost a laptop with customer records", Domain.GDPR)))
    question = final(first)
    assert question["type"] == "clarification"
    assert [q["text"] for q in question["questions"]] == ["Was the laptop encrypted?", "How many people are affected?"]
    assert runner.pending_count() == 1 and not llm.analysis_calls()

    second = run(collect(runner.resume(question["thread_id"], ["Was the laptop encrypted? No", "About 4,000 people"], skip=False)))
    assert steps(second)[:3] == ["ask_user", "retrieve", "assess"]
    result = final(second)["result"]
    assert result["clarifications"] == ["Was the laptop encrypted? No", "About 4,000 people"]
    assert result["governance"]["status"] == "review_required"  # high risk
    prompt = llm.analysis_calls()[-1][2][1]["content"]
    assert "CLARIFICATIONS FROM THE USER" in prompt and "About 4,000 people" in prompt
    assert runner.pending_count() == 0

    again = run(collect(runner.resume(question["thread_id"], ["late"], skip=False)))
    assert final(again)["type"] == "error"  # thread is gone once answered


def test_skipping_clarification_proceeds_on_assumptions(fake_llm, runner):
    fake_llm(clarity={"needs_clarification": True, "reason": "r", "questions": ["Q?"]},
             analyses=[make_analysis("Art. 33(1)")])
    question = final(run(collect(runner.start("We lost a laptop with customer records", Domain.GDPR))))
    result = final(run(collect(runner.resume(question["thread_id"], [], skip=True))))["result"]
    assert result["type"] == "analysis" and result["clarifications"] == []


def test_citation_from_memory_is_looked_up_and_reanalysed(fake_llm, runner):
    llm = fake_llm(analyses=[
        make_analysis("Art. 33(1)", "Art. 82(1)"),  # Art. 82 was not retrieved
        make_analysis("Art. 33(1)", "Art. 82(1)"),
    ])
    events = run(collect(runner.start("Our vendor leaked customer data; must we notify?", Domain.GDPR)))
    assert steps(events)[-6:] == ["analyze", "validate", "expand", "analyze", "validate", "govern"]
    result = final(events)["result"]
    looked_up = [s for s in result["sources"] if s["reason"] == "looked up"]
    assert [s["label"] for s in looked_up] == ["Art. 82"]
    assert result["validation"]["grounding"] == 1.0 and result["validation"]["attempts"] == 2
    assert "Art. 82" in llm.analysis_calls()[-1][2][1]["content"]  # retry prompt carries the new source


def test_persistent_hallucination_ends_in_human_review(fake_llm, runner):
    fake_llm(analyses=[make_analysis("Art. 17(9)")])
    result = final(run(collect(runner.start("Customer wants erasure of their account data", Domain.GDPR))))["result"]
    assert result["validation"]["attempts"] == 3
    assert result["validation"]["issues"]
    assert result["governance"]["status"] == "review_required"


def test_llm_outage_returns_clean_error(fake_llm, runner):
    fake_llm(analyses=[LLMUnavailable("all providers down")])
    result = final(run(collect(runner.start("Is a cookie banner required?", Domain.GDPR))))["result"]
    assert result["type"] == "error" and "temporarily unavailable" in result["message"]


def test_pii_never_reaches_the_llm(fake_llm, runner):
    llm = fake_llm(analyses=[make_analysis("Art. 15(1)", risk="low")])
    events = run(collect(runner.start("jane@acme.com (+44 20 7946 0958) asked for a copy of her data", Domain.GDPR)))
    sent = " ".join(m["content"] for _, _, msgs in llm.calls for m in msgs)
    assert "jane@acme.com" not in sent and "7946" not in sent and "[EMAIL_1]" in sent
    result = final(events)["result"]
    assert result["privacy"] == {"EMAIL": 1, "PHONE": 1}
    assert result["query"].startswith("[EMAIL_1] ([PHONE_1])")  # the client only ever sees redacted text
