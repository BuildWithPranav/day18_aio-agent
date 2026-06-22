"""Unit tests for the brand audit engine."""

from __future__ import annotations

import pytest

from aio_agent.audit import BrandAuditor
from aio_agent.models import LLMResponse, Provider, RecommendationRank


def _make_response(
    query: str,
    provider: Provider,
    recommendations: list[RecommendationRank],
) -> LLMResponse:
    return LLMResponse(
        provider=provider,
        query=query,
        raw_text="",
        recommendations=recommendations,
        model="test-model",
    )


@pytest.mark.asyncio
async def test_share_of_voice_basic() -> None:
    """Compute share of voice with two queries and one provider."""
    auditor = BrandAuditor()
    results = [
        _make_response(
            "best tool",
            Provider.OPENAI,
            [
                RecommendationRank(name="Acme", rank=1, mentioned=True, sentiment="positive"),
                RecommendationRank(
                    name="CompetitorA", rank=2, mentioned=True, sentiment="neutral"
                ),
            ],
        ),
        _make_response(
            "top tool",
            Provider.OPENAI,
            [
                RecommendationRank(
                    name="CompetitorA", rank=1, mentioned=True, sentiment="positive"
                ),
                RecommendationRank(name="Acme", rank=2, mentioned=True, sentiment="neutral"),
            ],
        ),
    ]
    sov = auditor._compute_share_of_voice("Acme", ["CompetitorA"], results)
    assert sov.total_queries == 2
    assert sov.brand_mentions == 2
    assert sov.brand_top_rank_count == 1
    assert sov.competitor_counts["CompetitorA"] == 2
    assert sov.competitor_top_rank_counts["CompetitorA"] == 1
    assert 0.0 < sov.score < 1.0


def test_detect_competitor_shift() -> None:
    """Detect when a competitor overtakes the brand."""
    # Build previous audit
    from aio_agent.models import AuditRun, ShareOfVoice

    previous = AuditRun(
        brand_name="Acme",
        competitors=["CompetitorA"],
        queries=["q1"],
        share_of_voice=ShareOfVoice(
            brand_name="Acme",
            total_queries=2,
            brand_mentions=2,
            brand_top_rank_count=2,
            competitor_counts={"CompetitorA": 1},
            competitor_top_rank_counts={"CompetitorA": 0},
            score=0.8,
        ),
    )
    current = AuditRun(
        brand_name="Acme",
        competitors=["CompetitorA"],
        queries=["q1"],
        share_of_voice=ShareOfVoice(
            brand_name="Acme",
            total_queries=2,
            brand_mentions=2,
            brand_top_rank_count=1,
            competitor_counts={"CompetitorA": 2},
            competitor_top_rank_counts={"CompetitorA": 1},
            score=0.5,
        ),
    )
    auditor = BrandAuditor()
    shifts = auditor.detect_competitor_shift(previous, current)
    assert len(shifts) == 1
    assert shifts[0]["competitor"] == "CompetitorA"
