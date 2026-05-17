"""APScheduler wiring for periodic intake polling.

The emergency fast path is a separate daemon thread (see
``src.emergency.alerter``) — this scheduler only handles batch intakes like
Gmail polling. Slack and webhook events are pushed in via the FastAPI app and
do not need a scheduler entry.
"""

from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler

from src.config import settings

logger = logging.getLogger(__name__)


def build_scheduler(gmail_poll_fn) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        gmail_poll_fn,
        trigger="interval",
        seconds=settings().gmail_poll_seconds,
        id="gmail-poll",
        max_instances=1,
        coalesce=True,
    )
    logger.info("scheduler.build gmail_poll_seconds=%d", settings().gmail_poll_seconds)
    return scheduler
