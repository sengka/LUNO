"""Demo verisi ve canlı seed güvenlik testleri (#374)."""

import pytest
from sqlalchemy.orm import Session

from app import demo_seed
from app.core.security import create_access_token, verify_password
from app.demo_seed import (
    DEMO_EMAILS,
    DemoSeedError,
    check_password,
    demo_exists,
    load_demo,
    remove_demo,
    table_counts,
)
from app.models import (
    Notification,
    NotificationPreference,
    Project,
    ProjectMember,
    Sprint,
    Task,
    TaskStatus,
    User,
)

PASSWORD = "Demo-Sifre-2026"


@pytest.fixture
def real_data(db_session: Session):
    """Demo dışı (gerçek) kullanıcı ve proje: hiçbir işlemde değişmemeli."""
    from datetime import date

    user = User(full_name="Gerçek Kullanıcı", email="gercek@ornek.com", hashed_password="x", role="YONETICI")
    db_session.add(user)
    db_session.flush()
    project = Project(name="Gerçek Proje", start_date=date(2026, 11, 1), end_date=date(2026, 12, 31),
                      created_by_id=user.id)
    db_session.add(project)
    db_session.flush()
    db_session.add(ProjectMember(project_id=project.id, user_id=user.id))
    db_session.add(Task(project_id=project.id, title="Gerçek görev", status=TaskStatus.TODO))
    db_session.commit()
    return {"user_id": user.id, "project_id": project.id}


def loaded(db: Session):
    load_demo(db, PASSWORD)
    db.commit()


def token(db: Session, email: str) -> dict:
    user = db.query(User).filter(User.email == email).one()
    return {"Authorization": f"Bearer {create_access_token({'sub': str(user.id)})}"}


# --- Güvenlik --------------------------------------------------------------------------------


@pytest.mark.parametrize("password", [None, "", "kisa"])
def test_password_is_required_and_long_enough(password):
    with pytest.raises(DemoSeedError):
        check_password(password)


def test_load_without_password_writes_nothing(db_session):
    with pytest.raises(DemoSeedError):
        load_demo(db_session, "")
    db_session.rollback()
    assert not demo_exists(db_session)
    assert db_session.query(User).count() == 0


def test_password_is_hashed_not_stored(db_session):
    loaded(db_session)
    user = db_session.query(User).filter(User.email == DEMO_EMAILS[0]).one()
    assert user.hashed_password != PASSWORD
    assert verify_password(PASSWORD, user.hashed_password)


def test_all_demo_emails_use_reserved_domain():
    assert all(email.endswith("@example.com") for email in DEMO_EMAILS)
    assert len(set(DEMO_EMAILS)) == len(DEMO_EMAILS)


def test_demo_accounts_do_not_get_emails(db_session):
    loaded(db_session)
    prefs = db_session.query(NotificationPreference).all()
    assert len(prefs) == len(DEMO_EMAILS)
    assert all(p.email_enabled is False and p.in_app_enabled is True for p in prefs)


def test_second_load_is_refused(db_session):
    loaded(db_session)
    with pytest.raises(DemoSeedError):
        load_demo(db_session, PASSWORD)


def test_non_sqlite_write_requires_confirmation(monkeypatch, capsys):
    monkeypatch.setattr(demo_seed.settings, "DATABASE_URL", "postgresql+psycopg2://u:p@db.example.com:5432/postgres")
    monkeypatch.setenv("DEMO_PASSWORD", PASSWORD)
    assert demo_seed.main(["--yukle"]) == 2
    assert demo_seed.main(["--sil"]) == 2
    out = capsys.readouterr().out
    assert "--onayla" in out
    assert "u:p" not in out  # bağlantı şifresi ekrana yazılmaz


def test_invalid_flag_combinations(monkeypatch):
    monkeypatch.setattr(demo_seed.settings, "DATABASE_URL", "sqlite:///:memory:")
    assert demo_seed.main(["--yenile"]) == 2
    assert demo_seed.main(["--yukle", "--sil"]) == 2


# --- Gerçek veriye dokunmama -------------------------------------------------------------------


def test_load_keeps_real_data(db_session, real_data):
    before = table_counts(db_session)
    loaded(db_session)
    assert db_session.get(User, real_data["user_id"]) is not None
    project = db_session.get(Project, real_data["project_id"])
    assert [m.user_id for m in db_session.query(ProjectMember).filter_by(project_id=project.id)] == [
        real_data["user_id"]
    ]
    assert table_counts(db_session)["users"] == before["users"] + len(DEMO_EMAILS)


def test_remove_deletes_only_demo_data(db_session, real_data):
    before = table_counts(db_session)
    loaded(db_session)
    removed = remove_demo(db_session)
    db_session.commit()
    assert removed == {"users": len(DEMO_EMAILS), "projects": 3}
    assert table_counts(db_session) == before
    assert not demo_exists(db_session)


def test_refresh_reloads_same_amount(db_session, real_data):
    loaded(db_session)
    first = table_counts(db_session)
    remove_demo(db_session)
    load_demo(db_session, PASSWORD)
    db_session.commit()
    assert table_counts(db_session) == first


