"""Tests for src/calculator.py — window calculations, velocity, and ETA."""

from datetime import datetime, timezone
import pytest
from src.calculator import Calculator
from src.consts import LIMITS, COST_DIVISOR


def make_record(cost: int, time_str: str) -> dict:
    return {"cost": cost, "timeCreated": time_str}


def make_snapshot(timestamp: str, used_pct: float) -> dict:
    return {"timestamp": timestamp, "rolling": {"used_pct": used_pct}}


class TestRollingWindow:
    """5-hour sliding window calculations."""

    def test_rolling_window(self):
        """5 records of $1 each within 5h → ~41.67% of $12 limit."""
        now = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
        records = [
            make_record(100_000_000, "2026-07-21T07:30:00Z"),  # 4.5h ago
            make_record(100_000_000, "2026-07-21T08:30:00Z"),  # 3.5h ago
            make_record(100_000_000, "2026-07-21T09:30:00Z"),  # 2.5h ago
            make_record(100_000_000, "2026-07-21T10:30:00Z"),  # 1.5h ago
            make_record(100_000_000, "2026-07-21T11:30:00Z"),  # 0.5h ago
        ]
        result = Calculator.calc_windows(records, now)
        # 5 / 12 * 100 ≈ 41.6667
        assert result["rolling"]["used_pct"] == pytest.approx(41.67, rel=0.01)
        # Oldest record at 07:30 falls out at 12:30 → 30 min = 1800s
        assert result["rolling"]["resets_in"] == pytest.approx(1800, rel=0.01)

    def test_rolling_empty(self):
        """Empty records → used_pct=0, resets_in=0."""
        now = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
        result = Calculator.calc_windows([], now)
        assert result["rolling"]["used_pct"] == 0
        assert result["rolling"]["resets_in"] == 0

    def test_rolling_outside_window(self):
        """Records outside 5h window should be excluded."""
        now = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
        records = [
            make_record(1_000_000_000, "2026-07-21T06:59:00Z"),  # 5h1m ago — outside
            make_record(100_000_000, "2026-07-21T11:00:00Z"),    # 1h ago — inside
        ]
        result = Calculator.calc_windows(records, now)
        # Only $1 inside the window
        assert result["rolling"]["used_pct"] == pytest.approx(8.33, rel=0.01)  # 1/12*100


class TestWeeklyWindow:
    """Weekly window anchored at UTC Monday 00:00."""

    def test_weekly_window(self):
        """Verify weekly window starts from UTC Monday 00:00."""
        # July 20, 2026 is Monday
        now = datetime(2026, 7, 20, 12, 0, 0, tzinfo=timezone.utc)
        records = [
            make_record(100_000_000, "2026-07-19T23:00:00Z"),  # Sunday — outside week
            make_record(100_000_000, "2026-07-20T06:00:00Z"),  # Monday — inside
            make_record(100_000_000, "2026-07-20T10:00:00Z"),  # Monday — inside
        ]
        result = Calculator.calc_windows(records, now)
        # $2 accounted (Sunday excluded)
        assert result["weekly"]["used_pct"] == pytest.approx(6.67, rel=0.01)  # 2/30*100
        # Next Monday: July 27 00:00 UTC — 6.5 days from Monday 12:00
        assert result["weekly"]["resets_in"] == pytest.approx(561600, rel=0.01)

    def test_weekly_resets_on_monday(self):
        """At Monday 00:00, weekly resets immediately."""
        # Monday July 20, 00:00 UTC — fresh week
        now = datetime(2026, 7, 20, 0, 0, 0, tzinfo=timezone.utc)
        records = [
            make_record(100_000_000, "2026-07-19T23:59:00Z"),  # last week
            make_record(100_000_000, "2026-07-20T00:00:00Z"),  # this week
        ]
        result = Calculator.calc_windows(records, now)
        assert result["weekly"]["used_pct"] == pytest.approx(3.33, rel=0.01)  # 1/30*100
        # Next Monday is July 27 00:00 = 7 days
        assert result["weekly"]["resets_in"] == pytest.approx(604800, rel=0.01)


