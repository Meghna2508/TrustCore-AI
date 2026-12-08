"""Orchestrator: runs the whole workflow for one incident.

incident -> reasoning -> evidence verification -> confidence engine
         -> risk assessment -> decision controller -> routing (-> audit)
"""
from concurrent.futures import ThreadPoolExecutor
from typing import Any, List, Optional

from pydantic import BaseModel

from agents.evidence_agent import EvidenceVerificationAgent
from agents.scenarios import Incident
from decision_engine.decision_controller import ControllerConfig, decide, parse_confidence
from decision_engine.risk_assessment import assess_risk
from decision_engine.routing import Route, route
from shared.schemas import (
    Claim, ConfidenceAssessment, ConfidenceRequest, Decision, RiskAssessment,
    VerificationReport,
)


class RunResult(BaseModel):
    incident_id: str
    claims: List[Claim]
    verification: VerificationReport
    confidence: Optional[ConfidenceAssessment]
    risk: RiskAssessment
    decision: Decision
    destination: str
    next_step: str
    engine_error: Optional[str] = None
    proposed_action: Optional[str] = None


class Orchestrator:
    def __init__(self, reasoning_agent, confidence_engine,
                 evidence_agent: Optional[EvidenceVerificationAgent] = None,
                 config: ControllerConfig = ControllerConfig(),
                 audit=None, engine_timeout: float = 5.0):
        self.reasoning = reasoning_agent
        self.confidence_engine = confidence_engine
        self.evidence = evidence_agent or EvidenceVerificationAgent()
        self.config = config
        self.audit = audit  # optional: any object with .record(RunResult)
        self.engine_timeout = engine_timeout

    def _call_engine(self, request: ConfidenceRequest):
        """Returns (raw_output, error). Never raises, never waits past the timeout."""
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            future = pool.submit(self.confidence_engine.assess, request)
            return future.result(timeout=self.engine_timeout), None
        except Exception as exc:  # timeout, crash, anything: fail safe
            return None, f"{type(exc).__name__}: {exc}"
        finally:
            pool.shutdown(wait=False)

    def handle(self, incident: Incident) -> RunResult:
        claims = self.reasoning.generate_claims(incident.incident_id, incident.query)
        report = self.evidence.verify(incident.incident_id, claims, incident.evidence)

        request = ConfidenceRequest(incident_id=incident.incident_id, query=incident.query,
                                    claims=claims, verification=report)
        raw, error = self._call_engine(request)
        confidence = parse_confidence(raw)
        if confidence is None and error is None:
            error = "Confidence engine returned invalid data"

        risk = assess_risk(incident.proposed_action)
        decision = decide(incident.incident_id, confidence, risk, report,
                          needs_specialist=incident.needs_specialist, config=self.config)
        where = route(decision)

        result = RunResult(
            incident_id=incident.incident_id, claims=claims, verification=report,
            confidence=confidence, risk=risk, decision=decision,
            destination=where.destination, next_step=where.next_step, engine_error=error,
            proposed_action=incident.proposed_action.description)
        if self.audit is not None:
            self.audit.record(result)
        return result