"""Rapor dışa aktarma API testleri (US-039 / sözleşme 10.4)."""

from datetime import date, datetime, timezone
from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.models.enums import TaskStatus
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.sprint import Sprint
from app.models.task import Task
from app.models.user import SystemRole, User

PASSWORD = "Password123!"


def completion_fields(when: datetime) -> dict:
    fields = {"updated_at": when}
    if hasattr(Task, "completed_at"):
        fields["completed_at"] = when
    return fields


def register(client, db: Session, email: str, name: str, role: str = "EKIP_UYESI"):
    response = client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": PASSWORD},
    )
    assert response.status_code == 201, response.text
    user_id = response.json()["id"]
    user = db.get(User, user_id)
    user.role = role
    db.commit()
    token = client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    ).json()["access_token"]
    return user_id, {"Authorization": f"Bearer {token}"}


def setup_report(client, db: Session):
    admin_id, admin_headers = register(
        client, db, "admin@example.com", "Yönetici Ayşe", SystemRole.YONETICI.value
    )
    member_id, member_headers = register(client, db, "uye@example.com", "Aybüke Turgün")
    outsider_id, outsider_headers = register(
        client, db, "disari@example.com", "Dış Yönetici", SystemRole.YONETICI.value
    )

    project = Project(
        name="Türkçe proje: Çalışma",
        start_date=date(2026, 10, 1),
        end_date=date(2026, 12, 31),
    )
    db.add(project)
    db.flush()
    sprint_one = Sprint(
        project_id=project.id,
        name="Sprint 1",
        start_date=date(2026, 10, 1),
        end_date=date(2026, 10, 14),
    )
    sprint_two = Sprint(
        project_id=project.id,
        name="Sprint 2",
        start_date=date(2026, 10, 15),
        end_date=date(2026, 10, 28),
    )
    db.add_all([sprint_one, sprint_two])
    db.flush()
    db.add_all(
        [
            ProjectMember(project_id=project.id, user_id=admin_id),
            ProjectMember(project_id=project.id, user_id=member_id),
        ]
    )
    db.add_all(
        [
            Task(
                project_id=project.id,
                title="Biten görev",
                assignee_id=member_id,
                sprint_id=sprint_one.id,
                story_points=5,
                status=TaskStatus.DONE,
                created_at=datetime(2026, 10, 7, 8, tzinfo=timezone.utc),
                **completion_fields(datetime(2026, 10, 7, 10, tzinfo=timezone.utc)),
            ),
            Task(
                project_id=project.id,
                title="Devam eden görev",
                assignee_id=member_id,
                sprint_id=sprint_one.id,
                status=TaskStatus.IN_PROGRESS,
                created_at=datetime(2026, 10, 8, 8, tzinfo=timezone.utc),
                updated_at=datetime(2026, 10, 8, 9, tzinfo=timezone.utc),
            ),
            Task(
                project_id=project.id,
                title="Başka sprint",
                assignee_id=member_id,
                sprint_id=sprint_two.id,
                status=TaskStatus.TODO,
                created_at=datetime(2026, 10, 7, 12, tzinfo=timezone.utc),
                updated_at=datetime(2026, 10, 7, 12, tzinfo=timezone.utc),
            ),
        ]
    )
    db.commit()
    return project.id, sprint_one.id, admin_headers, member_headers, outsider_headers


def test_export_members_xlsx_has_turkish_text_and_sprint_filter(client, db_session):
    project_id, sprint_id, admin, _, _ = setup_report(client, db_session)

    response = client.get(
        f"/api/v1/projects/{project_id}/reports/export"
        f"?report=MEMBERS&format=XLSX&sprint_id={sprint_id}",
        headers=admin,
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert response.headers["cache-control"] == "no-store"
    assert "attachment;" in response.headers["content-disposition"]
    sheet = load_workbook(BytesIO(response.content), read_only=True).active
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0][0] == "Türkçe proje: Çalışma"
    assert rows[1] == (
        "Ekip üyesi",
        "Yapılacak",
        "Devam ediyor",
        "İncelemede",
        "Tamamlandı",
        "Tamamlanan puan",
    )
    member_row = next(row for row in rows[2:] if row[0] == "Aybüke Turgün")
    assert member_row == ("Aybüke Turgün", 0, 1, 0, 1, 5)


def test_export_period_pdf_generates_pdf_with_turkish_font(client, db_session):
    project_id, _, admin, _, _ = setup_report(client, db_session)

    response = client.get(
        f"/api/v1/projects/{project_id}/reports/export"
        "?report=PERIOD&format=PDF&period=DAILY&date=2026-10-07",
        headers=admin,
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")


def test_export_members_pdf_generates_download(client, db_session):
    project_id, _, admin, _, _ = setup_report(client, db_session)

    response = client.get(
        f"/api/v1/projects/{project_id}/reports/export?report=MEMBERS&format=PDF",
        headers=admin,
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")


def test_export_period_xlsx_contains_totals_and_daily_series(client, db_session):
    project_id, _, admin, _, _ = setup_report(client, db_session)

    response = client.get(
        f"/api/v1/projects/{project_id}/reports/export"
        "?report=PERIOD&format=XLSX&period=DAILY&date=2026-10-07",
        headers=admin,
    )

    assert response.status_code == 200
    sheet = load_workbook(BytesIO(response.content), read_only=True).active
    assert sheet["A2"].value == "Dönem"
    assert sheet["B2"].value == "DAILY"
    assert sheet["A3"].value == "Toplam oluşturulan"
    assert sheet["B3"].value == 2
    assert sheet["D3"].value == 1
    assert [cell.value for cell in sheet[4][:3]] == [
        "Tarih",
        "Oluşturulan görev",
        "Tamamlanan görev",
    ]
    assert sheet["A5"].value.date() == date(2026, 10, 7)
    assert [sheet["B5"].value, sheet["C5"].value] == [2, 1]


def test_export_requires_admin_role(client, db_session):
    project_id, _, _, member, _ = setup_report(client, db_session)

    response = client.get(
        f"/api/v1/projects/{project_id}/reports/export?report=MEMBERS&format=PDF",
        headers=member,
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_export_requires_project_membership(client, db_session):
    project_id, _, _, _, outsider = setup_report(client, db_session)

    response = client.get(
        f"/api/v1/projects/{project_id}/reports/export?report=MEMBERS&format=XLSX",
        headers=outsider,
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PROJECT_ACCESS_DENIED"


def test_export_rejects_unsupported_format(client, db_session):
    project_id, _, admin, _, _ = setup_report(client, db_session)

    response = client.get(
        f"/api/v1/projects/{project_id}/reports/export?report=MEMBERS&format=CSV",
        headers=admin,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
