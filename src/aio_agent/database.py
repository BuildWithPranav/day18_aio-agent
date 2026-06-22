"""Async SQLAlchemy persistence layer for audits, traces, and blueprints."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, String, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, mapped_column

from aio_agent.config import settings
from aio_agent.models import (
    AuditRun,
    LLMResponse,
    Provider,
    ShareOfVoice,
    SourceTrace,
    StrategyBlueprint,
)


class Base(DeclarativeBase):
    """SQLAlchemy declarative base."""


def _now_utc() -> datetime:
    return datetime.now(UTC)


class AuditRecord(Base):
    """Database record for an audit run."""

    __tablename__ = "audit_runs"

    id = mapped_column(String(36), primary_key=True)
    brand_name = mapped_column(String(255), nullable=False, index=True)
    competitors = mapped_column(JSON, nullable=False)
    queries = mapped_column(JSON, nullable=False)
    provider_results = mapped_column(JSON, default=list)
    share_of_voice = mapped_column(JSON, nullable=True)
    source_traces = mapped_column(JSON, default=list)
    blueprint = mapped_column(JSON, nullable=True)
    status = mapped_column(String(50), default="pending")
    created_at = mapped_column(DateTime, default=_now_utc)


engine = create_async_engine(settings.database_url, echo=False)
async_session = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    """Create tables if they do not exist."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session."""
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


class AuditRepository:
    """Repository for audit persistence."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, audit: AuditRun) -> AuditRun:
        """Save or update an audit run."""
        if not audit.id:
            audit.id = str(uuid.uuid4())
        record = AuditRecord(
            id=audit.id,
            brand_name=audit.brand_name,
            competitors=audit.competitors,
            queries=audit.queries,
            provider_results=[r.model_dump(mode="json") for r in audit.provider_results],
            share_of_voice=(
                audit.share_of_voice.model_dump(mode="json") if audit.share_of_voice else None
            ),
            source_traces=[t.model_dump(mode="json") for t in audit.source_traces],
            blueprint=(audit.blueprint.model_dump(mode="json") if audit.blueprint else None),
            status=audit.status,
            created_at=audit.created_at,
        )
        await self.session.merge(record)
        await self.session.commit()
        return audit

    async def get(self, audit_id: str) -> AuditRun | None:
        """Retrieve an audit run by ID."""
        result = await self.session.execute(select(AuditRecord).where(AuditRecord.id == audit_id))
        record = result.scalar_one_or_none()
        if not record:
            return None
        return self._to_model(record)

    async def get_latest_for_brand(self, brand_name: str) -> AuditRun | None:
        """Get the most recent completed audit for a brand."""
        result = await self.session.execute(
            select(AuditRecord)
            .where(AuditRecord.brand_name == brand_name)
            .where(AuditRecord.status == "completed")
            .order_by(AuditRecord.created_at.desc())
            .limit(1)
        )
        record = result.scalar_one_or_none()
        if not record:
            return None
        return self._to_model(record)

    async def list_recent(self, brand_name: str | None = None, limit: int = 20) -> list[AuditRun]:
        """List recent audits, optionally filtered by brand."""
        stmt = select(AuditRecord).order_by(AuditRecord.created_at.desc()).limit(limit)
        if brand_name:
            stmt = stmt.where(AuditRecord.brand_name == brand_name)
        result = await self.session.execute(stmt)
        return [self._to_model(r) for r in result.scalars().all()]

    def _to_model(self, record: AuditRecord) -> AuditRun:
        """Convert a database record to a Pydantic AuditRun."""
        sov: ShareOfVoice | None = None
        if record.share_of_voice:
            sov = ShareOfVoice(**record.share_of_voice)
        blueprint: StrategyBlueprint | None = None
        if record.blueprint:
            blueprint = StrategyBlueprint(**record.blueprint)
        return AuditRun(
            id=record.id,
            brand_name=record.brand_name,
            competitors=record.competitors,
            queries=record.queries,
            provider_results=[self._parse_llm_response(r) for r in record.provider_results],
            share_of_voice=sov,
            source_traces=[self._parse_source_trace(t) for t in record.source_traces],
            blueprint=blueprint,
            created_at=record.created_at,
            status=record.status,
        )

    @staticmethod
    def _parse_llm_response(data: dict[str, Any]) -> LLMResponse:
        """Hydrate raw JSON into a Pydantic LLMResponse."""
        data["provider"] = Provider(data["provider"])
        return LLMResponse(**data)

    @staticmethod
    def _parse_source_trace(data: dict[str, Any]) -> SourceTrace:
        """Hydrate raw JSON into a Pydantic SourceTrace."""
        data["provider"] = Provider(data["provider"])
        return SourceTrace(**data)
