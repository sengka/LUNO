"""US-030 Görev önerme testleri (FR-026, sözleşme 6.2 rol kuralı).

Ekip üyesinin POST /projects/{project_id}/tasks ile oluşturduğu görev bir öneridir:
ONAY_BEKLIYOR olarak kaydedilir, assignee_id yok sayılır ve projenin yöneticilerine
TASK_PENDING_APPROVAL bildirimi gider. Yönetici kararı (onay/ret) 6.8 – 6.9'dadır.
"""

from app.models import ProjectMember, Task, TaskStatus
from app.models.notification import Notification
from tests.test_sprints_crud import case, make_user  # noqa: F401 (fixture)


def _url(case):
    return f"/api/v1/projects/{case['project'].id}/tasks"


def test_member_suggestion_is_pending_and_unassigned(client, case):
    resp = client.post(
        _url(case),
        headers=case["h"]["member"],
        json={"title": "Bildirim ayarları ekranı", "assignee_id": case["admin"].id, "story_points": 5},
    )

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "ONAY_BEKLIYOR"
    assert body["assignee"] is None  # ekip üyesi atama yapamaz; gönderdiği kişi yok sayılır
    assert body["created_by"]["id"] == case["member"].id
    assert body["story_points"] == 5


def test_project_managers_are_notified_but_not_others(client, case):
    db = case["db"]
    second_admin, _ = make_user(db, "ikinci-yonetici@ornek.com", "YONETICI")
    db.add(ProjectMember(project_id=case["project"].id, user_id=second_admin.id))
    db.commit()

    resp = client.post(_url(case), headers=case["h"]["member"], json={"title": "Öneri"})
    assert resp.status_code == 201
    task_id = resp.json()["id"]

    notified = {
        n.user_id
        for n in db.query(Notification).filter(
            Notification.task_id == task_id, Notification.type == "TASK_PENDING_APPROVAL"
        )
    }
    # Projenin iki yöneticisi; başka projenin yöneticisi ve öneren üye bildirim almaz
    assert notified == {case["admin"].id, second_admin.id}


def test_capacity_is_not_checked_for_member_suggestion(client, case):
    """Öneride atama olmadığı için kapasite uyarısı (409) çıkmaz (6.6)."""
    db = case["db"]
    membership = (
        db.query(ProjectMember)
        .filter_by(project_id=case["project"].id, user_id=case["admin"].id)
        .one()
    )
    membership.capacity_points = 1
    db.commit()

    resp = client.post(
        _url(case),
        headers=case["h"]["member"],
        json={"title": "Büyük öneri", "assignee_id": case["admin"].id, "story_points": 13},
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "ONAY_BEKLIYOR"


def test_admin_creation_unchanged(client, case):
    resp = client.post(
        _url(case),
        headers=case["h"]["admin"],
        json={"title": "Yönetici görevi", "assignee_id": case["member"].id},
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "TODO"
    assert resp.json()["assignee"]["id"] == case["member"].id


def test_non_member_still_denied(client, case):
    resp = client.post(_url(case), headers=case["h"]["outsider"], json={"title": "Dışarıdan"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "PROJECT_ACCESS_DENIED"
    assert case["db"].query(Task).count() == 0


def test_suggestion_is_hidden_from_board_until_approved(client, case):
    resp = client.post(_url(case), headers=case["h"]["member"], json={"title": "Panoda yok"})
    task_id = resp.json()["id"]

    def board_ids():
        board = client.get(f"/api/v1/projects/{case['project'].id}/board", headers=case["h"]["admin"]).json()
        return {t["id"] for column in board["columns"] for t in column["tasks"]}

    assert task_id not in board_ids()

    approve = client.post(f"/api/v1/tasks/{task_id}/approve", headers=case["h"]["admin"])
    assert approve.status_code == 200
    assert approve.json()["status"] == TaskStatus.TODO.value
    assert task_id in board_ids()
