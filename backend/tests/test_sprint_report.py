"""Sprint raporu (sözleşme 11.4 – 11.5).

Gerçek Groq/Gemini'ye istek gitmez: get_sprint_report_llm_service yerine modele giden metni
kaydeden sahte bir servis verilir. Üretilen Word dosyası python-docx ile açılıp kontrol edilir.
"""

import io
from datetime import date, datetime, timezone
from urllib.parse import unquote

import pytest
from docx import Document
from sqlalchemy.orm import Session

from app.core.exceptions import LLMUnavailableException
from app.core.security import create_access_token
from app.main import app
from app.models import Priority, Project, ProjectMember, Sprint, Task, TaskStatus, User
from app.services.llm import (
    LLMResult,
    RateLimiter,
    get_llm_rate_limiter,
    get_sprint_report_llm_service,
)
from app.services.sprint_report import AI_PLACEHOLDER

TODAY = date(2026, 12, 15)

AI_OUTPUT = {
    "summary": "Kısmen ulaşıldı. Giriş ekranı tamamlandı.",
    "open_reasons": "Rapor ekranının testleri sprint sonuna kaldı.",
    "live_env": "Dosya yükleme canlı ortamda düzeltildi.",
    "retro": {
        "went_well": ["Giriş ekranı zamanında bitti."],
        "to_improve": ["Testler sprint sonuna yığıldı."],
        "actions": ["Testleri ekran birleşince başlatmak."],
    },
    "risks": [{"risk": "Açık kalan rapor ekranı", "impact": "5 SP devreder", "mitigation": "İlk iş yapmak"}],
    "next_order": {"start": "Devreden işler kapanır.", "middle": "Yeni ekranlar ilerler.", "end": "Kabul testleri."},
    "demo": "Kullanıcı rapor indirir.",
}


class RecordingLLM:
    def __init__(self, output: dict | None = AI_OUTPUT, fail: bool = False):
        self.output = output
        self.fail = fail
        self.calls = []

    def complete_json(self, system, user, schema):
        self.calls.append({"system": system, "user": user})
        if self.fail:
            raise LLMUnavailableException()
        return LLMResult(provider="groq", data=schema.model_validate(self.output))


def use_llm(**kwargs) -> RecordingLLM:
    fake = RecordingLLM(**kwargs)
    app.dependency_overrides[get_sprint_report_llm_service] = lambda: fake
    return fake


@pytest.fixture(autouse=True)
def frozen_today(monkeypatch):
    monkeypatch.setattr("app.api.v1.sprint_reports.today_utc", lambda: TODAY)


@pytest.fixture(autouse=True)
def limiter():
    limiter = RateLimiter(10)
    app.dependency_overrides[get_llm_rate_limiter] = lambda: limiter
    yield limiter
    app.dependency_overrides.pop(get_llm_rate_limiter, None)
    app.dependency_overrides.pop(get_sprint_report_llm_service, None)


def make_user(db: Session, name: str, email: str, role: str = "EKIP_UYESI") -> tuple[User, dict]:
    user = User(full_name=name, email=email, hashed_password="x", role=role)
    db.add(user)
    db.flush()
    return user, {"Authorization": f"Bearer {create_access_token({'sub': str(user.id)})}"}


def add_task(db, project, sprint, title, status, points, priority=None, parent=None, assignee=None):
    task = Task(
        project_id=project.id, sprint_id=sprint.id if sprint else None, title=title, status=status,
        story_points=points, priority=priority, parent_id=parent.id if parent else None,
        assignee_id=assignee.id if assignee else None,
        completed_at=datetime(2026, 12, 10, tzinfo=timezone.utc) if status == TaskStatus.DONE else None,
    )
    db.add(task)
    db.flush()
    return task


