"""Central confidence engine.

Pipeline
--------
1. Validate the shared request and its incident identifiers.
2. Compute raw confidence and its dimensions.
3. Compute the dependency-risk penalty exactly once.
4. Collect adversarial findings and severity.
5. Resolve revocation and trust status.
6. Apply the approved formula exactly once:

   ``confidence_score = max(0, raw_confidence_score - dependency_penalty)``
"""
from __future__ import annotations

import logging
import math

from pydantic import ValidationError

from confidence_engine.adversarial_analyzer import (
    AdversarialAnalyzer,
    AdversarialResult,
)
from confidence_engine.confidence_scorer import ConfidenceScorer, ScorerResult
from confidence_engine.dependency_analyzer import DependencyAnalyzer, DependencyResult
from confidence_engine.trust_evaluator import TrustEvaluator
from confidence_engine.trust_revocation import TrustRevocationRegistry
from shared.schemas import ConfidenceAssessment, ConfidenceRequest

logger = logging.getLogger(__name__)


class ConfidenceEngineError(RuntimeError):
    """Raised when a request or component output violates the engine contract."""


def _require_unit_interval(value: object, name: str) -> float:
    """Return ``value`` as a finite float in ``[0, 1]`` or raise."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfidenceEngineError(f"{name} must be a numeric value in [0, 1]")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ConfidenceEngineError(f"{name} must be finite")
    if not 0.0 <= numeric <= 1.0:
        raise ConfidenceEngineError(f"{name} must be in [0, 1]")
    return numeric


class ConfidenceEngine:
    """Orchestrate the confidence modules into one assessment."""

    def __init__(
        self,
        *,
        scorer: ConfidenceScorer | None = None,
        dependency_analyzer: DependencyAnalyzer | None = None,
        adversarial_analyzer: AdversarialAnalyzer | None = None,
        trust_evaluator: TrustEvaluator | None = None,
        revocation_registry: TrustRevocationRegistry | None = None,
    ) -> None:
        self._scorer = scorer or ConfidenceScorer()
        self._dependency_analyzer = dependency_analyzer or DependencyAnalyzer()
        self._adversarial_analyzer = adversarial_analyzer or AdversarialAnalyzer()
        self._trust_evaluator = trust_evaluator or TrustEvaluator()
        self._revocation_registry = revocation_registry or TrustRevocationRegistry()

    @property
    def revocation_registry(self) -> TrustRevocationRegistry:
        """Expose the registry so callers can revoke or reinstate incidents."""
        return self._revocation_registry

    def _validate_request(self, request: ConfidenceRequest) -> None:
        if request.incident_id != request.verification.incident_id:
            raise ConfidenceEngineError(
                "request.incident_id and request.verification.incident_id must match; "
                f"got {request.incident_id!r} and "
                f"{request.verification.incident_id!r}"
            )
        _require_unit_interval(
            request.verification.source_reliability,
            "verification.source_reliability",
        )

    def assess(self, request: ConfidenceRequest) -> ConfidenceAssessment:
        """Assess ``request`` and return a schema-valid confidence assessment.

        Raises:
            TypeError: If ``request`` is not a ``ConfidenceRequest``.
            ConfidenceEngineError: If identifiers mismatch, numeric inputs are
                invalid, component outputs are invalid, or the final assessment
                fails shared-schema validation.
        """
        if not isinstance(request, ConfidenceRequest):
            raise TypeError("request must be a ConfidenceRequest")

        self._validate_request(request)

        scorer_result: ScorerResult = self._scorer.score(request)
        dependency_result: DependencyResult = self._dependency_analyzer.analyze(
            request
        )
        adversarial_result: AdversarialResult = self._adversarial_analyzer.analyze(
            request
        )

        raw_confidence_score = round(
            _require_unit_interval(
                scorer_result.raw_confidence_score, "raw_confidence_score"
            ),
            6,
        )
        dependency_penalty = round(
            _require_unit_interval(
                dependency_result.penalty, "dependency_penalty"
            ),
            6,
        )
        adversarial_severity = _require_unit_interval(
            adversarial_result.severity, "adversarial_severity"
        )

        # The dependency penalty is applied here, and only here.
        confidence_score = round(
            max(0.0, raw_confidence_score - dependency_penalty), 6
        )

        revoked = self._revocation_registry.is_revoked(request.incident_id)
        try:
            trust_status = self._trust_evaluator.evaluate(
                confidence_score=confidence_score,
                revoked=revoked,
                adversarial_severity=adversarial_severity,
            )
        except (TypeError, ValueError) as exc:
            raise ConfidenceEngineError(
                f"trust evaluation failed for incident {request.incident_id!r}: {exc}"
            ) from exc

        try:
            assessment = ConfidenceAssessment(
                incident_id=request.incident_id,
                raw_confidence_score=raw_confidence_score,
                confidence_score=confidence_score,
                confidence_dimensions=scorer_result.dimensions,
                dependency_penalty=dependency_penalty,
                adversarial_findings=list(adversarial_result.findings),
                trust_status=trust_status,
            )
        except ValidationError as exc:
            raise ConfidenceEngineError(
                f"final confidence assessment failed schema validation: {exc}"
            ) from exc

        logger.debug(
            "Assessment for incident %s: raw=%.3f penalty=%.3f final=%.3f "
            "revoked=%s trust=%s",
            request.incident_id,
            raw_confidence_score,
            dependency_penalty,
            confidence_score,
            revoked,
            trust_status.value,
        )
        return assessment


_DEFAULT_ENGINE = ConfidenceEngine()


def get_default_engine() -> ConfidenceEngine:
    """Return the process-wide engine used by the package-level ``assess``."""
    return _DEFAULT_ENGINE


def assess(request: ConfidenceRequest) -> ConfidenceAssessment:
    """Assess ``request`` using the process-wide default engine.

    This is the required public entry point::

        from confidence_engine import assess
        assessment = assess(request)
    """
    return _DEFAULT_ENGINE.assess(request)
