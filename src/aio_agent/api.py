"""FastAPI application exposing the AIO agent endpoints."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import structlog
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from aio_agent.config import settings
from aio_agent.database import AuditRepository, get_session, init_db
from aio_agent.graph import AIOOrchestrator
from aio_agent.models import AuditRequest, AuditRun

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize database on startup."""
    await init_db()
    logger.info("api.startup", env=settings.app_env)
    yield
    logger.info("api.shutdown")


app = FastAPI(
    title="AIO Agent",
    description="AI Search Optimization agent API",
    version="1.0.0",
    lifespan=lifespan,
)

orchestrator = AIOOrchestrator()


async def get_repo(session: AsyncSession = Depends(get_session)) -> AuditRepository:
    """Dependency: provide an audit repository."""
    return AuditRepository(session)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "service": "aio-agent", "version": "1.0.0"}


@app.post("/api/v1/audits", response_model=AuditRun)
async def create_audit(
    request: AuditRequest,
    repo: AuditRepository = Depends(get_repo),
) -> AuditRun:
    """Trigger a new AIO audit run."""
    previous = await repo.get_latest_for_brand(request.brand_name)
    state = await orchestrator.run(request, previous_audit=previous)
    audit = state["audit"]
    if not audit:
        raise HTTPException(status_code=500, detail="Audit failed: " + "; ".join(state["errors"]))
    audit.created_at = datetime.now(UTC)
    await repo.save(audit)
    return audit


@app.get("/api/v1/audits/{audit_id}", response_model=AuditRun)
async def get_audit(
    audit_id: str,
    repo: AuditRepository = Depends(get_repo),
) -> AuditRun:
    """Retrieve a single audit by ID."""
    audit = await repo.get(audit_id)
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    return audit


@app.get("/api/v1/audits", response_model=list[AuditRun])
async def list_audits(
    brand_name: str | None = None,
    limit: int = 20,
    repo: AuditRepository = Depends(get_repo),
) -> list[AuditRun]:
    """List recent audits, optionally filtered by brand."""
    return await repo.list_recent(brand_name=brand_name, limit=limit)


@app.get("/api/v1/brands/{brand_name}/share-of-voice")
async def get_share_of_voice(
    brand_name: str,
    repo: AuditRepository = Depends(get_repo),
) -> JSONResponse:
    """Get the latest share-of-voice for a brand."""
    audit = await repo.get_latest_for_brand(brand_name)
    if not audit or not audit.share_of_voice:
        raise HTTPException(status_code=404, detail="No share of voice data found")
    return JSONResponse(content=audit.share_of_voice.model_dump(mode="json"))
