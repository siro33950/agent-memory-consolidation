#!/usr/bin/env python3
"""Structure Notes + Permanent Notes → 価値原則（value-principle）を抽出する。

Usage:
    uv run python scripts/distill.py
"""

import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import load_config, permanent_dir, prompts_dir, structure_dir, state_dir, vault_root
from src.schedule import check_dependency, check_interval


def get_state_file() -> Path:
    return state_dir() / "distill-state.json"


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
    interval = config.get("distill", {}).get("interval_days", 7)
    if not check_interval(get_state_file(), interval):
        print(f"前回実行から{interval}日未経過です。スキップします。")
        return

    if not check_dependency(state_dir() / "structure-state.json"):
        print("structure が未実行です。スキップします。")
        return

    sd = structure_dir()
    pd = permanent_dir()

    if not sd.exists() or not any(sd.glob("*.md")):
        print("Structure Notes がありません。先に structure.py を実行してください。")
        return

    if not pd.exists():
        print("04_Permanent/ が存在しません。")
        return

    struct_notes = sorted(sd.glob("*.md"))
    permanent = sorted(pd.glob("*.md"))

    print(f"Structure Notes: {len(struct_notes)} 件")
    print(f"Permanent Notes: {len(permanent)} 件")

    os.environ["CLAUDE_INVOKED_BY"] = "agent-memory-consolidation"

    distill_prompt = (prompts_dir() / "distill.md").read_text()

    context_parts = [
        f"## 作業ディレクトリ\n\n"
        f"Permanent Notes（入出力）: `{pd}`\n"
        f"Structure Notes（入力）: `{sd}`\n"
        "全てのファイル操作（Read/Write/Edit/Glob）はこれらのパスに対して行ってください。\n",
    ]

    context_parts.append("## Structure Notes\n")
    for f in struct_notes:
        context_parts.append(f"### {f.stem}")
        context_parts.append(f.read_text())
        context_parts.append("")

    context_parts.append("## Permanent Notes\n")
    for f in permanent:
        context_parts.append(f"### {f.stem}")
        context_parts.append(f.read_text())
        context_parts.append("")

    context = "\n".join(context_parts)

    from claude_agent_sdk import ClaudeAgentOptions, query

    options = ClaudeAgentOptions(
        system_prompt=distill_prompt,
        allowed_tools=["Read", "Write", "Edit", "Glob", "Grep"],
        permission_mode="acceptEdits",
        cwd=str(vault_root()),
        max_turns=config["distill"]["max_turns"],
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
