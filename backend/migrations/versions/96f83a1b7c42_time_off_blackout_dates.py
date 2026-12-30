"""Add manager-managed time-off blackout dates."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "96f83a1b7c42"
down_revision: Union[str, None] = "81d2a8c39f41"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "time_off_blackout_dates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("blackout_date", sa.Date(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("blackout_date", name="uq_time_off_blackout_date"),
    )


def downgrade() -> None:
    op.drop_table("time_off_blackout_dates")
