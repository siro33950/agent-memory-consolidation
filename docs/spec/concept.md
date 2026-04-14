# agent-memory-consolidation 構想

## 背景

Claude Code を日常的に使う中で、セッションごとに得た経験（作業パターン、好み、教訓、技術的判断）は揮発してしまう。CLAUDE.md やメモリファイルに手動で記述することはできるが、何を書くべきかの判断や更新作業は人間に依存している。

この仕組みは、**セッションの経験を自動的に長期記憶に固定化し、エージェントの制御構造（ハーネス）を自律的に進化させる**ことを目的とする。

## 核心的アイデア

神経科学における**記憶の固定化（consolidation）** をメタファーとする。

- 短期記憶（セッション中の会話）は時間とともに失われる
- 固定化プロセスを経て、長期記憶（構造化された知識）に変換される
- 長期記憶がエージェントの行動（ハーネス）を形成する

この一連の流れを自動化するのが本プロジェクトである。

## Zettelkasten による知識管理

知識の蓄積には Zettelkasten の方法論を採用し、Obsidian Vault と連携する。

### ノートの分類と生成サイクル

| 分類 | 保存先 | 生成タイミング | 生成方法 | 説明 |
|------|--------|--------------|----------|------|
| Fleeting Notes | `02_Daily/YYYY-MM-DD.md` | セッションごと | 自動（hook） | セッションからの気づきを捕捉 |
| Literature Notes | `03_Literature/` | 随時 | 手動 | 外部ソース（書籍、記事、ドキュメント等）から学んだことを自分の言葉で記録 |
| Permanent Notes | `04_Permanent/` | 日次 | 自動（consolidate） | Fleeting/Literature Notes から蒸留したアトミックな知見 |
| Structure Notes | `05_Structure/` | 週次 | 自動 | Permanent Notes をテーマ別に整理するエントリーポイント |

```
セッション → Fleeting Notes（自動・セッションごと）
                  ↓
外部学習 → Literature Notes（手動・随時）
                  ↓
         Permanent Notes（自動・日次）
                  ↓
         Structure Notes（自動・週次）
                  ↓
         ハーネス提案（手動・月次）
```

### Fleeting Notes（02_Daily/）

セッション終了時に hook が自動で追記する。**活動の記録ではなく、気づきの捕捉**が主目的。

**記載の重点:**
- やったこと → 簡潔に（1行程度）
- 気づき → 詳しく（これがメイン）

**特に捕捉すべき気づき（Argyris の Double-Loop Learning に基づく観察軸）:**
- **行動と結果のずれ**: やったが期待した結果にならなかった箇所
- **判断とその理由**: なぜその技術/設計/アプローチを選んだか
- **摩擦**: 指示の解釈違い、期待とのずれ、不満が発生した箇所
- **満足**: うまくいったこと、ユーザーが肯定的に反応した箇所
- **繰り返しパターン**: 「毎回同じことをしている」「また同じ問題が起きた」

```markdown
- HH:MM 作業の簡潔なサマリー（1行）
	- path: /Users/siro33950/workspace/agent-memory-consolidation
	- repo: git@github.com:owner/agent-memory-consolidation.git
	- notices:
		- #gap Agent SDKのquery()はallowed_tools=[]でもツール呼び出しが発生した。期待と異なる結果
		- #judgment Zettelkastenを採用した理由: LLMが集約時に情報を落とすリスクを避けるため
		- #friction ユーザーが計画の承認を求めていないのに計画を書き始めてしまった。方針の合意を先に取るべき
		- #satisfaction PR作成の手順をSkill化したら毎回の手間が大幅に減った
		- #pattern PR作成の手順が毎回同じ。Skill化できそう
```

**notices のタグ（Argyris の Double-Loop Learning に基づく観察軸）:**
- `#gap` — 行動と結果のずれ（やったが期待した結果にならなかった）
- `#judgment` — 何かを選んだ理由（技術的・設計的な判断とその根拠）
- `#friction` — 摩擦、不満、期待とのずれ
- `#satisfaction` — 満足、うまくいったこと
- `#pattern` — 繰り返される行動習慣

