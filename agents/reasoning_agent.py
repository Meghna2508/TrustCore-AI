"""Reasoning step: turns an incident/query into claims to be verified.

Simulated for now (predefined claims). To plug in an LLM later, implement
generate_claims(incident_id, query) -> List[Claim] and pass it to the Orchestrator.
"""
from typing import Dict, List, Optional, Protocol

from agents.scenarios import SIM_CLAIMS
from shared.schemas import Claim


class ReasoningAgent(Protocol):
    def generate_claims(self, incident_id: str, query: str) -> List[Claim]: ...


class SimulatedReasoningAgent:
    def __init__(self, claims: Optional[Dict[str, List[Claim]]] = None):
        self.claims = claims if claims is not None else SIM_CLAIMS

    def generate_claims(self, incident_id: str, query: str) -> List[Claim]:
        return list(self.claims.get(incident_id, []))
