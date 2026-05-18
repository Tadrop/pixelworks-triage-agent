"""APScheduler wiring."""

from __future__ import annotations

from src.scheduler import build_scheduler


def test_build_scheduler_registers_gmail_poll():
    called = []

    def fake_poll() -> None:
        called.append(1)

    sched = build_scheduler(fake_poll)
    try:
        job = sched.get_job("gmail-poll")
        assert job is not None
        assert job.id == "gmail-poll"
    finally:
        sched.shutdown(wait=False) if sched.running else None
