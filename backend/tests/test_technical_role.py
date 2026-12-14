"""Teknik rol atama ve görüntüleme API testleri (US-029, FR-014, FR-023, #336)."""

from datetime import date, datetime, timezone

from app.core.security import create_access_token, get_password_hash
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.user import SystemRole, User


def _create_user(db, email: str, role: SystemRole, full_name: str) -> tuple[User, dict]:
    user = User(
        full_name=full_name,
        email=email,
        hashed_password=get_password_hash("Test1234!"),
        role=role.value,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token({"sub": str(user.id), "role": user.role})
    return user, {"Authorization": f"Bearer {token}"}


def test_assign_and_view_technical_role(client, db_session):
    admin, admin_headers = _create_user(db_session, "admin.role@example.com", SystemRole.YONETICI, "Yönetici")
    member, member_headers = _create_user(db_session, "member.role@example.com", SystemRole.EKIP_UYESI, "Ekip Üyesi")

    now = datetime.now(timezone.utc)
    project = Project(
        name="Rol Test Projesi",
        description="Test",
        start_date=date(2026, 10, 1),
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

    # Yönetici teknik rol atar
    resp = client.patch(
        f"/api/v1/projects/{project.id}/members/{member.id}",
        json={"technical_role": "Frontend Geliştirici"},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["technical_role"] == "Frontend Geliştirici"

    # Üye listesinde hem sistem rolü hem teknik rol görünür (FR-014)
    list_resp = client.get(f"/api/v1/projects/{project.id}/members", headers=member_headers)
    assert list_resp.status_code == 200
    target = next(m for m in list_resp.json() if m["user"]["id"] == member.id)
    assert target["system_role"] == "EKIP_UYESI"
    assert target["technical_role"] == "Frontend Geliştirici"

    # Ekip üyesi teknik rol değiştiremez -> 403 FORBIDDEN
    resp_forbidden = client.patch(
        f"/api/v1/projects/{project.id}/members/{member.id}",
        json={"technical_role": "Tasarımcı"},
        headers=member_headers,
    )
    assert resp_forbidden.status_code == 403
    assert resp_forbidden.json()["error"]["code"] == "FORBIDDEN"

    # 100 karakterden uzun teknik rol -> 422
    resp_long = client.patch(
        f"/api/v1/projects/{project.id}/members/{member.id}",
        json={"technical_role": "A" * 101},
        headers=admin_headers,
    )
    assert resp_long.status_code == 422
