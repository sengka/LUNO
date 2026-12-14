"""Proje iş yükü ve dağılım önerisi (US-025, US-050; FR-073, FR-076; sözleşme 12.4)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_project_member
from app.core.exceptions import ForbiddenException
from app.database import get_db
from app.models.project_member import ProjectMember
from app.models.user import SystemRole, User
from app.schemas.project import UserSummary
from app.schemas.workload import WorkloadMember, WorkloadResponse, WorkloadSuggestion
from app.services.workload import load_project_workload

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
    - suggestions: İş yükü dağılım önerisi (US-050, FR-076). Kapasitesi aşılan üyenin henüz
      başlanmamış (TODO) ve puanı olan görevleri, kapasitesi tanımlı ve görevi alınca aşmayacak
      üyelere önerilir (en çok boş yeri olana). Aşım yoksa veya uygun taşıma yoksa boş liste.
      Öneriler veritabanına yazılmaz; uygulamak için yönetici 6.6 ile atamayı değiştirir.
      Kurallar: app/services/workload.py
    - Proje yoksa 404 PROJECT_NOT_FOUND, üye değilse 403 PROJECT_ACCESS_DENIED,
      yönetici değilse 403 FORBIDDEN.
    """
    user = db.get(User, membership.user_id)
    if user.role != SystemRole.YONETICI.value:
        raise ForbiddenException("Bu işlem için yetkiniz yok.")

    workload = load_project_workload(db, project_id)
    return WorkloadResponse(
        members=[
            WorkloadMember(
                user=_summary(m.user),
                open_points=m.open_points,
                capacity_points=m.capacity_points,
                is_over_capacity=m.is_over_capacity,
            )
            for m in workload.members
        ],
        suggestions=[
            WorkloadSuggestion(
                task_id=s.task.id,
                task_title=s.task.title,
                from_user=_summary(s.from_user),
                to_user=_summary(s.to_user),
            )
            for s in workload.suggestions
        ],
    )


def _summary(user: User) -> UserSummary:
    return UserSummary(id=user.id, full_name=user.full_name, avatar_url=user.avatar_url)
