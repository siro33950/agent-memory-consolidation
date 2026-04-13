#!/usr/bin/env python3
"""Fleeting Notes + Literature Notes → Permanent Notes を生成する。

Usage:
    uv run python scripts/consolidate.py          # 未処理分のみ
    uv run python scripts/consolidate.py --all    # 全件再処理
    uv run python scripts/consolidate.py --dry-run  # 実行せずに対象を表示
"""

import argparse
import asyncio
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import daily_dir, load_config, prompts_dir, slipbox_dir, state_dir, vault_root


def get_state_file() -> Path:
    return state_dir() / "consolidate-state.json"


def load_state() -> dict:
    sf = get_state_file()
    if sf.exists():
        try:
            return json.loads(sf.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    return {"processed": {}}


def save_state(state: dict) -> None:
    get_state_file().write_text(json.dumps(state, indent=2))


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def find_daily_files(process_all: bool, state: dict) -> list[Path]:
    dd = daily_dir()
    if not dd.exists():
        return []

    files = sorted(dd.glob("*.md"))
    if process_all:
        return files

    unprocessed = []
    for f in files:
        h = file_hash(f)
        if state["processed"].get(f.name) != h:
            unprocessed.append(f)
    return unprocessed


def find_literature_notes() -> list[Path]:
    sd = slipbox_dir()
    if not sd.exists():
        return []
    return sorted(sd.glob("lit-*.md"))


def build_context(daily_files: list[Path], lit_files: list[Path]) -> str:
    parts = []

    if daily_files:
        parts.append("## Fleeting Notes（入力）\n")
        for f in daily_files:
            parts.append(f"### {f.stem}\n")
            parts.append(f.read_text())
            parts.append("")

    if lit_files:
        parts.append("## Literature Notes（入力）\n")
        for f in lit_files:
            parts.append(f"### {f.stem}\n")
            parts.append(f.read_text())
            parts.append("")

    existing = list(slipbox_dir().glob("*.md"))
    existing_names = [f.name for f in existing if not f.name.startswith("lit-")]
    if existing_names:
        parts.append("## 既存の Permanent Notes（参考）\n")
        parts.append("以下のノートが既に存在します。重複を避けてください:\n")
        for name in sorted(existing_names):
            parts.append(f"- {name}")
        parts.append("")

    return "\n".join(parts)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true", help="全件再処理")
    parser.add_argument("--dry-run", action="store_true", help="対象の表示のみ")
    args = parser.parse_args()

    state = load_state()
    daily_files = find_daily_files(args.all, state)
    lit_files = find_literature_notes()

    if not daily_files and not lit_files:
        print("処理対象のファイルがありません。")
        return

    print(f"対象 Daily: {len(daily_files)} ファイル")
    for f in daily_files:
        print(f"  - {f.name}")
    print(f"対象 Literature: {len(lit_files)} ファイル")
    for f in lit_files:
        print(f"  - {f.name}")

    if args.dry_run:
        return

    os.environ["CLAUDE_INVOKED_BY"] = "agent-memory-consolidation"

    context = build_context(daily_files, lit_files)
    consolidate_prompt = (prompts_dir() / "consolidate.md").read_text()

    config = load_config()
    consolidate_cfg = config["consolidate"]

    from claude_agent_sdk import ClaudeAgentOptions, query

    options = ClaudeAgentOptions(
        system_prompt=consolidate_prompt,
        allowed_tools=["Read", "Write", "Edit", "Glob", "Grep"],
        permission_mode="acceptEdits",
        cwd=str(vault_root()),
        max_turns=consolidate_cfg["max_turns"],
        max_budget_usd=consolidate_cfg["max_budget_usd"],
        env={"CLAUDECODE": ""},
    )

    async for message in query(prompt=context, options=options):
        msg = getattr(message, "message", None)
        if msg is None:
            continue
        content = getattr(msg, "content", None)
        if content is None:
            continue
        if isinstance(content, str):
            print(content)
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    print(block.get("text", ""))
                elif hasattr(block, "type") and block.type == "text":
                    print(block.text)

    for f in daily_files:
        state["processed"][f.name] = file_hash(f)
    state["last_run"] = datetime.now().isoformat()
    save_state(state)

    print("\n完了。状態を更新しました。")


if __name__ == "__main__":
    asyncio.run(main())
