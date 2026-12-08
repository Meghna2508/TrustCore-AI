import pytest
from pydantic import ValidationError

from shared.schemas import ConfidenceAssessment, TrustStatus

DIMS = dict(reasoning=0.8, evidence=0.8, consistency=0.8, context=0.8)


def make(**kw):
    base = dict(
        incident_id="i1",
        raw_confidence_score=0.90,
        confidence_score=0.82,
        confidence_dimensions=DIMS,
        dependency_penalty=0.08,
        trust_status="PROVISIONAL",
    )
    base.update(kw)
    return ConfidenceAssessment(**base)


def test_valid_assessment_parses():
    a = make()
    assert a.trust_status == TrustStatus.PROVISIONAL
    assert a.adversarial_findings == []


def test_penalty_applied_twice_is_rejected():
    with pytest.raises(ValidationError):
        make(confidence_score=0.74)  # 0.90 - 0.08 - 0.08


def test_score_floors_at_zero():
    a = make(raw_confidence_score=0.05, dependency_penalty=0.2, confidence_score=0.0)
    assert a.confidence_score == 0.0


def test_unknown_trust_status_rejected():
    with pytest.raises(ValidationError):
        make(trust_status="MAYBE")
