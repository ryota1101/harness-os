# Model/Effort Router 設計書
## Claude Code Hooks によるモデル・effort 自動ルーティング & エスカレーション

- **版数**: v0.1 (Draft)
- **作成日**: 2026-07-02
- **対象**: Router + Sub-agents 構成の harness platform への組み込み
- **前提バージョン**: Claude Code v2.1.x 以降(PreToolUse の updatedInput、SubagentStart/Stop、effort フィールド対応版)

---

## 1. 目的と背景

Sonnet 5 / Opus 4.8 のコスト-性能フロンティアはタスクドメインごとに形が異なる:

| ドメイン | 傾向 | 帰結 |
|---|---|---|
| Agentic search / 調査 | Sonnet 5 の high〜xhigh が Opus と同等以上のコスト効率 | effort 段階を刻む価値あり |
| Computer use / コーディング(複雑) | Sonnet 5 max が Opus high に dominated | Sonnet の effort を刻まず Opus へ直行 |
| 知識労働(分析・要約) | Sonnet 5 が Opus と同等〜上回る | Sonnet で完結、エスカレーション不要 |

このドメイン別ポリシーを、モデルのプロンプト解釈(確率的)ではなく **hooks(決定論的)** で強制するのが本設計の目的。

**設計原則**: prevention layer(PreToolUse でのルーティング強制)と correction layer(SubagentStop/Stop での検証・エスカレーション)の 2 層構造。既存 harness の prevention/correction フレームワークにそのまま対応させる。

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
│   ├─ router-dispatch.sh                                 │
│   ├─ タスク分類 (静的シグナル + subagent_type)            │
│   ├─ エスカレーション状態の読込 (state file)              │
│   └─ updatedInput で model / prompt を上書き             │
│      │                                                  │
│      ▼                                                  │
│  Sub-agent 実行 (model/effort 確定済み)                  │
│      │                                                  │
│      ▼                                                  │
│  [Hook 2] SubagentStop                                  │
│   ├─ verify-and-escalate.sh                             │
│   ├─ 成果物検証 (テスト / schema / 完了条件)              │
│   ├─ 失敗 → state file にエスカレーション予約 + exit 2    │
│   │        (stderr で「モデルを上げて再実行せよ」を通知)    │
│   └─ 成功 → exit 0                                      │
│      │                                                  │
│      ▼                                                  │
│  [Hook 3] PostToolUse (matcher: Task)                   │
│   ├─ cost-logger.sh                                     │
│   └─ resolvedModel + usage をコストログへ記録             │
└─────────────────────────────────────────────────────────┘
```

### 責務分離

| コンポーネント | 責務 | 実装 |
|---|---|---|
| Router (main agent) | タスク分解・ディスパッチ。**モデル選択はしない** | CLAUDE.md 指示 |
| Hook 1: dispatch | ドメイン分類 → model 決定(決定論的) | PreToolUse + updatedInput |
| Hook 2: escalation | 検証 → 失敗時の再実行強制 | SubagentStop + exit 2 |
| Hook 3: telemetry | モデル別コスト実績の記録 | PostToolUse |
| State store | エスカレーション段数・試行履歴 | JSON ファイル (session/agent 単位) |

---

## 3. ルーティングポリシー定義

ポリシーはコードから分離し、`routing-policy.json` で宣言的に管理する(閾値チューニングをデプロイなしで回すため)。

```json
{
  "version": "2026-07-02",
  "domains": {
    "knowledge_work": {
      "match": { "subagent_types": ["summarizer", "analyst", "doc-writer"] },
      "ladder": [
        { "model": "claude-sonnet-5" }
      ],
      "note": "GDPval で Opus 同等以上。エスカレーション先なし"
    },
    "search": {
      "match": { "subagent_types": ["researcher", "web-searcher"] },
      "ladder": [
        { "model": "claude-sonnet-5" },
        { "model": "claude-sonnet-5", "effort_hint": "high" },
        { "model": "claude-sonnet-5", "effort_hint": "max" }
      ],
      "note": "BrowseComp では Sonnet high/xhigh が Opus と同等以上。モデル切替せず effort だけ上げる"
    },
    "coding_routine": {
      "match": {
        "subagent_types": ["coder"],
        "signals": { "max_changed_files": 3, "has_existing_tests": true }
      },
      "ladder": [
        { "model": "claude-sonnet-5" },
        { "model": "claude-opus-4-8" }
      ]
    },
    "coding_complex": {
      "match": {
        "subagent_types": ["coder"],
        "signals": { "min_changed_files": 4 }
      },
      "ladder": [
        { "model": "claude-sonnet-5", "effort_hint": "high" },
        { "model": "claude-opus-4-8" }
      ],
      "note": "SWE-bench Pro 差 6pt。Sonnet の effort 段階は 1 段のみ、粘らない"
    },
    "computer_use": {
      "match": { "subagent_types": ["browser-operator", "gui-agent"] },
      "ladder": [
        { "model": "claude-sonnet-5" },
        { "model": "claude-opus-4-8" }
      ],
      "note": "Sonnet max は Opus high に dominated。Sonnet 内で effort を刻まない"
    },
    "security": {
      "match": { "keywords": ["exploit", "vulnerability", "pentest", "CVE"] },
      "ladder": [
        { "model": "claude-opus-4-8" }
      ],
      "note": "Sonnet 5 は攻撃的セキュリティ非対応。初手 Opus 固定"
    }
  },
  "default_domain": "coding_routine",
  "escalation": {
    "max_attempts_per_rung": 1,
    "verification_failures_to_escalate": 1
  }
}
```

### effort に関する制約(重要・要検証)

- Sonnet 5 は **adaptive thinking がデフォルト**で、API 上は manual extended thinking(budget_tokens 指定)が 400 エラーになる。Claude Code 側での effort 指定方法(セッション設定 / サブエージェント frontmatter / Task 入力)はバージョン依存のため、**導入前に実機で仕様確認すること**。
- フック入力には `effort: { level }` が載るため**読み取りは可能**。書き込み(サブエージェント単位の effort 上書き)が updatedInput 経由でできるかは未確認。できない場合、effort ladder は「プロンプトへの effort 指示文注入」(updatedInput で prompt 末尾に追記)で代替する。この代替は決定論的だが、モデルが指示に従う保証は adaptive thinking の裁量に委ねられる点でやや弱い。**本設計の最大の不確実点はここ**。

---

## 4. Hook 1: PreToolUse — router-dispatch

### 設定 (`.claude/settings.json`)

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Task",
        "hooks": [
          {
            "type": "command",
            "command": "$CLAUDE_PROJECT_DIR/.claude/hooks/router-dispatch.sh"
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
  ├─ session_id + タスク指紋 (prompt の hash) で state file を引く
  │
  ├─ [分類] routing-policy.json の match 規則を上から評価
  │    1. subagent_type 完全一致
  │    2. keywords (prompt 内の禁止/固定ワード)
  │    3. signals (プロンプト内に埋め込まれた静的メタデータ)
  │    → ヒットしなければ default_domain
  │
  ├─ [段数決定] state file の escalation_rung (初回は 0)
  │    → ladder[rung] から model / effort_hint を取得
  │
  └─ [出力] hookSpecificOutput.updatedInput で
       - tool_input.model を上書き
       - effort_hint があれば tool_input.prompt 末尾に effort 指示を追記
```

