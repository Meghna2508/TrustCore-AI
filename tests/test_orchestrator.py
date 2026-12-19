import time

import pytest

from agents.orchestrator import Orchestrator
from agents.reasoning_agent import SimulatedReasoningAgent
from agents.scenarios import SCENARIOS
from agents.stub_confidence import StubConfidenceEngine
from shared.schemas import DecisionType as D


def make(engine=None, **kw):
    return Orchestrator(SimulatedReasoningAgent(), engine or StubConfidenceEngine(), **kw)


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_scenario_gets_expected_decision(name):
    incident, expected = SCENARIOS[name]
    assert make().handle(incident).decision.decision == expected


def test_industrial_escalates_despite_high_confidence():
    r = make().handle(SCENARIOS["industrial"][0])
    assert r.confidence is not None
    assert r.confidence.confidence_score >= 0.80
    assert r.decision.decision == D.HUMAN_ESCALATION
    assert r.destination == "human_escalation_queue"


def test_cyber_verifies_and_flags_unsupported_lateral_movement():
    r = make().handle(SCENARIOS["cyber"][0])
    assert r.verification.unsupported_claims == ["c3"]


class Crashing:
    def assess(self, request):
        raise RuntimeError("engine down")


class Garbage:
    def assess(self, request):
        return {"confidence_score": 0.99}


class Slow:
    def assess(self, request):
        time.sleep(0.5)


class DoublePenalty:
    """Reports a score with the penalty subtracted twice."""
    def assess(self, request):
        a = StubConfidenceEngine().assess(request).model_dump()
        a["confidence_score"] = max(0, a["confidence_score"] - a["dependency_penalty"])
        return a


@pytest.mark.parametrize("engine", [Crashing(), Garbage(), DoublePenalty()])
def test_bad_engine_output_escalates_to_human(engine):
    r = make(engine).handle(SCENARIOS["routine"][0])  # would normally ANSWER
    assert r.decision.decision == D.HUMAN_ESCALATION
    assert r.engine_error


def test_slow_engine_times_out_and_escalates():
    start = time.time()
    r = make(Slow(), engine_timeout=0.05).handle(SCENARIOS["routine"][0])
    assert r.decision.decision == D.HUMAN_ESCALATION
    assert time.time() - start < 0.4


def test_audit_hook_receives_every_run():
    class Spy:
        def __init__(self): self.seen = []
        def record(self, result): self.seen.append(result.incident_id)
    spy = Spy()
    orch = make(audit=spy)
    for incident, _ in SCENARIOS.values():
        orch.handle(incident)
    assert len(spy.seen) == len(SCENARIOS)


def test_adversarial_scenario_reports_findings_and_escalates():
    r = make().handle(SCENARIOS["adversarial"][0])
    assert r.confidence is not None
    findings = r.confidence.adversarial_findings
    assert any("instruction-override" in f for f in findings)
    assert any("manipulation" in f for f in findings)
    assert r.risk.level.value == "LOW"          # escalated because of the findings, not the risk
    assert r.decision.decision == D.HUMAN_ESCALATION
    assert any("Adversarial findings" in x for x in r.decision.reasons)