#!/usr/bin/env python3
"""Permanent Notes → Structure Notes を生成/更新する。

Usage:
    uv run python scripts/structure.py
"""

import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import load_config, permanent_dir, prompts_dir, structure_dir, state_dir, vault_root
from src.schedule import check_interval


def get_state_file() -> Path:
    return state_dir() / "structure-state.json"


def load_state() -> dict:
    sf = get_state_file()
    if sf.exists():
        try:
            return json.loads(sf.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def save_state(state: dict) -> None:
    get_state_file().write_text(json.dumps(state, indent=2))


async def main() -> None:
    config = load_config()
    interval = config.get("structure", {}).get("interval_days", 7)
    if not check_interval(get_state_file(), interval):
        print(f"前回実行から{interval}日未経過です。スキップします。")
        return

    pd = permanent_dir()
    if not pd.exists():
        print("04_Permanent/ が存在しません。")
        return

    permanent = sorted(pd.glob("*.md"))

    if len(permanent) < 3:
        print(f"Permanent Notes が {len(permanent)} 件しかありません（最低3件必要）。スキップします。")
        return

    print(f"Permanent Notes: {len(permanent)} 件")
    for f in permanent:
        print(f"  - {f.name}")

    sd = structure_dir()
    sd.mkdir(parents=True, exist_ok=True)
    struct_notes = sorted(sd.glob("*.md"))
    print(f"既存 Structure Notes: {len(struct_notes)} 件")

    os.environ["CLAUDE_INVOKED_BY"] = "agent-memory-consolidation"

    structure_prompt = (prompts_dir() / "structure.md").read_text()

    context_parts = [
        f"## 作業ディレクトリ\n\nStructure Notes の出力先: `{sd}`\nPermanent Notes の場所: `{pd}`\n"
        "全てのファイル操作（Read/Write/Edit/Glob）はこれらのパスに対して行ってください。\n",
        "## 対象の Permanent Notes\n",
    ]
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

    state = load_state()
    state["last_run"] = datetime.now().isoformat()
    save_state(state)

    print("\n完了。状態を更新しました。")


def entry():
    asyncio.run(main())


if __name__ == "__main__":
    entry()