### 出力例

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PreToolUse",
    "permissionDecision": "allow",
    "permissionDecisionReason": "domain=coding_complex rung=1 -> opus-4-8",
    "updatedInput": {
      "model": "claude-opus-4-8",
      "prompt": "<元の prompt>\n\n[router] 前回試行が検証に失敗したため上位モデルで再実行。前回の失敗理由: <verification log 要約>"
    }
  }
}
```

### 設計判断

- **分類は LLM を使わず静的規則のみ**。毎ディスパッチに分類用 LLM 呼び出しを挟むとレイテンシとコストが Router 全体の overhead になる。曖昧なケースは subagent_type の設計(呼び出し側の規約)で吸収する。つまり「Router が正しい subagent_type を選ぶ」ことを CLAUDE.md で規約化し、フックはそれを信頼して機械的にマップする。
- 分類に迷うタスクが実運用で頻出したら、その時点で初めて Haiku による事前分類フック(prompt type hook)を検討する。最初から入れない。

---

## 5. Hook 2: SubagentStop — verify-and-escalate

### 設定

```json
{
  "hooks": {
    "SubagentStop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "$CLAUDE_PROJECT_DIR/.claude/hooks/verify-and-escalate.sh",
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
stdin JSON 読込 (agent_id, agent_type, transcript_path)
  │
  ├─ [検証] ドメイン別 verifier を実行
  │    coding:       関連テスト実行 (変更ファイルから test target を解決)
  │    search:       出力の構造検証 (引用 URL の存在、必須セクション)
  │    knowledge:    schema / フォーマット検証
  │    computer_use: 完了条件アサーション (期待ファイル/状態の存在確認)
  │
  ├─ [成功] state file の rung をリセット、成功ログ → exit 0
  │
  └─ [失敗]
       ├─ ladder に次の rung がある
       │    → state file: rung++ / 失敗理由を記録
       │    → stderr: "検証失敗: <理由>。同一タスクを再ディスパッチせよ。
       │               次回はルーターが上位構成を自動選択する"
       │    → exit 2 (サブエージェント終了を拒否 → main agent が再試行)
       │
       └─ ladder 末尾 (Opus でも失敗)
            → stderr: "最上位構成でも検証失敗。人間レビューへ" → exit 0
              (無限ループ防止のため exit 2 は使わない)
```

### 設計判断

- **exit 2 の連鎖による無限ループが最大のリスク**。防止策は 2 つ:
  1. ladder 末尾では必ず exit 0 で抜ける
  2. state file に `total_attempts` を持ち、ドメイン不問の絶対上限(例: 4)で強制終了
- 検証スクリプト自体の実行時間が長い(テストスイート等)場合、timeout 120s で足りるかをドメインごとに調整する。テストが重いリポジトリでは「変更ファイルに対応するテストだけ」に絞る解決を先に済ませること。
- SubagentStop の exit 2 は「サブエージェントに継続を強制」する挙動のため、**再試行が同一サブエージェント内で行われるか、main agent 経由の再ディスパッチになるかは実装バージョンで挙動確認が必要**。前者の場合、モデル切替は次のディスパッチまで効かないため、stderr のメッセージ設計を「一旦終了して main に差し戻す」誘導にするなどの調整が要る。ここは PoC での検証項目 #1。

---

## 6. Hook 3: PostToolUse — cost-logger

### 設定

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Task",
        "hooks": [
          {
            "type": "command",
            "command": "$CLAUDE_PROJECT_DIR/.claude/hooks/cost-logger.sh",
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
  "ts": "2026-07-02T14:30:00+09:00",
  "session_id": "...",
  "agent_id": "...",
  "domain": "coding_complex",
  "rung": 1,
  "requested_model": "claude-opus-4-8",
  "resolved_model": "claude-opus-4-8",
  "usage": { "input_tokens": 0, "output_tokens": 0 },
  "effort_level": "high",
  "verification": "pass",
  "escalated_from": "claude-sonnet-5"
}
```

- `resolvedModel` を必ず記録する(availableModels 制約等で要求モデルと実行モデルがズレるケースの検出)。
- `async: true` でメインループをブロックしない。

### このログで回す運用ループ(月次)

1. **偽エスカレーション率**: 「Sonnet で失敗 → Opus で成功」のうち、失敗理由が検証スクリプトの不備だったもの → verifier を直す
2. **無駄 Opus 率**: 初手 Opus 固定ドメインのうち、後から Sonnet で通ることが判明したタスク種 → ladder を見直す
3. **ドメイン別 $/成功タスク**: ladder 変更の効果測定の主指標

---

## 7. State Store 設計

- 置き場所: `$CLAUDE_PROJECT_DIR/.claude/router-state/<session_id>/<task_fingerprint>.json`
- task_fingerprint: `sha256(subagent_type + 正規化した prompt 先頭 500 文字)` の先頭 16 桁
- スキーマ:

```json
{
  "domain": "coding_complex",
  "rung": 1,
  "total_attempts": 2,
  "history": [
    { "ts": "...", "model": "claude-sonnet-5", "verification": "fail", "reason": "test_failure: 3 failed" }
  ]
}
```

- **同一タスクの再ディスパッチを prompt hash で同定する**のがこの設計の急所。main agent が再試行時に prompt を書き換えると fingerprint がズレて rung=0 に戻る。対策として、Hook 2 の stderr メッセージで「再ディスパッチ時は元の prompt を変更するな。補足は description に書け」と main agent に指示し、さらに Hook 1 側で「fingerprint 不一致だが agent_type と時間近接が同じ」場合のフォールバック照合(直近 5 分以内の同 type 失敗レコード)を持つ。
- SessionEnd フックで state ディレクトリを掃除(7 日超は削除)。

---

## 8. セキュリティ・ガバナンス

- security ドメインの keywords マッチは **deny ではなく Opus 固定 + 監査ログ**。業務上正当なタスク(セキュアコーディングレビュー等)をブロックしない。攻撃的タスクそのものの可否判断はフックの責務外(組織ポリシー/モデル側ガードレールの層)
- フックスクリプトは `settings.json`(git 管理)から参照し、スクリプト本体もリポジトリ管理でレビュー対象にする。settings.local.json での個人上書きは routing-policy には認めない(コスト統制が崩れるため)
- ZDR 前提の org では Fable 5 を ladder に入れない(そもそも ZDR org からは serve されない)

---

## 9. 段階的導入計画

| Phase | 内容 | 完了条件 |
|---|---|---|
| 0. 仕様検証 (2-3 日) | (a) Task tool の model 上書きが updatedInput で効くか (b) SubagentStop exit 2 後の再試行経路 (c) effort のサブエージェント単位制御可否 | 3 点の実機挙動をメモ化 |
| 1. 観測のみ (1 週間) | Hook 3 のみ導入。現状のモデル/コスト分布のベースライン取得 | ドメイン別 $/task のベースライン |
| 2. dispatch 導入 | Hook 1 追加。エスカレーションなし・静的ルーティングのみ | ルーティング事故ゼロで 1 週間 |
| 3. escalation 導入 | Hook 2 追加。coding ドメインのみで開始 | 偽エスカレーション率 < 20% |
| 4. 全ドメイン展開 + 月次チューニング | policy JSON の閾値運用へ移行 | — |

Phase 0 を飛ばさないこと。特に effort 制御(§3 の制約)と SubagentStop の再試行経路(§5)は、ドキュメントとバージョン差分で挙動が変わりうる領域で、ここが想定と違うと Hook 2 の設計が変わる。

---

## 10. 既知の限界・非対応事項

1. **main agent 自体のモデル切替はできない**: hooks が制御できるのはサブエージェントのディスパッチ。Router 本体のモデルはセッション設定に従う(Router は分解とディスパッチだけなので Sonnet-low 相当で十分、が前提)
2. **effort の直接制御は未確定**(§3)。プロンプト注入代替は非決定的
3. **タスク分類の精度は subagent_type 規約に依存**: Router が type を雑に選ぶと全部 default_domain に落ちる。CLAUDE.md での規約徹底が前提条件
4. **ベンチマーク前提の鮮度**: 本ポリシーの ladder は 2026-07 時点の Sonnet 5 / Opus 4.8 のコスト-性能グラフに基づく。モデル更新・価格改定(Sonnet 5 導入価格は 8/31 まで)のたびに policy JSON の見直しが必要
