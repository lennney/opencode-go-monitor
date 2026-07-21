"""JSONL 历史持久化 — 追加写入、最近 N 条读取、文件权限保护。"""

import json
import os
import stat
from pathlib import Path
from typing import Optional

from src.consts import HISTORY_PATH_DEFAULT


class History:
    """将用量快照持久化到 JSONL 文件。

    每一行是一个 JSON 对象（快照），新行追加到末尾。
    ``recent(n)`` 读取最后 N 行，适合仪表盘和历史回溯。
    """

    def __init__(self, path: Optional[Path] = None):
        if path is None:
            path = Path(HISTORY_PATH_DEFAULT)
        self.path = path.expanduser()

    def append(self, snapshot: dict) -> None:
        """追加一行 JSON 到 JSONL 文件，写入后 chmod 0o600。"""
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(snapshot, ensure_ascii=False) + "\n")
        os.chmod(self.path, stat.S_IRUSR | stat.S_IWUSR)

    def recent(self, n: int = 20) -> list[dict]:
        """读取最后 N 行，每行 json.loads，返回 dict 列表。

        文件不存在时返回空列表。
        """
        if not self.path.exists():
            return []

        with open(self.path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        # 取最后 N 行（跳过空行）
        records = []
        for line in lines[-n:]:
            line = line.strip()
            if line:
                records.append(json.loads(line))
        return records
