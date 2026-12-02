"""Görev arama ve filtreleme (US-034, FR-041; sözleşme 6.1, #343).

Durum, atanan kişi, öncelik, etiket ve metin filtreleri tek tek ve birlikte çalışır;
geçersiz değerler 422 döner.
"""

from datetime import date, datetime, timezone

import pytest

from app.core.security import create_access_token, get_password_hash
from app.models.enums import Priority, TaskStatus
from app.models.label import Label
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.task import Task
from app.models.user import SystemRole, User


def _user(db, email: str, role: SystemRole, full_name: str = "Kullanıcı") -> tuple[User, dict]:
    user = User(
        full_name=full_name,
        email=email,
        hashed_password=get_password_hash("Luno1234"),
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token({"sub": str(user.id), "role": user.role})
    return user, {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def setup(db_session):
    admin, admin_headers = _user(db_session, "filtre-admin@ornek.com", SystemRole.YONETICI)
    member, _ = _user(db_session, "filtre-uye@ornek.com", SystemRole.EKIP_UYESI, "Esra")
    now = datetime.now(timezone.utc)
    project = Project(
        name="Filtre Projesi",
        start_date=date(2026, 11, 1),
        end_date=date(2026, 12, 31),
        created_by_id=admin.id,
        created_at=now,
        updated_at=now,
    )
    db_session.add(project)
    db_session.flush()
    db_session.add_all(
        [
            ProjectMember(project_id=project.id, user_id=admin.id, joined_at=now),
            ProjectMember(project_id=project.id, user_id=member.id, joined_at=now),
        ]
    )
    backend_label = Label(project_id=project.id, name="backend", color="#3A4CA0")
    frontend_label = Label(project_id=project.id, name="frontend", color="#A03A4C")
    db_session.add_all([backend_label, frontend_label])
    db_session.flush()

    def task(title, *, status=TaskStatus.TODO, priority=None, assignee=None, labels=()):
        item = Task(
            project_id=project.id,
            title=title,
            status=status,
            priority=priority,
            assignee_id=assignee.id if assignee else None,
            created_at=now,
            updated_at=now,
        )
        item.labels = list(labels)
        db_session.add(item)
        db_session.flush()
        return item

    tasks = {
        "login": task(
            "Giriş ekranı",
            status=TaskStatus.IN_PROGRESS,
            priority=Priority.YUKSEK,
            assignee=member,
            labels=[frontend_label],
        ),
        "report": task(
            "Rapor API'si",
            status=TaskStatus.TODO,
            priority=Priority.ORTA,
            assignee=admin,
            labels=[backend_label],
        ),
        "archive": task("Arşiv ekranı", status=TaskStatus.DONE, priority=Priority.DUSUK),
        "pending": task("Onay bekleyen iş", status=TaskStatus.ONAY_BEKLIYOR),
        "rejected": task("Reddedilen iş", status=TaskStatus.REDDEDILDI),
        "percent": task("%100 tamamlanma raporu"),
    }
    db_session.commit()
    return {
        "db": db_session,
        "project": project,
        "admin": admin,
        "member": member,
        "admin_headers": admin_headers,
        "labels": {"backend": backend_label, "frontend": frontend_label},
        "tasks": tasks,
    }


def _titles(client, setup, query: str = "") -> list[str]:
    resp = client.get(
        f"/api/v1/projects/{setup['project'].id}/tasks{query}", headers=setup["admin_headers"]
    )
    assert resp.status_code == 200, resp.json()
    return [item["title"] for item in resp.json()["items"]]


# --- Metin arama ---------------------------------------------------------------------


def test_search_matches_partial_title(client, setup):
    assert sorted(_titles(client, setup, "?search=ekran")) == ["Arşiv ekranı", "Giriş ekranı"]


def test_search_is_case_insensitive_and_trimmed(client, setup):
    assert _titles(client, setup, "?search=%20%20GİRİŞ%20%20") == ["Giriş ekranı"]


def test_search_treats_percent_as_plain_text(client, setup):
    """Aramadaki % joker değil düz metindir; yoksa tüm görevler dönerdi."""
    assert _titles(client, setup, "?search=%25100") == ["%100 tamamlanma raporu"]


def test_search_underscore_is_plain_text(client, setup):
    assert _titles(client, setup, "?search=Giri_") == []


def test_blank_search_returns_all_active_tasks(client, setup):
    assert len(_titles(client, setup, "?search=%20")) == 4


# --- Durum filtresi ------------------------------------------------------------------


def test_status_filter_single_and_multiple(client, setup):
    assert _titles(client, setup, "?status=DONE") == ["Arşiv ekranı"]
    assert sorted(_titles(client, setup, "?status=TODO,IN_PROGRESS")) == [
        "%100 tamamlanma raporu",
        "Giriş ekranı",
        "Rapor API'si",
    ]


def test_pending_tasks_are_hidden_by_default(client, setup):
    titles = _titles(client, setup)
    assert "Onay bekleyen iş" not in titles
    assert "Reddedilen iş" not in titles


def test_include_pending_returns_all(client, setup):
    titles = _titles(client, setup, "?include_pending=true")
    assert "Onay bekleyen iş" in titles and "Reddedilen iş" in titles


def test_explicit_pending_status_filter_works_without_include_pending(client, setup):
    """Durum açıkça istenmişse include_pending gerekmez (US-034)."""
    assert _titles(client, setup, "?status=ONAY_BEKLIYOR") == ["Onay bekleyen iş"]
    assert _titles(client, setup, "?status=REDDEDILDI") == ["Reddedilen iş"]


def test_status_filter_is_case_insensitive(client, setup):
    assert _titles(client, setup, "?status=done") == ["Arşiv ekranı"]


def test_invalid_status_returns_validation_error(client, setup):
    resp = client.get(
        f"/api/v1/projects/{setup['project'].id}/tasks?status=BITTI",
        headers=setup["admin_headers"],
    )
    assert resp.status_code == 422
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert "status" in error["fields"]


# --- Öncelik, atanan kişi, etiket ----------------------------------------------------


def test_priority_filter(client, setup):
    assert _titles(client, setup, "?priority=YUKSEK") == ["Giriş ekranı"]
    assert sorted(_titles(client, setup, "?priority=ORTA,YUKSEK")) == [
        "Giriş ekranı",
        "Rapor API'si",
    ]


def test_invalid_priority_returns_validation_error(client, setup):
    resp = client.get(
        f"/api/v1/projects/{setup['project'].id}/tasks?priority=COK_YUKSEK",
        headers=setup["admin_headers"],
    )
    assert resp.status_code == 422
    assert "priority" in resp.json()["error"]["fields"]


def test_assignee_filter(client, setup):
    assert _titles(client, setup, f"?assignee_id={setup['member'].id}") == ["Giriş ekranı"]
    assert _titles(client, setup, f"?assignee_id={setup['admin'].id}") == ["Rapor API'si"]


def test_label_filter(client, setup):
    backend_id = setup["labels"]["backend"].id
    frontend_id = setup["labels"]["frontend"].id
    assert _titles(client, setup, f"?label_id={backend_id}") == ["Rapor API'si"]
    assert _titles(client, setup, f"?label_id={frontend_id}") == ["Giriş ekranı"]


def test_filters_combine_with_and(client, setup):
    member_id = setup["member"].id
    assert _titles(
        client, setup, f"?search=ekran&status=IN_PROGRESS&priority=YUKSEK&assignee_id={member_id}"
    ) == ["Giriş ekranı"]
    # Aynı filtrelerde öncelik uyuşmazsa sonuç boş döner.
    assert (
        _titles(client, setup, f"?search=ekran&status=IN_PROGRESS&priority=DUSUK&assignee_id={member_id}")
        == []
    )


def test_filters_do_not_leak_other_projects(client, setup):
    db = setup["db"]
    other_admin, _ = _user(db, "filtre-diger@ornek.com", SystemRole.YONETICI)
    now = datetime.now(timezone.utc)
    other = Project(
        name="Diğer",
        start_date=date(2026, 11, 1),
        end_date=date(2026, 12, 31),
        created_by_id=other_admin.id,
        created_at=now,
        updated_at=now,
    )
    db.add(other)
    db.flush()
    db.add(
        Task(
            project_id=other.id,
            title="Giriş ekranı (diğer proje)",
            status=TaskStatus.TODO,
            created_at=now,
            updated_at=now,
        )
    )
    db.commit()

    assert _titles(client, setup, "?search=Giriş") == ["Giriş ekranı"]


def test_filters_require_project_membership(client, setup):
    outsider, outsider_headers = _user(
        setup["db"], "filtre-yabanci@ornek.com", SystemRole.EKIP_UYESI
    )
    resp = client.get(
        f"/api/v1/projects/{setup['project'].id}/tasks?search=ekran", headers=outsider_headers
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "PROJECT_ACCESS_DENIED"
