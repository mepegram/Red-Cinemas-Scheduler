import enum
import secrets
from datetime import date, datetime, time, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    false,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Table,
    Column,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class UserRole(str, enum.Enum):
    MANAGER = "MANAGER"
    EMPLOYEE = "EMPLOYEE"


class ScheduleStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"


employee_positions = Table(
    "employee_positions",
    Base.metadata,
    Column("employee_profile_id", ForeignKey("employee_profiles.id", ondelete="CASCADE"), primary_key=True),
    Column("position_id", ForeignKey("positions.id", ondelete="CASCADE"), primary_key=True),
)


class Position(Base):
    __tablename__ = "positions"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    employees: Mapped[list["EmployeeProfile"]] = relationship(
        secondary=employee_positions, back_populates="positions"
    )


class EmployeeProfile(Base):
    __tablename__ = "employee_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    employee_id: Mapped[Optional[str]] = mapped_column(String(50), unique=True, index=True, nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), unique=True, index=True, nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    employment_status: Mapped[str] = mapped_column(String(30), default="active")
    preferred_weekly_hours: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    hourly_pay_rate: Mapped[Optional[float]] = mapped_column(Numeric(10, 2), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    user: Mapped[Optional["User"]] = relationship(back_populates="employee_profile", uselist=False)
    positions: Mapped[list[Position]] = relationship(
        secondary=employee_positions, back_populates="employees"
    )
    invitations: Mapped[list["EmployeeInvitation"]] = relationship(back_populates="employee_profile")
    shifts: Mapped[list["Shift"]] = relationship(back_populates="employee")
    availability_rules: Mapped[list["AvailabilityRule"]] = relationship(
        back_populates="employee", cascade="all, delete-orphan"
    )
    time_off_requests: Mapped[list["TimeOffRequest"]] = relationship(back_populates="employee")

    @property
    def has_account(self) -> bool:
        return self.user is not None


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), unique=True, index=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.EMPLOYEE)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    employee_profile_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("employee_profiles.id"), unique=True, nullable=True
    )
    employee_profile: Mapped[Optional[EmployeeProfile]] = relationship(back_populates="user")


class TeamMessage(Base):
    __tablename__ = "team_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    channel: Mapped[str] = mapped_column(String(20), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    content: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    author: Mapped[User] = relationship()


