from datetime import datetime, timedelta, timezone
from pathlib import PurePath
import secrets
import uuid
from fastapi import APIRouter, BackgroundTasks, Depends, File, UploadFile, status, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User, RevokedToken, PasswordResetToken, SystemRole
from app.schemas.user import (
    UserRegisterRequest,
    LoginRequest,
    UserResponse,
    TokenResponse,
    UserProfileUpdateRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    ResetPasswordRequest,
)
from app.core.security import (
    get_password_hash,
    verify_password,
    create_access_token,
    decode_access_token
)
from app.core.exceptions import (
    EmailAlreadyExistsException,
    InvalidCredentialsException,
    FileTooLargeException,
    StorageUnavailableException,
    UnsupportedFileTypeException,
    ResetTokenInvalidException,
)
from app.api.deps import get_current_user, get_raw_token
from app.config import settings
from app.services.file_validation import clean_filename, detect_mime_type
from app.services.storage import StorageError, get_storage
from app.services.email import get_email_service, password_reset_email, send_email_safely

AVATAR_MAX_BYTES = 2 * 1024 * 1024  # 2 MB (sözleşme 3.6)
ALLOWED_AVATAR_MIME_TO_EXT = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
}
AVATAR_EXT_TO_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
RESET_TOKEN_TTL_MINUTES = 30

router = APIRouter(prefix="/auth", tags=["Kimlik Doğrulama"])

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Kullanıcı Kaydı (US-001)"
)
def register(
    user_in: UserRegisterRequest,
    db: Session = Depends(get_db)
):
    """
    Yeni kullanıcı kaydı oluşturur.
    Varsayılan rol: EKIP_UYESI
    """
    # Check if email is already registered (case-insensitive, #250)
    normalized_email = user_in.email.strip().lower()
    existing_user = db.query(User).filter(func.lower(User.email) == normalized_email).first()
    if existing_user:
        raise EmailAlreadyExistsException()

    user = User(
        full_name=user_in.full_name,
        email=normalized_email,
        hashed_password=get_password_hash(user_in.password),
        role=SystemRole.EKIP_UYESI.value,
        avatar_url=None,
        theme="LIGHT",
        created_at=datetime.now(timezone.utc)
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Kullanıcı Girişi (US-002)"
)
def login(
    login_in: LoginRequest,
    db: Session = Depends(get_db)
):
    """
    E-posta ve şifre ile giriş yapar, 24 saat geçerli JWT döndürür.
    Kayıtsız e-posta veya yanlış şifrede aynı hata (INVALID_CREDENTIALS) döner.
    """
    normalized_email = login_in.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == normalized_email).first()
    if not user:
        raise InvalidCredentialsException()

    if not verify_password(login_in.password, user.hashed_password):
        raise InvalidCredentialsException()

    access_token = create_access_token(
        data={"sub": str(user.id), "email": user.email, "role": user.role}
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_SECONDS,
        user=UserResponse.model_validate(user)
    )

@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Çıkış Yap (US-003)"
)
def logout(
    current_user: User = Depends(get_current_user),
    raw_token: str = Depends(get_raw_token),
    db: Session = Depends(get_db)
):
    """
    Oturumu sonlandırır ve mevcut token'ı jti (yoksa ham token) üzerinden geçersizler listesine ekler (#249).
    """
    payload = decode_access_token(raw_token) or {}
    revoke_key = str(payload.get("jti") or raw_token)
    already_revoked = db.query(RevokedToken).filter(RevokedToken.token == revoke_key).first()
    if not already_revoked:
        revoked = RevokedToken(token=revoke_key, created_at=datetime.now(timezone.utc))
        db.add(revoked)
        db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Oturumdaki Kullanıcı Bilgisi (US-002)"
)
def get_me(
    current_user: User = Depends(get_current_user)
):
    """
    Geçerli token'a sahip oturumdaki kullanıcının profil bilgilerini döndürür.
    """
    return current_user


