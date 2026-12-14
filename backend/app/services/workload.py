"""Proje iş yükü ve dağılım önerisi (US-025, US-050; FR-073, FR-076; sözleşme 12.4).

Açık puan hesabı atamadaki kapasite kontrolüyle (6.6, app/services/capacity.py) aynıdır:
kişiye atanmış TODO, IN_PROGRESS, REVIEW_TESTING görevlerin efor puanı; puansız görev 0.

Dağılım önerisi kural tabanlıdır (LLM kullanılmaz) ve veritabanına yazmaz:

1. Kapasitesi aşılan üyeler en çok aşandan başlayarak ele alınır.
2. Taşınabilecek görevler: o kişideki **henüz başlanmamış (TODO)** ve **puanı olan** görevler.
   Üzerinde çalışılan (IN_PROGRESS, REVIEW_TESTING) görev önerilmez.
3. Görev seçimi: aşımı tek başına kapatan en küçük görev; yoksa en büyük görev
   (en az sayıda taşımayla dengelemek için).
4. Alıcı: kapasitesi tanımlı ve görevi aldıktan sonra kapasitesini aşmayan üye; en çok boş
   yeri kalan seçilir. Kapasitesi tanımsız üyeye öneri yapılmaz (yükü bilinemez, FR-074).
5. Her öneriden sonra yükler güncellenir; kişi kapasitesinin altına inene veya taşınabilecek
   görev kalmayana kadar devam edilir.

Öneriler yalnızca öneridir; yönetici uygulamak isterse 6.6 ile atamayı değiştirir.
"""

from dataclasses import dataclass, field

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.enums import OPEN_TASK_STATUSES, TaskStatus
from app.models.project_member import ProjectMember
from app.models.task import Task
from app.models.user import User


@dataclass
class MemberLoad:
    user: User
    open_points: int
    capacity_points: int | None

    @property
    def is_over_capacity(self) -> bool:
        return self.capacity_points is not None and self.open_points > self.capacity_points


@dataclass
class Suggestion:
    task: Task
    from_user: User
    to_user: User


@dataclass
class ProjectWorkload:
    members: list[MemberLoad]
    suggestions: list[Suggestion] = field(default_factory=list)


def load_project_workload(db: Session, project_id: int) -> ProjectWorkload:
    """Projedeki üyelerin açık puanları, kapasiteleri ve dağılım önerileri."""
    points = dict(
        db.query(Task.assignee_id, func.coalesce(func.sum(func.coalesce(Task.story_points, 0)), 0))
        .filter(
            Task.project_id == project_id,
            Task.assignee_id.isnot(None),
            Task.status.in_(OPEN_TASK_STATUSES),
        )
        .group_by(Task.assignee_id)
        .all()
    )
    rows = (
        db.query(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .filter(ProjectMember.project_id == project_id)
        .order_by(User.full_name.asc(), User.id.asc())
        .all()
    )
    members = [
        MemberLoad(user=user, open_points=int(points.get(user.id, 0)), capacity_points=member.capacity_points)
        for member, user in rows
    ]
    return ProjectWorkload(members=members, suggestions=suggest_redistribution(db, project_id, members))


def suggest_redistribution(db: Session, project_id: int, members: list[MemberLoad]) -> list[Suggestion]:
    """Kapasitesi aşılan üyelerin başlanmamış görevleri için alıcı önerir (yukarıdaki kurallar)."""
    over = [m for m in members if m.is_over_capacity]
    if not over:
        return []

    load = {m.user.id: m.open_points for m in members}
    capacity = {m.user.id: m.capacity_points for m in members}
    receivers = [m for m in members if m.capacity_points is not None]

    movable = (
        db.query(Task)
        .filter(
            Task.project_id == project_id,
            Task.assignee_id.in_([m.user.id for m in over]),
            Task.status == TaskStatus.TODO,
            Task.story_points.isnot(None),
            Task.story_points > 0,
        )
        .order_by(Task.id.asc())
        .all()
    )
    tasks_by_user: dict[int, list[Task]] = {}
    for task in movable:
        tasks_by_user.setdefault(task.assignee_id, []).append(task)

    suggestions: list[Suggestion] = []
    over.sort(key=lambda m: (-(m.open_points - m.capacity_points), m.user.full_name, m.user.id))
    for giver in over:
        remaining = tasks_by_user.get(giver.user.id, [])
        while load[giver.user.id] > capacity[giver.user.id] and remaining:
            excess = load[giver.user.id] - capacity[giver.user.id]
            choice = None
            for task in sorted(remaining, key=lambda t: _task_order(t, excess)):
                receiver = _best_receiver(receivers, giver.user.id, task.story_points, load, capacity)
                if receiver is not None:
                    choice = (task, receiver)
                    break
            if choice is None:
                break
            task, receiver = choice
            remaining.remove(task)
            load[giver.user.id] -= task.story_points
            load[receiver.user.id] += task.story_points
            suggestions.append(Suggestion(task=task, from_user=giver.user, to_user=receiver.user))
    return suggestions


def _task_order(task: Task, excess: int) -> tuple:
    """Aşımı tek başına kapatan en küçük görev önce; yoksa büyükten küçüğe."""
    points = task.story_points
    if points >= excess:
        return (0, points, task.id)
    return (1, -points, task.id)


def _best_receiver(receivers, giver_id, points, load, capacity):
    """Görevi aldıktan sonra kapasitesini aşmayan, en çok boş yeri kalan üye."""
    fitting = [
        m for m in receivers
        if m.user.id != giver_id and load[m.user.id] + points <= capacity[m.user.id]
    ]
    if not fitting:
        return None
    return min(
        fitting,
        key=lambda m: (-(capacity[m.user.id] - load[m.user.id] - points), m.user.full_name, m.user.id),
    )
