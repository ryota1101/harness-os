# Model/Effort Router 設計書
## Claude Code Hooks によるモデル・effort 自動ルーティング & エスカレーション

- **版数**: v0.3 (Phase 0 検証済み)
- **作成日**: 2026-07-02 / 最終更新: 2026-07-07
- **status**: draft
- **対象**: Router + Sub-agents 構成の harness platform への組み込み
- **前提バージョン**: Claude Code v2.1.x 以降(サブエージェント frontmatter の `model` / `effort`、PreToolUse `updatedInput`、SubagentStop 対応版)

### v0.2 からの変更点(Phase 0 実機検証の結果、2026-07-07, Claude Code v2.1.202)

1. **Task はデフォルト非同期起動**(v2.1 系)。PostToolUse(Task) はサブエージェント起動直後
   (`status: "async_launched"`)に発火し、検証材料が存在しない。→ **Hook 1 が updatedInput で
   `run_in_background: false` を併せて注入**し、エスカレーション対象ドメインの Task を同期化する
   (§4)。同期化すると PostToolUse は完了後(`status: "completed"`、content / resolvedModel /
   usage 入り)に発火し、v0.2 の Hook 2 設計がそのまま成立する。
2. ディスパッチツールの実名は "Agent"(matcher の "Task" はエイリアス)。詳細 §10.1 発見 #6。
3. 検証詳細と観測スキーマは §10.1 に記録。

### v0.1 からの変更点

1. **失敗トリアージ層を追加(§6)** — 認証エラー等の環境要因を「能力不足」と区別し、偽エスカレーションを防ぐ。v0.1 最大の運用リスクへの対処。
2. **effort 制御方式を確定(§3)** — 公式ドキュメントで frontmatter `effort: low|medium|high|xhigh|max` が確認できたため、「プロンプト注入」代替案を廃止。effort の異なる**エージェント・バリアント**を静的に定義し、ルーターは `subagent_type` を書き換える。
3. **correction 層を SubagentStop から PostToolUse(Task) に移動(§5)** — SubagentStop の exit 2 は「同一サブエージェントに継続を強制」する(公式 hooks ドキュメント確認済み)。同一エージェント内ではモデルを切り替えられないため、v0.1 の「exit 2 → main が再ディスパッチ」は成立しない。
4. ladder の各段を「モデル×effort の組」ではなく「エージェント・バリアント名」で表現するよう policy スキーマを変更(§3)。

---

## 1. 目的と背景

Sonnet 5 / Opus 4.8 のコスト-性能フロンティアはタスクドメインごとに形が異なる:

| ドメイン | 傾向 | 帰結 |
|---|---|---|
| Agentic search / 調査 | Sonnet 5 の high〜xhigh が Opus と同等以上のコスト効率 | effort 段階を刻む価値あり |
| Computer use / コーディング(複雑) | Sonnet 5 max が Opus high に dominated | Sonnet の effort を刻まず Opus へ直行 |
| 知識労働(分析・要約) | Sonnet 5 が Opus と同等〜上回る | Sonnet で完結、エスカレーション不要 |

このドメイン別ポリシーを、モデルのプロンプト解釈(確率的)ではなく **hooks(決定論的)** で強制するのが本設計の目的。

**設計原則**: prevention layer(PreToolUse でのルーティング強制)と correction layer(PostToolUse での検証・エスカレーション)の 2 層構造。既存 harness の prevention/correction フレームワークにそのまま対応させる。

---

## 2. 全体アーキテクチャ

