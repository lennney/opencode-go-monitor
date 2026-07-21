---
type: PRD
title: opencode-go-monitor — 产品需求文档
timestamp: '2026-07-21T00:12:00+08:00'
description: OpenCode Go 套餐用量监控 CLI 的完整产品定义
tags:
- opencode-go-monitor
- prd
- product
---

# opencode-go-monitor — PRD

## 1. 产品概述

### 一句话描述
OpenCode Go 套餐用量监控 CLI — 不仅查额度，还告诉你消耗速度、预估耗尽时间、超阈值告警。

### 目标用户
- OpenCode Go 订阅用户（$10/月，首月 $5）
- 用 AI 编码工具重度编程的开发者
- 需要知道「还能写多久」的人

### 用户痛点
1. Dashboard 用量藏在网页里，每次查要开浏览器
2. 不知道「按当前消耗速度，5 小时/周/月额度多久用完」
3. 没有告警，用超了才发现被限流
4. 不知道哪个模型在烧钱最快

## 2. 功能定义

### V1 (MVP)

| # | 功能 | 优先级 | 说明 |
|---|------|--------|------|
| F1 | 用量查询 | P0 | rolling(5h)/weekly/monthly 百分比 + 重置倒计时 |
| F2 | JSON 输出 | P0 | 标准 JSON 格式，供脚本/cron 消费 |
| F3 | 消耗速率 | P1 | 从历史快照计算 $/hour、tokens/hour |
| F4 | ETA 预估 | P1 | 基于当前速率，预估多久耗尽 |
| F5 | 阈值告警 | P1 | `ogm check --warn 80`，超阈值 exit 1 |
| F6 | 月度费用 | P2 | `ogm costs [--month YYYY-MM]` |
| F7 | 最近请求 | P2 | `ogm recent`，最近 50 条 API 调用明细 |
| F8 | 模型占比 | P2 | 各模型消耗比例（在速率面板中） |

### V2 (未来)

| # | 功能 | 说明 |
|---|------|------|
| F9 | Bot 输出格式 | Markdown 格式适配 QQ/飞书/Telegram |
| F10 | 延迟监控 | 记录请求响应时间，画趋势 |
| F11 | 多 workspace | 同时监控多个 workspace |
| F12 | Web Dashboard | 浏览器端图表看板 |

## 3. 非功能需求

| 维度 | 要求 |
|------|------|
| 语言 | Python 3.11+ |
| 依赖 | 最多 3 个运行时依赖（httpx, rich, pytest-dev） |
| 运行方式 | `uv run ogm`，无需 pip install |
| 配置安全 | cookie/config 文件 `chmod 600` |
| 测试 | TDD，pytest，覆盖率 ≥ 80% |
| 输出 | 人类友好的 Rich 终端 + 机器友好的 JSON |
| 错误处理 | cookie 过期提示、网络超时 fallback、SSR 解析失败降级 |

## 4. 数据模型

### 认证配置
```json
{
  "workspace_id": "wrk_xxxxx",
  "auth_cookie": "Fe26.2***"
}
```

### 用量快照（JSONL 历史）
```json
{
  "timestamp": "2026-07-21T00:00:00+08:00",
  "account": "user@example.com",
  "rolling": {"used_pct": 45.2, "resets_in": 7200},
  "weekly":  {"used_pct": 30.1, "resets_in": 259200},
  "monthly": {"used_pct": 63.0, "resets_in": 1342800}
}
```

### 速率输出（新增）
```json
{
  "velocity": {
    "rolling":  {"dollar_per_hour": 0.85, "eta_hours": 3.2},
    "weekly":   {"dollar_per_hour": 1.2,  "eta_days": 4.1},
    "monthly":  {"dollar_per_hour": 0.9,  "eta_days": 18}
  }
}
```

## 5. 成功指标

| 指标 | 目标 |
|------|------|
| 首次可用 | ≤ 1 个命令配好 cookie 就能跑 |
| 速率精度 | 与 Dashboard 数据误差 ≤ 5% |
| JSON 输出合规 | 所有子命令支持 `--json` |
| 测试覆盖 | pytest ≥ 80% |
| 单文件大小 | 主入口 ≤ 500 行（clii + 子模块各 100-200 行） |

## 6. 风险 & 缓解

| 风险 | 影响 | 缓解 |
|------|------|------|
| auth cookie 过期 | 功能全挂 | 过期时明确提示 + 获取指引 |
| OpenCode 改页面结构 | SSR 解析失效 | 多端点 fallback（/go → /usage → RPC） |
| /usage 仅 50 条记录 | 月度窗口不准 | RPC fallback 拿全量月度数据 |
| OpenCode 推出官方 API | 差异化消失 | 速率/告警/Bot 这些是 API 也不会给的 |
