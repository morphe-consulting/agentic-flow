#!/usr/bin/env python3
"""Precheck for the agent runner: business hours, the overnight switch, the pacer and the hotfix exception.

    precheck_hours.py <project> [--space <workspace-id> <space-id>] [-- <next precheck and its args>]

Exit 0 = run, exit 1 = skip. A skipped run costs no model usage. (precheck-hours.sh calls this.)

Runs when any of these is true:
  1. It is business hours in the project's time zone (install settings: weekdays 8:00 to before 18:00
     by default; per project in the settings' "projects" entry).
  2. The overnight switch is on for this project (scripts/overnight.py on) and its end time is ahead.
  Even then, the pacer (scripts/pace.py) holds everything but hotfixes when usage is too low.
  3. The project's tracker space has a card tagged hotfix that an agent can move (triage, backlog,
     ready to start, in progress, in code review). The space comes from --space, or from the
     project's entry in the install settings. A hotfix check that cannot read the tracker skips.
When it would run and a next precheck follows `--`, that precheck decides instead.
"""
import datetime as dt, json, os, pathlib, subprocess, sys, urllib.parse, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import afp_lib as af
import host_pressure_precheck as pressure

ACTIVE = ["triage", "backlog", "ready to start", "in progress", "in code review"]


def parse(argv):
    project = argv[0] if argv else ""
    team = space = None; nxt = []
    i = 1
    while i < len(argv):
        if argv[i] == "--space" and i + 2 < len(argv) + 1:
            team, space = argv[i + 1], argv[i + 2]; i += 3
        elif argv[i] == "--":
            nxt = argv[i + 1:]; break
        else:
            i += 1
    return project, team, space, nxt


def in_hours(cfg, project):
    h = af.business_hours(cfg, project)
    now = dt.datetime.now(af.zone(cfg, h["tz"]))
    return now.isoweekday() in h["days"] and h["start"] <= now.hour < h["end"], now


def overnight_on(cfg, project, now):
    f = af.runner_dir(cfg) / "overnight.json"
    try:
        o = json.loads(f.read_text())
    except Exception:
        return None
    projects = [x.lower() for x in o.get("projects", ["all"])]
    try:
        until = dt.datetime.fromisoformat(o["until"]).replace(tzinfo=af.zone(cfg, o.get("tz")))
    except Exception:
        return None
    if ("all" in projects or any(project.lower().startswith(x) for x in projects)) and now < until:
        return o["until"]
    return None


def hotfixes(cfg, team, space):
    """Number of movable hotfix cards, or None when the tracker cannot be read."""
    if cfg["tools"]["work_tracker"] != "clickup":
        return None
    tok = af.secret_get(cfg["tracker"]["token_secret"])
    if not tok:
        return None
    q = [("space_ids[]", space), ("tags[]", "hotfix"), ("include_closed", "false"), ("subtasks", "true"),
         ("page", "0")] + [("statuses[]", s) for s in ACTIVE]
    req = urllib.request.Request(f"https://api.clickup.com/api/v2/team/{team}/task?{urllib.parse.urlencode(q)}",
                                 headers={"Authorization": tok})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return len(json.load(r).get("tasks", []))
    except Exception:
        return None


def main():
    project, team, space, nxt = parse(sys.argv[1:])
    try:
        cfg = af.load(strict=True, require_present=True)
    except Exception:
        print("skip: pressure enrollment settings unavailable", flush=True)
        sys.exit(1)
    result = pressure.evaluate(cfg, project)
    if result is not None:
        allowed, reason = result
        print(f"{'check' if allowed else 'skip'}: {reason} (instantaneous, no lease)", flush=True)
        if not allowed:
            sys.exit(1)
    if not space:
        team, space = af.project_space(project, cfg)
    ok, now = in_hours(cfg, project)
    why = "business hours" if ok else None
    if not ok:
        until = overnight_on(cfg, project, now)
        if until:
            ok, why = True, f"overnight switch on until {until}"
    if ok:
        r = subprocess.run([sys.executable, str(af.REPO / "scripts" / "pace.py"), "--gate"], capture_output=True, text=True)
        pace = (r.stdout or r.stderr).strip().splitlines()[-1] if (r.stdout or r.stderr).strip() else "pace unknown"
        if r.returncode == 0:
            print(f"run {why}, {pace}", flush=True)
            if nxt:
                cmd = list(nxt)
                cand = af.REPO / cmd[0]
                if not os.path.isabs(cmd[0]) and cand.exists():
                    cmd[0] = str(cand)
                sys.exit(subprocess.run(cmd).returncode)
            sys.exit(0)
        closed = pace
    else:
        closed = "skip: outside business hours and the overnight switch is off (scripts/overnight.py on to allow)"
    if space:
        n = hotfixes(cfg, team, space)
        if n is None:
            print(f"skip: {closed.removeprefix('skip: ')}; the hotfix check could not read the tracker "
                  f"(token '{cfg['tracker']['token_secret']}' stored by install?)")
            sys.exit(1)
        if n > 0:
            print(f"run: {n} open hotfix card(s)")
            sys.exit(0)
    print(closed if closed.startswith("skip") else f"skip: {closed}")
    sys.exit(1)


if __name__ == "__main__":
    main()
