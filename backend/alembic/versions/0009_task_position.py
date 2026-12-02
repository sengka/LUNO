"""tasks.position: Kanban sütunu içi sıra (#188, #346; US-015, FR-042)

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-02

Mevcut görevlere sıra verilirken panonun eski görünümü korunur: her sütunda
(aynı proje, durum ve ana görev) görevler id sırasına göre 0, 1, 2, … numaralanır.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009"
down_revision: Union[str, Sequence[str], None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Sütun içindeki sıra = aynı sütunda kendisinden önce eklenmiş görev sayısı.
# Alt sorgu hem SQLite hem PostgreSQL'de çalışır (pencere fonksiyonu gerekmez).
_BACKFILL = """
UPDATE tasks SET position = (
    SELECT COUNT(*) FROM tasks AS earlier
    WHERE earlier.project_id = tasks.project_id
      AND earlier.status = tasks.status
      AND ((earlier.parent_id IS NULL AND tasks.parent_id IS NULL)
           OR earlier.parent_id = tasks.parent_id)
      AND earlier.id < tasks.id
)
"""


def upgrade() -> None:
    op.add_column(
        "tasks",
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute(_BACKFILL)
    op.create_index(
        "ix_tasks_project_id_status_position",
        "tasks",
        ["project_id", "status", "position"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_tasks_project_id_status_position", table_name="tasks")
    op.drop_column("tasks", "position")
