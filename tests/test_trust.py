"""Tests for trust revocation and trust-status policy."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import ValidationError

from confidence_engine import ConfidenceEngine
from confidence_engine.trust_evaluator import TrustEvaluator, TrustPolicy
from confidence_engine.trust_revocation import TrustRevocationRegistry
from shared.schemas import Claim, TrustStatus


def test_revocation_lifecycle() -> None:
    registry = TrustRevocationRegistry()

    assert registry.is_revoked("incident-001") is False
    assert registry.get("incident-001") is None

    record = registry.revoke("incident-001", "compromised credentials")
    assert record.subject_id == "incident-001"
    assert record.reason == "compromised credentials"
    assert record.revoked_at is not None
    assert registry.is_revoked("incident-001") is True
    assert registry.get("incident-001") == record
    assert registry.list_active() == [record]
    assert len(registry) == 1

    assert registry.reinstate("incident-001") is True
    assert registry.is_revoked("incident-001") is False
    assert registry.get("incident-001") is None
    assert registry.reinstate("incident-001") is False


def test_revoke_replaces_existing_record() -> None:
    registry = TrustRevocationRegistry()
    registry.revoke("incident-001", "first reason")
    replacement = registry.revoke("incident-001", "second reason")

    assert registry.get("incident-001") == replacement
    assert replacement.reason == "second reason"
    assert len(registry) == 1


def test_list_active_is_sorted() -> None:
    registry = TrustRevocationRegistry()
    registry.revoke("incident-003", "reason")
    registry.revoke("incident-001", "reason")
    registry.revoke("incident-002", "reason")

    assert [record.subject_id for record in registry.list_active()] == [
        "incident-001",
        "incident-002",
        "incident-003",
    ]


def test_registry_rejects_empty_values() -> None:
    registry = TrustRevocationRegistry()

    with pytest.raises(ValueError, match="subject_id"):
        registry.revoke("", "reason")
    with pytest.raises(ValueError, match="reason"):
        registry.revoke("incident-001", "   ")


def test_registry_is_thread_safe() -> None:
    registry = TrustRevocationRegistry()

    def revoke(index: int) -> None:
        registry.revoke(f"incident-{index:03d}", "threaded test")

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(revoke, range(50)))

    assert len(registry) == 50
    assert registry.list_active()[0].subject_id == "incident-000"


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (0.0, TrustStatus.UNTRUSTED),
        (0.449999, TrustStatus.UNTRUSTED),
        (0.45, TrustStatus.PROVISIONAL),
        (0.749999, TrustStatus.PROVISIONAL),
        (0.75, TrustStatus.TRUSTED),
        (1.0, TrustStatus.TRUSTED),
    ],
)
def test_confidence_threshold_boundaries(
    score: float, expected: TrustStatus
) -> None:
    evaluator = TrustEvaluator()

    status = evaluator.evaluate(
        confidence_score=score,
        revoked=False,
        adversarial_severity=0.0,
    )

    assert status == expected


@pytest.mark.parametrize(
    ("severity", "expected"),
    [
        (0.0, TrustStatus.TRUSTED),
        (0.299999, TrustStatus.TRUSTED),
        (0.30, TrustStatus.PROVISIONAL),
        (0.699999, TrustStatus.PROVISIONAL),
        (0.70, TrustStatus.UNTRUSTED),
        (1.0, TrustStatus.UNTRUSTED),
    ],
)
def test_adversarial_severity_boundaries(
    severity: float, expected: TrustStatus
) -> None:
    evaluator = TrustEvaluator()

    status = evaluator.evaluate(
        confidence_score=0.90,
        revoked=False,
        adversarial_severity=severity,
    )

    assert status == expected


def test_revocation_takes_precedence() -> None:
    evaluator = TrustEvaluator()

    status = evaluator.evaluate(
        confidence_score=1.0,
        revoked=True,
        adversarial_severity=0.0,
    )

    assert status == TrustStatus.UNTRUSTED


@pytest.mark.parametrize(
    ("confidence", "severity"),
    [
        (float("nan"), 0.0),
        (float("inf"), 0.0),
        (-0.1, 0.0),
        (1.1, 0.0),
        (0.9, float("nan")),
        (0.9, float("inf")),
        (0.9, -0.1),
        (0.9, 1.1),
    ],
)
def test_invalid_numeric_inputs_are_rejected(
    confidence: float, severity: float
) -> None:
    with pytest.raises(ValueError):
        TrustEvaluator().evaluate(
            confidence_score=confidence,
            revoked=False,
            adversarial_severity=severity,
        )


def test_revoked_must_be_boolean() -> None:
    with pytest.raises(TypeError, match="boolean"):
        TrustEvaluator().evaluate(
            confidence_score=0.9,
            revoked=1,  # type: ignore[arg-type]
            adversarial_severity=0.0,
        )


def test_invalid_policy_threshold_order_is_rejected() -> None:
    with pytest.raises(ValidationError):
        TrustPolicy(untrusted_below=0.80, trusted_at_or_above=0.50)

    with pytest.raises(ValidationError):
        TrustPolicy(
            adversarial_provisional_at_or_above=0.80,
            adversarial_untrusted_at_or_above=0.70,
        )


def test_engine_marks_revoked_incident_untrusted(make_request) -> None:
    registry = TrustRevocationRegistry()
    registry.revoke("incident-001", "investigation in progress")
    engine = ConfidenceEngine(revocation_registry=registry)

    assessment = engine.assess(make_request())

    assert assessment.confidence_score == pytest.approx(1.0)
    assert assessment.trust_status == TrustStatus.UNTRUSTED


def test_engine_only_revokes_the_matching_incident(make_request) -> None:
    registry = TrustRevocationRegistry()
    registry.revoke("incident-999", "different incident")
    engine = ConfidenceEngine(revocation_registry=registry)

    assessment = engine.assess(make_request(incident_id="incident-001"))

    assert assessment.trust_status == TrustStatus.TRUSTED


def test_engine_returns_to_trusted_after_reinstatement(make_request) -> None:
    registry = TrustRevocationRegistry()
    registry.revoke("incident-001", "temporary hold")
    engine = ConfidenceEngine(revocation_registry=registry)

    revoked_assessment = engine.assess(make_request())
    registry.reinstate("incident-001")
    reinstated_assessment = engine.assess(make_request())

    assert revoked_assessment.trust_status == TrustStatus.UNTRUSTED
    assert reinstated_assessment.trust_status == TrustStatus.TRUSTED


def test_custom_trust_policy_is_used(make_request) -> None:
    claims = [
        Claim(claim_id="claim-1", text="Supported claim."),
        Claim(claim_id="claim-2", text="Unknown claim."),
    ]
    request = make_request(
        claims=claims,
        supported_claims=["claim-1"],
        unsupported_claims=[],
    )
    policy = TrustPolicy(untrusted_below=0.95, trusted_at_or_above=0.98)

    default_assessment = ConfidenceEngine().assess(request)
    custom_assessment = ConfidenceEngine(
        trust_evaluator=TrustEvaluator(policy=policy),
    ).assess(request)

    # The request scores 0.875: TRUSTED by default, but below the custom
    # 0.95 untrusted floor.
    assert default_assessment.confidence_score == pytest.approx(0.875)
    assert default_assessment.trust_status == TrustStatus.TRUSTED
    assert custom_assessment.trust_status == TrustStatus.UNTRUSTED
