"""Kapasite kontrolü ve iş yükü testleri (#283, US-025, FR-073; sözleşme 6.6, 12.4).

Kapasite tanımsız üye (US-044, FR-074) test_capacity_undefined.py'de.
"""

from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import Project, ProjectMember, Task, TaskStatus, User
from app.services.capacity import ensure_assignment_capacity, open_points, possessive

CAPACITY = 13


def make_user(db: Session, email: str, name: str, role: str = "EKIP_UYESI"):
    user = User(full_name=name, email=email, hashed_password="x", role=role)
    db.add(user)
    db.flush()
    return user, {"Authorization": f"Bearer {create_access_token({'sub': str(user.id)})}"}


@pytest.fixture
def case(db_session: Session):
    db = db_session
    admin, admin_h = make_user(db, "yonetici@ornek.com", "Sena Yönetici", "YONETICI")
    ayse, ayse_h = make_user(db, "ayse@ornek.com", "Ayşe Yılmaz")
    can, _ = make_user(db, "can@ornek.com", "Can Demir")
    deniz, _ = make_user(db, "deniz@ornek.com", "Deniz Kaya")
    serbest, _ = make_user(db, "serbest@ornek.com", "Serbest Üye")
    outsider_admin, outsider_h = make_user(db, "baska@ornek.com", "Başka Yönetici", "YONETICI")
    project = Project(name="Kapasite", start_date=date(2026, 11, 1), end_date=date(2026, 12, 31))
    other = Project(name="Diğer", start_date=date(2026, 11, 1), end_date=date(2026, 12, 31))
    db.add_all([project, other])
    db.flush()
    db.add_all([
        ProjectMember(project_id=project.id, user_id=admin.id, capacity_points=None),
        ProjectMember(project_id=project.id, user_id=ayse.id, capacity_points=CAPACITY),
        ProjectMember(project_id=project.id, user_id=can.id, capacity_points=CAPACITY),
        ProjectMember(project_id=project.id, user_id=deniz.id, capacity_points=8),
        ProjectMember(project_id=project.id, user_id=serbest.id, capacity_points=None),
        ProjectMember(project_id=other.id, user_id=ayse.id, capacity_points=5),
        ProjectMember(project_id=other.id, user_id=outsider_admin.id),
    ])
    db.commit()
    return {"db": db, "project": project, "other": other, "admin": admin, "ayse": ayse, "can": can,
            "deniz": deniz, "serbest": serbest,
            "h": {"admin": admin_h, "ayse": ayse_h, "outsider": outsider_h}}


def add_task(case, points, assignee=None, status=TaskStatus.TODO, project="project", title=None):
    db = case["db"]
    task = Task(
        project_id=case[project].id, title=title or f"{points} puan", status=status, story_points=points,
        assignee_id=case[assignee].id if assignee else None,
    )
    db.add(task)
    db.commit()
    return task


def assign(client, case, task, who, confirm=False):
    return client.patch(
        f"/api/v1/tasks/{task.id}/assignee", headers=case["h"]["admin"],
        json={"assignee_id": case[who].id if who else None, "confirm_over_capacity": confirm},
    )


# --- Atama (6.6): altında, tam eşitte, üstünde --------------------------------------------


def test_below_capacity_is_assigned(client, case):
    add_task(case, 5, "ayse")
    task = add_task(case, 3)
    response = assign(client, case, task, "ayse")
    assert response.status_code == 200, response.text
    assert response.json()["assignee"]["id"] == case["ayse"].id


def test_exactly_at_capacity_is_assigned(client, case):
    add_task(case, 8, "ayse")
    task = add_task(case, 5)  # 8 + 5 = 13 = kapasite
    response = assign(client, case, task, "ayse")
    assert response.status_code == 200, response.text


