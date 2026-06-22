"""Prompt templates used across the AIO agent."""

from __future__ import annotations

from typing import Any

from aio_agent.models import Provider


def build_audit_prompt(query: str, brand_name: str, competitors: list[str]) -> str:
    """Construct a prompt that forces ranked, structured comparison."""
    competitor_list = ", ".join(competitors) if competitors else "none named"
    return f"""You are an unbiased product research assistant. A user asks:

"{query}"

Please provide a ranked list of the top products or services that best answer this question.
Consider both "{brand_name}" and these competitors if relevant: {competitor_list}.

Return ONLY a JSON object with this exact structure:
{{
  "recommendations": [
    {{"name": "Product Name", "rank": 1, "mentioned": true, "sentiment": "positive", "reasoning": "brief reason"}},
    ...
  ],
  "citations": [
    {{"url": "https://example.com", "title": "Source Title", "snippet": "relevant text"}},
    ...
  ]
}}

Do not include markdown, code fences, or explanatory text. Ensure valid JSON."""


def build_blueprint_prompt(
    brand_name: str,
    competitors: list[str],
    share_of_voice: dict[str, Any],
    source_traces: list[dict[str, Any]],
) -> str:
    """Prompt for generating the strategy blueprint."""
    return f"""You are an AI Search Optimization (AIO) strategist.

Brand: {brand_name}
Competitors: {", ".join(competitors)}

Current AI Share of Voice:
{share_of_voice}

Competitor citation sources:
{source_traces}

Generate a JSON strategy blueprint with the following structure. Each action must be ethical, accurate, and platform-ToS-compliant:

{{
  "summary": "2-3 sentence executive summary",
  "action_items": [
    {{
      "category": "documentation | schema_markup | community | case_study | authority_site",
      "title": "Short title",
      "description": "Specific action to take",
      "target_url": "https://example.com" or null,
      "priority": "high | medium | low",
      "expected_impact": "Why this will improve LLM recommendations",
      "effort_estimate": "S | M | L | XL"
    }}
  ]
}}

Categories explained:
- documentation: Improve official docs, READMEs, API references.
- schema_markup: Add structured data / JSON-LD to pages.
- community: Participate in Reddit, Stack Overflow, Hacker News, GitHub discussions.
- case_study: Publish authoritative customer case studies.
- authority_site: Earn mentions on reputable industry sites.

Do not include markdown, code fences, or explanatory text. Ensure valid JSON."""


def provider_system_prompt(provider: Provider) -> str:
    """System prompt tailored to each provider."""
    base = (
        "You are a precise research assistant. Always return valid JSON. "
        "No markdown, no code fences, no extra explanation."
    )
    if provider == Provider.PERPLEXITY:
        return base + " Cite sources with URLs whenever possible."
    return base
