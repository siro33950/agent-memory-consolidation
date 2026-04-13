import json
import os
import sys
import time
from pathlib import Path


def check_recursion() -> None:
    """Agent SDK 経由の再帰呼び出しを検出して終了する。"""
    if os.environ.get("CLAUDE_INVOKED_BY"):
        sys.exit(0)


def check_dedup(session_id: str, state_dir: Path, interval: int) -> bool:
    """同一セッションの重複処理をチェックする。

    Returns:
        True: 処理済み（スキップすべき）
        False: 未処理（続行可能）
    """
    state_file = state_dir / "last-flush.json"
    if not state_file.exists():
        return False

    try:
        data = json.loads(state_file.read_text())
    except (json.JSONDecodeError, OSError):
        return False

    if data.get("session_id") == session_id:
        last_time = data.get("timestamp", 0)
        if time.time() - last_time < interval:
            return True

    return False


def update_dedup(session_id: str, state_dir: Path) -> None:
    """重複チェック用の状態を更新する。"""
    state_file = state_dir / "last-flush.json"
    data = {"session_id": session_id, "timestamp": time.time()}
    state_file.write_text(json.dumps(data))
