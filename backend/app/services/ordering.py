"""Kanban sütunu içi görev sırası (#188, #346; US-015, FR-042, FR-043; sözleşme 6.5 ve 7.1).

Sıra `tasks.position` alanında tutulur. Bir "sütun", aynı projedeki, aynı durumdaki ve aynı
ana göreve bağlı görevlerden oluşur: `(project_id, status, parent_id)`. Kanban panosu ana
görevleri gösterdiği için pano sütunu `parent_id = NULL` olan gruptur; alt görevler kendi
grubunda sıralanır.

Pozisyonlar her değişiklikten sonra 0'dan başlayarak sıkıştırılır (0, 1, 2, …); böylece
sıra boşluk biriktirmez ve iki görev aynı sırada kalmaz. Yeni görev ve durumu değişen görev,
sıra verilmediğinde hedef sütunun sonuna eklenir.
"""

from sqlalchemy.orm import Session

from app.models.enums import TaskStatus
from app.models.task import Task


def _column_tasks(
    db: Session, project_id: int, status: TaskStatus, parent_id: int | None
) -> list[Task]:
    """Sütundaki görevler, gösterim sırasında (position, sonra eklenme sırası)."""
    query = db.query(Task).filter(Task.project_id == project_id, Task.status == status)
    query = query.filter(Task.parent_id.is_(None) if parent_id is None else Task.parent_id == parent_id)
    return query.order_by(Task.position.asc(), Task.id.asc()).all()


def next_position(
    db: Session, project_id: int, status: TaskStatus, parent_id: int | None = None
) -> int:
    """Sütunun sonundaki sıra numarası (yeni görev buraya eklenir)."""
    return len(_column_tasks(db, project_id, status, parent_id))


def renumber_column(
    db: Session, project_id: int, status: TaskStatus, parent_id: int | None = None
) -> None:
    """Sütundaki sıraları 0, 1, 2, … olacak şekilde sıkıştırır."""
    for index, task in enumerate(_column_tasks(db, project_id, status, parent_id)):
        if task.position != index:
            task.position = index


def move_task(
    db: Session, task: Task, new_status: TaskStatus, position: int | None = None
) -> None:
    """Görevi hedef duruma ve sütun içindeki sıraya taşır (6.5).

    - `position` verilmezse görev hedef sütunun sonuna gider; durum da değişmiyorsa
      (aynı sütun, sıra verilmemiş) hiçbir sıra değişmez.
    - Sütundaki görev sayısından büyük bir sıra, sonuna yerleştirme olarak kabul edilir
      (iki kişi aynı anda kart taşıdığında istek hata vermesin diye).
    - Durum değiştiyse eski sütunun sıraları da sıkıştırılır.
    """
    old_status = task.status
    if new_status == old_status and position is None:
        # Aynı sütunda sıra verilmemiş: taşınacak bir şey yok, sıralar olduğu gibi kalır.
        return

    task.status = new_status
    # Sıra sorguları görevin yeni durumunu görsün; aksi hâlde görev hem eski hem yeni
    # sütunda sayılır ve eski sütunun numaralanması yeni sırayı ezer.
    db.flush()

    siblings = [
        item
        for item in _column_tasks(db, task.project_id, new_status, task.parent_id)
        if item.id != task.id
    ]
    index = len(siblings) if position is None else max(0, min(position, len(siblings)))
    ordered = siblings[:index] + [task] + siblings[index:]
    for new_position, item in enumerate(ordered):
        if item.position != new_position:
            item.position = new_position

    if old_status != new_status:
        db.flush()
        renumber_column(db, task.project_id, old_status, task.parent_id)
