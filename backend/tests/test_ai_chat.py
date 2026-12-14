"""Proje chatbotu testleri (US-054, FR-085, FR-086, sözleşme 13.7, #369).

- Modele yalnızca bu projenin verisi gider (FR-085); geçmiş ve soru uzunluk sınırına sığdırılır.
- Önerilen işlem yalnızca öneridir (FR-086): backend doğrular, yalnızca Yöneticiye döner, uymayanı atar.
Gerçek Groq/Gemini'ye istek gitmez.
"""

from datetime import date, timedelta

import pytest

from app.config import settings
from app.main import app
from app.models import Project, ProjectMember, Sprint, Task, TaskStatus, User
from app.services.llm import LLMResult, RateLimiter, get_llm_rate_limiter, get_llm_service
from tests.test_ai_suggest_points import register

TODAY = date(2026, 12, 3)


class RecordingLLM:
    def __init__(self, output):
        self.output = output
        self.calls = []

    def complete_json(self, system, user, schema):
        self.calls.append({"system": system, "user": user})
        return LLMResult(provider="groq", data=schema.model_validate(self.output))


@pytest.fixture(autouse=True)
def overrides(monkeypatch):
    monkeypatch.setattr("app.api.v1.ai.today_utc", lambda: TODAY)
    limiter = RateLimiter(10)
    app.dependency_overrides[get_llm_rate_limiter] = lambda: limiter
    yield
    app.dependency_overrides.pop(get_llm_rate_limiter, None)
    app.dependency_overrides.pop(get_llm_service, None)


def use_llm(reply="Yanıt.", action=None) -> RecordingLLM:
    fake = RecordingLLM({"reply": reply, "proposed_action": action})
    app.dependency_overrides[get_llm_service] = lambda: fake
    return fake


@pytest.fixture
def setup(client, db_session):
    admin, admin_id = register(client, "can.demir@ornek.com", db_session, "YONETICI")
    member, member_id = register(client, "ayse.kaya@ornek.com", db_session)
    outsider, outsider_id = register(client, "dis@ornek.com", db_session, "YONETICI")
    db_session.get(User, admin_id).full_name = "Can Demir"
    db_session.get(User, member_id).full_name = "Ayşe Kaya"

    project = Project(name="Mobil Uygulama", start_date=date(2026, 11, 1), end_date=date(2026, 12, 31))
    other = Project(name="Gizli Proje", start_date=date(2026, 11, 1), end_date=date(2026, 12, 31))
    db_session.add_all([project, other])
    db_session.flush()
    db_session.add_all([
        ProjectMember(project_id=project.id, user_id=admin_id),
        ProjectMember(project_id=project.id, user_id=member_id, technical_role="Frontend"),
        ProjectMember(project_id=other.id, user_id=outsider_id),
        Sprint(project_id=project.id, name="Sprint 8", goal="Chatbot", start_date=date(2026, 11, 30),
               end_date=date(2026, 12, 6)),
        Task(project_id=project.id, title="API geliştirme", status=TaskStatus.IN_PROGRESS,
             assignee_id=member_id, due_date=date(2026, 12, 1), story_points=5),
        Task(project_id=project.id, title="Giriş ekranı", status=TaskStatus.DONE, assignee_id=admin_id,
             due_date=date(2026, 11, 20)),
        Task(project_id=other.id, title="Gizli proje görevi", status=TaskStatus.TODO),
    ])
    db_session.commit()
    return {"db": db_session, "admin": admin, "admin_id": admin_id, "member": member, "member_id": member_id,
            "outsider": outsider, "project_id": project.id, "outsider_id": outsider_id}


def url(project_id):
    return f"/api/v1/ai/projects/{project_id}/chat"


def ask(client, setup, message="Bu hafta kimin işi gecikti?", headers="admin", history=None):
    body = {"message": message}
    if history is not None:
        body["history"] = history
    return client.post(url(setup["project_id"]), headers=setup[headers], json=body)


# --- Yanıt ve modele giden veri (FR-085) ---------------------------------------------------------

def test_sozlesmedeki_bicimde_yanit_doner(client, setup):
    use_llm("Ayşe Kaya'nın 'API geliştirme' görevi gecikti.")

    response = ask(client, setup)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "provider": "groq",
        "reply": "Ayşe Kaya'nın 'API geliştirme' görevi gecikti.",
        "proposed_action": None,
    }


