# クイックスタートガイド (日本語)

正本は [/README.md](../README.md)。本書は全訳ではなく、日本語話者向けの実用ダイジェスト。

## このハーネスとは

Claude Code を「設計どおりに動く開発者」として運用するための、プロジェクト内蔵の開発ハーネス。
仕様 → 設計 → 実装 → 検証 → 出荷の各段階をスキル・フック・スクリプトで規律化し、
人間は判断ゲートに集中、エージェントは検証可能な作業を実行する。

## 5原則

1. **ボトルネックは生成ではなく検証** — すべてのタスクはエージェント自身が実行できるチェックで終わる。主張ではなく証拠 (コマンド出力)。
2. **決定論的 > 助言的** — 常に守られるべきルールはプロンプトの文章ではなく hooks / scripts に置く。
3. **儀式はタスク規模に応じてスケール** — 1行修正に spec は不要。大規模機能に即興は不可。
4. **人間が判断し、エージェントが実行する** — 判断は5つのゲートに集約。それ以外は自動。
5. **コンテキストは予算** — ファイルは短く、本文より参照 (ポインタ) を渡す。

## 最初の5分

1. Claude Code でこのリポジトリを開き、`/onboard` を実行 — ガイド付きツアーが始まる。
2. `python3 scripts/issue.py brief` — 現在の issue キューの要約を確認。
3. `.claude/toolchain.json` を自分のスタックに合わせて編集 — format / lint / typecheck / test / build の
   `command` を実コマンドにし `enabled: true` にする (issue 0001)。これが auto-format フック、
   `scripts/checks.py`、CI の唯一の真実 (single source of truth)。
4. `python3 scripts/checks.py` が通ることを確認。以後これが検証コマンド。

## 日常の開発ループ

### タスクのティア分け

| ティア | 目安 | 流れ |
|---|---|---|
| S | diff を1文で説明できる | そのまま実装 → `/check` |
| M | 複数ステップだが単一領域 | plan mode → 実装 → `/check` → `/review` |
| L | 複数ファイルに渡る機能 | `/spec` → `/design` → issue 分割 → `/work` ×N → `/review` → `/ship` |

### L規模の流れ

```
/spec    要件インタビュー → requirements.md     → 人間が承認
/design  design.md + tasks.md を生成            → 人間が承認
/work    タスクを1つずつ TDD で実装 (×N回)
/review  サブエージェントによる diff 多角レビュー
/ship    preflight → commit → (任意で PR)       → 人間が承認
```

## 5つの人間ゲート

自動化で省略されることは決してない。沈黙は承認ではない。

| ゲート | スキル | 承認する内容 |
|---|---|---|
| Spec 承認 | `/spec` | requirements.md — 何を作るか |
| Design 承認 | `/design` | design.md + tasks.md — どう作るか |
| ADR 承認 | `/adr` | アーキテクチャ上の決定。承認後は不変 (フック強制) |
| マージ前レビュー | `/ship` | 最終 diff とコミット/PR |
| Learnings の選別 | `/learn` | docs/LEARNINGS.md に残す知見 |

加えて、破壊的なコマンド (force push、`git reset --hard` 等) はフックが決定論的に人間へエスカレーションする。

## スキル早見表 (13個)

| スキル | 役割 |
|---|---|
| `/spec` | 要件インタビュー → requirements.md (承認ゲート) |
| `/design` | 承認済み要件から design.md + tasks.md (承認ゲート) |
| `/work` | タスクを正確に1つ、TDD で実行 |
| `/review` | マルチエージェントによる diff レビュー |
| `/check` | `scripts/checks.py` を実行し、失敗を修正ループ |
| `/ship` | preflight + commit + 任意で PR (人間が確認) |
| `/issue` | `scripts/issue.py` の対話ラッパー |
| `/adr` | 決定を ADR に記録 (人間が accept) |
| `/status` | docs/STATUS.md を更新 |
| `/handoff` | セッション引き継ぎの書き出し/読み込み |
| `/codemap` | codemap 再生成 + ARCHITECTURE.md との突合 |
| `/learn` | 知見を選別して LEARNINGS.md へ (人間が承認) |
| `/onboard` | 新しい人間向けガイドツアー |

## フックがブロック/エスカレーションするもの

すべて `.claude/settings.json` 配下のフックで決定論的に強制。fail open で、ログは `.claude/logs/hooks.jsonl`。

- **書き込み拒否**: `.env*`、lockfile、`.git` 内部、鍵ファイル、secrets ディレクトリ。
- **確定 ADR は不変**: 編集は status 行の supersession 変更のみ許可。決定を変えるには上書きする ADR を新規作成。
- **Bash 即時拒否**: ルート/ホームへの `rm -rf`、`curl | sh`、`mkfs`、fork bomb、`chmod 777 /`、main への force push。
- **人間へエスカレーション (ASK)**: force push、`git reset --hard`、`git clean -f`、`git checkout .`、デバイスへの `dd`、`DROP/TRUNCATE TABLE`。
- **PostToolUse**: toolchain manifest に基づく auto-format (ブロックはしない)。
- **SessionStart**: STATUS.md の冒頭、issue キュー要約、git 状態、codemap の鮮度を自動注入。compaction 後は不変条件を再注入。

## ドキュメント体系

| 場所 | 内容 |
|---|---|
| `docs/issues/NNNN-*.md` | issue (frontmatter + Goal / Context / Acceptance Criteria / Notes) |
| `docs/specs/<feature>/` | requirements.md + design.md + tasks.md (status: draft / approved / implemented) |
| `docs/adr/NNNN-*.md` | ADR。テンプレートは `docs/adr/template.md` |
| `docs/STATUS.md` | ステータスボード (60行未満を維持) |
| `docs/LEARNINGS.md` | 人間が選別した知見 |
| `docs/ARCHITECTURE.md` | 人間が管理する不変条件と境界 |
| `docs/codemap.json` | 生成物 (`scripts/codemap.py`)。`--check` で鮮度確認 |
| `.claude/handoff/latest.md` | セッション引き継ぎ (gitignored) |

## 既存リポジトリへの導入

以下をコピーする。

1. `.claude/settings.json` と `.claude/hooks/` — フック一式
2. `.claude/skills/` — 14スキル（入口は `/go`）
3. `.claude/agents/` — 4サブエージェント (code-reviewer / security-reviewer / spec-auditor / verifier)
4. `.claude/workflows/` — review-pipeline.js / audit-codebase.js
5. `.claude/toolchain.json` — コピー後、自分のスタック用に `enabled: true` へ
6. `scripts/issue.py`、`scripts/checks.py`、`scripts/codemap.py`
7. `docs/` の骨格 — `adr/template.md`、`specs/_template/`、空の `issues/`、`STATUS.md`、`LEARNINGS.md`、`ARCHITECTURE.md`
8. `CLAUDE.md` — プロジェクトに合わせて内容を調整

導入後: `python3 scripts/checks.py` が通ること、`python3 scripts/codemap.py` で codemap が生成されることを確認し、
`/onboard` で動作を一巡する。