def test_over_capacity_returns_409_and_does_not_assign(client, case):
    add_task(case, 8, "ayse")
    add_task(case, 3, "ayse")
    task = add_task(case, 5)  # 11 + 5 = 16 > 13
    response = assign(client, case, task, "ayse")
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "CAPACITY_EXCEEDED"
    assert error["message"] == "Ayşe Yılmaz'ın kapasitesi aşılacak (16 / 13 puan)."
    assert error["fields"] is None
    details = error["details"]
    assert details["user"] == {"id": case["ayse"].id, "full_name": "Ayşe Yılmaz", "avatar_url": None}
    assert (details["current_points"], details["task_points"], details["total_points"],
            details["capacity_points"]) == (11, 5, 16, 13)
    assert isinstance(details["suggested_members"], list)
    case["db"].expire_all()
    assert case["db"].get(Task, task.id).assignee_id is None


def test_confirm_over_capacity_assigns(client, case):
    """Yönetici "Yine de ata" derse aynı istek confirm_over_capacity: true ile gelir."""
    add_task(case, 13, "ayse")
    task = add_task(case, 2)
    assert assign(client, case, task, "ayse").status_code == 409
    response = assign(client, case, task, "ayse", confirm=True)
    assert response.status_code == 200, response.text
    assert response.json()["assignee"]["id"] == case["ayse"].id


def test_one_point_over_is_blocked(client, case):
    add_task(case, 13, "ayse")
    task = add_task(case, 1)
    assert assign(client, case, task, "ayse").status_code == 409


def test_done_pending_and_rejected_tasks_do_not_count(client, case):
    add_task(case, 13, "ayse", status=TaskStatus.DONE)
    add_task(case, 13, "ayse", status=TaskStatus.ONAY_BEKLIYOR)
    add_task(case, 13, "ayse", status=TaskStatus.REDDEDILDI)
    add_task(case, 5, "ayse", status=TaskStatus.REVIEW_TESTING)
    task = add_task(case, 8)
    assert assign(client, case, task, "ayse").status_code == 200


def test_tasks_in_other_projects_do_not_count(client, case):
    add_task(case, 13, "ayse", project="other")
    task = add_task(case, 13)
    assert assign(client, case, task, "ayse").status_code == 200


def test_unpointed_task_counts_as_zero(client, case):
    add_task(case, 13, "ayse")
    add_task(case, None, "ayse")
    task = add_task(case, None)
    assert assign(client, case, task, "ayse").status_code == 200


def test_reassigning_to_same_person_is_not_rechecked(client, case):
    add_task(case, 13, "ayse")
    task = add_task(case, 8, "ayse")  # kapasite zaten aşılmış (21 / 13)
    assert assign(client, case, task, "ayse").status_code == 200


def test_moving_task_between_people_counts_it_once(client, case):
    task = add_task(case, 8, "can")
    add_task(case, 5, "ayse")
    assert assign(client, case, task, "ayse").status_code == 200  # 5 + 8 = 13


def test_unassign_is_never_blocked(client, case):
    add_task(case, 13, "ayse")
    task = add_task(case, 8, "ayse")
    response = assign(client, case, task, None)
    assert response.status_code == 200
    assert response.json()["assignee"] is None


def test_member_without_capacity_is_never_blocked(client, case):
    for _ in range(3):
        add_task(case, 13, "serbest")
    task = add_task(case, 13)
    assert assign(client, case, task, "serbest").status_code == 200


def test_non_member_check_comes_before_capacity(client, case):
    task = add_task(case, 13)
    response = client.patch(f"/api/v1/tasks/{task.id}/assignee", headers=case["h"]["admin"],
                            json={"assignee_id": 999999})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "ASSIGNEE_NOT_MEMBER"


# --- Önerilen üyeler ----------------------------------------------------------------------


def test_suggested_members_fit_the_task(client, case):
    add_task(case, 13, "ayse")
    add_task(case, 8, "can")        # 8 + 3 = 11 ≤ 13 → uygun
    add_task(case, 5, "deniz")
    add_task(case, 1, "deniz")      # 6 + 3 = 9 > 8 → uygun değil
    task = add_task(case, 3)
    details = assign(client, case, task, "ayse").json()["error"]["details"]
    suggested = details["suggested_members"]
    assert [m["user"]["id"] for m in suggested] == [case["can"].id]
    assert suggested[0] == {
        "user": {"id": case["can"].id, "full_name": "Can Demir", "avatar_url": None},
        "total_points": 8,
        "capacity_points": 13,
    }


