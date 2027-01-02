from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, selectinload

from app.checklists import CHECKLISTS, position_label
from app.db import get_db
from app.dependencies import require_manager
from app.schedule_publication import published_shift_filter
from app.models import (
    ChecklistCompletion,
    EmployeeProfile,
    OperatingHours,
    OperatingHoursOverride,
    Schedule,
    Shift,
    User,
    UserRole,
)
from app.schemas import (
    ChecklistTaskOut,
    ChecklistTaskUpdate,
    ChecklistTaskUpdateOut,
    EmployeeChecklistOut,
    EmployeeChecklistsOut,
    TeamChecklistsOut,
    TeamEmployeeChecklistOut,
)


router = APIRouter(prefix="/api/checklists", tags=["checklists"])
ChecklistType = Literal["opening", "closing"]
AREAS = {"concessions", "ushers"}
# How close to opening or closing time a shift must start or end to count for it.
SHIFT_EDGE_WINDOW = timedelta(hours=1)


def _employee_profile(user: User) -> EmployeeProfile:
    profile = user.employee_profile
    if profile is None or not profile.active:
        raise HTTPException(
            status_code=409,
            detail="Your account is not linked to an active employee profile.",
        )
    return profile


def _is_manager(profile: EmployeeProfile) -> bool:
    if profile.user is not None and profile.user.role == UserRole.MANAGER:
        return True
    return any(
        position.active and position.name.casefold() == "manager"
        for position in profile.positions
    )


def _shift_types(db: Session, profile_id: int, service_date: date) -> list[ChecklistType]:
    """Which checklists the published shifts of this person cover on a date."""
    day_start = datetime.combine(service_date, time.min)
    shifts = (
        db.query(Shift)
        .join(Schedule, Shift.schedule_id == Schedule.id)
        .filter(
            published_shift_filter(),
            Shift.employee_profile_id == profile_id,
            Shift.starts_at >= day_start,
            Shift.starts_at < day_start + timedelta(days=1),
        )
        .all()
    )
    if not shifts:
        return []

    hours = (
        db.query(OperatingHoursOverride)
        .filter(OperatingHoursOverride.service_date == service_date)
        .first()
    ) or (
        db.query(OperatingHours)
        .filter(OperatingHours.weekday == (service_date.weekday() + 1) % 7)
        .first()
    )
    if hours is None or hours.is_closed or hours.opens_at is None or hours.closes_at is None:
        return ["opening", "closing"]

    opens_at = datetime.combine(service_date, hours.opens_at)
    closes_at = datetime.combine(service_date, hours.closes_at)
    if closes_at <= opens_at:
        closes_at += timedelta(days=1)

    types: set[str] = set()
    for shift in shifts:
        after_open = shift.starts_at.replace(tzinfo=None) - opens_at
        before_close = closes_at - shift.ends_at.replace(tzinfo=None)
        covered = set()
        if after_open <= SHIFT_EDGE_WINDOW:
            covered.add("opening")
        if before_close <= SHIFT_EDGE_WINDOW:
            covered.add("closing")
        # A mid-day shift gets whichever end of the day it is closer to.
        types |= covered or {"opening" if after_open <= before_close else "closing"}
    return [kind for kind in ("opening", "closing") if kind in types]


def _task_definition(
    position: str,
    checklist_type: str,
    task_key: str,
):
    tasks = CHECKLISTS.get((position, checklist_type))
    if tasks is None:
        return None
    return next((task for task in tasks if task.key == task_key), None)


def _build_checklists(
    positions: set[str],
    completion_by_key: dict[tuple[str, str, str], datetime],
    now: datetime,
) -> list[EmployeeChecklistOut]:
    checklists: list[EmployeeChecklistOut] = []
    checklist_types: tuple[ChecklistType, ...] = ("opening", "closing")
    for position in ("concessions", "ushers"):
        if position not in positions:
            continue
        for checklist_type in checklist_types:
            task_outputs: list[ChecklistTaskOut] = []
            for task in CHECKLISTS[(position, checklist_type)]:
                completed_at = completion_by_key.get(
                    (position, checklist_type, task.key)
                )
                if completed_at is not None and completed_at.tzinfo is None:
                    completed_at = completed_at.replace(tzinfo=timezone.utc)
                completed = completed_at is not None
                if completed and task.repeat_minutes is not None:
                    completed = now - completed_at < timedelta(
                        minutes=task.repeat_minutes
                    )
                task_outputs.append(
                    ChecklistTaskOut(
                        key=task.key,
                        text=task.text,
                        repeat_minutes=task.repeat_minutes,
                        completed=completed,
                        completed_at=completed_at,
                    )
                )
            checklists.append(
                EmployeeChecklistOut(
                    position_key=position,
                    position_name=position_label(position),
                    checklist_type=checklist_type,
                    tasks=task_outputs,
                )
            )
    return checklists


