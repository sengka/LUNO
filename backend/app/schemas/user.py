from datetime import datetime
from typing import Optional, Dict, Any, List, Literal
from pydantic import BaseModel, EmailStr, Field, field_serializer, field_validator, ConfigDict
from app.models.user import SystemRole

class UserBase(BaseModel):
    email: EmailStr
    full_name: str

class UserRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100, description="Kullanıcı ad soyad (2-100 karakter)")
    email: EmailStr = Field(..., description="Geçerli e-posta adresi")
    password: str = Field(..., min_length=8, description="En az 8 karakterli, en fazla 72 baytlık şifre")

    @field_validator("password")
    @classmethod
    def validate_password_byte_length(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Şifre en fazla 72 bayt olabilir.")
        return v

class LoginRequest(BaseModel):
    email: EmailStr = Field(..., description="Kayıtlı e-posta adresi")
    password: str = Field(..., description="Kullanıcı şifresi")

class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr
    role: str
    avatar_url: Optional[str] = None
    theme: str = "LIGHT"
    created_at: datetime

    @field_serializer("created_at")
    def serialize_dt(self, dt: datetime, _info):
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

class UserRoleUpdateRequest(BaseModel):
    role: SystemRole = Field(..., description="Yeni sistem rolü (YONETICI veya EKIP_UYESI)")


class UserProfileUpdateRequest(BaseModel):
    """Sözleşme 3.5: Profil ve tema güncelleme (US-028, US-049)."""

    full_name: Optional[str] = Field(None, min_length=2, max_length=100, description="Ad soyad (2-100 karakter)")
    theme: Optional[Literal["LIGHT", "DARK"]] = Field(None, description="Tema tercihi (LIGHT veya DARK)")


class ForgotPasswordRequest(BaseModel):
    """Sözleşme 3.7: Şifremi unuttum isteği (US-027)."""

    email: EmailStr = Field(..., description="Kayıtlı e-posta adresi")


class ForgotPasswordResponse(BaseModel):
    message: str


class ResetPasswordRequest(BaseModel):
    """Sözleşme 3.8: Şifre yenileme isteği (US-027)."""

    token: str = Field(..., min_length=1, description="Şifre yenileme token'ı")
    new_password: str = Field(..., min_length=8, description="En az 8 karakterli, en fazla 72 baytlık yeni şifre")

    @field_validator("new_password")
    @classmethod
    def validate_new_password_byte_length(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Şifre en fazla 72 bayt olabilir.")
        return v

class UserListResponse(BaseModel):
    items: List[UserResponse]
    total: int
    page: int
    limit: int

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 86400
    user: UserResponse

class ErrorDetail(BaseModel):
    code: str
    message: str
    fields: Optional[Dict[str, Any]] = None
    details: Optional[Dict[str, Any]] = None

class ErrorResponse(BaseModel):
    error: ErrorDetail

