"""Kanban sütunu içi sıralama (#188, #346; US-015, FR-042, FR-043; sözleşme 6.5 ve 7.1)."""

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
    admin, admin_headers = _user(db_session, "sira-admin@ornek.com", SystemRole.YONETICI)
    member, member_headers = _user(db_session, "sira-uye@ornek.com", SystemRole.EKIP_UYESI)
    now = datetime.now(timezone.utc)
    project = Project(
        name="Sıra Projesi",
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
    db_session.commit()
    db_session.refresh(project)
    return {
        "db": db_session,
        "project": project,
        "admin": admin,
        "member": member,
        "admin_headers": admin_headers,
        "member_headers": member_headers,
    }


def _create(client, setup, title: str) -> dict:
    resp = client.post(
        f"/api/v1/projects/{setup['project'].id}/tasks",
        json={"title": title},
        headers=setup["admin_headers"],
    )
    assert resp.status_code == 201, resp.json()
    return resp.json()


def _column(client, setup, status: str = "TODO") -> list[str]:
    resp = client.get(
        f"/api/v1/projects/{setup['project'].id}/board", headers=setup["admin_headers"]
    )
    assert resp.status_code == 200
    column = next(c for c in resp.json()["columns"] if c["status"] == status)
    return [task["title"] for task in column["tasks"]]


def _move(client, setup, task_id: int, status: str, position=None, headers=None):
    payload = {"status": status}
    if position is not None:
        payload["position"] = position
    return client.patch(
        f"/api/v1/tasks/{task_id}/status", json=payload, headers=headers or setup["admin_headers"]
    )


# --- Sıra alanı ----------------------------------------------------------------------


def test_new_tasks_are_appended_to_column(client, setup):
    """Yeni görev sütunun sonuna eklenir; position 0'dan artar (#188)."""
    first = _create(client, setup, "Birinci")
    second = _create(client, setup, "İkinci")
    third = _create(client, setup, "Üçüncü")

    assert [first["position"], second["position"], third["position"]] == [0, 1, 2]
    assert _column(client, setup) == ["Birinci", "İkinci", "Üçüncü"]


def test_task_response_includes_position(client, setup):
    task = _create(client, setup, "Görev")
    detail = client.get(f"/api/v1/tasks/{task['id']}", headers=setup["admin_headers"])
    assert detail.json()["position"] == 0


# --- Sütun içi sıralama (6.5 + position) ---------------------------------------------


def test_move_card_to_top_of_same_column(client, setup):
    first = _create(client, setup, "Birinci")
    _create(client, setup, "İkinci")
    third = _create(client, setup, "Üçüncü")

    resp = _move(client, setup, third["id"], "TODO", position=0)
    assert resp.status_code == 200
    assert resp.json()["position"] == 0
    assert _column(client, setup) == ["Üçüncü", "Birinci", "İkinci"]
    # Diğer kartların sırası sıkıştırılır, boşluk kalmaz.
    assert client.get(f"/api/v1/tasks/{first['id']}", headers=setup["admin_headers"]).json()[
        "position"
    ] == 1


def test_move_card_to_middle_and_end(client, setup):
    first = _create(client, setup, "Birinci")
    _create(client, setup, "İkinci")
    _create(client, setup, "Üçüncü")

    _move(client, setup, first["id"], "TODO", position=1)
    assert _column(client, setup) == ["İkinci", "Birinci", "Üçüncü"]

    _move(client, setup, first["id"], "TODO", position=2)
    assert _column(client, setup) == ["İkinci", "Üçüncü", "Birinci"]


def test_position_beyond_column_size_puts_card_last(client, setup):
    """Sütundaki görev sayısından büyük sıra, sona yerleştirme sayılır."""
    first = _create(client, setup, "Birinci")
    _create(client, setup, "İkinci")

    resp = _move(client, setup, first["id"], "TODO", position=99)
    assert resp.status_code == 200
    assert _column(client, setup) == ["İkinci", "Birinci"]


def test_negative_position_is_rejected(client, setup):
    task = _create(client, setup, "Görev")
    resp = _move(client, setup, task["id"], "TODO", position=-1)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_move_between_columns_keeps_order_dense(client, setup):
    first = _create(client, setup, "Birinci")
    second = _create(client, setup, "İkinci")
    third = _create(client, setup, "Üçüncü")

    assert _move(client, setup, second["id"], "IN_PROGRESS").status_code == 200
    assert _column(client, setup) == ["Birinci", "Üçüncü"]
    assert _column(client, setup, "IN_PROGRESS") == ["İkinci"]
    # Eski sütundaki sıralar 0, 1 olarak sıkıştırılır.
    positions = [
        client.get(f"/api/v1/tasks/{task['id']}", headers=setup["admin_headers"]).json()["position"]
        for task in (first, third)
    ]
    assert positions == [0, 1]


def test_move_into_specific_position_of_another_column(client, setup):
    first = _create(client, setup, "Birinci")
    second = _create(client, setup, "İkinci")
    third = _create(client, setup, "Üçüncü")

    _move(client, setup, first["id"], "IN_PROGRESS")
    _move(client, setup, second["id"], "IN_PROGRESS")
    _move(client, setup, third["id"], "IN_PROGRESS", position=1)

    assert _column(client, setup, "IN_PROGRESS") == ["Birinci", "Üçüncü", "İkinci"]
    assert _column(client, setup) == []


def test_status_change_without_position_appends(client, setup):
    first = _create(client, setup, "Birinci")
    second = _create(client, setup, "İkinci")

    _move(client, setup, first["id"], "DONE")
    _move(client, setup, second["id"], "DONE")
    assert _column(client, setup, "DONE") == ["Birinci", "İkinci"]


def test_done_transition_still_sets_completion(client, setup):
    """Sıra desteği eklendi diye DONE'a geçişte tamamlanma zamanı kaybolmaz (#241)."""
    task = _create(client, setup, "Görev")
    resp = _move(client, setup, task["id"], "DONE", position=0)
    assert resp.status_code == 200
    assert resp.json()["status"] == "DONE"
    stored = setup["db"].get(Task, task["id"])
    assert stored.completed_at is not None

    back = _move(client, setup, task["id"], "IN_PROGRESS")
    assert back.status_code == 200
    setup["db"].refresh(stored)
    assert stored.completed_at is None


def test_assignee_can_reorder_own_task(client, setup):
    """Sürükle-bırak yetkisi 6.5 ile aynı: görevin sahibi de sırayı değiştirebilir."""
    first = _create(client, setup, "Birinci")
    second = _create(client, setup, "İkinci")
    assert client.patch(
        f"/api/v1/tasks/{second['id']}/assignee",
        json={"assignee_id": setup["member"].id},
        headers=setup["admin_headers"],
    ).status_code == 200

    resp = _move(client, setup, second["id"], "TODO", position=0, headers=setup["member_headers"])
    assert resp.status_code == 200
    assert _column(client, setup) == ["İkinci", "Birinci"]

    # Kendisine atanmamış kartı taşıyamaz (FR-034).
    denied = _move(client, setup, first["id"], "TODO", position=0, headers=setup["member_headers"])
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "NOT_TASK_ASSIGNEE"


def test_columns_are_ordered_independently(client, setup):
    first = _create(client, setup, "Birinci")
    second = _create(client, setup, "İkinci")
    _move(client, setup, first["id"], "IN_PROGRESS")

    detail_first = client.get(f"/api/v1/tasks/{first['id']}", headers=setup["admin_headers"]).json()
    detail_second = client.get(f"/api/v1/tasks/{second['id']}", headers=setup["admin_headers"]).json()
    assert detail_first["position"] == 0
    assert detail_second["position"] == 0


def test_subtasks_have_their_own_order(client, setup):
    """Alt görevler kendi grubunda sıralanır, ana görev sütununu etkilemez."""
    parent = _create(client, setup, "Ana görev")
    subtask = client.post(
        f"/api/v1/tasks/{parent['id']}/subtasks",
        json={"title": "Alt görev"},
        headers=setup["admin_headers"],
    ).json()

    assert subtask["position"] == 0
    assert parent["position"] == 0
    assert _column(client, setup) == ["Ana görev"]


def test_pending_tasks_do_not_shift_board_order(client, setup):
    """Onay bekleyen görev kendi sütununda durur; onaylanınca TODO'nun sonuna gelir."""
    _create(client, setup, "Birinci")
    parent = _create(client, setup, "Ana görev")
    pending = client.post(
        f"/api/v1/tasks/{parent['id']}/subtasks",
        json={"title": "Üye önerisi"},
        headers=setup["member_headers"],
    ).json()
    assert pending["status"] == "ONAY_BEKLIYOR"
    assert _column(client, setup) == ["Birinci", "Ana görev"]

    approved = client.post(
        f"/api/v1/tasks/{pending['id']}/approve", headers=setup["admin_headers"]
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "TODO"
    # Alt görev olduğu için pano sütununa girmez, kendi grubunda sıra alır.
    assert _column(client, setup) == ["Birinci", "Ana görev"]
    assert approved.json()["position"] == 0
