from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user, require_manager
from app.models import TimeOffBlackoutDate, User
from app.schemas import BlackoutDateCreate, BlackoutDateOut


router = APIRouter(prefix="/api/blackout-dates", tags=["time-off blackout dates"])


@router.get("", response_model=list[BlackoutDateOut])
def list_blackout_dates(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return (
        db.query(TimeOffBlackoutDate)
        .order_by(TimeOffBlackoutDate.blackout_date)
        .all()
    )


@router.post(
    "",
    response_model=BlackoutDateOut,
    status_code=status.HTTP_201_CREATED,
)
def create_blackout_date(
    payload: BlackoutDateCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Blackout name cannot be blank.")
    blackout = TimeOffBlackoutDate(
        blackout_date=payload.blackout_date,
        name=name,
    )
    db.add(blackout)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A time-off blackout already exists for that date.",
        )
    db.refresh(blackout)
    return blackout


@router.delete("/{blackout_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_blackout_date(
    blackout_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    blackout = db.get(TimeOffBlackoutDate, blackout_id)
    if blackout is None:
        raise HTTPException(status_code=404, detail="Blackout date not found.")
    db.delete(blackout)
    db.commit()
