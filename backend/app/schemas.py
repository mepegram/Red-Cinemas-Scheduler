from datetime import date, datetime, time
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import UserRole


class PositionOut(BaseModel):
    id: int
    name: str
    active: bool
    model_config = ConfigDict(from_attributes=True)


class TeamMessageCreate(BaseModel):
    channel: Literal["chat", "announcements"]
    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def content_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be blank")
        return value


class TeamMessageOut(BaseModel):
    id: int
    channel: Literal["chat", "announcements"]
    author_name: str
    content: str
    created_at: datetime


class EmployeeCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    employee_id: Optional[str] = Field(default=None, min_length=1, max_length=50)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(default=None, max_length=30)
    position_ids: list[int] = Field(default_factory=list)
    employment_status: str = "active"
    preferred_weekly_hours: Optional[int] = Field(default=None, ge=0, le=168)
    hourly_pay_rate: Optional[float] = Field(default=None, ge=0)


class EmployeeStatusUpdate(BaseModel):
    active: Optional[bool] = None
    first_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(default=None, min_length=1, max_length=100)


class ChecklistTaskOut(BaseModel):
    key: str
    text: str
    repeat_minutes: Optional[int] = None
    completed: bool
    completed_at: Optional[datetime] = None


class EmployeeChecklistOut(BaseModel):
    position_key: Literal["concessions", "ushers"]
    position_name: str
    checklist_type: Literal["opening", "closing"]
    tasks: list[ChecklistTaskOut]


class EmployeeChecklistsOut(BaseModel):
    service_date: date
    shift_types: list[Literal["opening", "closing"]]
    checklists: list[EmployeeChecklistOut]


class TeamEmployeeChecklistOut(EmployeeChecklistOut):
    employee_profile_id: int
    employee_name: str


class TeamChecklistsOut(BaseModel):
    service_date: date
    checklists: list[TeamEmployeeChecklistOut]


class ChecklistTaskUpdate(BaseModel):
    service_date: date
    completed: bool


class ChecklistTaskUpdateOut(BaseModel):
    completed_at: Optional[datetime]


class EmployeeOut(BaseModel):
    id: int
    first_name: str
    last_name: str
    employee_id: Optional[str]
    email: Optional[EmailStr]
    phone: Optional[str]
    employment_status: str
    preferred_weekly_hours: Optional[int]
    hourly_pay_rate: Optional[float]
    active: bool
    positions: list[PositionOut]
    model_config = ConfigDict(from_attributes=True)


class EmployeeSummaryOut(BaseModel):
    id: int
    first_name: str
    last_name: str
    employee_id: Optional[str]
    phone: Optional[str]
    active: bool
    has_account: bool
    positions: list[PositionOut]
    model_config = ConfigDict(from_attributes=True)


class ShiftCreate(BaseModel):
    employee_profile_id: Optional[int] = Field(default=None, gt=0)
    position_id: int = Field(gt=0)
    starts_at: datetime
    ends_at: datetime
    override_availability: bool = False
    override_position: bool = False


class ShiftOut(BaseModel):
    id: int
    employee_profile_id: Optional[int]
    employee_name: Optional[str]
    position_id: int
    position_name: str
    starts_at: datetime
    ends_at: datetime
    availability_warning: bool


class OpenShiftOut(BaseModel):
    id: int
    position_name: str
    starts_at: datetime
    ends_at: datetime
    week_start: date
    request_status: Optional[str] = None


class OpenShiftRequestOut(BaseModel):
    id: int
    shift_id: int
    employee_profile_id: int
    employee_name: str
    position_name: str
    starts_at: datetime
    ends_at: datetime
    week_start: date
    status: str
    created_at: datetime
    availability_warning: bool


class OpenShiftRequestReview(BaseModel):
    status: Literal["approved", "denied"]
    override_availability: bool = False


class ScheduleOut(BaseModel):
    id: int
    week_start: date
    status: str
    manager_published: bool
    staff_published: bool
    shifts: list[ShiftOut]


class OperatingHoursRule(BaseModel):
    weekday: int = Field(ge=0, le=6)
    is_closed: bool = False
    opens_at: Optional[time] = None
    closes_at: Optional[time] = None


class OperatingHoursUpdate(BaseModel):
    rules: list[OperatingHoursRule]


class OperatingHoursDay(BaseModel):
    service_date: date
    is_closed: bool
    opens_at: Optional[time]
    closes_at: Optional[time]
    is_override: bool
    holiday_name: Optional[str]


class OperatingHoursWeekOverride(BaseModel):
    service_date: date
    is_override: bool
    is_closed: bool = False
    opens_at: Optional[time] = None
    closes_at: Optional[time] = None


