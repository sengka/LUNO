"""GET /me/today testleri (#291, US-042, FR-069, sözleşme 12.3)."""

from datetime import date, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import Priority, Project, ProjectMember, Task, TaskStatus, User
from app.services.sprints import today_utc

URL = "/api/v1/me/today"
TODAY = today_utc()


def make_user(db: Session, email: str, role: str = "EKIP_UYESI"):
    user = User(full_name=email.split("@")[0].title(), email=email, hashed_password="x", role=role)
    db.add(user)
    db.flush()
    return user, {"Authorization": f"Bearer {create_access_token({'sub': str(user.id)})}"}


def make_project(db: Session, name: str, *members: User) -> Project:
    project = Project(name=name, start_date=date(2026, 1, 1), end_date=date(2027, 12, 31))
    db.add(project)
    db.flush()
    for user in members:
        db.add(ProjectMember(project_id=project.id, user_id=user.id))
    db.flush()
    return project


@pytest.fixture
def case(db_session: Session):
    db = db_session
    me, me_h = make_user(db, "ben@ornek.com")
    other, other_h = make_user(db, "baskasi@ornek.com")
    web = make_project(db, "Web", me, other)
    mobile = make_project(db, "Mobil", me)
    foreign = make_project(db, "Üye olmadığım", other)
    db.commit()
    return {"db": db, "me": me, "other": other, "web": web, "mobile": mobile, "foreign": foreign,
            "h": {"me": me_h, "other": other_h}}


def add(case, days, *, status=TaskStatus.TODO, priority=None, assignee="me", project="web",
        title=None, parent=None):
    db = case["db"]
    task = Task(
        project_id=case[project].id,
        title=title or f"{days} gün",
        status=status,
        priority=priority,
        assignee_id=case[assignee].id if assignee else None,
        due_date=None if days is None else TODAY + timedelta(days=days),
        parent_id=parent.id if parent else None,
    )
    db.add(task)
    db.commit()
    return task


def titles(client, case, who="me"):
    response = client.get(URL, headers=case["h"][who])
    assert response.status_code == 200, response.text
    return [task["title"] for task in response.json()]


def test_requires_login(client):
    assert client.get(URL).status_code == 401


def test_empty_list_when_nothing_urgent(client, case):
    assert titles(client, case) == []


def test_three_day_window_and_overdue(client, case):
    for days in (-10, -1, 0, 1, 2, 3, 4, 7, 30):
        add(case, days)
    assert titles(client, case) == ["-10 gün", "-1 gün", "0 gün", "1 gün", "2 gün", "3 gün"]


def test_undated_tasks_are_not_listed(client, case):
    add(case, None, title="tarihsiz")
    assert titles(client, case) == []


@pytest.mark.parametrize("status,listed", [
    (TaskStatus.TODO, True),
    (TaskStatus.IN_PROGRESS, True),
    (TaskStatus.REVIEW_TESTING, True),
    (TaskStatus.DONE, False),
    (TaskStatus.ONAY_BEKLIYOR, False),
    (TaskStatus.REDDEDILDI, False),
])
def test_status_filter(client, case, status, listed):
    add(case, 1, status=status, title=status.value)
    assert titles(client, case) == ([status.value] if listed else [])


def test_only_my_tasks(client, case):
    add(case, 1, title="benim")
    add(case, 1, assignee="other", title="başkasının")
    add(case, 1, assignee=None, title="atanmamış")
    assert titles(client, case) == ["benim"]
    assert titles(client, case, "other") == ["başkasının"]


def test_tasks_from_all_my_projects(client, case):
    add(case, 2, project="web", title="web")
    add(case, 1, project="mobile", title="mobil")
    assert titles(client, case) == ["mobil", "web"]


def test_tasks_in_projects_i_left_are_not_listed(client, case):
    add(case, 1, project="foreign", title="eski proje")
    assert titles(client, case) == []


def test_same_day_sorted_by_priority(client, case):
    add(case, 1, priority=None, title="önceliksiz")
    add(case, 1, priority=Priority.DUSUK, title="düşük")
    add(case, 1, priority=Priority.YUKSEK, title="yüksek")
    add(case, 1, priority=Priority.ORTA, title="orta")
    add(case, 0, priority=Priority.DUSUK, title="bugün düşük")
    assert titles(client, case) == ["bugün düşük", "yüksek", "orta", "düşük", "önceliksiz"]


def test_date_comes_before_priority(client, case):
    add(case, 2, priority=Priority.YUKSEK, title="2 gün yüksek")
    add(case, -1, priority=Priority.DUSUK, title="gecikmiş düşük")
    assert titles(client, case) == ["gecikmiş düşük", "2 gün yüksek"]


def test_subtasks_assigned_to_me_are_listed(client, case):
    parent = add(case, 10, assignee="other", title="ana görev")
    add(case, 1, parent=parent, title="alt görev")
    assert titles(client, case) == ["alt görev"]


def test_items_are_full_task_objects(client, case):
    task = add(case, 1, status=TaskStatus.IN_PROGRESS, priority=Priority.YUKSEK)
    body = client.get(URL, headers=case["h"]["me"]).json()
    assert len(body) == 1
    item = body[0]
    assert item["id"] == task.id
    assert item["project_id"] == case["web"].id
    assert item["assignee"]["id"] == case["me"].id
    assert item["priority"] == "YUKSEK"
    assert item["due_date"] == (TODAY + timedelta(days=1)).isoformat()
    for field in ("labels", "subtask_count", "risk_level", "comment_count", "file_count", "sprint_id"):
        assert field in item


def test_overdue_task_has_high_risk(client, case):
    add(case, -2)
    assert client.get(URL, headers=case["h"]["me"]).json()[0]["risk_level"] == "YUKSEK"
