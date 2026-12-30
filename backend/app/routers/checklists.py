from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.checklists import CHECKLISTS, position_key, position_label
from app.db import get_db
from app.dependencies import get_current_user
from app.models import ChecklistCompletion, EmployeeProfile, User
from app.schemas import (
    ChecklistTaskOut,
    ChecklistTaskUpdate,
    ChecklistTaskUpdateOut,
    EmployeeChecklistOut,
    EmployeeChecklistsOut,
)


router = APIRouter(prefix="/api/checklists", tags=["checklists"])
ChecklistType = Literal["opening", "closing"]


def _employee_profile(user: User) -> EmployeeProfile:
    profile = user.employee_profile
    if profile is None or not profile.active:
        raise HTTPException(
            status_code=409,
            detail="Your account is not linked to an active employee profile.",
        )
    return profile


def _available_positions(profile: EmployeeProfile) -> set[str]:
    return {
        key
        for position in profile.positions
        if position.active
        if (key := position_key(position.name)) is not None
    }


def _task_definition(
    position: str,
    checklist_type: str,
    task_key: str,
):
    tasks = CHECKLISTS.get((position, checklist_type))
    if tasks is None:
        return None
    return next((task for task in tasks if task.key == task_key), None)


@router.get("", response_model=EmployeeChecklistsOut)
def get_employee_checklists(
    service_date: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if service_date is None:
        service_date = date.today()
    profile = _employee_profile(user)
    positions = _available_positions(profile)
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
    now = datetime.now(timezone.utc)
    checklists: list[EmployeeChecklistOut] = []
    checklist_types: tuple[ChecklistType, ...] = ("opening", "closing")
    for position in ("concessions", "ushers"):
        if position not in positions:
            continue
        for checklist_type in checklist_types:
            tasks = CHECKLISTS[(position, checklist_type)]
            task_outputs: list[ChecklistTaskOut] = []
            for task in tasks:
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
    return EmployeeChecklistsOut(
        service_date=service_date,
        checklists=checklists,
    )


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
    user: User = Depends(get_current_user),
):
    profile = _employee_profile(user)
    if position not in _available_positions(profile):
        raise HTTPException(status_code=403, detail="This checklist is not assigned to you.")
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
