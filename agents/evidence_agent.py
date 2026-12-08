"""Evidence Verification Agent: checks whether evidence supports each claim."""
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from shared.schemas import Claim, VerificationReport

DEFAULT_RELIABILITY: Dict[str, float] = {
    "sensor": 0.90,
    "monitoring": 0.85,
    "siem": 0.85,
    "log": 0.80,
    "human_report": 0.60,
    "unknown": 0.30,
}
MIN_SUPPORT_RELIABILITY = 0.50  # weaker sources alone do not count as support


class EvidenceItem(BaseModel):
    """One piece of evidence. Owned by Orchestration, not part of the shared contract."""
    evidence_id: str
    source: str
    source_type: str = "unknown"
    excerpt: str = ""
    supports: List[str] = Field(default_factory=list)     # claim_ids
    contradicts: List[str] = Field(default_factory=list)  # claim_ids


class EvidenceVerificationAgent:
    def __init__(self, reliability: Optional[Dict[str, float]] = None):
        self.reliability = reliability or DEFAULT_RELIABILITY

    def _score(self, item: EvidenceItem) -> float:
        return self.reliability.get(item.source_type, self.reliability["unknown"])

    def verify(self, incident_id: str, claims: List[Claim],
               evidence: List[EvidenceItem]) -> VerificationReport:
        supported, unsupported, missing, contradictions = [], [], [], []
        used: List[EvidenceItem] = []

        for claim in claims:
            pro = [e for e in evidence if claim.claim_id in e.supports]
            con = [e for e in evidence if claim.claim_id in e.contradicts]
            used.extend(pro + con)

            if con:  # a contradicted claim is neither supported nor merely unsupported
                ids = ", ".join(e.evidence_id for e in con)
                contradictions.append(f"{claim.claim_id} contradicted by {ids}")
            elif any(self._score(e) >= MIN_SUPPORT_RELIABILITY for e in pro):
                supported.append(claim.claim_id)
            elif pro:
                unsupported.append(claim.claim_id)
                missing.append(f"{claim.claim_id}: only low-reliability evidence")
            else:
                unsupported.append(claim.claim_id)
                missing.append(f"{claim.claim_id}: no evidence found")

        unique = {e.evidence_id: e for e in used}.values()
        reliability = (sum(self._score(e) for e in unique) / len(unique)) if unique else 0.0

        return VerificationReport(
            incident_id=incident_id,
            supported_claims=supported,
            unsupported_claims=unsupported,
            missing_evidence=missing,
            contradictions=contradictions,
            source_reliability=round(reliability, 3),
        )
