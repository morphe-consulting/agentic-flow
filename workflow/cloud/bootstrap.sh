#!/bin/bash
# Cloud-only start-up: make the absolute paths that repos and AGENTS.md files reference
# resolve to this plugin, and put the workflow commands on PATH.
# Does nothing outside cloud sessions (CLAUDE_CODE_REMOTE is never "true" locally).
cat >/dev/null
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || exit 0
ROOT="${CLAUDE_PLUGIN_ROOT:?}"
link() {  # link <target> <path>; never replaces a real directory
  mkdir -p "$(dirname "$2")"
  if [ -e "$2" ] && [ ! -L "$2" ]; then return 0; fi
  ln -sfn "$1" "$2"
}
BIN="${AGENTIC_FLOW_BIN_DIR:-/usr/local/bin}"
mkdir -p "$BIN"
# Older repositories name the workflow by an absolute path under a home folder that does not
# exist in the cloud (for example /Users/<name>/code/executable-workflow/POLICY.md in a CLAUDE.md).
# Those home folders are read from the instruction files of the repositories in this session, and
# from AGENTIC_FLOW_LEGACY_HOMES (colon-separated) when it is set; each gets a link to this plugin
# so the references still resolve. Only /Users/<name> and /home/<name> are accepted.
homes="$HOME"
found="$( { for base in "${CLAUDE_PROJECT_DIR:-$PWD}" "$(dirname "${CLAUDE_PROJECT_DIR:-$PWD}")"; do
    find "$base" -maxdepth 3 \( -name CLAUDE.md -o -name AGENTS.md \) -not -path '*/node_modules/*' -type f 2>/dev/null
  done | sort -u | head -200 | while IFS= read -r f; do
    grep -oE '/(Users|home)/[A-Za-z0-9._-]+/(code/executable-workflow|\.local/share/(executable-workflow|agentic-flow))' "$f" 2>/dev/null
  done; printf '%s' "${AGENTIC_FLOW_LEGACY_HOMES:-}" | tr ':' '\n'; } \
  | grep -oE '^/(Users|home)/[A-Za-z0-9._-]+' | sort -u | head -20 )"
[ -n "$found" ] && homes="$homes
$found"
printf '%s\n' "$homes" | while IFS= read -r home; do
  link "$ROOT" "$home/code/executable-workflow"
  link "$home/code/executable-workflow" "$home/.local/share/executable-workflow"
  link "$home/code/executable-workflow" "$home/.local/share/agentic-flow"
  mkdir -p "$home/.local/state/executable-workflow"
done
rm -f /tmp/executable-workflow-bootstrap.done
# The workflow command. `agentic-flow <command>` and `afp workflow <command>` are its names;
# `executable-workflow <command>` is the name older repositories call and stays as a forwarder. Both wait for the background installs.
cat > "$BIN/executable-workflow" <<EOS
#!/bin/sh
# Codex, Grok and the Python libraries install in the background at session start; give
# that up to two minutes to finish so an early review handoff still reaches them.
i=0
while [ ! -e /tmp/executable-workflow-bootstrap.done ] && [ \$i -lt 120 ]; do sleep 2; i=\$((i+2)); done
exec python3 "$ROOT/manage.py" "\$@"
EOS
chmod +x "$BIN/executable-workflow"
printf '#!/bin/sh\nexec "%s" "$@"\n' "$BIN/executable-workflow" > "$BIN/agentic-flow"
chmod +x "$BIN/agentic-flow"
if ! command -v afp >/dev/null 2>&1; then
cat > "$BIN/afp" <<EOS
#!/bin/sh
# Cloud sessions have no agentic-flow install; this covers the one command the workflow needs.
if [ "\$1" != workflow ]; then echo "afp: only 'afp workflow <command>' is available in a cloud session" >&2; exit 2; fi
shift
case "\$1" in
  review) shift; set -- qa "\$@" ;;
  review-file) shift; set -- qa-file "\$@" ;;
  cleanup) shift; set -- worktree-cleanup "\$@" ;;
