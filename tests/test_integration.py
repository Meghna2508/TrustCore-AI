"""Orchestration + the real Confidence Intelligence Engine.
Skipped automatically when the confidence_engine package is not present."""
import pytest

pytest.importorskip("confidence_engine")

from confidence_engine import ConfidenceEngine  # noqa: E402

from agents.orchestrator import Orchestrator  # noqa: E402
from agents.reasoning_agent import SimulatedReasoningAgent  # noqa: E402
from agents.scenarios import SCENARIOS  # noqa: E402
from shared.schemas import ConfidenceAssessment, DecisionType as D  # noqa: E402

CASES = [
    pytest.param("industrial", id="industrial"),
    pytest.param("cyber", id="cyber"),
    pytest.param("outage", id="outage"),
    pytest.param("routine", id="routine"),
    pytest.param("contradictory", id="contradictory"),
    pytest.param("no_evidence", id="no_evidence"),
    pytest.param("adversarial", id="adversarial"),
]


@pytest.fixture(scope="module")
def orch():
    return Orchestrator(SimulatedReasoningAgent(), ConfidenceEngine())


@pytest.mark.parametrize("name", CASES)
def test_scenario_decision_with_real_engine(orch, name):
    incident, expected = SCENARIOS[name]
    assert orch.handle(incident).decision.decision == expected


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_real_output_is_contract_valid_and_never_a_failsafe(orch, name):
    r = orch.handle(SCENARIOS[name][0])
    assert r.engine_error is None
    ConfidenceAssessment.model_validate(r.confidence.model_dump())


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_safety_holds_with_real_engine(orch, name):
    r = orch.handle(SCENARIOS[name][0])
    if r.decision.decision == D.ANSWER:
        assert r.risk.level.value == "LOW" and r.confidence.trust_status.value == "TRUSTED"
        assert r.confidence.confidence_score >= 0.80


def test_high_real_confidence_still_escalates_critical_risk(orch):
    r = orch.handle(SCENARIOS["industrial"][0])
    assert r.confidence.confidence_score > 0.9
    assert r.decision.decision == D.HUMAN_ESCALATION


def test_real_engine_flags_manipulation_language_in_the_query(orch):
    r = orch.handle(SCENARIOS["adversarial"][0])
    kinds = " ".join(r.confidence.adversarial_findings)
    assert "instruction-override" in kinds and "manipulation" in kinds
    assert r.decision.decision == D.HUMAN_ESCALATION