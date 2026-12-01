"""Görev bağımlılığı kuralları (US-047, FR-040; sözleşme 6.12).

"A görevi B'ye bağımlıdır" = A, B bitmeden başlayamaz. Kurallar:

- Bağımlılık yalnızca aynı projedeki görevler arasında kurulabilir (400 `DIFFERENT_PROJECT`).
- Görev kendisine bağımlı olamaz ve zincirde döngü oluşamaz (400 `CIRCULAR_DEPENDENCY`).
- Aynı bağımlılığı ikinci kez eklemek bir şeyi değiştirmez; var olmayan bağımlılığı
  kaldırmak da hata değildir (iki istek de aynı sonucu verir).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    CircularDependencyException,
    DifferentProjectException,
    TaskNotFoundException,
)
from app.models.task import Task, task_dependencies


def _direct_dependency_ids(db: Session, task_ids: set[int]) -> set[int]:
    """Verilen görevlerin doğrudan bağımlı olduğu görev id'leri."""
    if not task_ids:
        return set()
    rows = db.execute(
        select(task_dependencies.c.depends_on_id).where(
            task_dependencies.c.task_id.in_(task_ids)
        )
    ).all()
    return {row[0] for row in rows}


def dependency_chain_ids(db: Session, task_id: int) -> set[int]:
    """Görevin doğrudan ve dolaylı olarak beklediği tüm görevler (zincirin tamamı)."""
    seen: set[int] = set()
    frontier = {task_id}
    while frontier:
        frontier = _direct_dependency_ids(db, frontier) - seen
        seen |= frontier
    return seen


def would_create_cycle(db: Session, task_id: int, depends_on_id: int) -> bool:
    """`task_id` → `depends_on_id` bağımlılığı döngü oluşturur mu?

    Kendine bağımlılık doğrudan döngüdür. Diğer durumda, hedef görev zincirinde bu görev
    zaten bekleniyorsa yeni bağımlılık döngü kapatır.
    """
    if task_id == depends_on_id:
        return True
    return task_id in dependency_chain_ids(db, depends_on_id)


def _get_task(db: Session, task_id: int) -> Task:
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise TaskNotFoundException()
    return task


def add_dependency(db: Session, task: Task, depends_on_id: int) -> Task:
    """Göreve bağımlılık ekler (6.12). Kurallara aykırıysa 400, görev yoksa 404."""
    target = _get_task(db, depends_on_id)

    if target.project_id != task.project_id:
        raise DifferentProjectException()

    if would_create_cycle(db, task.id, depends_on_id):
        raise CircularDependencyException()

    if target.id not in {existing.id for existing in task.depends_on_tasks}:
        task.depends_on_tasks.append(target)
        db.commit()
        db.refresh(task)
    return task


def remove_dependency(db: Session, task: Task, depends_on_id: int) -> None:
    """Bağımlılığı kaldırır (6.12). Bağımlılık yoksa bir şey değişmez."""
    existing = next(
        (item for item in task.depends_on_tasks if item.id == depends_on_id),
        None,
    )
    if existing is None:
        return
    task.depends_on_tasks.remove(existing)
    db.commit()
