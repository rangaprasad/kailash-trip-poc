# backend/app/rules.py
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple


def _safe_list(v: Any) -> List[Any]:
    return v if isinstance(v, list) else []


def _safe_dict(v: Any) -> Dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _parse_iso_dt(s: Any) -> Optional[datetime]:
    if not s or not isinstance(s, str):
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def validate_trip(trip: Dict[str, Any], strict: bool = False) -> Tuple[bool, List[str]]:
    issues: List[str] = []
    if not isinstance(trip, dict):
        return (False, ["trip payload is not a dict"])

    title = trip.get("title")
    if title is not None and not isinstance(title, str):
        issues.append("title must be a string if provided")

    tasks = trip.get("ops_tasks")
    if tasks is not None and not isinstance(tasks, list):
        issues.append("ops_tasks must be a list if provided")

    meta = trip.get("meta")
    if meta is not None and not isinstance(meta, dict):
        issues.append("meta must be a dict if provided")

    if strict and issues:
        return (False, issues)
    return (True, issues)


def _warn(code: str, title: str, detail: str, severity: str) -> Dict[str, Any]:
    return {"code": code, "title": title, "detail": detail, "severity": severity}


def _dedupe_warnings(warnings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    out: List[Dict[str, Any]] = []
    for w in warnings:
        if not isinstance(w, dict):
            continue
        key = (str(w.get("code") or ""), str(w.get("title") or ""), str(w.get("detail") or ""), str(w.get("severity") or ""))
        if key in seen:
            continue
        seen.add(key)
        out.append(w)
    return out


def evaluate_trip(trip: Dict[str, Any]) -> Dict[str, Any]:
    """
    Best-effort rules evaluation (MUST NEVER raise).
    Returns dict with:
      warnings, explain, state, risk_band
    """
    try:
        t: Dict[str, Any] = dict(trip) if isinstance(trip, dict) else {"trip": trip}

        ok, issues = validate_trip(t, strict=False)

        meta = _safe_dict(t.get("meta"))
        tasks = _safe_list(t.get("ops_tasks"))

        try:
            max_alt = int(meta.get("max_altitude_m") or 0)
        except Exception:
            max_alt = 0

        warnings_out: List[Dict[str, Any]] = []
        explain: List[str] = []

        # Validation notes (non-blocking)
        if not ok:
            for msg in issues:
                warnings_out.append(_warn("VALIDATION", "Validation note", msg, "INFO"))
            explain.append("Validation issues found (non-blocking in PoC).")

        # Rule 1: High altitude requires medical clearance done
        if max_alt >= 4500:
            med_done = any(
                isinstance(x, dict)
                and x.get("kind") == "MEDICAL_CLEARANCE"
                and str(x.get("status") or "").upper() == "DONE"
                for x in tasks
            )
            if not med_done:
                warnings_out.append(
                    _warn(
                        "MEDICAL_NOT_VERIFIED",
                        "Medical clearance required but not verified.",
                        "Above 4,500m, medical clearance is mandatory.",
                        "BLOCKING",
                    )
                )
                explain.append("Blocked: max altitude >= 4500m and Medical Clearance task is not DONE.")

        # Rule 2: Permits pending => warn
        permits_open = 0
        for x in tasks:
            if not isinstance(x, dict):
                continue
            if x.get("kind") == "PERMITS" and str(x.get("status") or "OPEN").upper() != "DONE":
                permits_open += 1
        if permits_open:
            warnings_out.append(_warn("PERMITS_PENDING", "Permits pending", f"{permits_open} permit task(s) still open.", "WARN"))
            explain.append("Permits pending: increases schedule risk.")

        # Rule 3: created_at format looks invalid => info note
        created_at = t.get("created_at")
        if created_at and _parse_iso_dt(created_at) is None:
            warnings_out.append(_warn("CREATED_AT_INVALID", "created_at timestamp format looks invalid", str(created_at), "INFO"))

        warnings_out = _dedupe_warnings(warnings_out)

        state = "BLOCKED" if any(w.get("severity") == "BLOCKING" for w in warnings_out) else "READY"

        # crude risk band heuristic (PoC)
        risk_band = "LOW"
        if max_alt >= 4500:
            risk_band = "MEDIUM_HIGH"
        if state == "BLOCKED":
            risk_band = "HIGH"

        return {"warnings": warnings_out, "explain": explain, "state": state, "risk_band": risk_band}

    except Exception as e:
        # Absolute last line of defense: never raise
        return {
            "warnings": [_warn("RULES_CRASH", "rules.evaluate_trip crashed (ignored)", repr(e), "WARN")],
            "explain": ["Rules engine crashed; using fallback warning."],
            "state": "DRAFT",
            "risk_band": "MEDIUM_HIGH",
        }

