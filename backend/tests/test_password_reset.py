"""Şifre sıfırlama API testleri (US-027, FR-008, sözleşme 3.7 – 3.8, #330)."""

from datetime import datetime, timedelta, timezone

from app.core.security import get_password_hash
from app.models.user import PasswordResetToken, SystemRole, User


def _create_user(db, email: str, password: str = "EskiSifre123") -> User:
    user = User(
        full_name="Ayşe Yılmaz",
        email=email,
        hashed_password=get_password_hash(password),
        role=SystemRole.EKIP_UYESI.value,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


from app.main import app
from app.services.email import get_email_service


class _RecordingEmailService:
    def __init__(self):
        self.sent = []

    def send(self, message):
        self.sent.append(message)


def test_forgot_password_same_response_for_existing_and_unknown_email(client, db_session):
    _create_user(db_session, "ayse@example.com")
    outbox = _RecordingEmailService()
    app.dependency_overrides[get_email_service] = lambda: outbox

    resp_known = client.post("/api/v1/auth/password/forgot", json={"email": "ayse@example.com"})
    resp_unknown = client.post("/api/v1/auth/password/forgot", json={"email": "yok@example.com"})

    assert resp_known.status_code == 202
    assert resp_unknown.status_code == 202
    assert resp_known.json() == resp_unknown.json()

    tokens = db_session.query(PasswordResetToken).all()
    assert len(tokens) == 1
    # Bağlantı yalnızca kayıtlı adrese e-postayla gider (US-027, sözleşme 3.7)
    assert [m.to_email for m in outbox.sent] == ["ayse@example.com"]
    assert f"/sifre-yenile?token={tokens[0].token}" in outbox.sent[0].text


def test_reset_password_success_and_single_use(client, db_session):
    user = _create_user(db_session, "reset@example.com", "EskiSifre123")

    client.post("/api/v1/auth/password/forgot", json={"email": user.email})
    token_row = db_session.query(PasswordResetToken).filter(PasswordResetToken.user_id == user.id).first()
    assert token_row is not None

    resp = client.post(
        "/api/v1/auth/password/reset",
        json={"token": token_row.token, "new_password": "YeniSifre456"},
    )
    assert resp.status_code == 204

    # Yeni şifreyle giriş başarılı, eski şifreyle başarısız
    login_new = client.post("/api/v1/auth/login", json={"email": user.email, "password": "YeniSifre456"})
    assert login_new.status_code == 200
    login_old = client.post("/api/v1/auth/login", json={"email": user.email, "password": "EskiSifre123"})
    assert login_old.status_code == 401

    # Aynı token ikinci kez kullanılamaz (tek kullanımlık)
    resp_reuse = client.post(
        "/api/v1/auth/password/reset",
        json={"token": token_row.token, "new_password": "BaskaSifre789"},
    )
    assert resp_reuse.status_code == 400
    assert resp_reuse.json()["error"]["code"] == "RESET_TOKEN_INVALID"


def test_reset_password_expired_and_invalid_token(client, db_session):
    user = _create_user(db_session, "expired@example.com")
    expired = PasswordResetToken(
        user_id=user.id,
        token="expired-token-123",
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        used_at=None,
    )
    db_session.add(expired)
    db_session.commit()

    resp_expired = client.post(
        "/api/v1/auth/password/reset",
        json={"token": "expired-token-123", "new_password": "YeniSifre456"},
    )
    assert resp_expired.status_code == 400
    assert resp_expired.json()["error"]["code"] == "RESET_TOKEN_INVALID"

    resp_unknown = client.post(
        "/api/v1/auth/password/reset",
        json={"token": "olmayan-token", "new_password": "YeniSifre456"},
    )
    assert resp_unknown.status_code == 400
    assert resp_unknown.json()["error"]["code"] == "RESET_TOKEN_INVALID"


def test_reset_password_validation_short_and_over_72_bytes(client, db_session):
    resp_short = client.post(
        "/api/v1/auth/password/reset",
        json={"token": "any", "new_password": "kisa"},
    )
    assert resp_short.status_code == 422
    assert resp_short.json()["error"]["code"] == "VALIDATION_ERROR"

    # Türkçe karakterler UTF-8'de 2 bayt -> 40 adet 'ş' = 80 bayt > 72 bayt
    resp_long = client.post(
        "/api/v1/auth/password/reset",
        json={"token": "any", "new_password": "ş" * 40},
    )
    assert resp_long.status_code == 422
    assert resp_long.json()["error"]["code"] == "VALIDATION_ERROR"
