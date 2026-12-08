from decision_engine.decision_controller import ControllerConfig, decide, parse_confidence
from shared.schemas import (
    ConfidenceAssessment, DecisionType as D, RiskAssessment, RiskLevel,
    VerificationReport,
)

DIMS = dict(reasoning=0.9, evidence=0.9, consistency=0.9, context=0.9)


def conf(score=0.90, status="TRUSTED", findings=None, incident="i1"):
    return ConfidenceAssessment(
        incident_id=incident, raw_confidence_score=score, confidence_score=score,
        confidence_dimensions=DIMS, dependency_penalty=0,
        adversarial_findings=findings or [], trust_status=status)


def risk(level=RiskLevel.LOW, human=False):
    return RiskAssessment(level=level, reasons=[], reversible=True,
                          requires_human_authorization=human)


def ver(**kw):
    base = dict(incident_id="i1", supported_claims=["c1"], unsupported_claims=[],
                missing_evidence=[], contradictions=[], source_reliability=0.9)
    base.update(kw)
    return VerificationReport(**base)


def run(c=None, r=None, v=None, **kw):
    c = conf() if c is None else c
    return decide("i1", c, r or risk(), v or ver(), **kw)


def test_answer_when_everything_agrees():
    assert run().decision == D.ANSWER


def test_threshold_boundary():
    assert run(c=conf(0.80)).decision == D.ANSWER
    assert run(c=conf(0.79)).decision == D.VERIFY


def test_high_confidence_never_authorizes_high_risk():
    d = run(c=conf(0.99), r=risk(RiskLevel.CRITICAL, human=True))
    assert d.decision == D.HUMAN_ESCALATION


def test_human_authorization_flag_escalates_even_if_low():
    assert run(r=risk(RiskLevel.LOW, human=True)).decision == D.HUMAN_ESCALATION


def test_adversarial_findings_escalate():
    assert run(c=conf(findings=["prompt injection"])).decision == D.HUMAN_ESCALATION


def test_untrusted_is_verified_and_never_answered():
    d = run(c=conf(0.90, status="UNTRUSTED"))
    assert d.decision == D.VERIFY
    assert any("UNTRUSTED" in r for r in d.reasons)

def test_escalation_beats_contradiction():
    d = run(r=risk(RiskLevel.HIGH, human=True), v=ver(contradictions=["x"]))
    assert d.decision == D.HUMAN_ESCALATION


def test_contradiction_reassesses():
    assert run(v=ver(contradictions=["c1 contradicted by e2"])).decision == D.REASSESS


def test_clarify_when_nothing_supported_and_evidence_missing():
    v = ver(supported_claims=[], unsupported_claims=["c1"], missing_evidence=["c1: no evidence found"])
    assert run(v=v).decision == D.CLARIFY


def test_specialist_review():
    assert run(needs_specialist=True).decision == D.SPECIALIST_REVIEW


def test_unsupported_claim_means_verify():
    assert run(v=ver(unsupported_claims=["c2"])).decision == D.VERIFY


def test_provisional_means_verify():
    assert run(c=conf(status="PROVISIONAL")).decision == D.VERIFY


def test_medium_risk_is_not_answered():
    assert run(r=risk(RiskLevel.MEDIUM)).decision == D.VERIFY


def test_low_source_reliability_means_verify():
    assert run(v=ver(source_reliability=0.4)).decision == D.VERIFY


def test_missing_confidence_fails_safe():
    d = decide("i1", None, risk(), ver())
    assert d.decision == D.HUMAN_ESCALATION


def test_mismatched_incident_fails_safe():
    d = run(c=conf(incident="other"))
    assert d.decision == D.HUMAN_ESCALATION


def test_parse_confidence_bad_data_returns_none():
    assert parse_confidence({"confidence_score": 0.9}) is None
    assert parse_confidence(None) is None


def test_parse_confidence_good_dict():
    raw = conf().model_dump()
    assert parse_confidence(raw) is not None


def test_custom_threshold():
    cfg = ControllerConfig(answer_threshold=0.95)
    assert run(c=conf(0.90), config=cfg).decision == D.VERIFY

def test_exhaustive_safety_invariant():
    """No combination of inputs may ANSWER unless risk is LOW, TRUSTED and >= threshold."""
    from itertools import product
    for level, human, score, status, finding, contra in product(
        list(RiskLevel), [False, True], [0.0, 0.5, 0.79, 0.80, 0.99],
        ["TRUSTED", "PROVISIONAL", "UNTRUSTED"], [[], ["x"]], [[], ["c"]],
    ):
        d = run(c=conf(score, status, finding), r=risk(level, human),
                v=ver(contradictions=contra))
        if d.decision == D.ANSWER:
            assert level == RiskLevel.LOW and not human
            assert status == "TRUSTED" and score >= 0.80
            assert not finding and not contra

def test_no_claims_at_all_asks_for_clarification():
    v = ver(supported_claims=[], unsupported_claims=[], missing_evidence=[])
    assert run(v=v).decision == D.CLARIFY