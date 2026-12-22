#!/usr/bin/env python3
"""Claude Code Stop hook: before a worker may finish, run the repository's fast tests (decision 119).
(stop-hook-tests.sh calls this; scripts/install-stop-hook.py installs it.)

Does nothing unless all of these hold, so coordinator sessions and chats are never affected:
  - the session's folder is in a git repository with a file `.agentic/fast-test` whose first
    non-comment line is the fast test command;
  - the branch is not main, master, staging, a release branch, or detached;
  - the session changed files (uncommitted changes, or commits not yet on origin/staging or origin/main).
If the tests fail it exits 2, which sends Claude back with the last lines of output. After 3
send-backs in one session it lets Claude stop and says so.
"""
import json, pathlib, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import afp_lib as af


def git(*a, cwd):
    r = subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


try:
    data = json.loads(sys.stdin.read() or "{}")
except Exception:
    data = {}
cwd, sid = data.get("cwd") or "", data.get("session_id") or "unknown"
if not cwd or not pathlib.Path(cwd).is_dir():
    sys.exit(0)
rc, root = git("rev-parse", "--show-toplevel", cwd=cwd)
if rc:
    sys.exit(0)
cfgf = pathlib.Path(root) / ".agentic" / "fast-test"
if not cfgf.is_file():
    sys.exit(0)
cmd = next((l.strip() for l in cfgf.read_text().splitlines() if l.strip() and not l.strip().startswith("#")), "")
if not cmd:
    sys.exit(0)
_, branch = git("rev-parse", "--abbrev-ref", "HEAD", cwd=root)
if branch in ("main", "master", "staging", "HEAD") or branch.startswith("release/"):
    sys.exit(0)
_, status = git("status", "--porcelain", cwd=root)
base = None
for b in ("origin/staging", "origin/main"):
    if git("rev-parse", "--verify", "-q", b, cwd=root)[0] == 0:
        base = b; break
ahead = git("log", "--oneline", f"{base}..HEAD", cwd=root)[1] if base else ""
if not status and not ahead:
    sys.exit(0)
state = af.runner_dir() / "stop-hook"; state.mkdir(parents=True, exist_ok=True)
cf = state / f"{sid}.count"
count = int(cf.read_text()) if cf.exists() else 0
if count >= 3:
    print("Fast tests still fail after 3 attempts; stopping anyway. Say so in your report and leave the card "
          "where a person will see it.", file=sys.stderr)
    sys.exit(0)
shell = ["bash", "-lc", cmd] if af.SYSTEM != "Windows" else ["cmd", "/c", cmd]
r = subprocess.run(shell, cwd=root, capture_output=True, text=True)
if r.returncode == 0:
    cf.unlink(missing_ok=True); sys.exit(0)
cf.write_text(str(count + 1))
out = ((r.stdout or "") + (r.stderr or "")).splitlines()[-40:]
print(f"The fast tests failed (`{cmd}`, exit {r.returncode}). Fix them before you finish. Last lines:", file=sys.stderr)
print("\n".join(out), file=sys.stderr)
sys.exit(2)