class TestMonthlyWindow:
    """Monthly window anchored at earliest record's day+time."""

    def test_monthly_window(self):
        """Verify monthly window based on earliest record anchor."""
        now = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
        # Earliest record: July 10 → anchor day=10
        records = [
            make_record(200_000_000, "2026-07-10T00:00:00Z"),  # $2, anchor
            make_record(100_000_000, "2026-07-15T00:00:00Z"),  # $1
            make_record(300_000_000, "2026-07-20T00:00:00Z"),  # $3
        ]
        result = Calculator.calc_windows(records, now)
        # $6 / $60 * 100 = 10%
        assert result["monthly"]["used_pct"] == pytest.approx(10.0, rel=0.01)
        # Subscription month: July 10 00:00 to August 10 00:00
        # resets_in = Aug 10 00:00 - Jul 21 12:00 = 19.5 days
        assert result["monthly"]["resets_in"] == pytest.approx(1684800, rel=0.01)

    def test_monthly_before_anchor_day(self):
        """When now's day-of-month < anchor_day, window started last month."""
        now = datetime(2026, 7, 5, 12, 0, 0, tzinfo=timezone.utc)
        # Earliest record from June 15 → anchor day=15
        records = [
            make_record(600_000_000, "2026-06-15T00:00:00Z"),  # $6, anchor
            make_record(600_000_000, "2026-06-20T00:00:00Z"),  # $6
        ]
        result = Calculator.calc_windows(records, now)
        # $12 / $60 * 100 = 20%
        assert result["monthly"]["used_pct"] == pytest.approx(20.0, rel=0.01)
        # Subscription month: June 15 00:00 to July 15 00:00
        # resets_in = Jul 15 00:00 - Jul 5 12:00 = 9.5 days = 820800
        assert result["monthly"]["resets_in"] == pytest.approx(820800, rel=0.01)

    def test_monthly_anchor_at_month_end(self):
        """Anchor day beyond month length clamps to last day."""
        now = datetime(2026, 2, 20, 12, 0, 0, tzinfo=timezone.utc)
        # Earliest record: Jan 31 → anchor day=31 (Feb only has 28 in 2026)
        records = [
            make_record(600_000_000, "2026-01-31T00:00:00Z"),  # $6, anchor
        ]
        result = Calculator.calc_windows(records, now)
        # $6 / $60 * 100 = 10%
        assert result["monthly"]["used_pct"] == pytest.approx(10.0, rel=0.01)
        # Window: Jan 31 00:00 → Feb 28 00:00
        # resets_in = Feb 28 00:00 - Feb 20 12:00 = 7.5 days = 648000
        assert result["monthly"]["resets_in"] == pytest.approx(648000, rel=0.01)


class TestCappedAt100:
    """Used percentage should never exceed 100."""

    def test_capped_rolling(self):
        """Rolling usage exceeding limit → capped at 100."""
        now = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
        records = [
            make_record(2_000_000_000, "2026-07-21T11:00:00Z"),  # $20, limit is $12
        ]
        result = Calculator.calc_windows(records, now)
        assert result["rolling"]["used_pct"] == 100.0

    def test_capped_weekly(self):
        """Weekly usage exceeding limit → capped at 100."""
        now = datetime(2026, 7, 20, 12, 0, 0, tzinfo=timezone.utc)
        records = [
            make_record(4_000_000_000, "2026-07-20T06:00:00Z"),  # $40, weekly limit $30
        ]
        result = Calculator.calc_windows(records, now)
        assert result["weekly"]["used_pct"] == 100.0

    def test_capped_monthly(self):
        """Monthly usage exceeding limit → capped at 100."""
        now = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
        records = [
            make_record(8_000_000_000, "2026-07-10T00:00:00Z"),  # $80, monthly limit $60
        ]
        result = Calculator.calc_windows(records, now)
        assert result["monthly"]["used_pct"] == 100.0


class TestVelocity:
    """Consumption rate calculations from snapshots."""

    def test_velocity_two_snapshots(self):
        """Two snapshots 1h apart, used_pct 10→15 → $0.6/h."""
        snapshots = [
            make_snapshot("2026-07-21T10:00:00Z", 10.0),
            make_snapshot("2026-07-21T11:00:00Z", 15.0),
        ]
        result = Calculator.calc_velocity(snapshots)
        assert result["dollar_per_hour"] == pytest.approx(0.6, rel=0.01)

    def test_velocity_single_snapshot(self):
        """Single snapshot → empty dict."""
        snapshots = [
            make_snapshot("2026-07-21T10:00:00Z", 10.0),
        ]
        result = Calculator.calc_velocity(snapshots)
        assert result == {}

    def test_velocity_empty(self):
        """Empty snapshots → empty dict."""
        result = Calculator.calc_velocity([])
        assert result == {}

    def test_velocity_too_close(self):
        """Snapshots less than 5 min apart → empty dict (not enough data)."""
        snapshots = [
            make_snapshot("2026-07-21T10:00:00Z", 10.0),
            make_snapshot("2026-07-21T10:03:00Z", 11.0),  # only 3 min later
        ]
        result = Calculator.calc_velocity(snapshots)
        assert result == {}

    def test_velocity_many_snapshots(self):
        """Uses the most recent pair that is >= 5 min apart."""
        snapshots = [
            make_snapshot("2026-07-21T08:00:00Z", 5.0),   # 3h ago
            make_snapshot("2026-07-21T10:30:00Z", 12.0),  # 30min ago
            make_snapshot("2026-07-21T10:33:00Z", 13.0),  # 27min ago — <5min from 10:30
            make_snapshot("2026-07-21T11:00:00Z", 15.0),  # now
        ]
        result = Calculator.calc_velocity(snapshots)
        # Skips (11:00, 10:33) only 27 min apart... wait, 27 >= 5!
        # Actually uses (11:00, 10:33) which is 27 min apart, delta_pct=2
        # dollars = 2/100 * 12 = 0.24, hours = 27/60 = 0.45, rate = 0.533...
        assert result["dollar_per_hour"] == pytest.approx(0.5333, rel=0.01)


