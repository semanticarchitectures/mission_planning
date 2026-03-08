# Mission Planning System — Operator Runbook

**Version:** 0.6.0
**Last Updated:** March 2026

## 1. Quick Start

### Prerequisites
- Python 3.10+
- pip

### Installation
```bash
pip install -r requirements.txt
```

### Environment Configuration
Copy `.env.example` to `.env` and set:
- `ADMIN_API_KEY` — API key for administrative access (required)
- `ANTHROPIC_API_KEY` — Claude API key for LLM-backed agents (optional; rule-based fallback used if absent)
- `DATABASE_URL` — SQLite (default) or PostgreSQL connection string

### Start the API Server
```bash
uvicorn apps.planning_api.main:app --reload --host 0.0.0.0 --port 8000
```

API available at: http://localhost:8000  
Interactive docs: http://localhost:8000/docs  
OpenAPI spec: http://localhost:8000/openapi.json

## 2. Running Tests
```bash
# All tests
python -m pytest tests/ -v

# Phase-specific
python -m pytest tests/test_scenarios.py tests/test_scenarios_phase3.py tests/test_scenarios_phase5.py -v

# Load test
python -m pytest tests/test_load.py -v

# With coverage
python -m pytest tests/ --cov=. --cov-report=html
```

## 3. API Key Management

Generate an API key (run once):
```python
from apps.planning_api.auth import create_api_key
key_data = create_api_key("operator-1", is_admin=False)
print(key_data["key"])  # store securely
```

Pass key as header: `X-API-Key: <your-key>`

## 4. Planning Workflow

The system follows the AFPP 7-step process:

1. **INITIATION** — Create session with PIP: `POST /api/v1/sessions`
2. **MISSION_ANALYSIS** — Trigger analysis: `POST /api/v1/sessions/{id}/analyze`
3. **COA_DEVELOPMENT** — Develop COAs: `POST /api/v1/sessions/{id}/develop-coas`
4. **COA_WARGAMING** — Run simulator (external step)
5. **COA_COMPARISON** — View comparison: `GET /api/v1/sessions/{id}/coa-comparison`
6. **COA_APPROVAL** — Select COA: `POST /api/v1/sessions/{id}/select-coa`
7. **ORDERS_DEVELOPMENT** — Generate OPORD: `POST /api/v1/sessions/{id}/generate-opord`

Advance state manually: `POST /api/v1/sessions/{id}/transition {"target_status": "MISSION_ANALYSIS"}`

## 5. Natural Language Interface

```bash
# Send a message
curl -X POST http://localhost:8000/api/v1/sessions/{id}/nl/message \
  -H "X-API-Key: $API_KEY" \
  -d '{"text": "Update departure time to 0600Z", "planner_id": "planner-1"}'

# Confirm pending action
curl -X POST http://localhost:8000/api/v1/sessions/{id}/nl/confirm \
  -H "X-API-Key: $API_KEY" \
  -d '{"action_id": "<pending_action_id>"}'
```

## 6. Run Matrix Coverage Report
```bash
python tools/run_matrix_coverage.py
# Output: docs/run_matrix_coverage.md
```

## 7. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| 401 Unauthorized | Missing/invalid API key | Set X-API-Key header |
| 422 Invalid transition | AFPP state machine violation | Check current status, use valid next state |
| 404 Session not found | Wrong session ID | Verify session was created |
| Agent returns rule-based output | No ANTHROPIC_API_KEY set | Set key in .env for LLM-backed agents |
| Tests fail with DB error | SQLite lock | Run tests with `pytest -x` to stop at first failure |

## 8. SSE Event Streaming

Subscribe to live planning events for a session:

```bash
curl -N http://localhost:8000/api/v1/sessions/{id}/stream \
  -H "X-API-Key: $API_KEY"
```

Events are delivered as Server-Sent Events (SSE). Event types:

| Event | When |
|---|---|
| `connected` | Immediately on subscribe — confirms session is valid |
| `status_changed` | When session transitions to a new AFPP state |
| `heartbeat` | Every 30 s while no other events are pending |

For integration testing, use `?max_events=N` to cap the stream after N post-connection events so the response terminates cleanly.

## 9. Production Deployment

Switch to PostgreSQL:
```bash
export DATABASE_URL="postgresql+asyncpg://user:pass@host/mission_planning"
```

All other configuration remains the same.
