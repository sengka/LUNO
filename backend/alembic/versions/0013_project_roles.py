"""project_members.project_role: proje bazlı roller (#388)

Mevcut veri taşınır: sistem rolü YONETICI olan üyeler üyesi oldukları projelerde
YONETICI olur, diğer herkes EKIP_UYESI olur. Böylece değişiklikten önce yapılabilen
her işlem değişiklikten sonra da yapılabilir.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: Union[str, Sequence[str], None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("project_members") as batch:
        batch.add_column(
            sa.Column(
                "project_role",
                sa.String(length=20),
                nullable=False,
                server_default="EKIP_UYESI",
            )
        )
        batch.create_check_constraint(
            "ck_project_members_project_role",
            "project_role IN ('YONETICI', 'EKIP_UYESI')",
        )

    op.execute(
        """
        UPDATE project_members
        SET project_role = 'YONETICI'
        WHERE user_id IN (SELECT id FROM users WHERE role = 'YONETICI')
        """
    )


def downgrade() -> None:
    with op.batch_alter_table("project_members") as batch:
        batch.drop_constraint("ck_project_members_project_role", type_="check")
        batch.drop_column("project_role")
