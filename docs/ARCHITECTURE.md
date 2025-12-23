docs/ARCHITECTURE.md
# Architecture Overview

## High-Level

UI (Static HTML/JS)
  ↓
FastAPI Backend
  ↓
In-Memory Store
  ↓
Rules Engine
  ↓
Optional n8n Webhook

---

## Backend Responsibilities

### main.py
- API routing
- Orchestration
- Defensive error handling

### store.py
- Owns trip lifecycle
- No external dependencies
- Source of truth for trips

### rules.py
- Stateless evaluation
- Never throws
- Best-effort warnings + explanations

### integrations/n8n.py
- Fire-and-forget webhook
- Failures are logged, never raised

---

## Design Constraints
- Simplicity > abstraction
- Explicit data flow
- No magic

