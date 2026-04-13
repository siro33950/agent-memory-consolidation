import json
from pathlib import Path


def extract_conversation(
    transcript_path: str | Path,
    max_turns: int,
    max_chars: int,
) -> tuple[str, int]:
    """JSONL トランスクリプトから会話を抽出し Markdown に変換する。

    Returns:
        (markdown_text, turn_count)
    """
    turns: list[dict] = []

    with open(transcript_path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue

            entry_type = entry.get("type")
            if entry_type == "user":
                content = _extract_user_content(entry)
                if content:
                    turns.append({"role": "user", "content": content})
            elif entry_type == "assistant":
                content = _extract_assistant_content(entry)
                if content:
                    if turns and turns[-1]["role"] == "assistant":
                        turns[-1]["content"] += "\n" + content
                    else:
                        turns.append({"role": "assistant", "content": content})

    recent = turns[-max_turns:]
    turn_count = len(recent)

    lines: list[str] = []
    for turn in recent:
        if turn["role"] == "user":
            lines.append(f"### ユーザー\n{turn['content']}")
        else:
            lines.append(f"### Claude\n{turn['content']}")

    text = "\n\n".join(lines)

    if len(text) > max_chars:
        text = text[-max_chars:]
        newline_pos = text.find("\n")
        if newline_pos != -1 and newline_pos < 200:
            text = text[newline_pos + 1 :]

    return text, turn_count


def _extract_user_content(entry: dict) -> str:
    message = entry.get("message", {})
    content = message.get("content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "\n".join(parts)
    return ""


def _extract_assistant_content(entry: dict) -> str:
    message = entry.get("message", {})
    content = message.get("content", [])
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "\n".join(parts)
    return ""