### Obsidian Properties の活用

全ノートのメタデータは Obsidian の Properties（YAML frontmatter）として記述する。これにより：

- Obsidian の Properties UI でメタデータを閲覧・編集できる
- Dataview プラグインでクエリ・集計できる（例: `type: pattern` のノート一覧）
- タグパネルで `#rust` `#friction` 等をフィルタできる
- グラフビューでノート間のリンクを可視化できる

### Literature Notes（03_Literature/）

ユーザーが外部ソース（書籍、技術記事、公式ドキュメント等）から学んだことを自分の言葉で記録するノート。手動で作成する。

```markdown
---
type: literature
created: 2026-04-14
source: "Clean Architecture / Robert C. Martin"
tags:
  - architecture
  - design
---

# 境界を越える依存は内側に向ける

外側のレイヤー（UI、DB）が内側のレイヤー（ビジネスロジック）に依存するのは許容されるが、逆は許容されない。

## 関連
- [[spec-driven-development]]
```

Literature Notes は Permanent Notes の生成元として consolidate.py が読み込む。Fleeting Notes と同様に Permanent Notes へ蒸留される。

### Permanent Notes（04_Permanent/）

Fleeting Notes と Literature Notes から長期的に価値のある知見を抽出し、アトミックノートとして生成する。

```markdown
---
created: 2026-04-14
updated: 2026-04-15
sources:
  - "[[2026-04-14]]"
  - "[[2026-04-13]]"
confidence: medium
tags:
  - rust
  - ci
---

# 変更後に cargo make lint-strict を実行するパターン

コード変更後は必ず `cargo make lint-strict` を実行して品質チェックを行う。
CI で失敗する前にローカルで検出することで、PR のやり直しを防ぐ。

## 関連
- [[japanese-response]]
- [[spec-driven-development]]
```

**Properties 定義:**

| Property | 型 | 値 | 説明 |
|----------|------|-----|------|
| `created` | date | `YYYY-MM-DD` | 作成日 |
| `updated` | date | `YYYY-MM-DD` | 最終更新日 |
| `sources` | list | wikilink のリスト | 元となった Fleeting/Literature Notes |
| `confidence` | text | `low` / `medium` / `high` | 確信度。複数セッションで確認されたら上がる |
| `tags` | tags | Obsidian タグのリスト | 検索・フィルタ用 |
| `source` | text | 書名・URL等 | Literature Notes のみ。元の外部ソース |

**Zettelkasten の原則:**
- 1ファイル = 1知見（アトミック）
- 自分の言葉で書く（転記ではなく蒸留）
- wikilink で既存ノートと関連づける
- 同じ知見が複数セッションで確認されたら confidence を上げ、sources を追加する

### Structure Notes（05_Structure/）

週次で自動生成される。Permanent Notes をテーマ別に整理し、エントリーポイントとして機能する。

```markdown
---
created: 2026-04-14
updated: 2026-04-21
---

# Rust コード品質

このテーマに関連する知見の索引。

## 知見
- [[cargo-lint-after-change]] — 変更後のlint実行
- [[sqlx-compile-check]] — SQLxのコンパイル時チェック
- [[sqlx-oom-google-sheets]] — OOM問題の回避
- [[error-handling-thiserror]] — thiserror採用の理由

## 関連テーマ
- [[ci-cd]]
- [[testing-strategy]]
```

Structure Notes は generate.py がハーネス提案を作る際のナビゲーションとして機能する。全ノートを読む代わりに、関連する Structure Notes から辿ることで効率的に知識を参照できる。

## パイプライン

