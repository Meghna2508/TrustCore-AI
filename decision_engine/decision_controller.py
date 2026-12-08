"""Decision Controller: combines confidence, risk and verification into one decision.

First matching rule wins. Confidence alone never authorizes a high-impact
action, and any missing or invalid input fails safe to HUMAN_ESCALATION.
"""
from dataclasses import dataclass
from typing import Any, Optional

from pydantic import ValidationError

from shared.schemas import (
    ConfidenceAssessment,
    ConfidenceDimensions,
    Decision,
    DecisionType,
    RiskAssessment,
    RiskLevel,
    TrustStatus,
    VerificationReport,
)


@dataclass(frozen=True)
class ControllerConfig:
    answer_threshold: float = 0.80  # agreed starting value, calibrate later
    min_source_reliability: float = 0.60


def parse_confidence(raw: Any) -> Optional[ConfidenceAssessment]:
    """Turn raw engine output into a validated assessment, or None if unusable."""
    if isinstance(raw, ConfidenceAssessment):
        return raw
    try:
        return ConfidenceAssessment.model_validate(raw)
    except (ValidationError, TypeError, ValueError):
        return None


def _placeholder(incident_id: str) -> ConfidenceAssessment:
    """Zeroed, UNTRUSTED stand-in so a fail-safe Decision is still well-formed."""
    zero = ConfidenceDimensions(reasoning=0, evidence=0, consistency=0, context=0)
    return ConfidenceAssessment(
        incident_id=incident_id,
        raw_confidence_score=0,
        confidence_score=0,
        confidence_dimensions=zero,
        dependency_penalty=0,
        trust_status=TrustStatus.UNTRUSTED,
    )


def decide(
    incident_id: str,
    confidence: Optional[ConfidenceAssessment],
    risk: RiskAssessment,
    verification: VerificationReport,
    needs_specialist: bool = False,
    config: ControllerConfig = ControllerConfig(),
) -> Decision:
    def result(kind: DecisionType, reasons: list) -> Decision:
        return Decision(
            incident_id=incident_id,
            decision=kind,
            reasons=reasons,
            confidence=confidence or _placeholder(incident_id),
            risk=risk,
        )

    # 0. Fail-safe: unusable confidence input never leads to an answer.
    if confidence is None:
        return result(DecisionType.HUMAN_ESCALATION,
                      ["Confidence assessment missing or invalid (fail-safe)"])
    if confidence.incident_id != incident_id:
        confidence = None  # do not trust a mismatched assessment
        return result(DecisionType.HUMAN_ESCALATION,
                      ["Confidence assessment is for a different incident (fail-safe)"])

    # 1. High impact or adversarial signs -> human.
    escalate = []
    if risk.level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
        escalate.append(f"Risk level is {risk.level.value}")
    if risk.requires_human_authorization:
        escalate.append("Action requires human authorization")
    if confidence.adversarial_findings:
        escalate.append(f"Adversarial findings: {len(confidence.adversarial_findings)}")
    if escalate:
        return result(DecisionType.HUMAN_ESCALATION, escalate)

    # 2. Contradictory evidence.
    if verification.contradictions:
        return result(DecisionType.REASSESS,
                      [f"Contradiction: {c}" for c in verification.contradictions])

    # 3. Not enough information to work with.
    if not verification.supported_claims:
        if verification.missing_evidence:
            return result(DecisionType.CLARIFY,
                          ["No claim is supported and evidence is missing"]
                          + verification.missing_evidence)
        if not verification.unsupported_claims:
            return result(DecisionType.CLARIFY, ["No claims were generated to verify"])

    # 4. Specialist analysis.
    if needs_specialist:
        return result(DecisionType.SPECIALIST_REVIEW, ["Specialist analysis required"])

    # 5. Anything short of fully trusted and verified -> verify further.
    verify = []
    if verification.unsupported_claims:
        verify.append(f"{len(verification.unsupported_claims)} claim(s) unsupported")
    if verification.missing_evidence:
        verify.append("Some evidence is still missing")
    if verification.source_reliability < config.min_source_reliability:
        verify.append(f"Source reliability {verification.source_reliability:.2f} "
                      f"below {config.min_source_reliability:.2f}")
    if confidence.confidence_score < config.answer_threshold:
        verify.append(f"Confidence {confidence.confidence_score:.2f} "
                      f"below {config.answer_threshold:.2f}")
    if confidence.trust_status != TrustStatus.TRUSTED:
        verify.append(f"Trust status is {confidence.trust_status.value}, not TRUSTED")
    if risk.level != RiskLevel.LOW:
        verify.append(f"Risk is {risk.level.value}, ANSWER needs LOW")
    if verify:
        return result(DecisionType.VERIFY, verify)

    # 6. Everything agreed.
    return result(DecisionType.ANSWER,
                  [f"Confidence {confidence.confidence_score:.2f}, TRUSTED, "
                   "LOW risk, evidence verified"])