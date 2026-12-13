"""Hatırlatma ve haftalık özet işleri (US-038, US-048)."""

from collections import Counter
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.enums import OPEN_TASK_STATUSES, NotificationType, TaskStatus
from app.models.notification import Notification
from app.models.notification_delivery_log import NotificationDeliveryLog
from app.models.notification_preference import NotificationPreference
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.task import Task
from app.models.user import User
from app.services.email import (
    send_email_safely,
    task_reminder_email,
    weekly_summary_email,
)
from app.services.notification_delivery import add_in_app_notification
from app.services.notification_preferences import wants_email, wants_in_app

APP_TIMEZONE = ZoneInfo("Europe/Istanbul")
STATUS_LABELS = {
    TaskStatus.ONAY_BEKLIYOR: "Onay bekliyor",
    TaskStatus.REDDEDILDI: "Reddedildi",
    TaskStatus.TODO: "Yapılacak",
    TaskStatus.IN_PROGRESS: "Devam ediyor",
    TaskStatus.REVIEW_TESTING: "İnceleme/Test",
    TaskStatus.DONE: "Tamamlandı",
}


def _local_now(now: datetime | None = None) -> datetime:
    value = now or datetime.now(APP_TIMEZONE)
    if value.tzinfo is None:
        value = value.replace(tzinfo=APP_TIMEZONE)
    return value.astimezone(APP_TIMEZONE)


def _already_delivered(
    db: Session, user_id: int, kind: NotificationType | str, period_key: str, scope_key: str
) -> bool:
    kind_key = kind.value if isinstance(kind, NotificationType) else kind
    return (
        db.query(NotificationDeliveryLog.id)
        .filter_by(
            user_id=user_id,
            notification_type=kind_key,
            period_key=period_key,
            scope_key=scope_key,
        )
        .first()
        is not None
    )


def _record_delivery(
    db: Session, user_id: int, kind: NotificationType | str, period_key: str, scope_key: str
) -> None:
    db.add(
        NotificationDeliveryLog(
            user_id=user_id,
            notification_type=kind.value if isinstance(kind, NotificationType) else kind,
            period_key=period_key,
            scope_key=scope_key,
        )
    )


def _deliver_reminder(
    db: Session,
    task: Task,
    kind: NotificationType,
    period_key: str,
    email_service,
) -> bool:
    if task.assignee_id is None:
        return False
    user = db.get(User, task.assignee_id)
    project = db.get(Project, task.project_id)
    if user is None or project is None:
        return False
    scope_key = f"task:{task.id}"
    if _already_delivered(db, user.id, kind, period_key, scope_key):
        return False

    in_app = wants_in_app(db, user.id)
    email = wants_email(db, user.id)
    if not in_app and not email:
        return False

    if kind == NotificationType.DUE_DATE_SOON:
        message = f"'{task.title}' görevinin teslim tarihi {task.due_date} tarihinde."
        reminder_type = "due"
    else:
        message = f"'{task.title}' görevi 4 gündür güncellenmedi."
        reminder_type = "stale"

    if in_app:
        add_in_app_notification(
            db,
            Notification(
                user_id=user.id,
                type=kind,
                message=message,
                project_id=task.project_id,
                task_id=task.id,
                is_read=False,
            ),
        )

    email_sent = False
    if email:
        email_sent = send_email_safely(
            email_service,
            task_reminder_email(
                user.email,
                user.full_name,
                task.title,
                project.name,
                reminder_type,
                task.due_date.isoformat() if task.due_date else None,
            ),
        )

    if in_app or email_sent:
        _record_delivery(db, user.id, kind, period_key, scope_key)
        db.commit()
        return True
    db.rollback()
    return False


def run_due_date_reminders(db: Session, email_service, now: datetime | None = None) -> int:
    """Teslimi 0–2 gün içinde olan açık görevleri günde en fazla bir kez hatırlatır."""
    local_now = _local_now(now)
    today = local_now.date()
    period_key = today.isoformat()
    tasks = (
        db.query(Task)
        .filter(
            Task.status.in_(OPEN_TASK_STATUSES),
            Task.assignee_id.isnot(None),
            Task.due_date >= today,
            Task.due_date <= today + timedelta(days=2),
        )
        .order_by(Task.id)
        .all()
    )
    return sum(
        _deliver_reminder(db, task, NotificationType.DUE_DATE_SOON, period_key, email_service)
        for task in tasks
    )


def run_stale_task_reminders(db: Session, email_service, now: datetime | None = None) -> int:
    """Dört gündür güncellenmeyen açık görevleri günde en fazla bir kez hatırlatır."""
    local_now = _local_now(now)
    today = local_now.date()
    cutoff = local_now - timedelta(days=4)
    tasks = (
        db.query(Task)
        .filter(Task.status.in_(OPEN_TASK_STATUSES), Task.assignee_id.isnot(None))
        .order_by(Task.id)
        .all()
    )
    stale = []
    for task in tasks:
        updated_at = task.updated_at
        if updated_at.tzinfo is None:
            # SQL Server / SQLite drivers may return UTC timestamps without tzinfo;
            # all application timestamps are written in UTC.
            updated_at = updated_at.replace(tzinfo=timezone.utc)
        if updated_at.astimezone(APP_TIMEZONE) <= cutoff:
            stale.append(task)
    return sum(
        _deliver_reminder(db, task, NotificationType.TASK_STALE, today.isoformat(), email_service)
        for task in stale
    )


def run_weekly_summary_emails(db: Session, email_service, now: datetime | None = None) -> int:
    """Pazartesi 09.00'da tercih açmış üyeye geçen haftanın proje durumunu gönderir."""
    local_now = _local_now(now)
    week_end = local_now.date() - timedelta(days=1)
    week_start = week_end - timedelta(days=6)
    period_key = f"{week_start.isocalendar().year}-W{week_start.isocalendar().week:02d}"
    preferences = (
        db.query(NotificationPreference)
        .filter(NotificationPreference.weekly_summary_enabled.is_(True))
        .order_by(NotificationPreference.user_id)
        .all()
    )
    sent_count = 0
    for preference in preferences:
        user = db.get(User, preference.user_id)
        if user is None or _already_delivered(
            db, user.id, "WEEKLY_SUMMARY", period_key, "weekly-summary"
        ):
            continue
        memberships = (
            db.query(ProjectMember, Project)
            .join(Project, Project.id == ProjectMember.project_id)
            .filter(ProjectMember.user_id == user.id)
            .order_by(Project.id)
            .all()
        )
        if not memberships:
            continue

        projects = []
        for _, project in memberships:
            tasks = db.query(Task).filter(Task.project_id == project.id).all()
            counts = Counter(TaskStatus(task.status) for task in tasks)
            total = len(tasks)
            done = counts[TaskStatus.DONE]
            projects.append(
                {
                    "name": project.name,
                    "total": total,
                    "done": done,
                    "progress": round(done * 100 / total) if total else 0,
                    "statuses": {
                        label: counts[status]
                        for status, label in STATUS_LABELS.items()
                        if counts[status]
                    },
                }
            )

        message = weekly_summary_email(
            user.email,
            user.full_name,
            week_start.isoformat(),
            week_end.isoformat(),
            projects,
        )
        if send_email_safely(email_service, message):
            _record_delivery(
                db, user.id, "WEEKLY_SUMMARY", period_key, "weekly-summary"
            )
            db.commit()
            sent_count += 1
    return sent_count
