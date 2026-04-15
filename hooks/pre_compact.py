#!/usr/bin/env python3
"""PreCompact hook: コンテキスト圧縮前に Fleeting Notes 生成をトリガーする。"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

PRE_COMPACT_MIN_TURNS = 5

try:
    from src.config import load_config, state_dir
    from src.safety import check_dedup, check_recursion, update_dedup
    from src.transcript import extract_conversation

    check_recursion()

    hook_input = json.load(sys.stdin)
    transcript_path = hook_input.get("transcript_path", "")
    session_id = hook_input.get("session_id", "")
    cwd = hook_input.get("cwd", "")

    if not transcript_path or not Path(transcript_path).exists():
        sys.exit(0)

    config = load_config()
    flush_cfg = config["flush"]

    conversation, turn_count = extract_conversation(
        transcript_path,
        max_turns=flush_cfg["max_turns"],
        max_chars=flush_cfg["max_context_chars"],
    )

    if turn_count < PRE_COMPACT_MIN_TURNS:
        sys.exit(0)

    if check_dedup(session_id, state_dir(), flush_cfg["dedup_interval_sec"]):
        sys.exit(0)

    # git remote URL を決定論的に取得
    repo = ""
    if cwd:
        try:
            result = subprocess.run(
                ["git", "remote", "get-url", "origin"],
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                repo = result.stdout.strip()
        except Exception:
            pass

    tmp = tempfile.NamedTemporaryFile(
        mode="w",
        prefix=f"amc-{session_id}-",
        suffix=".md",
        dir="/tmp",
        delete=False,
    )
    tmp.write(conversation)
    tmp.close()

    flush_script = str(Path(__file__).parent.parent / "scripts" / "flush.py")
    flush_args = [sys.executable, flush_script, tmp.name]
    if cwd:
        flush_args.extend(["--path", cwd])
    if repo:
        flush_args.extend(["--repo", repo])
    subprocess.Popen(
        flush_args,
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    update_dedup(session_id, state_dir())

except Exception:
    pass

sys.exit(0)