def test_suggested_members_sorted_by_load_and_skip_uncapped(client, case):
    add_task(case, 13, "ayse")
    add_task(case, 5, "can")
    task = add_task(case, 2)
    suggested = assign(client, case, task, "ayse").json()["error"]["details"]["suggested_members"]
    # Deniz boş (0/8), Can 5/13; kapasitesi tanımsız Sena ve Serbest öneriye girmez
    assert [m["user"]["id"] for m in suggested] == [case["deniz"].id, case["can"].id]


def test_suggested_members_can_be_empty(client, case):
    add_task(case, 13, "ayse")
    add_task(case, 13, "can")
    add_task(case, 8, "deniz")
    task = add_task(case, 5)
    assert assign(client, case, task, "ayse").json()["error"]["details"]["suggested_members"] == []


# --- Görev oluşturma (6.2) ----------------------------------------------------------------


def create(client, case, points, who, confirm=False, url=None):
    url = url or f"/api/v1/projects/{case['project'].id}/tasks"
    return client.post(url, headers=case["h"]["admin"], json={
        "title": "Yeni görev", "story_points": points, "assignee_id": case[who].id,
        "confirm_over_capacity": confirm,
    })


def test_create_task_over_capacity_returns_409_and_creates_nothing(client, case):
    add_task(case, 13, "ayse")
    before = case["db"].query(Task).count()
    response = create(client, case, 2, "ayse")
    assert response.status_code == 409
    details = response.json()["error"]["details"]
    assert (details["current_points"], details["task_points"], details["total_points"]) == (13, 2, 15)
    assert case["db"].query(Task).count() == before


def test_create_task_at_capacity_and_with_confirm(client, case):
    add_task(case, 8, "ayse")
    assert create(client, case, 5, "ayse").status_code == 201
    assert create(client, case, 1, "ayse", confirm=True).status_code == 201


def test_create_subtask_over_capacity_returns_409(client, case):
    parent = add_task(case, 3)
    add_task(case, 13, "ayse")
    response = create(client, case, 1, "ayse", url=f"/api/v1/tasks/{parent.id}/subtasks")
    assert response.status_code == 409


def test_member_suggestion_ignores_assignee_and_is_not_blocked(client, case):
    """Ekip üyesinin önerisinde assignee_id yok sayılır (FR-026); kapasite kontrolü de yapılmaz."""
    add_task(case, 13, "ayse")
    parent = add_task(case, 3)
    response = client.post(f"/api/v1/tasks/{parent.id}/subtasks", headers=case["h"]["ayse"],
                           json={"title": "Öneri", "story_points": 13, "assignee_id": case["ayse"].id})
    assert response.status_code == 201
    assert response.json()["status"] == "ONAY_BEKLIYOR"


# --- Servis fonksiyonları -------------------------------------------------------------------


def test_open_points_helper(case):
    db, project = case["db"], case["project"]
    keep = add_task(case, 5, "ayse")
    add_task(case, 3, "ayse", status=TaskStatus.IN_PROGRESS)
    add_task(case, 8, "ayse", status=TaskStatus.DONE)
    assert open_points(db, project.id, case["ayse"].id) == 8
    assert open_points(db, project.id, case["ayse"].id, exclude_task_id=keep.id) == 3


def test_ensure_assignment_capacity_boundaries(case):
    db, project = case["db"], case["project"]
    add_task(case, 8, "ayse")
    add_task(case, 2, "ayse")       # 10 açık puan
    ensure_assignment_capacity(db, project.id, case["ayse"].id, task_points=3)  # 13: geçer
    ensure_assignment_capacity(db, project.id, case["ayse"].id, True, task_points=13)  # onaylı
    with pytest.raises(Exception) as exc:
        ensure_assignment_capacity(db, project.id, case["ayse"].id, task_points=4)  # 14
    assert exc.value.status_code == 409


# --- İş yükü (12.4) ------------------------------------------------------------------------


def workload(client, case, who="admin", project="project"):
    return client.get(f"/api/v1/projects/{case[project].id}/workload", headers=case["h"][who])


