# claude_code

生成を Claude Code(`claude -p`)にやらせるための client と、検証の処理。
生成そのもの(人物・出来事・話)は `data_access_logic/` の入口(`GenerateCharacter` / `GenerateEvent` など)にあり、
AI を `ai` 引数(`data_access_logic/ai_client.py` の `AIClient`)で受け取る。既定はここの `ai_client`。

```
ai/claude_code/
  ai_client.py            `generate(prompt, 出力のモデル, ...)`。出力のモデルの json schema を渡して
                          `claude -p --output-format json --json-schema …` を subprocess で呼び、そのモデルで返す(得られなければ None)
  models.py               渡すモデルと effort(環境変数か既定)
  fact_checker.py         oracle・ミームを Dラボのナレッジとネット検索で検め、妥当性と補足を本文の末尾の `# 検証結果` の節に書く
```

## 仕組み

- 各呼び出しは `--tools ""`(道具なし。`tools=` を渡したときだけその道具を許す。事実確認は `WebSearch` / `WebFetch` / `ToolSearch` と Dラボの MCP)・`--no-session-persistence`・`--system-prompt`
  で、単発の「プロンプト → JSON」に絞る。カレントは一時ディレクトリにして、
  このリポジトリの `CLAUDE.md` や設定を読み込ませない
- モデルと effort は `models.py` が下の環境変数から決め、`--model` `--effort` に渡す。人物の目の段(人物モード・決まった居場所の下書き)は `character()`、ほかは `base()`
- 認証は CLI に任せる(`claude login` 済みか `ANTHROPIC_API_KEY`)

## 環境変数(`.env` でよい)

| 変数                    | 意味                                                                                                 |
| ----------------------- | ---------------------------------------------------------------------------------------------------- |
| `DEM_CLAUDE_AI_COMMAND` | 実行する CLI。既定 `claude`                                                                          |
| `DEM_CLAUDE_AI_MODEL` / `DEM_CLAUDE_AI_EFFORT` | 既定のモデルと effort。無ければ `claude-opus-5-6` / `high` |
| `DEM_CLAUDE_AI_CHARACTER_MODEL` / `DEM_CLAUDE_AI_CHARACTER_EFFORT` | 人物の目の段のモデルと effort。無ければ `claude-opus-5-6` / `medium`。人物役のエージェント(`scene-actor`・`character-chat`)にも、起こすときに PreToolUse フック(`.claude/hooks/character-model.sh`)が当てる(無ければ `.claude/agents/` の定義の値。一言ずつ何度も回す `character-chat` は `medium`、いくつもの場面を一度に演じる `scene-actor` は決めず、セッションの effort で動く。エージェントのモデルは系列(opus・sonnet など)までしか選べない) |
| `DEM_CLAUDE_AI_TIMEOUT` | 一回の呼び出しを待つ秒数。既定 600。これより長く待たせる呼び出し(事実確認の 900 秒)だけが `timeout` を渡す |
| `DEM_CLAUDE_AI_DLAB_TOOLS` | 検める(`fact_checker.py`)ときに許す Dラボの道具。カンマ区切りの許可ルール、既定 `mcp__d-lab`。`claude mcp list` の Dラボのサーバー名に合わせて `mcp__<サーバー名>` にする。空にすると Dラボを使わない |
| `DEM_CLAUDE_AI_MCP_CONFIG` | MCP の道具を使わせる呼び出しで `--mcp-config` に渡すファイル。Dラボを claude.ai のコネクタ以外で繋ぐときに使う。既定なし |
