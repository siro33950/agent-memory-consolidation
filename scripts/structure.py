#!/usr/bin/env python3
"""Permanent Notes → Structure Notes を生成/更新する。

Usage:
    uv run python scripts/structure.py
"""

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import load_config, prompts_dir, slipbox_dir, vault_root


async def main() -> None:
    sd = slipbox_dir()
    if not sd.exists():
        print("08_Slipbox/ が存在しません。")
        return

    all_notes = sorted(sd.glob("*.md"))
    permanent = [
        f for f in all_notes
        if not f.name.startswith("lit-") and not f.name.startswith("struct-")
    ]

    if len(permanent) < 3:
        print(f"Permanent Notes が {len(permanent)} 件しかありません（最低3件必要）。スキップします。")
        return

    print(f"Permanent Notes: {len(permanent)} 件")
    for f in permanent:
        print(f"  - {f.name}")

    struct_notes = [f for f in all_notes if f.name.startswith("struct-")]
    print(f"既存 Structure Notes: {len(struct_notes)} 件")

    os.environ["CLAUDE_INVOKED_BY"] = "agent-memory-consolidation"

    structure_prompt = (prompts_dir() / "structure.md").read_text()
    config = load_config()

    context_parts = ["## 対象の Permanent Notes\n"]
    for f in permanent:
        context_parts.append(f"### {f.stem}")
        context_parts.append(f.read_text())
        context_parts.append("")

    if struct_notes:
        context_parts.append("## 既存の Structure Notes\n")
        for f in struct_notes:
            context_parts.append(f"### {f.stem}")
            context_parts.append(f.read_text())
            context_parts.append("")

    context = "\n".join(context_parts)

    from claude_agent_sdk import ClaudeAgentOptions, query

    options = ClaudeAgentOptions(
        system_prompt=structure_prompt,
        allowed_tools=["Read", "Write", "Edit", "Glob", "Grep"],
        permission_mode="acceptEdits",
        cwd=str(vault_root()),
        max_turns=config["structure"]["max_turns"],
        env={"CLAUDECODE": ""},
    )

    async for message in query(prompt=context, options=options):
        if hasattr(message, "result") and message.result:
            print(message.result)
            break
        content = getattr(message, "content", None)
        if content is None:
            continue
        if isinstance(content, list):
            for block in content:
                if hasattr(block, "text"):
                    print(block.text)

    print("\n完了。")


if __name__ == "__main__":
    asyncio.run(main())
