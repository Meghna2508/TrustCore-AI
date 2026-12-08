"""Public API for the TrustCore AI Confidence Intelligence Engine."""
from confidence_engine.adversarial_analyzer import AdversarialAnalyzer, AdversarialResult
from confidence_engine.confidence_scorer import (
    ConfidenceScorer,
    DimensionWeights,
    ScorerResult,
)
from confidence_engine.dependency_analyzer import (
    ClaimClassification,
    DependencyAnalyzer,
    DependencyResult,
    classify_claims,
)
from confidence_engine.engine import (
    ConfidenceEngine,
    ConfidenceEngineError,
    assess,
    get_default_engine,
)
from confidence_engine.trust_evaluator import TrustEvaluator, TrustPolicy
from confidence_engine.trust_revocation import RevocationRecord, TrustRevocationRegistry

__all__ = [
    "AdversarialAnalyzer",
    "AdversarialResult",
    "ClaimClassification",
    "ConfidenceEngine",
    "ConfidenceEngineError",
    "ConfidenceScorer",
    "DependencyAnalyzer",
    "DependencyResult",
    "DimensionWeights",
    "RevocationRecord",
    "ScorerResult",
    "TrustEvaluator",
    "TrustPolicy",
    "TrustRevocationRegistry",
    "assess",
    "classify_claims",
    "get_default_engine",
]
