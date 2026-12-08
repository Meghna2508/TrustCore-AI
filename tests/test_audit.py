import sqlite3

import pytest

from agents.orchestrator import Orchestrator
from agents.reasoning_agent import SimulatedReasoningAgent
from agents.scenarios import SCENARIOS
from agents.stub_confidence import StubConfidenceEngine
from backend.database import AuditLog


class Crashing:
    def assess(self, request):
        raise RuntimeError("engine down")


@pytest.fixture
def audit():
    log = AuditLog(":memory:")
    yield log
    log.close()


def run(name, audit, engine=None):
    orch = Orchestrator(SimulatedReasoningAgent(), engine or StubConfidenceEngine(), audit=audit)
    return orch.handle(SCENARIOS[name][0])


def test_run_is_recorded_with_all_parts(audit):
    run("cyber", audit)
    row = audit.recent()[0]
    assert row["decision"] == "VERIFY" and row["risk_level"] == "MEDIUM"
    assert row["trust_status"] == "PROVISIONAL" and row["revision"] == 1
    p = row["payload"]
    assert p["verification"]["unsupported_claims"] == ["c3"]
    assert p["confidence"]["confidence_score"] == row["confidence_score"]
    assert p["risk"]["level"] == "MEDIUM" and p["decision"]["decision"] == "VERIFY"


def test_rerun_appends_linked_revision_and_flags_change(audit):
    run("routine", audit, engine=Crashing())   # fail-safe -> HUMAN_ESCALATION
    run("routine", audit)                      # healthy -> ANSWER
    first, second = audit.history("rtn-001")
    assert (first["decision"], second["decision"]) == ("HUMAN_ESCALATION", "ANSWER")
    assert second["revision"] == 2 and second["supersedes_id"] == first["id"]
    assert second["changed"] is True and first["changed"] is False


def test_same_decision_again_is_not_marked_changed(audit):
    run("routine", audit)
    run("routine", audit)
    assert audit.history("rtn-001")[1]["changed"] is False


def test_failed_engine_is_recorded_without_confidence(audit):
    run("routine", audit, engine=Crashing())
    row = audit.latest("rtn-001")
    assert row["confidence_score"] is None and "engine down" in row["engine_error"]


def test_escalations_recorded_only_for_human_escalation(audit):
    run("industrial", audit)
    run("routine", audit)
    esc = audit.escalations()
    assert len(esc) == 1 and esc[0]["incident_id"] == "ind-001"
    assert "Risk level is CRITICAL" in esc[0]["reasons"]


def test_log_is_append_only(audit):
    run("industrial", audit)  # creates a decisions row AND an escalations row
    assert len(audit.escalations()) == 1
    for sql in ("UPDATE decisions SET decision = 'ANSWER'", "DELETE FROM decisions",
                "UPDATE escalations SET risk_level = 'LOW'", "DELETE FROM escalations"):
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            audit._conn.execute(sql)


def test_persists_across_reopen(tmp_path):
    path = str(tmp_path / "audit.db")
    first = AuditLog(path)
    run("industrial", first)
    first.close()
    second = AuditLog(path)
    assert second.latest("ind-001")["decision"] == "HUMAN_ESCALATION"
    second.close()


def test_unknown_ids_return_none(audit):
    assert audit.get(999) is None and audit.latest("nope") is None
    assert audit.history("nope") == []