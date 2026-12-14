"""Final demosu için gerçekçi ama uydurma demo verisi (#374).

`app.seed`'den farkı: canlı veritabanında da güvenle çalışacak şekilde yazıldı.

- Mevcut verilere dokunmaz. Yalnızca demo kullanıcılarını ve onların oluşturduğu demo
  projelerini ekler veya siler. Demo kullanıcıları `@example.com` adreslerini kullanır
  (RFC 2606: gerçek kimseye e-posta gitmez) ve gerçek kullanıcılarla aynı projede olmaz.
- Şifre koda yazılmaz: `DEMO_PASSWORD` ortam değişkeninden okunur (en az 8 karakter).
- Komut varsayılan olarak yalnızca ne yapacağını yazar (kuru çalıştırma). Yazmak için
  `--yukle` veya `--sil`, SQLite dışındaki veritabanında ayrıca `--onayla` gerekir.
- Her şey tek işlemde (transaction) yapılır; hata olursa hiçbir şey yazılmaz.
- Tarihler çalıştırıldığı güne göre hesaplanır (aktif sprint, gecikmiş görevler, yaklaşan
  teslimler). Bu yüzden demodan kısa süre önce `--yukle --yenile` ile tazelenmelidir.

Kullanım (backend/ klasöründen, önce `alembic upgrade head`):
    export DEMO_PASSWORD='...'
    python -m app.demo_seed                       # ne yapılacağını gösterir, yazmaz
    python -m app.demo_seed --yukle               # demo verisini ekler
    python -m app.demo_seed --yukle --yenile      # eski demo verisini silip yeniden ekler
    python -m app.demo_seed --sil                 # yalnızca demo verisini siler
    python -m app.demo_seed --sayim               # tablo satır sayıları (yedek kontrolü için)
    # Canlı (PostgreSQL) veritabanında yazan komutlara --onayla eklenir.

Ayrıntılı adımlar, yedek alma ve geri yükleme: docs/demo/canli-demo-verisi.md
"""

import argparse
import os
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from app.config import settings
from app.core.security import get_password_hash
from app.database import Base, SessionLocal
from app.models import (
    Comment,
    Label,
    Notification,
    NotificationPreference,
    NotificationType,
    Priority,
    Project,
    ProjectMember,
    Sprint,
    SystemRole,
    Task,
    TaskStatus,
    User,
)
from app.services.sprints import today_utc

DEMO_EMAIL_DOMAIN = "example.com"
PASSWORD_ENV = "DEMO_PASSWORD"
MIN_PASSWORD_LENGTH = 8
TURKEY_TZ = timezone(timedelta(hours=3))

T, P = TaskStatus, Priority


@dataclass(frozen=True)
class DemoUser:
    key: str
    full_name: str
    role: SystemRole
    technical_role: str
    capacity: int | None

    @property
    def email(self) -> str:
        return f"{self.key}@{DEMO_EMAIL_DOMAIN}"


# Uydurma kişiler (gerçek ekip üyeleriyle ilgisi yok).
USERS = [
    DemoUser("deniz.arslan", "Deniz Arslan", SystemRole.YONETICI, "Proje Yöneticisi", None),
    DemoUser("selin.kaya", "Selin Kaya", SystemRole.YONETICI, "Scrum Master", None),
    DemoUser("burak.yildiz", "Burak Yıldız", SystemRole.EKIP_UYESI, "Backend Geliştirici", 13),
    DemoUser("elif.sahin", "Elif Şahin", SystemRole.EKIP_UYESI, "Frontend Geliştirici", 13),
    DemoUser("mert.ozturk", "Mert Öztürk", SystemRole.EKIP_UYESI, "Mobil Geliştirici", 8),
    DemoUser("zeynep.celik", "Zeynep Çelik", SystemRole.EKIP_UYESI, "UI/UX Tasarımcı", 13),
    DemoUser("can.aydin", "Can Aydın", SystemRole.EKIP_UYESI, "Test Uzmanı", 13),
    DemoUser("ece.korkmaz", "Ece Korkmaz", SystemRole.EKIP_UYESI, "DevOps", None),
]
DEMO_EMAILS = [u.email for u in USERS]


