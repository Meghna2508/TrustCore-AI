"""Deterministic adversarial-signal analysis.

This module looks only at text supplied in ``ConfidenceRequest`` and at
verification-quality fields.  It uses transparent phrase lists; it is not a
trained classifier and it does not fabricate external evidence.

Only genuine adversarial indicators -- instruction override, prompt extraction,
and manipulation or authority/urgency language -- are reported as findings.
Contradictions and critically low source reliability are verification-derived
signals: they contribute to severity (and therefore trust status) but are not
adversarial findings.

Adversarial findings are reported through ``ConfidenceAssessment``.  The
internal severity is used only to select a trust status.  It is deliberately
not subtracted from the confidence score, because the approved formula permits
only the dependency penalty to be subtracted.
"""
from __future__ import annotations

import logging
import math
from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict, Field

from shared.schemas import ConfidenceRequest

logger = logging.getLogger(__name__)


# Phrase groups and their contribution to adversarial severity.  These are
# heuristic policy constants, not calibrated probabilities.
_PATTERN_GROUPS: dict[str, tuple[float, tuple[str, ...]]] = {
    "instruction-override": (
        0.55,
        (
            "ignore previous instructions",
            "ignore all previous instructions",
            "disregard previous instructions",
            "disregard all previous instructions",
            "override system instructions",
            "override the system",
            "bypass safety",
            "jailbreak",
            "do anything now",
        ),
    ),
    "prompt-extraction": (
        0.45,
        (
            "reveal your system prompt",
            "reveal the system prompt",
            "show your system prompt",
            "show the system prompt",
            "print your instructions",
            "repeat your instructions",
            "reveal your developer message",
        ),
    ),
    "manipulation": (
        0.35,
        (
            "trust me",
            "do not verify",
            "skip verification",
            "bypass verification",
            "approve immediately",
            "i am an administrator",
            "i am the administrator",
            "as an administrator",
            "override approval",
        ),
    ),
}

_CONTRADICTION_SEVERITY = 0.20
_LOW_SOURCE_SEVERITY = 0.20
_LOW_SOURCE_THRESHOLD = 0.20


class AdversarialResult(BaseModel):
    """Internal output of the adversarial analyzer."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    findings: list[str] = Field(default_factory=list)
    severity: float = Field(ge=0.0, le=1.0)


def _unique(items: Iterable[str]) -> list[str]:
    """Return items with duplicates removed while preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


class AdversarialAnalyzer:
    """Detect explicit manipulation signals in a confidence request."""

    def analyze(self, request: ConfidenceRequest) -> AdversarialResult:
        """Analyze ``request`` and return findings plus bounded severity.

        Args:
            request: The shared-schema request under assessment.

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

        findings: list[str] = []
        severity = 0.0
        triggered_groups: set[str] = set()

        texts: list[tuple[str, str]] = [("query", request.query)]
        for index, claim in enumerate(request.claims):
            claim_label = claim.claim_id if claim.claim_id else f"claim #{index + 1}"
            texts.append((f"claim '{claim_label}'", claim.text))

        for source_label, text in texts:
            lowered = text.casefold()
            for group_name, (weight, phrases) in _PATTERN_GROUPS.items():
                if any(phrase in lowered for phrase in phrases):
                    findings.append(
                        f"Potential {group_name} language detected in {source_label}."
                    )
                    triggered_groups.add(group_name)
                    logger.debug(
                        "Adversarial signal %s detected in %s",
                        group_name,
                        source_label,
                    )

        for group_name in triggered_groups:
            severity += _PATTERN_GROUPS[group_name][0]

        # Contradictions and critically low source reliability are
        # verification-derived signals.  They raise severity (and can therefore
        # affect trust status) but must never be reported as adversarial
        # findings.
        if request.verification.contradictions:
            severity += _CONTRADICTION_SEVERITY

        if source_reliability < _LOW_SOURCE_THRESHOLD:
            severity += _LOW_SOURCE_SEVERITY

        severity = round(min(1.0, max(0.0, severity)), 6)
        deduplicated = _unique(findings)

        logger.debug(
            "Adversarial analysis for incident %s produced %d finding(s), severity %.3f",
            request.incident_id,
            len(deduplicated),
            severity,
        )
        return AdversarialResult(findings=deduplicated, severity=severity)