@pytest.fixture
def case(db_session: Session):
    db = db_session
    admin, admin_h = make_user(db, "Sena Gül Kara", "sena@ornek.com", "YONETICI")
    member, member_h = make_user(db, "Aybüke Et", "aybuke@ornek.com")
    outsider, outsider_h = make_user(db, "Dış Kişi", "dis@ornek.com", "YONETICI")
    project = Project(name="LUNO", start_date=date(2026, 11, 1), end_date=date(2027, 1, 31), created_by_id=admin.id)
    other = Project(name="Başka", start_date=date(2026, 11, 1), end_date=date(2027, 1, 31), created_by_id=outsider.id)
    db.add_all([project, other])
    db.flush()
    db.add_all([
        ProjectMember(project_id=project.id, user_id=admin.id, project_role="YONETICI",
                      technical_role="Proje Yöneticisi"),
        ProjectMember(project_id=project.id, user_id=member.id, project_role="EKIP_UYESI",
                      technical_role="Frontend Geliştirici"),
        ProjectMember(project_id=other.id, user_id=outsider.id, project_role="YONETICI"),
    ])
    previous = Sprint(project_id=project.id, name="Sprint 4", start_date=date(2026, 11, 17), end_date=date(2026, 11, 30))
    sprint = Sprint(
        project_id=project.id, name="Sprint 5", goal="Raporlar çalışsın",
        start_date=date(2026, 12, 1), end_date=date(2026, 12, 14), capacity_points=20,
    )
    nxt = Sprint(project_id=project.id, name="Sprint 6", start_date=date(2026, 12, 15), end_date=date(2026, 12, 28))
    db.add_all([previous, sprint, nxt])
    db.flush()

    add_task(db, project, previous, "Eski iş", TaskStatus.DONE, 8)
    login = add_task(db, project, sprint, "Giriş ekranı", TaskStatus.DONE, 5, Priority.YUKSEK, assignee=admin)
    add_task(db, project, None, "Form", TaskStatus.DONE, None, parent=login)
    add_task(db, project, None, "Doğrulama", TaskStatus.DONE, None, parent=login)
    report = add_task(db, project, sprint, "Rapor ekranı", TaskStatus.IN_PROGRESS, 5, Priority.YUKSEK, assignee=member)
    add_task(db, project, None, "Tablo", TaskStatus.DONE, None, parent=report)
    add_task(db, project, None, "Test", TaskStatus.TODO, None, parent=report)
    add_task(db, project, sprint, "Profil", TaskStatus.TODO, 3, Priority.ORTA)
    add_task(db, project, sprint, "Onay bekleyen", TaskStatus.ONAY_BEKLIYOR, 13)
    add_task(db, project, nxt, "Bildirimler", TaskStatus.TODO, 8, Priority.YUKSEK, assignee=member)
    db.commit()
    return {
        "db": db, "sprint": sprint, "next": nxt, "admin": admin, "member": member, "outsider": outsider,
        "h": {"admin": admin_h, "member": member_h, "outsider": outsider_h},
    }


def body(case, **overrides) -> dict:
    ids = [case["admin"].id, case["member"].id]
    data = {
        "meetings": [
            {"type": "SPRINT_PLANNING", "date": "2026-12-01", "participant_ids": ids, "notes": "Kapsam belirlendi"},
            {"type": "SPRINT_REVIEW", "date": "2026-12-14", "participant_ids": ids},
            {"type": "RETROSPECTIVE", "date": "2026-12-14", "participant_ids": [case["admin"].id]},
        ],
        "live_env_note": "",
    }
    data.update(overrides)
    return data


def docx_text(content: bytes) -> tuple[str, list[list[list[str]]]]:
    doc = Document(io.BytesIO(content))
    text = "\n".join(p.text for p in doc.paragraphs)
    tables = [[[c.text for c in row.cells] for row in t.rows] for t in doc.tables]
    return text, tables


def table_with(tables, header_first: str) -> list[list[str]]:
    return next(t for t in tables if t[0][0] == header_first)


def post(client, case, who="admin", **overrides):
    return client.post(f"/api/v1/sprints/{case['sprint'].id}/report", json=body(case, **overrides), headers=case["h"][who])


# --- 11.4 Hazır değerler --------------------------------------------------------------------------


def test_defaults_for_admin(client, case):
    r = client.get(f"/api/v1/sprints/{case['sprint'].id}/report/defaults", headers=case["h"]["admin"])
    assert r.status_code == 200
    data = r.json()
    assert data["prepared_by"] == {"full_name": "Sena Gül Kara", "project_role": "YONETICI"}
    assert [m["full_name"] for m in data["members"]] == ["Sena Gül Kara", "Aybüke Et"]
    ids = [case["admin"].id, case["member"].id]
    assert data["meetings"] == [
        {"type": "SPRINT_PLANNING", "date": "2026-12-01", "participant_ids": ids, "notes": ""},
        {"type": "SPRINT_REVIEW", "date": "2026-12-14", "participant_ids": ids, "notes": ""},
        {"type": "RETROSPECTIVE", "date": "2026-12-14", "participant_ids": ids, "notes": ""},
    ]
    assert data["live_env_note"] == ""


@pytest.mark.parametrize("who, code", [("member", "FORBIDDEN"), ("outsider", "PROJECT_ACCESS_DENIED")])
def test_defaults_permissions(client, case, who, code):
    r = client.get(f"/api/v1/sprints/{case['sprint'].id}/report/defaults", headers=case["h"][who])
    assert r.status_code == 403
    assert r.json()["error"]["code"] == code


def test_defaults_unknown_sprint_and_no_token(client, case):
    assert client.get("/api/v1/sprints/9999/report/defaults", headers=case["h"]["admin"]).json()["error"]["code"] == "SPRINT_NOT_FOUND"
    assert client.get(f"/api/v1/sprints/{case['sprint'].id}/report/defaults").status_code == 401


