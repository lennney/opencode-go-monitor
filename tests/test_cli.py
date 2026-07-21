"""Tests for src/cli — CLI argument routing and command execution."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

from src.auth import Auth
from src.consts import BASE_URL


# ── helpers ─────────────────────────────────────────────────────────


def _go_html(usage_pct: float = 30.0) -> str:
    """Build a minimal /go page HTML with embedded quota."""
    return (
        '<html><body><script>'
        f'rollingUsage:$R[15]={{{{status:"ok",resetInSec:3600,usagePercent:{usage_pct}}}}}'
        '</script></body></html>'
    )


def _usage_html(now: datetime | None = None) -> str:
    """Build usage page HTML with records having fresh timestamps.

    Generates timestamps within the last hour so records fall into
    the 5-hour rolling window.
    """
    if now is None:
        now = datetime.now(timezone.utc)

    t1 = (now - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    t2 = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S.000Z")

    return f"""<!DOCTYPE html>
<html lang="zh">
<head><title>Usage - OpenCode</title></head>
<body>
<div id="app">
<script>
window.$R = {{}};
$R[25] = [
  $R[26]= {{
    id: "rec_001",
    timeCreated: $R[27]=new Date("{t1}"),
    model: "deepseek-v4-flash",
    inputTokens: 169,
    outputTokens: 855,
    reasoningTokens: 21,
    cacheReadTokens: 74880,
    cacheWriteTokens: 0,
    cost: 47272,
    currency: "usd"
  }},
  $R[28]= {{
    id: "rec_002",
    timeCreated: $R[29]=new Date("{t2}"),
    model: "deepseek-v4-flash",
    inputTokens: 250,
    outputTokens: 1200,
    reasoningTokens: 30,
    cacheReadTokens: 50000,
    cacheWriteTokens: 100,
    cost: 52300,
    currency: "usd"
  }}
];
</script>
</div>
</body>
</html>"""


def _usage_html_high_cost(now: datetime | None = None) -> str:
    """Build usage page with high-cost records (well above $12 limit)."""
    if now is None:
        now = datetime.now(timezone.utc)

    t1 = (now - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    t2 = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S.000Z")

    return f"""<!DOCTYPE html>
