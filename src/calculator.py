"""opencode-go-monitor — 窗口计算 + 消耗速率 + ETA 预估。

Calculator 类提供三个核心功能：
1. calc_windows — 从用量记录算出 rolling (5h) / weekly / monthly 窗口的已用比例和重置倒计时
2. calc_velocity — 从历史快照计算消耗速率 ($/hour)
3. calc_eta — 根据当前用量和速率预估多久耗尽
"""

from datetime import datetime, timezone, timedelta
from calendar import monthrange
from typing import Any

from src.consts import LIMITS, COST_DIVISOR


class Calculator:
    """用量计算引擎 — 纯计算，无网络依赖。"""

    # ------------------------------------------------------------------
    # 内部辅助
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_ts(ts_str: str) -> datetime:
        """解析 ISO 8601 时间戳为 timezone-aware datetime。"""
        if ts_str.endswith("Z"):
            ts_str = ts_str[:-1] + "+00:00"
        return datetime.fromisoformat(ts_str)

    @staticmethod
    def _week_start_utc(dt: datetime) -> float:
        """返回当前 UTC 周一的 00:00:00 时间戳。"""
        days_since_monday = dt.weekday()  # Monday=0
        monday = dt - timedelta(days=days_since_monday)
        monday = monday.replace(hour=0, minute=0, second=0, microsecond=0)
        return monday.timestamp()

    @staticmethod
    def _subscription_month_bounds(
        now: datetime, earliest_ts: float
    ) -> tuple[float, float]:
        """计算订阅月起止时间戳，以 earliest_ts 的 day+hour+min+sec 为锚点。

        返回 (start_timestamp, end_timestamp)，其中 end 为下一个订阅月起点。
        """
        earliest = datetime.fromtimestamp(earliest_ts, tz=timezone.utc)
        anchor = (earliest.day, earliest.hour, earliest.minute, earliest.second)

        # 尝试将当前月作为起始月
        year, month = now.year, now.month
        _, last_day = monthrange(year, month)
        day = min(anchor[0], last_day)
        start = datetime(year, month, day, *anchor[1:], tzinfo=timezone.utc)

        if start > now:
            # 回退到上个月
            if month == 1:
                year -= 1
                month = 12
            else:
                month -= 1
            _, last_day = monthrange(year, month)
            day = min(anchor[0], last_day)
            start = datetime(year, month, day, *anchor[1:], tzinfo=timezone.utc)

        # end = 下个月的锚点日期
        end_year = start.year
        end_month = start.month + 1
        if end_month > 12:
            end_month = 1
            end_year += 1
        _, last_day = monthrange(end_year, end_month)
        end_day = min(anchor[0], last_day)
        end = datetime(
            end_year, end_month, end_day, *anchor[1:], tzinfo=timezone.utc
        )

        return (start.timestamp(), end.timestamp())

    # ------------------------------------------------------------------
    # 公共 API
    # ------------------------------------------------------------------

    @staticmethod
    def calc_windows(
        records: list[dict[str, Any]], now: datetime
    ) -> dict[str, dict[str, float]]:
        """从用量记录算出三个窗口的已用比例和重置倒计时。

        records: [{cost: int, timeCreated: str (ISO 8601)}, ...]
                cost 单位: 1/100,000,000 美元
        now:     当前时间（timezone-aware）

        返回:
            {
                "rolling": {"used_pct": float, "resets_in": int},
                "weekly":  {"used_pct": float, "resets_in": int},
                "monthly": {"used_pct": float, "resets_in": int},
            }
            used_pct 范围 0-100，resets_in 单位秒。
        """
        # ---- 解析记录 ----
        parsed: list[tuple[float, datetime]] = []
        for r in records:
            dollars = r["cost"] / COST_DIVISOR
            ts = Calculator._parse_ts(r["timeCreated"])
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            parsed.append((dollars, ts))

        # ---- Rolling 窗口（5 小时滑动） ----
        rolling_cutoff = now - timedelta(hours=5)
        rolling_recs = [
            (c, ts) for c, ts in parsed if rolling_cutoff <= ts <= now
        ]
        rolling_sum = sum(c for c, _ in rolling_recs)
        rolling_pct = min(rolling_sum / LIMITS["rolling"] * 100, 100)

        if rolling_recs:
            oldest_ts = min(ts for _, ts in rolling_recs)
            rolling_resets = (
                oldest_ts + timedelta(hours=5) - now
            ).total_seconds()
            rolling_resets = max(0, rolling_resets)
        else:
            rolling_resets = 0

        # ---- Weekly 窗口（UTC 周一 00:00 → now） ----
        wk_start_ts = Calculator._week_start_utc(now)
        wk_start_dt = datetime.fromtimestamp(wk_start_ts, tz=timezone.utc)
        weekly_recs = [
            (c, ts) for c, ts in parsed if wk_start_dt <= ts <= now
        ]
        weekly_sum = sum(c for c, _ in weekly_recs)
        weekly_pct = min(weekly_sum / LIMITS["weekly"] * 100, 100)

        next_monday_ts = Calculator._week_start_utc(
            now + timedelta(days=7)
        )
        weekly_resets = max(0, next_monday_ts - now.timestamp())

        # ---- Monthly 窗口（订阅月） ----
        if parsed:
            earliest_ts = min(ts.timestamp() for _, ts in parsed)
            month_start_ts, month_end_ts = (
                Calculator._subscription_month_bounds(now, earliest_ts)
            )
        else:
            # 无记录 → 按自然月回退
            month_start_ts = datetime(
                now.year, now.month, 1, 0, 0, 0, tzinfo=timezone.utc
            ).timestamp()
            # 下个月 1 号 00:00
            if now.month == 12:
                month_end_ts = datetime(
                    now.year + 1, 1, 1, 0, 0, 0, tzinfo=timezone.utc
                ).timestamp()
            else:
                month_end_ts = datetime(
                    now.year, now.month + 1, 1, 0, 0, 0, tzinfo=timezone.utc
                ).timestamp()

        month_start_dt = datetime.fromtimestamp(
            month_start_ts, tz=timezone.utc
        )
        monthly_recs = [
            (c, ts) for c, ts in parsed if month_start_dt <= ts <= now
        ]
        monthly_sum = sum(c for c, _ in monthly_recs)
        monthly_pct = min(monthly_sum / LIMITS["monthly"] * 100, 100)
        monthly_resets = max(0, month_end_ts - now.timestamp())

        return {
            "rolling": {
                "used_pct": rolling_pct,
                "resets_in": int(rolling_resets),
            },
            "weekly": {
                "used_pct": weekly_pct,
                "resets_in": int(weekly_resets),
            },
            "monthly": {
                "used_pct": monthly_pct,
                "resets_in": int(monthly_resets),
            },
        }

    @staticmethod
    def calc_velocity(
        snapshots: list[dict[str, Any]]
    ) -> dict[str, float]:
        """从历史快照计算消耗速率。

        snapshots: [{timestamp: str, rolling: {used_pct: float, ...}}, ...]

        用最近 2 个时间差 ≥ 5 分钟的快照计算速率（$/hour）。
        不足 2 个有效快照时返回空 dict。
        """
        if len(snapshots) < 2:
            return {}

        parsed: list[tuple[datetime, float]] = []
        for s in snapshots:
            ts = Calculator._parse_ts(s["timestamp"])
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            parsed.append((ts, s["rolling"]["used_pct"]))

        # 按时间降序（最新的在前）
        parsed.sort(key=lambda x: x[0], reverse=True)

        for i in range(len(parsed) - 1):
            later_ts, later_pct = parsed[i]
            earlier_ts, earlier_pct = parsed[i + 1]
            delta_seconds = (later_ts - earlier_ts).total_seconds()
            if delta_seconds >= 300:  # ≥ 5 分钟
                delta_pct = later_pct - earlier_pct
                delta_hours = delta_seconds / 3600
                dollars = (delta_pct / 100) * LIMITS["rolling"]
                rate = dollars / delta_hours
                return {"dollar_per_hour": rate}

        return {}

    @staticmethod
    def calc_eta(
        used_pct: float, limit: float, dollar_per_hour: float
    ) -> float | None:
        """返回预计耗尽的小时数。

        Args:
            used_pct:        已用比例 (0-100)
            limit:           窗口限额（美元）
            dollar_per_hour: 消耗速率（美元/小时）

        Returns:
            预计小时数。负值 = 已超限，None = 无法预估（速率=0）。
        """
        if dollar_per_hour == 0:
            return None
        remaining_pct = 100 - used_pct
        hours = (remaining_pct / 100 * limit) / dollar_per_hour
        return hours
