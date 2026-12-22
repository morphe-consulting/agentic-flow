#!/usr/bin/env python3
"""The machine guard: stops what ended agent sessions left running, and reports idle sessions (decision 152).

    scripts/guard.py              look only: sessions, leftovers, and what --apply would stop now. It signals
                                  nothing, but it does note when it first saw each leftover, so the 30
                                  minutes count from the first look, by hand or scheduled
    scripts/guard.py --apply      stop leftovers that have been orphaned long enough
    scripts/guard.py install      run `--apply` every 10 minutes (macOS launch agent)
    scripts/guard.py uninstall    remove that
    scripts/guard.py status       installed or not, and when it last ran

Why: the agent runner ends the agent when it closes a session; what the agent started in another process
group (test servers, build helpers, headless browsers) lives on and holds memory for days.

A leftover is a process of this user, with no terminal, working in a worktree under the runner's workspace
folders, whose chain of parents ends at the system's first process without passing an agent, the runner,
a terminal or anything on the keep list; the orphan at the top of that chain was itself working in a
worktree; and no agent and no terminal is working in either worktree. It is
asked to stop once it has been seen as a leftover for guard.leftover_minutes, and killed if it is still
there five minutes after being asked. Nothing else is ever signalled. When anything about the machine
cannot be read, the run stops and signals nothing; if that happens part way through a run, it stops there
and says how many signals had already gone out.
"""
import datetime as dt, fcntl, json, os, pathlib, plistlib, re, signal, subprocess, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import afp_lib as af

AGENTS = ("claude", "codex")
# Programs that are never leftovers and whose children are never leftovers: they serve more than one
# worktree, or are a person's own way in.
KEEP_NAMES = {"tmux", "screen", "mosh-server", "ssh", "sshd", "ssh-agent", "login", "orca",
              "orca-provider-exec", "orcad", "docker", "com.docker.backend", "colima", "postgres", "redis-server"}
KEEP_COMMANDS = (r"/\.orca/orcad-artifacts/", r"/Orca\.app/", r"fsmonitor", r"orca-provider-exec")
KILL_AFTER = 300              # seconds between asking a leftover to stop and killing it
IDLE_CPU = 20.0               # CPU seconds a session and its children may use over the idle window and still be idle
SAMPLE_GAP = 25 * 60          # samples further apart than this do not prove anything about the time between
LABEL = "com.morphe.agentic-flow.guard"
INTERVAL = 600


class Stop(Exception):
    """The run cannot go on safely; nothing more is signalled. `sent` is how many signals had gone out."""
    sent = 0


def settings(cfg):
    g = cfg.get("guard")
    if not isinstance(g, dict):
        raise Stop("the guard setting must hold its options")
    roots = g.get("workspaces")
    if not isinstance(roots, list) or not roots or not all(isinstance(r, str) and r.strip() for r in roots):
        raise Stop("guard.workspaces must be a list of folders")
    out = []
    home = pathlib.Path.home().resolve()
    for r in roots:
        p = pathlib.Path(os.path.realpath(os.path.expanduser(r)))
        if not p.is_absolute() or len(p.parts) < 3 or p == home or p in home.parents:
            raise Stop(f"guard.workspaces: {r} is too wide a folder to guard")
        out.append(str(p))
    mins = {}
    for k in ("leftover_minutes", "idle_minutes"):
        v = g.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 5 <= v <= 24 * 60:
            raise Stop(f"guard.{k} must be a number of minutes from 5 to 1440")
        mins[k] = float(v)
    keep = g.get("keep")
    if not isinstance(keep, list) or not all(isinstance(k, str) and k for k in keep):
        raise Stop("guard.keep must be a list of patterns")
    try:
        keep = [re.compile(k) for k in keep]
    except re.error as e:
        raise Stop(f"guard.keep holds a pattern that cannot be read ({e})")
    return {"roots": out, "keep": keep, **mins}


