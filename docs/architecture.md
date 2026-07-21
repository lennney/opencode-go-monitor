---
type: Architecture
title: opencode-go-monitor — 架构设计
timestamp: '2026-07-21T00:12:00+08:00'
description: 模块化 CLI 架构，分层解耦：认证→抓取→解析→计算→输出
tags:
- opencode-go-monitor
- architecture
- design
---

# opencode-go-monitor — 架构设计

## 核心原则

1. **模块化但不过度抽象** — 每层 100-200 行，类不超 3 个方法
2. **三依赖零框架** — httpx + rich + pytest，不用 requests/click/typer
3. **协议驱动** — 所有 I/O 通过打字接口，可 mock 测试

## 分层架构

```
┌─────────────────────────────────────┐
│  cli.py          CLI 入口           │  ← argparse, 子命令路由
├─────────────────────────────────────┤
│  renderer.py     输出层             │  ← Rich 终端面板 + JSON 序列化
├─────────────────────────────────────┤
│  calculator.py   计算层             │  ← 窗口聚合 + 速率 + ETA
│  history.py      持久层             │  ← JSONL 读写 + 快照对比
├─────────────────────────────────────┤
│  parser.py       解析层             │  ← SolidJS SSR → Python dict
│  fetcher.py      抓取层             │  ← httpx 异步 HTTP
├─────────────────────────────────────┤
│  auth.py         认证层             │  ← env → config → legacy fallback
│  consts.py       常量层             │  ← LIMITS, BASE_URL, HEADERS
└─────────────────────────────────────┘
```

## 模块详解

### 1. `consts.py`
```python
LIMITS = {"rolling": 12.0, "weekly": 30.0, "monthly": 60.0}
BASE_URL = "https://opencode.ai"
HEADERS = {...}
```

### 2. `auth.py` — 认证管理
```python
class Auth:
    workspace_id: str
    cookie: str

    @classmethod
    def resolve(cls) -> "Auth":
        # 优先级: env → ~/.opencode-go-monitor.json → legacy path
```

### 3. `fetcher.py` — HTTP 抓取
```python
class Fetcher:
    def __init__(self, auth: Auth): ...

    async def fetch_page(self, path: str) -> str | None:       # /go, /usage
    async def fetch_usage_records(self) -> list[dict] | None:   # 提取 SSR 记录
    async def fetch_costs(self, year: int, month: int) -> dict | None:  # RPC
```

### 4. `parser.py` — SSR 解析
```python
def extract_records_from_script(script: str) -> list[dict]:  # $R[N]= 数组解析
def js_object_to_json(text: str) -> str:                     # JS → JSON 清洗
def extract_email(html: str) -> str:                         # 提取账号邮箱
def extract_quota_from_go_page(html: str) -> dict | None:    # /go 页面 quota
```

### 5. `calculator.py` — 计算引擎
```python
class Calculator:
    @staticmethod
    def calc_windows(records: list[dict], now: datetime) -> dict:  # 窗口百分比
    @staticmethod
    def calc_velocity(snapshots: list[dict]) -> dict:              # 速率
    @staticmethod
    def calc_eta(used_pct: float, velocity: float) -> float:      # ETA
```

**速率算法**：
- 从 JSONL 历史取最近 2 个快照（间隔 ≥ 5 分钟）
- `velocity = (pct2 - pct1) / (time2 - time1)` → $/hour
- `eta = (100 - current_pct) / velocity` → 小时/天

### 6. `history.py` — 持久层
```python
class History:
    path: Path  # ~/.opencode-go-monitor-history.jsonl

    def append(self, snapshot: dict) -> None:
    def recent(self, n: int = 20) -> list[dict]:
```

### 7. `renderer.py` — 输出
```python
def render_dashboard(data: dict) -> None:     # Rich 面板
def render_velocity(data: dict) -> None:      # 速率面板
def render_costs(data: dict) -> None:         # 月度费用
def render_recent(data: dict) -> None:        # 最近请求

def to_json(data: dict) -> dict:              # 标准 JSON
def to_qq_markdown(data: dict) -> str:        # QQ Bot 格式 (V2)
```

### 8. `cli.py` — 入口
```python
# 子命令路由
- ogm / ogm --json         → render_dashboard / to_json
- ogm velocity / --json    → render_velocity / to_json
- ogm check --warn N       → 阈值检查，exit 0/1
- ogm costs [--month]      → render_costs
- ogm recent [--json]      → render_recent
```

## 数据流

```
用户 → cli.py
         ↓
      auth.py          ← 读 env/config 文件
         ↓
      fetcher.py       ← httpx GET/POST opencode.ai
         ↓
      parser.py        ← 解 SolidJS SSR
         ↓
      calculator.py    ← 算窗口% + 速率 + ETA
         ↓
      history.py       ← 追加 JSONL（可选）
         ↓
      renderer.py      ← Rich/JSON 输出
         ↓
      终端 / cron
```

## 测试策略

| 层 | 测试类型 | Mock 策略 |
|----|---------|----------|
| `parser.py` | 单元测试 | 用 fixture HTML 文件（含已知 SSR 数据） |
| `calculator.py` | 单元测试 | 用已知 records 验证窗口计算 |
| `fetcher.py` | 集成测试 | pytest-httpx mock HTTP |
| `cli.py` | E2E | 完整流程（需有效 cookie）或 skip on CI |
| `renderer.py` | 快照测试 | 比较 JSON 输出结构 |

## 依赖

```
httpx>=0.27.2,<1       # 异步 HTTP
rich>=13.7.0,<16       # 终端美化
pytest>=8.0            # 测试
pytest-httpx>=0.30     # HTTP mock (dev)
```
