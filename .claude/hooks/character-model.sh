#!/bin/bash
# 人物役(character-actor・character-chat)を起こすとき、環境変数があればモデルと effort を差し替える。
# エージェントの定義(.claude/agents/)の frontmatter は環境変数を読めないので、ここで Agent の引数に足す。無ければ定義の値のまま。
# 変数は python の `claude -p`(ai/claude_code/models.py)と同じで、.env にも書ける。
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

setting() {
  local value="${!1:-}"
  [ -n "$value" ] || value=$(sed -n "s/^$1=//p" .env 2>/dev/null | tail -n 1 | tr -d "\"' \r")
  printf '%s' "$value"
}

model=$(setting DEM_CLAUDE_AI_CHARACTER_MODEL)
effort=$(setting DEM_CLAUDE_AI_CHARACTER_EFFORT)
[ -n "$model$effort" ] || exit 0
# Agent の model は系列の名前だけを受ける
for family in opus sonnet haiku fable; do
  [[ "$model" == *"$family"* ]] && model=$family
done

jq -c --arg model "$model" --arg effort "$effort" '
  select(.tool_input.subagent_type // "" | IN("character-actor", "character-chat"))
  | {hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "allow",
      updatedInput: (.tool_input
        + (if $model != "" then {model: $model} else {} end)
        + (if $effort != "" then {effort: $effort} else {} end))}}'
