"""Yedek LLM servisi testleri (US-045, FR-083, sözleşme 13.1, #354).

Kabul kriteri: Birincil servis (Groq) 10 saniye içinde yanıt vermezse istek yedek servise (Gemini)
yönlendirilir. Bu dosya iki şeyi gösterir:
1. 10 saniyelik süre ayarlardan gelir ve Groq'a giden HTTP isteğine gerçekten uygulanır.
2. Groq'un farklı hata türlerinde kullanıcı, uç nokta üzerinden Gemini'nin yanıtını alır
   ("provider": "gemini"); arayüz bu etiketi gösterir (demoda yedeğe geçiş böyle görülür).

Servis katmanındaki ayrıntılı geçiş testleri test_llm_service.py ve test_ai_guard.py'de,
iki servisin de düştüğü ve canlıdaki (Gemini kapalı) 503 durumu test_ai_limits_and_errors.py'dedir.
Gerçek Groq/Gemini'ye istek gitmez.
"""

import httpx
import pytest
from pydantic import BaseModel

from app.config import Settings, settings
from app.main import app
from app.services.llm import (
    GeminiProvider,
    GroqProvider,
    LLMService,
    RateLimiter,
    build_llm_service,
    get_llm_rate_limiter,
    get_llm_service,
)
from tests.test_ai_suggest_points import gemini_says, groq_says, register

GEMINI_REPLY = {"story_points": 3, "reason": "Tek ekran ve tek API."}


class _Points(BaseModel):
    story_points: int
    reason: str


# --- 1. 10 saniyelik süre ----------------------------------------------------------------------

def test_varsayilan_zaman_asimi_10_saniyedir():
    assert Settings.model_fields["LLM_TIMEOUT_SECONDS"].default == 10


def test_uygulamanin_servisi_suresini_ayarlardan_alir(monkeypatch):
    monkeypatch.setattr("app.services.llm.service.settings.LLM_TIMEOUT_SECONDS", 7.5)

    assert build_llm_service().timeout == 7.5


@pytest.mark.parametrize("provider_class, response", [
    (GroqProvider, lambda: groq_says({"story_points": 5, "reason": "r"})),
    (GeminiProvider, lambda: gemini_says({"story_points": 5, "reason": "r"})),
], ids=["groq", "gemini"])
def test_sure_her_saglayicinin_http_istegine_uygulanir(provider_class, response):
    seen = {}

    def handler(request: httpx.Request):
        seen["timeout"] = request.extensions["timeout"]
        return response()(request)

    service = LLMService(
        providers=[provider_class("anahtar", "model", httpx.Client(transport=httpx.MockTransport(handler)))],
        timeout=settings.LLM_TIMEOUT_SECONDS,
    )

    service.complete_json("s", "u", _Points)

    # httpx süreyi bağlantı, okuma, yazma ve havuz için ayrı ayrı uygular; hepsi 10 sn olmalı.
    assert seen["timeout"] == {"connect": 10, "read": 10, "write": 10, "pool": 10}


# --- 2. Uç nokta üzerinden yedeğe geçiş -----------------------------------------------------------

def raises(exc_type):
    def handler(request):
        raise exc_type("sahte hata", request=request)

    return handler


GROQ_FAILURES = {
    "zaman-asimi": raises(httpx.ReadTimeout),
    "baglanti-kurulamadi": raises(httpx.ConnectError),
    "429-limit": lambda r: httpx.Response(429, json={"error": "rate limit"}),
    "500-sunucu-hatasi": lambda r: httpx.Response(500),
    "401-gecersiz-anahtar": lambda r: httpx.Response(401),
    "bozuk-json": lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "bu JSON değil"}}]}),
    "sozlesme-disi-puan": groq_says({"story_points": 4, "reason": "4 geçerli bir puan değil"}),
}

# Geçici hatalarda Groq yedeğe geçmeden bir kez daha denenir (#288); diğerlerinde bir kez.
EXPECTED_GROQ_ATTEMPTS = {"baglanti-kurulamadi": 2, "429-limit": 2}


@pytest.fixture
def admin_task(client, db_session):
    from datetime import date

    from app.models import Project, ProjectMember, Task, TaskStatus

    headers, admin_id = register(client, "yonetici@ornek.com", db_session, "YONETICI")
    project = Project(name="Mobil Uygulama", start_date=date(2026, 10, 1), end_date=date(2026, 12, 31))
    db_session.add(project)
    db_session.flush()
    db_session.add(ProjectMember(project_id=project.id, user_id=admin_id))
    task = Task(project_id=project.id, title="Giriş ekranı", description="Form ve API.", status=TaskStatus.TODO)
    db_session.add(task)
    db_session.commit()

    limiter = RateLimiter(10)
    app.dependency_overrides[get_llm_rate_limiter] = lambda: limiter
    yield headers, f"/api/v1/ai/tasks/{task.id}/suggest-points"
    app.dependency_overrides.pop(get_llm_rate_limiter, None)
    app.dependency_overrides.pop(get_llm_service, None)


@pytest.mark.parametrize("failure", list(GROQ_FAILURES), ids=list(GROQ_FAILURES))
def test_groq_hata_verirse_kullanici_gemini_yanitini_alir(client, admin_task, failure):
    headers, url = admin_task
    calls = {"groq": 0, "gemini": 0}

    def counted(name, handler):
        def wrapper(request):
            calls[name] += 1
            return handler(request)

        return wrapper

    service = LLMService(
        providers=[
            GroqProvider("g", "groq-model", httpx.Client(transport=httpx.MockTransport(counted("groq", GROQ_FAILURES[failure])))),
            GeminiProvider("m", "gemini-model", httpx.Client(transport=httpx.MockTransport(counted("gemini", gemini_says(GEMINI_REPLY))))),
        ],
        timeout=10,
    )
    app.dependency_overrides[get_llm_service] = lambda: service

    response = client.post(url, headers=headers)

    assert response.status_code == 200, response.text
    assert response.json() == {"provider": "gemini", **GEMINI_REPLY}
    assert calls == {"groq": EXPECTED_GROQ_ATTEMPTS.get(failure, 1), "gemini": 1}


def test_groq_yanit_verirse_gemini_ye_hic_gidilmez(client, admin_task):
    headers, url = admin_task
    gemini_calls = []
    service = LLMService(
        providers=[
            GroqProvider("g", "m", httpx.Client(transport=httpx.MockTransport(groq_says({"story_points": 5, "reason": "r"})))),
            GeminiProvider("m", "m", httpx.Client(transport=httpx.MockTransport(lambda r: gemini_calls.append(r) or httpx.Response(500)))),
        ],
        timeout=10,
    )
    app.dependency_overrides[get_llm_service] = lambda: service

    response = client.post(url, headers=headers)

    assert response.json()["provider"] == "groq"
    assert gemini_calls == []
