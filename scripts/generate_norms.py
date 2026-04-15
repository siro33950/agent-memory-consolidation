#!/usr/bin/env python3
"""価値基準 + 知見 → グローバル CLAUDE.md の行動規範を生成・検証・書き込みする。

3段階:
  Step 1: 行動規範のドラフトを生成（ツールなし）
  Step 2: 一般化チェックで検証（ツールなし）
  Step 3: pass したルールを CLAUDE.md に書き込み（Edit ツール使用）

Usage:
    uv run python scripts/generate_norms.py
"""

import asyncio
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import load_config, permanent_dir, prompts_dir, structure_dir, state_dir, vault_root
from src.schedule import check_dependency, check_interval

CLAUDE_MD_PATH = Path.home() / ".claude" / "CLAUDE.md"


def extract_links(content: str) -> list[str]:
    return re.findall(r"\[\[([^\]]+)\]\]", content)


def get_state_file() -> Path:
    return state_dir() / "generate-norms-state.json"


def load_state() -> dict:
    sf = get_state_file()
    if sf.exists():
        try:
            return json.loads(sf.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def save_state(state: dict) -> None:
    get_state_file().write_text(json.dumps(state, indent=2, ensure_ascii=False))


async def run_agent(system_prompt: str, context: str, max_turns: int) -> str:
    from claude_agent_sdk import ClaudeAgentOptions, query

    options = ClaudeAgentOptions(
        system_prompt=system_prompt,
        allowed_tools=[],
        max_turns=max_turns,
        env={"CLAUDECODE": ""},
    )

    result_text = ""
    async for message in query(prompt=context, options=options):
        if hasattr(message, "result") and message.result:
            result_text = message.result
            break
        content = getattr(message, "content", None)
        if content is None:
            continue
        if isinstance(content, list):
            for block in content:
                if hasattr(block, "text"):
                    result_text += block.text

    return result_text


def extract_passed_rules(validate_output: str, draft_output: str) -> list[str]:
    """検証結果から pass したルールの番号を抽出し、ドラフトから該当ルールを取得する。"""
    passed_numbers = []
    for match in re.finditer(r"##\s*ルール(\d+).*?\n\s*\*\*判定\*\*:\s*pass", validate_output, re.DOTALL):
        passed_numbers.append(int(match.group(1)))

    if not passed_numbers:
        return []

    rules = []
    sections = re.split(r"^## ルール\d+", draft_output, flags=re.MULTILINE)
    headers = re.findall(r"^## (ルール\d+.*)", draft_output, flags=re.MULTILINE)

    for i, (header, section) in enumerate(zip(headers, sections[1:]), 1):
        if i in passed_numbers:
            rules.append(f"## {header}\n{section.strip()}")

    return rules


async def main() -> None:
    config = load_config()
    norms_cfg = config["generate_norms"]
    interval = norms_cfg.get("interval_days", 30)

    if not check_interval(get_state_file(), interval):
        print(f"前回実行から{interval}日未経過です。スキップします。")
        return

    if not check_dependency(state_dir() / "distill-state.json"):
        print("distill が未実行です。スキップします。")
        return

    pd = permanent_dir()
    sd = structure_dir()

    if not pd.exists():
        print("04_Permanent/ が存在しません。")
        return

    # --- 入力の収集 ---
    all_permanent = sorted(pd.glob("*.md"))
    if not all_permanent:
        print("Permanent Notes がありません。")
        return

    # value-principle ノートを分離
    value_notes = []
    other_notes = []
    for f in all_permanent:
        content = f.read_text()
        if "value-principle" in content:
            value_notes.append(f)
        else:
            other_notes.append(f)

    print(f"value-principle ノート: {len(value_notes)} 件")
    print(f"その他の Permanent Notes: {len(other_notes)} 件")

    if not value_notes:
        print("value-principle ノートがありません。先に distill.py を実行してください。")
        return

    # Structure Notes + リンク先の Permanent Notes を収集
    struct_notes = sorted(sd.glob("*.md")) if sd.exists() else []
    linked_note_names: set[str] = set()
    for f in struct_notes:
        for link in extract_links(f.read_text()):
            linked_note_names.add(link)

    linked_permanent = [f for f in other_notes if f.stem in linked_note_names]
    print(f"Structure Notes: {len(struct_notes)} 件")
    print(f"リンク先 Permanent Notes: {len(linked_permanent)} 件")

    os.environ["CLAUDE_INVOKED_BY"] = "agent-memory-consolidation"

    # --- コンテキスト構築 ---
    context_parts = []

    context_parts.append("## value-principle ノート（最優先の根拠）\n")
    for f in value_notes:
        context_parts.append(f"### {f.stem}")
        context_parts.append(f.read_text())
        context_parts.append("")

    if struct_notes:
        context_parts.append("## Structure Notes\n")
        for f in struct_notes:
            context_parts.append(f"### {f.stem}")
            context_parts.append(f.read_text())
            context_parts.append("")

    if linked_permanent:
        context_parts.append("## 関連 Permanent Notes\n")
        for f in linked_permanent:
            context_parts.append(f"### {f.stem}")
            context_parts.append(f.read_text())
            context_parts.append("")

    context_parts.append("## 現行 CLAUDE.md\n")
    if CLAUDE_MD_PATH.exists():
        context_parts.append("```markdown")
        context_parts.append(CLAUDE_MD_PATH.read_text())
        context_parts.append("```")
    else:
        context_parts.append("（CLAUDE.md は存在しません）")

    context = "\n".join(context_parts)

    # --- Step 1: 生成 ---
    print("\nStep 1: 行動規範のドラフトを生成中...")
    generate_prompt = (prompts_dir() / "generate-norms.md").read_text()
    draft = await run_agent(generate_prompt, context, norms_cfg["max_turns"])

    if not draft.strip():
        print("ドラフトが生成されませんでした。")
        return

    print(f"  ドラフト生成完了（{len(draft)} 文字）")

    # --- Step 2: 検証 ---
    print("\nStep 2: 一般化チェックで検証中...")
    validate_prompt = (prompts_dir() / "validate-norms.md").read_text()

    # 検証コンテキスト: ドラフト + 根拠ノートの内容
    validate_context_parts = [
        "## 検証対象のドラフト\n",
        draft,
        "\n## 根拠となるノートの内容\n",
    ]
    for f in value_notes:
        validate_context_parts.append(f"### {f.stem}")
        validate_context_parts.append(f.read_text())
        validate_context_parts.append("")
    for f in linked_permanent:
        validate_context_parts.append(f"### {f.stem}")
        validate_context_parts.append(f.read_text())
        validate_context_parts.append("")

    validate_context = "\n".join(validate_context_parts)
    validate_result = await run_agent(
        validate_prompt, validate_context, norms_cfg.get("validate_max_turns", 10)
    )

    if not validate_result.strip():
        print("検証結果が得られませんでした。")
        return

    passed_rules = extract_passed_rules(validate_result, draft)
    print(f"  pass: {len(passed_rules)} 件")

    if not passed_rules:
        print("pass したルールがありません。CLAUDE.md の更新はスキップします。")
        state = load_state()
        state["last_run"] = datetime.now().isoformat()
        state["result"] = "no_rules_passed"
        save_state(state)
        return

    # --- Step 3: 書き込み ---
    print("\nStep 3: CLAUDE.md に書き込み中...")

    from claude_agent_sdk import ClaudeAgentOptions, query

    write_context_parts = [
        "以下の検証済みルールをグローバル CLAUDE.md に反映してください。\n",
        "## 検証済みルール\n",
    ]
    for rule in passed_rules:
        write_context_parts.append(rule)
        write_context_parts.append("")

    write_context_parts.append(f"\n## 対象ファイル\n\n`{CLAUDE_MD_PATH}`\n")
    write_context_parts.append("## 指示\n")
    write_context_parts.append("- 各ルールの **操作** (add/modify/merge/delete) に従ってください")
    write_context_parts.append("- add: 指定セクションにルールを追加")
    write_context_parts.append("- modify: 対象の既存ルールの文言を置き換え")
    write_context_parts.append("- merge: 複数の既存ルールを統合")
    write_context_parts.append("- delete: 対象の既存ルールを削除")
    write_context_parts.append("- 根拠ノートの情報は CLAUDE.md に記載しない（ノイズになるため）")
    write_context_parts.append("- 既存の構造（セクション分け）を維持してください")

    write_context = "\n".join(write_context_parts)

    options = ClaudeAgentOptions(
        system_prompt="あなたは CLAUDE.md の編集者です。指示に従って CLAUDE.md を編集してください。",
        allowed_tools=["Read", "Edit"],
        permission_mode="acceptEdits",
        cwd=str(Path.home()),
        max_turns=norms_cfg["max_turns"],
        env={"CLAUDECODE": ""},
    )

    async for message in query(prompt=write_context, options=options):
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

    # --- 状態を保存 ---
    state = load_state()
    state["last_run"] = datetime.now().isoformat()
    state["result"] = f"{len(passed_rules)} rules applied"
    save_state(state)

    print("\n完了。状態を更新しました。")


def entry():
    asyncio.run(main())


if __name__ == "__main__":
    entry()
