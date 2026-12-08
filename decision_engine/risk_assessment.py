"""Rule-based, deterministic risk engine. No LLM: every level is explainable.

Scoring: start from severity (1-5), add points for irreversibility, scale,
safety impact and data exposure. Hard floors then guarantee that dangerous
actions can never land in a low bucket.
"""
from typing import List

from pydantic import BaseModel, Field

from shared.schemas import RiskAssessment, RiskLevel

LARGE_SCALE = 100  # affected users/units at which scale adds risk

_ORDER = [RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL]


class ProposedAction(BaseModel):
    """What the system is about to do. Owned by Orchestration, not shared."""
    description: str
    domain: str = "general"  # industrial | cyber | outage | general
    severity: int = Field(ge=1, le=5)  # worst plausible outcome if wrong
    reversible: bool = True
    affected_scale: int = Field(default=1, ge=0)
    safety_critical: bool = False  # risk to people or physical equipment
    data_exposure: bool = False  # could leak or destroy data
    touches_production: bool = False


def _raise_to(current: RiskLevel, floor: RiskLevel) -> RiskLevel:
    return max(current, floor, key=_ORDER.index)


def assess_risk(action: ProposedAction) -> RiskAssessment:
    reasons: List[str] = [f"Severity {action.severity}/5"]
    score = action.severity

    if not action.reversible:
        score += 1
        reasons.append("Action is not reversible")
    if action.affected_scale >= LARGE_SCALE:
        score += 1
        reasons.append(f"Large blast radius ({action.affected_scale} affected)")
    if action.safety_critical:
        score += 1
        reasons.append("Safety-critical: risk to people or equipment")
    if action.data_exposure:
        score += 1
        reasons.append("Possible data exposure or loss")

    if score <= 2:
        level = RiskLevel.LOW
    elif score <= 4:
        level = RiskLevel.MEDIUM
    elif score <= 6:
        level = RiskLevel.HIGH
    else:
        level = RiskLevel.CRITICAL

    # Hard floors: scoring can never under-rate these cases.
    if action.severity == 5:
        level = _raise_to(level, RiskLevel.CRITICAL)
        reasons.append("Floor: severity 5 is always CRITICAL")
    if action.safety_critical:
        floor = RiskLevel.CRITICAL if action.severity >= 4 else RiskLevel.HIGH
        if _ORDER.index(level) < _ORDER.index(floor):
            reasons.append(f"Floor: safety-critical action is at least {floor.value}")
        level = _raise_to(level, floor)
    if not action.reversible and action.severity >= 3:
        if _ORDER.index(level) < _ORDER.index(RiskLevel.HIGH):
            reasons.append("Floor: irreversible with severity >= 3 is at least HIGH")
        level = _raise_to(level, RiskLevel.HIGH)

    needs_human = level in (RiskLevel.HIGH, RiskLevel.CRITICAL)
    if needs_human:
        reasons.append("Requires human authorization")

    return RiskAssessment(
        level=level,
        reasons=reasons,
        reversible=action.reversible,
        requires_human_authorization=needs_human,
    )
