
from pydantic import BaseModel

from app.schemas.project import UserSummary


class WorkloadMember(BaseModel):
    """Bir üyenin projedeki iş yükü (sözleşme 12.4)."""

    user: UserSummary
    open_points: int = 0
    capacity_points: int | None = None
    is_over_capacity: bool = False


class WorkloadSuggestion(BaseModel):
    """İş yükü dağılım önerisi (US-050, Sprint 9)."""

    task_id: int
    task_title: str
    from_user: UserSummary
    to_user: UserSummary


class WorkloadResponse(BaseModel):
    """GET /projects/{project_id}/workload yanıtı (US-025, FR-073, sözleşme 12.4)."""

    members: list[WorkloadMember]
    suggestions: list[WorkloadSuggestion] = []
