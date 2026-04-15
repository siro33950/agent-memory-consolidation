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

from src.config import daily_dir, literature_dir, load_config, permanent_dir, prompts_dir, state_dir, vault_root
from src.schedule import check_daily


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


def find_daily_files(process_all: bool, state: dict, max_files: int = 0) -> list[Path]:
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

    if max_files > 0 and len(unprocessed) > max_files:
        remaining = len(unprocessed) - max_files
        print(f"未処理ファイル {len(unprocessed)} 件中、今回は {max_files} 件を処理します（残り {remaining} 件は次回以降）")
        unprocessed = unprocessed[:max_files]

    return unprocessed


def find_literature_notes() -> list[Path]:
    ld = literature_dir()
    if not ld.exists():
        return []
    return sorted(ld.glob("*.md"))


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

    existing = list(permanent_dir().glob("*.md"))
    existing_names = [f.name for f in existing]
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

    config = load_config()
    consolidate_cfg = config["consolidate"]

    if not args.all and not args.dry_run and not check_daily(get_state_file()):
        print("今日は既に実行済みです。スキップします。")
        return

    state = load_state()
    max_files = consolidate_cfg.get("max_files_per_run", 0)
    daily_files = find_daily_files(args.all, state, max_files)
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
    permanent_abs = str(permanent_dir())
    context = f"## 出力先\n\nPermanent Notes の出力先ディレクトリ（絶対パス）: `{permanent_abs}`\nファイル作成時は必ずこの絶対パスを使用してください。\n\n{context}"
    consolidate_prompt = (prompts_dir() / "consolidate.md").read_text()

    from claude_agent_sdk import ClaudeAgentOptions, query

    options = ClaudeAgentOptions(
        system_prompt=consolidate_prompt,
        allowed_tools=["Read", "Write", "Edit", "Glob", "Grep"],
        permission_mode="acceptEdits",
        cwd=str(vault_root()),
        max_turns=consolidate_cfg["max_turns"],
        max_budget_usd=consolidate_cfg.get("max_budget_usd"),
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

    for f in daily_files:
        state["processed"][f.name] = file_hash(f)
    state["last_run"] = datetime.now().isoformat()
    save_state(state)

    print("\n完了。状態を更新しました。")


def entry():
    asyncio.run(main())


if __name__ == "__main__":
    entry()
