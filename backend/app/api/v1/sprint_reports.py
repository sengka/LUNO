"""Sprint raporu (sözleşme 11.4 – 11.5).

- 11.4: "Rapor bilgileri" penceresinin hazır değerleri.
- 11.5: Raporu Word (.docx) olarak üretir. Tablolar ve sayılar koddan, yorum metinleri yapay
  zekâdan gelir. Model yanıt vermezse rapor yine üretilir ve `X-Report-AI: false` döner.

Erişim: Yalnızca projenin yöneticisi (#388). İstek bilgileri veritabanına yazılmaz.
Rapor isteği dakikalık yapay zekâ sınırından (13.1) düşer; yetki ve doğrulama hatası alan
istekler sayılmaz.
"""

import logging
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_membership, is_project_admin
from app.core.exceptions import (
    CustomAPIException,
    ForbiddenException,
    LLMUnavailableException,
    ProjectAccessDeniedException,
    SprintNotFoundException,
)
from app.database import get_db
from app.models.project_member import ProjectMember
from app.models.sprint import Sprint
from app.models.user import User
from app.schemas.sprint_report import (
    SprintReportDefaultsResponse,
    SprintReportLLMOutput,
    SprintReportMember,
    SprintReportPreparedBy,
    SprintReportRequest,
)
from app.services.llm import (
    LLMService,
    RateLimiter,
    get_llm_rate_limiter,
    get_sprint_report_llm_service,
    system_prompt,
    user_data,
)
from app.services.sprint_report import (
    SPRINT_REPORT_INSTRUCTIONS,
    build_report_docx,
    collect_report_data,
    default_meetings,
    llm_input_text,
    team_members,
)
from app.services.sprints import today_utc

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Sprintler"])

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _admin_sprint(
    sprint_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> tuple[Sprint, ProjectMember, User]:
    """Sprint yoksa 404, üye değilse 403 PROJECT_ACCESS_DENIED, yönetici değilse 403 FORBIDDEN."""
    sprint = db.query(Sprint).filter(Sprint.id == sprint_id).first()
    if sprint is None:
        raise SprintNotFoundException()
    member = get_membership(db, sprint.project_id, current_user.id)
    if member is None:
        raise ProjectAccessDeniedException()
    if not is_project_admin(member):
        raise ForbiddenException("Bu işlem için yetkiniz yok.")
    return sprint, member, current_user


@router.get(
    "/sprints/{sprint_id}/report/defaults",
    response_model=SprintReportDefaultsResponse,
    status_code=status.HTTP_200_OK,
    summary="Sprint raporu hazır değerleri (11.4)",
)
def get_sprint_report_defaults(
    ctx: tuple[Sprint, ProjectMember, User] = Depends(_admin_sprint),
    db: Session = Depends(get_db),
):
    sprint, member, user = ctx
    members = team_members(db, sprint.project_id)
    member_ids = [u.id for _, u in members]
    return SprintReportDefaultsResponse(
        prepared_by=SprintReportPreparedBy(full_name=user.full_name, project_role=member.project_role),
        members=[SprintReportMember(id=u.id, full_name=u.full_name) for _, u in members],
        meetings=default_meetings(sprint, member_ids),
        live_env_note="",
    )


@router.post(
    "/sprints/{sprint_id}/report",
    response_class=Response,
    status_code=status.HTTP_200_OK,
    summary="Sprint raporunu Word olarak oluştur (11.5)",
)
def create_sprint_report(
    body: SprintReportRequest,
    ctx: tuple[Sprint, ProjectMember, User] = Depends(_admin_sprint),
    db: Session = Depends(get_db),
    llm: LLMService = Depends(get_sprint_report_llm_service),
    limiter: RateLimiter = Depends(get_llm_rate_limiter),
) -> Response:
    sprint, member, user = ctx
    member_names = {u.id: u.full_name for _, u in team_members(db, sprint.project_id)}

    outsiders = sorted({i for m in body.meetings for i in m.participant_ids if i not in member_names})
    if outsiders:
        raise CustomAPIException(
            status_code=422,
            code="VALIDATION_ERROR",
            message="Lütfen hatalı alanları düzeltin.",
            fields={"participant_ids": "Katılımcılar projenin üyesi olmalıdır."},
        )

    limiter.check(user.id)
    data = collect_report_data(db, sprint, user, member, today_utc())

    ai: SprintReportLLMOutput | None
    try:
        result = llm.complete_json(
            system_prompt(SPRINT_REPORT_INSTRUCTIONS),
            user_data(llm_input_text(data, body.live_env_note)),
            SprintReportLLMOutput,
        )
        ai = result.data
    except LLMUnavailableException:
        # Rapor yine üretilir; yorum bölümleri elle doldurulacak (karar 1).
        logger.warning("Sprint raporu yapay zekâ metni olmadan üretildi (sprint_id=%s).", sprint.id)
        ai = None

    content = build_report_docx(data, body, member_names, ai)
    readable_name = f"{sprint.name} raporu.docx"
    return Response(
        content=content,
        media_type=DOCX_MEDIA_TYPE,
        headers={
            "Content-Disposition": (
                f'attachment; filename="sprint_raporu_{sprint.id}.docx"; '
                f"filename*=UTF-8''{quote(readable_name)}"
            ),
            "Cache-Control": "no-store",
            "X-Report-AI": "true" if ai is not None else "false",
        },
    )
