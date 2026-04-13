#!/usr/bin/env python3
"""SessionStart hook: 直近のノートをコンテキストとして注入する。"""

import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from src.config import load_config, slipbox_dir
    from src.safety import check_recursion

    check_recursion()

    config = load_config()
    start_cfg = config["session_start"]
    recent_days = start_cfg["recent_days"]
    max_chars = start_cfg["max_context_chars"]

    sd = slipbox_dir()
    if not sd.exists():
        sys.exit(0)

    cutoff = datetime.now() - timedelta(days=recent_days)
    cutoff_str = cutoff.strftime("%Y-%m-%d")

    recent_notes = []
    struct_notes = []

    for f in sorted(sd.glob("*.md")):
        content = f.read_text()

        frontmatter_match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
        if not frontmatter_match:
            continue

        fm = frontmatter_match.group(1)

        date_match = re.search(r"(?:updated|created):\s*(\d{4}-\d{2}-\d{2})", fm)
        if not date_match:
            continue

        note_date = date_match.group(1)

        if f.name.startswith("struct-"):
            struct_notes.append((f.stem, content))
        elif note_date >= cutoff_str:
            recent_notes.append((f.stem, content))

    if not recent_notes and not struct_notes:
        sys.exit(0)

    parts = ["## 過去のセッションからの知見\n"]

    if struct_notes:
        parts.append("### テーマ索引\n")
        for name, content in struct_notes:
            parts.append(f"#### {name}")
            parts.append(content)
            parts.append("")

    if recent_notes:
        parts.append(f"### 直近 {recent_days} 日のノート\n")
        for name, content in recent_notes:
            parts.append(f"#### {name}")
            parts.append(content)
            parts.append("")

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
