"""İş yükü dağılım önerisi testleri (#366, US-050, FR-076; sözleşme 12.4)."""

from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import Project, ProjectMember, Task, TaskStatus, User


def make_user(db: Session, email: str, name: str, role: str = "EKIP_UYESI"):
    user = User(full_name=name, email=email, hashed_password="x", role=role)
    db.add(user)
    db.flush()
    return user, {"Authorization": f"Bearer {create_access_token({'sub': str(user.id)})}"}


@pytest.fixture
def case(db_session: Session):
    db = db_session
    admin, admin_h = make_user(db, "yonetici@ornek.com", "Sena Yönetici", "YONETICI")
    ayse, _ = make_user(db, "ayse@ornek.com", "Ayşe Yılmaz")
    can, _ = make_user(db, "can@ornek.com", "Can Demir")
    deniz, _ = make_user(db, "deniz@ornek.com", "Deniz Kaya")
    serbest, _ = make_user(db, "serbest@ornek.com", "Serbest Üye")
    project = Project(name="İş yükü", start_date=date(2026, 11, 1), end_date=date(2026, 12, 31))
    other = Project(name="Diğer", start_date=date(2026, 11, 1), end_date=date(2026, 12, 31))
    db.add_all([project, other])
    db.flush()
    db.add_all([
        ProjectMember(project_id=project.id, user_id=admin.id, capacity_points=None),
        ProjectMember(project_id=project.id, user_id=ayse.id, capacity_points=13),
        ProjectMember(project_id=project.id, user_id=can.id, capacity_points=13),
        ProjectMember(project_id=project.id, user_id=deniz.id, capacity_points=8),
        ProjectMember(project_id=project.id, user_id=serbest.id, capacity_points=None),
        ProjectMember(project_id=other.id, user_id=can.id, capacity_points=13),
    ])
    db.commit()
    return {"db": db, "project": project, "other": other, "admin": admin, "ayse": ayse, "can": can,
            "deniz": deniz, "serbest": serbest, "admin_h": admin_h}


def add(case, points, who, status=TaskStatus.TODO, title=None, project="project"):
    task = Task(project_id=case[project].id, title=title or f"{who} {points}", status=status,
                story_points=points, assignee_id=case[who].id if who else None)
    case["db"].add(task)
    case["db"].commit()
    return task


def get(client, case):
    response = client.get(f"/api/v1/projects/{case['project'].id}/workload", headers=case["admin_h"])
    assert response.status_code == 200, response.text
    return response.json()


def moves(body):
    return [(s["task_title"], s["from_user"]["full_name"], s["to_user"]["full_name"]) for s in body["suggestions"]]


def test_no_suggestions_when_nobody_is_over(client, case):
    add(case, 8, "ayse")
    add(case, 5, "ayse")  # 13 / 13: tam eşit, aşım değil
    add(case, 5, "can")
    assert get(client, case)["suggestions"] == []


def test_suggestion_format_matches_contract(client, case):
    task = add(case, 5, "ayse", title="Rapor ekranı")
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    body = get(client, case)
    assert body["suggestions"] == [{
        "task_id": task.id,
        "task_title": "Rapor ekranı",
        "from_user": {"id": case["ayse"].id, "full_name": "Ayşe Yılmaz", "avatar_url": None},
        "to_user": {"id": case["can"].id, "full_name": "Can Demir", "avatar_url": None},
    }]


def test_picks_smallest_task_that_fixes_the_overload(client, case):
    add(case, 8, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, 1, "ayse", title="1 puan")
    add(case, 3, "ayse", title="3 puan")
    add(case, 5, "ayse", title="5 puan")
    # Ayşe 17 / 13 → aşım 4: aşımı kapatan en küçük görev 5 puanlık
    assert moves(get(client, case)) == [("5 puan", "Ayşe Yılmaz", "Can Demir")]


def test_moves_largest_first_until_under_capacity(client, case):
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, 2, "ayse", title="2 puan")
    add(case, 3, "ayse", title="3 puan")
    add(case, 5, "ayse", title="5 puan")
    # Ayşe 23 / 13 → aşım 10; hiçbir görev tek başına yetmez: büyükten küçüğe 5, 3, 2
    body = get(client, case)
    assert [m[0] for m in moves(body)] == ["5 puan", "3 puan", "2 puan"]
    assert all(m[1] == "Ayşe Yılmaz" for m in moves(body))


def test_stops_when_under_capacity(client, case):
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, 1, "ayse", title="a")
    add(case, 1, "ayse", title="b")
    add(case, 1, "ayse", title="c")
    # 16 / 13 → aşım 3, hiçbir görev tek başına kapatmıyor: 1 + 1 + 1
    assert len(get(client, case)["suggestions"]) == 3
    add(case, 2, "ayse", title="d")  # 18 / 13 → aşım 5: 2 + 1 + 1 + 1
    assert [m[0] for m in moves(get(client, case))] == ["d", "a", "b", "c"]


