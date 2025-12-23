# backend/app/store.py
from __future__ import annotations

import copy
import uuid
from typing import Any, Dict, Optional

try:
    # Safe, package-relative import
    from .rules import evaluate_trip  # type: ignore
except Exception:  # pragma: no cover
    evaluate_trip = None  # type: ignore


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class Store:
    """
    In-memory store for the POC.

    Contract:
      - Stores trips keyed by trip["id"]
      - Does NOT require a DB
      - Must be robust: no method should crash the whole app during normal use
    """

    def __init__(self) -> None:
        self._trips: Dict[str, Dict[str, Any]] = {}

    # ---------------------------
    # Sample trip factory
    # ---------------------------
    def sample_kailash_trip_json(self) -> Dict[str, Any]:
        """
        Baseline POC trip with:
          - itinerary
          - ops tasks (clickable toggles)
          - warnings computed from rules
        """
        trip = {
            "id": _new_id("trip"),
            "title": "Kailash Mansarovar Yatra",
            "risk_band": "MEDIUM_HIGH",
            "state": "DRAFT",  # DRAFT -> BLOCKED -> READY
            "meta": {
                "max_altitude_m": 5630,  # above 4500m => medical gating
                "start_city": "Delhi",
                "route": "Lipulekh",
                "season": "May-Sep",
            },
            "created_at": None,
            "updated_at": None,
            "itinerary": {
                "days": [
                    {"day": 1, "title": "Arrive Delhi", "alt_m": 216},
                    {"day": 2, "title": "Delhi → Dharchula", "alt_m": 940},
                    {"day": 3, "title": "Dharchula → Gunji", "alt_m": 3200},
                    {"day": 4, "title": "Gunji → Navidhang", "alt_m": 3987},
                    {"day": 5, "title": "Navidhang → Kailash View", "alt_m": 4630},
                    {"day": 6, "title": "Parikrama (if allowed)", "alt_m": 5200},
                    {"day": 7, "title": "Return buffer day", "alt_m": 3200},
                ]
            },
            "ops_tasks": [
                {
                    "id": _new_id("task"),
                    "title": "Medical Clearance",
                    "kind": "MEDICAL_CLEARANCE",
                    "status": "OPEN",
                    "detail": "Mandatory for altitudes above 4,500m.",
                },
                {
                    "id": _new_id("task"),
                    "title": "Permits / Inner Line Permit",
                    "kind": "PERMITS",
                    "status": "OPEN",
                    "detail": "Required for border area travel.",
                },
                {
                    "id": _new_id("task"),
                    "title": "Emergency oxygen / pulse oximeter",
                    "kind": "SAFETY_GEAR",
                    "status": "OPEN",
                    "detail": "Strongly recommended for high altitude.",
                },
            ],
            "warnings": [],
            "explain": [],
        }

        # Compute initial rules (best-effort)
        self._recompute(trip)
        return copy.deepcopy(trip)

    # ---------------------------
    # CRUD-ish
    # ---------------------------
    def create_trip(self) -> Dict[str, Any]:
        """
        Creates and persists a default sample trip.
        NOTE: This method intentionally takes no args.
        """
        trip = self.sample_kailash_trip_json()
        self._trips[trip["id"]] = trip
        return copy.deepcopy(trip)

    def get_trip(self, trip_id: str) -> Optional[Dict[str, Any]]:
        trip = self._trips.get(trip_id)
        return copy.deepcopy(trip) if trip else None

    def upsert_trip(self, trip: Dict[str, Any]) -> Dict[str, Any]:
        """
        Insert/update a trip payload. Must be safe.

        Expectations:
        - trip is dict-like
        - trip["id"] should exist; if missing, we generate one
        """
        if not isinstance(trip, dict):
            trip = {"trip": trip}

        if not trip.get("id"):
            trip["id"] = _new_id("trip")

        # Recompute warnings/state best-effort (never crash)
        try:
            self._recompute(trip)
        except Exception as e:
            # If recompute fails, persist anyway
            warnings = trip.get("warnings") if isinstance(trip.get("warnings"), list) else []
            warnings.append(
                {
                    "code": "RECOMPUTE_FAILED",
                    "title": "Trip rules recompute failed (ignored)",
                    "detail": str(e),
                    "severity": "WARN",
                }
            )
            trip["warnings"] = warnings

        self._trips[str(trip["id"])] = trip
        return copy.deepcopy(trip)

    def list_trips(self) -> list[Dict[str, Any]]:
        """
        Returns all trips as deep-copied payloads.
        This is required by main.py::_pick_latest_trip().
        """
        return [copy.deepcopy(t) for t in self._trips.values()]

    # ---------------------------
    # Ops tasks
    # ---------------------------
    def list_ops_tasks(self, trip_id: str) -> list[Dict[str, Any]]:
        trip = self._trips.get(trip_id)
        if not trip:
            return []
        tasks = trip.get("ops_tasks", [])
        return copy.deepcopy(tasks) if isinstance(tasks, list) else []

    def toggle_task(self, trip_id: str, task_id: str) -> Optional[Dict[str, Any]]:
        """
        Best-effort toggle:
          OPEN -> DONE -> OPEN
        """
        trip = self._trips.get(trip_id)
        if not trip:
            return None

        tasks = trip.get("ops_tasks", [])
        if not isinstance(tasks, list):
            return copy.deepcopy(trip)

        for t in tasks:
            if str(t.get("id")) == str(task_id):
                cur = str(t.get("status") or "OPEN").upper()
                t["status"] = "DONE" if cur != "DONE" else "OPEN"
                break

        # Recompute after mutation
        self._recompute(trip)
        return copy.deepcopy(trip)

    # ---------------------------
    # Rules recompute (best-effort)
    # ---------------------------
    def _recompute(self, trip: Dict[str, Any]) -> None:
        """
        Calls rules engine if present; otherwise minimal fallback.
        Must set:
          - trip["warnings"] : list[ {title, detail, severity, code?} ]
          - trip["state"]    : DRAFT / BLOCKED / READY
          - trip["explain"]  : list[str] one-liners explaining gating/risk
        """
        if evaluate_trip is not None:
            result = evaluate_trip(trip)  # expected to return dict-ish
            # Be forgiving about rules shape
            if isinstance(result, dict):
                trip["warnings"] = result.get("warnings", trip.get("warnings", []))
                trip["state"] = result.get("state", trip.get("state", "DRAFT"))
                trip["explain"] = result.get("explain", trip.get("explain", []))
                trip["risk_band"] = result.get("risk_band", trip.get("risk_band", "MEDIUM_HIGH"))
            return

        # -------- fallback: minimal local rules ----------
        tasks = trip.get("ops_tasks", [])
        if not isinstance(tasks, list):
            tasks = []

        meta = trip.get("meta", {})
        if not isinstance(meta, dict):
            meta = {}

        max_alt = int(meta.get("max_altitude_m") or 0)

        warnings = []
        explain = []

        if max_alt >= 4500:
            med_done = any(
                t.get("kind") == "MEDICAL_CLEARANCE" and str(t.get("status") or "").upper() == "DONE"
                for t in tasks
            )
            if not med_done:
                warnings.append(
                    {
                        "code": "MEDICAL_NOT_VERIFIED",
                        "title": "Medical clearance required but not verified. Trip is gated.",
                        "detail": "Above 4,500m, medical clearance is mandatory.",
                        "severity": "BLOCKING",
                    }
                )
                explain.append("Trip blocked: high altitude requires Medical Clearance task DONE.")

        open_tasks = [t for t in tasks if str(t.get("status") or "OPEN").upper() != "DONE"]
        permits_open = sum(1 for t in open_tasks if t.get("kind") == "PERMITS")
        if permits_open:
            warnings.append(
                {
                    "code": "PERMITS_PENDING",
                    "title": f"{permits_open} permit(s) pending.",
                    "detail": "Permits are required for border crossings; unresolved permits increase schedule risk.",
                    "severity": "WARN",
                }
            )
            explain.append("Permits pending: increases schedule risk.")

        trip["warnings"] = warnings
        trip["explain"] = explain
        trip["state"] = "BLOCKED" if any(w.get("severity") == "BLOCKING" for w in warnings) else "READY"

