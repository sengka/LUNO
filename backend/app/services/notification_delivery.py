"""Paylaşılan kurallar: uygulama içi bildirim tercihleri ve atama e-postası."""

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.models.project import Project
from app.models.task import Task
from app.models.user import User
from app.services.email import send_email_safely, task_assigned_email, task_comment_email
from app.services.notification_preferences import wants_email, wants_in_app


def add_in_app_notification(db: Session, notification: Notification) -> bool:
    """Kullanıcı uygulama içi bildirimleri kapattıysa kayıt oluşturmaz."""
    if not wants_in_app(db, notification.user_id):
        return False
    db.add(notification)
    return True


def queue_task_assignment_email(
    background_tasks: BackgroundTasks,
    db: Session,
    task: Task,
    assigner: User,
    email_service,
) -> bool:
    """E-posta tercihi açıksa atanan kişiye güvenli, yanıtı engellemeyen e-posta kuyruğa alır."""
    if task.assignee_id is None or task.assignee_id == assigner.id:
        return False
    if not wants_email(db, task.assignee_id):
        return False

    assignee = db.get(User, task.assignee_id)
    project = db.get(Project, task.project_id)
    if assignee is None or project is None:
        return False

    message = task_assigned_email(
        assignee.email,
        assignee.full_name,
        assigner.full_name,
        task.title,
        project.name,
    )
    background_tasks.add_task(send_email_safely, email_service, message)
    return True


def queue_task_comment_emails(
    background_tasks: BackgroundTasks,
    db: Session,
    task: Task,
    author: User,
    recipient_ids: set[int],
    comment_body: str,
    email_service,
) -> int:
    """Yorum bildirimini yalnızca e-posta tercihleri açık alıcılara kuyruğa alır."""
    project = db.get(Project, task.project_id)
    if project is None:
        return 0

    queued = 0
    for recipient_id in sorted(recipient_ids - {author.id}):
        if not wants_email(db, recipient_id):
            continue
        recipient = db.get(User, recipient_id)
        if recipient is None:
            continue
        message = task_comment_email(
            recipient.email,
            recipient.full_name,
            author.full_name,
            task.title,
            project.name,
            comment_body,
        )
        background_tasks.add_task(send_email_safely, email_service, message)
        queued += 1
    return queued