<html lang="zh">
<head><title>Usage - OpenCode</title></head>
<body>
<div id="app">
<script>
window.$R = {{}};
$R[25] = [
  $R[26]= {{
    id: "rec_001",
    timeCreated: $R[27]=new Date("{t1}"),
    model: "deepseek-v4-flash",
    inputTokens: 169,
    outputTokens: 855,
    reasoningTokens: 21,
    cacheReadTokens: 74880,
    cacheWriteTokens: 0,
    cost: 6000000000,
    currency: "usd"
  }},
  $R[28]= {{
    id: "rec_002",
    timeCreated: $R[29]=new Date("{t2}"),
    model: "deepseek-v4-flash",
    inputTokens: 250,
    outputTokens: 1200,
    reasoningTokens: 30,
    cacheReadTokens: 50000,
    cacheWriteTokens: 100,
    cost: 6000000000,
    currency: "usd"
  }}
];
</script>
</div>
</body>
</html>"""


# ── fixtures ────────────────────────────────────────────────────────


@pytest.fixture
def mock_auth(monkeypatch):
    """Prevent Auth.resolve() from reading real env/files."""
    auth = Auth(workspace_id="ws_test", cookie="test_cookie_value")
    monkeypatch.setattr(Auth, "resolve", lambda: auth)
    return auth


# ── Default dashboard ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_default_dashboard(mock_auth, httpx_mock, capsys):
    """Default no-args command: fetch /go + /usage, display Rich dashboard."""
    httpx_mock.add_response(url=f"{BASE_URL}/go", status_code=200, text=_go_html(30.0))
    httpx_mock.add_response(
        url=f"{BASE_URL}/usage", status_code=200, text=_usage_html()
    )

    with patch.object(sys, "argv", ["ogm"]):
        from src.cli import main_async

        await main_async()

    captured = capsys.readouterr()
    out = captured.out
    assert len(out) > 0
    # Rich dashboard output — look for Panel markers
    assert "Usage Dashboard" in out or "Rolling" in out or "Limit" in out


@pytest.mark.asyncio
async def test_dashboard_json_output(mock_auth, httpx_mock, capsys):
    """--json flag: produces standardized JSON with ok/timestamp/windows."""
    httpx_mock.add_response(url=f"{BASE_URL}/go", status_code=200, text=_go_html(30.0))
    httpx_mock.add_response(
        url=f"{BASE_URL}/usage", status_code=200, text=_usage_html()
    )

    with patch.object(sys, "argv", ["ogm", "--json"]):
        from src.cli import main_async

        await main_async()

    captured = capsys.readouterr()
    data = json.loads(captured.out)
    # Standardized JSON shape from renderer.to_json
    assert data["ok"] is True
    assert "timestamp" in data
    assert "rolling" in data
    assert "used_pct" in data["rolling"]
    assert "resets_in" in data["rolling"]
    assert "weekly" in data
    assert "monthly" in data


# ── Save ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_save_command(mock_auth, monkeypatch, tmp_path, capsys):
    """save <ws> <cookie> calls Auth.save_config and writes config file."""
    config_path = tmp_path / ".opencode-go-monitor.json"
    monkeypatch.setattr("src.cli.CONFIG_PATH_DEFAULT", str(config_path))

    def _saving(ws, ck):
        config_path.write_text(json.dumps({"workspace_id": ws, "auth_cookie": ck}))
        config_path.chmod(0o600)

    monkeypatch.setattr(Auth, "save_config", _saving)

    with patch.object(sys, "argv", ["ogm", "save", "ws-custom", "cookie-custom"]):
        from src.cli import main_async

        await main_async()

    captured = capsys.readouterr()
    assert len(captured.out) > 0

    # Verify the file was actually written
    assert config_path.exists()
    saved = json.loads(config_path.read_text())
    assert saved["workspace_id"] == "ws-custom"
    assert saved["auth_cookie"] == "cookie-custom"


# ── Check ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_check_below_threshold(mock_auth, httpx_mock):
    """check --warn 80 with low-cost records → exit 0."""
    httpx_mock.add_response(
        url=f"{BASE_URL}/usage", status_code=200, text=_usage_html()
    )

    with patch.object(sys, "argv", ["ogm", "check", "--warn", "80"]):
        from src.cli import main_async

        with pytest.raises(SystemExit) as exc:
            await main_async()

        assert exc.value.code == 0


@pytest.mark.asyncio
async def test_check_above_threshold(mock_auth, httpx_mock):
    """check --warn 1 with $120 in rolling window → exit 1."""
    httpx_mock.add_response(
        url=f"{BASE_URL}/usage", status_code=200, text=_usage_html_high_cost()
    )

    with patch.object(sys, "argv", ["ogm", "check", "--warn", "1"]):
        from src.cli import main_async

        with pytest.raises(SystemExit) as exc:
            await main_async()

        assert exc.value.code == 1


@pytest.mark.asyncio
async def test_check_no_records_exit_zero(mock_auth, httpx_mock):
    """check with fetch failure (403) exits 0 (skip check)."""
    httpx_mock.add_response(
        url=f"{BASE_URL}/usage", status_code=403, text="Forbidden"
    )

    with patch.object(sys, "argv", ["ogm", "check", "--warn", "50"]):
        from src.cli import main_async

        with pytest.raises(SystemExit) as exc:
            await main_async()

        assert exc.value.code == 0


# ── Velocity ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_velocity_json_output(mock_auth, httpx_mock, capsys):
    """velocity --json returns valid standardized JSON with windows."""
    httpx_mock.add_response(
        url=f"{BASE_URL}/usage", status_code=200, text=_usage_html()
    )

    with patch.object(sys, "argv", ["ogm", "velocity", "--json"]):
        from src.cli import main_async

        await main_async()

    captured = capsys.readouterr()
    assert len(captured.out) > 0, f"stdout empty, stderr: {captured.err}"
    data = json.loads(captured.out)
    # Standardized JSON shape
    assert data["ok"] is True
    assert "timestamp" in data
    assert "rolling" in data
    assert "used_pct" in data["rolling"]


# ── Recent ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_recent_json_output(mock_auth, httpx_mock, capsys):
    """recent --json returns JSON with records."""
    httpx_mock.add_response(url=f"{BASE_URL}/go", status_code=200, text=_go_html(10.0))
    httpx_mock.add_response(
        url=f"{BASE_URL}/usage", status_code=200, text=_usage_html()
    )

    with patch.object(sys, "argv", ["ogm", "recent", "--json"]):
        from src.cli import main_async

        await main_async()

    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["ok"] is True
    assert "records" in data
    assert len(data["records"]) == 2
    assert data["records"][0]["inputTokens"] == 169


# ── Costs ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_costs_json_output(mock_auth, httpx_mock, capsys):
    """costs --month YYYY-MM --json calls RPC and returns JSON."""
    rpc_response = {
        "usage": [
            {"model": "deepseek-v4-flash", "cost": 12345, "tokens": 5000}
        ],
        "keys": ["model", "cost", "tokens"],
    }
    httpx_mock.add_response(
        url=f"{BASE_URL}/_server", status_code=200, json=rpc_response
    )

    with patch.object(sys, "argv", ["ogm", "costs", "--month", "2026-06", "--json"]):
        from src.cli import main_async

        await main_async()

    captured = capsys.readouterr()
    assert len(captured.out) > 0, f"stdout empty, stderr: {captured.err}"
    data = json.loads(captured.out)
    assert data["ok"] is True
    assert "costs" in data
    assert data["costs"]["usage"][0]["model"] == "deepseek-v4-flash"


# ── Edge cases ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_dashboard_no_usage_records(mock_auth, httpx_mock, capsys):
    """When /usage returns no records, JSON output still has window data."""
    httpx_mock.add_response(url=f"{BASE_URL}/go", status_code=200, text=_go_html(45.0))
    empty_html = "<html><body><script>window.$R={};$R[25]=[];</script></body></html>"
    httpx_mock.add_response(
        url=f"{BASE_URL}/usage", status_code=200, text=empty_html
    )

    with patch.object(sys, "argv", ["ogm", "--json"]):
        from src.cli import main_async

        await main_async()

    captured = capsys.readouterr()
    data = json.loads(captured.out)
    # Even without usage records, window data is present (all zeros)
    assert data["ok"] is True
    assert "rolling" in data
    assert "weekly" in data
    assert "monthly" in data