def load_settings():
    """This machine's settings, read once. Only a file that is truly absent means the defaults: one that is
    there and cannot be read would silently drop this machine's keep list, so the run stops instead."""
    p = af.config_path()
    try:
        saved = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if os.path.lexists(p):                        # a link whose target is missing is not "no settings"
            raise Stop(f"{p} is there and cannot be read (a link to nothing)")
        try:
            os.stat(p.parent)                         # absent, or only hidden by a folder that cannot be entered?
        except FileNotFoundError:
            pass
        except OSError as e:
            raise Stop(f"{p} cannot be reached ({e.strerror})")
        saved = {}
    except (OSError, ValueError) as e:
        raise Stop(f"{p} cannot be read ({e})")
    if not isinstance(saved, dict):
        raise Stop(f"{p} does not hold settings")
    cfg = af.renamed(af.merge(af.DEFAULTS, saved))
    return cfg, settings(cfg)


# ---- reading the machine ----------------------------------------------------------------------------

def _run(cmd):
    env = dict(os.environ, LC_ALL="C", LANG="C")
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace", env=env, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Stop(f"{cmd[0]} could not be run ({e})")


def cpu_seconds(text):
    """ps `time`: [dd-]hh:mm:ss[.cc] or mm:ss.cc"""
    days = 0
    if "-" in text:
        d, text = text.split("-", 1); days = int(d)
    parts = [float(x) for x in text.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0.0)
    return days * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]


# macOS prints the uid of `nobody` as -2.
PS_LINE = re.compile(r"\s*(\d+)\s+(\d+)\s+(-?\d+)\s+(\S+)\s+(\w{3}\s+\w{3}\s+\d+\s+[\d:]+\s+\d{4})\s+([\d:.-]+)\s+(.*)$")


def parse_ps(text, names):
    procs = []
    for line in text.splitlines():
        if not line.strip():
            continue
        m = PS_LINE.match(line)
        if not m:
            raise Stop(f"a line of the process list could not be read: {line[:60]!r}")
        pid, ppid, uid, tty, start, cpu, cmd = m.groups()
        procs.append({"pid": int(pid), "ppid": int(ppid), "uid": int(uid), "tty": tty, "start": " ".join(start.split()),
                      "cpu": cpu_seconds(cpu), "cmd": cmd, "comm": names.get(int(pid), ""), "cwd": None})
    if not procs:
        raise Stop("the process list is empty")
    return procs


def parse_names(text):
    names = {}
    for line in text.splitlines():
        m = re.match(r"\s*(\d+)\s+(.*)$", line)
        if m:
            names[int(m.group(1))] = m.group(2).strip()
    return names


def parse_cwd(text):
    out, pid = {}, None
    for line in text.splitlines():
        if line.startswith("p"):
            pid = int(line[1:]) if line[1:].isdigit() else None
        elif line.startswith("n") and pid is not None:
            out.setdefault(pid, line[1:])
    return out


def snapshot():
    """Every process, with the working folder of each of this user's."""
    a = _run(["ps", "-axww", "-o", "pid=,comm="])
    b = _run(["ps", "-axww", "-o", "pid=,ppid=,uid=,tty=,lstart=,time=,command="])
    if a.returncode or b.returncode:
        raise Stop("the process list could not be read")
    procs = parse_ps(b.stdout, parse_names(a.stdout))
    mine = [str(p["pid"]) for p in procs if p["uid"] == os.getuid()]
    c = _run(["lsof", "-a", "-d", "cwd", "-Fpn", "-p", ",".join(mine)])
    if c.returncode not in (0, 1):   # 1: one of the processes has gone, and what it printed still holds; anything else: it failed
        raise Stop(f"the working folders could not be read (lsof exit {c.returncode})")
    cwd = parse_cwd(c.stdout)
    if not cwd:
        raise Stop("no working folder could be read (lsof)")
    for p in procs:
        p["cwd"] = cwd.get(p["pid"])
    # An agent that ended between the two readings has no working folder and is no longer there: drop it.
    # One that is still running and cannot be read is left in, and stops the run (see classify).
    out = []
    for p in procs:
        if not p["cwd"] and p["uid"] == os.getuid() and is_agent(p):
            if gone(p["pid"]):
                continue
            if not still_same(p["pid"], p["start"]):   # its id already belongs to another process, not yet looked at
                raise Stop("the processes changed while they were being read; the next run will read them again")
        out.append(p)
    return out


# ---- deciding ---------------------------------------------------------------------------------------

def key(p):
    return f"{p['pid']}:{p['start']}"


def program(p):
    first = (p["comm"] or p["cmd"].split(" ")[0]).rstrip("/")
    return os.path.basename(first)


