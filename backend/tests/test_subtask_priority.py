"""Alt görev önceliği (US-046, FR-039; sözleşme 6.10, 6.4 ve 6.1, #355).

Alt göreve oluşturulurken veya sonradan düzenlenirken Düşük / Orta / Yüksek öncelik
verilebilir; alt görev listesi önceliğe göre sıralanır.
"""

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
    admin, admin_headers = _user(db_session, "altgorev-admin@ornek.com", SystemRole.YONETICI)
    member, member_headers = _user(db_session, "altgorev-uye@ornek.com", SystemRole.EKIP_UYESI)
    now = datetime.now(timezone.utc)
    project = Project(
        name="Alt Görev Projesi",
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
        created_at=now,
        updated_at=now,
    )
    db_session.add(parent)
    db_session.commit()
    db_session.refresh(parent)
    return {
        "db": db_session,
        "project": project,
        "parent": parent,
        "admin_headers": admin_headers,
        "member_headers": member_headers,
    }


@pytest.mark.parametrize("priority", ["DUSUK", "ORTA", "YUKSEK"])
def test_subtask_can_be_created_with_each_priority(client, setup, priority):
    """Alt görev oluşturulurken üç öncelik değeri de atanabilir (FR-039)."""
    resp = client.post(
        f"/api/v1/tasks/{setup['parent'].id}/subtasks",
        json={"title": f"Öncelik {priority}", "priority": priority},
        headers=setup["admin_headers"],
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["priority"] == priority
    assert body["parent_id"] == setup["parent"].id


def test_subtask_priority_is_optional(client, setup):
    resp = client.post(
        f"/api/v1/tasks/{setup['parent'].id}/subtasks",
        json={"title": "Önceliksiz alt görev"},
        headers=setup["admin_headers"],
    )
    assert resp.status_code == 201
    assert resp.json()["priority"] is None


def test_subtask_invalid_priority_is_rejected(client, setup):
    resp = client.post(
        f"/api/v1/tasks/{setup['parent'].id}/subtasks",
        json={"title": "Hatalı öncelik", "priority": "COK_YUKSEK"},
        headers=setup["admin_headers"],
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_member_created_subtask_keeps_priority_while_pending(client, setup):
    """Ekip üyesinin önerdiği alt görev onay beklerken de önceliğini korur (FR-026, FR-039)."""
    resp = client.post(
        f"/api/v1/tasks/{setup['parent'].id}/subtasks",
        json={"title": "Üye önerisi", "priority": "YUKSEK"},
        headers=setup["member_headers"],
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "ONAY_BEKLIYOR"
    assert resp.json()["priority"] == "YUKSEK"


def test_subtask_priority_can_be_updated(client, setup):
    """Alt görevin önceliği 6.4 ile sonradan değiştirilebilir."""
    created = client.post(
        f"/api/v1/tasks/{setup['parent'].id}/subtasks",
        json={"title": "Düzenlenecek", "priority": "DUSUK"},
        headers=setup["admin_headers"],
    ).json()

    resp = client.patch(
        f"/api/v1/tasks/{created['id']}",
        json={"priority": "YUKSEK"},
        headers=setup["admin_headers"],
    )
    assert resp.status_code == 200
    assert resp.json()["priority"] == "YUKSEK"


def test_subtask_list_is_sorted_by_priority(client, setup):
    """Alt görev listesi yüksek öncelikten düşüğe, önceliği olmayan en sonda (US-046)."""
    parent_id = setup["parent"].id
    for title, priority in (
        ("Önceliksiz", None),
        ("Düşük", "DUSUK"),
        ("Yüksek", "YUKSEK"),
        ("Orta", "ORTA"),
    ):
        payload = {"title": title}
        if priority:
            payload["priority"] = priority
        assert (
            client.post(
                f"/api/v1/tasks/{parent_id}/subtasks",
                json=payload,
                headers=setup["admin_headers"],
            ).status_code
            == 201
        )

    resp = client.get(
        f"/api/v1/projects/{setup['project'].id}/tasks?parent_id={parent_id}",
        headers=setup["admin_headers"],
    )
    assert resp.status_code == 200
    assert [t["title"] for t in resp.json()["items"]] == ["Yüksek", "Orta", "Düşük", "Önceliksiz"]


def test_equal_priority_subtasks_keep_creation_order(client, setup):
    parent_id = setup["parent"].id
    for title in ("Birinci", "İkinci", "Üçüncü"):
        client.post(
            f"/api/v1/tasks/{parent_id}/subtasks",
            json={"title": title, "priority": "ORTA"},
            headers=setup["admin_headers"],
        )

    resp = client.get(
        f"/api/v1/projects/{setup['project'].id}/tasks?parent_id={parent_id}",
        headers=setup["admin_headers"],
    )
    assert [t["title"] for t in resp.json()["items"]] == ["Birinci", "İkinci", "Üçüncü"]


def test_main_task_list_order_is_unchanged(client, setup):
    """Ana görev listesi en yeniden eskiye kalır; öncelik sıralaması yalnızca alt görevlerde."""
    project_id = setup["project"].id
    for title, priority in (("Yeni düşük", "DUSUK"), ("En yeni yüksek", "YUKSEK")):
        client.post(
            f"/api/v1/projects/{project_id}/tasks",
            json={"title": title, "priority": priority},
            headers=setup["admin_headers"],
        )

    resp = client.get(f"/api/v1/projects/{project_id}/tasks", headers=setup["admin_headers"])
    assert [t["title"] for t in resp.json()["items"]] == [
        "En yeni yüksek",
        "Yeni düşük",
        "Ana görev",
    ]
