# AI-Assisted Airlift Mission Planning System

An AI-assisted implementation of the Air Force Planning Process (AFPP) for airlift mission planning. The system guides planners through the seven-step AFPP workflow — from mission initiation through orders development — using AI agents for analysis, course-of-action development, and OPORD generation.

**Current version:** 0.6.0 · **Test suite:** 169/169 passing

---

## Features

- **AFPP state machine** — enforces legal step transitions; prevents skipping or reversing planning phases
- **Mission analysis** — AI agents evaluate payload feasibility, aircraft suitability, crew duty limits, and risk
- **COA development & scoring** — generates and ranks multiple courses of action by risk, timing, and feasibility
- **Physics simulator** — stress-tests COAs against anomalies (headwind, fuel leak, engine degradation, ATC hold)
- **OPORD generation** — produces a five-paragraph Operation Order from the approved COA
- **FRAGORD pipeline** — detects mission changes and generates Fragmentary Orders automatically
- **Natural language interface** — plain-English commands with confirmation flow for consequential changes
- **SSE event streaming** — real-time planning events per session over Server-Sent Events
- **API key auth** — hashed key storage, per-client provisioning
- **Rate limiting** — SlowAPI-based with SSE-aware bypass middleware
- **Async SQLAlchemy + Alembic** — SQLite by default; Postgres-ready via `DATABASE_URL`
- **Docker support** — containerised deployment included

---

## Project Structure

```
mission_planning/
├── agents/                     # Domain AI agents
│   ├── aircraft_matching/      # Fleet capability matching
│   ├── coa_scoring/            # COA risk/feasibility scoring
│   ├── conflict_detection/     # Schedule conflict detection
│   ├── crew_scheduling/        # Duty day and rest compliance
│   ├── fragord_pipeline/       # Change detection & FRAGORD generation
│   ├── fuel_planning/          # Fuel requirement calculation
│   ├── mission_analysis/       # Top-level mission analysis orchestration
│   ├── nl_interface/           # Natural language command parsing
│   ├── risk_assessment/        # Composite risk scoring
│   ├── route_planning/         # Route and leg generation
│   ├── supervisor/             # LangGraph agent graph
│   └── physics.py              # Physics simulation helpers
│
├── apps/planning_api/          # FastAPI application
│   ├── main.py                 # App factory, middleware, lifespan
│   ├── auth.py                 # API key creation and validation
│   ├── database.py             # Async SQLAlchemy engine & session factory
│   ├── event_bus.py            # In-process pub/sub for SSE events
│   ├── opord_generator.py      # Five-paragraph OPORD builder
│   ├── rate_limiter.py         # SlowAPI limiter + SSEAwareRateLimitMiddleware
│   ├── state_machine.py        # AFPP transition rules
│   ├── models/db_models.py     # SQLAlchemy ORM models
│   └── routers/                # API route handlers
│       ├── sessions.py         # Core planning workflow + SSE stream
│       ├── analysis.py         # Mission analysis endpoints
│       ├── coas.py             # COA development & selection
│       ├── nl_interface.py     # NL message / confirm / cancel / history
│       └── fragord.py          # FRAGORD list & apply
│
├── shared/models/              # Pydantic domain models (shared across layers)
│
├── test_system/                # Synthetic user agents & physics simulator
│   ├── simulator/              # Anomaly injector, physics engine
│   └── user_agents/            # Novice, expert, delaying, adversarial planners
│
├── tests/                      # pytest test suite (169 tests)
│
├── alembic/                    # Database migrations
├── docs/                       # Runbook, OpenAPI spec, evaluator guide
├── tools/                      # Run-matrix coverage report generator
│
├── requirements.txt
├── pytest.ini
└── alembic.ini
```

---

## Quick Start

### Prerequisites

- Python 3.10+
- pip

### Install & Run

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# Edit .env — set ADMIN_API_KEY (required) and ANTHROPIC_API_KEY (optional)

# 3. Apply database migrations
alembic upgrade head

# 4. Start the server
uvicorn apps.planning_api.main:app --reload --host 0.0.0.0 --port 8000
```

The API is now available at `http://localhost:8000`.
Interactive docs (Swagger UI): `http://localhost:8000/docs`

