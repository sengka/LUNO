"""Önerilen görevi onaylama ve reddetme (US-031, FR-027 – FR-029; sözleşme 6.8 – 6.9, #340)."""

from datetime import date, datetime, timezone

import pytest

from app.core.security import create_access_token, get_password_hash
from app.models.enums import TaskStatus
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
    admin, admin_headers = _user(db_session, "onay-admin@ornek.com", SystemRole.YONETICI, "Sena")
    member, member_headers = _user(db_session, "onay-uye@ornek.com", SystemRole.EKIP_UYESI, "Esra")
    outsider, outsider_headers = _user(db_session, "onay-yabanci@ornek.com", SystemRole.YONETICI)
    now = datetime.now(timezone.utc)
    project = Project(
        name="Onay Projesi",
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
    parent = Task(
        project_id=project.id,
        title="Ana görev",
        status=TaskStatus.TODO,
        created_by_id=admin.id,
        created_at=now,
        updated_at=now,
    )
    db_session.add(parent)
    db_session.commit()
    db_session.refresh(project)
    db_session.refresh(parent)
    return {
        "db": db_session,
        "project": project,
        "parent": parent,
        "admin": admin,
        "admin_headers": admin_headers,
        "member": member,
        "member_headers": member_headers,
        "outsider_headers": outsider_headers,
    }


def _propose(client, setup, title: str = "Üye önerisi", **fields) -> dict:
    """Ekip üyesi alt görev önerir: durum ONAY_BEKLIYOR olur (FR-026, sözleşme 6.10).

    Ana görev önerisi (6.2) US-030 ile açılacağı için (şu an ekip üyesine 403 dönüyor),
    onay bekleyen görevler bugün bu yoldan oluşur. Onaylama ve reddetme kuralları görevin
    ana görev mi alt görev mi olduğuna bakmaz; ana görev hâli ayrıca test ediliyor
    (test_pending_main_task_can_be_approved).
    """
    payload = {"title": title, **fields}
    resp = client.post(
        f"/api/v1/tasks/{setup['parent'].id}/subtasks",
        json=payload,
        headers=setup["member_headers"],
    )
    assert resp.status_code == 201, resp.json()
    assert resp.json()["status"] == "ONAY_BEKLIYOR"
    return resp.json()


def _notifications(client, headers) -> list[dict]:
    resp = client.get("/api/v1/notifications", headers=headers)
    assert resp.status_code == 200
    return resp.json()["items"]


# --- Onaylama (6.8) ------------------------------------------------------------------


def test_approve_moves_task_to_todo(client, setup):
    """Onaylanan öneri To Do durumuna geçer (FR-028)."""
    task = _propose(client, setup)
    resp = client.post(f"/api/v1/tasks/{task['id']}/approve", headers=setup["admin_headers"])
    assert resp.status_code == 200
    assert resp.json()["status"] == "TODO"
    assert resp.json()["id"] == task["id"]


def test_approve_without_body_works(client, setup):
    task = _propose(client, setup)
    resp = client.post(f"/api/v1/tasks/{task['id']}/approve", headers=setup["admin_headers"])
    assert resp.status_code == 200


def test_approve_can_edit_fields(client, setup):
    """Yönetici onaylarken başlığı, önceliği ve efor puanını düzenleyebilir (FR-027)."""
    task = _propose(client, setup, priority="DUSUK")
    resp = client.post(
        f"/api/v1/tasks/{task['id']}/approve",
        json={"title": "Rapor ekranı", "priority": "ORTA", "story_points": 3},
        headers=setup["admin_headers"],
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "Rapor ekranı"
    assert body["priority"] == "ORTA"
    assert body["story_points"] == 3
    assert body["status"] == "TODO"


def test_approve_keeps_unsent_fields(client, setup):
    task = _propose(client, setup, priority="YUKSEK")
    resp = client.post(
        f"/api/v1/tasks/{task['id']}/approve",
        json={"story_points": 5},
        headers=setup["admin_headers"],
    )
    assert resp.json()["priority"] == "YUKSEK"
    assert resp.json()["title"] == "Üye önerisi"


def test_approve_notifies_proposer(client, setup):
    """Öneren kişiye TASK_APPROVED bildirimi gider (FR-051)."""
    task = _propose(client, setup)
    client.post(f"/api/v1/tasks/{task['id']}/approve", headers=setup["admin_headers"])

    items = _notifications(client, setup["member_headers"])
    approved = [n for n in items if n["type"] == "TASK_APPROVED"]
    assert len(approved) == 1
    assert approved[0]["task_id"] == task["id"]
    assert approved[0]["project_id"] == setup["project"].id
    assert "onayladı" in approved[0]["message"]
    assert approved[0]["is_read"] is False


def test_approve_validates_fields(client, setup):
    task = _propose(client, setup)
    for bad in ({"title": " "}, {"priority": "COK_YUKSEK"}, {"story_points": 4}):
        resp = client.post(
            f"/api/v1/tasks/{task['id']}/approve", json=bad, headers=setup["admin_headers"]
        )
        assert resp.status_code == 422, bad
        assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


# --- Reddetme (6.9) ------------------------------------------------------------------


def test_reject_moves_task_to_rejected(client, setup):
    """Reddedilen öneri REDDEDILDI olarak kaydedilir (FR-029)."""
    task = _propose(client, setup)
    resp = client.post(f"/api/v1/tasks/{task['id']}/reject", headers=setup["admin_headers"])
    assert resp.status_code == 200
    assert resp.json()["status"] == "REDDEDILDI"


def test_reject_with_reason_is_in_notification(client, setup):
    task = _propose(client, setup)
    client.post(
        f"/api/v1/tasks/{task['id']}/reject",
        json={"reason": "Bu iş Sprint 5 kapsamında yapılacak."},
        headers=setup["admin_headers"],
    )

    rejected = [n for n in _notifications(client, setup["member_headers"]) if n["type"] == "TASK_REJECTED"]
    assert len(rejected) == 1
    assert "Sebep: Bu iş Sprint 5 kapsamında yapılacak." in rejected[0]["message"]


def test_reject_without_reason_notifies_without_reason_text(client, setup):
    task = _propose(client, setup)
    client.post(f"/api/v1/tasks/{task['id']}/reject", headers=setup["admin_headers"])

    rejected = [n for n in _notifications(client, setup["member_headers"]) if n["type"] == "TASK_REJECTED"]
    assert len(rejected) == 1
    assert "Sebep" not in rejected[0]["message"]


def test_rejected_task_is_hidden_from_default_subtask_list(client, setup):
    task = _propose(client, setup)
    client.post(f"/api/v1/tasks/{task['id']}/reject", headers=setup["admin_headers"])

    parent_id = setup["parent"].id
    default_list = client.get(
        f"/api/v1/projects/{setup['project'].id}/tasks?parent_id={parent_id}",
        headers=setup["admin_headers"],
    ).json()
    assert [t["id"] for t in default_list["items"]] == []

    filtered = client.get(
        f"/api/v1/projects/{setup['project'].id}/tasks?parent_id={parent_id}&status=REDDEDILDI",
        headers=setup["admin_headers"],
    ).json()
    assert [t["id"] for t in filtered["items"]] == [task["id"]]


# --- Durum ve yetki kuralları --------------------------------------------------------


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_only_pending_tasks_can_be_decided(client, setup, action):
    """Onay beklemeyen görevde 400 TASK_NOT_PENDING (6.8, 6.9)."""
    created = client.post(
        f"/api/v1/projects/{setup['project'].id}/tasks",
        json={"title": "Yöneticinin görevi"},
        headers=setup["admin_headers"],
    ).json()
    assert created["status"] == "TODO"

    resp = client.post(f"/api/v1/tasks/{created['id']}/{action}", headers=setup["admin_headers"])
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "TASK_NOT_PENDING"


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_decision_cannot_be_repeated(client, setup, action):
    task = _propose(client, setup)
    assert client.post(
        f"/api/v1/tasks/{task['id']}/{action}", headers=setup["admin_headers"]
    ).status_code == 200
    again = client.post(f"/api/v1/tasks/{task['id']}/{action}", headers=setup["admin_headers"])
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "TASK_NOT_PENDING"


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_member_cannot_decide(client, setup, action):
    """Ekip üyesi kendi önerisini onaylayamaz veya reddedemez (FR-027)."""
    task = _propose(client, setup)
    resp = client.post(f"/api/v1/tasks/{task['id']}/{action}", headers=setup["member_headers"])
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"
    assert client.get(f"/api/v1/tasks/{task['id']}", headers=setup["admin_headers"]).json()[
        "status"
    ] == "ONAY_BEKLIYOR"


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_outsider_admin_cannot_decide(client, setup, action):
    """Projenin üyesi olmayan yönetici karar veremez (FR-013)."""
    task = _propose(client, setup)
    resp = client.post(f"/api/v1/tasks/{task['id']}/{action}", headers=setup["outsider_headers"])
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "PROJECT_ACCESS_DENIED"


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_missing_task_and_login(client, setup, action):
    assert client.post(f"/api/v1/tasks/9999/{action}", headers=setup["admin_headers"]).status_code == 404
    assert client.post(f"/api/v1/tasks/9999/{action}").status_code == 401


def test_approving_own_proposal_creates_no_notification(client, setup):
    """Yönetici kendi önerdiği görevi onaylarsa kendisine bildirim gitmez."""
    db = setup["db"]
    now = datetime.now(timezone.utc)
    task = Task(
        project_id=setup["project"].id,
        title="Yöneticinin önerisi",
        status=TaskStatus.ONAY_BEKLIYOR,
        created_by_id=setup["admin"].id,
        created_at=now,
        updated_at=now,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    assert client.post(
        f"/api/v1/tasks/{task.id}/approve", headers=setup["admin_headers"]
    ).status_code == 200
    assert _notifications(client, setup["admin_headers"]) == []


def test_pending_main_task_can_be_approved(client, setup):
    """Onay bekleyen ana görev de onaylanabilir (US-030 ana görev önerisini açtığında aynı yol)."""
    db = setup["db"]
    now = datetime.now(timezone.utc)
    task = Task(
        project_id=setup["project"].id,
        title="Onay bekleyen ana görev",
        status=TaskStatus.ONAY_BEKLIYOR,
        created_by_id=setup["member"].id,
        created_at=now,
        updated_at=now,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    resp = client.post(f"/api/v1/tasks/{task.id}/approve", headers=setup["admin_headers"])
    assert resp.status_code == 200
    assert resp.json()["status"] == "TODO"
    assert resp.json()["parent_id"] is None

    approved = [n for n in _notifications(client, setup["member_headers"]) if n["type"] == "TASK_APPROVED"]
    assert len(approved) == 1
