#!/usr/bin/env python3
"""ハーネス改善提案の表示と状態管理。

適用はClaude自身がEditツールで行い、このスクリプトは提案の表示と状態記録のみを担当する。

Usage:
    python3 scripts/apply.py <proposals_dir> --count          未処理の提案数を表示
    python3 scripts/apply.py <proposals_dir> --show-next      次の未処理提案をJSON出力
    python3 scripts/apply.py <proposals_dir> --done <n>       提案nを処理済みとして記録
    python3 scripts/apply.py <proposals_dir> --skip <n>       提案nをスキップとして記録
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path


def _state_path(proposals_dir: Path) -> Path:
    return proposals_dir / ".apply-state.json"


def _load_state(proposals_dir: Path) -> dict:
    path = _state_path(proposals_dir)
    if path.exists():
        return json.loads(path.read_text())
    return {}


def _save_state(proposals_dir: Path, state: dict) -> None:
    _state_path(proposals_dir).write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    )


def parse_proposals(proposal_path: Path) -> list[dict]:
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

        scope_match = re.search(r"\*\*スコープ\*\*:\s*(.+)", section)
        proposal["scope"] = scope_match.group(1).strip() if scope_match else "global"

        proposals.append(proposal)

    return proposals


def get_pending_indices(proposals: list[dict], state: dict) -> list[int]:
    return [i for i in range(len(proposals)) if str(i + 1) not in state]


def main() -> None:
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    proposals_dir = Path(sys.argv[1])
    proposal_file = proposals_dir / "proposal.md"
    command = sys.argv[2]

    if not proposal_file.exists():
        print(f"提案ファイルが見つかりません: {proposal_file}")
        sys.exit(1)

    proposals = parse_proposals(proposal_file)
    state = _load_state(proposals_dir)

    if command == "--count":
        pending = get_pending_indices(proposals, state)
        print(json.dumps({
            "total": len(proposals),
            "pending": len(pending),
        }, ensure_ascii=False))

    elif command == "--show-next":
        pending = get_pending_indices(proposals, state)
        if not pending:
            print(json.dumps({"done": True}, ensure_ascii=False))
        else:
            idx = pending[0]
            p = proposals[idx]
            print(json.dumps({
                "number": idx + 1,
                "total": len(proposals),
                "pending": len(pending),
                "title": p["title"],
                "kind": p["kind"],
                "scope": p["scope"],
                "confidence": p["confidence"],
                "raw": p["raw"],
            }, ensure_ascii=False, indent=2))

    elif command == "--done":
        if len(sys.argv) < 4:
            print("提案番号を指定してください (1-indexed)")
            sys.exit(1)
        n = sys.argv[3]
        idx = int(n) - 1
        if idx < 0 or idx >= len(proposals):
            print(f"提案番号が範囲外です: {n} (1-{len(proposals)})")
            sys.exit(1)

        state[n] = {"status": "done", "at": datetime.now().isoformat()}
        _save_state(proposals_dir, state)
        print(f"提案{n}を処理済みとして記録しました")

    elif command == "--skip":
        if len(sys.argv) < 4:
            print("提案番号を指定してください (1-indexed)")
            sys.exit(1)
        n = sys.argv[3]
        idx = int(n) - 1
        if idx < 0 or idx >= len(proposals):
            print(f"提案番号が範囲外です: {n} (1-{len(proposals)})")
            sys.exit(1)

        state[n] = {"status": "skipped", "at": datetime.now().isoformat()}
        _save_state(proposals_dir, state)
        print(f"提案{n}をスキップしました")

    else:
        print(f"不明なコマンド: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
