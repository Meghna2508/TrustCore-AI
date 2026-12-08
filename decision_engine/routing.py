"""Maps a Decision to the next handler. Nothing here executes real actions."""
from dataclasses import dataclass

from shared.schemas import Decision, DecisionType


@dataclass(frozen=True)
class Route:
    destination: str
    next_step: str


_ROUTES = {
    DecisionType.ANSWER: Route("respond", "Deliver the answer / recommended action"),
    DecisionType.VERIFY: Route("verification_queue", "Gather or re-check evidence, then re-run"),
    DecisionType.CLARIFY: Route("clarification", "Ask the requester for the missing information"),
    DecisionType.SPECIALIST_REVIEW: Route("specialist_queue", "Hand over to a domain specialist"),
    DecisionType.HUMAN_ESCALATION: Route("human_escalation_queue", "Human must authorize before any action"),
    DecisionType.REASSESS: Route("reasoning_rerun", "Re-run reasoning with the contradicting evidence"),
}
_SAFE_DEFAULT = _ROUTES[DecisionType.HUMAN_ESCALATION]


def route(decision: Decision) -> Route:
    return _ROUTES.get(decision.decision, _SAFE_DEFAULT)
