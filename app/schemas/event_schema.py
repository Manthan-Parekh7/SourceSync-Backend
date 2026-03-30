from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ── Response Schemas ─────────────────────────────────────────────


class EventResponse(BaseModel):
    """Serialized repository event returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repository_id: uuid.UUID
    event_type: str
    actor: str
    title: str
    payload_json: dict[str, Any]
    created_at: datetime


class EventListResponse(BaseModel):
    """Paginated list of events."""

    items: list[EventResponse]
    total: int


# ── Internal DTOs ────────────────────────────────────────────────


class ProcessedEvent(BaseModel):
    """Data transfer object produced by event processors."""

    event_type: str
    actor: str
    title: str
    payload_json: dict[str, Any] = Field(default_factory=dict)
