"""Add manager-role employee invitations.

Revision ID: 5a1c8d7e4f20
Revises: 3d744d7d5478
Create Date: 2026-12-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5a1c8d7e4f20"
down_revision: Union[str, None] = "3d744d7d5478"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "employee_invitations",
        sa.Column(
            "role",
            sa.String(length=8),
            server_default="EMPLOYEE",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("employee_invitations", "role")
