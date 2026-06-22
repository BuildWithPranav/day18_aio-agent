"""Async multi-provider LLM clients with rate limiting, retries, and fallback routing."""

from __future__ import annotations

import asyncio
import json
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import httpx
import structlog
from anthropic import AsyncAnthropic
from anthropic.types import TextBlock
from openai import AsyncOpenAI
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from aio_agent.config import settings
from aio_agent.models import Citation, LLMResponse, Provider, RecommendationRank
from aio_agent.prompts import build_audit_prompt, provider_system_prompt

logger = structlog.get_logger()


@dataclass
class RateLimiter:
    """Token-bucket style rate limiter per provider."""

    max_requests: int
    window_seconds: float = 60.0
    _requests: deque[float] = field(default_factory=deque)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def acquire(self) -> None:
        """Acquire a slot, waiting if rate limit is reached."""
        async with self._lock:
            now = asyncio.get_event_loop().time()
            cutoff = now - self.window_seconds
            while self._requests and self._requests[0] < cutoff:
                self._requests.popleft()
            if len(self._requests) >= self.max_requests:
                sleep_until = self._requests[0] + self.window_seconds
                sleep_for = sleep_until - now
                if sleep_for > 0:
                    logger.warning(
                        "rate_limiter.sleep",
                        sleep_seconds=sleep_for,
                        max_requests=self.max_requests,
                    )
                    await asyncio.sleep(sleep_for)
            self._requests.append(asyncio.get_event_loop().time())


class LLMClient:
    """Base async LLM client interface."""

    provider: Provider
    model: str
    rate_limiter: RateLimiter
    enabled: bool

    async def query(
        self,
        query: str,
        brand_name: str,
        competitors: list[str],
    ) -> LLMResponse:
        """Execute a single structured audit query."""
        raise NotImplementedError

    def _parse_json(self, text: str) -> dict[str, Any]:
        """Extract JSON from model output, stripping fences."""
        text = text.strip()
        if text.startswith("```"):
            text = text.strip("`")
            if text.lower().startswith("json"):
                text = text[4:].strip()
        return json.loads(text)  # type: ignore[no-any-return]

    def _extract_recommendations(self, data: dict[str, Any]) -> list[RecommendationRank]:
        """Parse recommendation list from model JSON."""
        return [
            RecommendationRank(
                name=item.get("name", ""),
                rank=item.get("rank", idx + 1),
                mentioned=item.get("mentioned", True),
                sentiment=item.get("sentiment", "neutral"),
                reasoning=item.get("reasoning", ""),
            )
            for idx, item in enumerate(data.get("recommendations", []))
        ]

    def _extract_citations(self, data: dict[str, Any]) -> list[Citation]:
        """Parse citation list from model JSON."""
        citations = []
        for item in data.get("citations", []):
            try:
                citations.append(
                    Citation(
                        url=item.get("url"),
                        title=item.get("title"),
                        domain=item.get("domain"),
                        snippet=item.get("snippet", ""),
                        is_competitor_favorable=item.get("is_competitor_favorable", False),
                    )
                )
            except Exception:  # noqa: BLE001
                continue
        return citations


class OpenAIClient(LLMClient):
    """OpenAI GPT client."""

    def __init__(self, api_key: str | None = None) -> None:
        self.provider = Provider.OPENAI
        self.model = settings.openai_model
        self.rate_limiter = RateLimiter(max_requests=settings.openai_rpm)
        self._api_key = api_key or settings.openai_api_key
        self.enabled = bool(self._api_key)
        self._client: AsyncOpenAI | None = None

    def _get_client(self) -> AsyncOpenAI:
        """Lazy-initialize the OpenAI client to avoid missing-key errors at import time."""
        if self._client is None:
            if not self._api_key:
                raise RuntimeError("OpenAI API key not configured")
            self._client = AsyncOpenAI(api_key=self._api_key)
        return self._client

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((Exception,)),
        reraise=True,
    )
    async def query(
        self,
        query: str,
        brand_name: str,
        competitors: list[str],
    ) -> LLMResponse:
        await self.rate_limiter.acquire()
        prompt = build_audit_prompt(query, brand_name, competitors)
        client = self._get_client()
        response = await client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": provider_system_prompt(self.provider)},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        raw = response.choices[0].message.content or "{}"
        data = self._parse_json(raw)
        return LLMResponse(
            provider=self.provider,
            query=query,
            raw_text=raw,
            recommendations=self._extract_recommendations(data),
            citations=self._extract_citations(data),
            model=self.model,
            usage_tokens={
                "prompt": response.usage.prompt_tokens if response.usage else 0,
                "completion": response.usage.completion_tokens if response.usage else 0,
            },
        )


