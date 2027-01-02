"""Track availability changes and pending approvals."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "7b82a03e7a12"
down_revision: Union[str, None] = "ce462b74d8a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "availability_changes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("employee_profile_id", sa.Integer, sa.ForeignKey("employee_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_availability_changes_employee_profile_id", "availability_changes", ["employee_profile_id"])
    op.create_table(
        "availability_requests",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("employee_profile_id", sa.Integer, sa.ForeignKey("employee_profiles.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("rules", sa.JSON, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("availability_requests")
    op.drop_index("ix_availability_changes_employee_profile_id", table_name="availability_changes")
    op.drop_table("availability_changes")
