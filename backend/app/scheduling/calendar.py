"""Calendar slots use local wall time. All comparisons use aware UTC instants."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.schemas.schedule_schema import ScheduleSettings


def slot(settings: ScheduleSettings, day: date) -> datetime:
    # First occurrence on a fold. A missing wall time moves forward by the DST gap.
    local = datetime.combine(
        day, time.fromisoformat(settings.local_time), ZoneInfo(settings.timezone)
    )
    return local.astimezone(UTC)


def surrounding(settings: ScheduleSettings, now: datetime) -> tuple[datetime, datetime]:
    """Latest due instant and first future instant. Never iterate over missed weeks."""
    today = now.astimezone(ZoneInfo(settings.timezone)).date()
    period = timedelta(days=1)
    if settings.weekday is not None:
        today -= timedelta(days=(today.weekday() - settings.weekday) % 7)
        period = timedelta(days=7)
    current = slot(settings, today)
    if current > now:
        return slot(settings, today - period), current
    return current, slot(settings, today + period)


def bounds(day: date, zone: str) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, ZoneInfo(zone))
    return start.astimezone(UTC), (start + timedelta(days=1)).astimezone(UTC)
