"""Strategy blueprint generator using an LLM to create actionable AIO recommendations."""

from __future__ import annotations

import json

import structlog
from openai import AsyncOpenAI

from aio_agent.config import settings
from aio_agent.models import ActionItem, ShareOfVoice, SourceTrace, StrategyBlueprint
from aio_agent.prompts import build_blueprint_prompt

logger = structlog.get_logger()


class BlueprintGenerator:
    """Generates a content strategy blueprint from audit + trace data."""

    def __init__(self, openai_client: AsyncOpenAI | None = None) -> None:
        self._client = openai_client
        self._model = settings.openai_model

    def _get_client(self) -> AsyncOpenAI:
        """Lazy-initialize the OpenAI client."""
        if self._client is None:
            if not settings.openai_api_key:
                raise RuntimeError("OpenAI API key not configured")
            self._client = AsyncOpenAI(api_key=settings.openai_api_key)
        return self._client

    async def generate(
        self,
        brand_name: str,
        competitors: list[str],
        share_of_voice: ShareOfVoice,
        source_traces: list[SourceTrace],
        audit_id: str | None = None,
    ) -> StrategyBlueprint:
        """Generate the strategy blueprint using GPT-4o."""
        prompt = build_blueprint_prompt(
            brand_name=brand_name,
            competitors=competitors,
            share_of_voice=share_of_voice.model_dump(mode="json"),
            source_traces=[t.model_dump(mode="json") for t in source_traces],
        )
        try:
            client = self._get_client()
            response = await client.chat.completions.create(
                model=self._model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are an AI Search Optimization strategist. "
                            "Return only valid JSON. No markdown."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.4,
            )
            raw = response.choices[0].message.content or "{}"
            data = json.loads(raw)
        except Exception as exc:  # noqa: BLE001
            logger.error("blueprint.generation_failed", error=str(exc))
            return self._fallback_blueprint(brand_name, competitors, audit_id)

        action_items = [
            ActionItem(
                category=item.get("category", "documentation"),
                title=item.get("title", "Untitled action"),
                description=item.get("description", ""),
                target_url=item.get("target_url"),
                priority=item.get("priority", "medium"),
                expected_impact=item.get("expected_impact", ""),
                effort_estimate=item.get("effort_estimate", ""),
            )
            for item in data.get("action_items", [])
        ]

        return StrategyBlueprint(
            brand_name=brand_name,
            audit_id=audit_id,
            summary=data.get("summary", f"Blueprint for improving {brand_name} AI visibility."),
            action_items=action_items,
        )

    def _fallback_blueprint(
        self,
        brand_name: str,
        competitors: list[str],
        audit_id: str | None = None,
    ) -> StrategyBlueprint:
        """Return a safe default blueprint if LLM generation fails."""
        return StrategyBlueprint(
            brand_name=brand_name,
            audit_id=audit_id,
            summary=f"Fallback blueprint for {brand_name}. Improve documentation, schema markup, and community presence.",
            action_items=[
                ActionItem(
                    category="documentation",
                    title="Improve official documentation",
                    description="Ensure docs are comprehensive, up-to-date, and include comparison pages.",
                    priority="high",
                    expected_impact="LLMs will cite authoritative docs more often.",
                    effort_estimate="M",
                ),
                ActionItem(
                    category="schema_markup",
                    title="Add structured data to key pages",
                    description="Add JSON-LD Product, FAQ, and Organization schema to homepage and product pages.",
                    priority="high",
                    expected_impact="Helps LLM web crawlers extract structured facts.",
                    effort_estimate="S",
                ),
                ActionItem(
                    category="community",
                    title="Engage on Reddit and Stack Overflow",
                    description="Answer relevant questions and link to official resources where appropriate.",
                    priority="medium",
                    expected_impact="Earns mentions in community threads that LLMs cite.",
                    effort_estimate="L",
                ),
                ActionItem(
                    category="case_study",
                    title="Publish customer case studies",
                    description="Create authoritative case studies with measurable outcomes.",
                    priority="medium",
                    expected_impact="Provides LLMs with trusted, factual content to reference.",
                    effort_estimate="M",
                ),
            ],
        )
