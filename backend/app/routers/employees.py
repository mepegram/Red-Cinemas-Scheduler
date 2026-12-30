from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.db import get_db
from app.dependencies import require_manager
from app.models import EmployeeInvitation, EmployeeProfile, Position, UserRole
from app.schemas import (
    EmployeeCreate,
    EmployeeOut,
    EmployeeStatusUpdate,
    EmployeeSummaryOut,
    InvitationCreate,
    InvitationOut,
    PositionOut,
)
from app.security import hash_invitation_code


router = APIRouter(prefix="/api/employees", tags=["employees"])


@router.post("", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    db: Session = Depends(get_db),
    _: object = Depends(require_manager),
):
    positions = db.query(Position).filter(Position.id.in_(payload.position_ids)).all()
    if len(positions) != len(set(payload.position_ids)):
        raise HTTPException(status_code=400, detail="One or more position IDs are invalid")

    employee = EmployeeProfile(
        first_name=payload.first_name,
        last_name=payload.last_name,
        employee_id=payload.employee_id,
        email=str(payload.email) if payload.email is not None else None,
        phone=payload.phone,
        employment_status=payload.employment_status,
        preferred_weekly_hours=payload.preferred_weekly_hours,
        hourly_pay_rate=payload.hourly_pay_rate,
        positions=positions,
    )
    db.add(employee)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Employee ID or email already exists")
    db.refresh(employee)
    return employee


@router.get("", response_model=list[EmployeeSummaryOut])
def list_employees(
    db: Session = Depends(get_db),
    _: object = Depends(require_manager),
):
    return (
        db.query(EmployeeProfile)
        .options(selectinload(EmployeeProfile.user))
        .order_by(EmployeeProfile.last_name, EmployeeProfile.first_name)
        .all()
    )


@router.get("/positions", response_model=list[PositionOut])
def list_positions(
    db: Session = Depends(get_db),
    _: object = Depends(require_manager),
):
    return db.query(Position).filter(Position.active.is_(True)).order_by(Position.name).all()


@router.patch("/{employee_id}", response_model=EmployeeSummaryOut)
def update_employee_status(
    employee_id: int,
    payload: EmployeeStatusUpdate,
    db: Session = Depends(get_db),
    _: object = Depends(require_manager),
):
    employee = db.get(EmployeeProfile, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")

    if payload.active is None and payload.first_name is None and payload.last_name is None:
        raise HTTPException(status_code=400, detail="Provide a name or active status to update")

    if payload.first_name is not None:
        employee.first_name = payload.first_name.strip()
    if payload.last_name is not None:
        employee.last_name = payload.last_name.strip()
    if payload.first_name is not None and not employee.first_name:
        raise HTTPException(status_code=422, detail="First name cannot be blank")
    if payload.last_name is not None and not employee.last_name:
        raise HTTPException(status_code=422, detail="Last name cannot be blank")

    if payload.active is not None:
        employee.active = payload.active
        employee.employment_status = "active" if payload.active else "inactive"
        if employee.user is not None:
            employee.user.active = payload.active
        if not payload.active:
            for invitation in employee.invitations:
                if invitation.used_at is None and invitation.revoked_at is None:
                    invitation.revoked_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(employee)
    return employee


@router.delete("/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    _: object = Depends(require_manager),
):
    employee = db.get(EmployeeProfile, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    employee.active = False
    employee.employment_status = "inactive"
    if employee.user is not None:
        employee.user.active = False
    for invitation in employee.invitations:
        if invitation.used_at is None and invitation.revoked_at is None:
            invitation.revoked_at = datetime.now(timezone.utc)
    db.commit()


@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    _: object = Depends(require_manager),
):
    employee = db.get(EmployeeProfile, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    return employee


@router.post("/{employee_id}/invitations", response_model=InvitationOut)
def create_invitation(
    employee_id: int,
    payload: InvitationCreate = InvitationCreate(),
    db: Session = Depends(get_db),
    _: object = Depends(require_manager),
):
    employee = db.get(EmployeeProfile, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    if not employee.active:
        raise HTTPException(status_code=409, detail="Cannot invite an inactive employee")
    if employee.user is not None:
        raise HTTPException(status_code=409, detail="Employee is already registered")
    if payload.role == UserRole.MANAGER and not any(
        position.active and position.name.casefold() == "manager"
        for position in employee.positions
    ):
        raise HTTPException(
            status_code=409,
            detail="Manager access can only be invited for an employee with an active Manager position",
        )

    now = datetime.now(timezone.utc)
    for previous in employee.invitations:
        if previous.used_at is None and previous.revoked_at is None:
            previous.revoked_at = now
    code = EmployeeInvitation.generate_code()
    invitation = EmployeeInvitation(
        code_hash=hash_invitation_code(code),
        role=payload.role.value,
        employee_profile_id=employee.id,
        expires_at=now + timedelta(hours=settings.invitation_expire_hours),
    )
    db.add(invitation)
    db.commit()
    db.refresh(invitation)
    return InvitationOut(code=code, expires_at=invitation.expires_at)
