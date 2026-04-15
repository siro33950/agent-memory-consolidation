#!/usr/bin/env python3
"""Structure Notes + Permanent Notes → ハーネス改善提案を生成する。

Structure Notes が存在する場合、2段階フィルタリングで関連ノートのみを選別する:
  Step 1: 軽量 Agent が Structure Notes からハーネス改善に関連するテーマを選択
  Step 2: 選ばれた Structure Notes の [[xxx]] リンクから Permanent Notes を特定

Usage:
    uv run python scripts/generate.py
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
from src.schedule import check_interval

CLAUDE_MD_PATH = Path.home() / ".claude" / "CLAUDE.md"
SETTINGS_PATH = Path.home() / ".claude" / "settings.json"
SKILLS_DIR = Path.home() / ".claude" / "skills"

FILTER_SYSTEM_PROMPT = """\
あなたはAIエージェント（Claude）のハーネス（プロジェクト CLAUDE.md / Hooks / Skills）改善に関連するテーマを選別するフィルタです。

注意: グローバル CLAUDE.md の行動規範は別パイプライン（generate-norms）が担当します。ここでは対象外です。

以下の Structure Notes（テーマ索引）が与えられます。各 Structure Note はテーマごとに Permanent Notes へのリンクを含みます。

ハーネス改善に関連するテーマを選んでください。関連するとは:
- 繰り返し作業の自動化の候補
- プロジェクト固有の技術的制約・ワークフロー
- AI活用開発に関する教訓

技術固有の知見のみを含むテーマ（特定言語のパターン、インフラ設定等）は除外してください。
ただし、開発プロセスやワークフローに関する知見を含むテーマは、技術テーマであっても選んでください。

