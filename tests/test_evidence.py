from agents.evidence_agent import EvidenceItem, EvidenceVerificationAgent
from shared.schemas import Claim

agent = EvidenceVerificationAgent()
C1, C2 = Claim(claim_id="c1", text="a"), Claim(claim_id="c2", text="b")


def ev(eid, stype="sensor", supports=(), contradicts=()):
    return EvidenceItem(evidence_id=eid, source="s", source_type=stype,
                        supports=list(supports), contradicts=list(contradicts))


def test_supported_claim():
    r = agent.verify("i1", [C1], [ev("e1", supports=["c1"])])
    assert r.supported_claims == ["c1"] and not r.unsupported_claims
    assert r.source_reliability == 0.9


def test_claim_without_evidence_is_unsupported_and_missing():
    r = agent.verify("i1", [C1], [])
    assert r.unsupported_claims == ["c1"]
    assert "c1: no evidence found" in r.missing_evidence
    assert r.source_reliability == 0.0


def test_contradiction_detected_even_if_also_supported():
    r = agent.verify("i1", [C1], [ev("e1", supports=["c1"]), ev("e2", "log", contradicts=["c1"])])
    assert r.contradictions and "e2" in r.contradictions[0]
    assert "c1" not in r.supported_claims


def test_only_weak_source_is_not_enough():
    r = agent.verify("i1", [C1], [ev("e1", "unknown", supports=["c1"])])
    assert r.unsupported_claims == ["c1"]
    assert "low-reliability" in r.missing_evidence[0]


def test_mixed_claims():
    r = agent.verify("i1", [C1, C2], [ev("e1", supports=["c1"])])
    assert r.supported_claims == ["c1"] and r.unsupported_claims == ["c2"]


def test_reliability_is_average_of_unique_evidence():
    e1, e2 = ev("e1", "sensor", supports=["c1", "c2"]), ev("e2", "human_report", supports=["c2"])
    r = agent.verify("i1", [C1, C2], [e1, e2])
    assert r.source_reliability == 0.75
