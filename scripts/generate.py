#!/usr/bin/env python3
"""Structure Notes + Permanent Notes → ハーネス改善提案を生成する。

Usage:
    uv run python scripts/generate.py
"""

import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import load_config, prompts_dir, slipbox_dir, vault_root

CLAUDE_MD_PATH = Path.home() / ".claude" / "CLAUDE.md"
SETTINGS_PATH = Path.home() / ".claude" / "settings.json"
SKILLS_DIR = Path.home() / ".claude" / "skills"


def read_current_harness() -> str:
    parts = ["## 現行ハーネス\n"]

    if CLAUDE_MD_PATH.exists():
        parts.append("### CLAUDE.md")
        parts.append("```markdown")
        parts.append(CLAUDE_MD_PATH.read_text())
        parts.append("```\n")

    if SETTINGS_PATH.exists():
        parts.append("### settings.json（hooks部分）")
        import json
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


async def main() -> None:
    sd = slipbox_dir()
    if not sd.exists():
        print("08_Slipbox/ が存在しません。")
        return

    struct_notes = sorted(sd.glob("struct-*.md"))
    permanent = sorted(
        f for f in sd.glob("*.md")
        if not f.name.startswith("lit-") and not f.name.startswith("struct-")
    )

    if not permanent:
        print("Permanent Notes がありません。先に consolidate.py を実行してください。")
        return

    print(f"Structure Notes: {len(struct_notes)} 件")
    print(f"Permanent Notes: {len(permanent)} 件")

    os.environ["CLAUDE_INVOKED_BY"] = "agent-memory-consolidation"

    generate_prompt = (prompts_dir() / "generate.md").read_text()
    config = load_config()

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

    context = "\n".join(context_parts)

    from claude_agent_sdk import ClaudeAgentOptions, query

    options = ClaudeAgentOptions(
        system_prompt=generate_prompt,
        allowed_tools=[],
        max_turns=config["generate"]["max_turns"],
        env={"CLAUDECODE": ""},
    )

    result_text = ""
    async for message in query(prompt=context, options=options):
        msg = getattr(message, "message", None)
        if msg is None:
            continue
        content = getattr(msg, "content", None)
        if content is None:
            continue
        if isinstance(content, str):
            result_text += content
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    result_text += block.get("text", "")
                elif hasattr(block, "type") and block.type == "text":
                    result_text += block.text

    if not result_text.strip():
        print("提案が生成されませんでした。")
        return

    now = datetime.now()
    proposals_dir = Path(__file__).parent.parent / "data" / "proposals" / now.strftime("%Y-%m")
    proposals_dir.mkdir(parents=True, exist_ok=True)

    proposal_file = proposals_dir / "proposal.md"
    proposal_file.write_text(result_text)

    print(f"\n提案を {proposal_file} に出力しました。")
    print("適用するには: uv run python scripts/apply.py " + str(proposals_dir))


if __name__ == "__main__":
    asyncio.run(main())
