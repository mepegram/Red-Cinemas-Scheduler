from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import effective_user_role, get_current_user, has_manager_access
from app.models import EmployeeInvitation, EmployeeProfile, User
from app.models import UserRole
from app.schemas import (
    LoginRequest,
    ManagerProfileLinkRequest,
    RegisterRequest,
    TokenOut,
    UserOut,
)
from app.security import (
    create_access_token,
    hash_invitation_code,
    hash_password,
    verify_password,
)


router = APIRouter(prefix="/api/auth", tags=["authentication"])


@router.post("/login", response_model=TokenOut)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(
        or_(User.username == payload.username, User.email == payload.username)
    ).first()
    if user is None or not user.active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    role = effective_user_role(user)
    return TokenOut(
        access_token=create_access_token(str(user.id), role.value),
        role=role,
    )


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    code_hash = hash_invitation_code(payload.invitation_code)
    invitation = db.query(EmployeeInvitation).filter(
        EmployeeInvitation.code_hash == code_hash
    ).first()
    if invitation is None:
        raise HTTPException(status_code=400, detail="Invalid invitation code")
    if invitation.used_at is not None:
        raise HTTPException(status_code=400, detail="Invitation code has already been used")
    if invitation.revoked_at is not None:
        raise HTTPException(status_code=400, detail="Invitation code has been revoked")
    if invitation.expires_at.timestamp() < __import__("time").time():
        raise HTTPException(status_code=400, detail="Invitation code has expired")

    email = str(payload.email) if payload.email is not None else None
    unique_user_fields = [User.username == payload.username]
    if email is not None:
        unique_user_fields.append(User.email == email)
    existing = db.query(User).filter(or_(*unique_user_fields)).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Username or email is already registered")

    profile = invitation.employee_profile
    if profile.user is not None:
        raise HTTPException(status_code=409, detail="Employee profile is already linked")
    if email is not None and db.query(EmployeeProfile).filter(
        EmployeeProfile.email == email,
        EmployeeProfile.id != profile.id,
    ).first() is not None:
        raise HTTPException(status_code=409, detail="Email is already assigned to another employee")

    role = UserRole(invitation.role)
    if role == UserRole.MANAGER and (
        not profile.active
        or not any(
            position.active and position.name.casefold() == "manager"
            for position in profile.positions
        )
    ):
        raise HTTPException(
            status_code=409,
            detail="This profile is no longer eligible for manager access",
        )

    user = User(
        username=payload.username,
        email=email,
        password_hash=hash_password(payload.password),
        role=role,
    )
    user.employee_profile = profile
    if email is not None:
        profile.email = email

    invitation.used_at = datetime.now(timezone.utc)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="The username, email, or employee profile is already registered",
        )
    db.refresh(user)

    role = effective_user_role(user)
    return TokenOut(
        access_token=create_access_token(str(user.id), role.value),
        role=role,
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user).model_copy(update={"role": effective_user_role(user)})


@router.post("/me/manager-profile", response_model=UserOut)
def link_manager_profile(
    payload: ManagerProfileLinkRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not has_manager_access(user):
        raise HTTPException(status_code=403, detail="Manager access required")
    if user.employee_profile is not None:
        raise HTTPException(status_code=409, detail="A profile is already linked to this manager account")

    profile = db.get(EmployeeProfile, payload.employee_profile_id)
    if profile is None or not profile.active:
        raise HTTPException(status_code=404, detail="Active manager profile not found")
    if not any(
        position.active and position.name.casefold() == "manager"
        for position in profile.positions
    ):
        raise HTTPException(
            status_code=409,
            detail="Choose an active employee profile with the Manager position",
        )
    if profile.user is not None:
        raise HTTPException(status_code=409, detail="This manager profile is already linked to an account")
    now_timestamp = datetime.now(timezone.utc).timestamp()
    has_active_invitation = any(
        invitation.used_at is None
        and invitation.revoked_at is None
        and invitation.expires_at.timestamp() > now_timestamp
        for invitation in profile.invitations
    )
    if has_active_invitation:
        raise HTTPException(
            status_code=409,
            detail="This profile has an outstanding account invitation; complete or replace it before linking",
        )

    user.employee_profile = profile
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This manager profile was linked to another account",
        )
    db.refresh(user)
    return user
