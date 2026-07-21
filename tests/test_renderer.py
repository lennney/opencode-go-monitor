"""Tests for src/renderer.py — terminal rendering and JSON output."""

from datetime import datetime, timezone, timedelta
from rich.console import Console
from src.renderer import (
    build_progress_bar,
    fmt_seconds,
    render_dashboard,
    render_velocity,
    to_json,
)
from src.consts import LIMITS


# ── build_progress_bar ─────────────────────────────────────────────────

class TestBuildProgressBar:
    """Progress bar rendering with color thresholds."""

    def test_build_progress_bar_green(self):
        """30% → bar with 6 filled chars (█), style=green."""
        bar, style = build_progress_bar(30.0)
        assert bar.count("█") == 6
        assert bar.count("░") == 14
        assert style == "green"

    def test_build_progress_bar_yellow(self):
        """75% → bar with 15 filled chars, style=yellow."""
        bar, style = build_progress_bar(75.0)
        assert bar.count("█") == 15
        assert bar.count("░") == 5
        assert style == "yellow"

    def test_build_progress_bar_red(self):
        """95% → bar with 19 filled chars, style=red."""
        bar, style = build_progress_bar(95.0)
        assert bar.count("█") == 19
        assert bar.count("░") == 1
        assert style == "red"

    def test_low_end(self):
        """0% → all empty."""
        bar, style = build_progress_bar(0.0)
        assert bar.count("█") == 0
        assert bar.count("░") == 20
        assert style == "green"

    def test_high_end(self):
        """100% → all filled."""
        bar, style = build_progress_bar(100.0)
        assert bar.count("█") == 20
        assert bar.count("░") == 0
        assert style == "red"

    def test_custom_width(self):
        """Custom width of 10 should produce 10-char bar."""
        bar, _ = build_progress_bar(50.0, width=10)
        assert len(bar) == 10
        assert bar.count("█") == 5
        assert bar.count("░") == 5

    def test_threshold_boundary_yellow(self):
        """Exactly 70% → yellow (>=70 threshold)."""
        _, style = build_progress_bar(70.0)
        assert style == "yellow"

    def test_threshold_boundary_green(self):
        """69.9% → green (below 70)."""
        _, style = build_progress_bar(69.9)
        assert style == "green"

    def test_threshold_boundary_red(self):
        """Exactly 90% → red (>=90 threshold)."""
        _, style = build_progress_bar(90.0)
        assert style == "red"

    def test_threshold_boundary_yellow_89(self):
        """89.9% → yellow (below 90)."""
        _, style = build_progress_bar(89.9)
        assert style == "yellow"


# ── fmt_seconds ────────────────────────────────────────────────────────

class TestFmtSeconds:
    """Human-readable time formatting."""

    def test_hours_and_minutes(self):
        """3661s → 1h 1m."""
        assert fmt_seconds(3661) == "1h 1m"

    def test_days_and_hours(self):
        """86400s → 1d 0h."""
        assert fmt_seconds(86400) == "1d 0h"

    def test_zero(self):
        """0s → 即将重置."""
        assert fmt_seconds(0) == "即将重置"

    def test_negative(self):
        """Negative seconds → 即将重置."""
        assert fmt_seconds(-10) == "即将重置"

    def test_exact_one_hour(self):
        """3600s → 1h 0m."""
        assert fmt_seconds(3600) == "1h 0m"

    def test_exact_one_day(self):
        """86400s → 1d 0h (handled by days branch)."""
        assert fmt_seconds(86400) == "1d 0h"

    def test_multi_day(self):
        """200000s → 2d 7h (2*86400=172800, remainder 27200/3600=7.55→7)."""
        assert fmt_seconds(200000) == "2d 7h"

    def test_minutes_only(self):
        """120s → 2m."""
        assert fmt_seconds(120) == "2m"

    def test_seconds_below_minute(self):
        """30s → 1m (minimum 1 minute)."""
        assert fmt_seconds(30) == "1m"


# ── to_json ────────────────────────────────────────────────────────────

