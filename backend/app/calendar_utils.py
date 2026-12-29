from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models import Holiday


def _nth_weekday(year: int, month: int, weekday: int, occurrence: int) -> date:
    first = date(year, month, 1)
    days_until = (weekday - first.weekday()) % 7
    return first + timedelta(days=days_until + 7 * (occurrence - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    if month == 12:
        last = date(year, 12, 31)
    else:
        last = date(year, month + 1, 1) - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _easter_sunday(year: int) -> date:
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def general_holidays(year: int) -> list[tuple[date, str]]:
    thanksgiving = _nth_weekday(year, 11, 3, 4)
    return [
        (date(year, 1, 1), "New Year's Day"),
        (_nth_weekday(year, 1, 0, 3), "Martin Luther King Jr. Day"),
        (date(year, 2, 14), "Valentine's Day"),
        (_nth_weekday(year, 2, 0, 3), "Presidents' Day"),
        (_easter_sunday(year), "Easter"),
        (_last_weekday(year, 5, 0), "Memorial Day"),
        (date(year, 6, 19), "Juneteenth"),
        (date(year, 7, 4), "Independence Day"),
        (_nth_weekday(year, 9, 0, 1), "Labor Day"),
        (date(year, 10, 31), "Halloween"),
        (date(year, 11, 11), "Veterans Day"),
        (thanksgiving, "Thanksgiving"),
        (thanksgiving - timedelta(days=1), "Thanksgiving Eve"),
        (date(year, 12, 24), "Christmas Eve"),
        (date(year, 12, 25), "Christmas Day"),
        (date(year, 12, 31), "New Year's Eve"),
    ]


def ensure_general_holidays(db: Session, start_year: int, end_year: int) -> None:
    existing_dates = {
        holiday_date
        for (holiday_date,) in db.query(Holiday.holiday_date)
        .filter(
            Holiday.holiday_date >= date(start_year, 1, 1),
            Holiday.holiday_date <= date(end_year, 12, 31),
        )
        .all()
    }
    for year in range(start_year, end_year + 1):
        for holiday_date, name in general_holidays(year):
            if holiday_date not in existing_dates:
                db.add(Holiday(
                    holiday_date=holiday_date,
                    name=name,
                    is_default=True,
                ))
    db.flush()