```
┌─────────────────────────────────────────────────────────┐
│ Main Agent (Router)                                     │
│  - タスク分解、Sub-agent へのディスパッチのみ担当           │
│                                                         │
│  Task tool 呼び出し                                      │
│      │                                                  │
│      ▼                                                  │
│  [Hook 1] PreToolUse (matcher: Task)                    │
│   ├─ router-dispatch.py                                 │
│   ├─ タスク分類 (静的シグナル + subagent_type)            │
│   ├─ エスカレーション状態の読込 (state file)              │
│   └─ updatedInput で subagent_type をバリアントに書換     │
│      │                                                  │
│      ▼                                                  │
│  Sub-agent 実行 (バリアント定義で model/effort 確定済み)   │
│      │                                                  │
│      ▼                                                  │
│  [Hook 2] PostToolUse (matcher: Task)                   │
│   ├─ verify-and-escalate.py                             │
│   ├─ 成果物検証 (テスト / schema / 完了条件)              │
│   ├─ 失敗をトリアージ (§6): 能力不足 / 環境要因 / verifier 不備 │
│   ├─ 能力不足 → state file に rung++ を予約 + exit 2     │
│   │    (stderr で main agent に「同一 prompt で再ディス   │
│   │     パッチせよ」を通知。次の Hook 1 が上位段を選択)     │
│   ├─ 環境要因 → rung 維持、env_attempts++、上限で人間へ    │
│   └─ 成功 → rung リセット → exit 0                       │
│      │                                                  │
│      ▼                                                  │
│  [Hook 3] PostToolUse (matcher: Task, async)            │
│   ├─ cost-logger.py                                     │
│   └─ resolvedModel + usage をコストログへ記録             │
└─────────────────────────────────────────────────────────┘
```

### 責務分離

| コンポーネント | 責務 | 実装 |
|---|---|---|
| Router (main agent) | タスク分解・ディスパッチ。**モデル選択はしない** | CLAUDE.md 指示 |
| エージェント・バリアント | ladder の 1 段 = model×effort の静的定義 | `.claude/agents/*.md` frontmatter |
| Hook 1: dispatch | ドメイン分類 → バリアント決定(決定論的) | PreToolUse + updatedInput |
| Hook 2: escalation | 検証 → トリアージ → 再ディスパッチ誘導 | PostToolUse + exit 2 |
| Hook 3: telemetry | モデル別コスト実績の記録 | PostToolUse (async) |
| State store | エスカレーション段数・試行履歴・失敗分類 | JSON ファイル (session/task 単位) |

---

## 3. ルーティングポリシーとエージェント・バリアント

### 3.1 バリアント方式(v0.2 で確定)

Claude Code のサブエージェント定義(`.claude/agents/<name>.md`)は frontmatter で以下を静的に持てる(公式ドキュメント確認済み、v2.1+):

- `model:` — `sonnet` / `opus` / `haiku` / `inherit` / フルモデル ID
- `effort:` — `low` / `medium` / `high` / `xhigh` / `max`(省略時はセッション継承)

そこで ladder の各段を **frontmatter だけが異なる同一プロンプトのエージェント定義**として展開する:

```
.claude/agents/researcher.md        # model: sonnet            (rung 0)
.claude/agents/researcher@high.md   # model: sonnet, effort: high  (rung 1)
.claude/agents/researcher@max.md    # model: sonnet, effort: max   (rung 2)
.claude/agents/coder.md             # model: sonnet            (rung 0)
.claude/agents/coder@opus.md        # model: claude-opus-4-8   (rung 1)
```

Hook 1 は `tool_input.subagent_type` を rung に応じたバリアント名に書き換えるだけでよい。
モデルも effort も frontmatter 由来なので**完全に決定論的**。v0.1 の「effort 指示文をプロンプトに注入する」案(モデルの裁量に依存)は廃止。

バリアントの本文重複は、生成スクリプト(`scripts/gen_agent_variants.py`、ベース .md + ladder 定義から自動生成)で解消する。手書き重複は禁止。

### 3.2 routing-policy.json

ポリシーはコードから分離し、宣言的に管理する(閾値チューニングをデプロイなしで回すため)。

