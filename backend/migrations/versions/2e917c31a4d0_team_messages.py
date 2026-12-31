"""Add team chat and announcements."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "2e917c31a4d0"
down_revision: Union[str, None] = "96f83a1b7c42"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "team_messages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("author_id", sa.Integer(), nullable=False),
        sa.Column("content", sa.String(length=2000), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_team_messages_channel", "team_messages", ["channel"])


def downgrade() -> None:
    op.drop_index("ix_team_messages_channel", table_name="team_messages")
    op.drop_table("team_messages")
