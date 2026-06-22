"""Unit tests for the source tracer."""

from __future__ import annotations

import pytest
import respx
from httpx import Response

from aio_agent.models import Citation, LLMResponse, Provider, RecommendationRank
from aio_agent.source_tracer import SourceTracer


@pytest.mark.asyncio
async def test_trace_competitor_sources() -> None:
    """Trace citations for a competitor recommendation."""
    with respx.mock:
        route = respx.get("https://example.com/review").mock(
            return_value=Response(200, text="<html><head><title>Review</title></head><body><p>This is a great competitor review with lots of detail.</p></body></html>")
        )
        tracer = SourceTracer()
        results = [
            LLMResponse(
                provider=Provider.PERPLEXITY,
                query="best tool",
                raw_text="",
                recommendations=[
                    RecommendationRank(
                        name="CompetitorA", rank=1, mentioned=True, sentiment="positive"
                    ),
                ],
                citations=[Citation(url="https://example.com/review", title="Review")],
                model="test",
            )
        ]
        traces = await tracer.trace_competitor_sources(
            brand_name="Acme",
            competitors=["CompetitorA"],
            provider_results=results,
        )
        assert len(traces) == 1
        trace = traces[0]
        assert trace.competitor == "CompetitorA"
        assert route.called
        assert trace.top_citations[0].domain == "example.com"
        await tracer.close()