class TestToJson:
    """Standardized JSON output format."""

    def test_to_json_success(self):
        """Valid data with rolling/weekly/monthly → ok=true, correct structure."""
        now = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
        data = {
            "account": "test-workspace",
            "rolling": {"used_pct": 41.67, "resets_in": 1800},
            "weekly": {"used_pct": 20.0, "resets_in": 561600},
            "monthly": {"used_pct": 10.0, "resets_in": 1684800},
        }
        result = to_json(data, _now=now)

        assert result["ok"] is True
        assert result["timestamp"] == "2026-07-21T12:00:00+00:00"
        assert result["account"] == "test-workspace"

        assert result["rolling"]["used_pct"] == 41.67
        assert result["rolling"]["resets_in"] == 1800
        assert result["weekly"]["used_pct"] == 20.0
        assert result["weekly"]["resets_in"] == 561600
        assert result["monthly"]["used_pct"] == 10.0
        assert result["monthly"]["resets_in"] == 1684800

    def test_to_json_error(self):
        """Input with _error → ok=false, errors non-empty."""
        now = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
        data = {"_error": "Invalid cookie"}
        result = to_json(data, _now=now)

        assert result["ok"] is False
        assert "errors" in result
        assert len(result["errors"]) > 0
        assert "Invalid cookie" in result["errors"]

    def test_to_json_error_with_list(self):
        """Input with _errors list → errors preserved."""
        now = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
        data = {"_errors": ["Network error", "Timeout"]}
        result = to_json(data, _now=now)

        assert result["ok"] is False
        assert result["errors"] == ["Network error", "Timeout"]

    def test_to_json_adds_resets_at(self):
        """Each window has a resets_at field (ISO timestamp)."""
        now = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
        data = {
            "account": "test-workspace",
            "rolling": {"used_pct": 41.67, "resets_in": 1800},   # +30min
            "weekly": {"used_pct": 20.0, "resets_in": 561600},   # +6.5d
            "monthly": {"used_pct": 10.0, "resets_in": 1684800}, # +19.5d
        }
        result = to_json(data, _now=now)

        for key in ("rolling", "weekly", "monthly"):
            assert "resets_at" in result[key], f"{key} missing resets_at"
            assert isinstance(result[key]["resets_at"], str)

        # Verify the actual timestamps
        assert result["rolling"]["resets_at"] == "2026-07-21T12:30:00+00:00"
        # 561600s = 6.5 days → July 21 + 6d 12h = July 28 00:00
        weekly_expected = (now + timedelta(seconds=561600)).isoformat()
        assert result["weekly"]["resets_at"] == weekly_expected
        monthly_expected = (now + timedelta(seconds=1684800)).isoformat()
        assert result["monthly"]["resets_at"] == monthly_expected

    def test_to_json_partial_data(self):
        """Missing windows should still work with defaults."""
        now = datetime(2026, 7, 21, 12, 0, 0, tzinfo=timezone.utc)
        data = {"account": "minimal"}
        result = to_json(data, _now=now)

        assert result["ok"] is True
        assert result["rolling"]["used_pct"] == 0.0
        assert result["rolling"]["resets_in"] == 0
        assert "resets_at" in result["rolling"]


# ── render_dashboard ──────────────────────────────────────────────────

class TestRenderDashboard:
    """Dashboard rendering does not crash with various inputs."""

    def test_render_dashboard_does_not_crash(self):
        """Call render_dashboard with valid data should not raise (use console.capture)."""
        data = {
            "account": "test-workspace",
            "rolling": {"used_pct": 41.67, "resets_in": 1800},
            "weekly": {"used_pct": 20.0, "resets_in": 561600},
            "monthly": {"used_pct": 10.0, "resets_in": 1684800},
        }
        console = Console()
        with console.capture() as capture:
            render_dashboard(data, console=console)
        output = capture.get()
        # Basic sanity — output should contain key labels
        assert "Rolling" in output
        assert "Weekly" in output
        assert "Monthly" in output

    def test_render_dashboard_empty(self):
        """Empty data should not crash either."""
        console = Console()
        with console.capture() as capture:
            render_dashboard({}, console=console)
        output = capture.get()
        # Should still render something
        assert len(output) > 0

    def test_render_dashboard_near_limit(self):
        """High percentage values render correctly."""
        data = {
            "account": "test-workspace",
            "rolling": {"used_pct": 95.0, "resets_in": 300},    # 5m
            "weekly": {"used_pct": 100.0, "resets_in": 0},
            "monthly": {"used_pct": 50.0, "resets_in": 3600},   # 1h
        }
        console = Console()
        with console.capture() as capture:
            render_dashboard(data, console=console)
        output = capture.get()
        assert "95" in output
        assert "100" in output


# ── render_velocity ───────────────────────────────────────────────────

class TestRenderVelocity:
    """Velocity rendering does not crash."""

    def test_render_velocity_does_not_crash(self):
        """Call render_velocity with valid data should not raise."""
        data = {
            "velocity": {
                "rolling": {"dollar_per_hour": 0.6, "eta_hours": 5.0},
                "weekly": {"dollar_per_hour": 0.3, "eta_hours": 20.0},
                "monthly": {"dollar_per_hour": 0.15, "eta_hours": 100.0},
            },
        }
        console = Console()
        with console.capture() as capture:
            render_velocity(data, console=console)
        output = capture.get()
        assert "Rolling" in output or "rolling" in output
        assert "$" in output

    def test_render_velocity_empty(self):
        """Empty velocity should not crash."""
        console = Console()
        with console.capture() as capture:
            render_velocity({}, console=console)
        output = capture.get()
        assert len(output) > 0

    def test_render_velocity_over_limit(self):
        """Negative ETA (over limit) should not crash."""
        data = {
            "velocity": {
                "rolling": {"dollar_per_hour": 1.0, "eta_hours": -2.0},
            },
        }
        console = Console()
        with console.capture() as capture:
            render_velocity(data, console=console)
        output = capture.get()
        assert "Over limit" in output
