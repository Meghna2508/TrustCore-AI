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
    latest = second.latest("ind-001")
    assert latest is not None and latest["decision"] == "HUMAN_ESCALATION"
    second.close()


def test_unknown_ids_return_none(audit):
    assert audit.get(999) is None and audit.latest("nope") is None
    assert audit.history("nope") == []


# ---------------------------------------------------------------- human review
from backend.database import EscalationNotFound, StaleEscalation  # noqa: E402


def first_escalation(audit):
    return audit.escalations()[0]


def test_escalation_starts_pending_and_carries_proposed_action(audit):
    run("industrial", audit)
    e = first_escalation(audit)
    assert e["status"] == "PENDING" and e["superseded"] is False
    assert e["proposed_action"] == "Emergency shutdown of furnace line 2"


def test_review_changes_status_and_latest_review_wins(audit):
    run("industrial", audit)
    eid = first_escalation(audit)["id"]
    audit.record_review(eid, "APPROVED", "S. Kumar", "confirmed on site")
    assert audit.get_escalation(eid)["status"] == "APPROVED"
    audit.record_review(eid, "REJECTED", "A. Rao")
    assert audit.get_escalation(eid)["status"] == "REJECTED"
    assert [r["outcome"] for r in audit.reviews(eid)] == ["REJECTED", "APPROVED"]
    assert audit.escalations(status="PENDING") == []


def test_review_input_validation(audit):
    run("industrial", audit)
    eid = first_escalation(audit)["id"]
    with pytest.raises(EscalationNotFound):
        audit.record_review(999, "APPROVED", "x")
    with pytest.raises(ValueError):
        audit.record_review(eid, "MAYBE", "x")
    with pytest.raises(ValueError):
        audit.record_review(eid, "APPROVED", "   ")
    assert audit.reviews() == []


def test_superseded_escalation_cannot_be_reviewed(audit):
    run("industrial", audit)
    run("industrial", audit)  # re-run: the first escalation is now stale
    newest, oldest = audit.escalations()
    assert oldest["superseded"] is True and newest["superseded"] is False
    with pytest.raises(StaleEscalation):
        audit.record_review(oldest["id"], "APPROVED", "S. Kumar")
    audit.record_review(newest["id"], "APPROVED", "S. Kumar")
    assert [e["id"] for e in audit.escalations(current_only=True)] == [newest["id"]]


def test_reviews_are_append_only(audit):
    run("industrial", audit)
    audit.record_review(first_escalation(audit)["id"], "APPROVED", "S. Kumar")
    for sql in ("UPDATE reviews SET outcome = 'REJECTED'", "DELETE FROM reviews"):
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            audit._conn.execute(sql)


def test_summary_counts(audit):
    run("industrial", audit)
    run("routine", audit, engine=Crashing())  # fail-safe escalation...
    run("routine", audit)                     # ...then ANSWER: changed + first one stale
    run("cyber", audit)
    s = audit.summary()
    assert s["total_runs"] == 4 and s["incidents"] == 3 and s["changed_decisions"] == 1
    assert s["by_decision"]["HUMAN_ESCALATION"] == 2 and s["by_decision"]["ANSWER"] == 1
    assert s["by_decision"]["VERIFY"] == 1 and s["by_decision"]["REASSESS"] == 0
    assert s["by_risk"]["CRITICAL"] == 1 and s["by_risk"]["MEDIUM"] == 1
    assert s["escalations"] == {"PENDING": 1, "APPROVED": 0, "REJECTED": 0}
    audit.record_review(audit.escalations(current_only=True)[0]["id"], "APPROVED", "S. Kumar")
    assert audit.summary()["escalations"] == {"PENDING": 0, "APPROVED": 1, "REJECTED": 0}


def test_summary_on_empty_log_has_all_keys_at_zero(audit):
    s = audit.summary()
    assert s["total_runs"] == 0 and s["last_run_at"] is None
    assert set(s["by_decision"]) == {"ANSWER", "VERIFY", "CLARIFY", "SPECIALIST_REVIEW",
                                     "HUMAN_ESCALATION", "REASSESS"}
    assert set(s["by_risk"]) == {"LOW", "MEDIUM", "HIGH", "CRITICAL"}


# ---------------------------------------------------------------- analytics in /summary
def test_summary_analytics_fields(audit):
    run("industrial", audit)
    run("routine", audit)
    run("cyber", audit)
    run("adversarial", audit)
    run("routine", audit, engine=Crashing())
    s = audit.summary()
    assert sum(s["trust"].values()) == 5 and s["trust"]["UNAVAILABLE"] == 1
    assert sum(b["count"] for b in s["confidence_histogram"]) == 4  # the crashed run has no score
    assert len(s["confidence_histogram"]) == 10
    assert s["adversarial_runs"] == 1 and s["engine_failures"] == 1
    assert s["high_risk_incidents"] == 1  # only industrial; rtn-001's latest run is the fail-safe (LOW)
    assert len(s["runs_by_day"]) == 1 and s["runs_by_day"][0]["runs"] == 5
    assert s["runs_by_day"][0]["escalations"] == 3  # industrial, adversarial, fail-safe
    assert s["oldest_pending_at"] is not None


def test_summary_analytics_on_empty_log(audit):
    s = audit.summary()
    assert s["trust"] == {"TRUSTED": 0, "PROVISIONAL": 0, "UNTRUSTED": 0, "UNAVAILABLE": 0}
    assert [b["count"] for b in s["confidence_histogram"]] == [0] * 10
    assert s["runs_by_day"] == [] and s["oldest_pending_at"] is None
    assert s["engine_failures"] == s["adversarial_runs"] == s["high_risk_incidents"] == 0


def test_perfect_score_lands_in_last_histogram_bucket(audit):
    run("routine", audit)
    s = audit.summary()
    assert s["confidence_histogram"][-1]["bucket"] == "0.9-1.0"