"""CLI demo: runs every simulated scenario and checks the expected decision."""
import argparse

from agents.engine_factory import get_engine
from agents.orchestrator import Orchestrator
from agents.reasoning_agent import SimulatedReasoningAgent
from agents.scenarios import SCENARIOS


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", choices=["real", "stub"], default=None,
                        help="confidence engine (default: TRUSTCORE_ENGINE or real)")
    engine = get_engine(parser.parse_args().engine)
    print(f"Confidence engine: {type(engine).__name__}\n")
    orch = Orchestrator(SimulatedReasoningAgent(), engine)
    failures = 0
    for name, (incident, expected) in SCENARIOS.items():
        r = orch.handle(incident)
        ok = r.decision.decision == expected
        failures += not ok
        c = r.confidence.confidence_score if r.confidence else None
        print(f"[{'OK' if ok else 'FAIL'}] {name:14} -> {r.decision.decision.value:17} "
              f"(expected {expected.value}) risk={r.risk.level.value:8} conf={c} "
              f"route={r.destination}")
        for reason in r.decision.reasons:
            print(f"       - {reason}")
    print(f"\n{len(SCENARIOS) - failures}/{len(SCENARIOS)} scenarios behaved as expected")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())