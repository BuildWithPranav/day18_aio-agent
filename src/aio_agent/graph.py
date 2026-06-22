"""LangGraph orchestrator for the AIO agent pipeline."""

from __future__ import annotations

from typing import Any

import structlog
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from aio_agent.alerts import SlackAlerter
from aio_agent.audit import BrandAuditor
from aio_agent.blueprint import BlueprintGenerator
from aio_agent.models import (
    AuditRequest,
    AuditRun,
    SourceTrace,
    StrategyBlueprint,
)
from aio_agent.source_tracer import SourceTracer

logger = structlog.get_logger()


class AIOState(TypedDict):
    """LangGraph state for the AIO pipeline."""

    request: AuditRequest
    audit: AuditRun | None
    previous_audit: AuditRun | None
    source_traces: list[SourceTrace]
    blueprint: StrategyBlueprint | None
    shifts: list[dict[str, Any]]
    alerts_sent: int
    errors: list[str]


class AIOOrchestrator:
    """LangGraph orchestrator that wires audit → trace → blueprint → alert."""

    def __init__(
        self,
        auditor: BrandAuditor | None = None,
        tracer: SourceTracer | None = None,
        blueprint_generator: BlueprintGenerator | None = None,
        alerter: SlackAlerter | None = None,
    ) -> None:
        self.auditor = auditor or BrandAuditor()
        self.tracer = tracer or SourceTracer()
        self.blueprint_generator = blueprint_generator or BlueprintGenerator()
        self.alerter = alerter or SlackAlerter()
        self.graph: Any = self._build_graph()

    def _build_graph(self) -> Any:
        """Build the compiled LangGraph state machine."""
        builder = StateGraph(AIOState)
        builder.add_node("audit", self._run_audit)
        builder.add_node("trace", self._run_trace)
        builder.add_node("blueprint", self._run_blueprint)
        builder.add_node("alert", self._run_alert)

        builder.add_edge(START, "audit")
        builder.add_edge("audit", "trace")
        builder.add_edge("trace", "blueprint")
        builder.add_edge("blueprint", "alert")
        builder.add_edge("alert", END)

        return builder.compile()

    async def run(self, request: AuditRequest, previous_audit: AuditRun | None = None) -> AIOState:
        """Execute the full AIO pipeline and return the final state."""
        initial_state: AIOState = {
            "request": request,
            "audit": None,
            "previous_audit": previous_audit,
            "source_traces": [],
            "blueprint": None,
            "shifts": [],
            "alerts_sent": 0,
            "errors": [],
        }
        return await self.graph.ainvoke(initial_state)  # type: ignore[no-any-return]

    async def _run_audit(self, state: AIOState) -> AIOState:
        """LangGraph node: run the brand audit."""
        request = state["request"]
        try:
            audit = await self.auditor.run_audit(
                brand_name=request.brand_name,
                competitors=request.competitors,
                queries=request.queries,
                providers=request.providers,
            )
            state["audit"] = audit
            logger.info(
                "graph.audit_complete",
                brand=audit.brand_name,
                results=len(audit.provider_results),
                sov=audit.share_of_voice.score if audit.share_of_voice else 0.0,
            )
        except Exception as exc:  # noqa: BLE001
            state["errors"].append(f"audit_failed: {exc}")
            logger.error("graph.audit_failed", error=str(exc))
        return state

    async def _run_trace(self, state: AIOState) -> AIOState:
        """LangGraph node: trace competitor citations."""
        if not state["audit"] or not state["request"].trace_sources:
            return state
        audit = state["audit"]
        try:
            traces = await self.tracer.trace_competitor_sources(
                brand_name=audit.brand_name,
                competitors=audit.competitors,
                provider_results=audit.provider_results,
            )
            state["source_traces"] = traces
            audit.source_traces = traces
            logger.info("graph.trace_complete", traces=len(traces))
        except Exception as exc:  # noqa: BLE001
            state["errors"].append(f"trace_failed: {exc}")
            logger.error("graph.trace_failed", error=str(exc))
        finally:
            await self.tracer.close()
        return state

    async def _run_blueprint(self, state: AIOState) -> AIOState:
        """LangGraph node: generate strategy blueprint."""
        audit = state["audit"]
        if not audit or not audit.share_of_voice or not state["request"].generate_blueprint:
            return state
        try:
            blueprint = await self.blueprint_generator.generate(
                brand_name=audit.brand_name,
                competitors=audit.competitors,
                share_of_voice=audit.share_of_voice,
                source_traces=state["source_traces"],
                audit_id=audit.id,
            )
            state["blueprint"] = blueprint
            audit.blueprint = blueprint
            logger.info("graph.blueprint_complete", actions=len(blueprint.action_items))
        except Exception as exc:  # noqa: BLE001
            state["errors"].append(f"blueprint_failed: {exc}")
            logger.error("graph.blueprint_failed", error=str(exc))
        return state

    async def _run_alert(self, state: AIOState) -> AIOState:
        """LangGraph node: send Slack alerts on competitor shifts and blueprint ready."""
        if not state["request"].send_alerts:
            return state
        audit = state["audit"]
        if not audit:
            return state

        shifts = self.auditor.detect_competitor_shift(state["previous_audit"], audit)
        state["shifts"] = shifts
        if shifts:
            await self.alerter.alert_competitor_shift(audit, shifts)
            state["alerts_sent"] += len(shifts)

        if state["blueprint"]:
            await self.alerter.alert_blueprint_ready(audit, state["blueprint"])
            state["alerts_sent"] += 1

        logger.info("graph.alert_complete", alerts_sent=state["alerts_sent"])
        return state
