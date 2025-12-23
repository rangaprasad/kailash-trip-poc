from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, List

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .store import Store

# Optional n8n/webhook emitter (best-effort). Failures must NEVER crash the app.
try:
    from .integrations.n8n import emit_event  # type: ignore
except Exception:
    emit_event = None  # type: ignore


app = FastAPI(title="Kailash Trip POC Backend", version="0.1.0")


# ----------------------------
# UI mounting
# ----------------------------
_BACKEND_DIR = Path(__file__).resolve().parents[1]  # .../backend
_UI_DIR = _BACKEND_DIR / "ui"
if _UI_DIR.exists():
    app.mount("/ui", StaticFiles(directory=str(_UI_DIR), html=True), name="ui")
    print(f"[ui] serving UI from: {str(_UI_DIR)}")
else:
    print(f"[ui] WARNING: UI directory not found. /ui/* will 404. Looked for: {str(_UI_DIR)}")


# ----------------------------
# Store singleton
# ----------------------------
_STORE: Optional[Store] = None


def _get_store() -> Store:
    global _STORE
    if _STORE is None:
        _STORE = Store()
    return _STORE


# ----------------------------
# Helpers
# ----------------------------
def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso_dt(s: Any) -> Optional[datetime]:
    if not s or not isinstance(s, str):
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def _ensure_trip_id_and_timestamps(trip: Dict[str, Any]) -> Dict[str, Any]:
    t = dict(trip) if isinstance(trip, dict) else {"trip": trip}

    trip_id = t.get("id") or t.get("trip_id") or t.get("tripId")
    if not trip_id:
        trip_id = f"trip_{int(datetime.now(timezone.utc).timestamp())}"
    t["id"] = str(trip_id)

    now_iso = _utc_now_iso()
    if not t.get("created_at"):
        t["created_at"] = now_iso
    if not t.get("updated_at"):
        t["updated_at"] = now_iso

    return t


def _pick_latest_trip(store: Store) -> Optional[Dict[str, Any]]:
    try:
        trips = store.list_trips()
    except Exception as e:
        print(f"[latest] store.list_trips failed (ignored): {e}")
        return None

    if not trips:
        return None

    def key_fn(t: Dict[str, Any]) -> Tuple[int, Any, Any]:
        dt = _parse_iso_dt(t.get("created_at"))
        if dt is not None:
            return (1, dt, t.get("id") or "")
        return (0, str(t.get("id") or ""), "")

    return max(trips, key=key_fn)


def _save_trip(store: Store, trip: Dict[str, Any]) -> Dict[str, Any]:
    if not hasattr(store, "upsert_trip"):
        raise HTTPException(status_code=500, detail="Store.upsert_trip() not found")

    safe_trip = _ensure_trip_id_and_timestamps(trip)
    return store.upsert_trip(safe_trip)


def _warn_to_message(w: Any) -> str:
    # UI expects warnings as either string or object with .message
    if isinstance(w, str):
        return w
    if isinstance(w, dict):
        title = str(w.get("title") or w.get("code") or "Warning")
        detail = str(w.get("detail") or "")
        if detail:
            return f"{title} — {detail}"
        return title
    return str(w)


def _to_ui_trip(trip: Dict[str, Any]) -> Dict[str, Any]:
    """
    Adapter to match frontend expectations without changing Store internals.

    UI expects:
      trip_id, status, warnings[{message}], ops_tasks[{task_id,label,status}]
      plus itinerary as-is.
    """
    t = dict(trip)

    trip_id = str(t.get("id") or t.get("trip_id") or t.get("tripId") or "")
    status = t.get("state") or t.get("status") or "DRAFT"

    warnings_in = t.get("warnings", [])
    if not isinstance(warnings_in, list):
        warnings_in = []
    warnings_out = [{"message": _warn_to_message(w)} for w in warnings_in]

    tasks_in = t.get("ops_tasks", [])
    if not isinstance(tasks_in, list):
        tasks_in = []
    tasks_out: List[Dict[str, Any]] = []
    for task in tasks_in:
        if not isinstance(task, dict):
            continue
        task_id = str(task.get("id") or task.get("task_id") or task.get("taskId") or "")
        label = task.get("title") or task.get("label") or task.get("kind") or task_id
        tasks_out.append(
            {
                "task_id": task_id,
                "label": str(label),
                "status": task.get("status") or "OPEN",
                # keep any extra fields for debugging, non-breaking
                "kind": task.get("kind"),
                "detail": task.get("detail"),
            }
        )

    return {
        "trip_id": trip_id,
        "title": t.get("title") or "Untitled Trip",
        "status": status,
        "itinerary": t.get("itinerary") or {},
        "warnings": warnings_out,
        "ops_tasks": tasks_out,
        # UI renders this if present
        "causal_explanation": t.get("causal_explanation") or "",
    }


# ----------------------------
# API endpoints (must exist)
# ----------------------------

@app.get("/")
def root():
    return RedirectResponse(url="/ui/index.html")


@app.get("/api/v1/health")
def health() -> JSONResponse:
    return JSONResponse(content={"ok": True})


@app.get("/api/v1/demo/kailash_trip_json")
def demo_kailash_trip_json() -> JSONResponse:
    store = _get_store()
    try:
        payload = store.sample_kailash_trip_json()
        # NOTE: demo returns "raw" payload used as POST input in UI
        return JSONResponse(content=payload)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"demo failed: {e}")


@app.post("/api/v1/trips")
def create_trip(trip: Dict[str, Any]) -> JSONResponse:
    """
    Hard constraint: signature must remain exactly:
        def create_trip(trip: Dict[str, Any]) -> JSONResponse

    UI sends: { "payload": <demoTrip> }
    We'll accept either:
      - direct trip dict, or
      - wrapper with "payload"
    """
    store = _get_store()

    # UI wrapper
    if isinstance(trip, dict) and "payload" in trip and isinstance(trip["payload"], dict):
        incoming = trip["payload"]
    else:
        incoming = trip

    saved = _save_trip(store, incoming)

    if emit_event is not None:
        try:
            emit_event("trip.created", trip_id=str(saved.get("id") or ""), payload=saved)
        except Exception as e:
            print(f"[n8n] emit_event failed (ignored): {e}")

    return JSONResponse(content=_to_ui_trip(saved))


@app.get("/api/v1/trips/latest")
def get_latest_trip() -> JSONResponse:
    store = _get_store()

    latest = _pick_latest_trip(store)
    if latest is None:
        try:
            latest = store.create_trip()
        except Exception as e:
            raise HTTPException(status_code=404, detail=f"no trips found, and sample create failed: {e}")

    return JSONResponse(content=_to_ui_trip(latest))


@app.post("/api/v1/trips/{trip_id}/ops/tasks/{task_id}/toggle")
def toggle_task(trip_id: str, task_id: str) -> JSONResponse:
    """
    This route is required by the UI JS.
    Best-effort: never crash; if not found, return 404.
    """
    store = _get_store()

    updated = store.toggle_task(trip_id=trip_id, task_id=task_id)
    if updated is None:
        raise HTTPException(status_code=404, detail="trip not found")

    # optional event emission
    if emit_event is not None:
        try:
            emit_event("trip.task_toggled", trip_id=str(trip_id), payload={"task_id": task_id})
        except Exception as e:
            print(f"[n8n] emit_event failed (ignored): {e}")

    return JSONResponse(content=_to_ui_trip(updated))

