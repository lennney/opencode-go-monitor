---
type: Readme
title: opencode-go-monitor — OpenCode Go 用量监控 CLI
timestamp: '2026-07-21T00:12:00+08:00'
description: 不只是查额度 — 消耗速度、预估耗尽、阈值告警一站式 CLI
tags:
- opencode-go-monitor
- readme
- cli
- opencode
---

# opencode-go-monitor

OpenCode Go 套餐用量监控 CLI — 不只是查额度，还告诉你消耗速度、预估耗尽时间、超限告警。

## 安装

```bash
git clone https://github.com/lennney/opencode-go-monitor.git
cd opencode-go-monitor
```

依赖 Python 3.11+、httpx、rich、pytest。通过 uv 运行：

```bash
uv run ogm
```

## 配置

```bash
export OPENCODE_GO_WORKSPACE_ID='wrk_xxxxx'
export OPENCODE_GO_AUTH_COOKIE='Fe26.2***'
```

获取 cookie：浏览器 F12 → Application → Cookies → opencode.ai → `auth`

## 用法

### 用量仪表盘

```bash
uv run ogm                    # Rich 终端输出
uv run ogm --json             # JSON（脚本/cron 用）
```

### 速率面板（差异化功能）

```bash
uv run ogm velocity           # 消耗速度 + ETA 预估
uv run ogm velocity --json    # JSON
```

### 阈值告警（差异化功能）

```bash
uv run ogm check --warn 80    # rolling > 80% → exit 1
uv run ogm check --warn 90    # 用于 cron 告警
```

### 月度费用

```bash
uv run ogm costs                    # 本月
uv run ogm costs --month 2026-06    # 指定月份
uv run ogm costs --json
```

### Cron 集成

```bash
# 定时检查，超 90% 告警
0 * * * * cd ~/opencode-go-monitor && uv run ogm check --warn 90 || <告警通知>
```

## JSON 输出示例

```json
{
  "ok": true,
  "timestamp": "2026-07-21T00:00:00+08:00",
  "account": "user@example.com",
  "rolling": {"used_pct": 45.2, "resets_in": 7200, "resets_at": "..."},
  "weekly":  {"used_pct": 30.1, "resets_in": 259200, "resets_at": "..."},
  "monthly": {"used_pct": 63.0, "resets_in": 1342800, "resets_at": "..."},
  "velocity": {
    "rolling":  {"dollar_per_hour": 0.85, "eta_hours": 3.2},
    "weekly":   {"dollar_per_hour": 1.2,  "eta_days": 4.1},
    "monthly":  {"dollar_per_hour": 0.9,  "eta_days": 18}
  }
}
```

## 原理

1. auth cookie 抓取 `opencode.ai/workspace/{id}/usage`
2. 从 SolidJS SSR 脚本提取用量明细（inputTokens/outputTokens/cost/timeCreated）
3. 按时间窗口聚合 cost 计算百分比
4. 历史快照对比 → 消耗速率 → ETA 预估

## Acknowledgements

本项目灵感来源于 [sixiang-world/opencode-go-usage](https://github.com/sixiang-world/opencode-go-usage)，感谢原作者发现并文档化了 OpenCode Go 的 SSR 数据提取方法。

本项目的代码为全新实现，与原始项目无版权关联。

## License

MIT
