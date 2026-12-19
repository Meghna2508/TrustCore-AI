"""FastAPI layer. Simulated data only: no real operational action is ever executed.

Run:  python -m uvicorn backend.main:create_app --factory --reload
Docs: http://127.0.0.1:8000/docs
"""
import os
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from agents.orchestrator import Orchestrator, RunResult
from agents.reasoning_agent import SimulatedReasoningAgent
from agents.scenarios import SCENARIOS, Incident
from agents.engine_factory import get_engine
from backend.database import AuditLog, EscalationNotFound, StaleEscalation

DEFAULT_CORS_ORIGINS = ("http://localhost:3000,http://127.0.0.1:3000,"
                        "http://localhost:5173,http://127.0.0.1:5173")


class ReviewRequest(BaseModel):
    """A human's decision on an escalation. Reviewer is self-declared (no auth yet)."""
    outcome: Literal["APPROVED", "REJECTED"]
    reviewer: str = Field(max_length=100)
    note: str = Field(default="", max_length=1000)

    @field_validator("reviewer")
    @classmethod
    def _reviewer_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("reviewer must not be blank")
        return v


def create_app(orchestrator: Optional[Orchestrator] = None,
               audit: Optional[AuditLog] = None) -> FastAPI:
    """If you pass your own orchestrator, build it with the same audit log."""
    audit = audit or AuditLog(os.getenv("TRUSTCORE_DB", "trustcore_audit.db"))
    orch = orchestrator or Orchestrator(
        SimulatedReasoningAgent(), get_engine(), audit=audit)

    if os.getenv("TRUSTCORE_SEED_DEMO") == "1" and not audit.recent(1):
        # Hosted demos on free plans lose their database when they sleep. This runs every
        # built-in (simulated) scenario once through the real pipeline so the log is never empty.
        for incident, _ in SCENARIOS.values():
            orch.handle(incident)

    app = FastAPI(title="TrustCore AI - Orchestration & Decision Control")
    origins = [o.strip() for o in os.getenv("TRUSTCORE_CORS_ORIGINS", DEFAULT_CORS_ORIGINS).split(",")
               if o.strip()]
    regex = os.getenv("TRUSTCORE_CORS_ORIGIN_REGEX") or None  # e.g. https://.*\\.vercel\\.app
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_origin_regex=regex,
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/scenarios")
    def scenarios():
        return [{"name": name, "incident_id": inc.incident_id, "domain": inc.domain,
                 "query": inc.query, "expected_decision": expected.value}
                for name, (inc, expected) in SCENARIOS.items()]

    @app.post("/scenarios/{name}/run", response_model=RunResult)
    def run_scenario(name: str):
        if name not in SCENARIOS:
            raise HTTPException(404, f"Unknown scenario '{name}'")
        return orch.handle(SCENARIOS[name][0])

    @app.post("/incidents", response_model=RunResult)
    def run_incident(incident: Incident):
        return orch.handle(incident)

    @app.get("/decisions")
    def decisions(limit: int = 20):
        return audit.recent(max(1, min(limit, 200)))

    @app.get("/decisions/{decision_id}")
    def decision(decision_id: int):
        row = audit.get(decision_id)
        if row is None:
            raise HTTPException(404, "Decision not found")
        return row

    @app.get("/incidents/{incident_id}/history")
    def incident_history(incident_id: str):
        rows = audit.history(incident_id)
        if not rows:
            raise HTTPException(404, "No history for this incident")
        return rows

    @app.get("/escalations")
    def escalations(limit: int = 50,
                    status: Optional[str] = Query(None, pattern="^(PENDING|APPROVED|REJECTED)$"),
                    current_only: bool = False):
        """The human queue. Use status=PENDING&current_only=true for items awaiting review."""
        return audit.escalations(max(1, min(limit, 200)), status=status, current_only=current_only)

    @app.get("/escalations/{escalation_id}")
    def escalation(escalation_id: int):
        row = audit.get_escalation(escalation_id)
        if row is None:
            raise HTTPException(404, "Escalation not found")
        return {**row, "reviews": audit.reviews(escalation_id)}

    @app.post("/escalations/{escalation_id}/review", status_code=201)
    def review_escalation(escalation_id: int, body: ReviewRequest):
        """Record a human approve/reject. Nothing is executed by this system."""
        try:
            review = audit.record_review(escalation_id, body.outcome, body.reviewer, body.note)
        except EscalationNotFound:
            raise HTTPException(404, "Escalation not found")
        except StaleEscalation as exc:
            raise HTTPException(409, str(exc))
        return {**review, "action_executed": False}

    @app.get("/reviews")
    def reviews(limit: int = 50):
        return audit.reviews(limit=max(1, min(limit, 200)))

    @app.get("/summary")
    def summary():
        return audit.summary()

    return app