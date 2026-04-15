"""スケジュール実行の間隔チェックユーティリティ。"""

import json
from datetime import date, datetime
from pathlib import Path


def check_daily(state_file: Path) -> bool:
    """今日まだ実行していなければTrue。"""
    if not state_file.exists():
        return True
    try:
        state = json.loads(state_file.read_text())
    except (json.JSONDecodeError, OSError):
        return True
    last_run = state.get("last_run", "")
    return last_run[:10] != date.today().isoformat()


def check_interval(state_file: Path, interval_days: int) -> bool:
    """前回実行からinterval_days以上経過していればTrue。"""
    if not state_file.exists():
        return True
    try:
        state = json.loads(state_file.read_text())
    except (json.JSONDecodeError, OSError):
        return True
    last_run = state.get("last_run")
    if not last_run:
        return True
    elapsed = (datetime.now() - datetime.fromisoformat(last_run)).days
    return elapsed >= interval_days


def check_dependency(state_file: Path) -> bool:
    """依存先のstate fileが存在すればTrue。"""
    return state_file.exists()
