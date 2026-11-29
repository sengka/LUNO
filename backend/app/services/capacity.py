"""Atamada kapasite kuralları (sözleşme 6.6, FR-073 – FR-074; US-025, US-044).

US-044 (bu modülün kapsamı): Bir üyenin kapasite sınırı tanımlı değilse
(`project_members.capacity_points` = `null`) kapasite kontrolü **yapılmaz**; atama
engellenmez ve uyarı verilmez (FR-074). Kapasite tanımsız üyeye atama, kapasite
özelliği hiç yokmuş gibi davranır.

US-025 (#283): Kapasitesi tanımlı üyede, kişinin bu projedeki açık görevlerinin
(TODO, IN_PROGRESS, REVIEW_TESTING) efor puanı toplamı ile atanan görevin puanı kapasiteyi
aşıyorsa ve `confirm_over_capacity` `false` ise atama yapılmaz, 409 `CAPACITY_EXCEEDED`
döner (FR-073). Yönetici "Yine de ata" derse aynı istek `confirm_over_capacity: true` ile
gelir ve atama yapılır. Kapasite tanımsız üye için erken çıkış (FR-074) aşağıda değişmeden
kalır; kural ondan sonra çalışır.

Puanı olmayan görev 0 puan sayılır. Kapasite üyelikte (proje bazında) tutulduğu için yalnızca
aynı projedeki görevler sayılır.
"""

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import CustomAPIException
from app.models.enums import OPEN_TASK_STATUSES
from app.models.project_member import ProjectMember
from app.models.task import Task
from app.models.user import User

# 409 yanıtındaki önerilen üye sayısı üst sınırı (US-050'nin basit hali; ayrıntısı Sprint 9)
MAX_SUGGESTED_MEMBERS = 3


def member_capacity_points(db: Session, project_id: int, user_id: int) -> int | None:
    """Üyenin kapasite sınırı. Üye değilse veya sınır tanımsızsa None (FR-074).

    Kapasite üyelikte tutulur (5.11); tanımsız kapasite `null` olarak döner.
    """
    return (
        db.query(ProjectMember.capacity_points)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
        .scalar()
    )


def capacity_check_required(db: Session, project_id: int, user_id: int) -> bool:
    """Bu üye için kapasite kontrolü yapılmalı mı? (FR-074, US-044)

    Kapasite tanımsızsa False döner: atama engellenmez, uyarı verilmez.
    """
    return member_capacity_points(db, project_id, user_id) is not None


def ensure_assignment_capacity(
    db: Session,
    project_id: int,
    assignee_id: int | None,
    confirm_over_capacity: bool = False,
    *,
    task_points: int = 0,
    exclude_task_id: int | None = None,
) -> None:
    """Atamayı kapasite açısından denetler (sözleşme 6.6).

    Atama kaldırılıyorsa (`assignee_id` None) veya üyenin kapasitesi tanımsızsa hiçbir
    kontrol yapılmaz ve hiçbir uyarı üretilmez (FR-074, US-044).

    Kapasitesi tanımlıysa: açık görev puanları + `task_points` kapasiteyi aşıyorsa ve
    `confirm_over_capacity` false ise 409 CAPACITY_EXCEEDED (FR-073). `exclude_task_id`,
    atanmakta olan görevin kendisidir; kişide zaten açıksa iki kez sayılmaz.
    """
    if assignee_id is None:
        return
    if not capacity_check_required(db, project_id, assignee_id):
        return
    # US-025 (#283): kapasitesi tanımlı üyede aşım kontrolü ve 409 CAPACITY_EXCEEDED.
    # Kapasite tanımsız üye yukarıda döndüğü için US-044 etkilenmez.
    if confirm_over_capacity:
        return

    capacity = member_capacity_points(db, project_id, assignee_id)
    current = open_points(db, project_id, assignee_id, exclude_task_id=exclude_task_id)
    total = current + task_points
    if total <= capacity:
        return

    user = db.get(User, assignee_id)
    raise CustomAPIException(
        status_code=409,
        code="CAPACITY_EXCEEDED",
        message=f"{possessive(user.full_name)} kapasitesi aşılacak ({total} / {capacity} puan).",
        details={
            "user": _user_summary(user),
            "current_points": current,
            "task_points": task_points,
            "total_points": total,
            "capacity_points": capacity,
            "suggested_members": suggested_members(
                db, project_id, task_points, exclude_user_id=assignee_id, exclude_task_id=exclude_task_id
            ),
        },
    )


