from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.logging import get_logger

logger = get_logger(__name__)

# Matches: https://github.com/{owner}/{repo} with optional trailing slash / .git
_GITHUB_URL_RE = re.compile(
    r"^https?://github\.com/(?P<owner>[a-zA-Z0-9\-_.]+)/(?P<repo>[a-zA-Z0-9\-_.]+?)(?:\.git)?/?$"
)


@dataclass(frozen=True, slots=True)
class ParsedRepo:
    """Parsed owner/repo from a GitHub URL."""

    owner: str
    repo_name: str


def parse_github_url(url: str) -> ParsedRepo | None:
    """Extract *owner* and *repo_name* from a GitHub URL.

    Returns ``None`` when the URL does not match the expected pattern.
    """
    match = _GITHUB_URL_RE.match(url.strip())
    if not match:
        logger.warning("invalid_github_url", url=url)
        return None

    return ParsedRepo(
        owner=match.group("owner"),
        repo_name=match.group("repo"),
    )
