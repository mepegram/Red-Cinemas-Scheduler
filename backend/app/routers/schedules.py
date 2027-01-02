from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import effective_user_role, get_current_user, has_manager_access, require_manager
from app.calendar_utils import ensure_general_holidays
from app.schedule_publication import is_manager_position, is_shift_published, published_shift_filter
from app.models import (
    AvailabilityRule,
    AvailabilityChange,
    AvailabilityRequest,
    EmployeeProfile,
    Holiday,
    OperatingHours,
    OperatingHoursOverride,
    OpenShiftRequest,
    Position,
    Schedule,
    ScheduleStatus,
    Shift,
    ShiftTradeRequest,
    TimeOffBlackoutDate,
    TimeOffRequest,
    User,
    UserRole,
)
from app.schemas import (
    AvailabilityOut,
    AvailabilityRequestOut,
    AvailabilityReview,
    AvailabilityRuleInput,
    AvailabilityRuleOut,
    AvailabilityUpdate,
    EmployeeScheduleOut,
    EmployeeShiftOut,
    CoworkerShiftOut,
    OpenShiftOut,
    OpenShiftRequestOut,
    OpenShiftRequestReview,
    HolidayCreate,
    HolidayOut,
    OperatingHoursDay,
    OperatingHoursRule,
    OperatingHoursUpdate,
    OperatingHoursWeekOut,
    OperatingHoursWeekUpdate,
    ScheduleOut,
    ShiftCreate,
    ShiftOut,
    ShiftTradeCreate,
    ShiftTradeOut,
    ShiftTradeResponse,
    ShiftTradeReview,
    TimeOffCreate,
    TimeOffOut,
    TimeOffReview,
    TradeShiftOption,
)


router = APIRouter(prefix="/api", tags=["scheduling"])


def _employee_profile(user: User) -> EmployeeProfile:
    if user.employee_profile is None:
        raise HTTPException(status_code=403, detail="Employee profile required")
    profile = user.employee_profile
    if user.role == UserRole.EMPLOYEE:
        return profile
    if has_manager_access(user) and profile.active and any(
        position.active and position.name.casefold() == "manager"
        for position in profile.positions
    ):
        return profile
    raise HTTPException(status_code=403, detail="Employee profile required")


def _validate_week_start(week_start: date) -> None:
    if week_start.weekday() != 6:
        raise HTTPException(status_code=400, detail="Schedule weeks must start on Sunday")


def _validate_hours(is_closed: bool, opens_at: time | None, closes_at: time | None) -> None:
    if is_closed:
        if opens_at is not None or closes_at is not None:
            raise HTTPException(status_code=400, detail="Closed days cannot include operating times")
        return
    if opens_at is None or closes_at is None or opens_at == closes_at:
        raise HTTPException(
            status_code=400,
            detail="Open days need different opening and closing times",
        )


def _calendar_day(
    service_date: date,
    hours: OperatingHours | None,
    override: OperatingHoursOverride | None,
    holiday: Holiday | None,
) -> OperatingHoursDay:
    return OperatingHoursDay(
        service_date=service_date,
        is_closed=override.is_closed if override is not None else (
            hours.is_closed if hours is not None else True
        ),
        opens_at=override.opens_at if override is not None else (
            hours.opens_at if hours is not None else None
        ),
        closes_at=override.closes_at if override is not None else (
            hours.closes_at if hours is not None else None
        ),
        is_override=override is not None,
        holiday_name=holiday.name if holiday is not None else None,
    )


def _availability_warning(
    employee: EmployeeProfile,
    starts_at: datetime,
    ends_at: datetime,
) -> bool:
    rules = employee.availability_rules
    if not rules:
        return False

    rules_by_weekday = {rule.weekday: rule for rule in rules}
    if len(rules_by_weekday) != 7:
        return False

    windows: list[tuple[datetime, datetime]] = []
    current_day = starts_at.date() - timedelta(days=7)
    last_day = ends_at.date() + timedelta(days=7)
    while current_day <= last_day:
        weekday = (current_day.weekday() + 1) % 7
        rule = rules_by_weekday[weekday]
        if rule.available:
            start_time = rule.start_time or time.min
            end_time = rule.end_time or time.min
            window_start = datetime.combine(current_day, start_time)
            window_end_day = current_day + timedelta(days=1) if (
                rule.start_time is None and rule.end_time is None
            ) or end_time <= start_time else current_day
            window_end = datetime.combine(window_end_day, end_time)
            windows.append((window_start, window_end))
        current_day += timedelta(days=1)

    cursor = starts_at
    for window_start, window_end in sorted(windows):
        if window_start > cursor:
            break
        if window_end > cursor:
            cursor = window_end
        if cursor >= ends_at:
            return False
    return True


def _require_availability_override(
    assignments: list[tuple[EmployeeProfile, Shift]], override: bool
) -> None:
    unavailable = [
        f"{_employee_name(employee)} on {shift.starts_at.date().isoformat()}"
        for employee, shift in assignments
        if _availability_warning(employee, shift.starts_at, shift.ends_at)
    ]
    if unavailable and not override:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "availability_warning",
                "message": (
                    "These shifts are outside employee availability:\n"
                    + "\n".join(unavailable)
                    + "\n\nAre you sure you want to schedule them? Select OK to override or Cancel to go back."
                ),
            },
        )


def _shift_out(shift: Shift) -> ShiftOut:
    employee = shift.employee
    return ShiftOut(
        id=shift.id,
        employee_profile_id=shift.employee_profile_id,
        employee_name=_employee_name(employee) if employee is not None else "Open shift",
        position_id=shift.position_id,
        position_name=shift.position.name,
        starts_at=shift.starts_at,
        ends_at=shift.ends_at,
        availability_warning=(
            _availability_warning(employee, shift.starts_at, shift.ends_at)
            if employee is not None
            else False
        ),
    )


def _schedule_out(schedule: Schedule) -> ScheduleOut:
    shifts = sorted(
        schedule.shifts,
        key=lambda shift: (
            shift.starts_at,
            shift.employee.last_name if shift.employee is not None else "",
        ),
    )
    return ScheduleOut(
        id=schedule.id,
        week_start=schedule.week_start,
        status=schedule.status.value,
        manager_published=schedule.status == ScheduleStatus.PUBLISHED or schedule.manager_published,
        staff_published=schedule.status == ScheduleStatus.PUBLISHED or schedule.staff_published,
        shifts=[_shift_out(shift) for shift in shifts],
    )


