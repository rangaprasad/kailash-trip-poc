from __future__ import annotations

from typing import Any, Dict, List, Optional
from enum import Enum

from pydantic import BaseModel, Field


# -------------------------
# Core enums
# -------------------------

class TripStatus(str, Enum):
    DRAFT = "DRAFT"
    BLOCKED = "BLOCKED"
    READY = "READY"


class TaskStatus(str, Enum):
    OPEN = "OPEN"
    DONE = "DONE"


# -------------------------
# Incoming payload
# -------------------------

class TripCreatePayload(BaseModel):
    title: str
    start_date: str
    end_date: str
    locations: List[str]

    constraints: Dict[str, Any] = Field(
        default_factory=dict,
        description="Medical, altitude, permit, and regulatory constraints",
    )

    preferences: Dict[str, Any] = Field(
        default_factory=dict,
        description="User preferences (comfort, pace, budget, etc.)",
    )


class TripCreateRequest(BaseModel):
    payload: TripCreatePayload


class TripCreateResponse(BaseModel):
    trip_id: str


# -------------------------
# Warnings & causal reasoning
# -------------------------

class WarningItem(BaseModel):
    code: str
    message: str
    severity: str
    gating: bool = False
    causal_explanation: Optional[str] = None


# -------------------------
# Ops tasks
# -------------------------

class OpsTask(BaseModel):
    task_id: str
    key: str
    label: str
    status: TaskStatus


class OpsTaskListResponse(BaseModel):
    tasks: List[OpsTask]


# -------------------------
# Trip view (what UI consumes)
# -------------------------

class TripViewResponse(BaseModel):
    trip_id: str
    title: str
    status: TripStatus

    itinerary: Dict[str, Any]

    warnings: List[WarningItem]
    causal_explanation: Optional[str]

    ops_tasks: List[OpsTask]

