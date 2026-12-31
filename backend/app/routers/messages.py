from datetime import timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.dependencies import get_current_user, has_manager_access
from app.models import TeamMessage, User
from app.schemas import TeamMessageCreate, TeamMessageOut


router = APIRouter(prefix="/api/messages", tags=["team messages"])


def message_out(message: TeamMessage) -> TeamMessageOut:
    profile = message.author.employee_profile
    name = f"{profile.first_name} {profile.last_name}" if profile else message.author.username
    return TeamMessageOut(
        id=message.id,
        channel=message.channel,
        author_name=name,
        content=message.content,
        created_at=message.created_at.replace(tzinfo=timezone.utc) if message.created_at.tzinfo is None else message.created_at,
    )


@router.get("", response_model=list[TeamMessageOut])
def list_messages(
    channel: Literal["chat", "announcements"],
    before_id: int | None = Query(default=None, gt=0),
    after_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    query = db.query(TeamMessage).options(
        joinedload(TeamMessage.author).joinedload(User.employee_profile)
    ).filter(TeamMessage.channel == channel)
    if before_id is not None and after_id is not None:
        raise HTTPException(status_code=400, detail="Choose either before_id or after_id")
    if after_id is not None:
        messages = query.filter(TeamMessage.id > after_id).order_by(TeamMessage.id).limit(50).all()
        return [message_out(message) for message in messages]
    if before_id is not None:
        query = query.filter(TeamMessage.id < before_id)
    messages = query.order_by(TeamMessage.id.desc()).limit(50).all()
    return [message_out(message) for message in reversed(messages)]


@router.post("", response_model=TeamMessageOut, status_code=status.HTTP_201_CREATED)
def post_message(
    payload: TeamMessageCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if payload.channel == "announcements" and not has_manager_access(user):
        raise HTTPException(status_code=403, detail="Only managers can post announcements")
    message = TeamMessage(channel=payload.channel, content=payload.content, author_id=user.id)
    db.add(message)
    db.commit()
    db.refresh(message)
    return message_out(message)
