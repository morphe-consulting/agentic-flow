"""afp workflow switch: move a machine from the earlier, separate executable-workflow checkout to
workflow/ in this clone, and back (roll-up stage 3e).

What changes on the machine: the install link ~/.local/share/executable-workflow, and what the
workflow's own machine set-up (`manage.py globals`) writes through it: the session hooks in the Claude
and Codex settings, the skill links, the Codex configuration, the global instruction blocks and the
`executable-workflow` and `agent` commands. That set-up backs up every file it replaces.

What does not change: the state folder (~/.local/state/executable-workflow), the old checkout itself,
and the names of the folders and commands. Nothing here prints a token or key.
"""
import datetime, json, os, pathlib, shutil, subprocess, sys

HOME = pathlib.Path.home()
LINK = HOME / ".local" / "share" / "executable-workflow"
STATE = HOME / ".local" / "state" / "executable-workflow"
RECORD = STATE / "switch.json"
ALLOWLIST = STATE / "worktree-cleanup-allowlist.json"

# Reads the repositories the earlier cleanup tool had written into its code, by loading that file with
# one extra export. Nothing in the file runs: its command only starts when it is the main module.
_OLD_LIST = r"""
const fs=require('fs'),path=require('path'),os=require('os'),Module=require('module');
const file=path.join(process.argv[1],'worktree-cleanup.cjs');
const src=fs.readFileSync(file,'utf8')+'\nmodule.exports.__all=typeof supportedRepositories==="function"?supportedRepositories:null;\n';
const m=new Module(file,null);m.filename=file;m.paths=Module._nodeModulePaths(path.dirname(file));
m._compile(src,file);
const home=os.homedir(),d=m.exports.defaults(home),all=m.exports.__all?m.exports.__all(home,d):[];
const first=new Set(d.repositories.map(r=>r.path));
process.stdout.write(JSON.stringify(all.map(r=>({path:r.path,github:r.github,roots:r.roots,default:first.has(r.path)}))));
"""


def _run(cmd, **kw):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, **kw)
    except FileNotFoundError:
        return subprocess.CompletedProcess(cmd, 127, "", "not found")


def _short(path):
    """A path under the home folder as ~/..., so the saved list is not tied to one user name."""
    p = os.path.normpath(str(path))
    home = str(HOME)
    return "~/" + p[len(home) + 1:] if p.startswith(home + os.sep) else p


def link_points_at():
    """Where the install link points, or None when there is no link (a real folder is not ours)."""
    if not LINK.is_symlink():
        return None
    return pathlib.Path(os.path.normpath(os.path.join(LINK.parent, os.readlink(LINK))))


def old_cleanup_list(old):
    """The earlier checkout's built-in cleanup list, in the owner's-file format. [] when that checkout
    already reads the owner's file. Raises ValueError when it cannot be read."""
    r = _run(["node", "-e", _OLD_LIST, str(old)])
    if r.returncode != 0:
        raise ValueError((r.stderr or "node failed").strip().splitlines()[-1])
    items = json.loads(r.stdout or "[]")
    return [{"path": _short(i["path"]), "github": i["github"], "roots": [_short(x) for x in i["roots"]],
             **({"default": True} if i.get("default") else {})} for i in items]


def uncommitted(old, new):
    """Tracked files edited in the earlier checkout and never committed: [(file, how it compares)]."""
    r = _run(["git", "-C", str(old), "status", "--porcelain", "--untracked-files=no"])
    out = []
    for line in (r.stdout or "").splitlines():
        name = line[3:].strip()
        a, b = old / name, new / name
        if not b.exists():
            how = "not in workflow/"
        elif a.is_file() and a.read_bytes() == b.read_bytes():
            how = "same as workflow/"
        else:
            how = "differs from workflow/"
        out.append((name, how))
    return out


def sessions_running():
    r = _run(["pgrep", "-f", "terminal/agent.cjs"])
    return len((r.stdout or "").split()) if r.returncode == 0 else 0