def test_receiver_with_most_room_is_chosen(client, case):
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, 2, "ayse", title="iş")
    add(case, 8, "can")  # Can 8 / 13 → 5 boş; Deniz 0 / 8 → 8 boş
    assert moves(get(client, case)) == [("iş", "Ayşe Yılmaz", "Deniz Kaya")]


def test_receiver_must_stay_within_capacity(client, case):
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, 8, "ayse", title="büyük")
    add(case, 8, "can")   # Can 8 + 8 = 16 > 13
    # Deniz 0 + 8 = 8 = kapasite: tam eşit, uygun
    assert moves(get(client, case)) == [("büyük", "Ayşe Yılmaz", "Deniz Kaya")]


def test_no_receiver_means_no_suggestion(client, case):
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, 13, "ayse", title="çok büyük")
    add(case, 5, "can")
    # Can 5 + 13 = 18 > 13, Deniz 13 > 8; kapasitesi tanımsız üyelere öneri yok
    assert get(client, case)["suggestions"] == []


def test_uncapped_members_never_receive(client, case):
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, 13, "can", status=TaskStatus.IN_PROGRESS)
    add(case, 8, "deniz", status=TaskStatus.IN_PROGRESS)
    add(case, 1, "ayse", title="küçük")
    body = get(client, case)
    assert body["suggestions"] == []
    names = {s["to_user"]["full_name"] for s in body["suggestions"]}
    assert "Serbest Üye" not in names and "Sena Yönetici" not in names


@pytest.mark.parametrize("status", [TaskStatus.IN_PROGRESS, TaskStatus.REVIEW_TESTING])
def test_started_tasks_are_not_moved(client, case, status):
    add(case, 8, "ayse", status=status)
    add(case, 8, "ayse", status=status)
    assert get(client, case)["suggestions"] == []


def test_unpointed_tasks_are_not_moved(client, case):
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, 1, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, None, "ayse", title="puansız")
    assert get(client, case)["suggestions"] == []


def test_done_and_pending_tasks_are_ignored(client, case):
    add(case, 13, "ayse")
    add(case, 13, "ayse", status=TaskStatus.DONE)
    add(case, 13, "ayse", status=TaskStatus.ONAY_BEKLIYOR)
    body = get(client, case)
    assert body["suggestions"] == []
    ayse = next(m for m in body["members"] if m["user"]["id"] == case["ayse"].id)
    assert (ayse["open_points"], ayse["is_over_capacity"]) == (13, False)


def test_other_project_load_is_not_used(client, case):
    add(case, 13, "can", project="other")
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, 5, "ayse", title="iş")
    assert moves(get(client, case)) == [("iş", "Ayşe Yılmaz", "Can Demir")]


def test_suggestions_update_loads_between_givers(client, case):
    """Bir alıcıya önerilen görev, sonraki önerilerde onun yükü sayılır."""
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, 8, "ayse", title="Ayşe 8")
    add(case, 13, "can", status=TaskStatus.IN_PROGRESS)
    add(case, 8, "can", title="Can 8")
    # Deniz 8 puan alabilir; yalnızca bir görev ona gidebilir
    result = moves(get(client, case))
    assert len(result) == 1
    assert result[0][2] == "Deniz Kaya"


def test_most_overloaded_member_goes_first(client, case):
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, 3, "ayse", title="Ayşe 3")        # Ayşe 16 / 13 → aşım 3
    add(case, 13, "can", status=TaskStatus.IN_PROGRESS)
    add(case, 8, "can", title="Can 8")          # Can 21 / 13 → aşım 8
    result = moves(get(client, case))
    assert result[0] == ("Can 8", "Can Demir", "Deniz Kaya")


def test_suggestions_do_not_change_assignments(client, case):
    task = add(case, 5, "ayse")
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    assert get(client, case)["suggestions"]
    case["db"].expire_all()
    assert case["db"].get(Task, task.id).assignee_id == case["ayse"].id


def test_applying_suggestion_with_assign_endpoint_clears_overload(client, case):
    """Önerilen taşıma 6.6 ile kapasite uyarısı vermeden uygulanabilir."""
    add(case, 13, "ayse", status=TaskStatus.IN_PROGRESS)
    add(case, 5, "ayse", title="taşınacak")
    suggestion = get(client, case)["suggestions"][0]
    response = client.patch(f"/api/v1/tasks/{suggestion['task_id']}/assignee", headers=case["admin_h"],
                            json={"assignee_id": suggestion["to_user"]["id"]})
    assert response.status_code == 200, response.text
    body = get(client, case)
    assert body["suggestions"] == []
    assert not any(m["is_over_capacity"] for m in body["members"])
