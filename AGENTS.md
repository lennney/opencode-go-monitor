---
type: AgentInstruction
title: opencode-go-monitor — OpenCode Go 用量监控 CLI
timestamp: '2026-07-21T00:12:00+08:00'
description: 从 Dashboard 抓取用量数据，提供消耗速率、ETA 预估、阈值告警、Bot 集成。灵感源自 sixiang-world/opencode-go-usage。
tags:
- opencode-go-monitor
- agentinstruction
- cli
- monitoring
---

# opencode-go-monitor

一句话：OpenCode Go 套餐用量监控 CLI — 不只是查额度，还告诉你消耗速度、预估耗尽时间、超限告警。

## 常用命令

```bash
uv run ogm                         # 用量仪表盘
uv run ogm --json                  # JSON 输出（脚本/ cron 用）
uv run ogm velocity                # 速率面板
uv run ogm check --warn 80         # 阈值检查（超 80% → exit 1）
uv run ogm costs [--month YYYY-MM] # 月度费用聚合
uv run ogm recent [--json]         # 最近请求明细
```

## 技术栈

Python 3.11+ / httpx / rich / pytest / uv

## 数据源

| 端点 | 数据 | 认证 |
|------|------|------|
| `opencode.ai/workspace/{id}/go` | 服务端 quota 百分比（如果可用） | auth cookie |
| `opencode.ai/workspace/{id}/usage` | SSR 用量记录（50 条明细） | auth cookie |
| `opencode.ai/_server` | RPC 月度费用聚合 | auth cookie + X-Server-Id |

## 项目结构

```
src/
├── __init__.py
├── auth.py          # 认证管理（env → config → legacy）
├── fetcher.py       # HTTP 抓取 (/go, /usage, _server)
├── parser.py        # SolidJS SSR 解析（$R[N]= 提取）
├── calculator.py    # 窗口计算 + 速率/ETA
├── renderer.py      # Rich 终端 + JSON 输出
├── history.py       # JSONL 持久化
└── cli.py           # CLI 入口
```

## 差异化功能

| 功能 | sixiang-world | ogm |
|------|:--:|:--:|
| 用量百分比 | ✅ | ✅ |
| 消耗速率 ($/h, tokens/h) | ❌ | ✅ |
| ETA 预估（多久耗尽） | ❌ | ✅ |
| 阈值告警 | ❌ | ✅ |
| Bot 输出格式 | ❌ | ✅ |
| JSON 输出 | ✅ | ✅ |

## Acknowledgements

本项目灵感来源于 [sixiang-world/opencode-go-usage](https://github.com/sixiang-world/opencode-go-usage)，
感谢原作者发现并文档化了 OpenCode Go 的 SSR 数据提取方法。

## 约束

1. 认证配置必须 `chmod 600`
2. workspace_id 和 cookie 不可提交到 git
3. 不引入外部依赖（httpx + rich + pytest 三依赖）
4. SSR 解析和认证逻辑全新实现（非 fork，无版权风险）

## 边界

- ✅ Always: pytest pass、JSON 输出合法、cookie 不过期
- ⚠️ Ask: 改 SSR 解析逻辑、换数据源端点
- 🚫 Never: 硬编码 cookie/workspace_id、提交 `.opencode-go-monitor.json`

## 陷阱

- `/go` 页面 SSR 可能返回 null（服务端改了前端展示方式）→ fallback 到 `/usage` 记录自行计算
- `/usage` 仅返回最近 50 条 → 月度窗口可能不准确，需用 RPC fallback
- auth cookie 约 1 年有效期 → 过期后需手动更新