# --- 11.5 Rapor -------------------------------------------------------------------------------------


def test_report_is_docx_with_computed_tables(client, case):
    llm = use_llm()
    r = post(client, case)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert r.headers["x-report-ai"] == "true"
    disposition = r.headers["content-disposition"]
    assert f'filename="sprint_raporu_{case["sprint"].id}.docx"' in disposition
    assert unquote(disposition.split("filename*=UTF-8''")[1]) == "Sprint 5 raporu.docx"

    text, tables = docx_text(r.content)
    assert "Sprint 5 Raporu" in text and "ara rapor" not in text
    header = dict((row[0], row[1]) for row in table_with(tables, "Alan")[1:])
    assert header["Tarih"] == "1 – 14 Aralık 2026"
    assert header["Süre"] == "2 hafta"
    assert header["Hazırlayan"] == "Sena Gül Kara (Proje yöneticisi)"
    assert header["Ekip"] == "2 kişi"
    assert table_with(tables, "#")[1:] == [
        ["1", "Proje yöneticisi", "Sena Gül Kara"],
        ["2", "Ekip üyesi · Frontend Geliştirici", "Aybüke Et"],
    ]

    stories = table_with(tables, "Kullanıcı hikâyesi")[1:]
    # Onay bekleyen görev rapora girmez; yüksek öncelik önce, bitenler sonra.
    assert stories == [
        ["Rapor ekranı", "Yüksek", "5", "Aybüke Et", "Devam ediyor", "1 / 2"],
        ["Giriş ekranı", "Yüksek", "5", "Sena Gül Kara", "Tamamlandı", "2 / 2"],
        ["Profil", "Orta", "3", "Atanmamış", "Yapılacak", "—"],
    ]
    assert "Planlanan toplam iş yükü 13 story point (Yüksek 10, Orta 3)" in text
    assert "3 hikâyeden 1'i (5 SP) tamamlandı." in text
    assert "Yüksek öncelikli 10 SP'nin 5 SP'si tamamlandı. Açık kalanlar: Rapor ekranı." in text

    metrics = dict((row[0], row[1]) for row in table_with(tables, "Metrik")[1:])
    assert metrics["Planlanan story point"] == "13 SP (kapasite 20 SP)"
    assert metrics["Tamamlanan story point / velocity"] == "5 SP. Önceki sprintler: Sprint 4 için 8 SP"
    assert metrics["Done hikâye sayısı"] == "1 / 3"
    assert metrics["Hikâye alt görev ilerlemesi"] == "3 / 4 alt görev (%75)"
    assert metrics["Görev sayıları"].startswith("1 tamamlandı · 2 tamamlanmadı")

    open_rows = table_with(tables, "İş")[1:]
    assert open_rows == [
        ["Rapor ekranı", "Aybüke Et", "Devam ediyor", "Sprint 6"],
        ["Profil", "Atanmamış", "Yapılacak", "Sprint 6"],
    ]
    meetings = table_with(tables, "Toplantı")[1:]
    assert meetings[0] == ["Sprint toplantısı", "1 Aralık 2026", "Sena Gül Kara, Aybüke Et", "Kapsam belirlendi"]
    assert meetings[2] == ["Retrospektif", "14 Aralık 2026", "Sena Gül Kara", "Aşağıda (bölüm 7)"]

    # Sonraki sprint ve görevleri
    assert "9. Sprint 6 planı" in text
    assert table_with(tables, "Görev")[1:] == [["Rapor ekranı", "5", "1 / 2", "Devam ediyor"], ["Giriş ekranı", "5", "2 / 2", "Tamamlandı"]]
    assert ["Bildirimler", "Yüksek", "8", "Aybüke Et"] in [row for t in tables for row in t]

    # Yapay zekâ metinleri
    assert "Sonuç: Kısmen ulaşıldı. Giriş ekranı tamamlandı." in text
    assert "Testleri ekran birleşince başlatmak." in text
    assert ["Açık kalan rapor ekranı", "5 SP devreder", "İlk iş yapmak"] in table_with(tables, "Risk")
    assert "Sprint başında: Devreden işler kapanır." in text
    assert "Board'daki kart Done durumunda." in text
    # Canlı ortam notu verilmediği için 4.2 yok
    assert "4.2 Canlı ortam" not in text

    sent = llm.calls[0]["user"]
    assert "Rapor ekranı | Yüksek | 5 | Aybüke Et | Devam ediyor | 1/2" in sent
    assert "Onay bekleyen" not in sent
    assert "Sprint 4 8 SP" in sent
    assert "Sonraki sprint: Sprint 6" in sent


def test_live_env_note_goes_to_model_and_report(client, case):
    llm = use_llm()
    r = post(client, case, live_env_note="  dosya yükleme düzeldi  ")
    text, _ = docx_text(r.content)
    assert "4.2 Canlı ortam" in text
    assert "Dosya yükleme canlı ortamda düzeltildi." in text
    assert "Yöneticinin canlı ortam notu: dosya yükleme düzeldi" in llm.calls[0]["user"]