### Environment Variables

| Variable | Required | Description |
|---|---|---|
| `ADMIN_API_KEY` | Yes | Admin-level API key for provisioning |
| `ANTHROPIC_API_KEY` | No | Enables LLM-backed agents; rule-based fallback used if absent |
| `DATABASE_URL` | No | SQLAlchemy URL — defaults to `sqlite+aiosqlite:///./mission_planning.db` |

---

## API Overview

All endpoints require `X-API-Key: <key>` header.

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/api/v1/sessions` | Create session (submit PIP) |
| `GET` | `/api/v1/sessions/{id}` | Retrieve session state |
| `POST` | `/api/v1/sessions/{id}/analyze` | Run mission analysis |
| `POST` | `/api/v1/sessions/{id}/develop-coas` | Generate COAs |
| `POST` | `/api/v1/sessions/{id}/transition` | Advance AFPP state |
| `GET` | `/api/v1/sessions/{id}/coa-comparison` | Ranked COA comparison |
| `POST` | `/api/v1/sessions/{id}/select-coa` | Select preferred COA |
| `POST` | `/api/v1/sessions/{id}/generate-opord` | Generate OPORD |
| `POST` | `/api/v1/sessions/{id}/nl/message` | Send NL command |
| `POST` | `/api/v1/sessions/{id}/nl/confirm` | Confirm pending action |
| `POST` | `/api/v1/sessions/{id}/nl/cancel` | Cancel pending action |
| `GET` | `/api/v1/sessions/{id}/nl/history` | NL conversation history |
| `GET` | `/api/v1/sessions/{id}/stream` | SSE event stream |

Full OpenAPI spec: `docs/openapi.json` or `http://localhost:8000/openapi.json`

---

## AFPP Workflow

```
INITIATION → MISSION_ANALYSIS → COA_DEVELOPMENT → COA_WARGAMING
          → COA_COMPARISON → COA_APPROVAL → ORDERS_DEVELOPMENT → APPROVED → EXECUTED
```

Any active state can transition to `CANCELLED`. `COA_COMPARISON` can return to
`COA_DEVELOPMENT` (rejection path). `COA_APPROVAL` can return to `COA_COMPARISON`.

---

## Running Tests

```bash
# Full suite
python -m pytest tests/ -v

# Specific area
python -m pytest tests/test_scenarios_phase5.py -v   # Phase 5 scenarios
python -m pytest tests/test_sse_endpoint.py -v       # SSE streaming
python -m pytest tests/test_load.py -v               # Load test (10 concurrent sessions)

# With coverage
python -m pytest tests/ --cov=. --cov-report=html
```

Test coverage spans 30 mission scenarios across four atmospheric condition categories,
four asset availability states, and three airspace clearance states.

---

## Provisioning API Keys

```python
import asyncio
from apps.planning_api.database import async_session_factory
from apps.planning_api.auth import create_api_key

async def main():
    async with async_session_factory() as db:
        raw_key, record = await create_api_key("operator-1", db)
        await db.commit()
        print("API key:", raw_key)  # shown once — store securely

asyncio.run(main())
```

---

## SSE Streaming

```bash
curl -N http://localhost:8000/api/v1/sessions/{id}/stream \
  -H "X-API-Key: $API_KEY"
```

Events: `connected`, `status_changed`, `heartbeat` (30 s idle keepalive).
Pass `?max_events=N` to cap the stream after N post-connection events (useful in tests).

---

## Production Deployment

Switch to PostgreSQL by setting `DATABASE_URL`:

```bash
export DATABASE_URL="postgresql+asyncpg://user:pass@host/mission_planning"
alembic upgrade head
uvicorn apps.planning_api.main:app --host 0.0.0.0 --port 8000 --workers 4
```

A `Dockerfile` and `docker-compose.yml` are included for containerised deployments.

---

## Documentation

| Document | Location |
|---|---|
| Operator Runbook | `docs/RUNBOOK.md` |
| Evaluator Quick Start Guide | `docs/evaluator_quick_start.docx` |
| OpenAPI Specification | `docs/openapi.json` |
| Run Matrix Coverage Report | `docs/run_matrix_coverage.md` |