class OperatingHoursWeekOut(BaseModel):
    week_start: date
    days: list[OperatingHoursWeekOverride]


class OperatingHoursWeekUpdate(BaseModel):
    week_start: date
    days: list[OperatingHoursWeekOverride]


class HolidayCreate(BaseModel):
    holiday_date: date
    name: str = Field(min_length=1, max_length=100)


class HolidayOut(BaseModel):
    id: int
    holiday_date: date
    name: str
    is_default: bool
    model_config = ConfigDict(from_attributes=True)


class AvailabilityRuleInput(BaseModel):
    weekday: int = Field(ge=0, le=6)
    available: bool
    start_time: Optional[time] = None
    end_time: Optional[time] = None


class TradeShiftOption(BaseModel):
    id: int
    position_name: str
    starts_at: datetime
    ends_at: datetime
    week_start: date


class ShiftTradeCreate(BaseModel):
    shift_id: int
    kind: Literal["offer", "swap"]


class ShiftTradeResponse(BaseModel):
    accepted: bool
    trade_shift_id: Optional[int] = None


class ShiftTradeReview(BaseModel):
    status: Literal["approved", "denied"]
    override_availability: bool = False


class ShiftTradeOut(BaseModel):
    id: int
    kind: Literal["offer", "swap"]
    status: Literal[
        "open", "pending_manager", "approved", "denied", "declined", "cancelled"
    ]
    shift_id: int
    requester_name: str
    position_name: str
    starts_at: datetime
    ends_at: datetime
    week_start: date
    trade_shift_id: Optional[int]
    trade_employee_name: Optional[str]
    trade_starts_at: Optional[datetime]
    trade_ends_at: Optional[datetime]
    accepted_by_name: Optional[str]
    created_at: datetime
    can_respond: bool = False
    can_cancel: bool = False


class AvailabilityRuleOut(AvailabilityRuleInput):
    model_config = ConfigDict(from_attributes=True)


class AvailabilityUpdate(BaseModel):
    rules: list[AvailabilityRuleInput]


class AvailabilityOut(BaseModel):
    configured: bool
    rules: list[AvailabilityRuleOut]
    pending: bool = False


class AvailabilityRequestOut(BaseModel):
    id: int
    employee_profile_id: int
    employee_name: str
    requested_at: datetime
    rules: list[AvailabilityRuleInput]
    version: int


class AvailabilityReview(BaseModel):
    status: Literal["approved", "denied"]
    request_id: int = Field(ge=1)
    version: int = Field(ge=1)


class CoworkerShiftOut(BaseModel):
    employee_name: str
    position_name: str
    starts_at: datetime
    ends_at: datetime


class EmployeeShiftOut(BaseModel):
    id: int
    position_name: str
    starts_at: datetime
    ends_at: datetime
    coworkers: list[CoworkerShiftOut]


class EmployeeScheduleOut(BaseModel):
    week_start: date
    shifts: list[EmployeeShiftOut]


class TimeOffCreate(BaseModel):
    start_date: date
    end_date: date
    note: Optional[str] = Field(default=None, max_length=500)


class BlackoutDateCreate(BaseModel):
    blackout_date: date
    name: str = Field(min_length=1, max_length=100)


class BlackoutDatesCreate(BaseModel):
    dates: list[date] = Field(min_length=1, max_length=366)
    name: str = Field(min_length=1, max_length=100)


class BlackoutDateOut(BaseModel):
    id: int
    blackout_date: date
    name: str
    model_config = ConfigDict(from_attributes=True)


class TimeOffOut(BaseModel):
    id: int
    employee_profile_id: int
    employee_name: str
    start_date: date
    end_date: date
    note: Optional[str]
    status: str
    created_at: datetime


class TimeOffReview(BaseModel):
    status: Literal["approved", "denied"]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class RegisterRequest(BaseModel):
    invitation_code: str = Field(min_length=8, max_length=200)
    username: str = Field(min_length=3, max_length=100)
    email: Optional[EmailStr] = None
    password: str = Field(min_length=8, max_length=128)

class InvitationCreate(BaseModel):
    role: UserRole = UserRole.EMPLOYEE


class ManagerProfileLinkRequest(BaseModel):
    employee_profile_id: int = Field(gt=0)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole


class UserOut(BaseModel):
    id: int
    username: str
    email: Optional[EmailStr]
    role: UserRole
    active: bool
    employee_profile: Optional[EmployeeSummaryOut] = None
    model_config = ConfigDict(from_attributes=True)


class InvitationOut(BaseModel):
    code: str
    expires_at: datetime
