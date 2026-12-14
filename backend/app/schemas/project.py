from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel, Field, EmailStr, field_serializer, field_validator, ConfigDict

from app.models.enums import ProjectRole

class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    avatar_url: Optional[str] = None

class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100, description="Proje adı (2-100 karakter)")
    description: Optional[str] = Field(None, max_length=2000, description="Proje açıklaması (en fazla 2000 karakter)")
    start_date: date = Field(..., description="Başlangıç tarihi (YYYY-MM-DD)")
    end_date: date = Field(..., description="Bitiş tarihi (YYYY-MM-DD)")

class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100, description="Proje adı (2-100 karakter)")
    description: Optional[str] = Field(None, max_length=2000, description="Proje açıklaması (en fazla 2000 karakter)")
    start_date: Optional[date] = Field(None, description="Başlangıç tarihi (YYYY-MM-DD)")
    end_date: Optional[date] = Field(None, description="Bitiş tarihi (YYYY-MM-DD)")

class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: Optional[str] = None
    start_date: date
    end_date: date
    progress_percent: float = 0.0
    member_count: int = 0
    created_by: Optional[UserSummary] = None
    # Giriş yapan kullanıcının bu projedeki rolü (#388)
    my_role: Optional[ProjectRole] = None
    created_at: datetime
    updated_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, dt: datetime, _info):
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    @field_serializer("updated_at")
    def serialize_updated_at(self, dt: datetime, _info):
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

class ProjectListResponse(BaseModel):
    items: List[ProjectResponse]
    total: int
    page: int
    limit: int

class ProjectMemberAddRequest(BaseModel):
    email: EmailStr = Field(..., description="Kullanıcı e-posta adresi")
    technical_role: Optional[str] = Field(None, max_length=100, description="Teknik rol (ör. Backend Geliştirici)")
    project_role: ProjectRole = Field(ProjectRole.EKIP_UYESI, description="Projedeki rol (#388), varsayılan EKIP_UYESI")

class ProjectMemberUpdateRequest(BaseModel):
    technical_role: Optional[str] = Field(None, max_length=100, description="Teknik rol (ör. Frontend Geliştirici)")
    capacity_points: Optional[int] = Field(None, gt=0, description="Kapasite puanı (pozitif tam sayı veya null)")
    project_role: Optional[ProjectRole] = Field(None, description="Projedeki rol (#388); null gönderilemez")

    @field_validator("project_role")
    @classmethod
    def project_role_not_null(cls, value: Optional[ProjectRole]) -> Optional[ProjectRole]:
        # Alan gönderilmezse değişmez; açıkça null gönderilirse 422 döner.
        if value is None:
            raise ValueError("project_role null olamaz.")
        return value

class ProjectMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user: UserSummary
    email: EmailStr
    system_role: str
    project_role: ProjectRole
    technical_role: Optional[str] = None
    capacity_points: Optional[int] = None
    joined_at: datetime

    @field_serializer("joined_at")
    def serialize_joined_at(self, dt: datetime, _info):
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
