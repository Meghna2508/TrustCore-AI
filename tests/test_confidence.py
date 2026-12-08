"""Tests for the confidence scorer and central engine contract."""
from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from confidence_engine import ConfidenceEngine, ConfidenceEngineError, assess
from confidence_engine.confidence_scorer import (
    ConfidenceScorer,
    DimensionWeights,
    ScorerResult,
)
from confidence_engine.dependency_analyzer import DependencyResult
from shared.schemas import (
    Claim,
    ConfidenceAssessment,
    ConfidenceDimensions,
    TrustStatus,
)


class _FixedScorer:
    """Test double returning a known raw score."""

    def score(self, request) -> ScorerResult:  # noqa: ANN001 - test double
        return ScorerResult(
            raw_confidence_score=0.8,
            dimensions=ConfidenceDimensions(
                reasoning=0.8,
                evidence=0.8,
                consistency=0.8,
                context=0.8,
            ),
        )


class _FixedDependencyAnalyzer:
    """Test double returning a known dependency penalty."""

    def analyze(self, request) -> DependencyResult:  # noqa: ANN001 - test double
        return DependencyResult(
            penalty=0.3,
            total_claims=len(request.claims),
            unsupported_claim_count=0,
            unmatched_unsupported_count=0,
            reasons=["fixed test penalty"],
        )


def test_perfect_request_scores_one(make_request) -> None:
    assessment = assess(make_request())

    assert isinstance(assessment, ConfidenceAssessment)
    assert assessment.incident_id == "incident-001"
    assert assessment.raw_confidence_score == pytest.approx(1.0)
    assert assessment.dependency_penalty == pytest.approx(0.0)
    assert assessment.confidence_score == pytest.approx(1.0)
    assert assessment.confidence_dimensions == ConfidenceDimensions(
        reasoning=1.0,
        evidence=1.0,
        consistency=1.0,
        context=1.0,
    )
    assert assessment.trust_status == TrustStatus.TRUSTED
    assert assessment.adversarial_findings == []


def test_mixed_request_dimensions_and_formula(make_request) -> None:
    claims = [
        Claim(claim_id="claim-1", text="The system is operational."),
        Claim(claim_id="claim-2", text="The backup completed."),
    ]
    request = make_request(
        claims=claims,
        supported_claims=["claim-1"],
        unsupported_claims=["claim-2"],
        missing_evidence=["backup log"],
        contradictions=["claim-1 conflicts with claim-2"],
        source_reliability=0.5,
    )

    assessment = assess(request)

    assert assessment.confidence_dimensions.reasoning == pytest.approx(0.5)
    assert assessment.confidence_dimensions.evidence == pytest.approx(0.25)
    assert assessment.confidence_dimensions.consistency == pytest.approx(0.5)
    assert assessment.confidence_dimensions.context == pytest.approx(0.5)
    assert assessment.raw_confidence_score == pytest.approx(0.4125)
    assert assessment.dependency_penalty == pytest.approx(0.5)
    assert assessment.confidence_score == pytest.approx(0.0)
    assert assessment.trust_status == TrustStatus.UNTRUSTED


def test_empty_claims_are_handled_safely(make_request) -> None:
    request = make_request(
        claims=[],
        supported_claims=[],
        unsupported_claims=[],
    )

    assessment = assess(request)

    assert assessment.raw_confidence_score == pytest.approx(0.0)
    assert assessment.dependency_penalty == pytest.approx(0.0)
    assert assessment.confidence_score == pytest.approx(0.0)
    assert assessment.confidence_dimensions == ConfidenceDimensions(
        reasoning=0.0,
        evidence=0.0,
        consistency=0.0,
        context=0.0,
    )
    assert assessment.trust_status == TrustStatus.UNTRUSTED


def test_dependency_penalty_is_subtracted_exactly_once(make_request) -> None:
    engine = ConfidenceEngine(
        scorer=_FixedScorer(),
        dependency_analyzer=_FixedDependencyAnalyzer(),
    )

    assessment = engine.assess(make_request())

    assert assessment.raw_confidence_score == pytest.approx(0.8)
    assert assessment.dependency_penalty == pytest.approx(0.3)
    # A double subtraction would produce 0.2.
    assert assessment.confidence_score == pytest.approx(0.5)


def test_scorer_does_not_apply_dependency_penalty(make_request) -> None:
    request = make_request(
        claims=[Claim(claim_id="claim-1", text="Unsupported claim.")],
        supported_claims=[],
        unsupported_claims=["claim-1"],
    )

    result = ConfidenceScorer().score(request)

    # reasoning=0, evidence=1, consistency=1, context=1 -> 0.75.
    assert result.raw_confidence_score == pytest.approx(0.75)
    assert result.raw_confidence_score != pytest.approx(0.0)


def test_confidence_is_never_negative(make_request) -> None:
    request = make_request(
        claims=[Claim(claim_id="claim-1", text="Unsupported claim.")],
        supported_claims=[],
        unsupported_claims=["claim-1"],
    )

    assessment = assess(request)

    assert assessment.dependency_penalty == pytest.approx(1.0)
    assert assessment.confidence_score == pytest.approx(0.0)
    assert assessment.confidence_score == max(
        0.0,
        assessment.raw_confidence_score - assessment.dependency_penalty,
    )


def test_invalid_request_type_is_rejected() -> None:
    with pytest.raises(TypeError, match="ConfidenceRequest"):
        ConfidenceEngine().assess("not-a-request")  # type: ignore[arg-type]


def test_mismatched_incident_ids_are_rejected(make_request) -> None:
    request = make_request(verification_incident_id="incident-002")

    with pytest.raises(ConfidenceEngineError, match="incident_id"):
        ConfidenceEngine().assess(request)


@pytest.mark.parametrize(
    ("value", "case"),
    [
        (float("nan"), "nan"),
        (float("inf"), "positive-infinity"),
        (float("-inf"), "negative-infinity"),
        (1.5, "above-one"),
        (-0.1, "below-zero"),
        (True, "boolean"),
    ],
)
def test_invalid_source_reliability_is_rejected(
    make_request, value: object, case: str
) -> None:
    # model_copy deliberately bypasses validation so the engine's own guard is
    # exercised, simulating a malformed upstream object.
    request = make_request()
    bad_verification = request.verification.model_copy(
        update={"source_reliability": value}
    )
    bad_request = request.model_copy(update={"verification": bad_verification})

    with pytest.raises(ConfidenceEngineError, match="source_reliability"):
        ConfidenceEngine().assess(bad_request)


@pytest.mark.parametrize(
    ("weight_name", "weight_value"),
    [
        ("reasoning", 0.50),
        ("evidence", -0.10),
        ("consistency", float("nan")),
    ],
)
def test_dimension_weights_must_be_valid(
    weight_name: str, weight_value: float
) -> None:
    values = {
        "reasoning": 0.25,
        "evidence": 0.35,
        "consistency": 0.20,
        "context": 0.20,
    }
    values[weight_name] = weight_value

    with pytest.raises(ValidationError):
        DimensionWeights(**values)


def test_package_level_assess_returns_schema_valid_output(make_request) -> None:
    assessment = assess(make_request())

    assert isinstance(assessment, ConfidenceAssessment)
    # Re-validate explicitly to prove the shared schema accepted the output.
    ConfidenceAssessment.model_validate(assessment.model_dump())
    expected = max(
        0.0,
        assessment.raw_confidence_score - assessment.dependency_penalty,
    )
    assert math.isclose(
        assessment.confidence_score,
        expected,
        abs_tol=1e-6,
    )
