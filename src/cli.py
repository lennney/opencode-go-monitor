"""opencode-go-monitor — CLI 入口模块

argparse 子命令路由，支持：
  - 默认: 用量仪表盘
  - save: 保存认证
  - velocity: 消耗速率面板
  - check: 阈值告警
  - recent: 最近请求明细
  - costs: 月度费用聚合

用法:
  uv run ogm                    # 仪表盘
  uv run ogm --json             # JSON 输出
  uv run ogm save <ws> <cookie>
  uv run ogm velocity [--json]
  uv run ogm check --warn 80
  uv run ogm recent [--json]
  uv run ogm costs [--month YYYY-MM] [--json]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from typing import Any

from src.auth import Auth
from src.calculator import Calculator
from src.consts import CONFIG_PATH_DEFAULT, LIMITS
from src.fetcher import Fetcher
from src.history import History

# ── 可选依赖（并行开发中，按需 import） ─────────────────────────────

# extract_email / extract_quota_from_go_page 一定存在
from src.parser import extract_email, extract_quota_from_go_page

# enrich_records 可能尚未实现（并行开发中）
try:
    from src.parser import enrich_records
except ImportError:
    def enrich_records(  # type: ignore[no-redef]
        records: list[dict], email: str, windows: dict
    ) -> list[dict]:
        return records

# renderer 模块 — 提供 render_dashboard / render_velocity / to_json
from src.renderer import render_dashboard, render_velocity, to_json as renderer_to_json


# ── 参数解析 ─────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    """构建 CLI 参数解析器。"""
    parser = argparse.ArgumentParser(
        prog="ogm",
        description="OpenCode Go 套餐用量监控 CLI — 消耗速度、ETA 预估、阈值告警",
    )

    # 全局 --json：对默认命令（仪表盘）生效
    parser.add_argument("--json", action="store_true", help="JSON 输出（默认仪表盘）")

    sub = parser.add_subparsers(dest="command", title="子命令")

    # save <workspace_id> <auth_cookie>
    p_save = sub.add_parser("save", help="保存认证信息到配置文件")
    p_save.add_argument("workspace_id", help="Workspace ID")
    p_save.add_argument("auth_cookie", help="Auth cookie")

    # velocity [--json]
    p_vel = sub.add_parser("velocity", help="消耗速率面板")
    p_vel.add_argument("--json", action="store_true", help="JSON 输出")

    # check --warn N
    p_check = sub.add_parser("check", help="阈值检查（用于 cron 告警）")
    p_check.add_argument(
        "--warn",
        type=float,
        default=80.0,
        help="告警阈值百分比 (默认 80)",
    )

    # recent [--json]
    p_recent = sub.add_parser("recent", help="最近请求明细")
    p_recent.add_argument("--json", action="store_true", help="JSON 输出")

    # costs [--month YYYY-MM] [--json]
    p_costs = sub.add_parser("costs", help="月度费用聚合")
    p_costs.add_argument("--month", help="月份 YYYY-MM（默认当前月）")
    p_costs.add_argument("--json", action="store_true", help="JSON 输出")

    return parser


# ── JSON 输出辅助 ───────────────────────────────────────────────────


def _print_json(data: dict[str, Any]) -> None:
    """将标准化 dict 输出为 JSON。"""
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _build_dashboard_data(
    email: str,
    quota: dict | None,
    windows: dict[str, dict[str, float]],
    now: datetime,
) -> dict[str, Any]:
    """构建 render_dashboard / to_json 所需的数据字典。"""
    data: dict[str, Any] = {
        "account": email or "unknown",
        "_updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    for key in ("rolling", "weekly", "monthly"):
        w = windows.get(key, {"used_pct": 0.0, "resets_in": 0})
        data[key] = {
            "used_pct": w["used_pct"],
            "resets_in": int(w["resets_in"]),
        }
    return data


def _build_velocity_data(
    windows: dict[str, dict[str, float]],
    velocity: dict[str, float],
    eta: float | None,
    now: datetime,
) -> dict[str, Any]:
    """构建 render_velocity 所需的数据字典。"""
    velocity_by_window: dict[str, dict[str, float]] = {}
    for key in ("rolling", "weekly", "monthly"):
        entry: dict[str, float] = {}
        if velocity:
            entry["dollar_per_hour"] = velocity.get("dollar_per_hour", 0.0)
        if key == "rolling" and eta is not None:
            entry["eta_hours"] = eta
        velocity_by_window[key] = entry

    data: dict[str, Any] = {
        "velocity": velocity_by_window,
        "_updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    # Also include windows for JSON output
    for key in ("rolling", "weekly", "monthly"):
        w = windows.get(key, {"used_pct": 0.0, "resets_in": 0})
        data[key] = {
            "used_pct": w["used_pct"],
            "resets_in": int(w["resets_in"]),
        }
    return data


# ── 异步子命令实现 ───────────────────────────────────────────────────


async def cmd_dashboard(auth: Auth, *, json_output: bool = False) -> None:
    """用量仪表盘（默认命令）"""
    fetcher = Fetcher(auth)
    try:
        go_html_task = fetcher.fetch_page("/go")
        records_task = fetcher.fetch_usage_records()
        go_html, usage_records = await asyncio.gather(go_html_task, records_task)

        now = datetime.now(timezone.utc)
        email = extract_email(go_html) if go_html else ""
        quota = extract_quota_from_go_page(go_html) if go_html else None

        if usage_records:
            windows = Calculator.calc_windows(usage_records, now)
        else:
            windows = Calculator.calc_windows([], now)

        data = _build_dashboard_data(email, quota, windows, now)

        if json_output:
            result = renderer_to_json(data, _now=now)
            _print_json(result)
        else:
            render_dashboard(data)
    finally:
        await fetcher.close()


async def cmd_save(workspace_id: str, auth_cookie: str) -> None:
    """保存认证信息"""
    Auth.save_config(workspace_id, auth_cookie)
    print(f"认证信息已保存至 {CONFIG_PATH_DEFAULT}")


async def cmd_velocity(auth: Auth, *, json_output: bool = False) -> None:
    """速率面板"""
    fetcher = Fetcher(auth)
    try:
        usage_records = await fetcher.fetch_usage_records()
        now = datetime.now(timezone.utc)

        if not usage_records:
            msg = "无法获取用量记录。"
            if json_output:
                _print_json({"ok": False, "timestamp": now.isoformat(), "errors": [msg]})
            else:
                print(msg)
            return

        windows = Calculator.calc_windows(usage_records, now)

        # 从历史读取快照计算速率
        history = History()
        snapshots = history.recent(20)
        snapshots.append(
            {
                "timestamp": now.isoformat(),
                "rolling": windows["rolling"],
            }
        )
        velocity = Calculator.calc_velocity(snapshots)

        # ETA 基于 rolling 窗口
        eta = None
        if velocity:
            eta = Calculator.calc_eta(
                windows["rolling"]["used_pct"],
                LIMITS["rolling"],
                velocity["dollar_per_hour"],
            )

        data = _build_velocity_data(windows, velocity, eta, now)

        if json_output:
            result = renderer_to_json(data, _now=now)
            _print_json(result)
        else:
            render_velocity(data)
    finally:
        await fetcher.close()


async def cmd_check(auth: Auth, warn_threshold: float) -> None:
    """阈值检查 — 用于 cron 告警"""
    fetcher = Fetcher(auth)
    try:
        usage_records = await fetcher.fetch_usage_records()
        now = datetime.now(timezone.utc)

        if not usage_records:
            print("无法获取用量记录，跳过检查。")
            sys.exit(0)

        windows = Calculator.calc_windows(usage_records, now)
        used_pct = windows["rolling"]["used_pct"]

        print(f"Rolling used: {used_pct:.1f}% (threshold: {warn_threshold:.0f}%)")
        if used_pct >= warn_threshold:
            print(f"⚠️  警告: 用量 ({used_pct:.1f}%) 超过阈值 ({warn_threshold:.0f}%)")
            sys.exit(1)

        sys.exit(0)
    finally:
        await fetcher.close()


async def cmd_recent(auth: Auth, *, json_output: bool = False) -> None:
    """最近请求明细"""
    fetcher = Fetcher(auth)
    try:
        usage_records = await fetcher.fetch_usage_records()
        if not usage_records:
            msg = "无法获取最近请求。"
            if json_output:
                now = datetime.now(timezone.utc)
                _print_json({"ok": False, "timestamp": now.isoformat(), "errors": [msg]})
            else:
                print(msg)
            return

        now = datetime.now(timezone.utc)
        go_html = await fetcher.fetch_page("/go")
        email = extract_email(go_html) if go_html else ""
        enriched = enrich_records(usage_records, email, {})

        if json_output:
            _print_json({"ok": True, "email": email, "records": enriched})
        else:
            print(f"Email: {email}")
            print(f"Recent requests: {len(enriched)}")
            for r in enriched:
                model = r.get("model", "?")
                cost_dollars = r.get("cost", 0) / 100_000_000
                ts = r.get("timeCreated", "?")
                print(f"  [{ts}] {model}  ${cost_dollars:.4f}")
    finally:
        await fetcher.close()


async def cmd_costs(
    auth: Auth,
    month: str | None,
    *,
    json_output: bool = False,
) -> None:
    """月度费用聚合"""
    fetcher = Fetcher(auth)
    try:
        if month:
            parts = month.split("-")
            year, m = int(parts[0]), int(parts[1])
        else:
            now = datetime.now(timezone.utc)
            year, m = now.year, now.month

        data = await fetcher.fetch_costs_rpc(year, m)
        if data is None:
            msg = f"无法获取 {year}-{m:02d} 的费用数据。"
            if json_output:
                now = datetime.now(timezone.utc)
                _print_json({"ok": False, "timestamp": now.isoformat(), "errors": [msg]})
            else:
                print(msg)
            return

        if json_output:
            _print_json({"ok": True, "costs": data})
        else:
            print(f"Costs for {year}-{m:02d}:")
            for entry in data.get("usage", []):
                print(f"  {entry}")
    finally:
        await fetcher.close()


# ── 入口 ────────────────────────────────────────────────────────────


async def main_async() -> None:
    """异步入口，解析参数并执行对应子命令。"""
    parser = build_parser()
    args = parser.parse_args()

    if args.command is None:
        # 默认命令：用量仪表盘
        auth = Auth.resolve()
        await cmd_dashboard(auth, json_output=args.json)

    elif args.command == "save":
        await cmd_save(args.workspace_id, args.auth_cookie)

    elif args.command == "velocity":
        auth = Auth.resolve()
        json_output = getattr(args, "json", False)
        await cmd_velocity(auth, json_output=json_output)

    elif args.command == "check":
        auth = Auth.resolve()
        await cmd_check(auth, args.warn)

    elif args.command == "recent":
        auth = Auth.resolve()
        json_output = getattr(args, "json", False)
        await cmd_recent(auth, json_output=json_output)

    elif args.command == "costs":
        auth = Auth.resolve()
        json_output = getattr(args, "json", False)
        await cmd_costs(auth, args.month, json_output=json_output)


def main() -> None:
    """同步入口 (console_scripts 指向此函数)。"""
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