```json
{
  "version": "2026-07-04",
  "domains": {
    "knowledge_work": {
      "match": { "subagent_types": ["summarizer", "analyst", "doc-writer"] },
      "ladder": ["{base}"],
      "note": "GDPval で Opus 同等以上。エスカレーション先なし"
    },
    "search": {
      "match": { "subagent_types": ["researcher", "web-searcher"] },
      "ladder": ["{base}", "{base}@high", "{base}@max"],
      "note": "BrowseComp では Sonnet high/xhigh が Opus と同等以上。モデル切替せず effort だけ上げる"
    },
    "coding_routine": {
      "match": {
        "subagent_types": ["coder"],
        "signals": { "max_changed_files": 3, "has_existing_tests": true }
      },
      "ladder": ["{base}", "{base}@opus"]
    },
    "coding_complex": {
      "match": {
        "subagent_types": ["coder"],
        "signals": { "min_changed_files": 4 }
      },
      "ladder": ["{base}@high", "{base}@opus"],
      "note": "SWE-bench Pro 差 6pt。Sonnet の effort 段階は 1 段のみ、粘らない"
    },
    "computer_use": {
      "match": { "subagent_types": ["browser-operator", "gui-agent"] },
      "ladder": ["{base}", "{base}@opus"],
      "note": "Sonnet max は Opus high に dominated。Sonnet 内で effort を刻まない"
    },
    "security": {
      "match": { "keywords": ["exploit", "vulnerability", "pentest", "CVE"] },
      "ladder": ["{base}@opus"],
      "note": "Sonnet 5 は攻撃的セキュリティ非対応。初手 Opus 固定"
    }
  },
  "default_domain": "coding_routine",
  "escalation": {
    "max_attempts_per_rung": 1,
    "verification_failures_to_escalate": 1,
    "max_env_attempts": 2,
    "max_total_attempts": 4
  }
}
```

`{base}` はディスパッチ時の元の subagent_type。`@suffix` がバリアント名の規約。

---

## 4. Hook 1: PreToolUse — router-dispatch

