#!/bin/bash
# Runs session_hook.py (policy injection + bmad-loop relay) in cloud sessions only.
# On a runner machine the same hook is already wired in ~/.claude/settings.json, so the
# plugin stays silent there to avoid running it twice.
input=$(cat)
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || exit 0
event="${1:-SessionStart}"
# The policy is for development work: skip sessions with no repository checked out
# (claude.ai chats), unless a bmad-loop task needs its events relayed.
if [ "$event" = "SessionStart" ] && [ -z "${BMAD_LOOP_TASK_ID:-}" ]; then
  cwd=$(printf '%s' "$input" | python3 -c 'import json,sys
try: print(json.load(sys.stdin).get("cwd") or "")
except Exception: print("")' 2>/dev/null)
  cwd="${cwd:-$PWD}"
  has_repo=no
  if git -C "$cwd" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    has_repo=yes
  else
    for d in "$cwd"/*/; do [ -e "$d.git" ] && { has_repo=yes; break; }; done
  fi
  if [ "$has_repo" != yes ]; then
    # No repository: skip the policy but keep the question-prompt preference.
    python3 -c 'import json,sys; sys.path.insert(0, sys.argv[1]); import session_hook as s; print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": s.ASK_RULE.strip()}}))' "${CLAUDE_PLUGIN_ROOT}"
    exit 0
  fi
fi
printf '%s' "$input" | EXECUTABLE_POLICY_POINTER=1 exec python3 "${CLAUDE_PLUGIN_ROOT}/session_hook.py" "$event"
