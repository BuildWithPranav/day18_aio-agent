"""Command-line interface for the AIO agent."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import structlog

from aio_agent.config import settings
from aio_agent.database import AuditRepository, async_session, init_db
from aio_agent.graph import AIOOrchestrator
from aio_agent.models import AuditRequest, Provider

logger = structlog.get_logger()


async def run_single_audit(
    brand: str | None = None,
    competitors: list[str] | None = None,
) -> None:
    """Run a single audit from the command line."""
    await init_db()
    brand = brand or settings.brand_name
    competitors = competitors or settings.competitors
    async with async_session() as session:
        repo = AuditRepository(session)
        previous = await repo.get_latest_for_brand(brand)
        orchestrator = AIOOrchestrator()
        request = AuditRequest(
            brand_name=brand,
            competitors=competitors,
            queries=[
                f"best {brand} alternative",
                f"top {brand} competitors",
                f"{brand} vs {competitors[0] if competitors else 'competitors'}",
            ],
            providers=[Provider.OPENAI, Provider.ANTHROPIC, Provider.PERPLEXITY],
            trace_sources=True,
            generate_blueprint=True,
            send_alerts=True,
        )
        state = await orchestrator.run(request, previous_audit=previous)
        audit = state["audit"]
        if audit:
            audit.created_at = datetime.now(UTC)
            await repo.save(audit)
            print(f"Audit complete: {audit.id}")
            if audit.share_of_voice:
                print(f"Share of Voice: {audit.share_of_voice.score:.2%}")
            if audit.blueprint:
                print(f"Blueprint actions: {len(audit.blueprint.action_items)}")
        else:
            print(f"Audit failed: {state['errors']}")


def main() -> None:
    """CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="AIO Agent CLI")
    parser.add_argument("--brand", type=str, help="Brand name to audit")
    parser.add_argument("--competitors", type=str, help="Comma-separated competitors")
    args = parser.parse_args()
    competitors = [c.strip() for c in args.competitors.split(",")] if args.competitors else None
    asyncio.run(run_single_audit(brand=args.brand, competitors=competitors))


if __name__ == "__main__":
    main()