### 設定 (`.claude/settings.json`)

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Task|Agent",
        "hooks": [
          {
            "type": "command",
            "command": "\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/router_dispatch.py"
          }
        ]
      }
    ]
  }
}
```

### 処理フロー

```
stdin JSON 読込
  ├─ tool_input.subagent_type / prompt / description を取得
  ├─ すでにバリアント名 (@付き) なら素通し (二重書換防止)
  ├─ session_id + タスク指紋 (prompt の hash) で state file を引く
  │
  ├─ [分類] routing-policy.json の match 規則を上から評価
  │    1. subagent_type 完全一致
  │    2. keywords (prompt 内の禁止/固定ワード)
  │    3. signals (プロンプト内に埋め込まれた静的メタデータ)
  │    → ヒットしなければ default_domain
  │
  ├─ [段数決定] state file の escalation_rung (初回は 0)
  │    → ladder[rung] からバリアント名を解決
  │
  └─ [出力] hookSpecificOutput.updatedInput で
       tool_input.subagent_type をバリアント名に書き換え
       + エスカレーション可能ドメイン(ladder 2 段以上)では
         run_in_background: false を注入して Task を同期化
         (Phase 0 発見 #1: 非同期のままだと Hook 2 に検証材料が届かない)
```

### 出力例

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PreToolUse",
    "permissionDecision": "allow",
    "permissionDecisionReason": "domain=coding_complex rung=1 -> coder@opus",
    "updatedInput": {
      "subagent_type": "coder@opus"
    }
  }
}
```

### 設計判断

- **分類は LLM を使わず静的規則のみ**。毎ディスパッチに分類用 LLM 呼び出しを挟むとレイテンシとコストが Router 全体の overhead になる。曖昧なケースは subagent_type の設計(呼び出し側の規約)で吸収する。つまり「Router が正しい subagent_type を選ぶ」ことを CLAUDE.md で規約化し、フックはそれを信頼して機械的にマップする。
- 分類に迷うタスクが実運用で頻出したら、その時点で初めて Haiku による事前分類フック(prompt type hook)を検討する。最初から入れない。
- **updatedInput による subagent_type の書き換え可否は Phase 0 の検証項目 #1**(§9)。公式ドキュメントは updatedInput での tool_input 書き換え一般を保証するが、Task ツールのフィールド別の可否は明記していない。書き換え不可だった場合のフォールバックは `permissionDecision: "deny"` + reason で「バリアント名で再ディスパッチせよ」を main に返す方式(決定論性は落ちるが機構としては成立)。

---

## 5. Hook 2: PostToolUse — verify-and-escalate

### v0.1 からの変更理由

公式 hooks ドキュメントより、**SubagentStop の exit 2 は「サブエージェントの終了を拒否し、同一エージェントに継続を強制」**する。同一エージェント実行中はモデル/effort を変更できないため、「exit 2 で上位モデルに切り替えて再試行」は不可能。同じモデルのまま無限に粘らせるだけで、エスカレーションとして機能しない。

そこで検証・エスカレーションは **PostToolUse (matcher: Task)** に置く。PostToolUse はサブエージェント終了後、**main agent のコンテキストで**発火するため:

- exit 2 の stderr が main agent へのフィードバックになる(ツール実行自体は完了済みなので取り消しではなく「次の行動の指示」になる)
- 「同一 prompt で再ディスパッチせよ」と指示すれば、次の Task 呼び出しで Hook 1 が上位 rung を選択する

### 設定

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Task|Agent",
        "hooks": [
          {
            "type": "command",
            "command": "\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/verify_and_escalate.py",
            "timeout": 120
          }
        ]
      }
    ]
  }
}
```

### 処理フロー

```
stdin JSON 読込 (tool_input, tool_response)
  │
  ├─ [検証] ドメイン別 verifier を実行
  │    coding:       関連テスト実行 (変更ファイルから test target を解決)
  │    search:       出力の構造検証 (引用 URL の存在、必須セクション)
  │    knowledge:    schema / フォーマット検証
  │    computer_use: 完了条件アサーション (期待ファイル/状態の存在確認)
  │
  ├─ [成功] state file の rung をリセット、成功ログ → exit 0
  │
  └─ [失敗] → トリアージ (§6)
       ├─ environment_error
       │    → rung 維持 / env_attempts++
       │    ├─ env_attempts < max_env_attempts
       │    │    → stderr: "環境エラー (<理由>)。モデルは十分。環境を修復して
       │    │       同一 prompt で再ディスパッチせよ" → exit 2
       │    └─ env_attempts >= max_env_attempts
       │         → stderr: "環境エラーが解消しない。人間の介入が必要" → exit 0
       │           (エスカレーションも再試行もしない。人間ゲートへ)
       │
       ├─ capability_failure
       │    ├─ 同一 rung での再試行余地がある (rung_attempts < max_attempts_per_rung
       │    │  かつ < verification_failures_to_escalate)
       │    │    → state file: rung_attempts++ / 失敗理由を記録
       │    │    → stderr: 同一 rung での再ディスパッチ指示 → exit 2
       │    ├─ ladder に次の rung がある
       │    │    → state file: rung++ / rung_attempts リセット / 失敗理由を記録
       │    │    → stderr: "検証失敗: <理由>。同一タスクを同一 prompt で
       │    │       再ディスパッチせよ。次回はルーターが上位構成を自動選択する"
       │    │    → exit 2
       │    └─ ladder 末尾 (Opus でも失敗)
       │         → stderr: "最上位構成でも検証失敗。人間レビューへ" → exit 0
       │           (無限ループ防止のため exit 2 は使わない)
       │
       └─ verifier_error (検証スクリプト自体の不備・タイムアウト)
            → fail-open: カウントせず警告ログのみ → exit 0
