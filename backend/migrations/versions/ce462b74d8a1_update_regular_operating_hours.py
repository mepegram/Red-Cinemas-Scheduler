"""Update regular operating hours."""
from datetime import time
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "ce462b74d8a1"
down_revision: Union[str, None] = "2e917c31a4d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    hours = sa.table(
        "operating_hours",
        sa.column("weekday", sa.Integer),
        sa.column("is_closed", sa.Boolean),
        sa.column("opens_at", sa.Time),
        sa.column("closes_at", sa.Time),
    )
    connection = op.get_bind()
    existing = set(connection.execute(sa.select(hours.c.weekday)).scalars())
    for weekday, opens_at, closes_at in (
        (0, time(11), time(22)),
        (1, time(13), time(21)),
        (2, time(13), time(21)),
        (3, time(13), time(21)),
        (4, time(13), time(21)),
        (5, time(11), time(23)),
        (6, time(11), time(23)),
    ):
        values = {
            "is_closed": False,
            "opens_at": opens_at,
            "closes_at": closes_at,
        }
        if weekday in existing:
            connection.execute(hours.update().where(hours.c.weekday == weekday).values(**values))
        else:
            connection.execute(hours.insert().values(weekday=weekday, **values))


def downgrade() -> None:
    raise RuntimeError("Previous custom operating hours cannot be restored automatically.")