def is_agent(p):
    """Any Claude or Codex process, however it was started: by the runner, in tmux, by launchd, by hand."""
    if program(p).lower() in AGENTS:
        return True
    return any(os.path.basename(t).lower() in AGENTS or re.search(r"/(claude|codex)(\.[cm]?js)?$", t, re.I) for t in p["cmd"].split(" ")[:3])


def has_terminal(p):
    return p["tty"] not in ("??", "?", "-", "")


def worktree_of(path, roots):
    """<root>/<project>/<name> for a path inside a worktree, else None. Whole path components only."""
    if not path or not path.startswith("/"):
        return None
    parts = pathlib.PurePosixPath(os.path.normpath(path)).parts
    for root in roots:
        r = pathlib.PurePosixPath(root).parts
        if parts[:len(r)] == r and len(parts) >= len(r) + 2:
            return str(pathlib.PurePosixPath(*parts[:len(r) + 2]))
    return None


def named_worktrees(cmd, roots, known=()):
    """Worktrees a command line names: by pattern, and any worktree some process works in whose path appears
    in it whole (that one also finds names with spaces)."""
    plain = re.sub(r"\\(.)", r"\1", cmd)             # a shell-escaped space is a space
    found = {w for w in known for text in (cmd, plain) if re.search(re.escape(w) + r"""(?=[/\s'"]|$)""", text)}
    for root in roots:
        for m in re.finditer(re.escape(root) + r"/[^/\s'\"]+/[^/\s'\"]+", cmd):
            w = worktree_of(m.group(0), roots)
            if w:
                found.add(w)
    return found


def kept(p, cfg):
    name = program(p).lower()
    if name in KEEP_NAMES or any(re.search(k, p["cmd"]) for k in KEEP_COMMANDS):
        return True
    return any(k.search(p["cmd"]) for k in cfg["keep"])


def classify(procs, cfg, uid, me):
    by = {p["pid"]: p for p in procs}
    kids = {}
    for p in procs:
        kids.setdefault(p["ppid"], []).append(p["pid"])

    def below(pid):
        out, stack = [], [pid]
        while stack:
            x = stack.pop(); out.append(x); stack += kids.get(x, [])
        return out

    def chain(pid):
        out, seen = [], set()
        while pid > 1 and pid in by and pid not in seen:
            seen.add(pid); out.append(pid); pid = by[pid]["ppid"]
        return out, pid          # the pids below the first process, and where the chain ends (1 when orphaned)

    agents = [p for p in procs if is_agent(p)]
    for a in agents:
        if a["uid"] == uid and not a["cwd"]:
            raise Stop(f"the working folder of agent {a['pid']} could not be read")
    wt = {p["pid"]: worktree_of(p["cwd"], cfg["roots"]) for p in procs}
    known = {w for w in wt.values() if w}
    safe = set(chain(me)[0])                          # the guard itself and what started it
    busy = {wt[x] for x in safe if wt.get(x)}         # worktrees someone is working in
    for a in agents:
        for x in below(a["pid"]):
            safe.add(x)
            if wt[x]:
                busy.add(wt[x])
            busy |= named_worktrees(by[x]["cmd"], cfg["roots"], known)
    for p in procs:
        if p["pid"] > 1 and (has_terminal(p) or kept(p, cfg)):   # never the first process: everything orphaned is below it
            for x in below(p["pid"]):
                safe.add(x)
                w = worktree_of(by[x]["cwd"], cfg["roots"])
                if w:
                    busy.add(w)
    leftovers = []
    for p in procs:
        if p["uid"] != uid or p["pid"] in safe or has_terminal(p) or p["pid"] <= 1:
            continue
        w = worktree_of(p["cwd"], cfg["roots"])       # only where it is working counts, never what its command names
        if not w or w in busy:
            continue
        pids, end = chain(p["pid"])
        if end != 1 or any(x in safe or by[x]["uid"] != uid for x in pids):
            continue
        if not wt[pids[-1]]:                          # the orphan itself must have been working in a worktree:
            continue                                  # a service started elsewhere may run jobs in one
        if any(wt[x] in busy for x in pids):          # nor may any step of the chain be where someone works
            continue
        if any(wt[x] in busy for x in below(p["pid"])):
            continue                                  # something it runs is working where a session is
        leftovers.append(dict(p, worktree=w))
    sessions = []
    for a in agents:
        parent = by.get(a["ppid"])
        if a["uid"] != uid or parent is None or "orca-provider-e" not in (program(parent) + " " + parent["cmd"][:300]):
            continue                                  # only the runner's own sessions are listed; every agent is protected above
        tree = [by[x] for x in below(a["pid"])]
        sessions.append({"pid": a["pid"], "start": a["start"], "key": key(a), "worktree": worktree_of(a["cwd"], cfg["roots"]),
                         "cwd": a["cwd"], "cpu": sum(t["cpu"] for t in tree), "tree": sorted(key(t) for t in tree)})
    return {"leftovers": leftovers, "sessions": sessions}


