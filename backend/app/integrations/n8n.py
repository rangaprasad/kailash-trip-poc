# backend/app/integrations/n8n.py
from __future__ import annotations

import os
import time
from typing import Any, Dict, Optional

import requests


def _n8n_webhook_url() -> Optional[str]:
    """
    Flexible configuration:
      - N8N_WEBHOOK_URL (single catch-all webhook)
      - N8N_WEBHOOK_BASE + N8N_WEBHOOK_PATH (optional path appended to base)

    Examples:
      N8N_WEBHOOK_URL="https://n8n.example/webhook/trip-events"

      or

      N8N_WEBHOOK_BASE="https://n8n.example"
      N8N_WEBHOOK_PATH="/webhook/trip-events"
    """
    direct = os.getenv("N8N_WEBHOOK_URL")
    if direct and direct.strip():
        return direct.strip()

    base = os.getenv("N8N_WEBHOOK_BASE")
    if not base or not base.strip():
        return None

    path = os.getenv("N8N_WEBHOOK_PATH", "").strip()
    if not path:
        # If only base is given, assume it's already the full webhook URL.
        return base.strip()

    if not path.startswith("/"):
        path = "/" + path

    return base.strip().rstrip("/") + path


def emit_event(event_type: str, *, trip_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Best-effort webhook emission. Must NEVER raise.

    Returns a dict:
      { ok: bool, status_code?: int, error?: str, sent: {...} }
    """
    url = _n8n_webhook_url()
    if not url:
        return {"ok": True, "skipped": True, "reason": "N8N webhook not configured", "sent": None}

    timeout_s = float(os.getenv("N8N_TIMEOUT_S", "2.5") or "2.5")

    envelope = {
        "event_type": event_type,
        "trip_id": trip_id,
        "ts_ms": int(time.time() * 1000),
        "payload": payload,
    }

    headers = {"Content-Type": "application/json"}

    try:
        resp = requests.post(url, json=envelope, headers=headers, timeout=timeout_s)
        if 200 <= resp.status_code < 300:
            return {"ok": True, "status_code": resp.status_code, "sent": envelope}

        # Non-2xx should not crash the app
        body = ""
        try:
            body = resp.text[:400]
        except Exception:
            body = "<unreadable response body>"

        return {
            "ok": False,
            "status_code": resp.status_code,
            "error": f"n8n webhook non-2xx: {body}",
            "sent": envelope,
        }
    except Exception as e:
        return {"ok": False, "error": repr(e), "sent": envelope}

