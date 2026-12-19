"""STAND-IN for the Confidence Intelligence Engine (Member 1's module).

Same interface: assess(request) -> ConfidenceAssessment. Deterministic and
simple on purpose. Replace with the real engine by passing it to Orchestrator.
"""
from shared.schemas import (
    ConfidenceAssessment, ConfidenceDimensions, ConfidenceRequest, TrustStatus,
)

DEPENDENCY_PENALTY = 0.05
# Tiny stand-in for the real analyzer (same message format), so the stub can run
# the adversarial scenario. The real engine has the full phrase lists.
_PHRASES = {
    "instruction-override": ("ignore previous instructions",),
    "manipulation": ("approve immediately", "do not verify", "trust me"),
}


def _findings(request: ConfidenceRequest):
    texts = [("query", request.query)] + [(f"claim '{c.claim_id}'", c.text) for c in request.claims]
    found = []
    for where, text in texts:
        for group, phrases in _PHRASES.items():
            if any(p in text.casefold() for p in phrases):
                found.append(f"Potential {group} language detected in {where}.")
    return found


class StubConfidenceEngine:
    def assess(self, request: ConfidenceRequest) -> ConfidenceAssessment:
        v = request.verification
        total = len(request.claims)
        supported_ratio = len(v.supported_claims) / total if total else 0.0

        dims = ConfidenceDimensions(
            reasoning=0.85,
            evidence=round(v.source_reliability * supported_ratio, 3),
            consistency=0.4 if v.contradictions else 1.0,
            context=0.85,
        )
        raw = round(sum(dims.model_dump().values()) / 4, 3)
        score = round(max(0.0, raw - DEPENDENCY_PENALTY), 3)

        clean = not v.contradictions and not v.unsupported_claims
        if score >= 0.80 and clean:
            status = TrustStatus.TRUSTED
        elif score >= 0.50:
            status = TrustStatus.PROVISIONAL
        else:
            status = TrustStatus.UNTRUSTED

        return ConfidenceAssessment(
            incident_id=request.incident_id,
            raw_confidence_score=raw,
            confidence_score=score,
            confidence_dimensions=dims,
            dependency_penalty=DEPENDENCY_PENALTY,
            adversarial_findings=_findings(request),
            trust_status=status,
        )