選んだ Structure Note のファイル名（拡張子なし）を1行1つ、他に何も含めずに出力してください。
該当なしの場合は NONE とだけ出力してください。"""


def read_current_harness() -> str:
    parts = ["## 現行ハーネス\n"]

    if CLAUDE_MD_PATH.exists():
        parts.append("### 参考: グローバル行動規範（提案対象外）")
        parts.append("```markdown")
        parts.append(CLAUDE_MD_PATH.read_text())
        parts.append("```\n")

    if SETTINGS_PATH.exists():
        parts.append("### settings.json（hooks部分）")
        settings = json.loads(SETTINGS_PATH.read_text())
        hooks = settings.get("hooks", {})
        parts.append("```json")
        parts.append(json.dumps(hooks, indent=2, ensure_ascii=False))
        parts.append("```\n")

    if SKILLS_DIR.exists():
        skill_files = sorted(SKILLS_DIR.glob("*.md"))
        if skill_files:
            parts.append("### Skills")
            for sf in skill_files:
                parts.append(f"#### {sf.name}")
                parts.append("```markdown")
                parts.append(sf.read_text())
                parts.append("```")
            parts.append("")

    return "\n".join(parts)


def extract_links(content: str) -> list[str]:
    """Markdown 内の [[xxx]] リンクからノート名を抽出する。"""
    return re.findall(r"\[\[([^\]]+)\]\]", content)


def get_state_file() -> Path:
    return state_dir() / "generate-state.json"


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


async def filter_themes(struct_notes: list[Path], config: dict) -> list[str]:
    """Step 1: 軽量 Agent で関連テーマを選別する。選ばれた struct ファイル名を返す。"""
    from claude_agent_sdk import ClaudeAgentOptions, query

    context_parts = ["以下の Structure Notes からハーネス改善に関連するテーマを選んでください。\n"]
    for f in struct_notes:
        context_parts.append(f"### {f.stem}")
        context_parts.append(f.read_text())
        context_parts.append("")

    context = "\n".join(context_parts)

    filter_max_turns = config.get("generate", {}).get("filter_max_turns", 2)

    options = ClaudeAgentOptions(
        system_prompt=FILTER_SYSTEM_PROMPT,
        allowed_tools=[],
        max_turns=filter_max_turns,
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

    if not result_text.strip() or result_text.strip() == "NONE":
        return []

    selected = []
    for line in result_text.strip().splitlines():
        name = line.strip()
        if name:
            selected.append(name)
    return selected


async def main() -> None:
    config = load_config()
    interval = config.get("generate", {}).get("interval_days", 30)
    if not check_interval(get_state_file(), interval):
        print(f"前回実行から{interval}日未経過です。スキップします。")
        return

    sd = structure_dir()
    pd = permanent_dir()
    if not pd.exists():
        print("04_Permanent/ が存在しません。")
        return

    struct_notes = sorted(sd.glob("*.md")) if sd.exists() else []
    permanent = sorted(pd.glob("*.md"))

    if not permanent:
        print("Permanent Notes がありません。先に consolidate.py を実行してください。")
        return

    print(f"Structure Notes: {len(struct_notes)} 件")
    print(f"Permanent Notes: {len(permanent)} 件")

    os.environ["CLAUDE_INVOKED_BY"] = "agent-memory-consolidation"

    generate_prompt = (prompts_dir() / "generate.md").read_text()

    # --- 2段階フィルタリング ---
    harness_relevant_notes: list[str] = []

    if struct_notes:
        print("\nStep 1: Structure Notes からハーネス関連テーマを選別中...")
        selected_themes = await filter_themes(struct_notes, config)

        if selected_themes:
            print(f"  選択されたテーマ: {selected_themes}")

            # Step 2: 選ばれた Structure Notes から [[xxx]] リンクを抽出
            linked_note_names: set[str] = set()
            selected_struct_contents: list[tuple[str, str]] = []

            for theme_name in selected_themes:
                stem = theme_name.removesuffix(".md")
                struct_file = sd / f"{stem}.md"
                if struct_file.exists():
                    content = struct_file.read_text()
                    selected_struct_contents.append((stem, content))
                    for link in extract_links(content):
                        linked_note_names.add(link)

            # リンク先の Permanent Notes のみを読み込み
            filtered_permanent = [
                f for f in permanent if f.stem in linked_note_names
            ]

            harness_relevant_notes = [f.stem for f in filtered_permanent]
            print(f"  関連 Permanent Notes: {len(filtered_permanent)} / {len(permanent)} 件")

            context_parts = []
            context_parts.append("## Structure Notes（選別済みテーマ）\n")
            for stem, content in selected_struct_contents:
                context_parts.append(f"### {stem}")
                context_parts.append(content)
                context_parts.append("")

            context_parts.append("## Permanent Notes（テーマに関連するもののみ）\n")
            for f in filtered_permanent:
                context_parts.append(f"### {f.stem}")
                context_parts.append(f.read_text())
                context_parts.append("")

            context_parts.append(read_current_harness())
            context = "\n".join(context_parts)
        else:
            print("  ハーネス関連テーマが見つかりません。全件読み込みにフォールバックします。")
            context = _build_full_context(struct_notes, permanent)
            harness_relevant_notes = [f.stem for f in permanent]
    else:
        # Structure Notes なし: フォールバック（既存動作）
        print("\nStructure Notes がありません。全件読み込みます。")
        context = _build_full_context(struct_notes, permanent)
        harness_relevant_notes = [f.stem for f in permanent]

    # --- Agent で提案を生成 ---
    print("\nStep 2: ハーネス改善提案を生成中...")

    from claude_agent_sdk import ClaudeAgentOptions, query

    options = ClaudeAgentOptions(
        system_prompt=generate_prompt,
        allowed_tools=[],
        max_turns=config["generate"]["max_turns"],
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

    if not result_text.strip():
        print("提案が生成されませんでした。")
        return

    now = datetime.now()
    proposals_dir = Path(__file__).parent.parent / "data" / "proposals" / now.strftime("%Y-%m")
    proposals_dir.mkdir(parents=True, exist_ok=True)

    proposal_file = proposals_dir / "proposal.md"
    proposal_file.write_text(result_text)

    # --- 状態を保存 ---
    state = load_state()
    state["last_run"] = now.isoformat()
    state["harness_relevant_notes"] = harness_relevant_notes
    save_state(state)

    print(f"\n提案を {proposal_file} に出力しました。")
    print("適用するには: uv run python scripts/apply.py " + str(proposals_dir))


def _build_full_context(struct_notes: list[Path], permanent: list[Path]) -> str:
    """フォールバック用: 全件読み込みのコンテキストを構築する。"""
    context_parts = []

    if struct_notes:
        context_parts.append("## Structure Notes（ナビゲーション）\n")
        for f in struct_notes:
            context_parts.append(f"### {f.stem}")
            context_parts.append(f.read_text())
            context_parts.append("")

    context_parts.append("## Permanent Notes\n")
    for f in permanent:
        context_parts.append(f"### {f.stem}")
        context_parts.append(f.read_text())
        context_parts.append("")

    context_parts.append(read_current_harness())
    return "\n".join(context_parts)


def entry():
    asyncio.run(main())


if __name__ == "__main__":
    entry()
