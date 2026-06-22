"""Brand audit engine: query LLMs, aggregate share of voice, detect competitor shifts."""

from __future__ import annotations

import structlog

from aio_agent.llm_clients import LLMRouter
from aio_agent.models import (
    AuditRun,
    LLMResponse,
    Provider,
    RecommendationRank,
    ShareOfVoice,
)

logger = structlog.get_logger()


def _normalize_name(name: str) -> str:
    """Lowercase and strip whitespace for fuzzy matching."""
    return name.lower().strip()


class BrandAuditor:
    """Runs multi-provider brand audits and computes share of voice."""

    def __init__(self, router: LLMRouter | None = None) -> None:
        self.router = router or LLMRouter()

    async def run_audit(
        self,
        brand_name: str,
        competitors: list[str],
        queries: list[str],
        providers: list[Provider] | None = None,
    ) -> AuditRun:
        """Run a full audit across all queries and providers."""
        logger.info(
            "audit.start",
            brand=brand_name,
            queries=len(queries),
            providers=[p.value for p in (providers or list(Provider))],
        )
        provider_results: list[LLMResponse] = []
        for query in queries:
            results = await self.router.query_all(query, brand_name, competitors, providers)
            provider_results.extend(results)
        sov = self._compute_share_of_voice(brand_name, competitors, provider_results)
        audit = AuditRun(
            brand_name=brand_name,
            competitors=competitors,
            queries=queries,
            provider_results=provider_results,
            share_of_voice=sov,
            status="completed",
        )
        logger.info(
            "audit.complete",
            brand=brand_name,
            total_results=len(provider_results),
            sov_score=sov.score,
        )
        return audit

    def _compute_share_of_voice(
        self,
        brand_name: str,
        competitors: list[str],
        results: list[LLMResponse],
    ) -> ShareOfVoice:
        """Aggregate mentions and top ranks across all LLM responses."""
        brand_key = _normalize_name(brand_name)
        competitor_keys = {c: _normalize_name(c) for c in competitors}

        total_queries = len(results)
        brand_mentions = 0
        brand_top_rank_count = 0
        competitor_counts: dict[str, int] = dict.fromkeys(competitors, 0)
        competitor_top_counts: dict[str, int] = dict.fromkeys(competitors, 0)

        for response in results:
            brand_rank = self._find_rank(response.recommendations, brand_key)
            if brand_rank:
                brand_mentions += 1
                if brand_rank.rank == 1:
                    brand_top_rank_count += 1
            for competitor, key in competitor_keys.items():
                comp_rank = self._find_rank(response.recommendations, key)
                if comp_rank:
                    competitor_counts[competitor] += 1
                    if comp_rank.rank == 1:
                        competitor_top_counts[competitor] += 1

        # Score = weighted combination of mention rate and top-rank rate
        if total_queries == 0:
            score = 0.0
        else:
            mention_rate = brand_mentions / total_queries
            top_rate = brand_top_rank_count / total_queries
            score = round(0.6 * top_rate + 0.4 * mention_rate, 4)

        return ShareOfVoice(
            brand_name=brand_name,
            total_queries=total_queries,
            brand_mentions=brand_mentions,
            brand_top_rank_count=brand_top_rank_count,
            competitor_counts=competitor_counts,
            competitor_top_rank_counts=competitor_top_counts,
            score=score,
        )

    def _find_rank(
        self,
        recommendations: list[RecommendationRank],
        target_key: str,
    ) -> RecommendationRank | None:
        """Find a recommendation by normalized name."""
        for rec in recommendations:
            if _normalize_name(rec.name) == target_key:
                return rec
        return None

    def detect_competitor_shift(
        self,
        previous: AuditRun | None,
        current: AuditRun,
    ) -> list[dict[str, object]]:
        """Detect when a competitor overtakes the brand between two audit runs."""
        shifts: list[dict[str, object]] = []
        if not previous or not previous.share_of_voice or not current.share_of_voice:
            return shifts
        prev = previous.share_of_voice
        curr = current.share_of_voice
        for competitor in current.competitors:
            prev_top = prev.competitor_top_rank_counts.get(competitor, 0)
            curr_top = curr.competitor_top_rank_counts.get(competitor, 0)
            brand_prev_top = prev.brand_top_rank_count
            brand_curr_top = curr.brand_top_rank_count
            if curr_top > prev_top and brand_curr_top < brand_prev_top:
                shifts.append(
                    {
                        "competitor": competitor,
                        "previous_top_count": prev_top,
                        "current_top_count": curr_top,
                        "brand_previous_top_count": brand_prev_top,
                        "brand_current_top_count": brand_curr_top,
                        "message": (
                            f"{competitor} gained top-rank share while {curr.brand_name} lost it."
                        ),
                    }
                )
        return shifts
