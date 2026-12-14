from typing import Optional, Dict, Any

class CustomAPIException(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        fields: Optional[Dict[str, Any]] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.fields = fields
        self.details = details

class InvalidCredentialsException(CustomAPIException):
    def __init__(self):
        super().__init__(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message="E-posta veya şifre hatalı."
        )

class UnauthorizedException(CustomAPIException):
    def __init__(self, message: str = "Oturumunuzun süresi doldu, lütfen tekrar giriş yapın."):
        super().__init__(
            status_code=401,
            code="UNAUTHORIZED",
            message=message
        )

class EmailAlreadyExistsException(CustomAPIException):
    def __init__(self):
        super().__init__(
            status_code=409,
            code="EMAIL_ALREADY_EXISTS",
            message="Bu e-posta adresi zaten kullanımda."
        )

class ForbiddenException(CustomAPIException):
    def __init__(self, message: str = "Bu işlem için yetkiniz yok."):
        super().__init__(
            status_code=403,
            code="FORBIDDEN",
            message=message
        )

class CannotChangeOwnRoleException(CustomAPIException):
    def __init__(self):
        super().__init__(
            status_code=400,
            code="CANNOT_CHANGE_OWN_ROLE",
            message="Kendi rolünüzü değiştiremezsiniz."
        )

class UserNotFoundException(CustomAPIException):
    def __init__(self, message: str = "Kullanıcı bulunamadı."):
        super().__init__(
            status_code=404,
            code="USER_NOT_FOUND",
            message=message
        )

class InvalidDateRangeException(CustomAPIException):
    def __init__(self, message: str = "Bitiş tarihi başlangıç tarihinden önce olamaz."):
        super().__init__(
            status_code=400,
            code="INVALID_DATE_RANGE",
            message=message
        )

class ProjectNotFoundException(CustomAPIException):
    def __init__(self, message: str = "Proje bulunamadı."):
        super().__init__(
            status_code=404,
            code="PROJECT_NOT_FOUND",
            message=message
        )

class ProjectAccessDeniedException(CustomAPIException):
    def __init__(self, message: str = "Bu projeye erişim yetkiniz yok."):
        super().__init__(
            status_code=403,
            code="PROJECT_ACCESS_DENIED",
            message=message
        )

class AlreadyMemberException(CustomAPIException):
    def __init__(self, message: str = "Bu kullanıcı zaten projenin üyesi."):
        super().__init__(
            status_code=409,
            code="ALREADY_MEMBER",
            message=message
        )

class MemberNotFoundException(CustomAPIException):
    def __init__(self, message: str = "Bu kullanıcı projenin üyesi değil."):
        super().__init__(
            status_code=404,
            code="MEMBER_NOT_FOUND",
            message=message
        )

class CannotRemoveSelfException(CustomAPIException):
    def __init__(self, message: str = "Kendinizi projeden çıkaramazsınız."):
        super().__init__(
            status_code=400,
            code="CANNOT_REMOVE_SELF",
            message=message
        )

class LastProjectAdminException(CustomAPIException):
    def __init__(self, message: str = "Projenin en az bir yöneticisi olmalı."):
        super().__init__(
            status_code=400,
            code="LAST_PROJECT_ADMIN",
            message=message
        )

class InviteInvalidException(CustomAPIException):
    def __init__(self, message: str = "Davet bağlantısı geçersiz veya süresi dolmuş."):
        super().__init__(
            status_code=400,
            code="INVITE_INVALID",
            message=message
        )

class TaskNotFoundException(CustomAPIException):
    def __init__(self, message: str = "Görev bulunamadı."):
        super().__init__(
            status_code=404,
            code="TASK_NOT_FOUND",
            message=message
        )

class TaskNotActiveException(CustomAPIException):
    def __init__(self, message: str = "Onay bekleyen veya reddedilen görevin durumu değiştirilemez."):
        super().__init__(
            status_code=400,
            code="TASK_NOT_ACTIVE",
            message=message
        )

class NotTaskAssigneeException(CustomAPIException):
    def __init__(self, message: str = "Size atanmamış bir görevin durumunu değiştiremezsiniz."):
        super().__init__(
            status_code=403,
            code="NOT_TASK_ASSIGNEE",
            message=message
        )


class LabelExistsException(CustomAPIException):
    def __init__(self, message: str = "Bu etiket zaten var."):
        super().__init__(
            status_code=409,
            code="LABEL_EXISTS",
            message=message
        )

class AssigneeNotMemberException(CustomAPIException):
    def __init__(self, message: str = "Atanan kişi projenin üyesi değil."):
        super().__init__(
            status_code=400,
            code="ASSIGNEE_NOT_MEMBER",
            message=message
        )

class CircularDependencyException(CustomAPIException):
    """Sözleşme 6.12: bağımlılık döngüsü oluşturulamaz (US-047, FR-040)."""

    def __init__(self, message: str = "Bu bağımlılık döngü oluşturur."):
        super().__init__(
            status_code=400,
            code="CIRCULAR_DEPENDENCY",
            message=message
        )


class DifferentProjectException(CustomAPIException):
    """Sözleşme 6.12: bağımlılık yalnızca aynı projedeki görevler arasında kurulabilir."""

    def __init__(
        self,
        message: str = "Bağımlılık yalnızca aynı projedeki görevler arasında kurulabilir.",
    ):
        super().__init__(
            status_code=400,
            code="DIFFERENT_PROJECT",
            message=message
        )


class TaskNotPendingException(CustomAPIException):
    """Sözleşme 6.8 ve 6.9: yalnızca ONAY_BEKLIYOR görev onaylanıp reddedilebilir (FR-027)."""

    def __init__(self, message: str = "Görev onay beklemiyor."):
        super().__init__(
            status_code=400,
            code="TASK_NOT_PENDING",
            message=message
        )


class NestedSubtaskNotAllowedException(CustomAPIException):
    def __init__(self, message: str = "Alt görevlere alt görev eklenemez."):
        super().__init__(
            status_code=400,
            code="NESTED_SUBTASK_NOT_ALLOWED",
            message=message
        )


class FileNotFoundException(CustomAPIException):
    def __init__(self, message: str = "Dosya bulunamadı."):
        super().__init__(
            status_code=404,
            code="FILE_NOT_FOUND",
            message=message
        )


class FileTooLargeException(CustomAPIException):
    def __init__(self, message: str = "Dosya en fazla 10 MB olabilir."):
        super().__init__(
            status_code=413,
            code="FILE_TOO_LARGE",
            message=message
        )

class UnsupportedFileTypeException(CustomAPIException):
    def __init__(
        self,
        message: str = "Desteklenen formatlar: PDF, DOCX, XLSX, PPTX, PNG, JPG, TXT.",
    ):
        super().__init__(
            status_code=415,
            code="UNSUPPORTED_FILE_TYPE",
            message=message
        )

class StorageUnavailableException(CustomAPIException):
    def __init__(self, message: str = "Dosya deposuna şu an ulaşılamıyor, lütfen tekrar deneyin."):
        super().__init__(
            status_code=503,
            code="STORAGE_UNAVAILABLE",
            message=message
        )


class LLMUnavailableException(CustomAPIException):
    """Birincil ve yedek LLM servisi yanıt vermedi (FR-084, sözleşme 13.1)."""

    def __init__(self, message: str = "Yapay zekâ özelliği şu an kullanılamıyor. Lütfen daha sonra tekrar deneyin."):
        super().__init__(
            status_code=503,
            code="LLM_UNAVAILABLE",
            message=message
        )


class RateLimitedException(CustomAPIException):
    """Kullanıcı başına dakikada en fazla 10 LLM isteği (sözleşme 13.1)."""

    def __init__(self, message: str = "Çok fazla istek gönderdiniz, lütfen biraz bekleyin."):
        super().__init__(
            status_code=429,
            code="RATE_LIMITED",
            message=message
        )

class SprintNotFoundException(CustomAPIException):
    def __init__(self, message: str = "Sprint bulunamadı."):
        super().__init__(
            status_code=404,
            code="SPRINT_NOT_FOUND",
            message=message
        )


class SprintOverlapException(CustomAPIException):
    def __init__(self, message: str = "Bu tarihler başka bir sprintle çakışıyor."):
        super().__init__(
            status_code=400,
            code="SPRINT_OVERLAP",
            message=message
        )


class NotificationNotFoundException(CustomAPIException):
    def __init__(self, message: str = "Bildirim bulunamadı."):
        super().__init__(
            status_code=404,
            code="NOTIFICATION_NOT_FOUND",
            message=message
        )


class NotEnoughCommentsException(CustomAPIException):
    """Sözleşme 13.6: yorum zinciri özeti için görevde en az 5 yorum olmalı (FR-082)."""

    def __init__(self, message: str = "Özet için görevde en az 5 yorum olmalıdır."):
        super().__init__(
            status_code=400,
            code="NOT_ENOUGH_COMMENTS",
            message=message
        )


class ResetTokenInvalidException(CustomAPIException):
    """Sözleşme 3.8: şifre sıfırlama bağlantısı geçersiz, kullanılmış veya süresi dolmuş (FR-008)."""

    def __init__(self, message: str = "Şifre yenileme bağlantısı geçersiz veya süresi dolmuş."):
        super().__init__(
            status_code=400,
            code="RESET_TOKEN_INVALID",
            message=message
        )