class EmployeeInvitation(Base):
    __tablename__ = "employee_invitations"

    id: Mapped[int] = mapped_column(primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    role: Mapped[str] = mapped_column(
        String(8),
        default=UserRole.EMPLOYEE.value,
        server_default=UserRole.EMPLOYEE.value,
    )
    employee_profile_id: Mapped[int] = mapped_column(
        ForeignKey("employee_profiles.id", ondelete="CASCADE")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    employee_profile: Mapped[EmployeeProfile] = relationship(back_populates="invitations")

    @staticmethod
    def generate_code() -> str:
        return secrets.token_urlsafe(24)


class Schedule(Base):
    __tablename__ = "schedules"

    id: Mapped[int] = mapped_column(primary_key=True)
    week_start: Mapped[date] = mapped_column(Date, unique=True, index=True)
    status: Mapped[ScheduleStatus] = mapped_column(
        Enum(ScheduleStatus), default=ScheduleStatus.DRAFT
    )
    manager_published: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    staff_published: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    shifts: Mapped[list["Shift"]] = relationship(
        back_populates="schedule", cascade="all, delete-orphan"
    )


class OperatingHours(Base):
    __tablename__ = "operating_hours"
    __table_args__ = (
        UniqueConstraint("weekday", name="uq_operating_hours_weekday"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    weekday: Mapped[int] = mapped_column(Integer)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    opens_at: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    closes_at: Mapped[Optional[time]] = mapped_column(Time, nullable=True)


class OperatingHoursOverride(Base):
    __tablename__ = "operating_hours_overrides"

    id: Mapped[int] = mapped_column(primary_key=True)
    service_date: Mapped[date] = mapped_column(Date, unique=True, index=True)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    opens_at: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    closes_at: Mapped[Optional[time]] = mapped_column(Time, nullable=True)


class Holiday(Base):
    __tablename__ = "holidays"

    id: Mapped[int] = mapped_column(primary_key=True)
    holiday_date: Mapped[date] = mapped_column(Date, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class Shift(Base):
    __tablename__ = "shifts"

    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("schedules.id", ondelete="CASCADE"))
    employee_profile_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("employee_profiles.id"), nullable=True
    )
    position_id: Mapped[int] = mapped_column(ForeignKey("positions.id"))
    starts_at: Mapped[datetime] = mapped_column(DateTime)
    ends_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    schedule: Mapped[Schedule] = relationship(back_populates="shifts")
    employee: Mapped[Optional[EmployeeProfile]] = relationship(back_populates="shifts")
    position: Mapped[Position] = relationship()


class ChecklistCompletion(Base):
    __tablename__ = "checklist_completions"
    __table_args__ = (
        UniqueConstraint(
            "employee_profile_id",
            "service_date",
            "checklist_type",
            "position_key",
            "task_key",
            name="uq_checklist_completion_employee_day_task",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_profile_id: Mapped[int] = mapped_column(
        ForeignKey("employee_profiles.id", ondelete="CASCADE")
    )
    service_date: Mapped[date] = mapped_column(Date)
    checklist_type: Mapped[str] = mapped_column(String(16))
    position_key: Mapped[str] = mapped_column(String(20))
    task_key: Mapped[str] = mapped_column(String(60))
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ShiftTradeRequest(Base):
    __tablename__ = "shift_trade_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    shift_id: Mapped[int] = mapped_column(ForeignKey("shifts.id", ondelete="CASCADE"))
    requester_employee_profile_id: Mapped[int] = mapped_column(
        ForeignKey("employee_profiles.id", ondelete="CASCADE")
    )
    trade_shift_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("shifts.id", ondelete="CASCADE"), nullable=True
    )
    accepted_by_employee_profile_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("employee_profiles.id", ondelete="CASCADE"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(30), default="open")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class OpenShiftRequest(Base):
    __tablename__ = "open_shift_requests"
    __table_args__ = (
        UniqueConstraint("shift_id", "employee_profile_id", name="uq_open_shift_request_employee"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    shift_id: Mapped[int] = mapped_column(ForeignKey("shifts.id", ondelete="CASCADE"))
    employee_profile_id: Mapped[int] = mapped_column(
        ForeignKey("employee_profiles.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class AvailabilityRule(Base):
    __tablename__ = "availability_rules"
    __table_args__ = (
        UniqueConstraint("employee_profile_id", "weekday", name="uq_availability_employee_weekday"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_profile_id: Mapped[int] = mapped_column(
        ForeignKey("employee_profiles.id", ondelete="CASCADE")
    )
    weekday: Mapped[int] = mapped_column(Integer)
    available: Mapped[bool] = mapped_column(Boolean, default=False)
    start_time: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    end_time: Mapped[Optional[time]] = mapped_column(Time, nullable=True)

    employee: Mapped[EmployeeProfile] = relationship(back_populates="availability_rules")


class AvailabilityChange(Base):
    __tablename__ = "availability_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_profile_id: Mapped[int] = mapped_column(
        ForeignKey("employee_profiles.id", ondelete="CASCADE"), index=True
    )
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AvailabilityRequest(Base):
    __tablename__ = "availability_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_profile_id: Mapped[int] = mapped_column(
        ForeignKey("employee_profiles.id", ondelete="CASCADE"), unique=True
    )
    rules: Mapped[list[dict]] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(Integer, default=1)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TimeOffRequest(Base):
    __tablename__ = "time_off_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_profile_id: Mapped[int] = mapped_column(
        ForeignKey("employee_profiles.id", ondelete="CASCADE")
    )
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    note: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    employee: Mapped[EmployeeProfile] = relationship(back_populates="time_off_requests")


class TimeOffBlackoutDate(Base):
    __tablename__ = "time_off_blackout_dates"
    __table_args__ = (
        UniqueConstraint("blackout_date", name="uq_time_off_blackout_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    blackout_date: Mapped[date] = mapped_column(Date)
    name: Mapped[str] = mapped_column(String(100))
