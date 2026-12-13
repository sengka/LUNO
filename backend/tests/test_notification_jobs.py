from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.models.enums import NotificationType, TaskStatus
from app.models.notification import Notification
from app.models.notification_delivery_log import NotificationDeliveryLog
from app.models.notification_preference import NotificationPreference
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.task import Task
from app.models.user import User
from app.services.notification_jobs import (
    run_due_date_reminders,
    run_stale_task_reminders,
    run_weekly_summary_emails,
)

TZ = ZoneInfo("Europe/Istanbul")


class Outbox:
    def __init__(self):
        self.sent = []

    def send(self, message):
        self.sent.append(message)


def _setup(db, *, email_enabled=True, weekly_enabled=False):
    now = datetime(2026, 12, 14, 9, tzinfo=TZ)
    user = User(
        full_name="Ayşe Yılmaz",
        email="ayse@example.com",
        hashed_password="x",
        role="EKIP_UYESI",
    )
    db.add(user)
    db.flush()
    project = Project(
        name="LUNO Test",
        description="Test",
        start_date=date(2026, 1, 1),
        end_date=date(2027, 1, 1),
        created_by_id=user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(project)
    db.flush()
    db.add(ProjectMember(project_id=project.id, user_id=user.id, joined_at=now))
    db.add(
        NotificationPreference(
            user_id=user.id,
            in_app_enabled=True,
            email_enabled=email_enabled,
            weekly_summary_enabled=weekly_enabled,
        )
    )
    db.commit()
    return user, project, now


def _task(db, project, user, now, *, due_date=None, status=TaskStatus.TODO, updated_at=None):
    task = Task(
        project_id=project.id,
        title="API işi",
        status=status,
        assignee_id=user.id,
        created_by_id=user.id,
        due_date=due_date,
        created_at=(now - timedelta(days=5)).astimezone(timezone.utc),
        updated_at=(updated_at or now).astimezone(timezone.utc),
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def test_due_reminder_obeys_window_and_is_idempotent(db_session):
    user, project, now = _setup(db_session)
    due = _task(db_session, project, user, now, due_date=now.date() + timedelta(days=2))
    _task(db_session, project, user, now, due_date=now.date() + timedelta(days=3))
    outbox = Outbox()

    assert run_due_date_reminders(db_session, outbox, now) == 1
    assert run_due_date_reminders(db_session, outbox, now) == 0
    assert len(outbox.sent) == 1
    assert "API işi" in outbox.sent[0].text
    assert db_session.query(Notification).filter_by(task_id=due.id, type=NotificationType.DUE_DATE_SOON).count() == 1
    assert db_session.query(NotificationDeliveryLog).filter_by(scope_key=f"task:{due.id}").count() == 1


def test_stale_reminder_only_targets_open_tasks_and_respects_email_preference(db_session):
    user, project, now = _setup(db_session, email_enabled=False)
    stale = _task(
        db_session,
        project,
        user,
        now,
        updated_at=now - timedelta(days=4),
    )
    _task(
        db_session,
        project,
        user,
        now,
        status=TaskStatus.DONE,
        updated_at=now - timedelta(days=10),
    )
    outbox = Outbox()

    assert run_stale_task_reminders(db_session, outbox, now) == 1
    assert outbox.sent == []
    reminder = db_session.query(Notification).filter_by(task_id=stale.id).one()
    assert reminder.type == NotificationType.TASK_STALE
    assert run_stale_task_reminders(db_session, outbox, now) == 0


def test_weekly_summary_is_sent_once_only_to_opted_in_user(db_session):
    user, project, now = _setup(db_session, weekly_enabled=True)
    _task(db_session, project, user, now, status=TaskStatus.DONE)
    _task(db_session, project, user, now, status=TaskStatus.TODO)
    outbox = Outbox()

    assert run_weekly_summary_emails(db_session, outbox, now) == 1
    assert run_weekly_summary_emails(db_session, outbox, now) == 0
    assert len(outbox.sent) == 1
    assert "LUNO Test" in outbox.sent[0].text
    assert "%50" in outbox.sent[0].text
    assert "Yapılacak: 1" in outbox.sent[0].text
    assert db_session.query(NotificationDeliveryLog).filter_by(notification_type="WEEKLY_SUMMARY").count() == 1
