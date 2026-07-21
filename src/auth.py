"""opencode-go-monitor — 认证管理"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from src.consts import CONFIG_PATH_DEFAULT, LEGACY_COOKIE_FILE


@dataclass
class Auth:
    workspace_id: str
    cookie: str

    @classmethod
    def resolve(cls) -> Auth:
        """从环境变量或配置文件解析认证信息。

        优先级:
        1. 环境变量 OPENCODE_GO_WORKSPACE_ID / OPENCODE_GO_AUTH_COOKIE
        2. ~/.opencode-go-monitor.json (键: workspace_id, auth_cookie)
        3. 兼容路径 ~/opencode-usage/.opencode-auth (纯文本 cookie)
        """
        ws = os.environ.get("OPENCODE_GO_WORKSPACE_ID")
        cookie = os.environ.get("OPENCODE_GO_AUTH_COOKIE")
        if ws and cookie:
            return cls(workspace_id=ws, cookie=cookie)

        config_path = Path(CONFIG_PATH_DEFAULT).expanduser()
        if config_path.exists():
            data = json.loads(config_path.read_text())
            return cls(
                workspace_id=data["workspace_id"],
                cookie=data["auth_cookie"],
            )

        legacy_path = Path(LEGACY_COOKIE_FILE).expanduser()
        if legacy_path.exists():
            cookie = legacy_path.read_text().strip()
            if cookie:
                return cls(workspace_id="", cookie=cookie)

        sys.exit(1)

    @classmethod
    def save_config(cls, workspace_id: str, cookie: str) -> None:
        """保存认证信息到 ~/.opencode-go-monitor.json，chmod 600。"""
        config_path = Path(CONFIG_PATH_DEFAULT).expanduser()
        config_path.write_text(
            json.dumps(
                {"workspace_id": workspace_id, "auth_cookie": cookie},
                indent=2,
            )
        )
        config_path.chmod(0o600)
