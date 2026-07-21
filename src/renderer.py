"""opencode-go-monitor — Rich 终端渲染 + 标准化 JSON 输出。

提供三个核心渲染函数和一个 JSON 序列化函数：
- render_dashboard — 用量仪表盘 Panel（进度条、百分比、限额、倒计时）
- render_velocity — 消耗速率 Panel（速度、ETA）
- to_json — 标准化 JSON 输出（ok/timestamp/窗口详情）
- build_progress_bar / fmt_seconds — 辅助函数
"""

from datetime import datetime, timezone, timedelta
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from src.consts import LIMITS

# ── 辅助函数 ────────────────────────────────────────────────────────────


def build_progress_bar(pct: float, width: int = 20) -> tuple[str, str]:
    """构建进度条字符串和颜色风格。

    Args:
        pct:   百分比 (0-100)
        width: 进度条字符宽度（默认 20）

    Returns:
        (bar_string, color_style)
        bar_string 由 █（已用）和 ░（剩余）组成。
        color_style 根据阈值: >=90 → red, >=70 → yellow, else green
    """
    filled = round(pct / 100.0 * width)
    filled = max(0, min(filled, width))
    empty = width - filled
    bar = "█" * filled + "░" * empty

    if pct >= 90:
        style = "red"
    elif pct >= 70:
        style = "yellow"
    else:
        style = "green"

    return bar, style


def fmt_seconds(secs: int) -> str:
    """将秒数格式化为可读时间字符串。

    Args:
        secs: 剩余秒数

    Returns:
        "Xd Xh" / "Xh Xm" / "Xm" / "即将重置"
    """
    if secs <= 0:
        return "即将重置"

    days = secs // 86400
    hours = (secs % 86400) // 3600
    minutes = (secs % 3600) // 60

    if days > 0:
        return f"{days}d {hours}h"
    if hours > 0:
        return f"{hours}h {minutes}m"
    # 分钟分支：确保至少显示 1 分钟
    return f"{max(minutes, 1)}m"


# ── 仪表盘渲染 ──────────────────────────────────────────────────────────


def render_dashboard(data: dict, console: Console | None = None) -> None:
    """渲染用量仪表盘 —— 三个窗口的进度条 + 百分比 + 限额 + 剩余时间。

    Args:
        data:    {account, rolling: {used_pct, resets_in}, weekly: {...}, monthly: {...}}
        console: Rich Console 实例（可选，默认新建）
    """
    if console is None:
        console = Console()

    windows = [
        ("Rolling (5h)", "rolling", LIMITS["rolling"]),
        ("Weekly", "weekly", LIMITS["weekly"]),
        ("Monthly", "monthly", LIMITS["monthly"]),
    ]

    grid = Table.grid(padding=(0, 2))
    grid.add_column()

    for label, key, limit in windows:
        w = data.get(key, {})
        used_pct = w.get("used_pct", 0.0)
        resets_in = int(w.get("resets_in", 0))

        bar, style = build_progress_bar(used_pct)
        time_str = fmt_seconds(resets_in)

        block = Text()
        block.append(f"{label}\n", style="bold")
        block.append(f"{bar}  ", style=style)

        # 百分比数字也着色
        pct_str = f"{used_pct:.1f}%"
        if used_pct >= 90:
            pct_style = "red"
        elif used_pct >= 70:
            pct_style = "yellow"
        else:
            pct_style = "green"
        block.append(pct_str, style=pct_style)

        block.append(f"\nLimit: ${limit:.2f}  Resets: {time_str}")

        grid.add_row(block)

    # 底部更新时间
    account = data.get("account", "unknown")
    updated = data.get("_updated")
    if updated is None:
        updated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    footer = Text(f"Account: {account}  |  Updated: {updated}")

    panel = Panel(grid, title="Usage Dashboard", subtitle=footer)
    console.print(panel)


# ── 速率面板渲染 ────────────────────────────────────────────────────────


def render_velocity(data: dict, console: Console | None = None) -> None:
    """渲染消耗速率面板 —— 每个窗口的速度和 ETA。

    Args:
        data:    {velocity: {rolling: {dollar_per_hour, eta_hours}, ...}, ...}
        console: Rich Console 实例（可选，默认新建）
    """
    if console is None:
        console = Console()

    windows = ["rolling", "weekly", "monthly"]
    labels = ["Rolling (5h)", "Weekly", "Monthly"]

    grid = Table.grid(padding=(0, 2))
    grid.add_column()

    velocity_data = data.get("velocity", {})

    for label, key in zip(labels, windows):
        v = velocity_data.get(key, {})
        dollar_per_hour = v.get("dollar_per_hour")
        eta_hours = v.get("eta_hours")

        block = Text()
        block.append(f"{label}\n", style="bold")

        if dollar_per_hour is not None:
            block.append(f"Speed: ${dollar_per_hour:.2f}/h")
        else:
            block.append("Speed: --", style="dim")

        block.append("\n")

        if eta_hours is not None:
            if eta_hours < 0:
                block.append("ETA: Over limit!", style="red")
            else:
                block.append(f"ETA: {eta_hours:.1f}h")
        else:
            block.append("ETA: Unknown", style="dim")

        grid.add_row(block)

    panel = Panel(grid, title="Velocity")
    console.print(panel)


# ── 标准化 JSON 输出 ────────────────────────────────────────────────────


def to_json(data: dict, _now: datetime | None = None) -> dict[str, Any]:
    """将内部数据结构标准化为 JSON 友好的字典。

    成功格式:
        {ok: true, timestamp, account, rolling: {used_pct, resets_in, resets_at}, ...}
    错误格式:
        {ok: false, timestamp, errors: [...]}

    Args:
        data: 内部数据字典
        _now: 用于测试的时间戳注入（可选）

    Returns:
        标准化后的字典（可直接 json.dumps）
    """
    if _now is None:
        _now = datetime.now(timezone.utc)
    timestamp = _now.isoformat()

    # ---- 错误分支 ----
    if "_error" in data or "_errors" in data:
        if "_errors" in data:
            errors = data["_errors"]
        else:
            errors = [str(data["_error"])]
        return {"ok": False, "timestamp": timestamp, "errors": errors}

    # ---- 成功分支 ----
    result: dict[str, Any] = {
        "ok": True,
        "timestamp": timestamp,
        "account": data.get("account", ""),
    }

    for key in ("rolling", "weekly", "monthly"):
        w = data.get(key, {})
        resets_in = w.get("resets_in", 0)
        resets_at = (_now + timedelta(seconds=resets_in)).isoformat()
        result[key] = {
            "used_pct": w.get("used_pct", 0.0),
            "resets_in": resets_in,
            "resets_at": resets_at,
        }

    return result
