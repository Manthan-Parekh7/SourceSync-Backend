from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.repository_schema import RepositoryResponse


class GitHubInstallUrlResponse(BaseModel):
    install_url: str


class GitHubInstallationCallbackResponse(BaseModel):
    installation_id: int
    account_login: str
    status: str = "connected"


class GitHubInstallationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: str
    installation_id: int
    account_login: str
    created_at: datetime


class GitHubInstallationRepoResponse(BaseModel):
    id: int
    full_name: str
    private: bool
    html_url: str


class GitHubInstallationRepoListResponse(BaseModel):
    items: list[GitHubInstallationRepoResponse]


class GitHubConnectPrivateRepoRequest(BaseModel):
    installation_id: int = Field(..., gt=0)
    owner: str
    repo_name: str


class GitHubConnectPrivateRepoResponse(BaseModel):
    repository: RepositoryResponse
