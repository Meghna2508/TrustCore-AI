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