class AnthropicClient(LLMClient):
    """Anthropic Claude client."""

    def __init__(self, api_key: str | None = None) -> None:
        self.provider = Provider.ANTHROPIC
        self.model = settings.anthropic_model
        self.rate_limiter = RateLimiter(max_requests=settings.anthropic_rpm)
        self._api_key = api_key or settings.anthropic_api_key
        self.enabled = bool(self._api_key)
        self._client: AsyncAnthropic | None = None

    def _get_client(self) -> AsyncAnthropic:
        """Lazy-initialize the Anthropic client."""
        if self._client is None:
            if not self._api_key:
                raise RuntimeError("Anthropic API key not configured")
            self._client = AsyncAnthropic(api_key=self._api_key)
        return self._client

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((Exception,)),
        reraise=True,
    )
    async def query(
        self,
        query: str,
        brand_name: str,
        competitors: list[str],
    ) -> LLMResponse:
        await self.rate_limiter.acquire()
        prompt = build_audit_prompt(query, brand_name, competitors)
        client = self._get_client()
        response = await client.messages.create(
            model=self.model,
            max_tokens=2048,
            temperature=0.2,
            system=provider_system_prompt(self.provider),
            messages=[{"role": "user", "content": prompt}],
        )
        first_block = response.content[0] if response.content else None
        raw = first_block.text if isinstance(first_block, TextBlock) else "{}"
        data = self._parse_json(raw)
        return LLMResponse(
            provider=self.provider,
            query=query,
            raw_text=raw,
            recommendations=self._extract_recommendations(data),
            citations=self._extract_citations(data),
            model=self.model,
            usage_tokens={
                "input": response.usage.input_tokens if response.usage else 0,
                "output": response.usage.output_tokens if response.usage else 0,
            },
        )


class PerplexityClient(LLMClient):
    """Perplexity Sonar client using direct HTTP API."""

    BASE_URL = "https://api.perplexity.ai"

    def __init__(self, api_key: str | None = None) -> None:
        self.provider = Provider.PERPLEXITY
        self.model = settings.perplexity_model
        self.rate_limiter = RateLimiter(max_requests=settings.perplexity_rpm)
        self.enabled = bool(api_key or settings.perplexity_api_key)
        self._api_key = api_key or settings.perplexity_api_key

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((Exception,)),
        reraise=True,
    )
    async def query(
        self,
        query: str,
        brand_name: str,
        competitors: list[str],
    ) -> LLMResponse:
        await self.rate_limiter.acquire()
        if not self._api_key:
            raise RuntimeError("Perplexity API key not configured")
        prompt = build_audit_prompt(query, brand_name, competitors)
        async with httpx.AsyncClient(
            base_url=self.BASE_URL,
            timeout=settings.request_timeout_seconds,
        ) as client:
            response = await client.post(
                "/chat/completions",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": provider_system_prompt(self.provider)},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.2,
                },
            )
            response.raise_for_status()
            body = response.json()
        choice = body["choices"][0]["message"]["content"]
        raw = choice if isinstance(choice, str) else "{}"
        data = self._parse_json(raw)
        citations = []
        for url in body.get("citations", []):
            citations.append(
                Citation(
                    url=url,
                    domain=str(url).split("/")[2] if "/" in str(url) else None,
                    snippet="",
                )
            )
        return LLMResponse(
            provider=self.provider,
            query=query,
            raw_text=raw,
            recommendations=self._extract_recommendations(data),
            citations=citations or self._extract_citations(data),
            model=self.model,
            usage_tokens=body.get("usage", {}),
        )


class LLMRouter:
    """Routes queries to enabled providers with fallback."""

    def __init__(self) -> None:
        self.clients: dict[Provider, LLMClient] = {
            Provider.OPENAI: OpenAIClient(),
            Provider.ANTHROPIC: AnthropicClient(),
            Provider.PERPLEXITY: PerplexityClient(),
        }

    def enabled_providers(self, providers: list[Provider] | None = None) -> list[Provider]:
        """Return enabled providers, optionally filtered."""
        if providers is None:
            providers = list(self.clients.keys())
        return [p for p in providers if self.clients[p].enabled]

    async def query_all(
        self,
        query: str,
        brand_name: str,
        competitors: list[str],
        providers: list[Provider] | None = None,
    ) -> list[LLMResponse]:
        """Query all enabled providers concurrently, collecting successes and failures."""
        enabled = self.enabled_providers(providers)
        if not enabled:
            logger.error("llm_router.no_providers_enabled")
            return []

        async def _safe_query(provider: Provider) -> LLMResponse | None:
            try:
                return await self.clients[provider].query(query, brand_name, competitors)
            except Exception as exc:  # noqa: BLE001
                logger.error(
                    "llm_router.query_failed",
                    provider=provider.value,
                    query=query,
                    error=str(exc),
                )
                return None

        tasks = [_safe_query(p) for p in enabled]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        successful: list[LLMResponse] = []
        for result in results:
            if isinstance(result, LLMResponse):
                successful.append(result)
        return successful