class TestETA:
    """Estimated time until limit depletion."""

    def test_eta_normal(self):
        """50% used + $1/h + $12 limit → ~6 hours remaining."""
        hours = Calculator.calc_eta(50.0, LIMITS["rolling"], 1.0)
        assert hours == pytest.approx(6.0, rel=0.01)

    def test_eta_zero_rate(self):
        """Zero rate → None (cannot predict)."""
        hours = Calculator.calc_eta(50.0, LIMITS["rolling"], 0.0)
        assert hours is None

    def test_eta_over_limit(self):
        """Already over limit → negative value."""
        hours = Calculator.calc_eta(110.0, LIMITS["rolling"], 1.0)
        assert hours < 0

    def test_eta_exact_limit(self):
        """Exactly at 100% → 0 hours remaining."""
        hours = Calculator.calc_eta(100.0, LIMITS["rolling"], 1.0)
        assert hours == pytest.approx(0.0, rel=0.01)

    def test_eta_small_rate(self):
        """Very small rate → large ETA."""
        hours = Calculator.calc_eta(0.0, LIMITS["rolling"], 0.01)
        # $12 / $0.01/h = 1200h
        assert hours == pytest.approx(1200.0, rel=0.01)


class TestWeekStartHelper:
    """Direct test for _week_start_utc helper."""

    def test_week_start_monday(self):
        """Monday at noon → Monday 00:00."""
        dt = datetime(2026, 7, 20, 12, 0, 0, tzinfo=timezone.utc)  # Monday
        ts = Calculator._week_start_utc(dt)
        expected = datetime(2026, 7, 20, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        assert ts == expected

    def test_week_start_tuesday(self):
        """Tuesday → previous Monday 00:00."""
        dt = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)  # Tuesday
        ts = Calculator._week_start_utc(dt)
        expected = datetime(2026, 7, 20, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        assert ts == expected

    def test_week_start_sunday(self):
        """Sunday → previous Monday 00:00."""
        dt = datetime(2026, 7, 26, 12, 0, 0, tzinfo=timezone.utc)  # Sunday
        ts = Calculator._week_start_utc(dt)
        expected = datetime(2026, 7, 20, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        assert ts == expected


class TestSubscriptionMonthBounds:
    """Direct test for _subscription_month_bounds helper."""

    def test_same_month(self):
        """Now is in same month as anchor, day >= anchor_day."""
        now = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
        earliest = datetime(2026, 7, 10, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        start, end = Calculator._subscription_month_bounds(now, earliest)
        expected_start = datetime(2026, 7, 10, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        expected_end = datetime(2026, 8, 10, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        assert start == expected_start
        assert end == expected_end

    def test_previous_month(self):
        """Now's day < anchor_day → window started last month."""
        now = datetime(2026, 7, 5, 12, 0, 0, tzinfo=timezone.utc)
        earliest = datetime(2026, 7, 15, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        start, end = Calculator._subscription_month_bounds(now, earliest)
        expected_start = datetime(2026, 6, 15, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        expected_end = datetime(2026, 7, 15, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        assert start == expected_start
        assert end == expected_end

    def test_month_end_clamping(self):
        """Anchor day 31 in February → clamp to 28 (non-leap)."""
        now = datetime(2026, 2, 20, 12, 0, 0, tzinfo=timezone.utc)
        earliest = datetime(2026, 1, 31, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        start, end = Calculator._subscription_month_bounds(now, earliest)
        expected_start = datetime(2026, 1, 31, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        expected_end = datetime(2026, 2, 28, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        assert start == expected_start
        assert end == expected_end

    def test_year_boundary(self):
        """Anchor in December, now in January."""
        now = datetime(2026, 1, 10, 12, 0, 0, tzinfo=timezone.utc)
        earliest = datetime(2025, 12, 15, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        start, end = Calculator._subscription_month_bounds(now, earliest)
        expected_start = datetime(2025, 12, 15, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        expected_end = datetime(2026, 1, 15, 0, 0, 0, tzinfo=timezone.utc).timestamp()
        assert start == expected_start
        assert end == expected_end
