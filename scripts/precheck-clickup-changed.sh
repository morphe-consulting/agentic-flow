#!/bin/sh
# Kept so existing automations and hooks that call this path keep working; the logic is in precheck_clickup_changed.py.
d=$(cd "$(dirname "$0")" && pwd)
py=$(command -v python3 || echo /usr/bin/python3)
exec "$py" -I "$d/precheck_clickup_changed.py" "$@"
