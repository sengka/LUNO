"""E-posta servisi testleri (US-027 şifre sıfırlama e-postası, Brevo HTTP API).

Gerçek bir servise istek gitmez: Brevo için httpx.MockTransport, uç nokta için sahte servis kullanılır.
"""

import io
import json

import httpx
import pytest

from app.config import Settings
from app.main import app
from app.core.security import get_password_hash
from app.models.user import PasswordResetToken, SystemRole, User
from app.services.email import (
    BREVO_SEND_URL,
    BrevoEmailService,
    ConsoleEmailService,
    DisabledEmailService,
    EmailError,
    EmailMessage,
    get_email_service,
    password_reset_email,
    send_email_safely,
    task_assigned_email,
    task_comment_email,
    task_reminder_email,
    weekly_summary_email,
)

MESSAGE = EmailMessage(
    to_email="ayse@example.com",
    to_name="Ayşe Yılmaz",
    subject="Konu",
    text="Düz metin",
    html="<p>HTML</p>",
)


def _brevo(handler) -> BrevoEmailService:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return BrevoEmailService("gizli-anahtar", "luno@example.com", "LUNO", client=client)


# --- Brevo -------------------------------------------------------------------------------------


def test_brevo_sends_expected_request():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["method"] = request.method
        seen["api_key"] = request.headers.get("api-key")
        seen["body"] = json.loads(request.content)
        return httpx.Response(201, json={"messageId": "<1@brevo>"})

    _brevo(handler).send(MESSAGE)

    assert seen["method"] == "POST"
    assert seen["url"] == BREVO_SEND_URL
    assert seen["api_key"] == "gizli-anahtar"
    assert seen["body"] == {
        "sender": {"name": "LUNO", "email": "luno@example.com"},
        "to": [{"email": "ayse@example.com", "name": "Ayşe Yılmaz"}],
        "subject": "Konu",
        "textContent": "Düz metin",
        "htmlContent": "<p>HTML</p>",
    }


def test_brevo_error_status_raises_without_response_body():
    def handler(request):
        return httpx.Response(401, json={"message": "Key not found", "email": "ayse@example.com"})

    with pytest.raises(EmailError) as exc:
        _brevo(handler).send(MESSAGE)
    assert "401" in str(exc.value)
    assert "ayse@example.com" not in str(exc.value)


def test_brevo_connection_error_raises_email_error():
    def handler(request):
        raise httpx.ConnectError("bağlantı yok", request=request)

    with pytest.raises(EmailError):
        _brevo(handler).send(MESSAGE)


def test_brevo_requires_key_and_sender():
    with pytest.raises(EmailError):
        BrevoEmailService("", "luno@example.com")
    with pytest.raises(EmailError):
        BrevoEmailService("anahtar", "")


# --- Ayarlar ve seçim --------------------------------------------------------------------------


def test_settings_require_brevo_key_and_sender():
    with pytest.raises(ValueError) as exc:
        Settings(_env_file=None, SECRET_KEY="x", EMAIL_BACKEND="brevo")
    assert "BREVO_API_KEY" in str(exc.value)
    assert "EMAIL_FROM" in str(exc.value)

    ok = Settings(
        _env_file=None, SECRET_KEY="x", EMAIL_BACKEND="brevo", BREVO_API_KEY="k", EMAIL_FROM="a@b.com"
    )
    assert ok.EMAIL_BACKEND == "brevo"


def test_default_backend_is_console(monkeypatch):
    monkeypatch.setattr("app.services.email.settings.EMAIL_BACKEND", "console")
    assert isinstance(get_email_service(), ConsoleEmailService)


def test_disabled_backend_does_not_log_message_content(monkeypatch, caplog):
    monkeypatch.setattr("app.services.email.settings.EMAIL_BACKEND", "disabled")
    service = get_email_service()

    assert isinstance(service, DisabledEmailService)
    assert send_email_safely(service, MESSAGE) is False
    assert "ayse@example.com" not in caplog.text
    assert "Düz metin" not in caplog.text


def test_console_backend_prints_instead_of_sending():
    stream = io.StringIO()
    ConsoleEmailService(stream).send(MESSAGE)
    output = stream.getvalue()
    assert "ayse@example.com" in output
    assert "Konu" in output
    assert "Düz metin" in output


# --- İçerik ve güvenli gönderim ----------------------------------------------------------------