def decide(found, state, cfg, now):
    """What to signal now, and the record to keep. Pure: no clock, no machine."""
    left = {}
    actions = []
    old = state.get("leftovers", {})
    for p in found["leftovers"]:
        k = key(p)
        rec = dict(old.get(k) or {"first": now, "asked": None})
        if now - rec["first"] >= cfg["leftover_minutes"] * 60:
            if rec["asked"] is None:
                actions.append({"signal": "TERM", "pid": p["pid"], "start": p["start"], "program": program(p),
                                "worktree": p["worktree"], "reason": f"leftover for {int((now - rec['first']) / 60)} min"})
            elif now - rec["asked"] >= KILL_AFTER:
                actions.append({"signal": "KILL", "pid": p["pid"], "start": p["start"], "program": program(p),
                                "worktree": p["worktree"], "reason": "still running after being asked to stop"})
        left[k] = rec
    sess = {}
    olds = state.get("sessions", {})
    for s in found["sessions"]:
        samples = list((olds.get(s["key"]) or {}).get("samples", []))
        if samples and (now - samples[-1][0] > SAMPLE_GAP or s["cpu"] < samples[-1][1] or s["tree"] != (olds[s["key"]].get("tree"))):
            samples = []                              # a gap, a child that came or went: nothing is proven about before
        if samples and samples[-1][0] == now:
            samples.pop()                             # a second look in the same run replaces the first
        samples.append([now, s["cpu"]])
        samples = [x for x in samples if now - x[0] <= cfg["idle_minutes"] * 60 + SAMPLE_GAP]
        span = now - samples[0][0]
        s["idle"] = span >= cfg["idle_minutes"] * 60 and s["cpu"] - samples[0][1] < IDLE_CPU
        s["watched_minutes"] = int(span / 60)
        sess[s["key"]] = {"samples": samples, "tree": s["tree"]}
    return actions, {"leftovers": left, "sessions": sess, "ran": now}


def mark_asked(state, action, now):
    rec = state["leftovers"].get(f"{action['pid']}:{action['start']}")
    if rec is not None and action["signal"] == "TERM":
        rec["asked"] = now


def gone(pid):
    """True only when the system says there is no such process."""
    r = _run(["ps", "-o", "pid=", "-p", str(pid)])
    if r.returncode == 0 and r.stdout.strip():
        return False
    if r.returncode == 1 and not r.stdout.strip() and not r.stderr.strip():
        return True
    raise Stop(f"the process list could not be read again (ps exit {r.returncode})")


def still_same(pid, start):
    """True when this id is still the process that started then. False when it has gone or is another
    process. Stops the run when the machine cannot be read: nothing more may then be signalled."""
    r = _run(["ps", "-o", "lstart=", "-p", str(pid)])
    if r.returncode == 0:
        return " ".join(r.stdout.split()) == start
    if r.returncode == 1 and not r.stdout.strip() and not r.stderr.strip():
        return False                                  # ps: no such process
    raise Stop(f"the process list could not be read again (ps exit {r.returncode})")


def send(action):
    os.kill(action["pid"], signal.SIGTERM if action["signal"] == "TERM" else signal.SIGKILL)


# ---- running ----------------------------------------------------------------------------------------

def read_state(path):
    try:
        s = json.loads(path.read_text())
        if isinstance(s, dict) and isinstance(s.get("leftovers", {}), dict) and isinstance(s.get("sessions", {}), dict):
            return s
    except (OSError, ValueError):
        pass
    return {}                                         # no record, or one that cannot be read: start counting again


