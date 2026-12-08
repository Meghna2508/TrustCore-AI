"""Shared data contract between Confidence Engine and Orchestration.

RULES: models only, no logic. One owner edits this file, and only after
both members agree on the change.
"""
from enum import Enum
from typing import List

from pydantic import BaseModel, Field, model_validator


class TrustStatus(str, Enum):
    TRUSTED = "TRUSTED"
    PROVISIONAL = "PROVISIONAL"
    UNTRUSTED = "UNTRUSTED"


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class DecisionType(str, Enum):
    ANSWER = "ANSWER"
    VERIFY = "VERIFY"
    CLARIFY = "CLARIFY"
    SPECIALIST_REVIEW = "SPECIALIST_REVIEW"
    HUMAN_ESCALATION = "HUMAN_ESCALATION"
    REASSESS = "REASSESS"


class Claim(BaseModel):
    claim_id: str
    text: str


class VerificationReport(BaseModel):  # produced by Orchestration
    incident_id: str
    supported_claims: List[str]
    unsupported_claims: List[str]
    missing_evidence: List[str]
    contradictions: List[str]
    source_reliability: float = Field(ge=0, le=1)


class ConfidenceRequest(BaseModel):  # Orchestration -> Confidence Engine
    incident_id: str
    query: str
    claims: List[Claim]
    verification: VerificationReport


class ConfidenceDimensions(BaseModel):
    reasoning: float = Field(ge=0, le=1)
    evidence: float = Field(ge=0, le=1)
    consistency: float = Field(ge=0, le=1)
    context: float = Field(ge=0, le=1)


class ConfidenceAssessment(BaseModel):  # Confidence Engine -> Orchestration
    incident_id: str
    raw_confidence_score: float = Field(ge=0, le=1)  # before penalty
    confidence_score: float = Field(ge=0, le=1)  # penalty ALREADY applied
    confidence_dimensions: ConfidenceDimensions
    dependency_penalty: float = Field(ge=0, le=1)
    adversarial_findings: List[str] = []
    trust_status: TrustStatus

    @model_validator(mode="after")
    def _penalty_applied_once(self):
        # Agreed formula: confidence_score = max(0, raw - dependency_penalty)
        expected = max(0.0, self.raw_confidence_score - self.dependency_penalty)
        if abs(self.confidence_score - expected) > 0.01:
            raise ValueError(
                f"confidence_score {self.confidence_score} does not match "
                f"max(0, raw - penalty) = {expected:.3f}"
            )
        return self


class RiskAssessment(BaseModel):  # produced by Orchestration
    level: RiskLevel
    reasons: List[str]
    reversible: bool
    requires_human_authorization: bool


class Decision(BaseModel):  # produced by Orchestration
    incident_id: str
    decision: DecisionType
    reasons: List[str]
    confidence: ConfidenceAssessment
    risk: RiskAssessment
