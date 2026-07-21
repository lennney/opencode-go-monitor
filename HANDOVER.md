---
type: HandoverDoc
title: opencode-go-monitor — 交接文档（暂停点）
timestamp: '2026-07-21T01:00:00+08:00'
description: V1 完成存档，122 tests，等待 cookie 实测 + V2 后续
tags:
- opencode-go-monitor
- handoverdoc
---

# HANDOVER

## 改了什么
- V1 完整交付：8 模块，122 tests，6 子命令
- 全新实现（非 fork），版权独立
- 差异功能：消耗速率、ETA 预估、阈值告警

## 测了什么
- 122/122 pytest，0.78s 全通过
- 无真实 cookie 测试（暂停点）

## 什么没用
- Fork 路线 — 原项目无 LICENSE
- cookie 实测 — 服务器无浏览器

## 关键发现
- OpenCode Go 无官方用量 API (#16017)
- 所有工具都靠 Dashboard 抓取
- 差异化空白：速率 + ETA + 告警（已实现）

## 待决事项
- 拿 cookie 实测（需在 Mac 浏览器获取 workspace_id + auth cookie）
- V2: QQ Bot 集成、延迟监控、多 workspace
- 推到 GitHub

## 下一步命令
```bash
# 配 cookie 后跑
export OPENCODE_GO_WORKSPACE_ID='wrk_xxxxx'
export OPENCODE_GO_AUTH_COOKIE='Fe26.2***'
cd ~/opencode-go-monitor && uv run ogm

# 所有测试
uv run pytest tests/ -v
```
