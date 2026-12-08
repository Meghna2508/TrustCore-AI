"""Orchestration + the real Confidence Intelligence Engine.
Skipped automatically when the confidence_engine package is not present."""
import pytest

pytest.importorskip("confidence_engine")

from confidence_engine import ConfidenceEngine  # noqa: E402

from agents.orchestrator import Orchestrator  # noqa: E402
from agents.reasoning_agent import SimulatedReasoningAgent  # noqa: E402
from agents.scenarios import SCENARIOS  # noqa: E402
from shared.schemas import ConfidenceAssessment, DecisionType as D  # noqa: E402

# Known mismatch: the engine reports verification-derived signals (contradictions,
# very low source reliability) in adversarial_findings, which we escalate on.
OPEN_CONTRACT_ISSUE = pytest.mark.xfail(
    reason="engine puts non-adversarial findings in adversarial_findings", strict=False)

CASES = [
    pytest.param("industrial", id="industrial"),
    pytest.param("cyber", id="cyber"),
    pytest.param("outage", id="outage"),
    pytest.param("routine", id="routine"),
    pytest.param("contradictory", id="contradictory", marks=OPEN_CONTRACT_ISSUE),
    pytest.param("no_evidence", id="no_evidence", marks=OPEN_CONTRACT_ISSUE),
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