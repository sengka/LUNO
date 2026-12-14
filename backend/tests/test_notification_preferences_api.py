"""US-036: tercihler API'si ve görev atama e-postaları."""

from datetime import date, datetime, timezone

from app.core.security import create_access_token
from app.main import app
from app.models.notification import Notification
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.user import SystemRole, User
from app.services.email import get_email_service


def _user(db, email: str, role: str = SystemRole.EKIP_UYESI.value) -> User:
    user = User(full_name=email.split("@")[0].title(), email=email, hashed_password="x", role=role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _headers(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})
    return {"Authorization": f"Bearer {token}"}


def _project(db, admin: User, member: User) -> Project:
    now = datetime.now(timezone.utc)
    project = Project(
        name="Bildirim Testi",
        description="Test projesi",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
        created_by_id=admin.id,
        created_at=now,
        updated_at=now,
    )
    db.add(project)
    db.flush()
    db.add_all(
        [
            ProjectMember(project_id=project.id, user_id=admin.id, joined_at=now),
            ProjectMember(project_id=project.id, user_id=member.id, joined_at=now),
        ]
    )
    db.commit()
    db.refresh(project)
    return project


class Outbox:
    def __init__(self):
        self.sent = []

    def send(self, message):
        self.sent.append(message)


def test_preferences_get_defaults_and_patch_only_sent_fields(client, db_session):
    user = _user(db_session, "ayse@example.com")
    headers = _headers(user)

    assert client.get("/api/v1/notifications/preferences").status_code == 401
    initial = client.get("/api/v1/notifications/preferences", headers=headers)
    assert initial.status_code == 200
    assert initial.json() == {
        "in_app_enabled": True,
        "email_enabled": False,
        "weekly_summary_enabled": False,
    }

    updated = client.patch(
        "/api/v1/notifications/preferences",
        json={"email_enabled": True},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json() == {
        "in_app_enabled": True,
        "email_enabled": True,
        "weekly_summary_enabled": False,
    }
    assert client.patch(
        "/api/v1/notifications/preferences",
        json={"unknown": True},
        headers=headers,
    ).status_code == 422


def test_assignment_obeys_independent_email_and_in_app_preferences(client, db_session):
    admin = _user(db_session, "admin@example.com", SystemRole.YONETICI.value)
    member = _user(db_session, "member@example.com")
    project = _project(db_session, admin, member)
    outbox = Outbox()
    app.dependency_overrides[get_email_service] = lambda: outbox
    headers = _headers(admin)
    member_headers = _headers(member)

    prefs = client.patch(
        "/api/v1/notifications/preferences",
        json={"email_enabled": True, "in_app_enabled": False},
        headers=member_headers,
    )
    assert prefs.status_code == 200

    created = client.post(
        f"/api/v1/projects/{project.id}/tasks",
        json={"title": "Güvenli görev", "assignee_id": member.id},
        headers=headers,
    )
    assert created.status_code == 201
    assert len(outbox.sent) == 1
    email = outbox.sent[0]
    assert email.to_email == member.email
    assert "Güvenli görev" in email.text
    assert "Bildirim Testi" in email.text
    assert db_session.query(Notification).filter_by(user_id=member.id).count() == 0


def test_default_email_preference_suppresses_assignment_email(client, db_session):
    admin = _user(db_session, "admin2@example.com", SystemRole.YONETICI.value)
    member = _user(db_session, "member2@example.com")
    project = _project(db_session, admin, member)
    outbox = Outbox()
    app.dependency_overrides[get_email_service] = lambda: outbox

    response = client.post(
        f"/api/v1/projects/{project.id}/tasks",
        json={"title": "Görev", "assignee_id": member.id},
        headers=_headers(admin),
    )
    assert response.status_code == 201
    assert outbox.sent == []
    assert db_session.query(Notification).filter_by(user_id=member.id).count() == 1


def test_reassigning_task_queues_email_once_for_new_assignee(client, db_session):
    admin = _user(db_session, "admin3@example.com", SystemRole.YONETICI.value)
    first = _user(db_session, "first@example.com")
    second = _user(db_session, "second@example.com")
    project = _project(db_session, admin, first)
    now = datetime.now(timezone.utc)
    db_session.add(ProjectMember(project_id=project.id, user_id=second.id, joined_at=now))
    db_session.commit()
    outbox = Outbox()
    app.dependency_overrides[get_email_service] = lambda: outbox
    second_headers = _headers(second)
    assert client.patch(
        "/api/v1/notifications/preferences",
        json={"email_enabled": True},
        headers=second_headers,
    ).status_code == 200

    task = client.post(
        f"/api/v1/projects/{project.id}/tasks",
        json={"title": "Yeniden atanacak", "assignee_id": first.id},
        headers=_headers(admin),
    )
    assert task.status_code == 201
    assert outbox.sent == []

    reassigned = client.patch(
        f"/api/v1/tasks/{task.json()['id']}/assignee",
        json={"assignee_id": second.id},
        headers=_headers(admin),
    )
    assert reassigned.status_code == 200
    assert [message.to_email for message in outbox.sent] == [second.email]


def test_task_comment_email_respects_email_preference_and_excludes_author(client, db_session):
    admin = _user(db_session, "comment-author@example.com", SystemRole.YONETICI.value)
    member = _user(db_session, "comment-member@example.com")
    project = _project(db_session, admin, member)
    outbox = Outbox()
    app.dependency_overrides[get_email_service] = lambda: outbox
    assert client.patch(
        "/api/v1/notifications/preferences",
        json={"email_enabled": True},
        headers=_headers(member),
    ).status_code == 200

    created = client.post(
        f"/api/v1/projects/{project.id}/tasks",
        json={"title": "Yorumlanacak görev", "assignee_id": member.id},
        headers=_headers(admin),
    )
    assert created.status_code == 201
    outbox.sent.clear()  # isolate comment email from the preceding assignment email
    response = client.post(
        f"/api/v1/tasks/{created.json()['id']}/comments",
        json={"body": "Düzeltme tamamlandı."},
        headers=_headers(admin),
    )

    assert response.status_code == 201
    assert len(outbox.sent) == 1
    assert outbox.sent[0].to_email == member.email
    assert "Düzeltme tamamlandı." in outbox.sent[0].text
