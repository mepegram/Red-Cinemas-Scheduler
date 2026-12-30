from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User, UserRole
from app.security import decode_access_token


bearer_scheme = HTTPBearer()


def has_manager_access(user: User) -> bool:
    if user.role == UserRole.MANAGER:
        return True
    profile = user.employee_profile
    return profile is not None and profile.active and any(
        position.active and position.name.casefold() == "manager"
        for position in profile.positions
    )


def effective_user_role(user: User) -> UserRole:
    return UserRole.MANAGER if has_manager_access(user) else user.role


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (JWTError, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    user = db.get(User, user_id)
    if user is None or not user.active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive or missing account")
    return user


def require_manager(user: User = Depends(get_current_user)) -> User:
    if not has_manager_access(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Manager access required")
    return user