@router.get("", response_model=EmployeeChecklistsOut)
def get_employee_checklists(
    service_date: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
):
    if service_date is None:
        service_date = date.today()
    profile = _employee_profile(user)
    completions = (
        db.query(ChecklistCompletion)
        .filter(
            ChecklistCompletion.employee_profile_id == profile.id,
            ChecklistCompletion.service_date == service_date,
        )
        .all()
    )
    completion_by_key = {
        (row.position_key, row.checklist_type, row.task_key): row.completed_at
        for row in completions
    }
    return EmployeeChecklistsOut(
        service_date=service_date,
        shift_types=_shift_types(db, profile.id, service_date),
        checklists=_build_checklists(
            AREAS,
            completion_by_key,
            datetime.now(timezone.utc),
        ),
    )


@router.get("/team", response_model=TeamChecklistsOut)
def get_team_checklists(
    service_date: date | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    if service_date is None:
        service_date = date.today()
    employees = (
        db.query(EmployeeProfile)
        .options(selectinload(EmployeeProfile.positions))
        .filter(EmployeeProfile.active.is_(True))
        .order_by(EmployeeProfile.last_name, EmployeeProfile.first_name)
        .all()
    )
    employee_ids = [employee.id for employee in employees]
    completions = (
        db.query(ChecklistCompletion)
        .filter(
            ChecklistCompletion.employee_profile_id.in_(employee_ids),
            ChecklistCompletion.service_date == service_date,
        )
        .all()
        if employee_ids
        else []
    )
    completions_by_employee: dict[
        int, dict[tuple[str, str, str], datetime]
    ] = {}
    for row in completions:
        completions_by_employee.setdefault(row.employee_profile_id, {})[
            (row.position_key, row.checklist_type, row.task_key)
        ] = row.completed_at

    now = datetime.now(timezone.utc)
    checklists: list[TeamEmployeeChecklistOut] = []
    for employee in employees:
        completed = completions_by_employee.get(employee.id, {})
        shift_types = (
            _shift_types(db, employee.id, service_date) if _is_manager(employee) else []
        )
        used = {(position, kind) for position, kind, _task in completed}
        for checklist in _build_checklists(AREAS, completed, now):
            if (
                checklist.checklist_type not in shift_types
                and (checklist.position_key, checklist.checklist_type) not in used
            ):
                continue
            checklists.append(
                TeamEmployeeChecklistOut(
                    **checklist.model_dump(),
                    employee_profile_id=employee.id,
                    employee_name=f"{employee.first_name} {employee.last_name}",
                )
            )
    return TeamChecklistsOut(service_date=service_date, checklists=checklists)


@router.put(
    "/{position}/{checklist_type}/{task_key}",
    response_model=ChecklistTaskUpdateOut,
)
def update_checklist_task(
    position: Literal["concessions", "ushers"],
    checklist_type: Literal["opening", "closing"],
    task_key: str,
    payload: ChecklistTaskUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
):
    profile = _employee_profile(user)
    task = _task_definition(position, checklist_type, task_key)
    if task is None:
        raise HTTPException(status_code=404, detail="Checklist task not found.")

    completion = (
        db.query(ChecklistCompletion)
        .filter(
            ChecklistCompletion.employee_profile_id == profile.id,
            ChecklistCompletion.service_date == payload.service_date,
            ChecklistCompletion.checklist_type == checklist_type,
            ChecklistCompletion.position_key == position,
            ChecklistCompletion.task_key == task.key,
        )
        .first()
    )
    if payload.completed:
        completed_at = datetime.now(timezone.utc)
        if completion is None:
            completion = ChecklistCompletion(
                employee_profile_id=profile.id,
                service_date=payload.service_date,
                checklist_type=checklist_type,
                position_key=position,
                task_key=task.key,
                completed_at=completed_at,
            )
            db.add(completion)
        else:
            completion.completed_at = completed_at
    else:
        completed_at = None
        if completion is not None:
            db.delete(completion)
    db.commit()
    return ChecklistTaskUpdateOut(completed_at=completed_at)
