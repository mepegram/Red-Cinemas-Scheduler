from contextlib import asynccontextmanager
from datetime import date, time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.core.config import settings
from app.calendar_utils import ensure_general_holidays
from app.db import (
    Base,
    SessionLocal,
    engine,
    migrate_employee_invitation_roles,
    migrate_nullable_fields,
)
from app.models import (
    OperatingHours,
    OperatingHoursOverride,
    Position,
    User,
    UserRole,
)
from app.routers import auth, blackout_dates, checklists, employees, messages, schedules
from app.security import hash_password


INITIAL_POSITIONS = ["Concessions", "Ushers", "Manager"]
DEFAULT_OPERATING_HOURS = [
    (0, time(11), time(21)),
    (1, time(13), time(20, 30)),
    (2, time(13), time(20, 30)),
    (3, time(13), time(20, 30)),
    (4, time(13), time(20, 30)),
    (5, time(13), time(20, 30)),
    (6, time(11), time(21)),
]
INITIAL_WEEK_HOURS = [
    (date(2026, 12, 27), time(11), time(21)),
    (date(2026, 12, 28), time(13), time(20, 30)),
    (date(2026, 12, 29), time(13), time(20, 30)),
    (date(2026, 12, 30), time(13), time(20, 30)),
    (date(2026, 12, 31), time(13), time(21)),
    (date(2027, 1, 1), time(12, 30), time(21, 50)),
    (date(2027, 1, 2), time(11), time(21)),
]


def seed_reference_data(db: Session, *, include_sample_week: bool = False) -> None:
    configured_weekdays = {
        weekday for (weekday,) in db.query(OperatingHours.weekday).all()
    }
    db.add_all(
        OperatingHours(
            weekday=weekday,
            opens_at=opens_at,
            closes_at=closes_at,
            is_closed=False,
        )
        for weekday, opens_at, closes_at in DEFAULT_OPERATING_HOURS
        if weekday not in configured_weekdays
    )
    configured_dates = {
        service_date
        for (service_date,) in db.query(OperatingHoursOverride.service_date).all()
    }
    db.add_all(
        OperatingHoursOverride(
            service_date=service_date,
            opens_at=opens_at,
            closes_at=closes_at,
            is_closed=False,
        )
        for service_date, opens_at, closes_at in (
            INITIAL_WEEK_HOURS if include_sample_week else ()
        )
        if service_date not in configured_dates
    )
    ensure_general_holidays(db, date.today().year - 1, date.today().year + 2)

    positions = {position.name: position for position in db.query(Position).all()}
    for name in INITIAL_POSITIONS:
        if name not in positions:
            db.add(Position(name=name, active=True))
    db.flush()


def seed_database(db: Session) -> None:
    seed_reference_data(db, include_sample_week=True)

    positions = {position.name: position for position in db.query(Position).all()}
    singular_usher = positions.get("Usher")
    plural_usher = positions.get("Ushers")
    if singular_usher is not None:
        if plural_usher is None:
            singular_usher.name = "Ushers"
            positions["Ushers"] = singular_usher
        else:
            for employee in singular_usher.employees:
                if employee not in plural_usher.employees:
                    plural_usher.employees.append(employee)
            db.delete(singular_usher)

    for position in db.query(Position).all():
        position.active = position.name in INITIAL_POSITIONS

    manager = db.query(User).filter(User.username == "manager").first()
    if manager is None:
        db.add(User(
            username="manager",
            email="manager@redcinemas.demo",
            password_hash=hash_password("Manager123!"),
            role=UserRole.MANAGER,
            active=True,
        ))
    db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    del _app
    if settings.app_env == "development":
        Base.metadata.create_all(bind=engine)
        migrate_nullable_fields(engine)
        migrate_employee_invitation_roles(engine)
        if settings.enable_demo_seed:
            db = SessionLocal()
            try:
                seed_database(db)
            finally:
                db.close()
    yield


app = FastAPI(
    title="Red Cinemas Workforce API",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth.router)
app.include_router(blackout_dates.router)
app.include_router(employees.router)
app.include_router(checklists.router)
app.include_router(messages.router)
app.include_router(schedules.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
