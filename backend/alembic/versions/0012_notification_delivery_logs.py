"""notification_delivery_logs: scheduled notification idempotency (#353, #365)"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: Union[str, Sequence[str], None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "notification_delivery_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("notification_type", sa.String(length=30), nullable=False),
        sa.Column("period_key", sa.String(length=40), nullable=False),
        sa.Column("scope_key", sa.String(length=120), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "notification_type", "period_key", "scope_key",
            name="uq_notification_delivery_period_scope",
        ),
    )
    op.create_index(
        "ix_notification_delivery_logs_user_id",
        "notification_delivery_logs",
        ["user_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_notification_delivery_logs_user_id", table_name="notification_delivery_logs")
    op.drop_table("notification_delivery_logs")
