# agent-memory-consolidation

Claude Code のセッション経験を自動的に長期記憶に固定化し、価値観を蒸留し、行動規範を制定するシステム。

## 構想

神経科学における**記憶の固定化（consolidation）** をメタファーとしている。

- セッション中の会話（短期記憶）は時間とともに失われる
- 固定化プロセスを経て、構造化された知識（長期記憶）に変換される
- 知識の横断的分析から、通底する価値観・原則が蒸留される
- 価値観に基づいてエージェントの行動規範を制定する

知識管理には **Zettelkasten** の方法論を採用し、**Obsidian Vault** と連携する。

```
セッション → Fleeting Notes（自動・セッションごと）
                  ↓
外部学習 → Literature Notes（手動・随時）
                  ↓
         Permanent Notes（自動・日次）
                  ↓
         Structure Notes（自動・週次）
                  ↓
         Value Principles（自動・週次）
                  ↓
         ┌───────────────────┬────────────────────┐
         ↓                   ↓                    ↓
  行動規範 → CLAUDE.md   プロジェクトルール    自動化提案
  （自動・月次）         → project CLAUDE.md   → Hooks / Skills
                         （提案 → 適用）       （提案 → 適用）
```

## できること

### 自動（Hook）

- **セッション終了時** — 会話から気づき（ずれ、判断、摩擦、満足、パターン）を抽出し、Daily Notes に追記
- **コンテキスト圧縮前** — 同上（長時間セッションでの情報ロスを防止）
- **セッション開始時** — Daily Notes から直近の気づきを抽出してコンテキスト注入。未適用の改善提案があれば通知

### 自動（セッション開始時トリガー）

- **consolidate** — 未処理の Daily Notes があればバックグラウンドで Permanent Notes を生成
- **structure** — 週次で Permanent Notes をテーマ別に整理
- **distill** — 週次で Structure Notes + Permanent Notes から価値基準を抽出
- **generate-norms** — 月次で価値基準 + 知見から行動規範を生成・検証・グローバル CLAUDE.md に自動反映
- **generate-harness** — 月次で Hooks / Skills / プロジェクト CLAUDE.md の改善提案を生成

### 手動（スクリプト）

- **consolidate** — Fleeting / Literature Notes から Permanent Notes（アトミックな知見）を生成
- **structure** — Permanent Notes をテーマ別に整理した Structure Notes を生成
- **distill** — Structure Notes + Permanent Notes を横断して価値基準を抽出
- **generate-norms** — 価値基準 + 知見から行動規範を生成・検証し、グローバル CLAUDE.md に自動書き込み（3段階: 生成 → 一般化チェック → 書き込み）
- **generate-harness** — 蓄積された知見から Hooks / Skills / プロジェクト CLAUDE.md の改善を提案（2段階フィルタ）
- **apply** — 提案の表示と状態管理。適用は Claude が Edit ツールで直接行う

## パイプライン

```
flush → consolidate → structure → distill → generate-norms  → CLAUDE.md（自動）
                                          → generate-harness → proposal → apply
```

- **flush**: SessionEnd / PreCompact hook で Daily Notes に自動追記
- **consolidate**: Daily Notes → Permanent Notes（アトミックな知見に分解。プロジェクト情報を projects フィールドで保持）
- **structure**: Permanent Notes → Structure Notes（テーマ索引）
- **distill**: Structure Notes + Permanent Notes → 価値基準（value-principle タグ付き Permanent Notes）
- **generate-norms**: 価値基準 + 知見 + 現行 CLAUDE.md → 行動規範ドラフト → 一般化チェック（pass/reject）→ グローバル CLAUDE.md に自動書き込み
- **generate-harness**: Structure Notes + Permanent Notes → Hooks / Skills / プロジェクト CLAUDE.md の改善提案（2段階フィルタ）
- **apply**: 提案を1件ずつ表示 → ユーザーが判断 → Claude が適用

## セットアップ

```bash
cd /path/to/agent-memory-consolidation
uv sync
```

Hooks は `~/.claude/settings.json` に設定（SessionEnd / PreCompact / SessionStart）。

## 使い方

### Fleeting Notes（自動）

通常通り Claude Code を使うだけ。セッション終了時に `02_Daily/YYYY-MM-DD.md` へ自動追記される。

### Permanent Notes 生成

```bash
uv run python scripts/consolidate.py           # 未処理分のみ
uv run python scripts/consolidate.py --all      # 全件再処理
uv run python scripts/consolidate.py --dry-run  # 対象の確認のみ
```

### Structure Notes 生成

```bash
uv run python scripts/structure.py
```

### 価値基準の抽出

```bash
uv run python scripts/distill.py
```

### 行動規範の生成

```bash
uv run python scripts/generate_norms.py
```

### ハーネス改善提案

```bash
uv run python scripts/generate.py                           # 提案を生成
python3 scripts/apply.py data/proposals/YYYY-MM/ --count     # 未処理数を確認
python3 scripts/apply.py data/proposals/YYYY-MM/ --show-next # 次の未処理提案を表示
python3 scripts/apply.py data/proposals/YYYY-MM/ --done N    # 提案Nを処理済みに記録
python3 scripts/apply.py data/proposals/YYYY-MM/ --skip N    # 提案Nをスキップ
```

セッション開始時に未適用の提案があれば自動通知される。

### Literature Notes（手動）

外部ソースからの学びは `03_Literature/` に手動作成する。consolidate 時に入力として読み込まれる。

```markdown
---
type: literature
created: 2026-04-14
source: "Clean Architecture / Robert C. Martin"
tags:
  - architecture
---

# タイトル

学んだ内容を自分の言葉で。

## 関連
- [[関連ノート名]]
```

## 技術構成

- Python 3.12+ / uv
- Claude Agent SDK
- Obsidian Vault（プラグイン不要、.md ファイル直接生成）
- Claude Code Hooks（SessionEnd / PreCompact / SessionStart）
