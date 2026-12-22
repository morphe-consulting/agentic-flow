# Interactive owner terminals only. Never enter the router in an agent's child shell.
if [[ -o interactive && -t 0 && -t 1 && -z "$EXECUTABLE_TERMINAL_ACTIVE" && -z "$AGENTIC_FLOW_TERMINAL_ACTIVE" \
      && -z "$CLAUDECODE" && -z "$CODEX_THREAD_ID" && -z "$SSH_ORIGINAL_COMMAND" \
      && ( -z "$SSH_CONNECTION" || -n "$TMUX" ) ]] && command -v agent >/dev/null 2>&1; then
  if [[ "$PWD" == "$HOME" ]]; then
    # The code root, as manage.py and paths.cjs read it (a leading ~ means the home folder).
    local code_root="${EXECUTABLE_CODE_ROOT:-${AGENTIC_FLOW_CODE_ROOT:-$HOME/code}}"
    [[ "$code_root" == "~"* ]] && code_root="$HOME${code_root#\~}"
    agent --project "$code_root"
  else
    agent
  fi
fi
