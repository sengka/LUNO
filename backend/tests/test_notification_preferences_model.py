"""Bildirim tercihleri veri modeli testleri (#350, US-036, US-038; sözleşme 9.4)."""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import NotificationPreference, User
from app.services.notification_preferences import (
    Preferences,
    get_preferences,
    update_preferences,
    wants_email,
    wants_in_app,
    wants_weekly_summary,
)


@pytest.fixture
def user(db_session: Session) -> User:
    user = User(full_name="Ayşe Yılmaz", email="ayse@ornek.com", hashed_password="x")
    db_session.add(user)
    db_session.commit()
    return user


def test_defaults_without_row(db_session, user):
    """Kaydı olmayan kullanıcı: uygulama içi açık, e-posta ve haftalık özet kapalı (9.4)."""
    assert get_preferences(db_session, user.id) == Preferences(
        in_app_enabled=True, email_enabled=False, weekly_summary_enabled=False
    )
    assert wants_in_app(db_session, user.id) is True
    assert wants_email(db_session, user.id) is False
    assert wants_weekly_summary(db_session, user.id) is False


def test_reading_defaults_does_not_write(db_session, user):
    get_preferences(db_session, user.id)
    assert db_session.query(NotificationPreference).count() == 0


def test_row_defaults_match_service_defaults(db_session, user):
    row = NotificationPreference(user_id=user.id)
    db_session.add(row)
    db_session.commit()
    db_session.refresh(row)
    assert (row.in_app_enabled, row.email_enabled, row.weekly_summary_enabled) == (True, False, False)
    assert row.updated_at is not None
    assert get_preferences(db_session, user.id) == Preferences()


def test_update_creates_row_and_changes_only_given_fields(db_session, user):
    result = update_preferences(db_session, user.id, email_enabled=True)
    assert result == Preferences(in_app_enabled=True, email_enabled=True, weekly_summary_enabled=False)
    assert db_session.query(NotificationPreference).count() == 1

    result = update_preferences(db_session, user.id, in_app_enabled=False, weekly_summary_enabled=None)
    assert result == Preferences(in_app_enabled=False, email_enabled=True, weekly_summary_enabled=False)
    assert db_session.query(NotificationPreference).count() == 1


def test_email_and_in_app_are_independent(db_session, user):
    """FR-058: e-posta ve uygulama içi bildirimler ayrı ayrı açılıp kapatılır."""
    update_preferences(db_session, user.id, in_app_enabled=False, email_enabled=True)
    assert wants_in_app(db_session, user.id) is False
    assert wants_email(db_session, user.id) is True
    update_preferences(db_session, user.id, in_app_enabled=True, email_enabled=False)
    assert wants_in_app(db_session, user.id) is True
    assert wants_email(db_session, user.id) is False


def test_weekly_summary_toggle(db_session, user):
    update_preferences(db_session, user.id, weekly_summary_enabled=True)
    assert wants_weekly_summary(db_session, user.id) is True


def test_unknown_field_is_rejected(db_session, user):
    with pytest.raises(ValueError):
        update_preferences(db_session, user.id, sms_enabled=True)
    assert db_session.query(NotificationPreference).count() == 0


def test_one_row_per_user(db_session, user):
    user_id = user.id
    db_session.add(NotificationPreference(user_id=user_id))
    db_session.commit()
    db_session.expunge_all()
    db_session.add(NotificationPreference(user_id=user_id))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_preferences_require_existing_user(db_session):
    db_session.add(NotificationPreference(user_id=999999))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_deleting_user_deletes_preferences(db_session, user):
    update_preferences(db_session, user.id, email_enabled=True)
    other = User(full_name="Can Demir", email="can@ornek.com", hashed_password="x")
    db_session.add(other)
    db_session.commit()
    update_preferences(db_session, other.id, email_enabled=True)
    db_session.delete(user)
    db_session.commit()
    assert db_session.query(NotificationPreference).count() == 1
    assert db_session.query(NotificationPreference).first().user_id == other.id


def test_preferences_are_per_user(db_session, user):
    other = User(full_name="Can Demir", email="can@ornek.com", hashed_password="x")
    db_session.add(other)
    db_session.commit()
    update_preferences(db_session, user.id, email_enabled=True)
    assert wants_email(db_session, user.id) is True
    assert wants_email(db_session, other.id) is False
