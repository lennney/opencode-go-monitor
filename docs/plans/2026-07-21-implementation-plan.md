---
type: Plan
title: opencode-go-monitor — V1 实现计划
timestamp: '2026-07-21T00:12:00+08:00'
description: Phase-by-phase TDD 实现路线图，V1 交付核心用量查询 + 差异化速率/告警功能
tags:
- opencode-go-monitor
- implementation-plan
- tdd
---

# opencode-go-monitor — V1 实现计划

## 总览

| 指标 | 值 |
|------|-----|
| 总 Phase | 3 |
| 总 Task | 14 |
| 预估工时 | 6-8 小时 |
| 测试策略 | TDD（先写测试 → 验证失败 → 写代码 → 验证通过） |
| 依赖 | pytest, pytest-httpx, pytest-asyncio |

## Phase 1 — 基础设施（4 tasks，~2h）

### Task 1.1: 项目骨架 + 常量

**文件**: `src/consts.py`, `pyproject.toml`, `requirements.txt`

```toml
# pyproject.toml
[project]
name = "opencode-go-monitor"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = ["httpx>=0.27.2,<1", "rich>=13.7.0,<16"]

[project.scripts]
ogm = "src.cli:main"

[project.optional-dependencies]
dev = ["pytest>=8.0", "pytest-httpx>=0.30", "pytest-asyncio>=0.24"]
```

**验证**: `uv run python -c "from src.consts import LIMITS; print(LIMITS)"` → 输出限制值

### Task 1.2: 认证模块

**文件**: `src/auth.py`, `tests/test_auth.py`

```python
# src/auth.py
@dataclass
class Auth:
    workspace_id: str
    cookie: str

    @classmethod
    def resolve(cls) -> "Auth":
        # env → ~/.opencode-go-monitor.json → legacy path
```

**测试用例**:
- `test_resolve_from_env` — 设环境变量后正确返回
- `test_resolve_from_config` — 无 env 时读 config 文件
- `test_resolve_no_credentials` — 无任何配置时 raise 友好错误
- `test_config_file_permissions` — 检查 600 权限

**验证**: `pytest tests/test_auth.py -v` → 4 pass

### Task 1.3: HTTP 抓取 + SSR 解析

**文件**: `src/fetcher.py`, `src/parser.py`, `tests/test_parser.py`, `tests/test_fetcher.py`

**测试先写**:
```python
# tests/test_parser.py — 用 fixture HTML 文件
def test_extract_records_from_real_ssr():
    html = Path("tests/fixtures/usage-page.html").read_text()
    records = extract_records_from_script(html)
    assert len(records) > 0
    assert "inputTokens" in records[0]
    assert "cost" in records[0]

def test_js_object_to_json_date():
    assert js_object_to_json('new Date("2026-06-23T00:52:26.000Z")') == '"2026-06-23T00:52:26.000Z"'

def test_js_object_to_json_unquoted_keys():
    assert js_object_to_json('{id:"abc", model:"xyz"}') == '{"id":"abc","model":"xyz"}'

def test_extract_email():
    html = '<script>$R[0]="user@example.com"</script>'
    assert extract_email(html) == "user@example.com"
```

**验证**: `pytest tests/test_parser.py -v` → 4+ pass

### Task 1.4: 计算引擎（窗口聚合）

**文件**: `src/calculator.py`, `tests/test_calculator.py`

```python
# src/calculator.py
class Calculator:
    LIMITS = {"rolling": 12.0, "weekly": 30.0, "monthly": 60.0}

    @staticmethod
    def calc_windows(records: list[dict], now: datetime) -> dict:
        """返回 rolling/weekly/monthly 的 used_pct 和 resets_in"""

    @staticmethod
    def _week_start_utc(dt: datetime) -> float: ...

    @staticmethod
    def _subscription_month_bounds(now: datetime, earliest_ts: float) -> tuple[float, float]: ...
```

**测试用例**:
- `test_rolling_window_last_5h` — 最近 5 小时内的记录正确聚合
- `test_rolling_zero_usage` — 空记录 → 0%
- `test_weekly_window_monday_reset` — 周窗口从 UTC 周一算
- `test_monthly_window_from_earliest_record` — 月窗口从最早记录锚定
- `test_exceeds_limit_capped` — 超 100% 截断

**验证**: `pytest tests/test_calculator.py -v` → 5 pass

---

## Phase 2 — 核心 CLI + 基本输出（4 tasks，~2h）

### Task 2.1: 基础 CLI 入口

**文件**: `src/cli.py`, `tests/test_cli.py`

```python
# src/cli.py — argparse 路由
subparsers = parser.add_subparsers(dest="command")
# 默认 → 用量仪表盘
# --json → JSON 输出
# save → 保存配置
```

**验证**: `uv run ogm --help` → 输出帮助信息

### Task 2.2: 用量查询（核心流程）

**文件**: `tests/test_cli.py`

**集成测试**（pytest-httpx mock）:
```python
@pytest.mark.asyncio
async def test_query_dashboard_mocked(httpx_mock):
    # Mock /go 页面返回
    # Mock /usage 页面返回
    # 验证输出 JSON 包含 rolling/weekly/monthly
```

