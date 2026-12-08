"""Chooses the confidence engine. No silent fallback: asking for the real
engine when it is missing is an error, so a demo never runs on fake scores."""
import os
from typing import Optional


def get_engine(name: Optional[str] = None):
    name = (name or os.getenv("TRUSTCORE_ENGINE", "real")).lower()
    if name == "stub":
        from agents.stub_confidence import StubConfidenceEngine
        return StubConfidenceEngine()
    if name == "real":
        try:
            from confidence_engine import ConfidenceEngine
        except ImportError as exc:
            raise RuntimeError(
                "Package 'confidence_engine' not found. Merge the confidence branch, "
                "or run with TRUSTCORE_ENGINE=stub / --engine stub.") from exc
        return ConfidenceEngine()
    raise ValueError(f"Unknown engine '{name}' (use 'real' or 'stub')")