from sqlalchemy import and_, func, or_

from app.models import Position, Schedule, ScheduleStatus, Shift


def is_manager_position(position: Position) -> bool:
    return position.name.casefold() == "manager"


def is_shift_published(schedule: Schedule, position: Position) -> bool:
    return schedule.status == ScheduleStatus.PUBLISHED or (
        schedule.manager_published if is_manager_position(position) else schedule.staff_published
    )


def published_shift_filter():
    manager_position = Shift.position.has(func.lower(Position.name) == "manager")
    return or_(
        Schedule.status == ScheduleStatus.PUBLISHED,
        and_(manager_position, Schedule.manager_published.is_(True)),
        and_(~manager_position, Schedule.staff_published.is_(True)),
    )
