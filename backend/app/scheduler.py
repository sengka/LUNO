"""APScheduler setup for periodic backend jobs.

The heartbeat is a small operational probe that confirms the scheduler is alive.
Feature jobs (for example, due-date reminders) can be registered here later.
"""

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

logger = logging.getLogger(__name__)


async def scheduler_heartbeat() -> None:
    """Log a periodic heartbeat so Render logs can confirm job execution."""
    logger.info("Zamanlanmış iş altyapısı çalışıyor.", extra={"job": "scheduler_heartbeat"})


def create_scheduler(interval_seconds: int) -> AsyncIOScheduler:
    """Build the application's scheduler with one repeatable probe job."""
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(
        scheduler_heartbeat,
        trigger="interval",
        seconds=interval_seconds,
        id="scheduler_heartbeat",
        name="Scheduler heartbeat",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=30,
    )
    return scheduler
