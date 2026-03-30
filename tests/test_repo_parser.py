"""Tests for the repo URL parser utility."""
from __future__ import annotations

import pytest

from app.utils.repo_parser import ParsedRepo, parse_github_url


class TestParseGitHubUrl:
    """Verify URL parsing for various GitHub URL formats."""

    def test_standard_url(self) -> None:
        result = parse_github_url("https://github.com/octocat/Hello-World")
        assert result == ParsedRepo(owner="octocat", repo_name="Hello-World")

    def test_url_with_trailing_slash(self) -> None:
        result = parse_github_url("https://github.com/octocat/Hello-World/")
        assert result == ParsedRepo(owner="octocat", repo_name="Hello-World")

    def test_url_with_git_suffix(self) -> None:
        result = parse_github_url("https://github.com/octocat/Hello-World.git")
        assert result == ParsedRepo(owner="octocat", repo_name="Hello-World")

    def test_http_url(self) -> None:
        result = parse_github_url("http://github.com/owner/repo")
        assert result == ParsedRepo(owner="owner", repo_name="repo")

    def test_invalid_url_returns_none(self) -> None:
        assert parse_github_url("https://gitlab.com/owner/repo") is None

    def test_empty_string_returns_none(self) -> None:
        assert parse_github_url("") is None

    def test_missing_repo_returns_none(self) -> None:
        assert parse_github_url("https://github.com/owner") is None