```

### 設計判断

- **exit 2 の連鎖による無限ループが最大のリスク**。防止策は 3 つ:
  1. ladder 末尾では必ず exit 0 で抜ける
  2. state file の `total_attempts`(環境・能力を合算した絶対上限、例: 4)で強制終了
  3. 環境エラーは `max_env_attempts`(例: 2)で独立に打ち切り、人間へ(§6)
- 検証スクリプト自体の実行時間が長い(テストスイート等)場合、timeout 120s で足りるかをドメインごとに調整する。テストが重いリポジトリでは「変更ファイルに対応するテストだけ」に絞る解決を先に済ませること。timeout 超過は verifier_error 扱い(fail-open)であり、エスカレーションのトリガーにしない。
- **レビュー起因の修正(2026-07-09)**: `max_attempts_per_rung` / `verification_failures_to_escalate`(§3.2)は当初 policy JSON に宣言されているだけで、どのフックからも読まれていなかった(初回の capability_failure で無条件に rung++ していた)。両フィールドの既定値がいずれも 1 だったため挙動は偶然一致していたが、運用者が調整しても無視される死んだ設定だった。実装を修正し、`rung_attempts`(rung ごとにリセットされるカウンタ)がこの 2 つのしきい値のいずれかに達するまでは同一 rung で再試行し、達した時点で rung++ するようにした(§3.2 の「閾値チューニングをデプロイなしで回す」という設計意図を実際に満たす)。

---

## 6. 失敗トリアージ(v0.2 新設)

### 問題

検証失敗をすべて「モデルの能力不足」とみなすと、認証切れ・権限不足・ネットワーク断・依存未インストールといった**環境要因の失敗で上位モデルにエスカレーションしてしまう**(偽エスカレーション)。環境構築初期はこれが頻発し、(a) コストが無駄になる、(b) Opus でも当然失敗するため ladder を貫通して「最上位でも失敗」という誤った結論に至る、の 2 重の害がある。

### 分類

verifier の失敗出力(stderr / テストログ / tool_response)を正規表現で走査し、3 クラスに分ける:

| クラス | 意味 | rung | 再試行 |
|---|---|---|---|
| `environment_error` | 環境・インフラ要因。モデルを替えても解決しない | 維持 | 同 rung で再試行(上限 `max_env_attempts`、超過で人間へ) |
| `capability_failure` | 成果物の品質不足。上位構成なら解決しうる | +1 | 上位 rung で再試行 |
| `verifier_error` | 検証スクリプト自体の不備・タイムアウト | 維持 | しない(fail-open、警告ログ) |

### environment_error 判定パターン(初期セット)

```
認証/権限:  401 Unauthorized / 403 Forbidden / Permission denied /
            AccessDenied / credential / token expired / login required /
            not authenticated / SSO session
ネットワーク: ECONNREFUSED / ECONNRESET / ETIMEDOUT / ENOTFOUND /
            Could not resolve host / TLS handshake
環境不備:   command not found / No such file or directory (対象がツールの場合) /
            ModuleNotFoundError / Cannot find module / ENOENT (node) /
            port already in use / disk full / No space left
レート制限:  429 / rate limit / quota exceeded / overloaded_error
```

パターンは `routing-policy.json` の `env_error_patterns` に外出しし、コストログ(§7)の月次レビューで追加・削除する。**判定に迷う場合は capability_failure に倒す**(環境エラーの見逃しは 1 回の無駄な同 rung 再試行で自然に顕在化するが、能力不足の見逃しは同じ失敗を同じモデルで繰り返すため)。

初期セットの精度に不安がある場合の増強案(Phase 3 以降で検討): 正規表現で `environment_error` を検出できなかった失敗に限り、Haiku 1 呼び出しで stderr を 3 クラスに分類させる。決定論性は落ちるがコストは無視できる規模。

### state file への記録

失敗ごとに `failure_class` と `reason` を history に残す(§7)。これにより月次レビューで「偽エスカレーション率」を機械的に集計できる。

---

## 7. Hook 3: PostToolUse — cost-logger

### 設定

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Task|Agent",
        "hooks": [
          {
            "type": "command",
            "command": "\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/cost_logger.py",
            "async": true
          }
        ]
      }
    ]
  }
}
```

### 記録項目 (JSONL, 1 行/ディスパッチ)

```json
{
  "ts": "2026-07-04T14:30:00+09:00",
  "session_id": "...",
  "agent_id": "...",
  "domain": "coding_complex",
  "rung": 1,
  "variant": "coder@opus",
  "requested_model": "claude-opus-4-8",
  "resolved_model": "claude-opus-4-8",
  "usage": { "input_tokens": 0, "output_tokens": 0 },
  "effort_level": "high",
  "verification": "pass",
  "failure_class": null,
  "escalated_from": "coder"
}
```

