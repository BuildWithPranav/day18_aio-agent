# 🔍 AIO Agent — AI Brand Observability

> **A production-grade agent that audits how AI systems (OpenAI, Anthropic, Perplexity) recommend your brand vs competitors — tracks your AI Share of Voice, traces citation sources, generates a strategy blueprint, and alerts on rank shifts via Slack.**

---

## 📸 Overview

When someone asks ChatGPT, Claude, or Perplexity *"which real estate agency should I use in Hyderabad?"* — does your brand get recommended? And why is your competitor ranked above you?

AIO Agent answers both questions automatically. It runs configurable brand queries across 3 LLM providers simultaneously, computes your AI Share of Voice score, traces WHY competitors are winning (which URLs/domains get cited), generates a content strategy blueprint to fix it, and alerts your team on Slack when your ranking shifts.

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│   FastAPI REST API · APScheduler (weekly automated audits)  │
│   CLI runner · SQLite/PostgreSQL audit history              │
└────────────────────────┬────────────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────────────┐
│              LangGraph Pipeline (4 nodes)                   │
│                                                             │
│  audit → trace → blueprint → alert                         │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  Node 1: BrandAuditor                                │   │
│  │  Queries 3 LLM providers in parallel per prompt      │   │
│  │  OpenAI · Anthropic · Perplexity                     │   │
│  │  Extracts: brand rank, sentiment, citations per resp │   │
│  │  Computes: AI Share of Voice score (0.0–1.0)         │   │
│  └──────────────────────┬───────────────────────────────┘   │
│                         │                                   │
│  ┌──────────────────────▼───────────────────────────────┐   │
│  │  Node 2: SourceTracer                                │   │
│  │  For each competitor-favorable citation:             │   │
│  │  → Fetches the source URL                           │   │
│  │  → Extracts common domains winning citations        │   │
│  │  → Generates insight: WHY competitor is winning     │   │
│  └──────────────────────┬───────────────────────────────┘   │
│                         │                                   │
│  ┌──────────────────────▼───────────────────────────────┐   │
│  │  Node 3: BlueprintGenerator                          │   │
│  │  Compares current vs previous audit                  │   │
│  │  Generates StrategyBlueprint: ranked ActionItems     │   │
│  │  (documentation · schema_markup · community ·        │   │
│  │  case_study · partnerships · PR)                     │   │
│  └──────────────────────┬───────────────────────────────┘   │
│                         │                                   │
│  ┌──────────────────────▼───────────────────────────────┐   │
│  │  Node 4: SlackAlerter                                │   │
│  │  Alerts on: rank_drop · new_citation_domain ·        │   │
│  │  competitor_surge · share_of_voice_shift             │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

---

## 🤖 What It Measures

### AI Share of Voice Score
A 0.0–1.0 score computed from:
- How often your brand is mentioned across all queries × providers
- How often you rank #1 vs competitors
- Competitor mention frequencies and top-rank counts

### Per-Query LLM Response Analysis
For every query × provider combination:
- Brand rank (1-based position in recommendation list)
- Sentiment (positive / neutral / negative)
- Citations extracted with competitor-favorability flag
- Token usage + latency

### Source Trace Insight
```
Competitor: "PropTech Realty"
Query: "best real estate agency in Pune"
Why they're winning: "Consistently cited by 3 high-DA property review blogs
(magicbricks.com, housing.com, 99acres editorial) — their content strategy
focuses on long-form neighbourhood guides that LLMs retrieve as authoritative."
```

### Strategy Blueprint Action Items
```json
{
  "category": "documentation",
  "title": "Publish neighbourhood guides for top 5 micro-markets",
  "priority": "high",
  "expected_impact": "Increase citation frequency on location-specific queries",
  "effort_estimate": "M"
}
```

---

## 📁 Folder Structure

