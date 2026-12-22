#!/usr/bin/env python3
"""Precheck: run when tasks in a ClickUp space changed since this automation's last allowed run, or
when that run is older than max-idle minutes; skip otherwise. Fails open: no token, an API error or a
bad answer all mean "run". (precheck-clickup-changed.sh calls this.)

    precheck_clickup_changed.py <state-name> <workspace-id> <space-id> [max-idle-minutes]
"""
import json, pathlib, sys, time, urllib.parse, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import afp_lib as af

name, team, space = sys.argv[1:4]
max_idle = int(sys.argv[4]) if len(sys.argv) > 4 else 180
cfg = af.load()
d = af.runner_dir(cfg) / "prechecks" / "state"; d.mkdir(parents=True, exist_ok=True)
f = d / f"{name}.last"
now = int(time.time() * 1000)


def allow(why):
    f.write_text(str(now)); print(f"run: {why}"); sys.exit(0)


try:
    last = int(f.read_text().strip())
except Exception:
    allow("first check")
if (now - last) // 60000 >= max_idle:
    allow(f"over {max_idle} min since the last run")
tok = af.secret_get(cfg["tracker"]["token_secret"])
if not tok:
    allow(f"no tracker token '{cfg['tracker']['token_secret']}' stored")
q = urllib.parse.urlencode([("space_ids[]", space), ("date_updated_gt", last - 120000), ("include_closed", "true"),
                            ("subtasks", "true"), ("page", "0")])
try:
    with urllib.request.urlopen(urllib.request.Request(f"https://api.clickup.com/api/v2/team/{team}/task?{q}",
                                                       headers={"Authorization": tok}), timeout=20) as r:
        n = len(json.load(r).get("tasks", []))
except Exception:
    allow("ClickUp check failed")
if n > 0:
    allow(f"{n} task(s) changed")
print("skip: nothing changed in ClickUp since the last run"); sys.exit(1)