def open_points(
    db: Session, project_id: int, user_id: int, exclude_task_id: int | None = None
) -> int:
    """Üyenin bu projedeki açık (DONE olmayan aktif) görevlerinin efor puanı toplamı.

    Puansız görev 0 sayılır. `exclude_task_id` verilirse o görev sayılmaz (atanmakta olan
    görev kişide zaten açık duruyorsa iki kez sayılmasın diye).
    """
    query = db.query(func.coalesce(func.sum(func.coalesce(Task.story_points, 0)), 0)).filter(
        Task.project_id == project_id,
        Task.assignee_id == user_id,
        Task.status.in_(OPEN_TASK_STATUSES),
    )
    if exclude_task_id is not None:
        query = query.filter(Task.id != exclude_task_id)
    return int(query.scalar() or 0)


def suggested_members(
    db: Session,
    project_id: int,
    task_points: int,
    exclude_user_id: int,
    exclude_task_id: int | None = None,
) -> list[dict]:
    """Görevi kapasitesini aşmadan alabilecek üyeler (409 yanıtındaki `suggested_members`).

    Kapasitesi tanımlı ve atamadan sonra kapasitesi aşılmayan üyeler, en boş olandan
    başlayarak en fazla `MAX_SUGGESTED_MEMBERS` kişi. Kapasitesi tanımsız üyeler öneriye
    girmez. `total_points` üyenin şu anki açık puanıdır (sözleşme 6.6 örneği).
    """
    members = (
        db.query(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .filter(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id != exclude_user_id,
            ProjectMember.capacity_points.isnot(None),
        )
        .all()
    )
    candidates = []
    for member, user in members:
        points = open_points(db, project_id, user.id, exclude_task_id=exclude_task_id)
        if points + task_points <= member.capacity_points:
            candidates.append((points, user.full_name, user, member.capacity_points))
    candidates.sort(key=lambda item: (item[0], item[1]))
    return [
        {"user": _user_summary(user), "total_points": points, "capacity_points": capacity}
        for points, _, user, capacity in candidates[:MAX_SUGGESTED_MEMBERS]
    ]


_VOWELS = "aeıioöuüAEIİOÖUÜ"
_SUFFIX_BY_VOWEL = {"a": "ın", "ı": "ın", "e": "in", "i": "in", "o": "un", "u": "un", "ö": "ün", "ü": "ün"}


def possessive(name: str) -> str:
    """Ada Türkçe ilgi eki ekler: "Ayşe Yılmaz" → "Ayşe Yılmaz'ın", "Esra Musul" → "Esra Musul'un",
    "Ayşe" → "Ayşe'nin" (son ünlüye göre; ünlüyle bitiyorsa araya "n" girer)."""
    name = name.strip()
    last_vowel = next((ch for ch in reversed(name) if ch in _VOWELS), None)
    if last_vowel is None:
        return f"{name}'in"
    lower = {"I": "ı", "İ": "i"}.get(last_vowel, last_vowel.lower())
    suffix = _SUFFIX_BY_VOWEL[lower]
    if name[-1] in _VOWELS:
        suffix = "n" + suffix
    return f"{name}'{suffix}"


def _user_summary(user: User) -> dict:
    return {"id": user.id, "full_name": user.full_name, "avatar_url": getattr(user, "avatar_url", None)}