COUNT_NAMES = {
    "users": "kullanıcı", "projects": "proje", "sprints": "sprint", "tasks": "görev",
    "labels": "etiket", "comments": "yorum", "notifications": "bildirim",
}


class DemoSeedError(Exception):
    """Güvenlik kontrolüne takılan veya yapılamayan işlem (mesaj kullanıcıya gösterilir)."""


# --- Yardımcılar --------------------------------------------------------------------------------


def today() -> date:
    """Backend'in kullandığı gün (UTC). Risk, sprint, "Bugün ne yapmalıyım" ve dashboard
    hesapları `today_utc()` kullandığı için demo tarihleri de ona göre üretilir; yoksa
    Türkiye saatiyle 00:00 – 03:00 arasında tarihler bir gün kayar."""
    return today_utc()


def at(day: date, hour: int = 10) -> datetime:
    """Türkiye saatiyle o günün belli saati (UTC olarak saklanır)."""
    return datetime.combine(day, time(hour), tzinfo=TURKEY_TZ).astimezone(timezone.utc)


def demo_users(db) -> list[User]:
    return list(db.scalars(select(User).where(User.email.in_(DEMO_EMAILS))).all())


def demo_projects(db) -> list[Project]:
    """Demo kullanıcılarının oluşturduğu projeler."""
    ids = [u.id for u in demo_users(db)]
    if not ids:
        return []
    return list(db.scalars(select(Project).where(Project.created_by_id.in_(ids))).all())


def demo_exists(db) -> bool:
    return bool(demo_users(db))


def table_counts(db) -> dict[str, int]:
    """Her tablonun satır sayısı (yedek alma / geri yükleme kontrolü için)."""
    return {
        table.name: db.scalar(select(func.count()).select_from(table))
        for table in Base.metadata.sorted_tables
    }


def check_password(password: str | None) -> str:
    if not password:
        raise DemoSeedError(
            f"{PASSWORD_ENV} ortam değişkeni tanımlı değil. Demo hesaplarının şifresini "
            f"komuta yazmadan ortam değişkeniyle verin, ör. export {PASSWORD_ENV}='...'"
        )
    if len(password) < MIN_PASSWORD_LENGTH:
        raise DemoSeedError(f"{PASSWORD_ENV} en az {MIN_PASSWORD_LENGTH} karakter olmalı.")
    return password


# --- Silme ---------------------------------------------------------------------------------------


def remove_demo(db) -> dict[str, int]:
    """Yalnızca demo kullanıcılarını ve onların demo projelerini siler (commit etmez).

    Bir demo projesinde demo dışı biri üye ise veya demo dışı birinin oluşturduğu kayıt varsa
    hiçbir şey silinmez (gerçek veriye dokunmamak için).
    """
    users = demo_users(db)
    if not users:
        return {"users": 0, "projects": 0}
    user_ids = {u.id for u in users}
    projects = demo_projects(db)
    project_ids = [p.id for p in projects]

    if project_ids:
        outsiders = db.scalar(
            select(func.count())
            .select_from(ProjectMember)
            .where(ProjectMember.project_id.in_(project_ids), ProjectMember.user_id.notin_(user_ids))
        )
        if outsiders:
            raise DemoSeedError(
                "Demo projelerinde demo dışı üye var; güvenlik için hiçbir şey silinmedi. "
                "Bu kişileri projeden çıkarıp tekrar deneyin."
            )
    elsewhere = db.scalar(
        select(func.count())
        .select_from(ProjectMember)
        .where(ProjectMember.user_id.in_(user_ids), ProjectMember.project_id.notin_(project_ids or [-1]))
    )
    if elsewhere:
        raise DemoSeedError(
            "Demo kullanıcılarından biri demo dışı bir projenin üyesi; güvenlik için hiçbir şey "
            "silinmedi. Önce o projeden çıkarın."
        )

    for project in projects:
        db.delete(project)  # görevler, sprintler, etiketler, yorumlar ve bildirimler CASCADE
    db.flush()
    for user in users:
        db.delete(user)  # bildirimleri ve tercihleri CASCADE
    db.flush()
    # Silinen nesneleri oturumdan çıkar: yeniden yüklemede aynı id'ler kullanılabilir (SQLite).
    db.expunge_all()
    return {"users": len(users), "projects": len(projects)}


