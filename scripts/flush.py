#!/usr/bin/env python3
"""Fleeting Notes を生成して 02_Daily/ に追記する。

session_end.py / pre_compact.py からバックグラウンドで呼び出される。
"""

import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import daily_dir, load_config, prompts_dir


async def main() -> None:
    os.environ["CLAUDE_INVOKED_BY"] = "agent-memory-consolidation"

    if len(sys.argv) < 2:
        return

    tmp_path = Path(sys.argv[1])
    if not tmp_path.exists():
        return

    context = tmp_path.read_text()
    if not context.strip():
        tmp_path.unlink(missing_ok=True)
        return

    flush_prompt = (prompts_dir() / "flush.md").read_text()

    from claude_agent_sdk import ClaudeAgentOptions, query

    config = load_config()

    options = ClaudeAgentOptions(
        system_prompt=flush_prompt,
        allowed_tools=[],
        max_turns=2,
        env={"CLAUDECODE": ""},
    )

    result_text = ""
    async for message in query(prompt=context, options=options):
        msg = getattr(message, "message", None)
        if msg is None:
            continue
        role = getattr(msg, "role", None) or msg.get("role", "")
        if role != "assistant":
            continue
        content = getattr(msg, "content", None) or msg.get("content", [])
        if isinstance(content, str):
            result_text += content
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    result_text += block.get("text", "")
                elif hasattr(block, "type") and block.type == "text":
                    result_text += block.text

    tmp_path.unlink(missing_ok=True)

    if not result_text.strip() or result_text.strip() == "SKIP":
        return

    now = datetime.now()
    time_str = now.strftime("%H:%M")
    result_text = result_text.replace("00:00", time_str)

    daily_file = daily_dir() / f"{now.strftime('%Y-%m-%d')}.md"

    if daily_file.exists():
        existing = daily_file.read_text()
        if not existing.endswith("\n"):
            existing += "\n"
        daily_file.write_text(existing + "\n" + result_text + "\n")
    else:
        daily_file.write_text(result_text + "\n")


if __name__ == "__main__":
    asyncio.run(main())