def test_report_without_ai_still_downloads(client, case):
    use_llm(fail=True)
    r = post(client, case, live_env_note="E-posta kapalı")
    assert r.status_code == 200
    assert r.headers["x-report-ai"] == "false"
    text, tables = docx_text(r.content)
    assert AI_PLACEHOLDER in text
    # Koddan gelen tablolar ve sayılar yine doğru
    assert "3 hikâyeden 1'i (5 SP) tamamlandı." in text
    assert table_with(tables, "Kullanıcı hikâyesi")[1][0] == "Rapor ekranı"
    # Not olduğu gibi yazılır
    assert "E-posta kapalı" in text


def test_interim_report_for_unfinished_sprint(client, case, monkeypatch):
    monkeypatch.setattr("app.api.v1.sprint_reports.today_utc", lambda: date(2026, 12, 10))
    use_llm()
    text, _ = docx_text(post(client, case).content)
    assert "Sprint 5 Raporu (ara rapor)" in text
    assert "10 Aralık 2026 tarihindeki durumu" in text


def test_empty_sprint_without_next(client, case):
    db = case["db"]
    lonely = Sprint(project_id=case["sprint"].project_id, name="Sprint 9", start_date=date(2027, 1, 4), end_date=date(2027, 1, 13))
    db.add(lonely)
    db.commit()
    llm = use_llm(output={})
    r = client.post(f"/api/v1/sprints/{lonely.id}/report", json=body(case), headers=case["h"]["admin"])
    assert r.status_code == 200
    text, tables = docx_text(r.content)
    assert "Bu sprinte görev eklenmemiş." in text
    assert "Sonraki sprint henüz oluşturulmadı." in text
    assert "Bu sprintte yüksek öncelikli görev yok." in text
    assert ["Süre", "10 gün"] in table_with(tables, "Alan")
    assert "(sprintte görev yok)" in llm.calls[0]["user"]


@pytest.mark.parametrize("who, code", [("member", "FORBIDDEN"), ("outsider", "PROJECT_ACCESS_DENIED")])
def test_report_permissions(client, case, who, code, limiter):
    llm = use_llm()
    r = post(client, case, who=who)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == code
    assert llm.calls == []


def test_report_unknown_sprint(client, case):
    r = client.post("/api/v1/sprints/9999/report", json=body(case), headers=case["h"]["admin"])
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "SPRINT_NOT_FOUND"


@pytest.mark.parametrize(
    "override",
    [
        {"meetings": []},
        {"live_env_note": "x" * 1001},
    ],
)
def test_report_validation(client, case, override):
    llm = use_llm()
    r = post(client, case, **override)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert llm.calls == []


def test_report_validation_meeting_rules(client, case):
    llm = use_llm()
    data = body(case)
    data["meetings"][2]["type"] = "SPRINT_REVIEW"  # tekrar eden tip
    assert client.post(f"/api/v1/sprints/{case['sprint'].id}/report", json=data, headers=case["h"]["admin"]).status_code == 422
    data = body(case)
    data["meetings"][0]["notes"] = "x" * 501
    assert client.post(f"/api/v1/sprints/{case['sprint'].id}/report", json=data, headers=case["h"]["admin"]).status_code == 422
    data = body(case)
    data["meetings"][0]["participant_ids"] = []
    assert client.post(f"/api/v1/sprints/{case['sprint'].id}/report", json=data, headers=case["h"]["admin"]).status_code == 422
    data = body(case)
    data["meetings"][1]["participant_ids"] = [case["outsider"].id]
    r = client.post(f"/api/v1/sprints/{case['sprint'].id}/report", json=data, headers=case["h"]["admin"])
    assert r.status_code == 422
    assert r.json()["error"]["fields"] == {"participant_ids": "Katılımcılar projenin üyesi olmalıdır."}
    assert llm.calls == []


def test_rate_limit_counts_only_valid_requests(client, case, limiter):
    use_llm()
    limiter.limit = 1
    assert post(client, case, meetings=[]).status_code == 422  # sayılmaz
    assert post(client, case, who="member").status_code == 403  # sayılmaz
    assert post(client, case).status_code == 200
    r = post(client, case)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "RATE_LIMITED"


def test_report_does_not_write_to_db(client, case):
    use_llm()
    db = case["db"]
    before = [(t.id, t.status, t.sprint_id, t.updated_at) for t in db.query(Task).order_by(Task.id)]
    assert post(client, case, live_env_note="not").status_code == 200
    db.expire_all()
    assert [(t.id, t.status, t.sprint_id, t.updated_at) for t in db.query(Task).order_by(Task.id)] == before
