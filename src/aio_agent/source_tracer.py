"""Source trace engine: extract competitor citations and scrape insight."""

from __future__ import annotations

import urllib.parse
from collections import Counter

import httpx
import structlog
from bs4 import BeautifulSoup

from aio_agent.config import settings
from aio_agent.models import Citation, LLMResponse, SourceTrace

logger = structlog.get_logger()


class SourceTracer:
    """Traces competitor citations to reveal why a competitor is winning."""

    def __init__(self, http_client: httpx.AsyncClient | None = None) -> None:
        self._client = http_client or httpx.AsyncClient(
            timeout=settings.request_timeout_seconds,
            headers={"User-Agent": settings.user_agent},
            follow_redirects=True,
        )

    async def trace_competitor_sources(
        self,
        brand_name: str,
        competitors: list[str],
        provider_results: list[LLMResponse],
    ) -> list[SourceTrace]:
        """Trace citations for each competitor across all LLM responses."""
        traces: list[SourceTrace] = []
        for competitor in competitors:
            comp_key = competitor.lower().strip()
            competitor_results: list[LLMResponse] = []
            for response in provider_results:
                for rec in response.recommendations:
                    if rec.name.lower().strip() == comp_key and rec.rank <= 3:
                        competitor_results.append(response)
                        break
            if not competitor_results:
                continue
            citations: list[Citation] = []
            for response in competitor_results:
                for citation in response.citations[: settings.max_citations_per_trace]:
                    if citation.url:
                        citations.append(citation)
            enriched = await self._enrich_citations(citations[: settings.max_citations_per_trace])
            domains = self._top_domains(enriched)
            insight = await self._generate_insight(competitor, enriched, brand_name)
            traces.append(
                SourceTrace(
                    competitor=competitor,
                    query="; ".join({r.query for r in competitor_results}),
                    provider=competitor_results[0].provider,
                    top_citations=enriched,
                    common_domains=domains,
                    insight=insight,
                )
            )
        return traces

    async def _enrich_citations(self, citations: list[Citation]) -> list[Citation]:
        """Scrape page titles and snippets for citation URLs."""
        enriched: list[Citation] = []
        for citation in citations:
            try:
                title, snippet = await self._scrape_page(str(citation.url))
                enriched.append(
                    Citation(
                        url=citation.url,
                        title=title or citation.title,
                        domain=self._extract_domain(str(citation.url)),
                        snippet=snippet or citation.snippet,
                        is_competitor_favorable=citation.is_competitor_favorable,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "source_trace.scrape_failed",
                    url=str(citation.url),
                    error=str(exc),
                )
                enriched.append(citation)
        return enriched

    async def _scrape_page(self, url: str) -> tuple[str | None, str | None]:
        """Fetch a URL and extract title + first paragraph text."""
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return None, None
        response = await self._client.get(url)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "lxml")
        title = soup.title.string.strip() if soup.title and soup.title.string else None
        paragraphs = soup.find_all("p")
        snippet = None
        for p in paragraphs:
            text = p.get_text(strip=True)
            if len(text) > 40:
                snippet = text[:300]
                break
        return title, snippet

    def _extract_domain(self, url: str) -> str | None:
        """Extract domain from a URL."""
        try:
            parsed = urllib.parse.urlparse(url)
            return parsed.netloc
        except Exception:  # noqa: BLE001
            return None

    def _top_domains(self, citations: list[Citation], n: int = 5) -> list[str]:
        """Return the most common domains in the citations."""
        domains = [c.domain for c in citations if c.domain]
        return [domain for domain, _ in Counter(domains).most_common(n)]

    async def _generate_insight(
        self,
        competitor: str,
        citations: list[Citation],
        brand_name: str,
    ) -> str:
        """Generate a human-readable insight about the competitor's sources."""
        if not citations:
            return f"No citation sources found for {competitor}."
        domains = self._top_domains(citations, 3)
        domain_str = ", ".join(domains) if domains else "mixed sources"
        titles = [c.title for c in citations[:3] if c.title]
        title_str = "; ".join(titles) if titles else "unclear titles"
        return (
            f"{competitor} is winning on queries where {brand_name} ranks lower. "
            f"Top citation domains: {domain_str}. Sample titles: {title_str}."
        )

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.aclose()