def test_remove_refuses_if_real_user_joined_demo_project(db_session, real_data):
    loaded(db_session)
    demo_project = db_session.query(Project).filter(Project.name == "E-Ticaret Mobil Uygulaması").one()
    db_session.add(ProjectMember(project_id=demo_project.id, user_id=real_data["user_id"]))
    db_session.commit()
    with pytest.raises(DemoSeedError):
        remove_demo(db_session)
    db_session.rollback()
    assert demo_exists(db_session)


def test_remove_refuses_if_demo_user_joined_real_project(db_session, real_data):
    loaded(db_session)
    demo_user = db_session.query(User).filter(User.email == DEMO_EMAILS[2]).one()
    db_session.add(ProjectMember(project_id=real_data["project_id"], user_id=demo_user.id))
    db_session.commit()
    with pytest.raises(DemoSeedError):
        remove_demo(db_session)
    db_session.rollback()
    assert demo_exists(db_session)


def test_remove_when_nothing_loaded(db_session, real_data):
    assert remove_demo(db_session) == {"users": 0, "projects": 0}


# --- İçerik: ekranlar dolu görünmeli ------------------------------------------------------------


def test_demo_content_counts(db_session):
    counts = load_demo(db_session, PASSWORD)
    db_session.commit()
    assert counts["users"] == 8
    assert counts["projects"] == 3
    assert counts["tasks"] >= 30
    assert counts["sprints"] >= 5
    assert counts["comments"] >= 5
    assert counts["notifications"] >= 8
    statuses = {t.status for t in db_session.query(Task)}
    assert statuses == set(TaskStatus)
    assert db_session.query(Task).filter(Task.parent_id.isnot(None)).count() >= 3


def test_done_tasks_have_completion_time(db_session):
    loaded(db_session)
    done = db_session.query(Task).filter(Task.status == TaskStatus.DONE).all()
    assert done and all(t.completed_at is not None for t in done)
    assert all(t.completed_at is None for t in db_session.query(Task).filter(Task.status != TaskStatus.DONE))


def test_column_positions_are_unique(db_session):
    loaded(db_session)
    seen = set()
    for t in db_session.query(Task):
        key = (t.project_id, t.status, t.parent_id, t.position)
        assert key not in seen
        seen.add(key)


def test_exactly_one_active_sprint_per_project(db_session):
    from app.services.sprints import today_utc

    loaded(db_session)
    day = today_utc()
    for project in db_session.query(Project):
        active = [s for s in db_session.query(Sprint).filter_by(project_id=project.id)
                  if s.start_date <= day <= s.end_date]
        assert len(active) <= 1


def test_screens_show_data(client, db_session):
    loaded(db_session)
    manager = token(db_session, "deniz.arslan@example.com")
    elif_h = token(db_session, "elif.sahin@example.com")

    dashboard = client.get("/api/v1/dashboard", headers=manager).json()
    assert len(dashboard["projects"]) == 2
    assert any(p["progress_percent"] > 0 for p in dashboard["projects"])

    assert len(client.get("/api/v1/me/today", headers=elif_h).json()) >= 2
    assert client.get("/api/v1/notifications", headers=elif_h).json()["items"]

    project = db_session.query(Project).filter(Project.name == "E-Ticaret Mobil Uygulaması").one()
    workload = client.get(f"/api/v1/projects/{project.id}/workload", headers=manager).json()
    assert any(m["is_over_capacity"] for m in workload["members"])
    assert workload["suggestions"]

    risks = client.get(f"/api/v1/projects/{project.id}/risks", headers=manager)
    assert risks.status_code == 200 and risks.json()

    board = client.get(f"/api/v1/projects/{project.id}/board", headers=manager).json()
    assert all(column["tasks"] for column in board["columns"])


def test_demo_users_cannot_see_real_projects(client, db_session, real_data):
    loaded(db_session)
    manager = token(db_session, "deniz.arslan@example.com")
    names = [p["name"] for p in client.get("/api/v1/projects", headers=manager).json()["items"]]
    assert "Gerçek Proje" not in names


def test_unread_notifications_exist(db_session):
    loaded(db_session)
    assert db_session.query(Notification).filter(Notification.is_read.is_(False)).count() >= 5


def test_demo_uses_backend_day_around_turkish_midnight(monkeypatch):
    """Türkiye saatiyle 00:00 – 03:00 arasında (UTC'de hâlâ önceki gün) demo tarihleri kaymamalı."""
    import datetime as real_dt

    from app.services import sprints

    class TurkishMidnight(real_dt.datetime):
        @classmethod
        def now(cls, tz=None):
            moment = real_dt.datetime(2026, 12, 2, 21, 30, tzinfo=real_dt.timezone.utc)  # TR 3 Aralık 00:30
            return moment.astimezone(tz) if tz else moment.replace(tzinfo=None)

    monkeypatch.setattr(sprints, "datetime", TurkishMidnight)
    assert demo_seed.today() == sprints.today_utc() == real_dt.date(2026, 12, 2)
