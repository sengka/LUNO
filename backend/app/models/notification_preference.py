from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, false, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.user import User


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


# Kaydı olmayan kullanıcı için geçerli değerler (sözleşme 9.4 örneği).
DEFAULT_IN_APP_ENABLED = True
DEFAULT_EMAIL_ENABLED = False
DEFAULT_WEEKLY_SUMMARY_ENABLED = False


class NotificationPreference(Base):
    """Kullanıcının bildirim tercihleri (US-036, US-038, US-048; FR-053, FR-058, FR-059; sözleşme 9.4).

    Her kullanıcı için en fazla bir satır (user_id birincil anahtar). Satırı olmayan kullanıcı
    varsayılan değerleri kullanır; satır ilk değişiklikte oluşturulur
    (app/services/notification_preferences.py).

    - in_app_enabled: Uygulama içi bildirimler (görev atama, yorum, onay ve US-038 hatırlatmaları)
    - email_enabled: E-posta bildirimleri (görev atama e-postası FR-053, yorum e-postası FR-055)
    - weekly_summary_enabled: Haftalık özet e-postası (FR-059)
    """

    __tablename__ = "notification_preferences"

    # Kullanıcı silinince tercihleri de silinir.
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    in_app_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=DEFAULT_IN_APP_ENABLED, server_default=true()
    )
    email_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=DEFAULT_EMAIL_ENABLED, server_default=false()
    )
    weekly_summary_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=DEFAULT_WEEKLY_SUMMARY_ENABLED, server_default=false()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    user: Mapped["User"] = relationship()

    def __repr__(self) -> str:
        return (
            f"<NotificationPreference user_id={self.user_id} in_app={self.in_app_enabled} "
            f"email={self.email_enabled} weekly={self.weekly_summary_enabled}>"
        )
