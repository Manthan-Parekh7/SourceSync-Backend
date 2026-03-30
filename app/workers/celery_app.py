from __future__ import annotations

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "sourcesync",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.workers.event_worker",
        # polling_worker kept for manual invocation but not scheduled —
        # GitHub App webhooks cover all repos (public + private).
        "app.workers.polling_worker",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_queue="sourcesync_events",
    task_routes={
        "app.workers.event_worker.process_github_event": {
            "queue": "sourcesync_events",
        },
        "app.workers.polling_worker.poll_public_repos": {
            "queue": "sourcesync_polling",
        },
    },
    # NOTE: No beat_schedule here.
    # Previously polled public repos every 60s.
    # GitHub App webhooks now deliver events for all repos (public & private)
    # in real-time — polling is redundant and disabled.
    beat_schedule={},
)

# Import task modules explicitly so worker always registers task names.
# Avoids "Received unregistered task" when tasks live outside tasks.py.
import app.workers.event_worker  # noqa: F401
import app.workers.polling_worker  # noqa: F401
