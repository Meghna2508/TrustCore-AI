"""Tests for claim classification and the dependency-risk proxy."""
from __future__ import annotations

import pytest

from confidence_engine.dependency_analyzer import (
    DependencyAnalyzer,
    classify_claims,
)
from shared.schemas import Claim


def _claims(count: int) -> list[Claim]:
    return [
        Claim(claim_id=f"claim-{index}", text=f"Claim text {index}.")
        for index in range(1, count + 1)
    ]


def test_no_unsupported_claims_yields_zero_penalty(make_request) -> None:
    claims = _claims(2)
    request = make_request(
        claims=claims,
        supported_claims=[claim.claim_id for claim in claims],
        unsupported_claims=[],
    )

    result = DependencyAnalyzer().analyze(request)

    assert result.penalty == pytest.approx(0.0)
    assert result.unsupported_claim_count == 0
    assert result.unmatched_unsupported_count == 0
    assert "proxy" in result.reasons[0].lower()


def test_all_unsupported_claims_yield_full_penalty(make_request) -> None:
    claims = _claims(2)
    request = make_request(
        claims=claims,
        supported_claims=[],
        unsupported_claims=[claim.claim_id for claim in claims],
    )

    result = DependencyAnalyzer().analyze(request)

    assert result.penalty == pytest.approx(1.0)
    assert result.unsupported_claim_count == 2
    assert result.total_claims == 2


def test_half_unsupported_claims_yield_half_penalty(make_request) -> None:
    claims = _claims(2)
    request = make_request(
        claims=claims,
        supported_claims=["claim-1"],
        unsupported_claims=["claim-2"],
    )

    result = DependencyAnalyzer().analyze(request)

    assert result.penalty == pytest.approx(0.5)


@pytest.mark.parametrize(
    ("unsupported_count", "expected"),
    [
        (0, 0.0),
        (1, 1.0 / 3.0),
        (2, 2.0 / 3.0),
        (3, 1.0),
    ],
)
def test_penalty_is_monotonic(
    make_request, unsupported_count: int, expected: float
) -> None:
    claims = _claims(3)
    request = make_request(
        claims=claims,
        supported_claims=[],
        unsupported_claims=[
            claim.claim_id for claim in claims[:unsupported_count]
        ],
    )

    result = DependencyAnalyzer().analyze(request)

    assert result.penalty == pytest.approx(round(expected, 6))
    assert 0.0 <= result.penalty <= 1.0


def test_exact_claim_text_is_supported(make_request) -> None:
    claims = _claims(2)
    request = make_request(
        claims=claims,
        supported_claims=[],
        unsupported_claims=[claims[0].text],
    )

    result = DependencyAnalyzer().analyze(request)

    assert result.penalty == pytest.approx(0.5)
    assert result.unsupported_claim_count == 1


def test_claim_id_match_takes_precedence_over_text_match(make_request) -> None:
    claims = [
        Claim(claim_id="claim-a", text="ambiguous"),
        Claim(claim_id="ambiguous", text="other text"),
    ]
    request = make_request(
        claims=claims,
        supported_claims=[],
        unsupported_claims=["ambiguous"],
    )

    classification = classify_claims(
        request.claims,
        request.verification.supported_claims,
        request.verification.unsupported_claims,
    )

    # "ambiguous" is the id of the second claim, so it must not be matched as
    # the text of the first claim.
    assert classification.unsupported_indices == [1]
    assert classification.supported_indices == []


def test_unsupported_classification_wins_over_supported(make_request) -> None:
    claims = [Claim(claim_id="claim-1", text="shared text")]
    request = make_request(
        claims=claims,
        supported_claims=["claim-1"],
        unsupported_claims=["shared text"],
    )

    classification = classify_claims(
        request.claims,
        request.verification.supported_claims,
        request.verification.unsupported_claims,
    )

    assert classification.supported_indices == []
    assert classification.unsupported_indices == [0]
    assert classification.unknown_indices == []


def test_duplicate_report_entries_do_not_double_count(make_request) -> None:
    claims = _claims(2)
    request = make_request(
        claims=claims,
        supported_claims=[],
        unsupported_claims=[
            claims[0].claim_id,
            claims[0].claim_id,
            claims[0].text,
        ],
    )

    result = DependencyAnalyzer().analyze(request)

    assert result.unsupported_claim_count == 1
    assert result.penalty == pytest.approx(0.5)


def test_unmatched_unsupported_entries_are_counted_conservatively(
    make_request,
) -> None:
    claims = _claims(2)
    request = make_request(
        claims=claims,
        supported_claims=[],
        unsupported_claims=["ghost-claim"],
    )

    result = DependencyAnalyzer().analyze(request)

    assert result.unsupported_claim_count == 0
    assert result.unmatched_unsupported_count == 1
    assert result.penalty == pytest.approx(0.5)
    assert any("counted conservatively" in reason for reason in result.reasons)


def test_empty_claim_list_yields_zero_penalty(make_request) -> None:
    request = make_request(
        claims=[],
        supported_claims=[],
        unsupported_claims=["ghost-claim"],
    )

    result = DependencyAnalyzer().analyze(request)

    assert result.total_claims == 0
    assert result.penalty == pytest.approx(0.0)


def test_unknown_claim_is_classified_as_unknown(make_request) -> None:
    claims = _claims(2)
    request = make_request(
        claims=claims,
        supported_claims=["claim-1"],
        unsupported_claims=[],
    )

    classification = classify_claims(
        request.claims,
        request.verification.supported_claims,
        request.verification.unsupported_claims,
    )

    assert classification.supported_indices == [0]
    assert classification.unsupported_indices == []
    assert classification.unknown_indices == [1]
    assert classification.unknown_count == 1


def test_reason_documents_temporary_proxy(make_request) -> None:
    claims = _claims(1)
    request = make_request(
        claims=claims,
        supported_claims=[],
        unsupported_claims=[claims[0].claim_id],
    )

    result = DependencyAnalyzer().analyze(request)

    reason = " ".join(result.reasons)
    assert "Temporary verification-derived dependency proxy" in reason
    assert "dependency-graph data is not present" in reason


def test_invalid_request_type_is_rejected() -> None:
    with pytest.raises(TypeError, match="ConfidenceRequest"):
        DependencyAnalyzer().analyze("not-a-request")  # type: ignore[arg-type]
