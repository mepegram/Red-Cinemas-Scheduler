from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models import EmployeeInvitation, EmployeeProfile, User
from app.models import UserRole
from app.schemas import LoginRequest, RegisterRequest, TokenOut, UserOut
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
    return TokenOut(
        access_token=create_access_token(str(user.id), user.role.value),
        role=user.role,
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

    user = User(
        username=payload.username,
        email=email,
        password_hash=hash_password(payload.password),
        role=UserRole.EMPLOYEE,
    )
    user.employee_profile = profile
    if email is not None:
        profile.email = email

    invitation.used_at = datetime.now(timezone.utc)
    db.add(user)
    db.commit()
    db.refresh(user)

    return TokenOut(
        access_token=create_access_token(str(user.id), user.role.value),
        role=user.role,
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