def _validate_shift(
    db: Session,
    schedule: Schedule,
    payload: ShiftCreate,
    current_shift_id: int | None = None,
) -> tuple[EmployeeProfile | None, bool]:
    starts_at = payload.starts_at
    ends_at = payload.ends_at
    if starts_at.tzinfo is not None or ends_at.tzinfo is not None:
        raise HTTPException(status_code=400, detail="Shift times must use local time without a timezone")
    if ends_at <= starts_at:
        raise HTTPException(status_code=400, detail="Shift end must be after its start")
    if not schedule.week_start <= starts_at.date() <= schedule.week_start + timedelta(days=6):
        raise HTTPException(status_code=400, detail="Shift must start within its schedule week")
    if ends_at.date() > schedule.week_start + timedelta(days=7):
        raise HTTPException(status_code=400, detail="Shift must end by the day after its schedule week")

    position = db.get(Position, payload.position_id)
    if position is None or not position.active:
        raise HTTPException(status_code=400, detail="Select an active position")
    if payload.employee_profile_id is None:
        if position.name == "Manager":
            raise HTTPException(status_code=400, detail="Manager shifts must be assigned to a manager")
        return None, False

    employee = db.get(EmployeeProfile, payload.employee_profile_id)
    if employee is None or not employee.active:
        raise HTTPException(status_code=404, detail="Active employee not found")
    if payload.override_position and current_shift_id is None and not is_manager_position(position) and any(
        assigned.active and is_manager_position(assigned) for assigned in employee.positions
    ):
        raise HTTPException(status_code=400, detail="Manager shifts and staff shifts must stay with their respective teams")
    if not any(position.id == payload.position_id and position.active for position in employee.positions) and (
        not payload.override_position or position.name.casefold() == "manager"
    ):
        raise HTTPException(
            status_code=400,
            detail="Employee must be assigned to the selected active position",
        )

    overlapping_query = db.query(Shift).filter(
        Shift.employee_profile_id == employee.id,
        Shift.starts_at < ends_at,
        Shift.ends_at > starts_at,
    )
    if current_shift_id is not None:
        overlapping_query = overlapping_query.filter(Shift.id != current_shift_id)
    if overlapping_query.first() is not None:
        raise HTTPException(status_code=409, detail="Employee already has an overlapping shift")

    approved_time_off = db.query(TimeOffRequest).filter(
        TimeOffRequest.employee_profile_id == employee.id,
        TimeOffRequest.status == "approved",
    ).all()
    if any(
        starts_at < datetime.combine(request.end_date + timedelta(days=1), time.min)
        and ends_at > datetime.combine(request.start_date, time.min)
        for request in approved_time_off
    ):
        raise HTTPException(status_code=409, detail="Employee has approved time off during this shift")

    warning = _availability_warning(employee, starts_at, ends_at)
    if warning and not payload.override_availability:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "availability_warning",
                "message": f"{_employee_name(employee)} is not available during this shift. Are you sure you want to schedule them? Select OK to override or Cancel to go back.",
            },
        )
    return employee, warning


def _time_off_out(request: TimeOffRequest) -> TimeOffOut:
    return TimeOffOut(
        id=request.id,
        employee_profile_id=request.employee_profile_id,
        employee_name=f"{request.employee.first_name} {request.employee.last_name}",
        start_date=request.start_date,
        end_date=request.end_date,
        note=request.note,
        status=request.status,
        created_at=request.created_at,
    )


def _employee_name(employee: EmployeeProfile) -> str:
    return f"{employee.first_name} {employee.last_name}"


def _shift_trade_out(
    db: Session,
    request: ShiftTradeRequest,
    viewer: EmployeeProfile | None = None,
) -> ShiftTradeOut:
    shift = db.get(Shift, request.shift_id)
    schedule = db.get(Schedule, shift.schedule_id)
    requester = db.get(EmployeeProfile, request.requester_employee_profile_id)
    trade_shift = db.get(Shift, request.trade_shift_id) if request.trade_shift_id else None
    accepted_by = (
        db.get(EmployeeProfile, request.accepted_by_employee_profile_id)
        if request.accepted_by_employee_profile_id
        else None
    )
    return ShiftTradeOut(
        id=request.id,
        kind=request.kind,
        status=request.status,
        shift_id=shift.id,
        requester_name=_employee_name(requester),
        position_name=shift.position.name,
        starts_at=shift.starts_at,
        ends_at=shift.ends_at,
        week_start=schedule.week_start,
        trade_shift_id=trade_shift.id if trade_shift else None,
        trade_employee_name=_employee_name(trade_shift.employee) if trade_shift else None,
        trade_starts_at=trade_shift.starts_at if trade_shift else None,
        trade_ends_at=trade_shift.ends_at if trade_shift else None,
        accepted_by_name=_employee_name(accepted_by) if accepted_by else None,
        created_at=request.created_at,
        can_respond=(
            viewer is not None
            and request.status == "open"
            and request.requester_employee_profile_id != viewer.id
        ),
        can_cancel=(
            viewer is not None
            and request.status == "open"
            and request.requester_employee_profile_id == viewer.id
        ),
    )


def _can_trade_with_position(employee: EmployeeProfile, position: Position) -> bool:
    active_names = {
        assigned_position.name.casefold()
        for assigned_position in employee.positions
        if assigned_position.active
    }
    position_name = position.name.casefold()
    manager_name = "manager"
    cross_trade_positions = {"concessions", "ushers"}

    if manager_name in active_names or position_name == manager_name:
        return manager_name in active_names and position_name == manager_name
    if position_name in cross_trade_positions:
        return bool(active_names & cross_trade_positions)
    return any(
        assigned_position.id == position.id and assigned_position.active
        for assigned_position in employee.positions
    )


def _trade_board_position_ids(db: Session, employee: EmployeeProfile) -> list[int]:
    active_positions = [position for position in employee.positions if position.active]
    active_names = {position.name.casefold() for position in active_positions}
    if "manager" in active_names:
        return [
            position.id
            for position in active_positions
            if position.name.casefold() == "manager"
        ]
    if active_names & {"concessions", "ushers"}:
        return [
            position.id
            for position in db.query(Position).filter(Position.active.is_(True)).all()
            if position.name.casefold() in {"concessions", "ushers"}
        ]
    return [position.id for position in active_positions]


def _shift_trade_assignment_issue(
    db: Session,
    employee: EmployeeProfile,
    shift: Shift,
    excluded_shift_ids: set[int],
    *,
    allow_cross_position_trade: bool = False,
) -> str | None:
    if not employee.active:
        return "Both employees must be active"
    if allow_cross_position_trade:
        if not _can_trade_with_position(employee, shift.position):
            return "Employee cannot trade with this position"
    elif not any(
        position.id == shift.position_id and position.active
        for position in employee.positions
    ):
        return "Employee is not assigned to this shift's position"
    overlapping_query = db.query(Shift).filter(
        Shift.employee_profile_id == employee.id,
        Shift.starts_at < shift.ends_at,
        Shift.ends_at > shift.starts_at,
    )
    if excluded_shift_ids:
        overlapping_query = overlapping_query.filter(~Shift.id.in_(excluded_shift_ids))
    if overlapping_query.first() is not None:
        return "This change would create an overlapping shift"
    approved_time_off = db.query(TimeOffRequest).filter(
        TimeOffRequest.employee_profile_id == employee.id,
        TimeOffRequest.status == "approved",
    ).all()
    if any(
        shift.starts_at < datetime.combine(request.end_date + timedelta(days=1), time.min)
        and shift.ends_at > datetime.combine(request.start_date, time.min)
        for request in approved_time_off
    ):
        return "This change conflicts with approved time off"
    return None


