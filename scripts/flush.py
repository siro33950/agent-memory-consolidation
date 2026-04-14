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

from src.config import daily_dir, prompts_dir, vault_root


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

    now = datetime.now()
    daily_file = daily_dir() / f"{now.strftime('%Y-%m-%d')}.md"
    time_str = now.strftime("%H:%M")

    prompt = (
        f"## 書き込み先\n\n"
        f"Daily Note の絶対パス: `{daily_file}`\n"
        f"現在時刻: {time_str}\n\n"
        f"## セッション記録\n\n{context}"
    )

    options = ClaudeAgentOptions(
        system_prompt=flush_prompt,
        allowed_tools=["Read", "Edit"],
        permission_mode="acceptEdits",
        cwd=str(vault_root()),
        max_turns=5,
        env={"CLAUDECODE": ""},
    )

    async for message in query(prompt=prompt, options=options):
        if hasattr(message, "result") and message.result:
            break

    tmp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    asyncio.run(main())