# --- Yükleme --------------------------------------------------------------------------------------


def load_demo(db, password: str) -> dict[str, int]:
    """Demo verisini ekler (commit etmez). Demo zaten varsa DemoSeedError."""
    check_password(password)
    if demo_exists(db):
        raise DemoSeedError("Demo verisi zaten yüklü. Yenilemek için --yenile kullanın.")
    taken = db.scalar(select(func.count()).select_from(User).where(User.email.in_(DEMO_EMAILS)))
    if taken:
        raise DemoSeedError("Demo e-posta adreslerinden biri kullanımda.")

    day = today()
    hashed = get_password_hash(password)
    users: dict[str, User] = {}
    for spec in USERS:
        user = User(full_name=spec.full_name, email=spec.email, hashed_password=hashed,
                    role=spec.role.value, theme="LIGHT", created_at=at(day - timedelta(days=40)))
        db.add(user)
        users[spec.key.split(".")[0]] = user
    db.flush()

    # Demo hesaplarına e-posta gönderilmesin; uygulama içi bildirimler açık (US-036).
    for user in users.values():
        db.add(NotificationPreference(user_id=user.id, in_app_enabled=True, email_enabled=False,
                                      weekly_summary_enabled=False))

    counts = {"users": len(users), "projects": 0, "tasks": 0, "sprints": 0, "comments": 0,
              "notifications": 0, "labels": 0}
    builder = _Builder(db, users, day, counts)
    builder.ecommerce_project()
    builder.website_project()
    builder.training_project()
    db.flush()
    return counts


