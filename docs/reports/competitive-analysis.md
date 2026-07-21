---
type: Report
title: OpenCode Go 用量监控 — 竞品分析
timestamp: '2026-07-21T00:12:00+08:00'
description: 社区现有 OpenCode Go 用量监控工具全景对比，识别差异化空白
tags:
- opencode-go-monitor
- competitive-analysis
- opencode
---

# OpenCode Go 用量监控 — 竞品分析

## 数据源现状

**OpenCode Go 无官方用量 API。** Feature Request [#16017](https://github.com/anomalyco/opencode/issues/16017) 仍处于 Open 状态（有 PR #16513 在推进）。

### 可用的数据路径

| 路径 | 数据 | 可靠性 | 局限性 |
|------|------|--------|--------|
| Dashboard 网页抓取 | quota % + 重置倒计时 | ⭐⭐⭐⭐ | 需 cookie，页面结构可能变化 |
| 模型探针 (minimal request) | 能用/429被限流 | ⭐⭐ | 只知死活，不知百分比 |
| 本地 SQLite | 本地 token 历史 | ⭐⭐⭐ | 不知服务端剩余额度 |

**对比 CodeX**：CodeX 有 `chatgpt.com/backend-api/wham/usage` 官方 API + 丰富响应头（`x-codex-primary-used-percent`），工具生态成熟得多。OpenCode Go 全靠 Dashboard 抓取。

## 社区工具全景

| 工具 | 平台 | ⭐ | 数据源 | Go 支持方式 | 速率/ETA | Bot 集成 |
|------|------|:--:|--------|------------|:--:|:--:|
| **opencode-quota** | npm/OpenCode | 734 | Dashboard + 本地DB + 远程API | cookie 配置 | ❌ | ❌ |
| **opencode-usage** | PyPI/CLI | - | 本地 SQLite | 无（只统计本地） | ❌ | ❌ |
| **opencode-go-usage** (sixiang) | Python CLI | 0 | Dashboard SSR | cookie 配置 | ❌ | ❌ |
| **opencode-usage-left** | OpenCode TUI | - | Dashboard | cookie 配置 | ❌ | ❌ |
| **pi-usage** | Pi 终端插件 | - | Dashboard + 探针 | cookie 配置 | ❌ | ❌ |

## 差异化空白

当前所有工具的共同盲区：

1. **消耗速率** — 只知道「已用 X%」，不知「每小时烧多少」
2. **ETA 预估** — 没有「按当前速度还能撑多久」
3. **模型粒度速率** — 不同模型消耗速度差 20 倍（mimo-v2.5 vs grok-4.5），无人细分
4. **告警** — 没人在超 80%/90% 时主动通知
5. **Bot 集成** — QQ/飞书/Slack 里查用量，没人做
6. **速度监控** — 没人记录请求延迟趋势

## ogm 的定位

```
          只查额度              查额度 + 速率/告警
         ┌──────────────────────────────────────┐
  社区    │  opencode-quota (734⭐)              │
  已有    │  opencode-go-usage                   │
         │  pi-usage                            │
         │                                      │
  ───────┼──────────────────────────────────────│
  ogm    │                                      │  ogm ← 空白区
  填补   │                                      │  速率+ETA+告警+Bot
         └──────────────────────────────────────┘
```

**定位句**：唯一帮你回答「我还能用多久」的 OpenCode Go 监控工具。
