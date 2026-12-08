"""Dependency-risk analysis for the current shared contract.

TEMPORARY PROXY
---------------
``ConfidenceRequest`` does not contain an agent dependency graph, upstream agent
identifiers, or upstream confidence values.  This analyzer therefore uses the
only dependency-related evidence available: claims that the verification report
marks as unsupported.  A high concentration of unsupported claims is treated as
a dependency-risk proxy.

This is explicitly *not* dependency-graph analysis.  The module is isolated so a
future analyzer can consume real dependency information without changing the
central engine or the confidence formula.
"""
from __future__ import annotations

import logging
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from shared.schemas import Claim, ConfidenceRequest

logger = logging.getLogger(__name__)


class ClaimClassification(BaseModel):
    """Classification of request claims against verification report entries.

    Entries are matched by claim id first.  If no id matches, exact claim text
    is used, ignoring only leading and trailing whitespace.  If a claim appears
    in both the supported and unsupported lists, the unsupported classification
    wins conservatively.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    total_claims: int = Field(ge=0)
    supported_indices: list[int] = Field(default_factory=list)
    unsupported_indices: list[int] = Field(default_factory=list)
    unknown_indices: list[int] = Field(default_factory=list)
    unmatched_supported_entries: list[str] = Field(default_factory=list)
    unmatched_unsupported_entries: list[str] = Field(default_factory=list)

    @property
    def supported_count(self) -> int:
        return len(self.supported_indices)

    @property
    def unsupported_count(self) -> int:
        return len(self.unsupported_indices)

    @property
    def unknown_count(self) -> int:
        return len(self.unknown_indices)


class DependencyResult(BaseModel):
    """Internal output of the dependency-risk analyzer."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    penalty: float = Field(ge=0.0, le=1.0)
    total_claims: int = Field(ge=0)
    unsupported_claim_count: int = Field(ge=0)
    unmatched_unsupported_count: int = Field(ge=0)
    reasons: list[str] = Field(default_factory=list)


def _unique(items: Sequence[str]) -> list[str]:
    """Return items with duplicates removed while preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _match_entries(
    entries: Sequence[str],
    ids_to_indices: dict[str, list[int]],
    texts_to_indices: dict[str, list[int]],
) -> tuple[set[int], list[str]]:
    """Match report entries to claim indices.  Id matching precedes text matching."""
    matched: set[int] = set()
    unmatched: list[str] = []

    for entry in entries:
        indices = ids_to_indices.get(entry)
        if indices is None:
            # Exact text matching, ignoring only surrounding whitespace.
            indices = texts_to_indices.get(entry.strip())
        if indices:
            matched.update(indices)
        else:
            unmatched.append(entry)

    return matched, _unique(unmatched)


def classify_claims(
    claims: Sequence[Claim],
    supported_entries: Sequence[str],
    unsupported_entries: Sequence[str],
) -> ClaimClassification:
    """Classify each request claim against the verification report lists.

    Args:
        claims: Claims from the confidence request.
        supported_entries: ``VerificationReport.supported_claims``.
        unsupported_entries: ``VerificationReport.unsupported_claims``.

    Returns:
        A classification with supported, unsupported, and unknown indices.
    """
    ids_to_indices: dict[str, list[int]] = {}
    texts_to_indices: dict[str, list[int]] = {}
    for index, claim in enumerate(claims):
        ids_to_indices.setdefault(claim.claim_id, []).append(index)
        texts_to_indices.setdefault(claim.text.strip(), []).append(index)

    supported, unmatched_supported = _match_entries(
        supported_entries, ids_to_indices, texts_to_indices
    )
    unsupported, unmatched_unsupported = _match_entries(
        unsupported_entries, ids_to_indices, texts_to_indices
    )

    # Unsupported evidence takes precedence when both lists name the same claim.
    supported -= unsupported
    unknown = set(range(len(claims))) - supported - unsupported

    return ClaimClassification(
        total_claims=len(claims),
        supported_indices=sorted(supported),
        unsupported_indices=sorted(unsupported),
        unknown_indices=sorted(unknown),
        unmatched_supported_entries=unmatched_supported,
        unmatched_unsupported_entries=unmatched_unsupported,
    )


class DependencyAnalyzer:
    """Compute a dependency-risk penalty from unsupported-claim evidence."""

    def analyze(self, request: ConfidenceRequest) -> DependencyResult:
        """Analyze ``request`` and return a penalty in ``[0, 1]``.

        The penalty is the ratio of reported unsupported claim units to request
        claims, capped at 1.  Unmatched unsupported report entries are counted
        conservatively because they are still reported unsupported claims, even
        though they cannot be tied to a claim in the request.

        Raises:
            TypeError: If ``request`` is not a ``ConfidenceRequest``.
        """
        if not isinstance(request, ConfidenceRequest):
            raise TypeError("request must be a ConfidenceRequest")

        classification = classify_claims(
            request.claims,
            request.verification.supported_claims,
            request.verification.unsupported_claims,
        )

        total_claims = classification.total_claims
        unsupported_units = (
            classification.unsupported_count
            + len(classification.unmatched_unsupported_entries)
        )

        if total_claims == 0:
            penalty = 0.0
        else:
            penalty = min(1.0, unsupported_units / total_claims)
        penalty = round(penalty, 6)

        reasons: list[str] = []
        if unsupported_units == 0:
            reasons.append(
                "No unsupported claims were reported; the dependency-risk "
                "proxy penalty is 0.0."
            )
        else:
            reasons.append(
                "Temporary verification-derived dependency proxy: "
                f"{unsupported_units} unsupported claim unit(s) across "
                f"{total_claims} claim(s); penalty={penalty:.3f}. "
                "Actual agent dependency-graph data is not present in "
                "ConfidenceRequest."
            )
        if classification.unmatched_unsupported_entries:
            reasons.append(
                f"{len(classification.unmatched_unsupported_entries)} unsupported "
                "report entry/entries did not match a request claim and were "
                "counted conservatively."
            )

        logger.debug(
            "Dependency proxy for incident %s: %d unsupported unit(s) / %d claim(s) "
            "=> penalty %.3f",
            request.incident_id,
            unsupported_units,
            total_claims,
            penalty,
        )

        return DependencyResult(
            penalty=penalty,
            total_claims=total_claims,
            unsupported_claim_count=classification.unsupported_count,
            unmatched_unsupported_count=len(
                classification.unmatched_unsupported_entries
            ),
            reasons=reasons,
        )