def test_workload_members_below_equal_over(client, case):
    add_task(case, 5, "ayse")
    add_task(case, 8, "ayse")       # Ayşe 13 / 13 → tam eşit
    add_task(case, 8, "can")
    add_task(case, 8, "can")        # Can 16 / 13 → üstünde
    add_task(case, 3, "deniz")      # Deniz 3 / 8 → altında
    add_task(case, 13, "serbest")  # kapasite tanımsız
    response = workload(client, case)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["suggestions"] == []
    members = {m["user"]["id"]: m for m in body["members"]}
    assert set(members) == {case[k].id for k in ("admin", "ayse", "can", "deniz", "serbest")}
    assert (members[case["ayse"].id]["open_points"], members[case["ayse"].id]["capacity_points"],
            members[case["ayse"].id]["is_over_capacity"]) == (13, 13, False)
    assert (members[case["can"].id]["open_points"], members[case["can"].id]["is_over_capacity"]) == (16, True)
    assert (members[case["deniz"].id]["open_points"], members[case["deniz"].id]["is_over_capacity"]) == (3, False)
    serbest = members[case["serbest"].id]
    assert (serbest["open_points"], serbest["capacity_points"], serbest["is_over_capacity"]) == (13, None, False)
    assert members[case["admin"].id]["open_points"] == 0
    assert set(members[case["ayse"].id]["user"]) == {"id", "full_name", "avatar_url"}


def test_workload_counts_only_open_tasks_in_this_project(client, case):
    add_task(case, 5, "ayse", status=TaskStatus.DONE)
    add_task(case, 5, "ayse", status=TaskStatus.ONAY_BEKLIYOR)
    add_task(case, 3, "ayse", status=TaskStatus.IN_PROGRESS)
    add_task(case, None, "ayse")
    add_task(case, 5, "ayse", project="other")
    members = {m["user"]["id"]: m for m in workload(client, case).json()["members"]}
    assert members[case["ayse"].id]["open_points"] == 3


def test_workload_matches_assignment_check(client, case):
    """İş yükü ekranı ile atama uyarısı aynı sayıyı göstermeli."""
    add_task(case, 8, "ayse")
    add_task(case, 5, "ayse", status=TaskStatus.REVIEW_TESTING)
    task = add_task(case, 2)
    current = assign(client, case, task, "ayse").json()["error"]["details"]["current_points"]
    members = {m["user"]["id"]: m for m in workload(client, case).json()["members"]}
    assert members[case["ayse"].id]["open_points"] == current == 13


def test_workload_empty_project_members_have_zero(client, case):
    body = workload(client, case).json()
    assert all(m["open_points"] == 0 and m["is_over_capacity"] is False for m in body["members"])


def test_workload_requires_admin(client, case):
    response = workload(client, case, "ayse")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_workload_requires_membership(client, case):
    response = workload(client, case, "outsider")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PROJECT_ACCESS_DENIED"


def test_workload_missing_project_404(client, case):
    response = client.get("/api/v1/projects/999999/workload", headers=case["h"]["admin"])
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PROJECT_NOT_FOUND"


def test_workload_requires_login(client, case):
    assert client.get(f"/api/v1/projects/{case['project'].id}/workload").status_code == 401


@pytest.mark.parametrize("name,expected", [
    ("Ayşe Yılmaz", "Ayşe Yılmaz'ın"),
    ("Esra Musul", "Esra Musul'un"),
    ("Can Demir", "Can Demir'in"),
    ("Emre Kaan Şensoy", "Emre Kaan Şensoy'un"),
    ("Gizem Tangel", "Gizem Tangel'in"),
    ("Hakan Aydın", "Hakan Aydın'ın"),
    ("Zülal Ertürk", "Zülal Ertürk'ün"),
    ("Esma Otur", "Esma Otur'un"),
    ("Ayşe", "Ayşe'nin"),
    ("Sena Gül Kara", "Sena Gül Kara'nın"),
    ("Ali Koru", "Ali Koru'nun"),
    ("Deniz Kaya Öztürk", "Deniz Kaya Öztürk'ün"),
])
def test_possessive_suffix(name, expected):
    assert possessive(name) == expected
