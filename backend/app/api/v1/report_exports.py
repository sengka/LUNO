"""Rapor dosyası dışa aktarma uç noktası (US-039, FR-064, sözleşme 10.4)."""

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_project_member, require_admin
from app.core.exceptions import SprintNotFoundException
from app.database import get_db
from app.models.project_member import ProjectMember
from app.models.sprint import Sprint
from app.models.user import User
from app.services.report_export import (
    ExportFormat,
    PeriodType,
    ReportType,
    build_report_export,
)

router = APIRouter(prefix="/projects", tags=["Raporlar"])


@router.get(
    "/{project_id}/reports/export",
    response_class=Response,
    status_code=status.HTTP_200_OK,
    summary="Raporu dışa aktar (US-039 / 10.4)",
)
def export_project_report(
    project_id: int,
    report: ReportType = Query(..., description="MEMBERS veya PERIOD"),
    file_format: ExportFormat = Query(..., alias="format", description="PDF veya XLSX"),
    period: PeriodType = Query(
        PeriodType.WEEKLY, description="DAILY, WEEKLY veya MONTHLY; varsayılan WEEKLY"
    ),
    report_date: date | None = Query(None, alias="date"),
    sprint_id: int | None = Query(None, ge=1),
    _current_user: User = Depends(require_admin),
    _membership: ProjectMember = Depends(get_project_member),
    db: Session = Depends(get_db),
) -> Response:
    """Yalnızca proje üyesi yöneticiler için PDF/XLSX rapor dosyası üretir."""
    if report == ReportType.MEMBERS and sprint_id is not None:
        sprint_exists = (
            db.query(Sprint.id)
            .filter(Sprint.id == sprint_id, Sprint.project_id == project_id)
            .first()
        )
        if sprint_exists is None:
            raise SprintNotFoundException()

    content, media_type, filename = build_report_export(
        db=db,
        project_id=project_id,
        report=report,
        file_format=file_format,
        period=period,
        report_date=report_date or datetime.now(timezone.utc).date(),
        sprint_id=sprint_id,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
