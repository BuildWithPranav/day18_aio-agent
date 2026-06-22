"""Slack alerting system for competitor shifts and blueprint completion."""

from __future__ import annotations

from typing import Any

import httpx
import structlog

from aio_agent.config import settings
from aio_agent.models import AlertEvent, AuditRun, StrategyBlueprint

logger = structlog.get_logger()


class SlackAlerter:
    """Sends formatted alerts to a Slack webhook."""

    def __init__(self, webhook_url: str | None = None) -> None:
        self.webhook_url = webhook_url or settings.slack_webhook_url

    async def send_alert(self, event: AlertEvent) -> bool:
        """Send a single alert event to Slack."""
        if not self.webhook_url:
            logger.warning("slack.not_configured", event_type=event.event_type)
            return False
        color = {"info": "#36a64f", "warning": "#ff9900", "critical": "#ff0000"}.get(
            event.severity, "#36a64f"
        )
        blocks = self._build_blocks(event, color)
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(self.webhook_url, json=blocks)
                response.raise_for_status()
            logger.info("slack.sent", event_type=event.event_type, severity=event.severity)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.error("slack.send_failed", error=str(exc))
            return False

    async def alert_competitor_shift(
        self,
        audit: AuditRun,
        shifts: list[dict[str, Any]],
    ) -> None:
        """Alert when a competitor overtakes the brand."""
        if not shifts:
            return
        for shift in shifts:
            event = AlertEvent(
                event_type="competitor_shift",
                title=f"🚨 Competitor Shift Detected: {shift['competitor']}",
                message=shift["message"],
                payload=shift,
                severity="critical",
            )
            await self.send_alert(event)

    async def alert_blueprint_ready(
        self,
        audit: AuditRun,
        blueprint: StrategyBlueprint,
    ) -> None:
        """Alert when a new strategy blueprint is generated."""
        event = AlertEvent(
            event_type="blueprint_ready",
            title=f"📋 AIO Blueprint Ready for {audit.brand_name}",
            message=blueprint.summary,
            payload={
                "audit_id": audit.id,
                "brand_name": audit.brand_name,
                "action_items": len(blueprint.action_items),
                "top_priority": blueprint.action_items[0].title if blueprint.action_items else None,
            },
            severity="info",
        )
        await self.send_alert(event)

    def _build_blocks(self, event: AlertEvent, color: str) -> dict[str, Any]:
        """Build Slack message payload."""
        fields = [
            {"type": "mrkdwn", "text": f"*Severity:*\n{event.severity}"},
            {"type": "mrkdwn", "text": f"*Time:*\n{event.created_at.isoformat()}"},
        ]
        if event.payload.get("audit_id"):
            fields.append(
                {"type": "mrkdwn", "text": f"*Audit ID:*\n{event.payload['audit_id']}"}
            )
        if event.payload.get("competitor"):
            fields.append(
                {"type": "mrkdwn", "text": f"*Competitor:*\n{event.payload['competitor']}"}
            )
        return {
            "attachments": [
                {
                    "color": color,
                    "blocks": [
                        {
                            "type": "header",
                            "text": {
                                "type": "plain_text",
                                "text": event.title,
                                "emoji": True,
                            },
                        },
                        {
                            "type": "section",
                            "text": {"type": "mrkdwn", "text": event.message},
                        },
                        {"type": "section", "fields": fields},
                        {
                            "type": "context",
                            "elements": [
                                {
                                    "type": "mrkdwn",
                                    "text": "AIO Agent • AI Search Optimization",
                                }
                            ],
                        },
                    ],
                }
            ]
        }
