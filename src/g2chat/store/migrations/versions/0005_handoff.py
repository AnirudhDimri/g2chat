"""Add durable outbound handoff notifications."""

import sqlalchemy as sa
from alembic import op

revision = "0005_handoff"
down_revision = "0004_controls_erasure"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "handoff_notifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.Uuid(),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("body", sa.JSON(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_handoff_due", "handoff_notifications", ["next_attempt_at"])


def downgrade() -> None:
    op.drop_index("ix_handoff_due", table_name="handoff_notifications")
    op.drop_table("handoff_notifications")