def working_hours(now=None):
    now = now or datetime.datetime.now()
    return now.weekday() < 5 and 8 <= now.hour < 18


def _repoint(target):
    """Swap the install link to target in one step; the old target is untouched."""
    LINK.parent.mkdir(parents=True, exist_ok=True)
    fresh = LINK.with_name(LINK.name + ".new")
    if fresh.is_symlink() or fresh.exists():
        fresh.unlink()
    fresh.symlink_to(target, target_is_directory=True)
    os.replace(fresh, LINK)


def _globals(home, say):
    """Run a checkout's own machine set-up. Returns (ok, backup folder or None, files changed)."""
    r = _run([sys.executable, str(home / "manage.py"), "globals"])
    done = {}
    for line in reversed((r.stdout or "").strip().splitlines()):
        try:
            done = json.loads(line)
            break
        except ValueError:
            continue
    if not isinstance(done, dict):
        done = {}
    if r.returncode != 0:
        say("  " + (r.stderr or "").strip()[-600:])
    return r.returncode == 0, done.get("backup"), done.get("changes", 0)


def verify(new):
    """What must be true after the switch: [(ok, text)]."""
    checks = [(link_points_at() is not None and LINK.resolve() == new.resolve(),
               f"install link points at {_short(new)}")]
    hooks = [str(l / "session_hook.py") for l in (LINK, LINK.with_name("agentic-flow"))]
    for f in (HOME / ".claude" / "settings.json", HOME / ".codex" / "hooks.json"):
        try:
            text = f.read_text()
        except OSError:
            text = ""
        checks.append((any(h in text for h in hooks), f"session hook in {_short(f)} runs through the install link"))
    cmd = HOME / ".local" / "bin" / "executable-workflow"
    checks.append((cmd.is_file() and os.access(cmd, os.X_OK), "the executable-workflow command is in place"))
    checks.append(((LINK / "POLICY.md").is_file(), "the policy file is reachable through the link"))
    return checks


