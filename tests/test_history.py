"""Tests for src.history — JSONL history persistence."""

import json
import os
import stat
from pathlib import Path

import pytest

from src.history import History


def test_append_and_read(tmp_path: Path):
    """Append 3 snapshots, recent(3) returns all 3."""
    path = tmp_path / "history.jsonl"
    hist = History(path)

    hist.append({"seq": 1, "cost": 0.5})
    hist.append({"seq": 2, "cost": 1.0})
    hist.append({"seq": 3, "cost": 1.5})

    records = hist.recent(3)
    assert len(records) == 3
    assert records[0]["seq"] == 1
    assert records[1]["seq"] == 2
    assert records[2]["seq"] == 3


def test_recent_less_than_total(tmp_path: Path):
    """Store 10 items, recent(3) returns only last 3."""
    path = tmp_path / "history.jsonl"
    hist = History(path)

    for i in range(10):
        hist.append({"seq": i, "value": i * 10})

    records = hist.recent(3)
    assert len(records) == 3
    assert records[0]["seq"] == 7
    assert records[1]["seq"] == 8
    assert records[2]["seq"] == 9


def test_recent_empty_file(tmp_path: Path):
    """Newly created empty file returns empty list."""
    path = tmp_path / "history.jsonl"
    path.write_text("")  # empty file
    hist = History(path)

    records = hist.recent()
    assert records == []


def test_nonexistent_file(tmp_path: Path):
    """File doesn't exist, recent() returns empty list."""
    path = tmp_path / "does-not-exist.jsonl"
    hist = History(path)

    records = hist.recent()
    assert records == []


def test_file_permissions(tmp_path: Path):
    """After append, file permissions are 0o600."""
    path = tmp_path / "history.jsonl"
    hist = History(path)

    hist.append({"seq": 1})

    mode = stat.S_IMODE(os.stat(path).st_mode)
    assert mode == 0o600, f"Expected 0o600, got {oct(mode)}"