def test_password_reset_email_content_and_html_escaping():
    message = password_reset_email(
        "ayse@example.com", "<b>Ayşe</b>", "http://localhost:5173/sifre-yenile?token=abc&x=1", 30
    )
    assert message.to_email == "ayse@example.com"
    assert "http://localhost:5173/sifre-yenile?token=abc&x=1" in message.text
    assert "30 dakika" in message.text
    # Ad ve bağlantı HTML içinde kaçışlanır (kullanıcı adıyla HTML enjekte edilemez)
    assert "<b>Ayşe</b>" not in message.html
    assert "&lt;b&gt;Ayşe&lt;/b&gt;" in message.html
    assert "token=abc&amp;x=1" in message.html


def test_task_assignment_email_contains_task_context_and_escapes_html():
    message = task_assigned_email(
        "ayse@example.com", "<Ayşe>", "Sena", "<script>görev</script>", "Mobil & Web"
    )
    assert message.to_email == "ayse@example.com"
    assert "Mobil & Web" in message.text
    assert "<script>görev</script>" in message.text
    assert "&lt;Ayşe&gt;" in message.html
    assert "&lt;script&gt;görev&lt;/script&gt;" in message.html
    assert "Mobil &amp; Web" in message.html


def test_notification_emails_escape_user_content_and_include_summary_counts():
    comment = task_comment_email(
        "ayse@example.com", "Ayşe", "<Sena>", "<Görev>", "Web & Mobil", "<script>not</script>"
    )
    assert "<script>not</script>" in comment.text
    assert "&lt;script&gt;not&lt;/script&gt;" in comment.html
    assert "Web &amp; Mobil" in comment.html

    reminder = task_reminder_email(
        "ayse@example.com", "Ayşe", "<Görev>", "Web & Mobil", "due", "2026-12-16"
    )
    assert "2026-12-16" in reminder.text
    assert "&lt;Görev&gt;" in reminder.html

    summary = weekly_summary_email(
        "ayse@example.com", "Ayşe", "2026-12-07", "2026-12-13",
        [{"name": "Web & Mobil", "progress": 50, "done": 1, "total": 2,
          "statuses": {"Yapılacak": 1, "Tamamlandı": 1}}],
    )
    assert "%50" in summary.text
    assert "Yapılacak: 1" in summary.text
    assert "Web &amp; Mobil" in summary.html


def test_send_email_safely_swallows_errors():
    class Broken:
        def send(self, message):
            raise EmailError("servis kapalı")

    assert send_email_safely(Broken(), MESSAGE) is False


# --- Şifremi unuttum uç noktası ----------------------------------------------------------------


def _user(db, email="ayse@example.com"):
    user = User(
        full_name="Ayşe Yılmaz",
        email=email,
        hashed_password=get_password_hash("EskiSifre123"),
        role=SystemRole.EKIP_UYESI.value,
    )
    db.add(user)
    db.commit()
    return user


class _Outbox:
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    def send(self, message):
        if self.fail:
            raise EmailError("servis kapalı")
        self.sent.append(message)


def test_forgot_password_emails_reset_link(client, db_session):
    _user(db_session, "Ayse@Example.com")
    outbox = _Outbox()
    app.dependency_overrides[get_email_service] = lambda: outbox

    resp = client.post("/api/v1/auth/password/forgot", json={"email": "ayse@example.com"})

    assert resp.status_code == 202
    token = db_session.query(PasswordResetToken).one().token
    assert len(outbox.sent) == 1
    sent = outbox.sent[0]
    assert sent.to_email == "Ayse@Example.com"  # kayıtlı adrese gider
    assert f"/sifre-yenile?token={token}" in sent.text
    assert f"token={token}" in sent.html


def test_forgot_password_unknown_email_sends_nothing(client, db_session):
    outbox = _Outbox()
    app.dependency_overrides[get_email_service] = lambda: outbox

    resp = client.post("/api/v1/auth/password/forgot", json={"email": "yok@example.com"})

    assert resp.status_code == 202
    assert outbox.sent == []


def test_forgot_password_same_response_when_email_service_fails(client, db_session):
    _user(db_session)
    app.dependency_overrides[get_email_service] = lambda: _Outbox(fail=True)

    ok_resp = client.post("/api/v1/auth/password/forgot", json={"email": "ayse@example.com"})
    unknown_resp = client.post("/api/v1/auth/password/forgot", json={"email": "yok@example.com"})

    assert ok_resp.status_code == 202
    assert ok_resp.json() == unknown_resp.json()
    # Token yine oluşur; kullanıcı tekrar isteyebilir
    assert db_session.query(PasswordResetToken).count() == 1