def write_state(path, state):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    os.replace(tmp, path)


def run(apply, quiet=False, now=None, take=snapshot, same=still_same, signal_fn=send, out=print, clock=None):
    cfg, g = load_settings()
    folder = pathlib.Path(af.runner_dir(cfg))
    if not folder.is_dir():
        raise Stop(f"the agent runner's folder ({folder}) is not on this machine")
    lock = open(folder / "guard.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        out("another guard run is going; this one stops"); return 0
    clock = clock or (time.time if now is None else (lambda: now))   # when a signal was really sent
    now = time.time() if now is None else now
    spath = folder / "guard-state.json"
    state = read_state(spath)
    uid, me = os.getuid(), os.getpid()
    found = classify(take(), g, uid, me)
    actions, new = decide(found, state, g, now)
    done = []
    if apply and actions:
        stamp = lambda: dt.datetime.fromtimestamp(clock()).isoformat(timespec="seconds")
        try:
            with open(folder / "guard.log", "a") as log:
                for worktree in sorted({a["worktree"] for a in actions}):
                    # The machine is read again before each worktree's signals: a session may have started
                    # there since. What is saved afterwards is what this latest look found.
                    found = classify(take(), g, uid, me)
                    again, new = decide(found, new, g, now)   # from the latest record: what a look cleared stays cleared
                    agreed = {(a["pid"], a["start"], a["signal"]) for a in again}
                    for a in actions:
                        if a["worktree"] != worktree or (a["pid"], a["start"], a["signal"]) not in agreed or not same(a["pid"], a["start"]):
                            continue
                        try:
                            signal_fn(a)
                        except ProcessLookupError:
                            continue
                        except OSError as e:
                            log.write(f"{stamp()} FAILED {a['signal']} {a['pid']} {a['program']} {a['worktree']} ({e.strerror})\n"); continue
                        mark_asked(new, a, clock()); done.append(a)
                        log.write(f"{stamp()} {a['signal']} {a['pid']} {a['program']} {a['worktree']} {a['reason']}\n")
        except Stop as e:
            e.sent = len(done); raise
        finally:
            write_state(spath, new)                   # also when the run had to stop part way: what was asked stays recorded
    else:
        write_state(spath, new)
    if not quiet:
        report(found, new, actions, done, apply, g, now, out)
    return 0


def report(found, state, actions, done, apply, g, now, out):
    idle = [s for s in found["sessions"] if s.get("idle")]
    out(f"Agent sessions: {len(found['sessions'])} open, {len(idle)} idle for {int(g['idle_minutes'])} minutes or more")
    for s in sorted(found["sessions"], key=lambda s: age_minutes(s["start"], now), reverse=True):
        mark = "idle" if s.get("idle") else f"watched {s['watched_minutes']} min"
        out(f"  {s['pid']:>7}  open {span(age_minutes(s['start'], now)):>7}  {mark:<16} {s['worktree'] or s['cwd']}")
    groups = {}
    for p in found["leftovers"]:
        first = state["leftovers"][key(p)]["first"]
        e = groups.setdefault(p["worktree"], [0, now])
        e[0] += 1; e[1] = min(e[1], first)
    out(f"Leftovers: {len(found['leftovers'])} processes in {len(groups)} worktrees")
    for w, (n, first) in sorted(groups.items()):
        out(f"  {n:>4}  seen for {int((now - first) / 60):>4} min  {w}")
    if apply:
        out(f"Stopped now: {len(done)}" + (f" ({len(actions) - len(done)} had changed and were left alone)" if len(actions) != len(done) else ""))
        for a in done:
            out(f"  {a['signal']:<4} {a['pid']:>7}  {a['program']:<18} {a['worktree']}")
    else:
        out(f"--apply would signal {len(actions)} now; nothing was signalled")
        for a in actions:
            out(f"  {a['signal']:<4} {a['pid']:>7}  {a['program']:<18} {a['worktree']}")


def age_minutes(start, now):
    try:
        return max(0, int((now - dt.datetime.strptime(start, "%a %b %d %H:%M:%S %Y").timestamp()) / 60))
    except ValueError:
        return 0


def span(minutes):
    return f"{minutes} min" if minutes < 120 else f"{minutes // 60} h" if minutes < 48 * 60 else f"{minutes // 1440} d"


def loaded():
    """True when launchd has the schedule, False when it says it has none. Anything else is not an answer."""
    r = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/{LABEL}"], capture_output=True, text=True)
    if r.returncode == 0:
        return True
    if r.returncode == 113 or "could not find service" in ((r.stderr or "") + (r.stdout or "")).lower():
        return False
    raise Stop(f"launchctl could not say whether the guard is scheduled (exit {r.returncode}); nothing was removed")


def plist_path():
    return pathlib.Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def plist(cfg):
    env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}
    for name in ("ORCA_USER_DATA_PATH", "AGENTIC_FLOW_CONFIG", "XDG_CONFIG_HOME"):   # the scheduled run reads what this one reads
        if os.environ.get(name):
            env[name] = os.path.abspath(os.path.expanduser(os.environ[name]))   # the schedule has no folder of its own
    folder = str(af.runner_dir(cfg))
    return {"Label": LABEL, "ProgramArguments": [sys.executable, str(pathlib.Path(__file__).resolve()), "--apply", "--quiet"],
            "StartInterval": INTERVAL, "RunAtLoad": False, "EnvironmentVariables": env,
            "StandardOutPath": folder + "/guard.out", "StandardErrorPath": folder + "/guard.out"}


