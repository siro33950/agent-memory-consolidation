#!/usr/bin/env python3
"""ハーネス改善提案を対話的に確認して適用する。

Usage:
    uv run python scripts/apply.py data/proposals/2026-04/
"""

import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

CLAUDE_MD_PATH = Path.home() / ".claude" / "CLAUDE.md"
SETTINGS_PATH = Path.home() / ".claude" / "settings.json"
SKILLS_DIR = Path.home() / ".claude" / "skills"
BACKUP_DIR = Path.home() / ".claude" / "backups"

AUTO_SECTION_HEADER = "## 自動生成セクション（agent-memory-consolidation）"


def backup_current() -> Path:
    """現行ハーネスのバックアップを作成する。"""
    ts = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    backup_path = BACKUP_DIR / ts
    backup_path.mkdir(parents=True, exist_ok=True)

    if CLAUDE_MD_PATH.exists():
        shutil.copy2(CLAUDE_MD_PATH, backup_path / "CLAUDE.md")
    if SETTINGS_PATH.exists():
        shutil.copy2(SETTINGS_PATH, backup_path / "settings.json")
    if SKILLS_DIR.exists():
        skills_backup = backup_path / "skills"
        skills_backup.mkdir()
        for sf in SKILLS_DIR.glob("*.md"):
            shutil.copy2(sf, skills_backup / sf.name)

    print(f"バックアップを作成しました: {backup_path}")
    return backup_path


def parse_proposals(proposal_path: Path) -> list[dict]:
    """提案ファイルをパースして個別の提案に分割する。"""
    text = proposal_path.read_text()

    proposals = []
    sections = re.split(r"^## 提案\d+", text, flags=re.MULTILINE)

    for section in sections[1:]:
        proposal = {"raw": section.strip()}

        title_match = re.match(r":\s*(.+)", section)
        proposal["title"] = title_match.group(1).strip() if title_match else "（タイトル不明）"

        kind_match = re.search(r"\*\*種別\*\*:\s*(.+)", section)
        proposal["kind"] = kind_match.group(1).strip() if kind_match else "不明"

        conf_match = re.search(r"\*\*confidence\*\*:\s*(.+)", section)
        proposal["confidence"] = conf_match.group(1).strip() if conf_match else "不明"

        code_blocks = re.findall(r"```[\w]*\n(.*?)```", section, re.DOTALL)
        proposal["code_blocks"] = code_blocks

        proposals.append(proposal)

    return proposals


def apply_claude_md(content: str) -> None:
    """CLAUDE.md の自動生成セクションに追記する。"""
    if not CLAUDE_MD_PATH.exists():
        CLAUDE_MD_PATH.write_text(f"\n{AUTO_SECTION_HEADER}\n\n{content}\n")
        return

    current = CLAUDE_MD_PATH.read_text()

    if AUTO_SECTION_HEADER in current:
        current = current.rstrip() + "\n\n" + content + "\n"
    else:
        current = current.rstrip() + f"\n\n{AUTO_SECTION_HEADER}\n\n{content}\n"

    CLAUDE_MD_PATH.write_text(current)
    print("  → CLAUDE.md を更新しました")


def apply_skill(name: str, content: str) -> None:
    """Skills ディレクトリにファイルを追加する。"""
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    skill_file = SKILLS_DIR / name
    skill_file.write_text(content)
    print(f"  → {skill_file} を作成しました")


def apply_hook(hook_event: str, hook_config: dict) -> None:
    """settings.json に hook を追加する。"""
    settings = json.loads(SETTINGS_PATH.read_text())
    hooks = settings.setdefault("hooks", {})

    if hook_event not in hooks:
        hooks[hook_event] = []

    hooks[hook_event].append(hook_config)
    SETTINGS_PATH.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    print(f"  → settings.json に {hook_event} hook を追加しました")


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: uv run python scripts/apply.py <proposals_dir>")
        sys.exit(1)

    proposals_dir = Path(sys.argv[1])
    proposal_file = proposals_dir / "proposal.md"

    if not proposal_file.exists():
        print(f"提案ファイルが見つかりません: {proposal_file}")
        sys.exit(1)

    proposals = parse_proposals(proposal_file)

    if not proposals:
        print("提案が見つかりませんでした。")
        return

    print(f"\n{len(proposals)} 件の提案があります。\n")

    approved = []
    for i, p in enumerate(proposals, 1):
        print(f"--- 提案{i}: {p['title']} ---")
        print(f"種別: {p['kind']}")
        print(f"confidence: {p['confidence']}")
        print()
        print(p["raw"][:500])
        if len(p["raw"]) > 500:
            print("...")
        print()

        answer = input("適用しますか？ (y/n/q): ").strip().lower()
        if answer == "q":
            break
        if answer == "y":
            approved.append(p)
        print()

    if not approved:
        print("適用する提案がありません。")
        return

    backup_current()

    for p in approved:
        print(f"\n適用中: {p['title']}")
        kind = p["kind"].lower()

        if "claude.md" in kind:
            if p["code_blocks"]:
                apply_claude_md(p["code_blocks"][0])
            else:
                print("  → 変更内容のコードブロックが見つかりません。スキップします。")
        elif "skill" in kind:
            if p["code_blocks"]:
                name = re.sub(r"[^a-z0-9\-]", "", p["title"].lower().replace(" ", "-")) + ".md"
                apply_skill(name, p["code_blocks"][0])
            else:
                print("  → Skill の内容が見つかりません。スキップします。")
        elif "hook" in kind:
            print("  → Hook の適用は手動で行ってください。変更内容:")
            for cb in p["code_blocks"]:
                print(cb)
        else:
            print(f"  → 種別「{p['kind']}」の自動適用は未対応です。手動で適用してください。")

    print("\n適用完了。")


if __name__ == "__main__":
    main()
