"""Preserve existing published schedules while splitting publication."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "3c492c816a50"
down_revision: Union[str, None] = "7b82a03e7a12"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("schedules", sa.Column("manager_published", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("schedules", sa.Column("staff_published", sa.Boolean, nullable=False, server_default=sa.false()))
    schedules = sa.table("schedules", sa.column("status", sa.String), sa.column("manager_published", sa.Boolean), sa.column("staff_published", sa.Boolean))
    op.get_bind().execute(schedules.update().where(sa.text("status = 'PUBLISHED'")).values(manager_published=True, staff_published=True))


def downgrade() -> None:
    raise RuntimeError("Independent schedule publication cannot be downgraded without losing publication state.")
