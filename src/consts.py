"""opencode-go-monitor — 常量定义"""

BASE_URL = "https://opencode.ai"

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,*/*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
}

# Go plan limits (from https://opencode.ai/docs/go)
LIMITS = {
    "rolling": 12.0,   # 5小时滚动窗口 $12
    "weekly": 30.0,    # 每周 $30
    "monthly": 60.0,   # 每月 $60
}

CONFIG_PATH_DEFAULT = "~/.opencode-go-monitor.json"
HISTORY_PATH_DEFAULT = "~/.opencode-go-monitor-history.jsonl"
LEGACY_COOKIE_DIR = "~/opencode-usage"
LEGACY_COOKIE_FILE = "~/.opencode-usage/.opencode-auth"

COST_DIVISOR = 100_000_000  # cost 字段单位: 1/100,000,000 美元

TZ_BEIJING_OFFSET = 8 * 3600  # UTC+8 秒数
