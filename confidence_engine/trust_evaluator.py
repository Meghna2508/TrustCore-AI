"""Trust-status policy for confidence assessments.

The thresholds are initial heuristics agreed for the prototype.  They are not
calibrated probabilities and should be revisited once outcome data is available.
"""
from __future__ import annotations

import logging
import math

from pydantic import BaseModel, ConfigDict, Field, model_validator

from shared.schemas import TrustStatus

logger = logging.getLogger(__name__)


class TrustPolicy(BaseModel):
    """Thresholds used to convert a score into a trust status."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    untrusted_below: float = Field(default=0.45, ge=0.0, le=1.0)
    trusted_at_or_above: float = Field(default=0.75, ge=0.0, le=1.0)
    adversarial_provisional_at_or_above: float = Field(
        default=0.30, ge=0.0, le=1.0
    )
    adversarial_untrusted_at_or_above: float = Field(
        default=0.70, ge=0.0, le=1.0
    )

    @model_validator(mode="after")
    def _validate_policy(self) -> "TrustPolicy":
        values = {
            "untrusted_below": self.untrusted_below,
            "trusted_at_or_above": self.trusted_at_or_above,
            "adversarial_provisional_at_or_above": (
                self.adversarial_provisional_at_or_above
            ),
            "adversarial_untrusted_at_or_above": (
                self.adversarial_untrusted_at_or_above
            ),
        }
        for name, value in values.items():
            if isinstance(value, bool) or not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number")
        if self.untrusted_below > self.trusted_at_or_above:
            raise ValueError(
                "untrusted_below must be less than or equal to trusted_at_or_above"
            )
        if (
            self.adversarial_provisional_at_or_above
            > self.adversarial_untrusted_at_or_above
        ):
            raise ValueError(
                "adversarial_provisional_at_or_above must be less than or equal "
                "to adversarial_untrusted_at_or_above"
            )
        return self


def _unit_interval(value: float, name: str) -> float:
    """Validate and return a finite value in the inclusive range ``[0, 1]``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a numeric value in [0, 1]")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{name} must be finite")
    if not 0.0 <= numeric <= 1.0:
        raise ValueError(f"{name} must be in [0, 1]")
    return numeric


class TrustEvaluator:
    """Map final confidence and adversarial severity to a trust status."""

    def __init__(self, policy: TrustPolicy | None = None) -> None:
        self._policy = policy or TrustPolicy()

    @property
    def policy(self) -> TrustPolicy:
        return self._policy

    def evaluate(
        self,
        *,
        confidence_score: float,
        revoked: bool,
        adversarial_severity: float,
    ) -> TrustStatus:
        """Return the trust status for an assessment.

        Revocation always takes precedence.  Otherwise, high adversarial
        severity can force ``UNTRUSTED`` or cap the result at ``PROVISIONAL``.

        Raises:
            TypeError: If ``revoked`` is not a boolean.
            ValueError: If a numeric input is non-finite or outside ``[0, 1]``.
        """
        if not isinstance(revoked, bool):
            raise TypeError("revoked must be a boolean")

        confidence = _unit_interval(confidence_score, "confidence_score")
        severity = _unit_interval(adversarial_severity, "adversarial_severity")

        if revoked:
            status = TrustStatus.UNTRUSTED
        elif severity >= self._policy.adversarial_untrusted_at_or_above:
            status = TrustStatus.UNTRUSTED
        elif confidence < self._policy.untrusted_below:
            status = TrustStatus.UNTRUSTED
        elif severity >= self._policy.adversarial_provisional_at_or_above:
            status = TrustStatus.PROVISIONAL
        elif confidence < self._policy.trusted_at_or_above:
            status = TrustStatus.PROVISIONAL
        else:
            status = TrustStatus.TRUSTED

        logger.debug(
            "Trust evaluation: confidence=%.3f severity=%.3f revoked=%s -> %s",
            confidence,
            severity,
            revoked,
            status.value,
        )
        return status
