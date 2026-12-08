"""FastAPI layer. Simulated data only: no real operational action is ever executed.

Run:  python -m uvicorn backend.main:create_app --factory --reload
Docs: http://127.0.0.1:8000/docs
"""
import os
from typing import Optional

from fastapi import FastAPI, HTTPException

from agents.orchestrator import Orchestrator, RunResult
from agents.reasoning_agent import SimulatedReasoningAgent
from agents.scenarios import SCENARIOS, Incident
from agents.engine_factory import get_engine
from backend.database import AuditLog


def create_app(orchestrator: Optional[Orchestrator] = None,
               audit: Optional[AuditLog] = None) -> FastAPI:
    """If you pass your own orchestrator, build it with the same audit log."""
    audit = audit or AuditLog(os.getenv("TRUSTCORE_DB", "trustcore_audit.db"))
    orch = orchestrator or Orchestrator(
        SimulatedReasoningAgent(), get_engine(), audit=audit)

    app = FastAPI(title="TrustCore AI - Orchestration & Decision Control")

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
    def escalations(limit: int = 50):
        return audit.escalations(max(1, min(limit, 200)))

    return app