@router.patch(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Profili ve Temayı Düzenle (US-028 / US-049 / 3.5)"
)
def update_me(
    profile_in: UserProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Oturumdaki kullanıcının ad soyad (FR-009) ve/veya tema tercihini (FR-065) günceller.
    Yalnızca oturumdaki kendi profilini güncelleyebilir.
    """
    if profile_in.full_name is not None:
        current_user.full_name = profile_in.full_name.strip()
    if profile_in.theme is not None:
        current_user.theme = profile_in.theme

    db.commit()
    db.refresh(current_user)
    return current_user


@router.put(
    "/me/avatar",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Profil Fotoğrafı Yükle (US-028 / 3.6)"
)
def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage=Depends(get_storage),
):
    """
    Oturumdaki kullanıcının profil fotoğrafını günceller (FR-009, NFR-006).
    Yalnızca PNG veya JPG (uzantı + içerik kontrolü), en fazla 2 MB.
    """
    data = file.file.read(AVATAR_MAX_BYTES + 1)
    if len(data) > AVATAR_MAX_BYTES:
        raise FileTooLargeException("Profil fotoğrafı en fazla 2 MB olabilir.")

    name = clean_filename(file.filename)
    mime_type = detect_mime_type(name, data)
    if mime_type not in ALLOWED_AVATAR_MIME_TO_EXT:
        raise UnsupportedFileTypeException("Profil fotoğrafı PNG veya JPG olmalıdır.")

    safe_ext = ALLOWED_AVATAR_MIME_TO_EXT[mime_type]
    filename = f"user_{current_user.id}_{uuid.uuid4().hex}{safe_ext}"
    storage_key = f"avatars/{filename}"
    try:
        storage.save(storage_key, data, mime_type)
    except StorageError:
        raise StorageUnavailableException()

    current_user.avatar_url = f"/api/v1/auth/avatars/{filename}"
    db.commit()
    db.refresh(current_user)
    return current_user


@router.get(
    "/avatars/{filename}",
    summary="Profil Fotoğrafını Getir"
)
def get_avatar(filename: str, storage=Depends(get_storage)):
    """Yüklenen profil fotoğrafını depolama servisinden döndürür."""
    safe_name = PurePath(filename).name
    media_type = AVATAR_EXT_TO_MIME.get(PurePath(safe_name).suffix.lower(), "application/octet-stream")
    try:
        data = storage.read(f"avatars/{safe_name}")
    except StorageError:
        return Response(status_code=status.HTTP_404_NOT_FOUND)
    return Response(content=data, media_type=media_type)


@router.post(
    "/password/forgot",
    response_model=ForgotPasswordResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Şifremi Unuttum (US-027 / 3.7)"
)
def forgot_password(
    body: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    email_service=Depends(get_email_service),
):
    """
    Kayıtlı e-posta için 30 dakika geçerli tek kullanımlık şifre sıfırlama token'ı oluşturur (FR-008)
    ve yenileme bağlantısını e-postayla gönderir.
    Hesap bilgisi sızdırmamak için e-posta kayıtlı olmasa da aynı 202 yanıtını döner.
    E-posta yanıttan sonra arka planda gönderilir; gönderim başarısız olsa da yanıt değişmez
    (hata günlüğe yazılır, bağlantı ve alıcı adresi yazılmaz).
    """
    normalized_email = body.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == normalized_email).first()
    if user:
        now = datetime.now(timezone.utc)
        token_value = secrets.token_urlsafe(32)
        reset_token = PasswordResetToken(
            user_id=user.id,
            token=token_value,
            expires_at=now + timedelta(minutes=RESET_TOKEN_TTL_MINUTES),
            used_at=None,
            created_at=now,
        )
        db.add(reset_token)
        db.commit()
        reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/sifre-yenile?token={token_value}"
        message = password_reset_email(user.email, user.full_name, reset_url, RESET_TOKEN_TTL_MINUTES)
        background_tasks.add_task(send_email_safely, email_service, message)

    return ForgotPasswordResponse(
        message="E-posta adresiniz kayıtlıysa şifre yenileme bağlantısı gönderildi."
    )


@router.post(
    "/password/reset",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Şifreyi Yenile (US-027 / 3.8)"
)
def reset_password(
    body: ResetPasswordRequest,
    db: Session = Depends(get_db)
):
    """
    Geçerli ve süresi dolmamış tek kullanımlık token ile kullanıcının şifresini günceller (FR-008).
    """
    now = datetime.now(timezone.utc)
    reset_token = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token == body.token)
        .first()
    )
    if not reset_token or reset_token.used_at is not None:
        raise ResetTokenInvalidException()

    expires_at = reset_token.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise ResetTokenInvalidException()

    user = db.query(User).filter(User.id == reset_token.user_id).first()
    if not user:
        raise ResetTokenInvalidException()

    user.hashed_password = get_password_hash(body.new_password)
    reset_token.used_at = now
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
