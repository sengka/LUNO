"""APScheduler setup for periodic backend jobs."""

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.database import SessionLocal
from app.services.email import get_email_service
from app.services.notification_jobs import (
    APP_TIMEZONE,
    run_due_date_reminders,
    run_stale_task_reminders,
    run_weekly_summary_emails,
)

logger = logging.getLogger(__name__)


async def scheduler_heartbeat() -> None:
    """Log a periodic heartbeat so Render logs can confirm job execution."""
    logger.info("Zamanlanmış iş altyapısı çalışıyor.", extra={"job": "scheduler_heartbeat"})


def run_daily_notification_jobs() -> None:
    """Teslim ve uzun süredir güncellenmeyen görevleri hatırlat."""
    try:
        with SessionLocal() as db:
            service = get_email_service()
            due_count = run_due_date_reminders(db, service)
            stale_count = run_stale_task_reminders(db, service)
            logger.info(
                "Günlük görev hatırlatmaları tamamlandı.",
                extra={"job": "daily_task_reminders", "due_count": due_count, "stale_count": stale_count},
            )
    except Exception:
        logger.exception("Günlük görev hatırlatmaları çalıştırılamadı.")


def run_weekly_notification_job() -> None:
    """Haftalık proje özeti tercihlerini açan kullanıcılara e-posta gönder."""
    try:
        with SessionLocal() as db:
            count = run_weekly_summary_emails(db, get_email_service())
            logger.info(
                "Haftalık proje özetleri tamamlandı.",
                extra={"job": "weekly_summary_emails", "recipient_count": count},
            )
    except Exception:
        logger.exception("Haftalık proje özetleri çalıştırılamadı.")


def create_scheduler(interval_seconds: int) -> AsyncIOScheduler:
    """Build scheduler heartbeat and daily/weekly notification jobs."""
    scheduler = AsyncIOScheduler(timezone=APP_TIMEZONE)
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
    scheduler.add_job(
        run_daily_notification_jobs,
        trigger=CronTrigger(hour=9, minute=0, timezone=APP_TIMEZONE),
        id="daily_task_reminders",
        name="Daily task reminders",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
    )
    scheduler.add_job(
        run_weekly_notification_job,
        trigger=CronTrigger(day_of_week="mon", hour=9, minute=0, timezone=APP_TIMEZONE),
        id="weekly_summary_emails",
        name="Weekly project summary emails",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
    )
    return scheduler
