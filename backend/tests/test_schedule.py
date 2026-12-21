from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.scheduling.calendar import bounds, surrounding
from app.schemas.schedule_schema import ScheduleSettings


@pytest.mark.parametrize(
    "bad",
    [
        {"timezone": "Mars/Phobos"},
        {"timezone": "../UTC"},
        {"timezone": "Asia//Kolkata"},
        {"local_time": "24:00"},
        {"local_time": "09:60"},
        {"local_time": "19:00:30"},
        {"weekday": 0},
        {"frequency": "weekly"},
        {"frequency": "weekly", "weekday": True},
        {"enabled": 1},
        {"paused": True},
        {"mission": {"id": "injected"}},
        {"mission": {"pause_after_search": True}},
        {"mission": {"signals_region": "india"}},
    ],
)
def test_schedule_rejects_invalid_controls(bad):
    with pytest.raises(ValidationError):
        ScheduleSettings(**bad)


def test_weekly_local_time_and_exact_due_boundary():
    settings = ScheduleSettings(
        timezone="Asia/Kolkata", frequency="weekly", weekday=0, local_time="00:15"
    )
    instant = datetime(2026, 12, 20, 18, 45, tzinfo=UTC)
    assert surrounding(settings, instant) == (instant, instant + timedelta(days=7))
    assert surrounding(settings, instant - timedelta(microseconds=1))[1] == instant


def test_dst_gap_moves_forward_fold_runs_once_and_reports_use_local_dates():
    zone = "America/New_York"
    spring = ScheduleSettings(timezone=zone, local_time="02:30")
    autumn = ScheduleSettings(timezone=zone, local_time="01:30")
    assert surrounding(spring, datetime(2026, 3, 8, 7, tzinfo=UTC))[1] == datetime(
        2026, 3, 8, 7, 30, tzinfo=UTC
    )
    assert surrounding(autumn, datetime(2026, 11, 1, 6, 30, tzinfo=UTC)) == (
        datetime(2026, 11, 1, 5, 30, tzinfo=UTC),
        datetime(2026, 11, 2, 6, 30, tzinfo=UTC),
    )
    for day, hours in [(date(2026, 3, 8), 23), (date(2026, 11, 1), 25)]:
        start, end = bounds(day, zone)
        assert end - start == timedelta(hours=hours)
