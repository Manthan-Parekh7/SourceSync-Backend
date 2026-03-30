"""Tests for event processor functions."""
from __future__ import annotations

from app.processors.push_processor import process_push_event
from app.processors.pull_request_processor import process_pull_request_event
from app.processors.issue_processor import process_issue_event


class TestPushProcessor:

    def test_basic_push(self) -> None:
        payload = {
            "ref": "refs/heads/main",
            "pusher": {"name": "octocat"},
            "commits": [
                {"id": "abc12345", "message": "fix stuff", "author": {"name": "octocat"}},
                {"id": "def67890", "message": "more fixes", "author": {"name": "octocat"}},
            ],
            "compare": "https://github.com/o/r/compare/a...b",
            "repository": {"full_name": "octocat/Hello-World"},
        }
        event = process_push_event(payload)
        assert event.event_type == "push"
        assert event.actor == "octocat"
        assert "2 commit(s)" in event.title
        assert event.payload_json["branch"] == "main"
        assert event.payload_json["commit_count"] == 2


class TestPullRequestProcessor:

    def test_pr_opened(self) -> None:
        payload = {
            "action": "opened",
            "pull_request": {
                "user": {"login": "dev"},
                "title": "Add feature X",
                "number": 42,
                "state": "open",
                "merged": False,
                "head": {"ref": "feature-x"},
                "base": {"ref": "main"},
                "html_url": "https://github.com/o/r/pull/42",
            },
        }
        event = process_pull_request_event(payload)
        assert event.event_type == "pull_request"
        assert event.actor == "dev"
        assert "#42" in event.title
        assert event.payload_json["action"] == "opened"


class TestIssueProcessor:

    def test_issue_opened(self) -> None:
        payload = {
            "action": "opened",
            "issue": {
                "user": {"login": "reporter"},
                "title": "Bug report",
                "number": 7,
                "state": "open",
                "labels": [{"name": "bug"}],
                "html_url": "https://github.com/o/r/issues/7",
            },
        }
        event = process_issue_event(payload)
        assert event.event_type == "issues"
        assert event.actor == "reporter"
        assert "#7" in event.title
        assert "bug" in event.payload_json["labels"]