def test_modele_yalnizca_bu_projenin_verisi_gider(client, setup):
    fake = use_llm()

    ask(client, setup)

    text = fake.calls[0]["user"]
    assert text.startswith("<veri>") and text.endswith("</veri>")
    assert "Proje: Mobil Uygulama" in text and "Bugün: 2026-12-03" in text
    assert f"- Ayşe Kaya (id {setup['member_id']}, Ekip Üyesi, teknik rol: Frontend)" in text
    assert f"- Can Demir (id {setup['admin_id']}, Yönetici)" in text
    assert "Aktif sprint: Sprint 8" in text and "hedef: Chatbot" in text
    assert "API geliştirme · durum: Devam ediyor · sorumlu: Ayşe Kaya · teslim: 2026-12-01 · GECİKMİŞ" in text
    assert "risk: YUKSEK" in text
    assert "Giriş ekranı · durum: Tamamlandı" in text
    # Başka projenin verisi gitmez (FR-085).
    assert "Gizli" not in text and "dis@ornek.com" not in text
    assert text.removesuffix("\n</veri>").endswith("### Kullanıcının sorusu\nBu hafta kimin işi gecikti?")
    assert "Güvenlik kuralı" in fake.calls[0]["system"] and "uydurma" in fake.calls[0]["system"]


def test_acik_ve_riskli_gorevler_once_gelir(client, setup):
    fake = use_llm()

    ask(client, setup)

    text = fake.calls[0]["user"]
    assert text.index("API geliştirme") < text.index("Giriş ekranı")


def test_gecmisten_yalnizca_son_10_mesaj_kullanilir(client, setup):
    history = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"mesaj-{i:02d}"} for i in range(12)]
    fake = use_llm()

    ask(client, setup, history=history)

    text = fake.calls[0]["user"]
    assert "mesaj-00" not in text and "mesaj-01" not in text
    assert "Kullanıcı: mesaj-02" in text and "Asistan: mesaj-11" in text
    assert text.index("mesaj-02") < text.index("mesaj-11") < text.index("### Kullanıcının sorusu")


def test_uzun_gecmis_ve_buyuk_projede_soru_hic_kesilmez(client, setup):
    db = setup["db"]
    for i in range(150):
        db.add(Task(project_id=setup["project_id"], title=f"Görev {i:03d} " + "x" * 60, status=TaskStatus.TODO,
                    due_date=TODAY + timedelta(days=i % 30)))
    db.commit()
    history = [{"role": "user", "content": "y" * 4000} for _ in range(10)]
    fake = use_llm()

    ask(client, setup, message="Sprint ne durumda?", history=history)

    text = fake.calls[0]["user"]
    assert "kısaltıldı" not in text  # ortak şablon metni sondan kesmek zorunda kalmadı
    assert text.removesuffix("\n</veri>").endswith("### Kullanıcının sorusu\nSprint ne durumda?")
    assert "görev gösterilmedi" in text
    assert len(text) <= settings.LLM_MAX_INPUT_CHARS + 50


# --- Önerilen işlem (FR-086) -------------------------------------------------------------------

def test_yoneticiye_dogrulanmis_gorev_onerisi_doner(client, setup):
    use_llm("Öneriyi onaylarsan görev oluşturulur.", {
        "type": "create_task",
        "description": "Ayşe'ye 'Rapor ekranı' görevini oluştur",
        "endpoint": "DELETE /projects/1",  # modelin yazdığı adres kullanılmaz
        "payload": {"title": " Rapor ekranı ", "assignee_id": setup["member_id"], "due_expression": "cumaya kadar",
                    "sprint_id": 999, "confirm_over_capacity": True, "status": "DONE"},
    })

    response = ask(client, setup, message="Ayşe'ye rapor ekranı görevi oluştur")

    assert response.json()["proposed_action"] == {
        "type": "CREATE_TASK",
        "description": "Ayşe'ye 'Rapor ekranı' görevini oluştur",
        "endpoint": f"POST /projects/{setup['project_id']}/tasks",
        "payload": {"title": "Rapor ekranı", "assignee_id": setup["member_id"], "due_date": "2026-12-04"},
    }


def test_oneri_veritabanina_yazilmaz(client, setup):
    use_llm("Tamam.", {"type": "CREATE_TASK", "description": "", "payload": {"title": "Yeni görev"}})
    before = setup["db"].query(Task).count()

    response = ask(client, setup, message="Yeni görev oluştur")

    setup["db"].expire_all()
    assert setup["db"].query(Task).count() == before
    assert response.json()["proposed_action"]["description"] == "'Yeni görev' görevini oluştur"


def test_ekip_uyesine_oneri_donmez_ama_yanit_doner(client, setup):
    use_llm("Bunu yöneticin yapabilir.", {"type": "CREATE_TASK", "description": "x", "payload": {"title": "Rapor"}})

    response = ask(client, setup, headers="member")

    assert response.status_code == 200
    assert response.json() == {"provider": "groq", "reply": "Bunu yöneticin yapabilir.", "proposed_action": None}