esac
exec "$BIN/executable-workflow" "\$@"
EOS
chmod +x "$BIN/afp"
fi
cat > "$BIN/codex-signin" <<'EOS'
#!/bin/bash
# Signs Codex in with your ChatGPT account (device code), so reviews use your plan.
# Prints a link and a one-time code; the sign-in keeps waiting in the background
# until you approve it. Needs auth.openai.com and chatgpt.com in the environment's
# allowed domains, and device-code sign-in turned on in ChatGPT's security settings.
if codex login status >/dev/null 2>&1; then codex login status; exit 0; fi
log=/tmp/codex-signin.log pid=/tmp/codex-signin.pid
if ! { [ -f "$pid" ] && kill -0 "$(cat "$pid")" 2>/dev/null; }; then
  : > "$log"
  nohup codex login --device-auth >"$log" 2>&1 </dev/null &
  echo $! > "$pid"
fi
for _ in $(seq 1 30); do
  grep -qE "https://|[Ee]rror" "$log" 2>/dev/null && break
  sleep 1
done
sed -E 's/\x1b\[[0-9;]*m//g' "$log"
echo
echo "Open the link, enter the code and approve. Check with: codex login status"
EOS
chmod +x "$BIN/codex-signin"
cat > "$BIN/grok-signin" <<'EOS'
#!/bin/bash
# Signs Grok in with your xAI account (device code), so the second review pass uses your plan.
# Prints a link and a one-time code; the sign-in keeps waiting in the background until you approve it.
# Needs accounts.x.ai and grok.com in the environment's allowed domains.
signed_in() { out=$(grok models 2>&1) && printf '%s' "$out" | grep -qi 'logged in' && ! printf '%s' "$out" | grep -qi 'not logged in'; }
if signed_in; then printf '%s\n' "$out" | head -1; exit 0; fi
log=/tmp/grok-signin.log pid=/tmp/grok-signin.pid
if ! { [ -f "$pid" ] && kill -0 "$(cat "$pid")" 2>/dev/null; }; then
  : > "$log"
  nohup grok login --device-auth >"$log" 2>&1 </dev/null &
  echo $! > "$pid"
fi
for _ in $(seq 1 30); do
  grep -qE "https://|[Ee]rror" "$log" 2>/dev/null && break
  sleep 1
done
sed -E 's/\x1b\[[0-9;]*m//g' "$log"
echo
echo "Open the link, enter the code and approve. Check with: grok models"
EOS
chmod +x "$BIN/grok-signin"
if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  echo "export EXECUTABLE_WORKFLOW_ROOT=$ROOT" >> "$CLAUDE_ENV_FILE"
  echo "export AGENTIC_FLOW_WORKFLOW_ROOT=$ROOT" >> "$CLAUDE_ENV_FILE"
fi
# Slow installs run in the background so the session starts immediately.
(
  python3 -c 'import tomlkit, yaml' 2>/dev/null || pip install --quiet --break-system-packages tomlkit pyyaml
  command -v codex >/dev/null 2>&1 || npm install -g @openai/codex
  # Grok (pinned) is the second review pass; its read-only sandbox needs bubblewrap on Linux.
  command -v grok >/dev/null 2>&1 || npm install -g @xai-official/grok@1.0.122
  command -v bwrap >/dev/null 2>&1 || { if [ "$(id -u)" = 0 ]; then apt-get install -y bubblewrap; else sudo -n apt-get install -y bubblewrap; fi; }
  # Codex review signs in with the environment's API key; the ChatGPT sign-in on the Mini does not carry over.
  if [ -n "${OPENAI_API_KEY:-}" ] && ! codex login status >/dev/null 2>&1; then
    printenv OPENAI_API_KEY | codex login --with-api-key
  fi
  touch /tmp/executable-workflow-bootstrap.done
) >>/tmp/executable-workflow-bootstrap.log 2>&1 </dev/null &
exit 0