- `resolvedModel` を必ず記録する(availableModels 制約等で要求モデルと実行モデルがズレるケースの検出)。
- `async: true` でメインループをブロックしない。
- **レビュー起因の修正(2026-07-09)**: 当初実装は `verification`/`failure_class` を Hook 2 が state file の `history` に書いた内容から拾おうとしていたが、成功時は Hook 2 が state file 自体を削除するため `verification` は常に null になり、`failure_class` に至ってはどのパスでも Hook 3 に転記されず**フィールド自体が存在しなかった**(§7 の月次ループが機能しない不具合)。修正: Hook 2 が pass/fail いずれの場合も `agent_id` をキーにした一発読み切りの verdict ファイル(`.claude/router-state/<session>/verdict-<agent_id>.json`)を書き、Hook 3 がそれを読んで削除する。escalation state のライフサイクル(成功時にリセット/削除される)と、個々のディスパッチの検証結果というテレメトリを分離した。`rung` も同じ理由で state 依存をやめ、`variant` を policy の ladder に照合して直接算出する(成功してリセットされた state からは元の rung が読めないため)。

### このログで回す運用ループ(月次)

1. **偽エスカレーション率**: `failure_class=capability_failure` でエスカレーション後に成功したもののうち、実際は環境要因/検証スクリプト不備だったもの → env_error_patterns と verifier を直す
2. **無駄 Opus 率**: 初手 Opus 固定ドメインのうち、後から Sonnet で通ることが判明したタスク種 → ladder を見直す
3. **ドメイン別 $/成功タスク**: ladder 変更の効果測定の主指標

---

## 8. State Store 設計

- 置き場所: `$CLAUDE_PROJECT_DIR/.claude/router-state/<session_id>/<task_fingerprint>.json`
- task_fingerprint: `sha256(正規化した subagent_type + 正規化した prompt 先頭 500 文字)` の先頭 16 桁。バリアント suffix(`@high` 等)は**正規化で除去**してから hash する(rung が変わっても同一タスクと同定するため)
- スキーマ:

```json
{
  "domain": "coding_complex",
  "rung": 1,
  "env_attempts": 0,
  "total_attempts": 2,
  "history": [
    { "ts": "...", "variant": "coder", "model": "claude-sonnet-5",
      "verification": "fail", "failure_class": "capability_failure",
      "reason": "test_failure: 3 failed" }
  ]
}
```

- カウントのスコープは**タスク単位(task_fingerprint ごと)**。セッション通算ではない。あるタスクの失敗が別タスクの rung に影響することはない。セッション全体の安全弁は `total_attempts`(タスクごとの絶対上限)と、Hook 3 のコストログ監視。
- **成功時のリセット**: verification pass で該当タスクの rung / env_attempts / total_attempts をすべて 0 に戻す。次回の類似タスクは再び最安構成から始まる。
- **同一タスクの再ディスパッチを prompt hash で同定する**のがこの設計の急所。main agent が再試行時に prompt を書き換えると fingerprint がズレて rung=0 に戻る。対策として、Hook 2 の stderr メッセージで「再ディスパッチ時は元の prompt を変更するな。補足は description に書け」と main agent に指示し、さらに Hook 1 側で「fingerprint 不一致だが agent_type と時間近接が同じ」場合のフォールバック照合(直近 5 分以内の同 type 失敗レコード)を持つ。
- SessionEnd フックで state ディレクトリを掃除(7 日超は削除)。実装は SessionEnd フックではなく、Hook 1 の毎ディスパッチ末尾で日和見的に同等の TTL 掃除を行う(`prune_states()`)。機能的には等価(7 日超のファイルは次にどこかが呼ばれた時点で消える)だが、二度とディスパッチが来ないセッションでは掃除が起きない差分がある(review で指摘、意図的なトレードオフとして許容)。

### 8.1 レビュー起因の修正(2026-07-09, issue 0016 review)

実装後の multi-agent レビューで、上記フォールバック照合に**重大な設計不備**が見つかった: 当初実装は「同じ base agent + 直近 5 分以内 + エスカレーション中(rung>0 または env_attempts>0)」のみで照合していた。これは「reword された再ディスパッチ」と「たまたま同じ base agent に飛んだ無関係な別タスク」を区別できず、後者が前者の state を横取りしてルング0以外に誤ルーティングされ、かつ元タスクの state file が削除される(§8 の「あるタスクの失敗が別タスクの rung に影響することはない」という不変条件への違反)。

