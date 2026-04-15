#!/usr/bin/env python3
"""SessionStart hook: 直近ノートのコンテキスト注入 + 未適用提案の通知。"""

import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

PROJECT_ROOT = Path(__file__).parent.parent


def _find_unapplied_proposals() -> list[str]:
    """未処理の提案が残っているディレクトリ名を返す。"""
    proposals_root = PROJECT_ROOT / "data" / "proposals"
    if not proposals_root.exists():
        return []

    unapplied = []
    for d in sorted(proposals_root.iterdir()):
        if not d.is_dir():
            continue
        proposal = d / "proposal.md"
        if not proposal.exists():
            continue
        state_file = d / ".apply-state.json"
        if not state_file.exists():
            unapplied.append(d.name)
            continue
        state = json.loads(state_file.read_text())
        text = proposal.read_text()
        total = len(re.split(r"^## 提案\d+", text, flags=re.MULTILINE)) - 1
        if len(state) < total:
            unapplied.append(d.name)
    return unapplied


try:
    from src.config import daily_dir, load_config
    from src.safety import check_recursion

    check_recursion()

    config = load_config()

    # --- Knowledge injection ---
    start_cfg = config["session_start"]
    recent_days = start_cfg["recent_days"]
    max_chars = start_cfg["max_context_chars"]
    inject_tags = set(start_cfg.get("inject_tags", ["friction", "preference"]))

    _dd = daily_dir()

    # Daily Notes から直近のタグ付き気づきを抽出
    cutoff = datetime.now() - timedelta(days=recent_days)
    cutoff_str = cutoff.strftime("%Y-%m-%d")

    notices: list[dict] = []
    for f in sorted(_dd.glob("*.md")):
        # ファイル名が YYYY-MM-DD.md 形式
        if f.stem < cutoff_str:
            continue
        for line in f.read_text().splitlines():
            stripped = line.strip()
            for tag in inject_tags:
                marker = f"#{tag}"
                if marker in stripped:
                    text = stripped
                    # タグを除去して本文だけ残す
                    text = text.replace(marker, "").strip()
                    # 先頭の "- " を除去
                    if text.startswith("- "):
                        text = text[2:]
                    if text:
                        notices.append({"tag": tag, "date": f.stem, "text": text})

    parts = []

    # 未適用提案の通知
    unapplied = _find_unapplied_proposals()
    if unapplied:
        project_root = Path(__file__).resolve().parent.parent
        parts.append("### 未適用のハーネス改善提案\n")
        parts.append("以下の未適用提案があります。AskUserQuestion ツールでハーネス改善の検討を始めるか確認してください（選択肢: 「始める」「後で」）。「始める」が選ばれたら、`apply.py --show-next` で未処理の提案を1件ずつ表示し、内容をユーザーに提示してください。各提案について AskUserQuestion で方針を確認してください（選択肢: 「適用する」「方針を相談して適用」「スキップ」「中断」）。適用する場合はClaude自身がEditツールでファイルを編集し、`--done <n>` で記録してください。スキップは `--skip <n>`。scope が project-specific の提案は、適用先パスを AskUserQuestion で確認してください。\n")
        for month in unapplied:
            parts.append(f"- `{project_root}/data/proposals/{month}/proposal.md`")
            parts.append(f"  - 適用コマンド: `python3 {project_root}/scripts/apply.py {project_root}/data/proposals/{month}/`")
        parts.append("")

    if notices:
        tag_sections = {
            "friction": "### 直近の摩擦（繰り返さないこと）",
            "gap": "### 行動と結果のずれ",
            "satisfaction": "### うまくいったこと（続けること）",
            "judgment": "### 判断とその理由",
            "pattern": "### 繰り返されるパターン",
        }

        for tag, header in tag_sections.items():
            tagged = [n for n in notices if n["tag"] == tag]
            if tagged:
                parts.append(f"{header}\n")
                for n in tagged:
                    parts.append(f"- [{n['date']}] {n['text']}")
                parts.append("")

    if not parts:
        sys.exit(0)

    context = "\n".join(parts)

    if len(context) > max_chars:
        context = context[:max_chars]
        last_newline = context.rfind("\n")
        if last_newline > max_chars - 200:
            context = context[:last_newline]

    output = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": context,
        }
    }

    print(json.dumps(output, ensure_ascii=False))

except Exception:
    pass

sys.exit(0)