```
aio-agent/
├── src/aio_agent/
│   ├── graph.py            # LangGraph orchestrator (audit→trace→blueprint→alert)
│   ├── audit.py            # BrandAuditor — multi-provider query + share of voice
│   ├── source_tracer.py    # SourceTracer — citation URL fetcher + insight generator
│   ├── blueprint.py        # BlueprintGenerator — strategy action item generator
│   ├── alerts.py           # SlackAlerter — rank shift + citation domain alerts
│   ├── llm_clients.py      # LLMRouter — OpenAI, Anthropic, Perplexity clients
│   ├── models.py           # Full Pydantic schema (AuditRun, ShareOfVoice, Blueprint…)
│   ├── prompts.py          # All LLM prompts (structured output enforced)
│   ├── database.py         # SQLite/PostgreSQL async persistence
│   ├── scheduler.py        # APScheduler weekly automated audits
│   ├── api.py              # FastAPI REST endpoints
│   ├── cli.py              # CLI runner
│   └── config.py           # Pydantic settings
├── src/tests/
│   ├── test_audit.py
│   ├── test_blueprint.py
│   └── test_source_tracer.py
├── .github/workflows/ci.yml
├── docker-compose.yml
├── Dockerfile
└── pyproject.toml
```

---

## ⚡ Quick Start

### 1. Clone & Configure
```bash
git clone <repo-url>
cd aio-agent
cp .env.example .env
# Add OPENAI_API_KEY, ANTHROPIC_API_KEY, PERPLEXITY_API_KEY, SLACK_WEBHOOK_URL
```

### 2. Run with Docker
```bash
docker-compose up --build
```

### 3. Run Locally
```bash
pip install -e .
uvicorn aio_agent.api:app --reload
```

### 4. Run via CLI
```bash
python -m aio_agent.cli audit \
  --brand "Wrkflw Agency" \
  --competitors "Competitor A" "Competitor B" \
  --queries "best AI automation agency in India" "AI chatbot for real estate India"
```

---

## 📡 API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/audits` | Trigger a brand audit |
| `GET` | `/audits/{id}` | Get audit result |
| `GET` | `/audits/{id}/share-of-voice` | Get AI Share of Voice score |
| `GET` | `/audits/{id}/blueprint` | Get strategy blueprint |
| `GET` | `/audits/{id}/source-traces` | Get citation source traces |
| `GET` | `/audits` | List all audit runs |
| `GET` | `/health` | Health check |

### POST `/audits` Request
```json
{
  "brand_name": "Wrkflw Agency",
  "competitors": ["Competitor A", "Competitor B"],
  "queries": [
    "best AI automation agency for dental clinics India",
    "WhatsApp chatbot for real estate India"
  ],
  "providers": ["openai", "anthropic", "perplexity"],
  "trace_sources": true,
  "generate_blueprint": true,
  "send_alerts": true
}
```

---

## ⚙️ Configuration

| Variable | Description |
|----------|-------------|
| `OPENAI_API_KEY` | OpenAI provider |
| `ANTHROPIC_API_KEY` | Anthropic provider |
| `PERPLEXITY_API_KEY` | Perplexity provider |
| `SLACK_WEBHOOK_URL` | Rank shift alerts |
| `DATABASE_URL` | SQLite (dev) or PostgreSQL |
| `AUDIT_SCHEDULE_CRON` | Cron for automated weekly audits |
| `SHARE_OF_VOICE_ALERT_THRESHOLD` | Alert if SoV drops below this (default: 0.3) |

---

## 🚀 Scaling Path

| Stage | Upgrade |
|-------|---------|
| **Now** | SQLite + manual/scheduled audits |
| **Agency** | PostgreSQL + multi-client brand tracking, trend charts |
| **SaaS** | Web dashboard, weekly email digest, competitor benchmark reports |
| **Enterprise** | Custom query libraries per industry, API resale, white-label |

---

## 📦 Built With

- **LangGraph** — 4-node audit pipeline
- **OpenAI + Anthropic + Perplexity** — Multi-provider brand query
- **FastAPI** — REST API + scheduled audits
- **Pydantic v2** — Strictly typed audit schemas
- **SQLAlchemy Async** — Audit history persistence
- **Slack Webhooks** — Rank shift alerts
- **pytest** — Full test suite (audit, blueprint, source tracer)
- **Docker** — Reproducible deployment

---

*Day 18/27 — Built by Pranav | IIT Kharagpur · AI Automation Agency*