修正: `awaiting_redispatch` フラグを state に追加。Hook 2 が exit 2 で再ディスパッチを指示する**直前**にのみ `true` をセットし、Hook 1 は state を実際のディスパッチに使った**直後**に `false` へ戻す。フォールバック照合はこのフラグが `true` の record にのみヒットする — 「Hook 2 が再ディスパッチを要求してから、main agent がまだそれを実行していない」という短い窓だけが対象になり、無関係な同時多発タスクを巻き込まなくなった(完全な排他ではない: 同じ base agent が同時に複数エスカレーション中かつ両方が再ディスパッチ待ちの場合の理論的な取り違えは残るが、5 分ウィンドウ全体から「直近の redispatch 指示 1 件」まで露出を大幅に縮小)。

---

## 9. セキュリティ・ガバナンス

- security ドメインの keywords マッチは **deny ではなく Opus 固定 + 監査ログ**。業務上正当なタスク(セキュアコーディングレビュー等)をブロックしない。攻撃的タスクそのものの可否判断はフックの責務外(組織ポリシー/モデル側ガードレールの層)
- フックスクリプトは `settings.json`(git 管理)から参照し、スクリプト本体もリポジトリ管理でレビュー対象にする。settings.local.json での個人上書きは routing-policy には認めない(コスト統制が崩れるため)
- ZDR 前提の org では Fable 5 を ladder に入れない(そもそも ZDR org からは serve されない)
- **subagent_type はプロンプトインジェクション経由で main agent が攻撃者の意図した値を Task に渡す可能性があり、信頼境界の外側の入力として扱う**(security review, 2026-07-09)。この値からエージェント名を組み立ててファイルパスに変換する箇所(`.claude/agents/<name>.md` の解決、`gen_agent_variants.py` の生成先)はすべてパストラバーサル対策(`../` 等を含む名前を拒否)を通す。keyword マッチによる Opus 強制ルーティング自体(上記)は設計どおりで対処不要だが、コスト増幅のベクトルにはなり得る点は認識しておく。

---

## 10. 段階的導入計画

| Phase | 内容 | 完了条件 |
|---|---|---|
| 0. 仕様検証 (1-2 日) | **完了 (2026-07-07)** — (a) PASS (b) PASS(要 run_in_background: false 注入) (c) PASS。詳細 §10.1 | 3 点の実機挙動をメモ化 ✓ |
| 1. 観測のみ (1 週間) | Hook 3 のみ導入。現状のモデル/コスト分布のベースライン取得 | ドメイン別 $/task のベースライン |
| 2. dispatch 導入 | Hook 1 + バリアント生成。エスカレーションなし・静的ルーティングのみ | ルーティング事故ゼロで 1 週間 |
| 3. escalation 導入 | Hook 2 追加。**失敗トリアージ(§6)込みで**、coding ドメインのみで開始 | 偽エスカレーション率 < 20% |
| 4. 全ドメイン展開 + 月次チューニング | policy JSON の閾値運用へ移行 | — |

### 10.1 Phase 0 検証結果(2026-07-07, Claude Code v2.1.202, macOS / issue 0003)

検証方法: スクラッチプロジェクトに PreToolUse(Task)/PostToolUse(Task)/SubagentStart/SubagentStop
の全ログ取りフックと echo エージェント 3 種(base=haiku / -high=sonnet+effort high /
@max=sonnet+effort max)を置き、`claude -p --output-format json` で実行して全フック stdin を記録。

| # | 検証項目 | 結果 | 観測事実 |
|---|---|---|---|
| a | updatedInput で subagent_type 書き換え | **PASS** | Hook 1 が `echo-agent`→`echo-agent-high` に書き換え。SubagentStart の `agent_type` がバリアント名になり、バリアント側プロンプトの応答マーカー(`HIGH_PONG`)が返った |
| b | PostToolUse(Task) exit 2 → 再ディスパッチ | **PASS**(条件付き) | 同期実行時のみ成立。stderr の指示どおり main が**同一 prompt・元の subagent_type** で 2 回目の Task を発行(PreToolUse ログ 2 件、prompt 一字一句同一) |
| c | バリアント frontmatter の model/effort 適用 | **PASS** | tool_response の `resolvedModel: claude-sonnet-5`、SubagentStop の `effort: {"level": "high"}` / `{"level": "max"}` で確認 |

