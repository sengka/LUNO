"""Görev oluşturma kuralları (sözleşme 6.2 ve 6.10).

`POST /projects/{project_id}/tasks` (6.2, #149) ve `POST /tasks/{task_id}/subtasks`
(6.10, #167) aynı alanları ve kuralları kullandığı için ikisi de `create_task`
fonksiyonunu çağırır. Kurallar tek yerde durur, iki uç nokta farklı davranmaz.
"""

from datetime import datetime, timezone

from sqlalchemy import case
from sqlalchemy.orm import Session

from app.core.exceptions import (
    AssigneeNotMemberException,
    CustomAPIException,
    InvalidDateRangeException,
    NestedSubtaskNotAllowedException,
)
from app.models.enums import NotificationType, Priority, ProjectRole, TaskStatus
from app.models.label import Label
from app.models.notification import Notification
from app.models.project_member import ProjectMember
from app.models.task import Task
from app.models.user import User
from app.schemas.task import TaskCreateRequest
from app.services.capacity import ensure_assignment_capacity
from app.services.ordering import next_position
from app.services.sprints import validate_sprint_for_project
from app.services.notification_delivery import add_in_app_notification


# Alt görev listesi yüksek öncelikten düşüğe sıralanır (US-046, FR-039). Önceliği olmayan
# görev en sona düşer; metin olarak saklanan öncelik bu sıralama için sayıya çevrilir.
PRIORITY_RANKS = {Priority.YUKSEK: 3, Priority.ORTA: 2, Priority.DUSUK: 1}


def priority_rank():
    """Öncelik alanını sıralanabilir sayıya çeviren SQL ifadesi (YUKSEK 3 … yok 0)."""
    return case(
        *[(Task.priority == priority, rank) for priority, rank in PRIORITY_RANKS.items()],
        else_=0,
    )


def _is_member(db: Session, project_id: int, user_id: int) -> bool:
    return (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
        .first()
        is not None
    )


def create_task(
    db: Session,
    project_id: int,
    data: TaskCreateRequest,
    current_user: User,
    parent: Task | None = None,
) -> Task:
    """Görev veya alt görev oluşturur ve kaydeder.

    Çağıran uç nokta, kullanıcının projenin üyesi olduğunu önceden doğrulamalıdır
    (proje yoksa 404 PROJECT_NOT_FOUND / TASK_NOT_FOUND, üye değilse 403 PROJECT_ACCESS_DENIED).

    Kurallar:
    - Alt görevin alt görevi olamaz: 400 NESTED_SUBTASK_NOT_ALLOWED (6.10).
    - Teslim tarihi başlangıçtan önce olamaz: 400 INVALID_DATE_RANGE (FR-025).
    - Proje yöneticisi oluşturursa durum TODO; ekip üyesi oluşturursa ONAY_BEKLIYOR ve
      assignee_id yok sayılır (FR-026).
    - Atanan kişi projenin üyesi olmalı: 400 ASSIGNEE_NOT_MEMBER.
    - Etiketler aynı projeye ait olmalı: 422 VALIDATION_ERROR (FR-037).
    - Sprint aynı projenin sprinti olmalı: 422 VALIDATION_ERROR (`sprint_id`).
    - Atanan kişinin kapasitesi tanımlıysa ve aşılacaksa (confirm_over_capacity false):
      409 CAPACITY_EXCEEDED, görev oluşturulmaz (6.2, 6.6, FR-073). Kapasitesi tanımsızsa
      kontrol yapılmaz (FR-074).
    - Ekip üyesi önerisinde projenin yöneticilerine TASK_PENDING_APPROVAL bildirimi (FR-026).
    """
    if parent is not None and parent.parent_id is not None:
        raise NestedSubtaskNotAllowedException()

    if data.start_date and data.due_date and data.due_date < data.start_date:
        raise InvalidDateRangeException("Teslim tarihi başlangıç tarihinden önce olamaz.")

    # Proje rolü belirler (#388): projenin yöneticisi doğrudan TODO görev açar.
    creator_member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == current_user.id)
        .first()
    )
    is_admin = (
        creator_member is not None
        and creator_member.project_role == ProjectRole.YONETICI.value
    )
    assignee_id = data.assignee_id if is_admin else None
    if assignee_id is not None and not _is_member(db, project_id, assignee_id):
        raise AssigneeNotMemberException()

    labels: list[Label] = []
    if data.label_ids:
        wanted = set(data.label_ids)
        labels = db.query(Label).filter(Label.project_id == project_id, Label.id.in_(wanted)).all()
        if len(labels) != len(wanted):
            raise CustomAPIException(
                status_code=422,
                code="VALIDATION_ERROR",
                message="Lütfen hatalı alanları düzeltin.",
                fields={"label_ids": "Etiket bulunamadı veya bu projeye ait değil."},
            )

    validate_sprint_for_project(db, project_id, data.sprint_id)

    # Kapasite kontrolü (6.2 → 6.6). Yeni görev henüz kimsede açık değil.
    ensure_assignment_capacity(
        db, project_id, assignee_id, data.confirm_over_capacity, task_points=data.story_points or 0
    )

    now = datetime.now(timezone.utc)
    task_status = TaskStatus.TODO if is_admin else TaskStatus.ONAY_BEKLIYOR
    task = Task(
        project_id=project_id,
        parent_id=parent.id if parent is not None else None,
        title=data.title,
        description=data.description,
        status=task_status,
        priority=data.priority,
        story_points=data.story_points,
        start_date=data.start_date,
        due_date=data.due_date,
        assignee_id=assignee_id,
        created_by_id=current_user.id,
        sprint_id=data.sprint_id,
        # Yeni görev, durumuna göre Kanban sütununun sonuna eklenir (#188).
        position=next_position(
            db, project_id, task_status, parent.id if parent is not None else None
        ),
        created_at=now,
        updated_at=now,
    )
    task.labels = labels
    db.add(task)
    db.flush()

    if is_admin and assignee_id is not None and assignee_id != current_user.id:
        add_in_app_notification(
            db,
            Notification(
                user_id=assignee_id,
                type=NotificationType.TASK_ASSIGNED,
                message=f"{current_user.full_name} size '{task.title}' görevini atadı.",
                project_id=project_id,
                task_id=task.id,
                is_read=False,
                created_at=now,
            )
        )
    elif not is_admin:
        managers = (
            db.query(User)
            .join(ProjectMember, ProjectMember.user_id == User.id)
            .filter(
                ProjectMember.project_id == project_id,
                ProjectMember.project_role == ProjectRole.YONETICI.value,
            )
            .all()
        )
        for manager in managers:
            add_in_app_notification(
                db,
                Notification(
                    user_id=manager.id,
                    type=NotificationType.TASK_PENDING_APPROVAL,
                    message=f"{current_user.full_name} '{task.title}' görevini onayınıza sundu.",
                    project_id=project_id,
                    task_id=task.id,
                    is_read=False,
                    created_at=now,
                )
            )

    db.commit()
    db.refresh(task)
    return task
