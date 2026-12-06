"""Heuristic confidence scoring.

The four dimensions are deterministic transformations of the verification
report.  They are *not* independent measurements of a model's internal reasoning
and they are *not* calibrated probabilities.  They exist to make the score
auditable and testable under the current shared contract.
"""
from __future__ import annotations

import logging
import math

from pydantic import BaseModel, ConfigDict, Field, model_validator

from confidence_engine.dependency_analyzer import classify_claims
from shared.schemas import ConfidenceDimensions, ConfidenceRequest

logger = logging.getLogger(__name__)


class DimensionWeights(BaseModel):
    """Weights for the four confidence dimensions.  Weights must sum to 1."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reasoning: float = Field(default=0.25, ge=0.0, le=1.0)
    evidence: float = Field(default=0.35, ge=0.0, le=1.0)
    consistency: float = Field(default=0.20, ge=0.0, le=1.0)
    context: float = Field(default=0.20, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _validate_weights(self) -> "DimensionWeights":
        values = {
            "reasoning": self.reasoning,
            "evidence": self.evidence,
            "consistency": self.consistency,
            "context": self.context,
        }
        for name, value in values.items():
            if isinstance(value, bool) or not math.isfinite(value):
                raise ValueError(f"{name} weight must be a finite number")
        total = sum(values.values())
        if not math.isclose(total, 1.0, abs_tol=1e-9):
            raise ValueError(f"dimension weights must sum to 1.0, got {total}")
        return self


class ScorerResult(BaseModel):
    """Internal output of the confidence scorer."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    raw_confidence_score: float = Field(ge=0.0, le=1.0)
    dimensions: ConfidenceDimensions
    signals: dict[str, float] = Field(default_factory=dict)


def _clamp_unit(value: float) -> float:
    """Clamp a finite value to the inclusive range ``[0, 1]``."""
    return min(1.0, max(0.0, value))


class ConfidenceScorer:
    """Compute the raw confidence score before the dependency penalty."""

    def __init__(self, weights: DimensionWeights | None = None) -> None:
        self._weights = weights or DimensionWeights()

    @property
    def weights(self) -> DimensionWeights:
        return self._weights

    def score(self, request: ConfidenceRequest) -> ScorerResult:
        """Score ``request`` without applying any dependency penalty.

        Args:
            request: The shared-schema request under assessment.

        Returns:
            The raw score, its four dimensions, and the normalized signals used.

        Raises:
            TypeError: If ``request`` is not a ``ConfidenceRequest``.
            ValueError: If ``source_reliability`` is non-finite or out of range.
        """
        if not isinstance(request, ConfidenceRequest):
            raise TypeError("request must be a ConfidenceRequest")

        source_reliability = request.verification.source_reliability
        if (
            isinstance(source_reliability, bool)
            or not isinstance(source_reliability, (int, float))
            or not math.isfinite(float(source_reliability))
            or not 0.0 <= float(source_reliability) <= 1.0
        ):
            raise ValueError(
                "verification.source_reliability must be a finite number in [0, 1]"
            )
        source_reliability = float(source_reliability)

        total_claims = len(request.claims)
        if total_claims == 0:
            dimensions = ConfidenceDimensions(
                reasoning=0.0,
                evidence=0.0,
                consistency=0.0,
                context=0.0,
            )
            logger.debug(
                "Confidence scorer received no claims for incident %s; returning zero",
                request.incident_id,
            )
            return ScorerResult(
                raw_confidence_score=0.0,
                dimensions=dimensions,
                signals={
                    "claim_count": 0.0,
                    "supported_claim_count": 0.0,
                    "unsupported_claim_count": 0.0,
                    "unknown_claim_count": 0.0,
                    "source_reliability": source_reliability,
                },
            )

        classification = classify_claims(
            request.claims,
            request.verification.supported_claims,
            request.verification.unsupported_claims,
        )

        support_ratio = classification.supported_count / total_claims
        missing_ratio = min(
            1.0, len(request.verification.missing_evidence) / total_claims
        )
        contradiction_ratio = min(
            1.0, len(request.verification.contradictions) / total_claims
        )

        reasoning = round(_clamp_unit(support_ratio), 6)
        evidence = round(
            _clamp_unit(source_reliability * (1.0 - missing_ratio)), 6
        )
        consistency = round(_clamp_unit(1.0 - contradiction_ratio), 6)
        context = round(_clamp_unit(1.0 - missing_ratio), 6)

        raw_confidence_score = round(
            _clamp_unit(
                self._weights.reasoning * reasoning
                + self._weights.evidence * evidence
                + self._weights.consistency * consistency
                + self._weights.context * context
            ),
            6,
        )

        logger.debug(
            "Confidence scorer for incident %s: reasoning=%.3f evidence=%.3f "
            "consistency=%.3f context=%.3f raw=%.3f",
            request.incident_id,
            reasoning,
            evidence,
            consistency,
            context,
            raw_confidence_score,
        )

        return ScorerResult(
            raw_confidence_score=raw_confidence_score,
            dimensions=ConfidenceDimensions(
                reasoning=reasoning,
                evidence=evidence,
                consistency=consistency,
                context=context,
            ),
            signals={
                "claim_count": float(total_claims),
                "supported_claim_count": float(classification.supported_count),
                "unsupported_claim_count": float(classification.unsupported_count),
                "unknown_claim_count": float(classification.unknown_count),
                "support_ratio": round(support_ratio, 6),
                "missing_ratio": round(missing_ratio, 6),
                "contradiction_ratio": round(contradiction_ratio, 6),
                "source_reliability": source_reliability,
            },
        )
