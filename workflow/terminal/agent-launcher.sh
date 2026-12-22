#!/bin/sh
# Keep a running task alive across terminal/SSH disconnects when tmux is available.
export EXECUTABLE_TERMINAL_ACTIVE=1 AGENTIC_FLOW_TERMINAL_ACTIVE=1
# the agentic-flow name for the install folder (decision 131); the old name wins when both are set
[ -z "${EXECUTABLE_WORKFLOW_HOME:-}" ] && [ -n "${AGENTIC_FLOW_HOME:-}" ] && export EXECUTABLE_WORKFLOW_HOME="$AGENTIC_FLOW_HOME"
# The install link that `agentic-flow globals` keeps pointed at wherever this repo is checked out;
# the link under the earlier name is used on a machine that has only that one.
AGENT_HOME="${EXECUTABLE_WORKFLOW_HOME:-}"
if [ -z "$AGENT_HOME" ]; then
  AGENT_HOME="$HOME/.local/share/agentic-flow"
  [ -e "$AGENT_HOME/terminal/agent.cjs" ] || AGENT_HOME="$HOME/.local/share/executable-workflow"
fi
AGENT="$AGENT_HOME/terminal/agent.cjs"
case "${1:-}" in
  --doctor|--help) exec node "$AGENT" "$@" ;;
esac
if [ -t 0 ] && [ -t 1 ] && [ -z "${TMUX:-}" ] && command -v tmux >/dev/null 2>&1; then
  exec tmux new-session -s "agent-$(date +%Y%m%d-%H%M%S)-$$" -c "$PWD" node "$AGENT" "$@"
fi
exec node "$AGENT" "$@"
