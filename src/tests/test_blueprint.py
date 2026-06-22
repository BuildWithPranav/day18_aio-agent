"""Unit tests for the blueprint generator."""

from __future__ import annotations

from aio_agent.blueprint import BlueprintGenerator


def test_fallback_blueprint() -> None:
    """Fallback blueprint returns actionable items when LLM is unavailable."""
    generator = BlueprintGenerator(openai_client=None)  # type: ignore[arg-type]
    blueprint = generator._fallback_blueprint("Acme", ["CompetitorA"], audit_id="test-123")
    assert blueprint.brand_name == "Acme"
    assert blueprint.audit_id == "test-123"
    assert len(blueprint.action_items) >= 3
    categories = {a.category for a in blueprint.action_items}
    assert "documentation" in categories
    assert "schema_markup" in categories
