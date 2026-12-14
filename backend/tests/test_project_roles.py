"""#388: Proje bazlı roller.

Rol kişiye değil projeye bağlıdır: herkes proje açabilir, açan kişi o projenin yöneticisidir;
aynı kişi başka bir projede ekip üyesi olabilir. Sistem rolü (users.role) yalnızca
Kullanıcılar sayfası (sözleşme 4.x) için kullanılır, proje işlemlerinde bakılmaz.

Bu dosyadaki üyelikler proje rolünü her zaman açıkça verir; conftest'teki geçiş kuralı
(sistem rolünden türetme) burada devreye girmez.
"""

from datetime import date

import pytest

from app.core.security import create_access_token
from app.models.enums import TaskStatus
from app.models.notification import Notification
from app.models.project import Project
from app.models.project_invite import ProjectInvite
from app.models.project_member import ProjectMember
from app.models.task import Task
from app.models.user import User

API = "/api/v1"


def _user(db, key: str, system_role: str = "EKIP_UYESI") -> User:
    user = User(
        full_name=f"Kullanıcı {key}",
        email=f"{key}@example.com",
        hashed_password="testlerde-kullanilmaz",
        role=system_role,
    )
    db.add(user)
    db.commit()
    return user


def _headers(user: User) -> dict:
    return {"Authorization": f"Bearer {create_access_token({'sub': str(user.id)})}"}


def _project(db, owner: User, name: str = "Rol Projesi") -> Project:
    project = Project(
        name=name,
        start_date=date(2026, 10, 1),
        end_date=date(2026, 12, 31),
        created_by_id=owner.id,
    )
    db.add(project)
    db.commit()
    return project


def _member(db, project: Project, user: User, project_role: str) -> ProjectMember:
    member = ProjectMember(project_id=project.id, user_id=user.id, project_role=project_role)
    db.add(member)
    db.commit()
    return member


def _task(db, project: Project, creator: User, **fields) -> Task:
    task = Task(
        project_id=project.id,
        title=fields.pop("title", "Örnek görev"),
        status=fields.pop("status", TaskStatus.TODO),
        created_by_id=creator.id,
        **fields,
    )
    db.add(task)
    db.commit()
    return task


@pytest.fixture
def roles(db_session):
    """
    - sahip: sistemde ekip üyesi, projede YONETICI
    - uye: sistemde ekip üyesi, projede EKIP_UYESI
    - sistem_yonetici: sistemde YONETICI ama bu projede EKIP_UYESI
    - yabanci: projenin üyesi değil
    """
    db = db_session
    users = {
        "sahip": _user(db, "sahip"),
        "uye": _user(db, "uye"),
        "sistem_yonetici": _user(db, "sistem_yonetici", "YONETICI"),
        "yabanci": _user(db, "yabanci"),
    }
    project = _project(db, users["sahip"])
    _member(db, project, users["sahip"], "YONETICI")
    _member(db, project, users["uye"], "EKIP_UYESI")
    _member(db, project, users["sistem_yonetici"], "EKIP_UYESI")
    return users, project


def _forbidden(response):
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "FORBIDDEN"


# --- Proje oluşturma ve my_role -----------------------------------------------------------------

