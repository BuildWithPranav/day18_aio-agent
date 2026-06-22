"""Pydantic models for all data contracts in the AIO Agent."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, HttpUrl


def _now_utc() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(UTC)


class Provider(StrEnum):
    """Supported LLM providers for audits."""

    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    PERPLEXITY = "perplexity"


class RecommendationRank(BaseModel):
    """Ranked brand/competitor in an LLM response."""

    name: str = Field(..., description="Brand or competitor name")
    rank: int = Field(..., description="1-based rank")
    mentioned: bool = Field(..., description="Whether the brand was mentioned at all")
    sentiment: str = Field(
        default="neutral",
        description="Overall sentiment: positive, neutral, or negative",
    )
    reasoning: str = Field(default="", description="Why the model ranked it here")


class Citation(BaseModel):
    """A single citation / footnote extracted from an LLM response."""

    url: HttpUrl | None = Field(default=None, description="Source URL")
    title: str | None = Field(default=None, description="Source title")
    domain: str | None = Field(default=None, description="Domain of the source")
    snippet: str = Field(default="", description="Text snippet associated with citation")
    is_competitor_favorable: bool = Field(
        default=False,
        description="Whether the citation favors a competitor",
    )


class LLMResponse(BaseModel):
    """Raw + structured output from a single LLM query."""

    provider: Provider
    query: str
    raw_text: str
    recommendations: list[RecommendationRank] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    latency_ms: int = Field(default=0)
    completed_at: datetime = Field(default_factory=_now_utc)
    model: str = Field(default="", description="Model identifier used")
    usage_tokens: dict[str, int] = Field(default_factory=dict)


class ShareOfVoice(BaseModel):
    """Aggregated AI Share of Voice across providers and queries."""

    brand_name: str
    total_queries: int
    brand_mentions: int
    brand_top_rank_count: int
    competitor_counts: dict[str, int] = Field(default_factory=dict)
    competitor_top_rank_counts: dict[str, int] = Field(default_factory=dict)
    score: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="0-1 share of voice score",
    )
    generated_at: datetime = Field(default_factory=_now_utc)


class AuditRun(BaseModel):
    """A complete audit execution result."""

    id: str | None = Field(default=None)
    brand_name: str
    competitors: list[str]
    queries: list[str]
    provider_results: list[LLMResponse] = Field(default_factory=list)
    share_of_voice: ShareOfVoice | None = None
    source_traces: list[SourceTrace] = Field(default_factory=list)
    blueprint: StrategyBlueprint | None = None
    created_at: datetime = Field(default_factory=_now_utc)
    status: str = Field(default="pending")


class SourceTrace(BaseModel):
    """Result of tracing citations for a competitor recommendation."""

    competitor: str
    query: str
    provider: Provider
    top_citations: list[Citation] = Field(default_factory=list)
    common_domains: list[str] = Field(default_factory=list)
    insight: str = Field(default="", description="Why the competitor is winning here")
    scraped_at: datetime = Field(default_factory=_now_utc)


class ActionItem(BaseModel):
    """A single strategy action item."""

    category: str = Field(
        ...,
        description="Category: documentation, schema_markup, community, case_study, etc.",
    )
    title: str
    description: str
    target_url: HttpUrl | None = None
    priority: str = Field(default="medium", description="high, medium, or low")
    expected_impact: str = Field(default="", description="Expected impact on LLM recommendations")
    effort_estimate: str = Field(default="", description="T-shirt size effort")


class StrategyBlueprint(BaseModel):
    """Generated data injection / content strategy blueprint."""

    brand_name: str
    audit_id: str | None = None
    summary: str
    action_items: list[ActionItem] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=_now_utc)


class AlertEvent(BaseModel):
    """An alert event to be sent to Slack."""

    event_type: str
    title: str
    message: str
    payload: dict[str, Any] = Field(default_factory=dict)
    severity: str = Field(default="info", description="info, warning, or critical")
    created_at: datetime = Field(default_factory=_now_utc)


class AuditRequest(BaseModel):
    """API request body to trigger a brand audit."""

    brand_name: str
    competitors: list[str]
    queries: list[str]
    providers: list[Provider] = Field(
        default_factory=lambda: [Provider.OPENAI, Provider.ANTHROPIC, Provider.PERPLEXITY],
    )
    trace_sources: bool = Field(default=True)
    generate_blueprint: bool = Field(default=True)
    send_alerts: bool = Field(default=True)


class AuditStatusResponse(BaseModel):
    """API response for audit status."""

    audit_id: str
    status: str
    brand_name: str
    created_at: datetime
