"""notification_preferences: Bildirim tercihleri (US-036, US-038, US-048; #350)

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-02

Her kullanıcı için en fazla bir satır. Mevcut kullanıcılar için satır oluşturulmaz:
kaydı olmayan kullanıcı varsayılanları kullanır (uygulama içi açık, e-posta ve haftalık özet
kapalı; app/services/notification_preferences.py). Bu yüzden mevcut veri değişmez.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011"
down_revision: Union[str, Sequence[str], None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "notification_preferences",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("in_app_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("email_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("weekly_summary_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade() -> None:
    op.drop_table("notification_preferences")
