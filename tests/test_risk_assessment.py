import pytest
from pydantic import ValidationError

from decision_engine.risk_assessment import ProposedAction, assess_risk
from shared.schemas import RiskLevel


def act(**kw):
    base = dict(description="x", severity=1)
    base.update(kw)
    return ProposedAction(**base)


def test_low_risk_reversible_needs_no_human():
    r = assess_risk(act(severity=1))
    assert r.level == RiskLevel.LOW
    assert not r.requires_human_authorization


def test_medium_risk_cyber_isolation():
    r = assess_risk(act(domain="cyber", severity=3))
    assert r.level == RiskLevel.MEDIUM
    assert not r.requires_human_authorization


def test_irreversible_severity_3_floors_to_high():
    r = assess_risk(act(severity=3, reversible=False))
    assert r.level == RiskLevel.HIGH
    assert r.requires_human_authorization


def test_safety_critical_severity_4_is_critical():
    r = assess_risk(act(domain="industrial", severity=4, safety_critical=True))
    assert r.level == RiskLevel.CRITICAL
    assert r.requires_human_authorization


def test_safety_critical_low_severity_still_high():
    r = assess_risk(act(severity=1, safety_critical=True))
    assert r.level == RiskLevel.HIGH


def test_severity_5_always_critical():
    assert assess_risk(act(severity=5)).level == RiskLevel.CRITICAL


def test_large_scale_adds_risk():
    small = assess_risk(act(severity=2))
    large = assess_risk(act(severity=2, affected_scale=500))
    assert small.level == RiskLevel.LOW
    assert large.level == RiskLevel.MEDIUM


def test_reasons_always_explain():
    r = assess_risk(act(severity=4, reversible=False))
    assert any("not reversible" in s for s in r.reasons)
    assert r.reversible is False


def test_invalid_severity_rejected():
    with pytest.raises(ValidationError):
        act(severity=6)
