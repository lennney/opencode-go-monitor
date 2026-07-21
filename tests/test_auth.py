"""Tests for src.auth — Auth dataclass & credential resolution."""

import json
from pathlib import Path

import pytest

import src.auth
from src.auth import Auth


def test_resolve_from_env(monkeypatch):
    """Should read credentials from environment variables."""
    monkeypatch.setenv("OPENCODE_GO_WORKSPACE_ID", "ws-env-123")
    monkeypatch.setenv("OPENCODE_GO_AUTH_COOKIE", "cookie-env-abc")

    auth = Auth.resolve()

    assert auth.workspace_id == "ws-env-123"
    assert auth.cookie == "cookie-env-abc"


def test_resolve_from_config(monkeypatch, tmp_path):
    """Should read credentials from the JSON config file."""
    monkeypatch.delenv("OPENCODE_GO_WORKSPACE_ID", raising=False)
    monkeypatch.delenv("OPENCODE_GO_AUTH_COOKIE", raising=False)

    config_path = tmp_path / ".opencode-go-monitor.json"
    config_path.write_text(
        json.dumps({"workspace_id": "ws-config-456", "auth_cookie": "cookie-config-def"})
    )
    monkeypatch.setattr(src.auth, "CONFIG_PATH_DEFAULT", str(config_path))

    auth = Auth.resolve()

    assert auth.workspace_id == "ws-config-456"
    assert auth.cookie == "cookie-config-def"


def test_resolve_no_credentials(monkeypatch):
    """Should sys.exit(1) when no credentials are available."""
    monkeypatch.delenv("OPENCODE_GO_WORKSPACE_ID", raising=False)
    monkeypatch.delenv("OPENCODE_GO_AUTH_COOKIE", raising=False)
    monkeypatch.setattr(src.auth, "CONFIG_PATH_DEFAULT", str(Path("/nonexistent/config.json")))
    monkeypatch.setattr(src.auth, "LEGACY_COOKIE_FILE", str(Path("/nonexistent/.opencode-auth")))

    with pytest.raises(SystemExit) as exc_info:
        Auth.resolve()

    assert exc_info.value.code == 1


def test_save_config_creates_file(monkeypatch, tmp_path):
    """save_config should create the config file with mode 0o600."""
    config_path = tmp_path / ".opencode-go-monitor.json"
    monkeypatch.setattr(src.auth, "CONFIG_PATH_DEFAULT", str(config_path))

    Auth.save_config(workspace_id="ws-save-789", cookie="cookie-save-ghi")

    assert config_path.exists()
    mode = config_path.stat().st_mode & 0o777
    assert mode == 0o600, f"Expected 0o600, got {oct(mode)}"


def test_save_config_json_content(monkeypatch, tmp_path):
    """save_config should write valid JSON with correct fields."""
    config_path = tmp_path / ".opencode-go-monitor.json"
    monkeypatch.setattr(src.auth, "CONFIG_PATH_DEFAULT", str(config_path))

    Auth.save_config(workspace_id="ws-save-999", cookie="cookie-save-xyz")

    data = json.loads(config_path.read_text())
    assert data == {"workspace_id": "ws-save-999", "auth_cookie": "cookie-save-xyz"}