追加の発見(設計に影響):

1. **Task はデフォルト非同期**: 素の Task は `tool_response = {"isAsync": true, "status":
   "async_launched", ...}` で即 PostToolUse が発火し、成果物・usage が無い。updatedInput で
   `run_in_background: false` を注入すると同期になり、`status: "completed"` + `content` +
   `resolvedModel` + `usage` が PostToolUse に届く(Hook 2 の前提条件)。
2. **`@` 付きエージェント名は動作する**が、公式ドキュメントの name 制約は「小文字+ハイフン」。
   将来バージョンで拒否されるリスクあり。生成スクリプトはサフィックス区切り文字を設定可能にする。
3. **モデル非対応の effort レベルは黙って落ちる**: haiku + `effort: max` は SubagentStop で
   `effort: null`(適用されず、エラーにもならない)。ladder 定義時はモデルが対応する effort
   レベルのみ使うこと(sonnet: high/max は確認済み)。
4. 観測スキーマ(フック実装が依存してよいフィールド):
   - PreToolUse(Task) stdin: `tool_input.{subagent_type, prompt, description}`, `session_id`,
     `permission_mode`, `transcript_path`
   - PostToolUse(Task) stdin(同期時): `tool_response.{status, agentType, agentId, content[],
     resolvedModel, totalDurationMs, totalTokens, usage}` と書き換え**後**の `tool_input`
   - SubagentStart stdin: `agent_id`, `agent_type`
   - SubagentStop stdin: `agent_id`, `agent_type`, `agent_transcript_path`,
     `last_assistant_message`, `effort.level`
5. ヘッドレス `claude -p --output-format json` の結果 JSON には `modelUsage`(モデル ID 別の
   トークン/コスト内訳)があり、Phase 1 のベースライン取得にそのまま使える。
6. **ディスパッチツールの実名は "Agent"**(v2.1 系)。settings の matcher は旧名 "Task" でも
   エイリアスとして発火するが、**フック stdin の `tool_name` は "Agent"** で渡ってくる。
   `tool_name == "Task"` でガードすると黙って素通りする(実装時に実際に踏んだ罠)。
   matcher は `"Task|Agent"`、コード側は両名を受理すること。

v0.1 の不確実点はすべて解消。updatedInput の Task フィールド書き換えは実機確認済みで、
deny+reason フォールバック(§4)は不要になった。

---

## 11. 既知の限界・非対応事項

1. **main agent 自体のモデル切替はできない**: hooks が制御できるのはサブエージェントのディスパッチ。Router 本体のモデルはセッション設定に従う(Router は分解とディスパッチだけなので低 effort 構成で十分、が前提)。粗い全体制御としては環境変数 `CLAUDE_CODE_SUBAGENT_MODEL` も存在するが、ドメイン別ルーティングには使えない
2. **タスク分類の精度は subagent_type 規約に依存**: Router が type を雑に選ぶと全部 default_domain に落ちる。CLAUDE.md での規約徹底が前提条件
3. **環境エラー判定は正規表現ベース**: 未知のエラーパターンは capability_failure に倒れる設計(§6)。月次レビューでパターンを育てる運用が前提
4. **ベンチマーク前提の鮮度**: 本ポリシーの ladder は 2026-07 時点の Sonnet 5 / Opus 4.8 のコスト-性能グラフに基づく。モデル更新・価格改定(Sonnet 5 導入価格は 8/31 まで)のたびに policy JSON の見直しが必要
5. **フォールバック照合(§8.1)は排他的ロックではない**: `awaiting_redispatch` により通常のタスク横取りは防げるが、同じ base agent が同時に 2 タスク以上エスカレーション中で、両方が再ディスパッチ待ちの状態が重なった場合、理論上はどちらの再試行がどちらの record にマッチするか取り違え得る。task_fingerprint に main agent 側の一意な呼び出し ID を含められるようになれば解消するが、現状の Task ツール stdin にその ID は無い(§10.1)
