#!/bin/bash
# Cloud sessions only; on a runner machine this plugin's hooks stay silent.
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || { cat >/dev/null; exit 0; }
exec python3 "${CLAUDE_PLUGIN_ROOT}/cloud/review_signin_guard.py"
