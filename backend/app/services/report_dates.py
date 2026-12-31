"""India calendar boundaries shared by weather, certificates and exports."""
from datetime import date, datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), "IST")


def local_time(value: datetime) -> datetime:
    return value.astimezone(IST) if value.tzinfo else value.replace(tzinfo=IST)


def day_start(value: date) -> datetime:
    return datetime.combine(value, time.min, tzinfo=IST)


def date_filters(start: str | None, end: str | None):
    """Dates include the whole IST day. Retain exact bounds for ISO timestamps."""
    lower = local_time(datetime.fromisoformat(start)) if start is not None else None
    upper = local_time(datetime.fromisoformat(end)) if end is not None else None
    exclusive = False
    if end is not None:
        try:
            day = date.fromisoformat(end)
        except ValueError:
            pass
        else:
            upper = day_start(day + timedelta(days=1)) if day < date.max else None
            exclusive = True
    if lower and upper and (lower > upper or (exclusive and lower == upper)):
        raise ValueError("Invalid date range")
    return lower, upper, exclusive
