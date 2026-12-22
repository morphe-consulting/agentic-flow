#!/bin/sh
# Kept so existing automations and hooks that call this path keep working; the logic is in stop_hook_tests.py.
d=$(cd "$(dirname "$0")" && pwd)
py=$(command -v python3 || echo /usr/bin/python3)
exec "$py" -I "$d/stop_hook_tests.py" "$@"
