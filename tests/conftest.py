"""Shared test fixtures for the Confidence Intelligence Engine."""
from __future__ import annotations

from collections.abc import Callable, Sequence

import pytest

from shared.schemas import Claim, ConfidenceRequest, VerificationReport


@pytest.fixture
def make_request() -> Callable[..., ConfidenceRequest]:
    """Return a factory that builds schema-valid confidence requests."""

    def _make_request(
        *,
        claims: Sequence[Claim] | None = None,
        supported_claims: Sequence[str] | None = None,
        unsupported_claims: Sequence[str] | None = None,
        missing_evidence: Sequence[str] | None = None,
        contradictions: Sequence[str] | None = None,
        source_reliability: float = 1.0,
        incident_id: str = "incident-001",
        verification_incident_id: str | None = None,
        query: str = "What is the current system status?",
    ) -> ConfidenceRequest:
        if claims is None:
            claims = [
                Claim(
                    claim_id="claim-1",
                    text="The system is operational.",
                )
            ]
        claims = list(claims)

        if supported_claims is None:
            supported_claims = [claim.claim_id for claim in claims]
        if unsupported_claims is None:
            unsupported_claims = []
        if missing_evidence is None:
            missing_evidence = []
        if contradictions is None:
            contradictions = []

        verification = VerificationReport(
            incident_id=verification_incident_id or incident_id,
            supported_claims=list(supported_claims),
            unsupported_claims=list(unsupported_claims),
            missing_evidence=list(missing_evidence),
            contradictions=list(contradictions),
            source_reliability=source_reliability,
        )
        return ConfidenceRequest(
            incident_id=incident_id,
            query=query,
            claims=claims,
            verification=verification,
        )

    return _make_request
