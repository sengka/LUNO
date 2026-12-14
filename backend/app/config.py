import os
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "LUNO"
    API_V1_STR: str = "/api/v1"
    # Varsayılan değer yok: .env veya ortam değişkeninde tanımlı değilse uygulama başlamaz.
    SECRET_KEY: str = Field(min_length=1)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_SECONDS: int = 86400  # 24 hours (NFR-003)
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./luno.db")
    CORS_ORIGINS: str = "http://localhost:5173"
    # Davet bağlantısı bu adresle üretilir: <FRONTEND_URL>/davet/<token> (sözleşme 5.8)
    FRONTEND_URL: str = "http://localhost:5173"
    INVITE_EXPIRE_DAYS: int = 7

    # APScheduler works in the single Render web process. Disable locally unless testing.
    SCHEDULER_ENABLED: bool = False
    SCHEDULER_INTERVAL_SECONDS: int = Field(default=60, ge=5, le=86400)

    # Dosya depolama (US-018, sözleşme 8.1). "local": UPLOAD_DIR klasörü (geliştirme, testler).
    # "supabase": Supabase Storage (canlı ortam; Render'ın diski her deploy'da sıfırlanır).
    STORAGE_BACKEND: Literal["local", "supabase"] = "local"
    UPLOAD_DIR: str = "./uploads"
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_KEY: str = ""
    SUPABASE_BUCKET: str = "luno-files"

    # LLM servis katmanı (US-026, US-045, sözleşme 13). Ana servis Groq, yedek Gemini.
    # Anahtar boşsa o servis kullanılmaz. Anahtarlar yalnızca backend ortamında tutulur.
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"  # #257 denemesi; llama-3.3-70b-versatile 16.08.2026'da kapatıldı
    # Gemini ücretsiz sürümüne gerçek kullanıcı verisi gönderilmez; canlı veriyle çalışırken anahtarı boş bırakın.
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"  # #257 denemesi; 3.5-flash 10 sn sınırına sığmadı
    LLM_TIMEOUT_SECONDS: float = 10.0  # FR-083: 10 saniyede yanıt gelmezse yedek servise geçilir
    LLM_RATE_LIMIT_PER_MINUTE: int = 10
    LLM_MAX_INPUT_CHARS: int = 12000  # #288: modele giden kullanıcı verisinin en fazla uzunluğu (karakter)
    LLM_MAX_OUTPUT_TOKENS: int = 2048  # #288: modelin üretebileceği en fazla token
    # Sprint raporu (sözleşme 11.5) diğer AI özelliklerinden uzun metin yazar; kendi sınırları vardır.
    SPRINT_REPORT_LLM_MAX_OUTPUT_TOKENS: int = 4096
    SPRINT_REPORT_LLM_TIMEOUT_SECONDS: float = 30.0

    # E-posta (US-027; ileride US-036, US-038). "console": gönderilmez, terminale yazılır
    # (geliştirme, testler). "brevo": Brevo HTTP API'si (canlı ortam). Anahtar yalnızca backend'de.
    EMAIL_BACKEND: Literal["console", "disabled", "brevo"] = "console"
    BREVO_API_KEY: str = ""
    EMAIL_FROM: str = ""  # Brevo'da doğrulanmış gönderen adresi
    EMAIL_FROM_NAME: str = "LUNO"
    EMAIL_TIMEOUT_SECONDS: float = 10.0

    @model_validator(mode="after")
    def validate_email_settings(self):
        if self.EMAIL_BACKEND == "brevo":
            missing = [
                name
                for name, value in (("BREVO_API_KEY", self.BREVO_API_KEY), ("EMAIL_FROM", self.EMAIL_FROM))
                if not value.strip()
            ]
            if missing:
                raise ValueError(
                    "EMAIL_BACKEND=brevo için şu ortam değişkenleri gerekli: " + ", ".join(missing)
                )
        return self

    @model_validator(mode="after")
    def validate_storage_settings(self):
        if self.STORAGE_BACKEND == "supabase":
            missing = [
                name
                for name, value in (
                    ("SUPABASE_URL", self.SUPABASE_URL),
                    ("SUPABASE_SERVICE_KEY", self.SUPABASE_SERVICE_KEY),
                    ("SUPABASE_BUCKET", self.SUPABASE_BUCKET),
                )
                if not value.strip()
            ]
            if missing:
                raise ValueError(
                    "STORAGE_BACKEND=supabase için şu ortam değişkenleri gerekli: "
                    + ", ".join(missing)
                )
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    model_config = SettingsConfigDict(env_file=".env", extra="allow")

settings = Settings()
