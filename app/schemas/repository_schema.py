from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


# ── Response Schemas ─────────────────────────────────────────────


class RepositoryResponse(BaseModel):
    """Serialized repository returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner: str
    repo_name: str
    repo_url: str
    integration_type: str
    connected_by_user_id: str | None = None
    installation_id: int | None = None
    is_private: bool
    last_polled_at: datetime | None = None
    webhook_id: int | None = None
    created_at: datetime


class RepositoryListResponse(BaseModel):
    """Paginated list of repositories."""

    items: list[RepositoryResponse]
    total: int
