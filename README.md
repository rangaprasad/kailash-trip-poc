# Kailash Trip Planner – PoC

This repository contains a proof-of-concept trip planning system for the
Kailash Mansarovar Yatra.

It demonstrates:
- In-memory trip lifecycle
- Rule-based risk and readiness evaluation
- Ops task tracking
- UI-driven recomputation
- Optional workflow emission to n8n (non-blocking)

This is **not production software**. It is a design and architecture PoC.

---

## Quick Start

### Backend
```bash
make dev
Runs at:

API: http://127.0.0.1:8000

UI: http://127.0.0.1:8000/ui/index.html

Docs: http://127.0.0.1:8000/docs

Core APIs
GET /api/v1/demo/kailash_trip_json

POST /api/v1/trips

GET /api/v1/trips/latest

Repo Structure
text
Copy code
backend/
  app/
    main.py        # FastAPI routes
    store.py       # In-memory trip store
    rules.py       # Rule engine (safe, best-effort)
    pricing.py     # Reserved (future)
    integrations/
      n8n.py       # Optional workflow emitter

frontend/
  (static UI served by backend)

docs/
  PRD.md
  ARCHITECTURE.md
  DESIGN_INTENT.md
Key Principles
No database (in-memory only)

No async refactors

No crashes from rule failures

UI always prefers /trips/latest

Backend restart resets state

See docs/ for full context.

yaml
Copy code

---

### 📄 `docs/PRD.md` (Product Requirements)

```md
# Product Requirements – Kailash Trip Planner (PoC)

## Objective
Demonstrate a rule-driven, explainable trip readiness system for
high-risk journeys like Kailash Mansarovar Yatra.

## Users
- Trip planner / coordinator
- Ops and safety reviewer

## Core Concepts
- A Trip is a mutable object
- Ops Tasks gate readiness
- Rules compute risk, warnings, and state
- UI reflects state in real time

## Trip States
- DRAFT
- BLOCKED
- READY

## Functional Requirements
- Create trip from canonical demo JSON
- Track ops tasks (OPEN/DONE)
- Recompute warnings on every change
- Explain *why* a trip is blocked

## Non-Goals
- Persistence
- Authentication
- Payments
- Booking integrations

This PoC is meant to validate **design**, not scale.