def install(out=print):
    cfg, _ = load_settings()
    import shlex
    env = " ".join(f"{k}={shlex.quote(v)}" for k, v in plist(cfg)["EnvironmentVariables"].items() if k != "PATH")
    line = f"*/10 * * * * {env + ' ' if env else ''}{shlex.quote(sys.executable)} {shlex.quote(str(pathlib.Path(__file__).resolve()))} --apply --quiet"
    if af.SYSTEM != "Darwin":
        out("This is not macOS, so nothing was installed. To run the guard every 10 minutes add this line to cron:")
        out("  " + line); return 0
    p = plist_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    domain = f"gui/{os.getuid()}"
    unload(domain)
    with open(p, "wb") as f:
        plistlib.dump(plist(cfg), f)
    r = subprocess.run(["launchctl", "bootstrap", domain, str(p)], capture_output=True, text=True)
    if r.returncode:
        p.unlink()
        raise Stop(f"launchctl would not load the guard ({(r.stderr or '').strip() or r.returncode}); nothing is installed")
    out(f"The guard now runs every {INTERVAL // 60} minutes ({p}). Remove it with  afp guard uninstall")
    return 0


def unload(domain):
    """Take the schedule out of launchd. A job that is not loaded is fine; one that stays loaded is not:
    the file is then left where it is, so the schedule can still be seen and removed."""
    subprocess.run(["launchctl", "bootout", f"{domain}/{LABEL}"], capture_output=True)
    if loaded():
        raise Stop("launchctl would not unload the guard; it is still scheduled, and its file was left in place")


def uninstall(out=print):
    p = plist_path()
    if not os.path.lexists(p) and not (af.SYSTEM == "Darwin" and loaded()):
        out("The guard is not installed."); return 0
    if af.SYSTEM == "Darwin":
        unload(f"gui/{os.getuid()}")
    if os.path.lexists(p):
        p.unlink()
    out("The guard no longer runs on a schedule."); return 0


def status(out=print):
    cfg = af.load()
    out("installed: " + ("yes, " + str(plist_path()) if os.path.lexists(plist_path()) else "no"))
    ran = read_state(pathlib.Path(af.runner_dir(cfg)) / "guard-state.json").get("ran")
    out("last run: " + (dt.datetime.fromtimestamp(ran).isoformat(timespec="minutes") if ran else "never"))
    return 0


def main(argv):
    args = [a for a in argv if a != "--"]
    known = {"--apply", "--quiet", "install", "uninstall", "status"}
    if any(a not in known for a in args) or sum(a in ("install", "uninstall", "status") for a in args) > 1:
        print(__doc__); return 2
    try:
        if "install" in args:
            return install()
        if "uninstall" in args:
            return uninstall()
        if "status" in args:
            return status()
        return run("--apply" in args, "--quiet" in args)
    except Stop as e:
        if e.sent:
            print(f"guard stopped after sending {e.sent} signal(s), which are in guard.log; nothing more was signalled: {e}", file=sys.stderr)
        else:
            print(f"guard stopped, nothing was signalled: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