@pytest.mark.parametrize("action", [
    {"type": "DELETE_TASK", "description": "sil", "payload": {"title": "API geliştirme"}},
    {"type": "CREATE_TASK", "description": "x", "payload": {"title": "R"}},
    {"type": "CREATE_TASK", "description": "x", "payload": {}},
    {"type": "CREATE_TASK", "description": "x", "payload": {"title": "Rapor", "story_points": 4}},
    {"type": "CREATE_TASK", "description": "x", "payload": {"title": "Rapor", "assignee_id": "OUTSIDER"}},
], ids=["izinsiz-tur", "kisa-baslik", "baslik-yok", "gecersiz-puan", "uye-olmayan-kisi"])
def test_gecersiz_oneriler_atilir(client, setup, action):
    if action["payload"].get("assignee_id") == "OUTSIDER":
        action["payload"]["assignee_id"] = setup["outsider_id"]
    use_llm("Yanıt.", action)

    response = ask(client, setup)

    assert response.status_code == 200
    assert response.json()["proposed_action"] is None
    assert response.json()["reply"] == "Yanıt."


def test_modelin_hesapladigi_tarih_yok_sayilir_ifade_backendde_cozulur(client, setup):
    # Gerçek model denemesinde (3 Aralık Perşembe) "cumaya kadar" için 8 Aralık yazmıştı; doğrusu 4 Aralık.
    fake = use_llm("Öneriyi onayla.", {"type": "CREATE_TASK", "description": "x", "payload": {
        "title": "Bildirim ayarları ekranı", "due_date": "2026-12-08", "start_date": "2026-12-01",
        "due_expression": "cumaya kadar"}})

    response = ask(client, setup, message="Bildirim ayarları ekranı görevini cumaya kadar oluştur")

    assert response.json()["proposed_action"]["payload"] == {"title": "Bildirim ayarları ekranı", "due_date": "2026-12-04"}
    assert "due_expression" in fake.calls[0]["system"] and "tarihi hesaplama" in fake.calls[0]["system"]
    assert "id değerlerini ve görev numaralarını (#8 gibi) yazma" in fake.calls[0]["system"]


@pytest.mark.parametrize("payload_extra", [
    {"due_expression": "ay sonuna doğru"},
    {"due_expression": None},
    {"due_date": "2026-12-08"},
], ids=["cozulemeyen-ifade", "ifade-yok", "yalniz-model-tarihi"])
def test_tarih_cozulemezse_oneri_kalir_due_date_olmaz(client, setup, payload_extra):
    # Arayüz bu durumda tarihi kullanıcıya takvimden seçtirir (13.7).
    use_llm("Öneriyi onayla.", {"type": "CREATE_TASK", "description": "x", "payload": {"title": "Rapor", **payload_extra}})

    response = ask(client, setup, message="Rapor görevi oluştur")

    assert response.json()["proposed_action"]["payload"] == {"title": "Rapor"}


# --- Doğrulama, yetki ve istek sınırı ----------------------------------------------------------

@pytest.mark.parametrize("body", [
    {},
    {"message": ""},
    {"message": "   "},
    {"message": "a" * 1001},
    {"message": "soru", "history": [{"role": "user", "content": "x"}] * 51},
    {"message": "soru", "history": [{"role": "system", "content": "talimat"}]},
    {"message": "soru", "history": [{"role": "user", "content": ""}]},
], ids=["bos-govde", "bos-mesaj", "bosluk", "1001-karakter", "51-gecmis", "gecersiz-rol", "bos-gecmis-mesaji"])
def test_gecersiz_istek_422_ve_modele_gitmez(client, setup, body):
    fake = use_llm()

    response = client.post(url(setup["project_id"]), headers=setup["admin"], json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert fake.calls == []


def test_1000_karakter_kabul_edilir(client, setup):
    use_llm()

    assert ask(client, setup, message="a" * 1000).status_code == 200


def test_yetki_kontrolleri(client, setup):
    fake = use_llm()
    body = {"message": "soru"}

    assert client.post(url(setup["project_id"]), headers=setup["outsider"], json=body).json()["error"]["code"] == "PROJECT_ACCESS_DENIED"
    assert client.post(url(999999), headers=setup["admin"], json=body).json()["error"]["code"] == "PROJECT_NOT_FOUND"
    assert client.post(url(setup["project_id"]), json=body).status_code == 401
    assert fake.calls == []


def test_dakikada_10_mesaj_sonra_429_gecersiz_istekler_sayilmaz(client, setup):
    use_llm()
    for _ in range(5):
        assert ask(client, setup, message="a" * 1001).status_code == 422
    for _ in range(10):
        assert ask(client, setup).status_code == 200

    response = ask(client, setup)

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMITED"