**验证**: `pytest tests/test_cli.py -v` → pass

### Task 2.3: Rich 渲染 + JSON 输出

**文件**: `src/renderer.py`, `tests/test_renderer.py`

```python
# src/renderer.py
def render_dashboard(data: dict) -> None:
    """Rich Panel 进度条输出"""

def to_json(data: dict) -> dict:
    """标准化 JSON 输出"""
```

**验证**: `pytest tests/test_renderer.py -v` → pass

### Task 2.4: 持久化（JSONL）

**文件**: `src/history.py`, `tests/test_history.py`

```python
# src/history.py
class History:
    def __init__(self, path: Path = DEFAULT_HISTORY_PATH): ...
    def append(self, snapshot: dict) -> None: ...
    def recent(self, n: int = 20) -> list[dict]: ...
```

**测试用例**:
- `test_append_and_read` — 追加后能读回
- `test_recent_limit` — 限制 N 条
- `test_file_permissions` — 600 权限

**验证**: `pytest tests/test_history.py -v` → 3 pass

---

## Phase 3 — 差异化功能（6 tasks，~2-3h）

### Task 3.1: 消耗速率计算

**文件**: `src/calculator.py`（扩展现有文件），`tests/test_calculator.py`

```python
# src/calculator.py
@staticmethod
def calc_velocity(snapshots: list[dict]) -> dict:
    """
    从 JSONL 历史快照计算消耗速率。
    snapshots: [{timestamp, rolling: {used_pct, ...}, ...}, ...]
    用最近 2 个时间差 ≥ 5 分钟的快照
    """
```

**测试用例**:
- `test_velocity_two_snapshots` — 两个快照的速率
- `test_velocity_single_snapshot` — 不足 2 个时返回 None
- `test_velocity_zero_change` — 用量未变的速率 = 0

**验证**: `pytest tests/test_calculator.py -v -k velocity` → 3 pass

### Task 3.2: ETA 预估

**文件**: `src/calculator.py`（同文件），`tests/test_calculator.py`

```python
@staticmethod
def calc_eta(used_pct: float, limit: float, dollar_per_hour: float) -> float:
    """返回预计耗尽的小时数。负值表示已超限。"""
```

**测试用例**:
- `test_eta_normal` — 50% + 1$/h → ~6h
- `test_eta_zero_velocity` — 速率为 0 → None
- `test_eta_over_limit` — 已超限 → 负值

### Task 3.3: velocity CLI 子命令

**文件**: `src/cli.py`, `tests/test_cli.py`

```bash
uv run ogm velocity        # Rich 输出
uv run ogm velocity --json # JSON
```

### Task 3.4: check 阈值告警

**文件**: `src/cli.py`, `tests/test_cli.py`

```bash
uv run ogm check --warn 80     # rolling ≥ 80% → exit 1
uv run ogm check --warn 90     # 用于 cron
```

**测试**:
- `test_check_below_threshold` → exit 0
- `test_check_above_threshold` → exit 1

### Task 3.5: recent/costs 子命令

**文件**: `src/cli.py`（扩展现有），`tests/test_cli.py`

```bash
uv run ogm recent [--json]                    # 最近请求明细
uv run ogm costs [--month YYYY-MM] [--json]   # 月度费用
```

### Task 3.6: 全量表测试 + AGENTS.md 更新

**验证**:
```bash
pytest tests/ -v --cov=src --cov-report=term
# 目标: ≥ 80% 覆盖率
```

---

## Phase 执行顺序

```
Phase 1: 基础设施
  ├── 1.1 项目骨架            ← 先
  ├── 1.2 认证模块            ← 并行（不依赖其他）
  ├── 1.3 抓取 + 解析         ← 仅依赖 1.1
  └── 1.4 计算引擎            ← 仅依赖 1.1

Phase 2: 基础 CLI
  ├── 2.1 CLI 入口            ← 依赖 Phase 1
  ├── 2.2 核心流程            ← 依赖 2.1 + 1.3 + 1.4
  ├── 2.3 渲染输出            ← 依赖 2.2
  └── 2.4 JSONL 持久化        ← 不依赖其他

Phase 3: 差异化
  ├── 3.1 速率计算            ← 依赖 2.4 (需要历史快照)
  ├── 3.2 ETA 预估            ← 依赖 3.1
  ├── 3.3 velocity CLI        ← 依赖 3.1 + 3.2
  ├── 3.4 check CLI           ← 依赖 Phase 2
  ├── 3.5 recent/costs        ← 依赖 Phase 2
  └── 3.6 全量表测试          ← 依赖全部
```

## 验收标准

- [ ] `uv run ogm` 无参数跑通（有 cookie 时）
- [ ] `uv run ogm --json` 输出合法 JSON
- [ ] `uv run ogm velocity` 显示速率 + ETA
- [ ] `uv run ogm check --warn 80` 正确 exit
- [ ] `pytest tests/ -v` 全通过
- [ ] 覆盖率 ≥ 80%
- [ ] 所有 config 文件 chmod 600
- [ ] AGENTS.md ≤ 150 行
- [ ] HANDOVER.md ≤ 80 行
