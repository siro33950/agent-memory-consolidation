#!/usr/bin/env python3
"""SessionStart hook: 自動 consolidate/structure/generate + 直近ノートのコンテキスト注入。"""

import hashlib
import json
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

PROJECT_ROOT = Path(__file__).parent.parent
VENV_PYTHON = PROJECT_ROOT / ".venv" / "bin" / "python"
LOG_DIR = PROJECT_ROOT / "data" / "logs"


def _should_consolidate(state_dir: Path, daily_dir: Path) -> bool:
    sf = state_dir / "consolidate-state.json"
    if not sf.exists():
        return daily_dir.exists() and any(daily_dir.glob("*.md"))

    try:
        state = json.loads(sf.read_text())
    except (json.JSONDecodeError, OSError):
        return True

    last_run = state.get("last_run")
    if not last_run:
        return True

    if last_run[:10] == date.today().isoformat():
        return False

    if not daily_dir.exists():
        return False

    processed = state.get("processed", {})
    for f in daily_dir.glob("*.md"):
        h = hashlib.sha256(f.read_bytes()).hexdigest()[:16]
        if processed.get(f.name) != h:
            return True

    return False


def _should_structure(state_dir: Path, permanent: Path, interval_days: int) -> bool:
    sf = state_dir / "structure-state.json"

    if sf.exists():
        try:
            state = json.loads(sf.read_text())
        except (json.JSONDecodeError, OSError):
            state = {}
    else:
        state = {}

    last_run = state.get("last_run")
    if last_run:
        elapsed = (datetime.now() - datetime.fromisoformat(last_run)).days
        if elapsed < interval_days:
            return False

    if not permanent.exists():
        return False

    return len(list(permanent.glob("*.md"))) >= 3


def _should_distill(state_dir: Path, structure: Path, interval_days: int) -> bool:
    sf = state_dir / "distill-state.json"

    if sf.exists():
        try:
            state = json.loads(sf.read_text())
        except (json.JSONDecodeError, OSError):
            state = {}
    else:
        state = {}

    last_run = state.get("last_run")
    if last_run:
        elapsed = (datetime.now() - datetime.fromisoformat(last_run)).days
        if elapsed < interval_days:
            return False

    # structure が実行されなければ distill も実行しない
    struct_sf = state_dir / "structure-state.json"
    if not struct_sf.exists():
        return False

    if not structure.exists():
        return False

    return any(structure.glob("*.md"))


def _should_generate_norms(state_dir: Path, permanent: Path, interval_days: int) -> bool:
    sf = state_dir / "generate-norms-state.json"

    if sf.exists():
        try:
            state = json.loads(sf.read_text())
        except (json.JSONDecodeError, OSError):
            state = {}
    else:
        state = {}

    last_run = state.get("last_run")
    if last_run:
        elapsed = (datetime.now() - datetime.fromisoformat(last_run)).days
        if elapsed < interval_days:
            return False

    # distill が実行されていなければスキップ
    distill_sf = state_dir / "distill-state.json"
    if not distill_sf.exists():
        return False

    if not permanent.exists():
        return False

    # value-principle ノートが存在するか確認
    for f in permanent.glob("*.md"):
        if "value-principle" in f.read_text():
            return True

    return False


def _should_generate(state_dir: Path, structure: Path, interval_days: int) -> bool:
    sf = state_dir / "generate-state.json"

    if sf.exists():
        try:
            state = json.loads(sf.read_text())
        except (json.JSONDecodeError, OSError):
            state = {}
    else:
        state = {}

    last_run = state.get("last_run")
    if last_run:
        elapsed = (datetime.now() - datetime.fromisoformat(last_run)).days
        if elapsed < interval_days:
            return False

    if not structure.exists():
        return False

    return any(structure.glob("*.md"))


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


def _launch_bg(script: str, log_name: str) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / f"{log_name}-{date.today().isoformat()}.log"
    with open(log_file, "a") as lf:
        subprocess.Popen(
            [str(VENV_PYTHON), str(PROJECT_ROOT / "scripts" / script)],
            stdout=lf,
            stderr=lf,
            start_new_session=True,
        )


try:
    from src.config import daily_dir, load_config, permanent_dir, structure_dir, state_dir
    from src.safety import check_recursion

    check_recursion()

    config = load_config()

    # --- Auto-trigger: consolidate / structure / generate ---
    _sd = state_dir()
    _dd = daily_dir()
    pd = permanent_dir()
    strd = structure_dir()

    if _should_consolidate(_sd, _dd):
        _launch_bg("consolidate.py", "consolidate")

    struct_interval = config.get("structure", {}).get("interval_days", 7)
    if _should_structure(_sd, pd, struct_interval):
        _launch_bg("structure.py", "structure")

    distill_interval = config.get("distill", {}).get("interval_days", 7)
    if _should_distill(_sd, strd, distill_interval):
        _launch_bg("distill.py", "distill")

    norms_interval = config.get("generate_norms", {}).get("interval_days", 30)
    if _should_generate_norms(_sd, pd, norms_interval):
        _launch_bg("generate_norms.py", "generate-norms")

    gen_interval = config.get("generate", {}).get("interval_days", 30)
    if _should_generate(_sd, strd, gen_interval):
        _launch_bg("generate.py", "generate")

    # --- Knowledge injection ---
    start_cfg = config["session_start"]
    recent_days = start_cfg["recent_days"]
    max_chars = start_cfg["max_context_chars"]
    inject_tags = set(start_cfg.get("inject_tags", ["friction", "preference"]))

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
