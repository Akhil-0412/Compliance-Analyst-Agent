import json
from dataclasses import replace

import pytest
from conftest import make_analysis
from fastapi.testclient import TestClient

from app import main
from app.config import settings


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c


def sse_events(response) -> list[dict]:
    return [json.loads(line[5:].strip()) for line in response.iter_lines() if line.startswith("data:")]


def test_health_reports_corpora_and_models(client, fake_llm):
    fake_llm()
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["domains"]["GDPR"]["articles"] == 99
    assert body["domains"]["CCPA"]["grounding"] == "statute"
    assert body["domains"]["FDA"]["grounding"] == "web"


def test_stream_emits_protocol_events(client, fake_llm):
    fake_llm(analyses=[make_analysis("Art. 4(1)", risk="low")])
    with client.stream("POST", "/api/analyze/stream", json={"query": "Is an IP address personal data?", "domain": "GDPR"}) as r:
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        events = sse_events(r)
    types = [e["type"] for e in events]
    assert types[0] == "session" and types[-2:] == ["result", "done"]
    assert {"step", "detail"} <= set(types)


def test_resume_stream_round_trip(client, fake_llm):
    fake_llm(clarity={"needs_clarification": True, "reason": "r", "questions": ["Encrypted?"]},
             analyses=[make_analysis("Art. 33(1)")])
    with client.stream("POST", "/api/analyze/stream", json={"query": "We lost a laptop with client files", "domain": "GDPR"}) as r:
        clarification = [e for e in sse_events(r) if e["type"] == "clarification"][0]
    with client.stream("POST", "/api/analyze/resume", json={"thread_id": clarification["thread_id"], "answers": ["Encrypted? Yes"]}) as r:
        result = [e for e in sse_events(r) if e["type"] == "result"][0]["result"]
    assert result["type"] == "analysis" and result["clarifications"] == ["Encrypted? Yes"]


def test_non_streaming_endpoint(client, fake_llm):
    fake_llm(analyses=[make_analysis("§1798.105(a)", risk="low")])
    body = client.post("/api/analyze", json={"query": "Can a consumer ask us to delete their data?", "domain": "CCPA"}).json()
    assert body["type"] == "result" and body["result"]["domain"] == "CCPA"
    assert [s["node"] for s in body["steps"]][-1] == "govern"


@pytest.mark.parametrize("payload", [{"query": "  "}, {"query": "x" * 5000}, {"query": "valid query", "domain": "HIPAA"}])
def test_input_validation(client, payload):
    assert client.post("/api/analyze/stream", json=payload).status_code == 422


def test_rate_limit(client, fake_llm, monkeypatch):
    fake_llm()
    monkeypatch.setattr(main, "settings", replace(settings, rate_limit_per_minute=2))
    main._hits.clear()
    codes = [client.post("/api/analyze", json={"query": "hello"}, headers={"X-Forwarded-For": "203.0.113.9"}).status_code
             for _ in range(3)]
    assert codes == [200, 200, 429]


def test_api_key_is_enforced_when_configured(client, fake_llm, monkeypatch):
    fake_llm()
    monkeypatch.setattr(main, "settings", replace(settings, api_key="s3cret-key-123456", rate_limit_per_minute=0))
    assert client.post("/api/analyze", json={"query": "hello"}).status_code == 401
    assert client.post("/api/analyze", json={"query": "hello"}, headers={"X-API-Key": "s3cret-key-123456"}).status_code == 200
