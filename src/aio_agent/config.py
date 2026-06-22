"""Application configuration loaded from environment variables."""

from __future__ import annotations

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized environment-based configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    database_url: str = Field(
        default="sqlite+aiosqlite:///./aio_agent.db",
        alias="DATABASE_URL",
    )

    # LLM providers
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    anthropic_api_key: str | None = Field(default=None, alias="ANTHROPIC_API_KEY")
    perplexity_api_key: str | None = Field(default=None, alias="PERPLEXITY_API_KEY")

    openai_model: str = Field(default="gpt-4o", alias="OPENAI_MODEL")
    anthropic_model: str = Field(
        default="claude-3-5-sonnet-20241022",
        alias="ANTHROPIC_MODEL",
    )
    perplexity_model: str = Field(default="sonar-pro", alias="PERPLEXITY_MODEL")

    # Rate limits (requests per minute)
    openai_rpm: int = Field(default=60, alias="OPENAI_RPM")
    anthropic_rpm: int = Field(default=40, alias="ANTHROPIC_RPM")
    perplexity_rpm: int = Field(default=20, alias="PERPLEXITY_RPM")

    # Slack
    slack_webhook_url: str | None = Field(default=None, alias="SLACK_WEBHOOK_URL")

    # Brand defaults
    brand_name: str = Field(default="YourCompany", alias="BRAND_NAME")
    competitors: list[str] = Field(default_factory=list, alias="COMPETITORS")
    audit_queries_per_run: int = Field(default=50, alias="AUDIT_QUERIES_PER_RUN")
    max_daily_audit_runs: int = Field(default=3, alias="MAX_DAILY_AUDIT_RUNS")

    # Perplexity search toggle
    perplexity_search_enabled: bool = Field(default=True, alias="PERPLEXITY_SEARCH_ENABLED")

    # Web scraping
    user_agent: str = Field(
        default="AIO-Agent/1.0 (research bot)",
        alias="USER_AGENT",
    )
    request_timeout_seconds: int = Field(default=30, alias="REQUEST_TIMEOUT_SECONDS")
    max_citations_per_trace: int = Field(default=10, alias="MAX_CITATIONS_PER_TRACE")

    # Redis (optional)
    redis_url: str | None = Field(default=None, alias="REDIS_URL")

    @field_validator("competitors", mode="before")
    @classmethod
    def _split_competitors(cls, value: str | list[str] | None) -> list[str]:
        """Parse comma-separated competitor list from env string."""
        if value is None:
            return []
        if isinstance(value, list):
            return value
        return [item.strip() for item in str(value).split(",") if item.strip()]


# Singleton settings instance
settings = Settings()
