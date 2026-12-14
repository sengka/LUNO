"""Bildirim tercihleri (US-036, US-038, US-048; sözleşme 9.4).

Bildirim üreten kod (görev atama, yorum, hatırlatma işleri, e-posta) tercihi buradan okur:

    if wants_in_app(db, user_id): ...  # Notification kaydı oluştur
    if wants_email(db, user_id): ...   # e-posta gönder

Satırı olmayan kullanıcı varsayılanları kullanır (uygulama içi açık, e-posta ve haftalık özet
kapalı); bu yüzden mevcut kullanıcılar için ayrıca kayıt oluşturmak gerekmez.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.notification_preference import (
    DEFAULT_EMAIL_ENABLED,
    DEFAULT_IN_APP_ENABLED,
    DEFAULT_WEEKLY_SUMMARY_ENABLED,
    NotificationPreference,
)

FIELDS = ("in_app_enabled", "email_enabled", "weekly_summary_enabled")


@dataclass(frozen=True)
class Preferences:
    """Bir kullanıcının geçerli tercihleri (kayıt yoksa varsayılanlar)."""

    in_app_enabled: bool = DEFAULT_IN_APP_ENABLED
    email_enabled: bool = DEFAULT_EMAIL_ENABLED
    weekly_summary_enabled: bool = DEFAULT_WEEKLY_SUMMARY_ENABLED


def get_preferences(db: Session, user_id: int) -> Preferences:
    """Kullanıcının tercihlerini döner; kaydı yoksa varsayılanlar. Veritabanına yazmaz."""
    row = db.get(NotificationPreference, user_id)
    if row is None:
        return Preferences()
    return Preferences(
        in_app_enabled=row.in_app_enabled,
        email_enabled=row.email_enabled,
        weekly_summary_enabled=row.weekly_summary_enabled,
    )


def update_preferences(db: Session, user_id: int, **changes: bool) -> Preferences:
    """Verilen alanları günceller (kayıt yoksa oluşturur) ve commit eder.

    Yalnızca in_app_enabled, email_enabled, weekly_summary_enabled kabul edilir; None değerler
    yok sayılır (PATCH'te gönderilmeyen alan değişmez).
    """
    unknown = set(changes) - set(FIELDS)
    if unknown:
        raise ValueError(f"Bilinmeyen tercih alanı: {', '.join(sorted(unknown))}")
    row = db.get(NotificationPreference, user_id)
    if row is None:
        row = NotificationPreference(user_id=user_id)
        db.add(row)
    for field, value in changes.items():
        if value is not None:
            setattr(row, field, bool(value))
    db.commit()
    return get_preferences(db, user_id)


def wants_in_app(db: Session, user_id: int) -> bool:
    return get_preferences(db, user_id).in_app_enabled


def wants_email(db: Session, user_id: int) -> bool:
    return get_preferences(db, user_id).email_enabled


def wants_weekly_summary(db: Session, user_id: int) -> bool:
    return get_preferences(db, user_id).weekly_summary_enabled