```
┌─────────────────────────────────────────────────────┐
│ 1. Capture（捕捉）                    セッションごと │
│    SessionEnd hook → flush.py                        │
│    transcript → 02_Daily/ に Fleeting Notes 追記      │
└──────────────────────┬──────────────────────────────┘
                       ↓
          ┌────────────┴────────────┐
          ↓                         ↓
┌──────────────────┐  ┌──────────────────────────────┐
│ Literature Notes │  │ 2. Consolidate（固定化） 日次 │
│ ユーザーが手動で │──→│    consolidate.py              │
│ 随時追加         │  │    Fleeting + Literature Notes │
└──────────────────┘  │    → Permanent Notes 生成     │
                      └──────────────┬───────────────┘
                                     ↓
                      ┌──────────────────────────────┐
                      │ 3. Structure（構造化）   週次 │
                      │    structure.py               │
                      │    Permanent Notes            │
                      │    → Structure Notes 生成/更新│
                      └──────────────┬───────────────┘
                                     ↓
                      ┌──────────────────────────────┐
                      │ 4. Generate（提案）  月次/手動│
                      │    generate.py                │
                      │    Structure + Permanent Notes│
                      │    + 現行ハーネス → 変更提案   │
                      └──────────────┬───────────────┘
                                     ↓
                      ┌──────────────────────────────┐
                      │ 5. Apply（適用）     ユーザー │
                      │    apply.py                   │
                      │    提案を対話的に確認          │
                      │    → CLAUDE.md / Hooks / Skills│
                      └──────────────────────────────┘
```

### セッション開始時の知識注入

SessionStart hook で Daily Notes から直近の気づき（#gap, #judgment, #friction, #satisfaction, #pattern）を additionalContext として注入する。未適用のハーネス改善提案があれば通知する。

## ハーネスとは

エージェントの行動を制御する構成要素の総称：

| ハーネス | 役割 | 例 |
|----------|------|-----|
| CLAUDE.md | エージェントへの恒常的な指示 | 「常に日本語で回答」「実装前に方針の合意を取る」 |
| Hooks | イベント駆動の自動処理 | 「セッション終了時にログを書く」 |
| Skills | 再利用可能な定型タスク | 「/review でコードレビューを実行」 |

Permanent Notes の蓄積から、これらの追加・改善を提案する。例：

- 「cargo make lint-strict を毎回手動で実行している」→ PostToolUse hook で自動化を提案
- 「Spec駆動開発のフローを常に踏んでいる」→ CLAUDE.md にルールとして追加を提案
- 「PR作成時に毎回同じ手順を踏んでいる」→ Skill として切り出しを提案

## 技術構成

- **言語**: Python 3.12+
- **LLM呼び出し**: Claude Agent SDK
- **依存管理**: uv
- **Obsidian連携**: Vault 内に直接 .md ファイルを生成（プラグイン不要）
- **Claude Code連携**: Hooks（SessionEnd, PreCompact, SessionStart）

## 安全設計

- **再帰防止**: flush.py が Agent SDK で Claude を呼び出し → その Claude がまた hook を発火、という無限ループを CLAUDE_INVOKED_BY 環境変数で防止
- **重複排除**: 同一セッションの二重処理を last-flush.json で防止
- **提案レビュー必須**: ハーネス変更は必ず proposals/ に出力し、apply.py で対話承認を経て適用。自動適用はしない
- **バックアップ**: 適用前に既存ファイルを ~/.claude/backups/ に退避
- **エラー耐性**: 全 hook は例外をキャッチして exit 0。Claude Code の通常動作を阻害しない

## 参考

- [coleam00/claude-memory-compiler](https://github.com/coleam00/claude-memory-compiler) — Karpathy の LLM-as-compiler アーキテクチャに基づくセッション記憶システム。本プロジェクトの設計思想の参考元
- [Zettelkasten Method](https://zettelkasten.de/introduction/) — Niklas Luhmann の知識管理手法
- [Andrej Karpathy llm-wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) — LLM による知識ベースコンパイルの元アーキテクチャ