def _open_shift_request_out(
    db: Session,
    request: OpenShiftRequest,
) -> OpenShiftRequestOut:
    shift = db.get(Shift, request.shift_id)
    employee = db.get(EmployeeProfile, request.employee_profile_id)
    schedule = db.get(Schedule, shift.schedule_id)
    return OpenShiftRequestOut(
        id=request.id,
        shift_id=shift.id,
        employee_profile_id=employee.id,
        employee_name=_employee_name(employee),
        position_name=shift.position.name,
        starts_at=shift.starts_at,
        ends_at=shift.ends_at,
        week_start=schedule.week_start,
        status=request.status,
        created_at=request.created_at,
        availability_warning=_availability_warning(employee, shift.starts_at, shift.ends_at),
    )


def _ensure_published_future_shift(shift: Shift, db: Session) -> Schedule:
    schedule = db.get(Schedule, shift.schedule_id)
    if schedule is None or not is_shift_published(schedule, shift.position):
        raise HTTPException(status_code=409, detail="Only published shifts can be traded")
    if shift.starts_at <= datetime.now():
        raise HTTPException(status_code=409, detail="Past shifts cannot be traded")
    return schedule


@router.get("/calendar", response_model=list[OperatingHoursDay])
def get_calendar_days(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if end_date < start_date:
        raise HTTPException(status_code=400, detail="End date must be on or after start date")
    if (end_date - start_date).days > 61:
        raise HTTPException(status_code=400, detail="Calendar range cannot exceed 62 days")
    ensure_general_holidays(db, start_date.year, end_date.year)
    db.commit()

    weekday_hours = {
        rule.weekday: rule
        for rule in db.query(OperatingHours).all()
    }
    overrides = {
        override.service_date: override
        for override in db.query(OperatingHoursOverride).filter(
            OperatingHoursOverride.service_date.between(start_date, end_date)
        ).all()
    }
    holidays = {
        holiday.holiday_date: holiday
        for holiday in db.query(Holiday).filter(
            Holiday.holiday_date.between(start_date, end_date)
        ).all()
    }
    days = []
    current_date = start_date
    while current_date <= end_date:
        days.append(_calendar_day(
            current_date,
            weekday_hours.get((current_date.weekday() + 1) % 7),
            overrides.get(current_date),
            holidays.get(current_date),
        ))
        current_date += timedelta(days=1)
    return days


@router.get("/operating-hours", response_model=list[OperatingHoursRule])
def get_operating_hours(
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    return [
        OperatingHoursRule(
            weekday=rule.weekday,
            is_closed=rule.is_closed,
            opens_at=rule.opens_at,
            closes_at=rule.closes_at,
        )
        for rule in db.query(OperatingHours).order_by(OperatingHours.weekday).all()
    ]


@router.put("/operating-hours", response_model=list[OperatingHoursRule])
def update_operating_hours(
    payload: OperatingHoursUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    if len(payload.rules) != 7 or {rule.weekday for rule in payload.rules} != set(range(7)):
        raise HTTPException(status_code=400, detail="Provide operating hours for all seven days")
    existing = {
        rule.weekday: rule
        for rule in db.query(OperatingHours).all()
    }
    for rule in payload.rules:
        _validate_hours(rule.is_closed, rule.opens_at, rule.closes_at)
        saved = existing.get(rule.weekday)
        if saved is None:
            saved = OperatingHours(weekday=rule.weekday)
            db.add(saved)
        saved.is_closed = rule.is_closed
        saved.opens_at = rule.opens_at
        saved.closes_at = rule.closes_at
    db.commit()
    return get_operating_hours(db)


@router.get("/operating-hours/week", response_model=OperatingHoursWeekOut)
def get_week_operating_hours(
    week_start: date = Query(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    _validate_week_start(week_start)
    base_hours = {
        rule.weekday: rule
        for rule in db.query(OperatingHours).all()
    }
    overrides = {
        override.service_date: override
        for override in db.query(OperatingHoursOverride).filter(
            OperatingHoursOverride.service_date.between(
                week_start, week_start + timedelta(days=6)
            )
        ).all()
    }
    days = []
    for offset in range(7):
        service_date = week_start + timedelta(days=offset)
        override = overrides.get(service_date)
        rule = base_hours.get(offset)
        days.append({
            "service_date": service_date,
            "is_override": override is not None,
            "is_closed": override.is_closed if override is not None else (
                rule.is_closed if rule is not None else True
            ),
            "opens_at": override.opens_at if override is not None else (
                rule.opens_at if rule is not None else None
            ),
            "closes_at": override.closes_at if override is not None else (
                rule.closes_at if rule is not None else None
            ),
        })
    return OperatingHoursWeekOut(week_start=week_start, days=days)


@router.put("/operating-hours/week", response_model=OperatingHoursWeekOut)
def update_week_operating_hours(
    payload: OperatingHoursWeekUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    _validate_week_start(payload.week_start)
    expected_dates = {
        payload.week_start + timedelta(days=offset) for offset in range(7)
    }
    if len(payload.days) != 7 or {day.service_date for day in payload.days} != expected_dates:
        raise HTTPException(status_code=400, detail="Provide hours for each date in this week")
    existing = {
        override.service_date: override
        for override in db.query(OperatingHoursOverride).filter(
            OperatingHoursOverride.service_date.in_(expected_dates)
        ).all()
    }
    for day in payload.days:
        saved = existing.get(day.service_date)
        if not day.is_override:
            if saved is not None:
                db.delete(saved)
            continue
        _validate_hours(day.is_closed, day.opens_at, day.closes_at)
        if saved is None:
            saved = OperatingHoursOverride(service_date=day.service_date)
            db.add(saved)
        saved.is_closed = day.is_closed
        saved.opens_at = day.opens_at
        saved.closes_at = day.closes_at
    db.commit()
    return get_week_operating_hours(payload.week_start, db)


@router.get("/holidays", response_model=list[HolidayOut])
def list_holidays(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if end_date < start_date:
        raise HTTPException(status_code=400, detail="End date must be on or after start date")
    if (end_date - start_date).days > 731:
        raise HTTPException(status_code=400, detail="Holiday range cannot exceed two years")
    ensure_general_holidays(db, start_date.year, end_date.year)
    db.commit()
    return db.query(Holiday).filter(
        Holiday.holiday_date.between(start_date, end_date)
    ).order_by(Holiday.holiday_date).all()


@router.post("/holidays", response_model=HolidayOut, status_code=status.HTTP_201_CREATED)
def create_holiday(
    payload: HolidayCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    existing = db.query(Holiday).filter(
        Holiday.holiday_date == payload.holiday_date
    ).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="A holiday is already set for that date")
    holiday = Holiday(
        holiday_date=payload.holiday_date,
        name=payload.name.strip(),
        is_default=False,
    )
    if not holiday.name:
        raise HTTPException(status_code=400, detail="Holiday name cannot be blank")
    db.add(holiday)
    db.commit()
    db.refresh(holiday)
    return holiday


@router.delete("/holidays/{holiday_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_holiday(
    holiday_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    holiday = db.get(Holiday, holiday_id)
    if holiday is None:
        raise HTTPException(status_code=404, detail="Holiday not found")
    if holiday.is_default:
        raise HTTPException(status_code=409, detail="Built-in holidays cannot be removed")
    db.delete(holiday)
    db.commit()


@router.get("/schedules", response_model=ScheduleOut)
def get_schedule(
    week_start: date = Query(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    _validate_week_start(week_start)
    schedule = db.query(Schedule).filter(Schedule.week_start == week_start).first()
    if schedule is None:
        schedule = Schedule(week_start=week_start)
        db.add(schedule)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            schedule = db.query(Schedule).filter(Schedule.week_start == week_start).first()
            if schedule is None:
                raise
        db.refresh(schedule)
    return _schedule_out(schedule)


@router.get("/schedules/range", response_model=list[ScheduleOut])
def get_schedules_in_range(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    if end_date < start_date or (end_date - start_date).days > 61:
        raise HTTPException(status_code=400, detail="Provide a valid range of at most 62 days")
    schedules = db.query(Schedule).filter(
        Schedule.week_start.between(start_date - timedelta(days=6), end_date),
    ).order_by(Schedule.week_start).all()
    return [_schedule_out(schedule) for schedule in schedules]


@router.post("/schedules/{schedule_id}/copy-next-week", response_model=ScheduleOut)
def copy_schedule_to_next_week(
    schedule_id: int,
    override_availability: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    source = db.get(Schedule, schedule_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    source_shifts = sorted(source.shifts, key=lambda shift: shift.starts_at)
    if not source_shifts:
        raise HTTPException(status_code=400, detail="Add at least one shift before copying this schedule")

    next_week_start = source.week_start + timedelta(days=7)
    target = db.query(Schedule).filter(Schedule.week_start == next_week_start).with_for_update().first()
    if target is not None:
        if target.status != ScheduleStatus.DRAFT or target.manager_published or target.staff_published:
            raise HTTPException(status_code=409, detail="Next week's schedule is published and cannot be overwritten")
        if target.shifts:
            raise HTTPException(status_code=409, detail="Next week's schedule already has shifts")
    else:
        target = Schedule(week_start=next_week_start)
        db.add(target)

    try:
        db.flush()
        unavailable_shifts: list[str] = []
        for source_shift in source_shifts:
            employee_id = source_shift.employee_profile_id
            if source_shift.employee is not None and not source_shift.employee.active:
                if source_shift.position.name.casefold() == "manager":
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            f"Cannot copy {_employee_name(source_shift.employee)}'s manager shift: "
                            "the employee is inactive. Reassign the shift before copying."
                        ),
                    )
                employee_id = None
            payload = ShiftCreate(
                employee_profile_id=employee_id,
                position_id=source_shift.position_id,
                starts_at=source_shift.starts_at + timedelta(days=7),
                ends_at=source_shift.ends_at + timedelta(days=7),
                override_availability=True,
                override_position=True,
            )
            employee, warning = _validate_shift(db, target, payload)
            if warning and employee is not None:
                unavailable_shifts.append(f"{_employee_name(employee)} on {payload.starts_at.date().isoformat()}")
            db.add(Shift(
                schedule=target,
                employee=employee,
                position_id=source_shift.position_id,
                starts_at=payload.starts_at,
                ends_at=payload.ends_at,
            ))
            db.flush()
        if unavailable_shifts and not override_availability:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "availability_warning",
                    "message": (
                        "These shifts are outside employee availability:\n"
                        + "\n".join(unavailable_shifts)
                        + "\n\nAre you sure you want to copy them? Select OK to override or Cancel to go back."
                    ),
                },
            )
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="The next week's schedule changed while copying. Reload and try again.",
        ) from error

    db.refresh(target)
    return _schedule_out(target)


@router.post("/schedules/{schedule_id}/shifts", response_model=ShiftOut, status_code=status.HTTP_201_CREATED)
def create_shift(
    schedule_id: int,
    payload: ShiftCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    schedule = db.query(Schedule).filter(Schedule.id == schedule_id).with_for_update().first()
    if schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    position = db.get(Position, payload.position_id)
    if position is not None and is_shift_published(schedule, position):
        raise HTTPException(status_code=409, detail="Unpublish this part of the schedule before editing it")

    employee, _ = _validate_shift(db, schedule, payload)
    shift = Shift(
        schedule=schedule,
        employee=employee,
        position_id=payload.position_id,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
    )
    db.add(shift)
    db.commit()
    db.refresh(shift)
    return _shift_out(shift)


@router.put("/schedules/{schedule_id}/shifts/{shift_id}", response_model=ShiftOut)
def update_shift(
    schedule_id: int,
    shift_id: int,
    payload: ShiftCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    schedule = db.query(Schedule).filter(Schedule.id == schedule_id).with_for_update().first()
    shift = db.get(Shift, shift_id)
    if schedule is None or shift is None or shift.schedule_id != schedule_id:
        raise HTTPException(status_code=404, detail="Shift not found")
    position = db.get(Position, payload.position_id)
    if is_shift_published(schedule, shift.position) or (position is not None and is_shift_published(schedule, position)):
        raise HTTPException(status_code=409, detail="Unpublish this part of the schedule before editing it")

    if payload.employee_profile_id == shift.employee_profile_id and payload.position_id == shift.position_id:
        payload = payload.model_copy(update={"override_position": True})
    employee, _ = _validate_shift(db, schedule, payload, current_shift_id=shift.id)
    shift.employee = employee
    shift.position_id = payload.position_id
    shift.starts_at = payload.starts_at
    shift.ends_at = payload.ends_at
    db.commit()
    db.refresh(shift)
    return _shift_out(shift)


@router.delete("/schedules/{schedule_id}/shifts/{shift_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_shift(
    schedule_id: int,
    shift_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    schedule = db.query(Schedule).filter(Schedule.id == schedule_id).with_for_update().first()
    shift = db.get(Shift, shift_id)
    if schedule is None or shift is None or shift.schedule_id != schedule_id:
        raise HTTPException(status_code=404, detail="Shift not found")
    if is_shift_published(schedule, shift.position):
        raise HTTPException(status_code=409, detail="Unpublish this part of the schedule before editing it")
    db.delete(shift)
    db.commit()


@router.post("/schedules/{schedule_id}/publish", response_model=ScheduleOut)
def publish_schedule(
    schedule_id: int,
    category: Literal["manager", "staff", "both"] = "both",
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    schedule = db.query(Schedule).filter(Schedule.id == schedule_id).with_for_update().first()
    if schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    matching = [shift for shift in schedule.shifts if category == "both" or is_manager_position(shift.position) == (category == "manager")]
    if not matching:
        raise HTTPException(status_code=400, detail="Add at least one shift before publishing")
    if schedule.status == ScheduleStatus.PUBLISHED:
        schedule.manager_published = schedule.staff_published = True
    if category in ("manager", "both"):
        schedule.manager_published = True
    if category in ("staff", "both"):
        schedule.staff_published = True
    schedule.status = ScheduleStatus.PUBLISHED if schedule.manager_published and schedule.staff_published else ScheduleStatus.DRAFT
    schedule.published_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(schedule)
    return _schedule_out(schedule)


@router.post("/schedules/{schedule_id}/unpublish", response_model=ScheduleOut)
def unpublish_schedule(
    schedule_id: int,
    category: Literal["manager", "staff", "both"] = "both",
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    schedule = db.query(Schedule).filter(Schedule.id == schedule_id).with_for_update().first()
    if schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    if schedule.status == ScheduleStatus.PUBLISHED:
        schedule.manager_published = schedule.staff_published = True
    if category in ("manager", "both"):
        schedule.manager_published = False
    if category in ("staff", "both"):
        schedule.staff_published = False
    schedule.status = ScheduleStatus.PUBLISHED if schedule.manager_published and schedule.staff_published else ScheduleStatus.DRAFT
    if not schedule.manager_published and not schedule.staff_published:
        schedule.published_at = None
    db.commit()
    db.refresh(schedule)
    return _schedule_out(schedule)


@router.get("/me/open-shifts", response_model=list[OpenShiftOut])
def get_open_shifts(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = _employee_profile(user)
    position_ids = [position.id for position in employee.positions if position.active]
    if not employee.active or not position_ids:
        return []
    shifts = (
        db.query(Shift)
        .join(Schedule)
        .join(Position)
        .filter(
            Shift.employee_profile_id.is_(None),
            Shift.position_id.in_(position_ids),
            Position.name != "Manager",
            published_shift_filter(),
            Shift.starts_at > datetime.now(),
        )
        .order_by(Shift.starts_at)
        .all()
    )
    requests = db.query(OpenShiftRequest).filter(
        OpenShiftRequest.employee_profile_id == employee.id
    ).all()
    request_status_by_shift = {
        request.shift_id: request.status
        for request in requests
        if request.status == "pending"
    }
    return [
        OpenShiftOut(
            id=shift.id,
            position_name=shift.position.name,
            starts_at=shift.starts_at,
            ends_at=shift.ends_at,
            week_start=shift.schedule.week_start,
            request_status=request_status_by_shift.get(shift.id),
        )
        for shift in shifts
    ]


@router.get(
    "/me/open-shift-requests",
    response_model=list[OpenShiftRequestOut],
)
def get_employee_open_shift_requests(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = _employee_profile(user)
    requests = db.query(OpenShiftRequest).filter(
        OpenShiftRequest.employee_profile_id == employee.id
    ).order_by(OpenShiftRequest.created_at.desc()).all()
    return [_open_shift_request_out(db, request) for request in requests]


@router.post(
    "/open-shifts/{shift_id}/requests",
    response_model=OpenShiftRequestOut,
    status_code=status.HTTP_201_CREATED,
)
def request_open_shift(
    shift_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = _employee_profile(user)
    shift = db.get(Shift, shift_id)
    if shift is None or shift.employee_profile_id is not None:
        raise HTTPException(status_code=404, detail="Open shift not found")
    _ensure_published_future_shift(shift, db)
    if shift.position.name == "Manager":
        raise HTTPException(status_code=409, detail="Manager shifts are not posted as open shifts")
    issue = _shift_trade_assignment_issue(db, employee, shift, set())
    if issue:
        raise HTTPException(status_code=409, detail=issue)

    request = db.query(OpenShiftRequest).filter(
        OpenShiftRequest.shift_id == shift.id,
        OpenShiftRequest.employee_profile_id == employee.id,
    ).first()
    if request is not None:
        if request.status == "pending":
            raise HTTPException(status_code=409, detail="You already requested this open shift")
        request.status = "pending"
        request.created_at = datetime.now(timezone.utc)
        request.reviewed_at = None
    else:
        request = OpenShiftRequest(
            shift_id=shift.id,
            employee_profile_id=employee.id,
            status="pending",
        )
        db.add(request)
    db.commit()
    db.refresh(request)
    return _open_shift_request_out(db, request)


@router.get("/open-shift-requests", response_model=list[OpenShiftRequestOut])
def get_manager_open_shift_requests(
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    requests = db.query(OpenShiftRequest).filter(
        OpenShiftRequest.status == "pending"
    ).order_by(OpenShiftRequest.created_at).all()
    return [_open_shift_request_out(db, request) for request in requests]


@router.patch(
    "/open-shift-requests/{request_id}",
    response_model=OpenShiftRequestOut,
)
def review_open_shift_request(
    request_id: int,
    payload: OpenShiftRequestReview,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    request = db.get(OpenShiftRequest, request_id)
    if request is None:
        raise HTTPException(status_code=404, detail="Open-shift request not found")
    if request.status != "pending":
        raise HTTPException(status_code=409, detail="Only pending requests can be reviewed")
    if payload.status == "approved":
        shift = db.get(Shift, request.shift_id)
        if shift.employee_profile_id is not None:
            raise HTTPException(status_code=409, detail="This open shift has already been assigned")
        _ensure_published_future_shift(shift, db)
        if shift.position.name == "Manager":
            raise HTTPException(status_code=409, detail="Manager shifts cannot be claimed as open shifts")
        employee = db.get(EmployeeProfile, request.employee_profile_id)
        issue = _shift_trade_assignment_issue(db, employee, shift, set())
        if issue:
            raise HTTPException(status_code=409, detail=issue)
        _require_availability_override([(employee, shift)], payload.override_availability)
        shift.employee = employee
        other_requests = db.query(OpenShiftRequest).filter(
            OpenShiftRequest.shift_id == shift.id,
            OpenShiftRequest.status == "pending",
            OpenShiftRequest.id != request.id,
        ).all()
        for other_request in other_requests:
            other_request.status = "not_selected"
            other_request.reviewed_at = datetime.now(timezone.utc)
    request.status = payload.status
    request.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(request)
    return _open_shift_request_out(db, request)


@router.get("/me/schedule", response_model=EmployeeScheduleOut)
def get_employee_schedule(
    week_start: date = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _validate_week_start(week_start)
    employee = _employee_profile(user)
    schedule = db.query(Schedule).filter(
        Schedule.week_start == week_start,
    ).first()
    if schedule is None:
        return EmployeeScheduleOut(week_start=week_start, shifts=[])

    shifts = db.query(Shift).join(Schedule).filter(
        Shift.schedule_id == schedule.id,
        Shift.employee_profile_id == employee.id,
        published_shift_filter(),
    ).order_by(Shift.starts_at).all()
    all_shifts = db.query(Shift).join(Schedule).filter(Shift.schedule_id == schedule.id, published_shift_filter()).all()
    employee_shifts: list[EmployeeShiftOut] = []
    for shift in shifts:
        coworkers = [
            CoworkerShiftOut(
                employee_name=f"{other.employee.first_name} {other.employee.last_name}",
                position_name=other.position.name,
                starts_at=other.starts_at,
                ends_at=other.ends_at,
            )
            for other in all_shifts
            if other.employee_profile_id != employee.id
            and other.employee is not None
            and other.employee.active
            and other.starts_at < shift.ends_at
            and other.ends_at > shift.starts_at
        ]
        employee_shifts.append(
            EmployeeShiftOut(
                id=shift.id,
                position_name=shift.position.name,
                starts_at=shift.starts_at,
                ends_at=shift.ends_at,
                coworkers=coworkers,
            )
        )
    return EmployeeScheduleOut(week_start=week_start, shifts=employee_shifts)


@router.get("/me/availability", response_model=AvailabilityOut)
def get_availability(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = _employee_profile(user)
    rules = db.query(AvailabilityRule).filter(
        AvailabilityRule.employee_profile_id == employee.id
    ).order_by(AvailabilityRule.weekday).all()
    return AvailabilityOut(
        configured=len(rules) == 7,
        rules=[AvailabilityRuleOut.model_validate(rule) for rule in rules],
        pending=db.query(AvailabilityRequest).filter(AvailabilityRequest.employee_profile_id == employee.id).first() is not None,
    )


def _apply_availability(db: Session, employee_id: int, rules: list[AvailabilityRuleInput]) -> None:
    db.query(AvailabilityRule).filter(AvailabilityRule.employee_profile_id == employee_id).delete()
    db.add_all(
        AvailabilityRule(
            employee_profile_id=employee_id,
            weekday=rule.weekday,
            available=rule.available,
            start_time=rule.start_time if rule.available else None,
            end_time=rule.end_time if rule.available else None,
        )
        for rule in rules
    )


@router.put("/me/availability", response_model=AvailabilityOut)
def update_availability(
    payload: AvailabilityUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = _employee_profile(user)
    rules = payload.rules
    if len(rules) != 7 or {rule.weekday for rule in rules} != set(range(7)):
        raise HTTPException(status_code=400, detail="Provide availability for all seven days")
    for rule in rules:
        if rule.available and (
            (rule.start_time is None) != (rule.end_time is None)
            or (
                rule.start_time is not None
                and rule.start_time == rule.end_time
            )
        ):
            raise HTTPException(
                status_code=400,
                detail="Available days need both times or no times for open availability",
            )

    db.query(EmployeeProfile).filter(EmployeeProfile.id == employee.id).with_for_update().one()
    current = db.query(AvailabilityRule).filter(
        AvailabilityRule.employee_profile_id == employee.id
    ).order_by(AvailabilityRule.weekday).all()
    normalized = sorted([
        AvailabilityRuleInput(
            weekday=rule.weekday,
            available=rule.available,
            start_time=rule.start_time if rule.available else None,
            end_time=rule.end_time if rule.available else None,
        )
        for rule in rules
    ], key=lambda rule: rule.weekday)
    old = [AvailabilityRuleInput.model_validate(rule, from_attributes=True) for rule in current]
    pending = db.query(AvailabilityRequest).filter(
        AvailabilityRequest.employee_profile_id == employee.id
    ).first()
    if normalized == old:
        if pending is not None:
            db.delete(pending)
            db.commit()
        return AvailabilityOut(configured=len(current) == 7, rules=old, pending=False)

    now = datetime.now(timezone.utc)
    local_now = now.astimezone(ZoneInfo("America/New_York"))
    month_start = datetime(local_now.year, local_now.month, 1, tzinfo=local_now.tzinfo).astimezone(timezone.utc)
    changes = db.query(AvailabilityChange).filter(
        AvailabilityChange.employee_profile_id == employee.id,
        AvailabilityChange.changed_at >= month_start,
        AvailabilityChange.changed_at <= now,
    ).count()
    if len(current) == 7 and changes >= 3:
        if pending is None:
            pending = AvailabilityRequest(employee_profile_id=employee.id, rules=[], requested_at=now, version=1)
            db.add(pending)
        else:
            pending.version += 1
        pending.rules = [rule.model_dump(mode="json") for rule in normalized]
        pending.requested_at = now
        db.commit()
        return AvailabilityOut(configured=True, rules=old, pending=True)

    _apply_availability(db, employee.id, normalized)
    if len(current) == 7:
        db.add(AvailabilityChange(employee_profile_id=employee.id, changed_at=now))
    if pending is not None:
        db.delete(pending)
    db.commit()
    saved_rules = db.query(AvailabilityRule).filter(
        AvailabilityRule.employee_profile_id == employee.id
    ).order_by(AvailabilityRule.weekday).all()
    return AvailabilityOut(
        configured=True,
        rules=[AvailabilityRuleOut.model_validate(rule) for rule in saved_rules],
    )


@router.get("/availability-requests", response_model=list[AvailabilityRequestOut])
def list_availability_requests(
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    requests = db.query(AvailabilityRequest).order_by(AvailabilityRequest.requested_at).all()
    result = []
    for request in requests:
        employee = db.get(EmployeeProfile, request.employee_profile_id)
        result.append(AvailabilityRequestOut(
            id=request.id,
            employee_profile_id=employee.id,
            employee_name=_employee_name(employee),
            requested_at=request.requested_at,
            rules=request.rules,
            version=request.version,
        ))
    return result


@router.patch("/availability-requests/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def review_availability_request(
    employee_id: int,
    payload: AvailabilityReview,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    employee = db.query(EmployeeProfile).filter(EmployeeProfile.id == employee_id).with_for_update().first()
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    request = db.query(AvailabilityRequest).filter(
        AvailabilityRequest.employee_profile_id == employee_id
    ).with_for_update().first()
    if request is None:
        raise HTTPException(status_code=404, detail="Availability request not found")
    if request.id != payload.request_id or request.version != payload.version:
        raise HTTPException(status_code=409, detail="The request changed. Reload the page before reviewing it.")
    if payload.status == "approved":
        if not employee.active:
            raise HTTPException(status_code=409, detail="Cannot approve availability for an inactive employee")
        _apply_availability(db, employee_id, [AvailabilityRuleInput.model_validate(rule) for rule in request.rules])
        db.add(AvailabilityChange(employee_profile_id=employee_id, changed_at=datetime.now(timezone.utc)))
    db.delete(request)
    db.commit()


@router.get(
    "/me/shift-trades/available-shifts",
    response_model=list[TradeShiftOption],
)
def get_shifts_available_for_trade(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = _employee_profile(user)
    outstanding = db.query(ShiftTradeRequest).filter(
        ShiftTradeRequest.status.in_(["open", "pending_manager"])
    ).all()
    blocked_shift_ids = {
        shift_id
        for request in outstanding
        for shift_id in (request.shift_id, request.trade_shift_id)
        if shift_id is not None
    }
    query = db.query(Shift).join(Schedule).filter(
        Shift.employee_profile_id == employee.id,
        published_shift_filter(),
        Shift.starts_at > datetime.now(),
    )
    if blocked_shift_ids:
        query = query.filter(~Shift.id.in_(blocked_shift_ids))
    shifts = query.order_by(Shift.starts_at).all()
    return [
        TradeShiftOption(
            id=shift.id,
            position_name=shift.position.name,
            starts_at=shift.starts_at,
            ends_at=shift.ends_at,
            week_start=shift.schedule.week_start,
        )
        for shift in shifts
    ]


@router.get("/me/shift-trades", response_model=list[ShiftTradeOut])
def get_employee_shift_trades(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = _employee_profile(user)
    own_requests = db.query(ShiftTradeRequest).filter(
        or_(
            ShiftTradeRequest.requester_employee_profile_id == employee.id,
            ShiftTradeRequest.accepted_by_employee_profile_id == employee.id,
        )
    ).all()
    position_ids = _trade_board_position_ids(db, employee)
    board_requests = []
    if position_ids:
        board_requests = (
            db.query(ShiftTradeRequest)
            .join(Shift, Shift.id == ShiftTradeRequest.shift_id)
            .join(Schedule, Schedule.id == Shift.schedule_id)
            .join(
                EmployeeProfile,
                EmployeeProfile.id == ShiftTradeRequest.requester_employee_profile_id,
            )
            .filter(
                ShiftTradeRequest.status == "open",
                ShiftTradeRequest.requester_employee_profile_id != employee.id,
                Shift.position_id.in_(position_ids),
                Shift.starts_at > datetime.now(),
                published_shift_filter(),
                EmployeeProfile.active.is_(True),
            )
            .all()
        )
    requests_by_id = {request.id: request for request in own_requests + board_requests}
    return [
        _shift_trade_out(db, request, employee)
        for request in sorted(requests_by_id.values(), key=lambda item: item.id, reverse=True)
    ]


@router.post(
    "/me/shift-trades",
    response_model=ShiftTradeOut,
    status_code=status.HTTP_201_CREATED,
)
def create_shift_trade(
    payload: ShiftTradeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = _employee_profile(user)
    shift = db.get(Shift, payload.shift_id)
    if shift is None or shift.employee_profile_id != employee.id:
        raise HTTPException(status_code=404, detail="Your shift was not found")
    _ensure_published_future_shift(shift, db)
    existing = db.query(ShiftTradeRequest).filter(
        ShiftTradeRequest.status.in_(["open", "pending_manager"]),
        or_(
            ShiftTradeRequest.shift_id == shift.id,
            ShiftTradeRequest.trade_shift_id == shift.id,
        ),
    ).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="This shift already has a pending trade request")
    request = ShiftTradeRequest(
        shift_id=shift.id,
        requester_employee_profile_id=employee.id,
        kind=payload.kind,
        status="open",
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return _shift_trade_out(db, request, employee)


@router.get(
    "/me/shift-trades/{request_id}/swap-options",
    response_model=list[TradeShiftOption],
)
def get_shift_trade_swap_options(
    request_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = _employee_profile(user)
    request = db.get(ShiftTradeRequest, request_id)
    if request is None or request.kind != "swap":
        raise HTTPException(status_code=404, detail="Swap request not found")
    if request.status != "open" or request.requester_employee_profile_id == employee.id:
        raise HTTPException(status_code=409, detail="This swap request is no longer available")

    shift = db.get(Shift, request.shift_id)
    schedule = _ensure_published_future_shift(shift, db)
    requester = db.get(EmployeeProfile, request.requester_employee_profile_id)
    if not employee.active or not requester.active:
        return []
    if not _can_trade_with_position(employee, shift.position):
        return []

    candidates = db.query(Shift).filter(
        Shift.schedule_id == schedule.id,
        Shift.employee_profile_id == employee.id,
        Shift.starts_at > datetime.now(),
    ).order_by(Shift.starts_at).all()
    outstanding = db.query(ShiftTradeRequest).filter(
        ShiftTradeRequest.status.in_(["open", "pending_manager"]),
        ShiftTradeRequest.id != request.id,
    ).all()
    blocked_shift_ids = {
        shift_id
        for other in outstanding
        for shift_id in (other.shift_id, other.trade_shift_id)
        if shift_id is not None
    }
    excluded = {shift.id}
    options = []
    for candidate in candidates:
        if candidate.id in blocked_shift_ids:
            continue
        if _shift_trade_assignment_issue(
            db,
            employee,
            shift,
            excluded | {candidate.id},
            allow_cross_position_trade=True,
        ):
            continue
        if _shift_trade_assignment_issue(
            db,
            requester,
            candidate,
            excluded | {candidate.id},
            allow_cross_position_trade=True,
        ):
            continue
        options.append(
            TradeShiftOption(
                id=candidate.id,
                position_name=candidate.position.name,
                starts_at=candidate.starts_at,
                ends_at=candidate.ends_at,
                week_start=schedule.week_start,
            )
        )
    return options


@router.patch(
    "/me/shift-trades/{request_id}/response",
    response_model=ShiftTradeOut,
)
def respond_to_shift_trade(
    request_id: int,
    payload: ShiftTradeResponse,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = _employee_profile(user)
    request = db.get(ShiftTradeRequest, request_id)
    if request is None:
        raise HTTPException(status_code=404, detail="Shift-trade request not found")
    if request.status != "open":
        raise HTTPException(status_code=409, detail="This shift-trade request is no longer open")
    if request.requester_employee_profile_id == employee.id:
        raise HTTPException(status_code=403, detail="You cannot respond to your own request")

    shift = db.get(Shift, request.shift_id)
    _ensure_published_future_shift(shift, db)
    requester = db.get(EmployeeProfile, request.requester_employee_profile_id)
    if not employee.active or not requester.active:
        raise HTTPException(status_code=409, detail="Both employees must be active")

    if not payload.accepted:
        if payload.trade_shift_id is not None:
            raise HTTPException(status_code=400, detail="A declined request cannot include a shift")
        request.status = "declined"
    else:
        if request.kind == "offer":
            if payload.trade_shift_id is not None:
                raise HTTPException(status_code=400, detail="A shift offer does not need a swap shift")
            issue = _shift_trade_assignment_issue(
                db,
                employee,
                shift,
                {shift.id},
                allow_cross_position_trade=True,
            )
            if issue:
                raise HTTPException(status_code=409, detail=issue)
        else:
            if payload.trade_shift_id is None:
                raise HTTPException(status_code=400, detail="Choose one of your shifts to swap")
            trade_shift = db.get(Shift, payload.trade_shift_id)
            if (
                trade_shift is None
                or trade_shift.employee_profile_id != employee.id
                or trade_shift.schedule_id != shift.schedule_id
            ):
                raise HTTPException(status_code=400, detail="Choose one of your shifts from this week")
            _ensure_published_future_shift(trade_shift, db)
            conflicting_request = db.query(ShiftTradeRequest).filter(
                ShiftTradeRequest.status.in_(["open", "pending_manager"]),
                ShiftTradeRequest.id != request.id,
                or_(
                    ShiftTradeRequest.shift_id == trade_shift.id,
                    ShiftTradeRequest.trade_shift_id == trade_shift.id,
                ),
            ).first()
            if conflicting_request is not None:
                raise HTTPException(status_code=409, detail="Your selected shift already has a pending trade")
            issue = _shift_trade_assignment_issue(
                db,
                employee,
                shift,
                {shift.id, trade_shift.id},
                allow_cross_position_trade=True,
            ) or _shift_trade_assignment_issue(
                db,
                requester,
                trade_shift,
                {shift.id, trade_shift.id},
                allow_cross_position_trade=True,
            )
            if issue:
                raise HTTPException(status_code=409, detail=issue)
            request.trade_shift_id = trade_shift.id
        request.accepted_by_employee_profile_id = employee.id
        request.status = "pending_manager"
    db.commit()
    db.refresh(request)
    return _shift_trade_out(db, request, employee)


@router.patch("/me/shift-trades/{request_id}/cancel", response_model=ShiftTradeOut)
def cancel_shift_trade(
    request_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    employee = _employee_profile(user)
    request = db.get(ShiftTradeRequest, request_id)
    if request is None or request.requester_employee_profile_id != employee.id:
        raise HTTPException(status_code=404, detail="Your shift-trade request was not found")
    if request.status != "open":
        raise HTTPException(status_code=409, detail="Only open requests can be cancelled")
    request.status = "cancelled"
    db.commit()
    db.refresh(request)
    return _shift_trade_out(db, request, employee)


@router.get("/shift-trades", response_model=list[ShiftTradeOut])
def list_manager_shift_trades(
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    requests = db.query(ShiftTradeRequest).filter(
        ShiftTradeRequest.status == "pending_manager"
    ).order_by(ShiftTradeRequest.created_at.desc()).all()
    return [_shift_trade_out(db, request) for request in requests]


@router.patch("/shift-trades/{request_id}", response_model=ShiftTradeOut)
def review_shift_trade(
    request_id: int,
    payload: ShiftTradeReview,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    request = db.get(ShiftTradeRequest, request_id)
    if request is None:
        raise HTTPException(status_code=404, detail="Shift-trade request not found")
    if request.status != "pending_manager":
        raise HTTPException(status_code=409, detail="Only accepted requests can be reviewed")
    if payload.status == "approved":
        shift = db.get(Shift, request.shift_id)
        _ensure_published_future_shift(shift, db)
        requester = db.get(EmployeeProfile, request.requester_employee_profile_id)
        accepted_by = db.get(EmployeeProfile, request.accepted_by_employee_profile_id)
        if accepted_by is None or shift.employee_profile_id != requester.id:
            raise HTTPException(status_code=409, detail="No employee accepted this request")
        if not requester.active or not accepted_by.active:
            raise HTTPException(status_code=409, detail="Both employees must still be active")
        if request.kind == "offer":
            issue = _shift_trade_assignment_issue(
                db,
                accepted_by,
                shift,
                {shift.id},
                allow_cross_position_trade=True,
            )
            if issue:
                raise HTTPException(status_code=409, detail=issue)
            _require_availability_override([(accepted_by, shift)], payload.override_availability)
            shift.employee = accepted_by
        else:
            trade_shift = db.get(Shift, request.trade_shift_id)
            if trade_shift is None:
                raise HTTPException(status_code=409, detail="The proposed swap shift no longer exists")
            _ensure_published_future_shift(trade_shift, db)
            if (
                trade_shift.employee_profile_id != accepted_by.id
                or shift.schedule_id != trade_shift.schedule_id
            ):
                raise HTTPException(status_code=409, detail="Shift assignments changed after the swap was accepted")
            conflicting_request = db.query(ShiftTradeRequest).filter(
                ShiftTradeRequest.status.in_(["open", "pending_manager"]),
                ShiftTradeRequest.id != request.id,
                or_(
                    ShiftTradeRequest.shift_id == trade_shift.id,
                    ShiftTradeRequest.trade_shift_id == trade_shift.id,
                ),
            ).first()
            if conflicting_request is not None:
                raise HTTPException(status_code=409, detail="A swap shift has another pending trade request")
            excluded = {shift.id, trade_shift.id}
            issue = _shift_trade_assignment_issue(
                db,
                accepted_by,
                shift,
                excluded,
                allow_cross_position_trade=True,
            ) or _shift_trade_assignment_issue(
                db,
                requester,
                trade_shift,
                excluded,
                allow_cross_position_trade=True,
            )
            if issue:
                raise HTTPException(status_code=409, detail=issue)
            _require_availability_override(
                [(accepted_by, shift), (requester, trade_shift)], payload.override_availability
            )
            shift.employee = accepted_by
            trade_shift.employee = requester
        request.status = "approved"
    else:
        request.status = "denied"
    request.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(request)
    return _shift_trade_out(db, request)


@router.get("/time-off", response_model=list[TimeOffOut])
def list_time_off(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = db.query(TimeOffRequest)
    if not has_manager_access(user):
        employee = _employee_profile(user)
        query = query.filter(TimeOffRequest.employee_profile_id == employee.id)
    requests = query.order_by(TimeOffRequest.created_at.desc()).all()
    return [_time_off_out(request) for request in requests]


@router.post("/time-off", response_model=TimeOffOut, status_code=status.HTTP_201_CREATED)
def create_time_off(
    payload: TimeOffCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if effective_user_role(user) != UserRole.EMPLOYEE:
        raise HTTPException(status_code=403, detail="Employee access required")
    employee = _employee_profile(user)
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="End date must be on or after start date")
    blackout = (
        db.query(TimeOffBlackoutDate)
        .filter(
            TimeOffBlackoutDate.blackout_date >= payload.start_date,
            TimeOffBlackoutDate.blackout_date <= payload.end_date,
        )
        .order_by(TimeOffBlackoutDate.blackout_date)
        .first()
    )
    if blackout is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Time-off requests are blocked on {blackout.blackout_date.isoformat()}"
                f" ({blackout.name})."
            ),
        )
    existing = db.query(TimeOffRequest).filter(
        TimeOffRequest.employee_profile_id == employee.id,
        TimeOffRequest.status.in_(["pending", "approved"]),
        TimeOffRequest.start_date <= payload.end_date,
        TimeOffRequest.end_date >= payload.start_date,
    ).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="A pending or approved request already covers those dates")
    request = TimeOffRequest(
        employee_profile_id=employee.id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        note=payload.note,
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return _time_off_out(request)


@router.delete("/time-off/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_time_off(
    request_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    request = db.get(TimeOffRequest, request_id)
    manager = has_manager_access(user)
    if request is None or (not manager and request.employee_profile_id != _employee_profile(user).id):
        raise HTTPException(status_code=404, detail="Time-off request not found")
    if not manager and request.status != "pending":
        raise HTTPException(status_code=409, detail="Ask a manager to delete a reviewed request")
    db.delete(request)
    db.commit()


@router.patch("/time-off/{request_id}", response_model=TimeOffOut)
def review_time_off(
    request_id: int,
    payload: TimeOffReview,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    request = db.get(TimeOffRequest, request_id)
    if request is None:
        raise HTTPException(status_code=404, detail="Time-off request not found")
    if request.status != "pending":
        raise HTTPException(status_code=409, detail="Only pending requests can be reviewed")
    if payload.status == "approved":
        range_start = datetime.combine(request.start_date, time.min)
        range_end = datetime.combine(request.end_date + timedelta(days=1), time.min)
        scheduled_shift = db.query(Shift).filter(
            Shift.employee_profile_id == request.employee_profile_id,
            Shift.starts_at < range_end,
            Shift.ends_at > range_start,
        ).first()
        if scheduled_shift is not None:
            raise HTTPException(
                status_code=409,
                detail="Move or remove the employee's scheduled shifts before approving time off",
            )
    request.status = payload.status
    request.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(request)
    return _time_off_out(request)