class _Builder:
    def __init__(self, db, users: dict[str, User], day: date, counts: dict[str, int]):
        self.db, self.u, self.day, self.counts = db, users, day, counts
        self.positions: dict[tuple, int] = {}

    def d(self, offset: int | None) -> date | None:
        return None if offset is None else self.day + timedelta(days=offset)

    def project(self, name, description, start, end, owner, members) -> Project:
        project = Project(name=name, description=description, start_date=self.d(start),
                          end_date=self.d(end), created_by_id=self.u[owner].id)
        self.db.add(project)
        self.db.flush()
        specs = {s.key.split(".")[0]: s for s in USERS}
        for key in members:
            spec = specs[key]
            self.db.add(ProjectMember(project_id=project.id, user_id=self.u[key].id,
                                      project_role=spec.role.value,
                                      technical_role=spec.technical_role, capacity_points=spec.capacity))
        self.counts["projects"] += 1
        return project

    def labels(self, project, *pairs) -> dict[str, Label]:
        result = {}
        for name, color in pairs:
            label = Label(project_id=project.id, name=name, color=color)
            self.db.add(label)
            result[name] = label
        self.db.flush()
        self.counts["labels"] += len(pairs)
        return result

    def sprint(self, project, name, goal, start, end, capacity) -> Sprint:
        sprint = Sprint(project_id=project.id, name=name, goal=goal, start_date=self.d(start),
                        end_date=self.d(end), capacity_points=capacity)
        self.db.add(sprint)
        self.db.flush()
        self.counts["sprints"] += 1
        return sprint

    def task(self, project, title, status, who=None, priority=None, points=None, start=None, due=None,
             parent=None, sprint=None, labels=(), done=None, by="deniz", description=None,
             updated=None) -> Task:
        key = (project.id, status, parent.id if parent else None)
        position = self.positions.get(key, 0)
        self.positions[key] = position + 1
        created = at(self.d(min(start or 0, 0) - 3))
        last_change = at(self.d(updated)) if updated is not None else created + timedelta(days=1)
        task = Task(
            project_id=project.id, title=title, description=description, status=status,
            assignee_id=self.u[who].id if who else None, priority=priority, story_points=points,
            start_date=self.d(start), due_date=self.d(due), parent_id=parent.id if parent else None,
            sprint_id=sprint.id if sprint else None, created_by_id=self.u[by].id, position=position,
            created_at=created, updated_at=last_change,
            completed_at=at(self.d(done), 16) if status == T.DONE and done is not None else None,
        )
        task.labels = list(labels)
        self.db.add(task)
        self.db.flush()
        self.counts["tasks"] += 1
        return task

    def comment(self, task, who, body, days_ago):
        self.db.add(Comment(task_id=task.id, author_id=self.u[who].id, body=body,
                            created_at=at(self.day - timedelta(days=days_ago), 14)))
        self.counts["comments"] += 1

    def notify(self, who, kind, message, project, task=None, days_ago=0, read=False):
        self.db.add(Notification(user_id=self.u[who].id, type=kind, message=message,
                                 project_id=project.id, task_id=task.id if task else None,
                                 is_read=read, created_at=at(self.day - timedelta(days=days_ago), 11)))
        self.counts["notifications"] += 1

    def depends(self, task, *on):
        """Görev bağımlılığı (US-047, FR-040): `task`, `on` görevleri bitmeden başlamaz."""
        task.depends_on_tasks = list(on)
        self.db.flush()

    # 1. Ana demo projesi: her ekran dolu görünsün.
    def ecommerce_project(self):
        p = self.project(
            "E-Ticaret Mobil Uygulaması",
            "Butik bir giyim markası için iOS ve Android alışveriş uygulaması.",
            -35, 40, "deniz", ["deniz", "selin", "burak", "elif", "mert", "zeynep", "can", "ece"],
        )
        lb = self.labels(p, ("backend", "#2563EB"), ("frontend", "#7C3AED"), ("tasarım", "#DB2777"),
                         ("test", "#059669"), ("hata", "#DC2626"), ("altyapı", "#D97706"))
        s1 = self.sprint(p, "Sprint 1", "Giriş, kayıt ve ürün listeleme", -28, -15, 40)
        s2 = self.sprint(p, "Sprint 2", "Sepet ve ödeme akışı", -14, -1, 40)
        s3 = self.sprint(p, "Sprint 3", "Sipariş takibi ve bildirimler", 0, 13, 45)
        self.sprint(p, "Sprint 4", "Kampanyalar ve yayın hazırlığı", 14, 27, 45)

        # Sprint 1: tamamı bitti
        self.task(p, "Giriş ve kayıt ekranları", T.DONE, "elif", P.YUKSEK, 5, -28, -22, sprint=s1,
                          labels=[lb["frontend"]], done=-23)
        self.task(p, "Kullanıcı API'si (kayıt, giriş, JWT)", T.DONE, "burak", P.YUKSEK, 8, -28, -20, sprint=s1,
                  labels=[lb["backend"]], done=-21)
        self.task(p, "Ürün listeleme ve filtreleme", T.DONE, "mert", P.ORTA, 5, -24, -16, sprint=s1,
                  labels=[lb["frontend"]], done=-17)
        self.task(p, "Ekran tasarımları (Figma)", T.DONE, "zeynep", P.YUKSEK, 8, -30, -24, sprint=s1,
                  labels=[lb["tasarım"]], done=-25)
        self.task(p, "CI/CD hattı ve test ortamı", T.DONE, "ece", P.ORTA, 5, -28, -18, sprint=s1,
                  labels=[lb["altyapı"]], done=-19)

        # Sprint 2: çoğu bitti, biri gecikti ve aktif sprinte taşındı
        cart = self.task(p, "Sepet ekranı", T.DONE, "elif", P.YUKSEK, 5, -14, -8, sprint=s2,
                         labels=[lb["frontend"]], done=-8)
        self.task(p, "Sepet API'si", T.DONE, "burak", P.YUKSEK, 5, -14, -9, sprint=s2,
                  labels=[lb["backend"]], done=-10)
        self.task(p, "Ödeme sağlayıcı entegrasyonu", T.DONE, "burak", P.YUKSEK, 8, -12, -3, sprint=s2,
                  labels=[lb["backend"]], done=-2)
        self.task(p, "Sepet ve ödeme uçtan uca testleri", T.DONE, "can", P.ORTA, 5, -7, -2, sprint=s2,
                  labels=[lb["test"]], done=-1)

        # Sprint 3 (aktif): her durum, risk ve kapasite örnekleri
        track = self.task(
            p, "Sipariş takip ekranı", T.IN_PROGRESS, "elif", P.YUKSEK, 5, -1, 3, sprint=s3,
            labels=[lb["frontend"]], description="Sipariş durumları zaman çizelgesi ve kargo bilgisi.",
            updated=-1,
        )
        self.task(p, "Durum zaman çizelgesi bileşeni", T.DONE, "elif", P.ORTA, 2, -1, 1, parent=track,
                  sprint=s3, done=0)
        self.task(p, "Kargo firması bilgisi", T.IN_PROGRESS, "elif", P.ORTA, 1, 0, 2, parent=track, sprint=s3)
        self.task(p, "Boş ve hata durumları", T.TODO, "elif", P.DUSUK, 1, 1, 3, parent=track, sprint=s3)

        api = self.task(p, "Sipariş durumu API'si", T.REVIEW_TESTING, "burak", P.YUKSEK, 5, -1, 1, sprint=s3,
                        labels=[lb["backend"]], updated=0)
        push = self.task(p, "Anlık bildirim altyapısı", T.IN_PROGRESS, "ece", P.YUKSEK, 8, -3, -1, sprint=s3,
                         labels=[lb["altyapı"]], updated=-5)  # teslim geçmiş + 5 gündür güncellenmedi
        self.task(p, "Bildirim izinleri ekranı", T.TODO, "mert", P.ORTA, 3, 2, 6, sprint=s3,
                  labels=[lb["frontend"]])
        # Mert kapasite örneği: 8 puan kapasite, açık işler 3 + 5 + 3 = 11 → aşım, dağılım önerisi
        self.task(p, "Sipariş geçmişi listesi", T.TODO, "mert", P.ORTA, 5, 3, 9, sprint=s3,
                  labels=[lb["frontend"]])
        self.task(p, "Favori ürünler", T.TODO, "mert", P.DUSUK, 3, 5, 11, sprint=s3,
                  labels=[lb["frontend"]])
        self.task(p, "Sipariş bildirim şablonları", T.TODO, "zeynep", P.ORTA, 2, 0, 2, sprint=s3,
                  labels=[lb["tasarım"]])
        bug = self.task(p, "iOS'ta sepet sayacı güncellenmiyor", T.IN_PROGRESS, "mert", P.YUKSEK, 2, -2, 0,
                        sprint=s3, labels=[lb["hata"], lb["frontend"]], updated=-1)
        regression = self.task(p, "Sipariş akışı regresyon testleri", T.TODO, "can", P.ORTA, 3, 4, 10,
                               sprint=s3, labels=[lb["test"]])
        self.task(p, "Performans ölçümü (liste ekranları)", T.TODO, None, P.DUSUK, 2, 6, 12, sprint=s3,
                  labels=[lb["test"]])
        self.depends(regression, track, api)

        # Sprint 4 ve sprintsiz bekleyenler
        self.task(p, "Kampanya ve kupon API'si", T.TODO, "burak", P.ORTA, 8, 14, 22, labels=[lb["backend"]])
        self.task(p, "Kampanya banner tasarımları", T.TODO, "zeynep", P.DUSUK, 3, 12, 18,
                  labels=[lb["tasarım"]])
        self.task(p, "Uygulama mağazası yayın hazırlığı", T.TODO, "ece", P.ORTA, 5, 20, 27,
                  labels=[lb["altyapı"]])

        # Ekip üyesi önerisi ve reddedilen öneri (FR-026 – FR-029)
        pending = self.task(p, "Karanlık tema desteği", T.ONAY_BEKLIYOR, by="mert", points=5,
                            description="Kullanıcılar gece kullanımında karanlık tema istiyor.")
        self.task(p, "Uygulama içi sohbet", T.REDDEDILDI, by="elif", points=13,
                  description="Bu sürüm için kapsam dışı bulundu.")

        # Yorumlar
        self.comment(track, "deniz", "Kargo firması bilgisini API'den mi alacağız, sabit mi tutalım?", 1)
        self.comment(track, "burak", "API'den geliyor, sipariş durumu yanıtına carrier alanını ekledim.", 1)
        self.comment(track, "elif", "Harika, yarın ekrana bağlıyorum.", 0)
        self.comment(push, "selin", "Teslim tarihi geçti, takıldığın bir yer var mı?", 1)
        self.comment(push, "ece", "Sertifika onayı bekleniyor; yarın tamamlanmış olur.", 0)
        self.comment(bug, "can", "iPhone 13, iOS 17'de tekrar ediyor. Ekran kaydı ekledim.", 2)
        self.comment(cart, "zeynep", "Boş sepet görseli güncellendi.", 9)

        # Bildirimler (okunmuş ve okunmamış)
        self.notify("elif", NotificationType.TASK_ASSIGNED, "Deniz Arslan size 'Sipariş takip ekranı' görevini atadı.",
                    p, track, days_ago=2, read=True)
        self.notify("elif", NotificationType.COMMENT_ADDED, "Burak Yıldız 'Sipariş takip ekranı' görevine yorum yaptı.",
                    p, track, days_ago=1)
        self.notify("elif", NotificationType.DUE_DATE_SOON, "'Sipariş takip ekranı' görevinin teslimine 3 gün kaldı.",
                    p, track, days_ago=0)
        self.notify("ece", NotificationType.TASK_STALE, "'Anlık bildirim altyapısı' görevi 4 gündür güncellenmedi.",
                    p, push, days_ago=1)
        self.notify("ece", NotificationType.COMMENT_ADDED, "Selin Kaya 'Anlık bildirim altyapısı' görevine yorum yaptı.",
                    p, push, days_ago=1)
        self.notify("deniz", NotificationType.TASK_PENDING_APPROVAL,
                    "Mert Öztürk 'Karanlık tema desteği' görevini önerdi, onayınızı bekliyor.", p, pending, days_ago=1)
        self.notify("selin", NotificationType.TASK_PENDING_APPROVAL,
                    "Mert Öztürk 'Karanlık tema desteği' görevini önerdi, onayınızı bekliyor.", p, pending, days_ago=1)
        self.notify("burak", NotificationType.TASK_ASSIGNED, "Deniz Arslan size 'Sipariş durumu API'si' görevini atadı.",
                    p, api, days_ago=2, read=True)
        self.notify("mert", NotificationType.DUE_DATE_SOON,
                    "'iOS'ta sepet sayacı güncellenmiyor' görevinin teslimi bugün.", p, bug, days_ago=0)
        self.notify("elif", NotificationType.TASK_REJECTED, "'Uygulama içi sohbet' öneriniz reddedildi.",
                    p, days_ago=6, read=True)

    # 2. Daha küçük, yeni başlamış proje
    def website_project(self):
        p = self.project(
            "Kurumsal Web Sitesi Yenileme",
            "Şirket tanıtım sitesinin yeni kurumsal kimliğe göre yenilenmesi.",
            -7, 30, "selin", ["selin", "zeynep", "elif", "can"],
        )
        lb = self.labels(p, ("tasarım", "#DB2777"), ("içerik", "#0891B2"), ("frontend", "#7C3AED"))
        s = self.sprint(p, "Sprint 1", "Tasarım ve içerik", -7, 6, 30)
        self.task(p, "Site haritası ve içerik planı", T.DONE, "selin", P.YUKSEK, 3, -7, -4, sprint=s,
                  labels=[lb["içerik"]], done=-4, by="selin")
        self.task(p, "Ana sayfa tasarımı", T.REVIEW_TESTING, "zeynep", P.YUKSEK, 5, -5, 1, sprint=s,
                  labels=[lb["tasarım"]], by="selin")
        self.task(p, "Hakkımızda ve iletişim sayfaları", T.IN_PROGRESS, "elif", P.ORTA, 3, -1, 4, sprint=s,
                  labels=[lb["frontend"]], by="selin")
        self.task(p, "Blog altyapısı", T.TODO, "elif", P.DUSUK, 5, 5, 15, labels=[lb["frontend"]], by="selin")
        self.task(p, "Erişilebilirlik kontrolleri", T.TODO, "can", P.ORTA, 2, 8, 12, by="selin")
        self.task(p, "Kurumsal fotoğraf seçimi", T.TODO, None, P.DUSUK, None, None, None, by="selin")

    # 3. Neredeyse biten proje (dashboard'da yüksek ilerleme)
    def training_project(self):
        p = self.project(
            "İç Eğitim Portalı",
            "Çalışanlar için video eğitim ve sınav portalı.",
            -60, 5, "deniz", ["deniz", "burak", "can", "ece"],
        )
        s = self.sprint(p, "Son sprint", "Yayına alma", -10, 3, 20)
        for title, who, pts, done in [
            ("Video oynatıcı", "burak", 5, -40), ("Sınav modülü", "burak", 8, -25),
            ("Sertifika üretimi", "burak", 3, -12), ("Yük testi", "can", 3, -6),
            ("Canlı ortam kurulumu", "ece", 5, -4),
        ]:
            self.task(p, title, T.DONE, who, P.ORTA, pts, done - 10, done, done=done,
                      sprint=s if done > -10 else None)
        self.task(p, "Kullanıcı kılavuzu", T.REVIEW_TESTING, "can", P.DUSUK, 2, -3, 2, sprint=s)


