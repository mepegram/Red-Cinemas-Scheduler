"""Add employee opening and closing checklist progress."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "81d2a8c39f41"
down_revision: Union[str, None] = "5a1c8d7e4f20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "checklist_completions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("employee_profile_id", sa.Integer(), nullable=False),
        sa.Column("service_date", sa.Date(), nullable=False),
        sa.Column("checklist_type", sa.String(length=16), nullable=False),
        sa.Column("position_key", sa.String(length=20), nullable=False),
        sa.Column("task_key", sa.String(length=60), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["employee_profile_id"],
            ["employee_profiles.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "employee_profile_id",
            "service_date",
            "checklist_type",
            "position_key",
            "task_key",
            name="uq_checklist_completion_employee_day_task",
        ),
    )


def downgrade() -> None:
    op.drop_table("checklist_completions")