def test_ekip_uyesi_proje_olusturur_ve_yoneticisi_olur(client, db_session):
    user = _user(db_session, "yeni")
    response = client.post(
        f"{API}/projects",
        headers=_headers(user),
        json={"name": "Benim projem", "start_date": "2026-10-01", "end_date": "2026-11-01"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["my_role"] == "YONETICI"

    member = db_session.query(ProjectMember).filter_by(project_id=body["id"], user_id=user.id).one()
    assert member.project_role == "YONETICI"

    members = client.get(f"{API}/projects/{body['id']}/members", headers=_headers(user)).json()
    assert members[0]["project_role"] == "YONETICI"
    assert members[0]["system_role"] == "EKIP_UYESI"


def test_ayni_kisi_projelere_gore_farkli_role_sahip(client, db_session, roles):
    users, project = roles
    uye = users["uye"]
    own = _project(db_session, uye, "Üyenin kendi projesi")
    _member(db_session, own, uye, "YONETICI")

    items = client.get(f"{API}/projects", headers=_headers(uye)).json()["items"]
    my_roles = {item["id"]: item["my_role"] for item in items}
    assert my_roles == {project.id: "EKIP_UYESI", own.id: "YONETICI"}

    detail = client.get(f"{API}/projects/{own.id}", headers=_headers(uye)).json()
    assert detail["my_role"] == "YONETICI"

    assert client.patch(
        f"{API}/projects/{own.id}", headers=_headers(uye), json={"name": "Yeni ad"}
    ).status_code == 200
    _forbidden(client.patch(
        f"{API}/projects/{project.id}", headers=_headers(uye), json={"name": "Yeni ad"}
    ))


# --- Sistem rolü proje işlemlerinde yetki vermez --------------------------------------------------

def test_sistem_yoneticisi_ekip_uyesi_oldugu_projede_yonetemez(client, db_session, roles):
    users, project = roles
    headers = _headers(users["sistem_yonetici"])
    task = _task(db_session, project, users["sahip"])

    _forbidden(client.patch(f"{API}/projects/{project.id}", headers=headers, json={"name": "X proje"}))
    _forbidden(client.delete(f"{API}/projects/{project.id}", headers=headers))
    _forbidden(client.post(
        f"{API}/projects/{project.id}/members", headers=headers, json={"email": "yabanci@example.com"}
    ))
    _forbidden(client.post(f"{API}/projects/{project.id}/invites", headers=headers))
    _forbidden(client.post(
        f"{API}/projects/{project.id}/sprints",
        headers=headers,
        json={"name": "S1", "start_date": "2026-10-01", "end_date": "2026-10-14"},
    ))
    _forbidden(client.patch(f"{API}/tasks/{task.id}", headers=headers, json={"title": "Değişti"}))
    _forbidden(client.delete(f"{API}/tasks/{task.id}", headers=headers))
    _forbidden(client.patch(
        f"{API}/tasks/{task.id}/assignee", headers=headers, json={"assignee_id": users["uye"].id}
    ))
    _forbidden(client.get(f"{API}/projects/{project.id}/workload", headers=headers))
    _forbidden(client.get(f"{API}/projects/{project.id}/reports/members", headers=headers))
    _forbidden(client.get(f"{API}/projects/{project.id}/reports/period", headers=headers))
    _forbidden(client.post(f"{API}/ai/tasks/{task.id}/suggest-points", headers=headers))

    status_response = client.patch(
        f"{API}/tasks/{task.id}/status", headers=headers, json={"status": "IN_PROGRESS"}
    )
    assert status_response.status_code == 403
    assert status_response.json()["error"]["code"] == "NOT_TASK_ASSIGNEE"

    db_session.expire_all()
    stored = db_session.get(Task, task.id)
    assert stored.title == "Örnek görev"
    assert stored.status == TaskStatus.TODO
    assert stored.assignee_id is None


def test_sistem_rolu_ekip_uyesi_olan_proje_yoneticisi_yonetebilir(client, db_session, roles):
    users, project = roles
    headers = _headers(users["sahip"])
    task = _task(db_session, project, users["sahip"])

    assert client.patch(
        f"{API}/projects/{project.id}", headers=headers, json={"description": "Güncel"}
    ).status_code == 200
    assert client.post(f"{API}/projects/{project.id}/invites", headers=headers).status_code == 201
    assert client.post(
        f"{API}/projects/{project.id}/sprints",
        headers=headers,
        json={"name": "S1", "start_date": "2026-10-01", "end_date": "2026-10-14"},
    ).status_code == 201
    assert client.patch(
        f"{API}/tasks/{task.id}", headers=headers, json={"title": "Değişti"}
    ).status_code == 200
    assert client.patch(
        f"{API}/tasks/{task.id}/assignee", headers=headers, json={"assignee_id": users["uye"].id}
    ).status_code == 200
    assert client.patch(
        f"{API}/tasks/{task.id}/status", headers=headers, json={"status": "IN_PROGRESS"}
    ).status_code == 200
    assert client.get(f"{API}/projects/{project.id}/workload", headers=headers).status_code == 200
    assert client.get(f"{API}/projects/{project.id}/reports/members", headers=headers).status_code == 200
    assert client.get(f"{API}/projects/{project.id}/reports/period", headers=headers).status_code == 200


def test_yabanci_once_proje_erisim_hatasi_alir(client, db_session, roles):
    users, project = roles
    response = client.patch(
        f"{API}/projects/{project.id}", headers=_headers(users["yabanci"]), json={"name": "X proje"}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PROJECT_ACCESS_DENIED"


def test_kullanicilar_sayfasi_sistem_rolune_bagli_kalir(client, db_session, roles):
    users, _ = roles
    _forbidden(client.get(f"{API}/users", headers=_headers(users["sahip"])))
    assert client.get(f"{API}/users", headers=_headers(users["sistem_yonetici"])).status_code == 200


# --- Görev önerisi ve bildirim ------------------------------------------------------------------

def test_ekip_uyesinin_gorevi_oneri_olur_ve_proje_yoneticisine_bildirilir(client, db_session, roles):
    users, project = roles
    response = client.post(
        f"{API}/projects/{project.id}/tasks",
        headers=_headers(users["sistem_yonetici"]),
        json={"title": "Öneri görevi"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "ONAY_BEKLIYOR"

    notified = {
        n.user_id
        for n in db_session.query(Notification).filter_by(type="TASK_PENDING_APPROVAL").all()
    }
    assert notified == {users["sahip"].id}


def test_proje_yoneticisinin_gorevi_dogrudan_aktif_olur(client, db_session, roles):
    users, project = roles
    response = client.post(
        f"{API}/projects/{project.id}/tasks",
        headers=_headers(users["sahip"]),
        json={"title": "Yönetici görevi", "assignee_id": users["uye"].id},
    )
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "TODO"
    assert response.json()["assignee"]["id"] == users["uye"].id


# --- Üye ekleme ve proje rolü değiştirme --------------------------------------------------------

def test_uye_varsayilan_olarak_ekip_uyesi_eklenir(client, db_session, roles):
    users, project = roles
    response = client.post(
        f"{API}/projects/{project.id}/members",
        headers=_headers(users["sahip"]),
        json={"email": "yabanci@example.com"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["project_role"] == "EKIP_UYESI"


def test_uye_yonetici_olarak_eklenebilir_ve_yonetebilir(client, db_session, roles):
    users, project = roles
    response = client.post(
        f"{API}/projects/{project.id}/members",
        headers=_headers(users["sahip"]),
        json={"email": "yabanci@example.com", "project_role": "YONETICI"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["project_role"] == "YONETICI"
    assert client.patch(
        f"{API}/projects/{project.id}", headers=_headers(users["yabanci"]), json={"name": "Ortak proje"}
    ).status_code == 200


def test_proje_yoneticisi_uyeyi_yonetici_yapar_ve_geri_alir(client, db_session, roles):
    users, project = roles
    url = f"{API}/projects/{project.id}/members/{users['uye'].id}"
    headers = _headers(users["sahip"])

    promoted = client.patch(url, headers=headers, json={"project_role": "YONETICI"})
    assert promoted.status_code == 200, promoted.text
    assert promoted.json()["project_role"] == "YONETICI"
    assert client.post(
        f"{API}/projects/{project.id}/invites", headers=_headers(users["uye"])
    ).status_code == 201

    demoted = client.patch(url, headers=headers, json={"project_role": "EKIP_UYESI"})
    assert demoted.status_code == 200
    assert demoted.json()["project_role"] == "EKIP_UYESI"
    _forbidden(client.post(f"{API}/projects/{project.id}/invites", headers=_headers(users["uye"])))


def test_ekip_uyesi_baskasinin_rolunu_degistiremez(client, db_session, roles):
    users, project = roles
    _forbidden(client.patch(
        f"{API}/projects/{project.id}/members/{users['uye'].id}",
        headers=_headers(users["uye"]),
        json={"project_role": "YONETICI"},
    ))
    member = db_session.query(ProjectMember).filter_by(
        project_id=project.id, user_id=users["uye"].id
    ).one()
    db_session.refresh(member)
    assert member.project_role == "EKIP_UYESI"


def test_son_yonetici_ekip_uyesi_yapilamaz(client, db_session, roles):
    users, project = roles
    response = client.patch(
        f"{API}/projects/{project.id}/members/{users['sahip'].id}",
        headers=_headers(users["sahip"]),
        json={"project_role": "EKIP_UYESI"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "LAST_PROJECT_ADMIN"
    member = db_session.query(ProjectMember).filter_by(
        project_id=project.id, user_id=users["sahip"].id
    ).one()
    db_session.refresh(member)
    assert member.project_role == "YONETICI"


def test_baska_yonetici_varsa_kendini_ekip_uyesi_yapabilir(client, db_session, roles):
    users, project = roles
    headers = _headers(users["sahip"])
    assert client.patch(
        f"{API}/projects/{project.id}/members/{users['uye'].id}",
        headers=headers,
        json={"project_role": "YONETICI"},
    ).status_code == 200

    response = client.patch(
        f"{API}/projects/{project.id}/members/{users['sahip'].id}",
        headers=headers,
        json={"project_role": "EKIP_UYESI"},
    )
    assert response.status_code == 200
    assert response.json()["project_role"] == "EKIP_UYESI"


def test_proje_rolu_null_gonderilemez(client, db_session, roles):
    users, project = roles
    response = client.patch(
        f"{API}/projects/{project.id}/members/{users['uye'].id}",
        headers=_headers(users["sahip"]),
        json={"project_role": None},
    )
    assert response.status_code == 422


def test_gecersiz_proje_rolu_reddedilir(client, db_session, roles):
    users, project = roles
    response = client.patch(
        f"{API}/projects/{project.id}/members/{users['uye'].id}",
        headers=_headers(users["sahip"]),
        json={"project_role": "PATRON"},
    )
    assert response.status_code == 422


def test_teknik_rol_guncellemesi_proje_rolunu_degistirmez(client, db_session, roles):
    users, project = roles
    response = client.patch(
        f"{API}/projects/{project.id}/members/{users['uye'].id}",
        headers=_headers(users["sahip"]),
        json={"technical_role": "Tasarımcı"},
    )
    assert response.status_code == 200
    assert response.json()["project_role"] == "EKIP_UYESI"
    assert response.json()["technical_role"] == "Tasarımcı"


# --- Davet ---------------------------------------------------------------------------------------

def test_davetle_katilan_sistem_yoneticisi_ekip_uyesi_olur(client, db_session, roles):
    users, project = roles
    invite_url = client.post(
        f"{API}/projects/{project.id}/invites", headers=_headers(users["sahip"])
    ).json()["invite_url"]
    token = invite_url.rsplit("/", 1)[-1]
    newcomer = _user(db_session, "davetli", "YONETICI")

    assert client.post(f"{API}/invites/{token}/accept", headers=_headers(newcomer)).status_code == 200
    member = db_session.query(ProjectMember).filter_by(
        project_id=project.id, user_id=newcomer.id
    ).one()
    assert member.project_role == "EKIP_UYESI"
    assert db_session.query(ProjectInvite).count() == 1