def switch(new, say, confirm, yes=False, check_only=False):
    new = new.resolve()
    old = link_points_at()
    if old is None:
        say("  Nothing to switch: this machine has no install link from an earlier checkout."
            "  Set it up with  afp workflow globals")
        return 0
    if old.resolve() == new:
        say(f"  Already switched: the install link points at {_short(new)}.")
        for good, text in verify(new):
            say(f"  {'ok   ' if good else 'WRONG'} {text}")
        return 0
    if not (old / "manage.py").is_file():
        say(f"  The install link points at {_short(old)}, which is not a workflow checkout. Left alone.")
        return 1

    say(f"  from  {_short(old)}")
    say(f"  to    {_short(new)}")
    stop = False
    branch = (_run(["git", "-C", str(old), "log", "--oneline", "-1"]).stdout or "").strip()
    if branch:
        say(f"  the earlier checkout is at: {branch}")
    edits = uncommitted(old, new)
    if edits:
        say(f"  {len(edits)} file(s) were edited in the earlier checkout and never committed."
            "  After the switch they no longer apply:")
        for name, how in edits:
            say(f"      {name}  ({how})")
    try:
        repos = [] if ALLOWLIST.exists() else old_cleanup_list(old)
    except ValueError as e:
        repos = None
        say(f"  STOP  could not read the earlier cleanup list ({e}). Without it the cleanup tool would"
            "  remove nothing after the switch.")
        stop = True
    if ALLOWLIST.exists():
        say(f"  cleanup list: {_short(ALLOWLIST)} is already there and is kept")
    elif repos:
        say(f"  cleanup list: {len(repos)} repositories from the earlier checkout will be written to"
            f"  {_short(ALLOWLIST)} (yours alone to read and change)")
    elif repos == []:
        say("  cleanup list: the earlier checkout has none of its own; nothing to write")
    n = sessions_running()
    if n:
        say(f"  warn  {n} workflow session(s) are running now. They finish on the earlier code; new ones"
            "  start on workflow/.")
    if working_hours():
        say("  warn  it is working hours (weekday, 8 to 6). The bots may start work during the switch.")
    missing = [m for m in ("tomlkit", "yaml") if not _has(m)]
    if missing:
        say("  STOP  Python packages missing: " + ", ".join("pyyaml" if m == "yaml" else m for m in missing)
            + f"  (python3 -m pip install -r {new / 'requirements.txt'})")
        stop = True
    if stop:
        return 1
    if check_only:
        say("  Check only: nothing was changed. Run  afp workflow switch  to go ahead.")
        return 0
    if not (yes or confirm("Switch this machine to workflow/ now?", default=False)):
        say("  Nothing was changed.")
        return 0

    STATE.mkdir(parents=True, exist_ok=True)
    wrote_list = False
    if repos:
        tmp = ALLOWLIST.with_name(ALLOWLIST.name + ".new")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"version": 1, "repositories": repos}, f, indent=2)
            f.write("\n")
        os.replace(tmp, ALLOWLIST)
        wrote_list = True
        say(f"  ok    cleanup list written ({len(repos)} repositories)")
    RECORD.write_text(json.dumps({"from": str(old), "to": str(new), "wrote_cleanup_list": wrote_list,
                                  "at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")},
                                 indent=2) + "\n")
    good, backup, changed = _globals(new, say)
    if not good:
        say("  The machine set-up failed part way. Put it back with  afp workflow switch --undo")
        return 1
    say(f"  ok    machine set-up run from workflow/ ({changed} files or links changed)")
    if backup:
        say(f"        replaced files are backed up in {_short(backup)}")
    failed = False
    for good, text in verify(new):
        say(f"  {'ok   ' if good else 'WRONG'} {text}")
        failed = failed or not good
    if failed:
        say("  Something is not as expected. Put it back with  afp workflow switch --undo")
        return 1
    say("  Switched. The earlier checkout is untouched; undo with  afp workflow switch --undo")
    return 0


def undo(say, confirm, yes=False):
    try:
        rec = json.loads(RECORD.read_text())
        old = pathlib.Path(rec["from"])
    except (OSError, ValueError, KeyError):
        say("  No switch is recorded on this machine, so there is nothing to undo.")
        return 1
    if not (old / "manage.py").is_file():
        say(f"  The earlier checkout at {_short(old)} is gone, so the switch cannot be undone from here.")
        return 1
    say(f"  back to  {_short(old)}")
    if not (yes or confirm("Point this machine back at the earlier checkout?", default=False)):
        say("  Nothing was changed.")
        return 0
    _repoint(old)
    good, backup, changed = _globals(old, say)
    if not good:
        say("  The earlier checkout's machine set-up failed; the install link already points back at it.")
        return 1
    say(f"  ok    machine set-up run from the earlier checkout ({changed} files or links changed)")
    if backup:
        say(f"        replaced files are backed up in {_short(backup)}")
    gone = 0
    for folder in (HOME / ".claude" / "skills", HOME / ".agents" / "skills"):
        for item in (folder.iterdir() if folder.is_dir() else []):
            # A skill link made by the switch for a skill the earlier checkout does not have.
            if item.is_symlink() and os.readlink(item).startswith(str(LINK) + os.sep) and not item.exists():
                item.unlink()
                gone += 1
    if gone:
        say(f"  ok    removed {gone} skill link(s) that only workflow/ has")
    back = link_points_at() is not None and LINK.resolve() == old.resolve()
    say(f"  {'ok   ' if back else 'WRONG'} install link points at {_short(old)}")
    if rec.get("wrote_cleanup_list"):
        say(f"  The cleanup list at {_short(ALLOWLIST)} is left in place; the earlier code does not read it.")
    RECORD.unlink()
    return 0 if back else 1


def _has(name):
    import importlib.util
    return importlib.util.find_spec(name) is not None
