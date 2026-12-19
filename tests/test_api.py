import pytest
from fastapi.testclient import TestClient

from agents.orchestrator import Orchestrator
from agents.reasoning_agent import SimulatedReasoningAgent
from agents.scenarios import SCENARIOS
from agents.stub_confidence import StubConfidenceEngine
from backend.database import AuditLog
from backend.main import create_app


@pytest.fixture
def client():
    audit = AuditLog(":memory:")
    orch = Orchestrator(SimulatedReasoningAgent(), StubConfidenceEngine(), audit=audit)
    yield TestClient(create_app(orchestrator=orch, audit=audit))
    audit.close()


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_lists_all_scenarios(client):
    assert {s["name"] for s in client.get("/scenarios").json()} == set(SCENARIOS)


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_run_each_scenario(client, name):
    r = client.post(f"/scenarios/{name}/run")
    assert r.status_code == 200
    assert r.json()["decision"]["decision"] == SCENARIOS[name][1].value


def test_unknown_scenario_404(client):
    assert client.post("/scenarios/nope/run").status_code == 404


def test_run_is_logged_and_queryable(client):
    client.post("/scenarios/industrial/run")
    client.post("/scenarios/industrial/run")
    rows = client.get("/decisions").json()
    assert len(rows) == 2 and rows[0]["revision"] == 2
    assert client.get(f"/decisions/{rows[0]['id']}").json()["incident_id"] == "ind-001"
    assert len(client.get("/incidents/ind-001/history").json()) == 2
    assert len(client.get("/escalations").json()) == 2


def test_missing_records_404(client):
    assert client.get("/decisions/999").status_code == 404
    assert client.get("/incidents/nope/history").status_code == 404


def test_custom_incident_without_claims_asks_for_clarification(client):
    body = {"incident_id": "new-1", "query": "Something odd", "domain": "cyber",
            "proposed_action": {"description": "Look into it", "domain": "cyber",
                                "severity": 1, "reversible": True}}
    r = client.post("/incidents", json=body)
    assert r.status_code == 200 and r.json()["decision"]["decision"] == "CLARIFY"


def test_invalid_incident_rejected(client):
    assert client.post("/incidents", json={"incident_id": "x"}).status_code == 422


# ---------------------------------------------------------------- review, summary, CORS
def pending_id(client):
    rows = client.get("/escalations", params={"status": "PENDING", "current_only": "true"}).json()
    return rows[0]["id"]


def test_review_flow_over_http(client):
    client.post("/scenarios/industrial/run")
    eid = pending_id(client)
    r = client.post(f"/escalations/{eid}/review",
                    json={"outcome": "APPROVED", "reviewer": " S. Kumar ", "note": "ok"})
    assert r.status_code == 201
    body = r.json()
    assert body["outcome"] == "APPROVED" and body["reviewer"] == "S. Kumar"
    assert body["action_executed"] is False
    assert client.get("/escalations", params={"status": "PENDING"}).json() == []
    detail = client.get(f"/escalations/{eid}").json()
    assert detail["status"] == "APPROVED" and len(detail["reviews"]) == 1
    assert client.get("/reviews").json()[0]["incident_id"] == "ind-001"


@pytest.mark.parametrize("body", [
    {"outcome": "MAYBE", "reviewer": "x"},
    {"outcome": "APPROVED", "reviewer": "   "},
    {"outcome": "APPROVED"},
    {"outcome": "APPROVED", "reviewer": "x", "note": "n" * 1001},
])
def test_invalid_review_is_rejected(client, body):
    client.post("/scenarios/industrial/run")
    assert client.post(f"/escalations/{pending_id(client)}/review", json=body).status_code == 422
    assert client.get("/reviews").json() == []


def test_review_unknown_and_stale_escalations(client):
    ok = {"outcome": "APPROVED", "reviewer": "x"}
    assert client.post("/escalations/999/review", json=ok).status_code == 404
    assert client.get("/escalations/999").status_code == 404
    client.post("/scenarios/industrial/run")
    old = pending_id(client)
    client.post("/scenarios/industrial/run")
    assert client.post(f"/escalations/{old}/review", json=ok).status_code == 409
    assert client.post(f"/escalations/{pending_id(client)}/review", json=ok).status_code == 201


def test_escalation_filters_validated(client):
    assert client.get("/escalations", params={"status": "BOGUS"}).status_code == 422


def test_summary_endpoint(client):
    client.post("/scenarios/industrial/run")
    client.post("/scenarios/routine/run")
    s = client.get("/summary").json()
    assert s["total_runs"] == 2 and s["by_decision"]["ANSWER"] == 1
    assert s["escalations"]["PENDING"] == 1


def test_cors_allows_dashboard_origin_only(client):
    ask = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
    good = client.options("/escalations/1/review", headers={**ask, "Origin": "http://localhost:5173"})
    assert good.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.options("/escalations/1/review", headers={**ask, "Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in bad.headers


def test_summary_endpoint_has_analytics_fields(client):
    client.post("/scenarios/adversarial/run")
    s = client.get("/summary").json()
    for key in ("trust", "confidence_histogram", "runs_by_day", "engine_failures",
                "adversarial_runs", "high_risk_incidents", "oldest_pending_at"):
        assert key in s
    assert s["adversarial_runs"] == 1 and s["oldest_pending_at"] is not None


def test_cors_regex_allows_vercel_style_origins(monkeypatch):
    monkeypatch.setenv("TRUSTCORE_CORS_ORIGIN_REGEX", r"https://.*\.vercel\.app")
    audit = AuditLog(":memory:")
    orch = Orchestrator(SimulatedReasoningAgent(), StubConfidenceEngine(), audit=audit)
    c = TestClient(create_app(orchestrator=orch, audit=audit))
    ask = {"Access-Control-Request-Method": "GET"}
    ok = c.options("/summary", headers={**ask, "Origin": "https://trustcore-ai-abc123.vercel.app"})
    assert ok.headers.get("access-control-allow-origin") == "https://trustcore-ai-abc123.vercel.app"
    bad = c.options("/summary", headers={**ask, "Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in bad.headers
    audit.close()


def _app_for_seed_test():
    audit = AuditLog(":memory:")
    orch = Orchestrator(SimulatedReasoningAgent(), StubConfidenceEngine(), audit=audit)
    return audit, orch


def test_demo_seeding_is_opt_in(monkeypatch):
    monkeypatch.delenv("TRUSTCORE_SEED_DEMO", raising=False)
    audit, orch = _app_for_seed_test()
    create_app(orchestrator=orch, audit=audit)
    assert audit.summary()["total_runs"] == 0


def test_demo_seeding_runs_every_scenario_once_and_never_twice(monkeypatch):
    monkeypatch.setenv("TRUSTCORE_SEED_DEMO", "1")
    audit, orch = _app_for_seed_test()
    create_app(orchestrator=orch, audit=audit)
    assert audit.summary()["total_runs"] == len(SCENARIOS)
    create_app(orchestrator=orch, audit=audit)  # log is no longer empty
    assert audit.summary()["total_runs"] == len(SCENARIOS)