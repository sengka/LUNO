"""Proje iş yükü (US-025, FR-073; sözleşme 12.4)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_project_member
from app.core.exceptions import ForbiddenException
from app.database import get_db
from app.models.enums import OPEN_TASK_STATUSES
from app.models.project_member import ProjectMember
from app.models.task import Task
from app.models.user import SystemRole, User
from app.schemas.project import UserSummary
from app.schemas.workload import WorkloadMember, WorkloadResponse

router = APIRouter(tags=["İş yükü"])


@router.get(
    "/projects/{project_id}/workload",
    response_model=WorkloadResponse,
    status_code=status.HTTP_200_OK,
    summary="Proje iş yükü (US-025 / 12.4)",
)
def get_project_workload(
    project_id: int,
    membership: ProjectMember = Depends(get_project_member),
    db: Session = Depends(get_db),
):
    """
    Projedeki her üyenin açık görev puanı ve kapasitesi (US-025, FR-073).
    Erişim: Yönetici (YONETICI rolünde ve projenin üyesi, sözleşme 1.2).

    - open_points: Üyeye atanmış açık görevlerin (TODO, IN_PROGRESS, REVIEW_TESTING) efor puanı
      toplamı; puansız görev 0 sayılır. Atamadaki kapasite kontrolüyle (6.6) aynı hesap.
    - capacity_points: Üyenin kapasitesi; tanımsızsa null (FR-074).
    - is_over_capacity: open_points kapasiteyi aşıyorsa true. Tam eşitse false.
      Kapasite tanımsızsa her zaman false.
    - suggestions: Dağılım önerileri US-050 (Sprint 9) ile gelecek; şimdilik boş liste.
    - Proje yoksa 404 PROJECT_NOT_FOUND, üye değilse 403 PROJECT_ACCESS_DENIED,
      yönetici değilse 403 FORBIDDEN.
    """
    user = db.get(User, membership.user_id)
    if user.role != SystemRole.YONETICI.value:
        raise ForbiddenException("Bu işlem için yetkiniz yok.")

    points = dict(
        db.query(Task.assignee_id, func.coalesce(func.sum(func.coalesce(Task.story_points, 0)), 0))
        .filter(
            Task.project_id == project_id,
            Task.assignee_id.isnot(None),
            Task.status.in_(OPEN_TASK_STATUSES),
        )
        .group_by(Task.assignee_id)
        .all()
    )

    rows = (
        db.query(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .filter(ProjectMember.project_id == project_id)
        .order_by(User.full_name.asc(), User.id.asc())
        .all()
    )
    members = []
    for member, member_user in rows:
        open_points = int(points.get(member_user.id, 0))
        capacity = member.capacity_points
        members.append(
            WorkloadMember(
                user=UserSummary(
                    id=member_user.id, full_name=member_user.full_name, avatar_url=member_user.avatar_url
                ),
                open_points=open_points,
                capacity_points=capacity,
                is_over_capacity=capacity is not None and open_points > capacity,
            )
        )
    return WorkloadResponse(members=members, suggestions=[])
