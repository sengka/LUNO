"""Görev bağımlılığı (US-047, FR-040; sözleşme 6.12 ve 7.3, #363)."""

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


def _project(db, admin: User, *members: User, name: str = "Bağımlılık Projesi") -> Project:
    now = datetime.now(timezone.utc)
    project = Project(
        name=name,
        start_date=date(2026, 11, 1),
        end_date=date(2026, 12, 31),
        created_by_id=admin.id,
        created_at=now,
        updated_at=now,
    )
    db.add(project)
    db.flush()
    db.add(ProjectMember(project_id=project.id, user_id=admin.id, joined_at=now))
    for member in members:
        db.add(ProjectMember(project_id=project.id, user_id=member.id, joined_at=now))
    db.commit()
    db.refresh(project)
    return project


def _task(db, project: Project, title: str, *, parent_id=None, dated=False) -> Task:
    now = datetime.now(timezone.utc)
    task = Task(
        project_id=project.id,
        parent_id=parent_id,
        title=title,
        status=TaskStatus.TODO,
        start_date=date(2026, 11, 10) if dated else None,
        due_date=date(2026, 11, 20) if dated else None,
        created_at=now,
        updated_at=now,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@pytest.fixture()
def setup(db_session):
    admin, admin_headers = _user(db_session, "bagimlilik-admin@ornek.com", SystemRole.YONETICI)
    member, member_headers = _user(db_session, "bagimlilik-uye@ornek.com", SystemRole.EKIP_UYESI)
    outsider, outsider_headers = _user(
        db_session, "bagimlilik-yabanci@ornek.com", SystemRole.YONETICI
    )
    project = _project(db_session, admin, member)
    return {
        "db": db_session,
        "project": project,
        "admin_headers": admin_headers,
        "member_headers": member_headers,
        "outsider_headers": outsider_headers,
        "api": "/api/v1",
    }


def _add(client, setup, task_id: int, depends_on_id: int, headers=None):
    return client.post(
        f"/api/v1/tasks/{task_id}/dependencies",
        json={"depends_on_id": depends_on_id},
        headers=headers or setup["admin_headers"],
    )


# --- Bağımlılık ekleme ---------------------------------------------------------------


def test_add_dependency_returns_task_with_depends_on(client, setup):
    """Bağımlılık eklenince 201 ve güncel Task döner (FR-040)."""
    db, project = setup["db"], setup["project"]
    api = _task(db, project, "API")
    screen = _task(db, project, "Ekran")

    resp = _add(client, setup, screen.id, api.id)
    assert resp.status_code == 201
    assert resp.json()["depends_on"] == [api.id]

    detail = client.get(f"/api/v1/tasks/{screen.id}", headers=setup["admin_headers"])
    assert detail.json()["depends_on"] == [api.id]


def test_task_can_depend_on_several_tasks(client, setup):
    db, project = setup["db"], setup["project"]
    first = _task(db, project, "Birinci")
    second = _task(db, project, "İkinci")
    target = _task(db, project, "Hedef")

    _add(client, setup, target.id, first.id)
    resp = _add(client, setup, target.id, second.id)
    assert resp.json()["depends_on"] == sorted([first.id, second.id])


def test_adding_same_dependency_twice_changes_nothing(client, setup):
    db, project = setup["db"], setup["project"]
    api = _task(db, project, "API")
    screen = _task(db, project, "Ekran")

    _add(client, setup, screen.id, api.id)
    again = _add(client, setup, screen.id, api.id)
    assert again.status_code == 201
    assert again.json()["depends_on"] == [api.id]


def test_subtasks_can_have_dependencies(client, setup):
    db, project = setup["db"], setup["project"]
    parent = _task(db, project, "Ana görev")
    first = _task(db, project, "Alt 1", parent_id=parent.id)
    second = _task(db, project, "Alt 2", parent_id=parent.id)

    resp = _add(client, setup, second.id, first.id)
    assert resp.status_code == 201
    assert resp.json()["depends_on"] == [first.id]


# --- Döngü ve proje kuralları --------------------------------------------------------


def test_self_dependency_is_rejected(client, setup):
    task = _task(setup["db"], setup["project"], "Tek görev")
    resp = _add(client, setup, task.id, task.id)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "CIRCULAR_DEPENDENCY"


def test_direct_cycle_is_rejected(client, setup):
    db, project = setup["db"], setup["project"]
    first = _task(db, project, "Birinci")
    second = _task(db, project, "İkinci")

    assert _add(client, setup, second.id, first.id).status_code == 201
    resp = _add(client, setup, first.id, second.id)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "CIRCULAR_DEPENDENCY"


def test_indirect_cycle_is_rejected(client, setup):
    """A → B → C zincirinde C → A bağımlılığı döngü kapatır."""
    db, project = setup["db"], setup["project"]
    a = _task(db, project, "A")
    b = _task(db, project, "B")
    c = _task(db, project, "C")

    assert _add(client, setup, a.id, b.id).status_code == 201
    assert _add(client, setup, b.id, c.id).status_code == 201
    resp = _add(client, setup, c.id, a.id)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "CIRCULAR_DEPENDENCY"
    # Döngü reddedildi, var olan zincir bozulmadı.
    assert client.get(f"/api/v1/tasks/{c.id}", headers=setup["admin_headers"]).json()["depends_on"] == []


def test_diamond_dependency_is_allowed(client, setup):
    """İki görev aynı göreve bağımlı olabilir; bu döngü değildir."""
    db, project = setup["db"], setup["project"]
    base = _task(db, project, "Altyapı")
    left = _task(db, project, "Sol")
    right = _task(db, project, "Sağ")
    top = _task(db, project, "Üst")

    assert _add(client, setup, left.id, base.id).status_code == 201
    assert _add(client, setup, right.id, base.id).status_code == 201
    assert _add(client, setup, top.id, left.id).status_code == 201
    assert _add(client, setup, top.id, right.id).status_code == 201


def test_dependency_across_projects_is_rejected(client, setup):
    db = setup["db"]
    other_admin, _ = _user(db, "bagimlilik-diger@ornek.com", SystemRole.YONETICI)
    other_project = _project(db, other_admin, name="Diğer Proje")
    mine = _task(db, setup["project"], "Benim görevim")
    theirs = _task(db, other_project, "Başka projenin görevi")

    resp = _add(client, setup, mine.id, theirs.id)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "DIFFERENT_PROJECT"


# --- Kaldırma ------------------------------------------------------------------------


def test_remove_dependency(client, setup):
    db, project = setup["db"], setup["project"]
    api = _task(db, project, "API")
    screen = _task(db, project, "Ekran")
    _add(client, setup, screen.id, api.id)

    resp = client.delete(
        f"/api/v1/tasks/{screen.id}/dependencies/{api.id}", headers=setup["admin_headers"]
    )
    assert resp.status_code == 204
    assert client.get(f"/api/v1/tasks/{screen.id}", headers=setup["admin_headers"]).json()[
        "depends_on"
    ] == []


def test_removing_missing_dependency_is_not_an_error(client, setup):
    db, project = setup["db"], setup["project"]
    api = _task(db, project, "API")
    screen = _task(db, project, "Ekran")

    resp = client.delete(
        f"/api/v1/tasks/{screen.id}/dependencies/{api.id}", headers=setup["admin_headers"]
    )
    assert resp.status_code == 204


def test_removing_dependency_keeps_other_dependencies(client, setup):
    db, project = setup["db"], setup["project"]
    first = _task(db, project, "Birinci")
    second = _task(db, project, "İkinci")
    target = _task(db, project, "Hedef")
    _add(client, setup, target.id, first.id)
    _add(client, setup, target.id, second.id)

    client.delete(
        f"/api/v1/tasks/{target.id}/dependencies/{first.id}", headers=setup["admin_headers"]
    )
    assert client.get(f"/api/v1/tasks/{target.id}", headers=setup["admin_headers"]).json()[
        "depends_on"
    ] == [second.id]


def test_deleting_task_removes_its_dependencies(client, setup):
    """Bağımlı olunan görev silinince bağımlılık da kalkar (CASCADE)."""
    db, project = setup["db"], setup["project"]
    api = _task(db, project, "API")
    screen = _task(db, project, "Ekran")
    _add(client, setup, screen.id, api.id)

    assert client.delete(f"/api/v1/tasks/{api.id}", headers=setup["admin_headers"]).status_code == 204
    assert client.get(f"/api/v1/tasks/{screen.id}", headers=setup["admin_headers"]).json()[
        "depends_on"
    ] == []


# --- Yetki ve bulunamayan kayıtlar ---------------------------------------------------


def test_member_cannot_change_dependencies(client, setup):
    db, project = setup["db"], setup["project"]
    api = _task(db, project, "API")
    screen = _task(db, project, "Ekran")

    resp = _add(client, setup, screen.id, api.id, headers=setup["member_headers"])
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"

    delete_resp = client.delete(
        f"/api/v1/tasks/{screen.id}/dependencies/{api.id}", headers=setup["member_headers"]
    )
    assert delete_resp.status_code == 403


def test_outsider_cannot_change_dependencies(client, setup):
    db, project = setup["db"], setup["project"]
    api = _task(db, project, "API")
    screen = _task(db, project, "Ekran")

    resp = _add(client, setup, screen.id, api.id, headers=setup["outsider_headers"])
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "PROJECT_ACCESS_DENIED"


def test_missing_tasks_and_login(client, setup):
    task = _task(setup["db"], setup["project"], "Görev")

    assert _add(client, setup, 9999, task.id).status_code == 404
    missing_target = _add(client, setup, task.id, 9999)
    assert missing_target.status_code == 404
    assert missing_target.json()["error"]["code"] == "TASK_NOT_FOUND"
    assert client.post(f"/api/v1/tasks/{task.id}/dependencies", json={"depends_on_id": 1}).status_code == 401


def test_dependency_body_is_validated(client, setup):
    task = _task(setup["db"], setup["project"], "Görev")
    resp = client.post(
        f"/api/v1/tasks/{task.id}/dependencies", json={}, headers=setup["admin_headers"]
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


# --- Gantt ve liste yanıtları --------------------------------------------------------


def test_gantt_returns_dependencies(client, setup):
    """Gantt şeması bağımlılıkları döner (sözleşme 7.3)."""
    db, project = setup["db"], setup["project"]
    api = _task(db, project, "API", dated=True)
    screen = _task(db, project, "Ekran", dated=True)
    _add(client, setup, screen.id, api.id)

    resp = client.get(f"/api/v1/projects/{project.id}/gantt", headers=setup["admin_headers"])
    assert resp.status_code == 200
    items = {item["task_id"]: item for item in resp.json()["items"]}
    assert items[screen.id]["depends_on"] == [api.id]
    assert items[api.id]["depends_on"] == []


def test_task_list_returns_dependencies(client, setup):
    db, project = setup["db"], setup["project"]
    api = _task(db, project, "API")
    screen = _task(db, project, "Ekran")
    _add(client, setup, screen.id, api.id)

    resp = client.get(f"/api/v1/projects/{project.id}/tasks", headers=setup["admin_headers"])
    items = {item["id"]: item for item in resp.json()["items"]}
    assert items[screen.id]["depends_on"] == [api.id]
