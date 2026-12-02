"""E-posta gönderme (US-027 şifre sıfırlama; ileride US-036 ve US-038 bildirimleri).

Uç noktalar e-postanın nasıl gönderildiğini bilmez; `get_email_service()` ile gelen nesnenin
`send(EmailMessage)` metodunu kullanır. Hangi yöntemin kullanılacağı `.env` içindeki
EMAIL_BACKEND ayarıyla seçilir:

- "console" : E-posta gönderilmez, terminale yazılır. Yerel geliştirme ve testler için
              (varsayılan); ayar gerektirmez.
- "brevo"   : Brevo HTTP API'si (canlı ortam). BREVO_API_KEY ve EMAIL_FROM gerekir.
              SMTP yerine HTTPS kullanıldığı için barındırma ortamının SMTP portlarına
              bağlı değildir.

API anahtarı yalnızca backend ortamında tutulur; frontend'e, koda veya GitHub'a yazılmaz.
"""

from dataclasses import dataclass
import html
import logging
import sys
from typing import Optional, TextIO

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

BREVO_SEND_URL = "https://api.brevo.com/v3/smtp/email"


class EmailError(Exception):
    """E-posta gönderilemedi (servise ulaşılamadı veya servis hata döndü)."""


@dataclass(frozen=True)
class EmailMessage:
    to_email: str
    subject: str
    text: str
    html: Optional[str] = None
    to_name: Optional[str] = None


class ConsoleEmailService:
    """E-postayı göndermez, terminale yazar (yerel geliştirme ve testler)."""

    def __init__(self, stream: Optional[TextIO] = None):
        self.stream = stream

    def send(self, message: EmailMessage) -> None:
        stream = self.stream or sys.stdout
        print(
            "\n".join(
                [
                    "----- E-posta (gönderilmedi, EMAIL_BACKEND=console) -----",
                    f"Alıcı: {message.to_email}",
                    f"Konu: {message.subject}",
                    "",
                    message.text,
                    "-----------------------------------------------------------",
                ]
            ),
            file=stream,
            flush=True,
        )


class BrevoEmailService:
    """Brevo HTTP API'si ile gönderim (ayrı bir kütüphane gerektirmez, httpx kullanır)."""

    def __init__(
        self,
        api_key: str,
        sender_email: str,
        sender_name: str = "LUNO",
        timeout: float = 10.0,
        client: Optional[httpx.Client] = None,
    ):
        if not api_key or not sender_email:
            raise EmailError("BREVO_API_KEY ve EMAIL_FROM tanımlı olmalı.")
        self.api_key = api_key
        self.sender_email = sender_email
        self.sender_name = sender_name
        self.timeout = timeout
        # Testlerde httpx.MockTransport'lu bir istemci verilir; canlıda her gönderimde yenisi açılır.
        self._client = client

    def _payload(self, message: EmailMessage) -> dict:
        recipient = {"email": message.to_email}
        if message.to_name:
            recipient["name"] = message.to_name
        payload = {
            "sender": {"name": self.sender_name, "email": self.sender_email},
            "to": [recipient],
            "subject": message.subject,
            "textContent": message.text,
        }
        if message.html:
            payload["htmlContent"] = message.html
        return payload

    def send(self, message: EmailMessage) -> None:
        headers = {
            "api-key": self.api_key,
            "accept": "application/json",
            "content-type": "application/json",
        }
        try:
            if self._client is not None:
                response = self._client.post(
                    BREVO_SEND_URL, headers=headers, json=self._payload(message), timeout=self.timeout
                )
            else:
                with httpx.Client() as client:
                    response = client.post(
                        BREVO_SEND_URL, headers=headers, json=self._payload(message), timeout=self.timeout
                    )
        except httpx.HTTPError as exc:
            raise EmailError(f"Brevo'ya ulaşılamadı ({type(exc).__name__}).") from exc
        if response.status_code >= 300:
            # Yanıt gövdesi (alıcı bilgisi içerebilir) hataya eklenmez, yalnızca durum kodu.
            raise EmailError(f"Brevo e-postayı kabul etmedi (HTTP {response.status_code}).")


def get_email_service():
    """FastAPI bağımlılığı. Testlerde `app.dependency_overrides` ile değiştirilebilir."""
    if settings.EMAIL_BACKEND == "brevo":
        return BrevoEmailService(
            settings.BREVO_API_KEY,
            settings.EMAIL_FROM,
            settings.EMAIL_FROM_NAME,
            settings.EMAIL_TIMEOUT_SECONDS,
        )
    return ConsoleEmailService()


def send_email_safely(service, message: EmailMessage) -> bool:
    """Arka planda gönderim için: hata yükseltmez, yalnızca günlüğe yazar.

    Alıcı adresi ve e-posta içeriği (şifre bağlantısı gibi) günlüğe yazılmaz.
    """
    try:
        service.send(message)
        return True
    except Exception as exc:  # noqa: BLE001 - arka plan işi isteği hiçbir durumda bozmamalı
        logger.warning("E-posta gönderilemedi: %s", exc)
        return False


# --- E-posta içerikleri ------------------------------------------------------------------------


def password_reset_email(
    to_email: str, full_name: str, reset_url: str, valid_minutes: int
) -> EmailMessage:
    """Şifre yenileme e-postası (US-027, FR-008; sözleşme 3.7)."""
    text = (
        f"Merhaba {full_name},\n\n"
        "LUNO hesabın için şifre yenileme isteği aldık. Yeni şifreni belirlemek için "
        "aşağıdaki bağlantıyı aç:\n\n"
        f"{reset_url}\n\n"
        f"Bağlantı {valid_minutes} dakika geçerlidir ve yalnızca bir kez kullanılabilir.\n"
        "Bu isteği sen yapmadıysan bu e-postayı yok sayabilirsin; şifren değişmez.\n\n"
        "LUNO"
    )
    safe_name = html.escape(full_name)
    safe_url = html.escape(reset_url, quote=True)
    html_body = (
        f"<p>Merhaba {safe_name},</p>"
        "<p>LUNO hesabın için şifre yenileme isteği aldık. Yeni şifreni belirlemek için "
        "aşağıdaki bağlantıyı aç:</p>"
        f'<p><a href="{safe_url}">Şifremi yenile</a></p>'
        f"<p>Bağlantı {valid_minutes} dakika geçerlidir ve yalnızca bir kez kullanılabilir.</p>"
        "<p>Bu isteği sen yapmadıysan bu e-postayı yok sayabilirsin; şifren değişmez.</p>"
        "<p>LUNO</p>"
    )
    return EmailMessage(
        to_email=to_email,
        to_name=full_name,
        subject="LUNO şifre yenileme bağlantısı",
        text=text,
        html=html_body,
    )
