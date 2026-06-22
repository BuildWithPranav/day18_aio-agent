"""APScheduler entry point for recurring background audits."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from aio_agent.config import settings
from aio_agent.database import AuditRepository, async_session, init_db
from aio_agent.graph import AIOOrchestrator
from aio_agent.models import AuditRequest, Provider

logger = structlog.get_logger()


def _default_queries(brand_name: str) -> list[str]:
    """Seed queries for the brand and competitors."""
    return [
        f"best {brand_name} alternative",
        f"top {brand_name} competitors",
        f"{brand_name} vs competitors",
        f"best tool for {brand_name} use case",
    ]


async def _scheduled_audit(brand_name: str, competitors: list[str]) -> None:
    """Background task: run an audit and persist it."""
    logger.info("scheduler.audit_start", brand=brand_name)
    async with async_session() as session:
        repo = AuditRepository(session)
        previous = await repo.get_latest_for_brand(brand_name)
        orchestrator = AIOOrchestrator()
        request = AuditRequest(
            brand_name=brand_name,
            competitors=competitors,
            queries=_default_queries(brand_name),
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
            logger.info(
                "scheduler.audit_complete",
                brand=brand_name,
                audit_id=audit.id,
                sov=audit.share_of_voice.score if audit.share_of_voice else 0.0,
            )
        else:
            logger.error("scheduler.audit_failed", errors=state["errors"])


async def main() -> None:
    """Start the scheduler."""
    await init_db()
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        _scheduled_audit,
        "cron",
        hour=6,
        minute=0,
        args=[settings.brand_name, settings.competitors],
        id="daily_aio_audit",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("scheduler.started", brand=settings.brand_name)
    try:
        while True:
            await asyncio.sleep(3600)
    except (KeyboardInterrupt, asyncio.CancelledError):
        scheduler.shutdown()
        logger.info("scheduler.stopped")


if __name__ == "__main__":
    asyncio.run(main())