# --- Komut satırı --------------------------------------------------------------------------------


def describe_database() -> str:
    url = make_url(settings.DATABASE_URL)
    if url.get_backend_name() == "sqlite":
        return f"SQLite ({url.database})"
    return f"{url.get_backend_name()} · {url.host or 'yerel'} · {url.database}"


def is_sqlite() -> bool:
    return make_url(settings.DATABASE_URL).get_backend_name() == "sqlite"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LUNO final demosu verisi (#374)")
    parser.add_argument("--yukle", action="store_true", help="Demo verisini ekle")
    parser.add_argument("--yenile", action="store_true", help="--yukle ile: önce eski demo verisini sil")
    parser.add_argument("--sil", action="store_true", help="Yalnızca demo verisini sil")
    parser.add_argument("--sayim", action="store_true", help="Tablo satır sayılarını yazdır")
    parser.add_argument("--onayla", action="store_true", help="SQLite dışı veritabanına yazmayı onayla")
    args = parser.parse_args(argv)

    print(f"Veritabanı: {describe_database()}")
    writes = args.yukle or args.sil
    if writes and not is_sqlite() and not args.onayla:
        print("Bu yerel bir SQLite veritabanı değil. Yazmak için komuta --onayla ekleyin "
              "(önce yedek alın: docs/demo/canli-demo-verisi.md).")
        return 2
    if args.yenile and not args.yukle:
        print("--yenile yalnızca --yukle ile kullanılır.")
        return 2
    if args.yukle and args.sil:
        print("--yukle ve --sil birlikte kullanılamaz (yenilemek için --yukle --yenile).")
        return 2

    with SessionLocal() as db:
        if args.sayim:
            for name, count in table_counts(db).items():
                print(f"  {name:<28} {count}")
            if not writes:
                return 0

        if not writes:
            print("Kuru çalıştırma: hiçbir şey yazılmadı.")
            print(f"  Demo verisi yüklü mü: {'evet' if demo_exists(db) else 'hayır'}")
            print(f"  Demo hesapları: {', '.join(DEMO_EMAILS)}")
            print("  Yüklemek için: --yukle (canlıda ayrıca --onayla). Yardım: --help")
            return 0

        try:
            if args.sil or args.yenile:
                removed = remove_demo(db)
                print(f"Silinecek demo verisi: {removed['users']} kullanıcı, {removed['projects']} proje.")
            if args.yukle:
                password = check_password(os.environ.get(PASSWORD_ENV))
                counts = load_demo(db, password)
            db.commit()
        except DemoSeedError as exc:
            db.rollback()
            print(f"Durduruldu, hiçbir şey yazılmadı: {exc}")
            return 1
        except Exception:
            db.rollback()
            print("Beklenmeyen hata, hiçbir şey yazılmadı.")
            raise

    if args.yukle:
        print(
            "Demo verisi yüklendi: "
            + ", ".join(f"{counts[k]} {name}" for k, name in COUNT_NAMES.items())
            + f". Giriş: {USERS[0].email} (yönetici), şifre {PASSWORD_ENV} değişkenindeki değer."
        )
    else:
        print("Demo verisi silindi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
