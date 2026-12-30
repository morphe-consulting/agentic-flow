#!/usr/bin/env python3
"""afp: set up and look after the delivery process on this machine.

    afp install                    guided set-up: asks only what it doesn't know yet, team defaults offered
    afp install --yes              take every default, install missing tools, ask nothing
    afp install --answers FILE     take answers from a JSON file (same shape as the settings, see --help)
    afp install --set KEY=VALUE    set one answer, e.g. --set tools.work_tracker=linear --set timezone=Europe/Madrid
    afp install --reconfigure      ask every question again, with the saved answers as defaults
    afp status                     what is installed, signed in and configured, and what is missing
    afp update [--yes]             pull the latest process; audit projects (report only with --yes)
    afp project setup [PATH] [--name N]   set a project's repository up: workflow, BMAD, fast tests, record it
    afp project add NAME [--space ID] [--bot NAME]    record a project (its tracker space and bot)
    afp project discover           pick projects from the work tracker's spaces
    afp project reconcile [--yes]   audit local Orca/AFP repos; prompt for each unenrolled repo
    afp project list | remove NAME
    afp config show | get KEY | set KEY VALUE
    afp host-capacity [--mode report]  diagnose host headroom; explicit enforcement requires a foreground command
    afp pace [--refresh|--json]    how fast the bots may start work now, and why (the pacer)
    afp overnight on|off|status    let the bots run outside working hours, until the next working day
    afp hours [--apply|--restore]  put the working-hours gate on this machine's automations (dry run by default)
    afp connectors [PROJECT]       walk through each bot's connectors
    afp workflow ...               the development workflow: init, loop, review, cleanup, models, switch, skills check|own
    afp uninstall [--purge]        take out the Stop hook and the afp command (--purge: the settings too)

Settings are saved per machine, outside the repository (afp config show prints where). Nothing here
prints a token or key.
"""
import sys


def host_capacity_command(args):
    """Dedicated raw argv boundary; never import setup/Orca/configuration first."""
    import math
    import os
    import pathlib
    import re

    def error(message, status=2):
        print("afp host-capacity: error: " + message, file=sys.stderr)
        return status

    if args in (["-h"], ["--help"]):
        print("""usage: afp host-capacity [--mode report]
       afp host-capacity --mode enforce [--project NAME] [--kind light|standard|heavy]
                         [--wait SECONDS] -- COMMAND [ARG ...]

report (default): sample this host. Runs nothing and reserves nothing;
exit 0 does not promise admission.
enforce: acquire a lease then run the foreground command in the current
project directory. macOS/Linux, Python 3.12 or newer for enforce.
Defaults: project manual, kind standard, wait 0 (one attempt).
Exit: child status; 74 child returned 75; 75 deferred (not started);
126 launch failed/outcome unknown; 128+N signal; 2 unsupported/usage.
Use installed afp or an absolute Python/setup/afp.py path, not npm.""")
        return 0
    if sys.platform != "darwin" and not sys.platform.startswith("linux"):
        return error("supported on macOS and Linux only")
    allowed = {"--mode", "--project", "--kind", "--wait"}
    options, child, separator = {}, [], False
    i = 0
    while i < len(args):
        flag = args[i]
        if flag == "--":
            separator, child = True, args[i + 1:]
            break
        if flag not in allowed:
            return error("unexpected argument before '--' (position %d)" % (i + 1))
        if flag in options:
            return error(flag + " may be given only once")
        if i + 1 >= len(args) or args[i+1].startswith("-"):
            return error(flag + " needs a value")
        options[flag] = args[i+1]
        i += 2
    mode = options.get("--mode", "report")
    if mode not in ("report", "enforce"):
        return error("--mode must be report or enforce")
    if mode == "report":
        if separator or set(options) - {"--mode"}:
            return error("report mode takes no other option and runs no command")
        forwarded = ["--mode", "report"]
    else:
        if not separator or not child or not child[0]:
            return error("enforce needs '--' followed by a command")
        if sys.version_info < (3, 12):
            return error("enforce needs Python 3.12 or later")
        if options.get("--kind", "standard") not in ("light", "standard", "heavy"):
            return error("--kind must be light, standard or heavy")
        try:
            if not 1 <= len(options.get("--project", "manual").encode("utf-8")) <= 1024:
                raise ValueError()
        except (UnicodeError, ValueError):
            return error("--project must be 1 to 1024 bytes of UTF-8")
        seconds = options.get("--wait", "0")
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", seconds) or not math.isfinite(float(seconds)):
            return error("--wait must be a finite number of seconds, 0 or more")
        forwarded = args
    clone = pathlib.Path(__file__).resolve().parent.parent
    try:
        # Every older npm launcher chdirs into this clone and may strip child
        # flags. Even legacy global launchers lacking npm env markers are blocked.
        if mode == "enforce" and pathlib.Path.cwd().resolve() == clone:
            return error("enforce is not supported from the process clone root; use installed afp in a project directory")
        governor = clone / "scripts" / "host_capacity.py"
        if not governor.is_file():
            return error("governor not found", 126)
        os.execv(sys.executable, [sys.executable, "-B", str(governor), *forwarded])
    except OSError:
        return error("could not start the governor", 126)
    return 126  # execv does not normally return


if __name__ == "__main__" and sys.argv[1:2] == ["host-capacity"]:
    sys.exit(host_capacity_command(sys.argv[2:]))

if sys.argv[1:2] == ["workflow"] and "skills" in sys.argv[2:4]:
    # `skills check` writes nothing, also when the folder it checks is this checkout: no bytecode files
    # for the modules imported below, nor (through the environment) for the workflow command it runs.
    # `skills own` goes the same way; it writes only in the project's two skill folders (links, and for a
    # project with no BMAD skills of its own the copied skills and their licence notice).
    import os
    sys.dont_write_bytecode = True
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
import argparse, copy, getpass, json, os, pathlib, platform, re, shlex, shutil, subprocess, sys, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "scripts"))
import afp_lib as af  # noqa: E402
sys.path.insert(0, str(HERE))
import catalog as cat  # noqa: E402
import reconcile as rec  # noqa: E402

SYSTEM = af.SYSTEM
OSNAME = {"Darwin": "macOS", "Linux": "Linux", "Windows": "Windows"}.get(SYSTEM, SYSTEM)
INTERACTIVE = sys.stdin.isatty()

LABELS = {
    "agent_runner": "Agent runner (runs the bots and their automations)",
    "work_tracker": "Work tracker (the Intake, Development and Delivery lists)",
    "code_host": "Code host",
    "document_store": "Document store (client pages, bindings, requests and releases)",
    "error_monitor": "Error monitor",
    "uptime": "Uptime monitoring",
    "api_reference": "API reference host",
    "preview_host": "Preview and prototype host",
    "builder_model": "Model provider that builds",
    "reviewer_model": "Model provider that reviews (must differ from the builder)",
    "dev_tooling": "Development tooling (grooming, tests, review, worktrees)",
}

def linux_pm():
    for pm in ("apt-get", "dnf", "pacman", "zypper"):
        if shutil.which(pm):
            return pm
    return None


def refresh_path():
    """Add the folders installers put commands in, so a tool installed a moment ago is found."""
    extra = [af.HOME / ".local" / "bin", pathlib.Path("/opt/homebrew/bin"), pathlib.Path("/usr/local/bin"),
             af.HOME / ".npm-global" / "bin", af.HOME / ".claude" / "local"]
    if SYSTEM == "Windows":
        extra += [pathlib.Path(os.environ.get("APPDATA", "")) / "npm",
                  pathlib.Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "nodejs",
                  pathlib.Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "GitHub CLI",
                  pathlib.Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git" / "cmd"]
    npm = shutil.which("npm")
    if npm:
        r = run([npm, "prefix", "-g"])
        if r.returncode == 0 and r.stdout.strip():
            extra.append(pathlib.Path(r.stdout.strip()) / ("" if SYSTEM == "Windows" else "bin"))
    parts = os.environ.get("PATH", "").split(os.pathsep)
    for d in extra:
        if str(d) not in parts and d.exists():
            parts.append(str(d))
    os.environ["PATH"] = os.pathsep.join(parts)


# ---------------------------------------------------------------- small helpers

def say(msg=""):
    print(msg, flush=True)


def head(title):
    say(f"\n== {title}")


def ok(msg): say(f"  ok    {msg}")
def warn(msg): say(f"  warn  {msg}")
def bad(msg): say(f"  MISSING  {msg}")


def ask(question, default=None, yes=False):
    """A free-text answer; Enter keeps the default."""
    if yes or not INTERACTIVE:
        return default
    shown = f" [{default}]" if default not in (None, "") else ""
    ans = input(f"  {question}{shown}: ").strip()
    return ans if ans else default


def confirm(question, default=True, yes=False):
    if yes or not INTERACTIVE:
        return default
    ans = input(f"  {question} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
    return default if not ans else ans.startswith("y")


def choose(question, options, default, yes=False, labels=None):
    """Pick one of a fixed list by its number; Enter keeps the default. Nothing is typed by name."""
    if yes or not INTERACTIVE:
        return default
    say(f"  {question}")
    for i, o in enumerate(options, 1):
        say(f"     {i}. {(labels or {}).get(o, o)}{'  (default)' if o == default else ''}")
    while True:
        ans = input(f"  number [{options.index(default) + 1 if default in options else 1}]: ").strip()
        if not ans:
            return default if default in options else options[0]
        if ans.isdigit() and 1 <= int(ans) <= len(options):
            return options[int(ans) - 1]
        say(f"     enter a number from 1 to {len(options)}")


def run(cmd, check=False, **kw):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, **kw)
    except FileNotFoundError:
        return subprocess.CompletedProcess(cmd, 127, "", "not found")


def setkey(cfg, dotted, value):
    keys = dotted.split(".")
    d = cfg
    for k in keys[:-1]:
        d = d.setdefault(k, {})
    try:
        value = json.loads(value)
    except Exception:
        pass
    d[keys[-1]] = value


def getkey(cfg, dotted):
    d = cfg
    for k in dotted.split("."):
        d = d[k]
    return d


def shell_run(cmd):
    say(f"        $ {cmd}")
    if SYSTEM == "Windows":
        return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd]).returncode
    return subprocess.run(["bash", "-o", "pipefail", "-c", cmd]).returncode   # a failed download fails the step


def checklist(title, items, yes=False):
    """A BMAD-style checklist. items: [(key, label, ticked)]. Returns the ticked keys.
    Type the numbers to tick or untick (e.g. 2 5), a for all, n for none, Enter when done."""
    state = {k: t for k, _, t in items}
    if yes or not INTERACTIVE or not items:
        return [k for k, _, _ in items if state[k]]
    while True:
        say(f"  {title}")
        for i, (k, label, _) in enumerate(items, 1):
            say(f"     {i:>2}. [{'x' if state[k] else ' '}] {label}")
        ans = input("  numbers to change, a = all, n = none, Enter = done: ").strip().lower()
        if not ans:
            return [k for k, _, _ in items if state[k]]
        if ans in ("a", "all"):
            state = {k: True for k in state}; continue
        if ans in ("n", "none"):
            return []                                 # none, and done: no second Enter
        for tok in ans.replace(",", " ").split():
            if tok.isdigit() and 1 <= int(tok) <= len(items):
                k = items[int(tok) - 1][0]; state[k] = not state[k]


def chosen_specs(cfg):
    """(role, tool, spec) for every chosen tool the catalog knows."""
    out = []
    for role, tool in cfg["tools"].items():
        spec = cat.entry(role, tool)
        if spec:
            out.append((role, tool, spec))
    return out


def cli_found(spec, cfg):
    names = (spec.get("cli") or "").split("|")
    if "orca" in names:
        return af.runner_cli(cfg)
    for n in names:
        if n and shutil.which(n):
            return shutil.which(n)
    return None


def required_clis(cfg):
    """Every command-line tool the chosen set-up needs: key -> spec, shared ones included,
    with each one's prerequisites (Homebrew, Node) resolved for this system."""
    req = {"git": cat.CLIS["git"]}
    for role, tool, spec in chosen_specs(cfg):
        for u in spec.get("uses", []):
            req[u] = cat.CLIS[u]
        if spec.get("cli") and not spec.get("uses"):
            req[f"{role}:{tool}"] = spec
    if cfg["tools"].get("dev_tooling") == "agentic-flow":
        req["node"] = cat.CLIS["node"]
    changed = True
    while changed:                                   # prerequisites of prerequisites
        changed = False
        for key, spec in list(req.items()):
            for n in cat.needs(spec, SYSTEM):
                if n not in req:
                    req[n] = cat.CLIS[n]; changed = True
    return req


def order_key(key):
    return (cat.ORDER.index(key) if key in cat.ORDER else len(cat.ORDER), key)


def check_prereqs(cfg, yes=False, install_missing=False, fix=True):
    """Checks every command-line tool the chosen tools need, then installs the missing ones the person
    leaves ticked (all of them with --yes). Returns the ones still missing."""
    refresh_path()
    req = required_clis(cfg)
    missing = []
    for key in sorted(req, key=order_key):
        spec = req[key]
        where = cli_found(spec, cfg)
        if where:
            ok(f"{spec['label']}: {where}")
        else:
            missing.append(key)
    v = sys.version_info
    if v >= (3, 11):
        ok(f"Python {v.major}.{v.minor}")
    elif v >= (3, 9):
        warn(f"Python {v.major}.{v.minor}: enough for this installer, but the development workflow needs 3.11 or later")
    else:
        bad(f"Python {v.major}.{v.minor} (3.9 or later needed; 3.11 for the development workflow)")
    if not missing:
        return []
    pm = linux_pm()
    auto, manual = [], []
    for key in missing:
        spec = req[key]
        cmds = cat.commands(spec, SYSTEM, pm)
        (auto if cmds else manual).append((key, spec, cmds))
    for key, spec, _ in manual:
        bad(f"{spec['label']}: install it by hand - {spec.get('note') or spec.get('link', '')}")
    if not fix:
        for key, spec, cmds in auto:
            bad(f"{spec['label']}: afp install would run  " + "  &&  ".join(cmds))
        return missing
    picked = checklist("Install these now?", [(k, f"{s['label']}:  " + "  &&  ".join(c), True) for k, s, c in auto],
                       yes or install_missing)
    for key, spec, cmds in auto:
        if key not in picked:
            warn(f"{spec['label']}: skipped")
            continue
        say(f"  installing {spec['label']}")
        rc = 0
        for c in cmds:
            rc = shell_run(c)
            if rc:
                break
        refresh_path()
        if rc == 0 and (key == "brew" or cli_found(spec, cfg)):
            ok(f"{spec['label']} installed")
        elif rc == 0:
            warn(f"{spec['label']} installed, but not found on PATH yet: open a new terminal and run afp status")
        else:
            bad(f"{spec['label']}: the install command failed (exit {rc}); see above")
    return [k for k in missing if not cli_found(req[k], cfg)]


def sign_in(cfg, yes):
    """Offer each sign-in the chosen tools have, as a checklist; each runs in this terminal."""
    if yes or not INTERACTIVE:
        return
    items = []
    seen = set()
    for key, spec in sorted(required_clis(cfg).items(), key=lambda kv: order_key(kv[0])):
        login = spec.get("login")
        if not login or login in seen or not cli_found(spec, cfg):
            continue
        seen.add(login)
        signed = False
        if key == "gh":
            host = cfg["code_host"].get("host", "github.com")
            signed = bool(os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")) or \
                run(["gh", "auth", "status", "--hostname", host]).returncode == 0
        elif spec.get("cli") == "codex":
            signed = run(["codex", "login", "status"]).returncode == 0
        elif spec.get("signed_env") and os.environ.get(spec["signed_env"]):
            signed = True                     # e.g. wrangler refuses to log in while an API token is set
        elif spec.get("check"):
            signed = run(spec["check"].split()).returncode == 0
        how = "   (already signed in" + (f" with {spec['signed_env']}" if spec.get("signed_env") and os.environ.get(spec["signed_env"]) else "") + ")"
        items.append((login, f"{spec['label']}:  {login}" + (how if signed else ""), not signed))
    for key, spec in sorted(required_clis(cfg).items(), key=lambda kv: order_key(kv[0])):
        tl = spec.get("token_login")
        if not tl or not cli_found(spec, cfg):
            continue
        signed = bool(os.environ.get(tl.get("env", ""))) or (spec.get("check") and run(spec["check"].split()).returncode == 0)
        items.append((("token", key), f"{spec['label']}:  paste an auth token (hidden)" + ("   (already signed in)" if signed else ""), not signed))
    if not items:
        return
    for login in checklist("Sign in now? (each opens its own prompt or browser)", items):
        if isinstance(login, tuple):
            token_sign_in(required_clis(cfg)[login[1]])
            continue
        say(f"        $ {login}")
        subprocess.run(login, shell=True)


def token_sign_in(spec):
    """Sign a CLI in with a token typed hidden, so it never shows on screen or in a pasted transcript."""
    tl = spec["token_login"]
    say(f"  {spec['label']} token: {tl['where']}")
    tok = getpass.getpass(f"  {spec['label']} token (hidden; Enter to skip): ").strip()
    if not tok:
        return
    f = pathlib.Path(os.path.expanduser(tl["file"]))
    if f.exists() and "token" in f.read_text():
        if not confirm(f"{f} already has a token; replace it?", False):
            return
    f.write_text(tl["format"].format(token=tok))
    os.chmod(f, 0o600)
    if spec.get("check") and run(spec["check"].split()).returncode != 0:
        bad(f"{spec['label']} did not accept the token; check it and run  afp install --reconfigure"); return
    ok(f"{spec['label']} signed in (token in {f}, readable only by you)")


def store_tokens(cfg, yes, token_in=None):
    """API tokens the chosen tools use, kept in the system's secret store for the bots."""
    for role, tool, spec in chosen_specs(cfg):
        if not spec.get("token") or tool == "clickup":     # ClickUp has its own step with checks
            continue
        name, where = spec["token"]
        if af.secret_get(name):
            ok(f"{spec['label']} token stored as '{name}'")
            continue
        if yes or not INTERACTIVE:
            warn(f"{spec['label']}: no token stored ({where}); run  afp install  to add it")
            continue
        say(f"  {spec['label']} API token: {where}")
        tok = getpass.getpass(f"  {spec['label']} token (Enter to skip): ").strip()
        if tok:
            ok(f"stored in {af.secret_set(name, tok)}")


def connector_list(cfg):
    """(role, tool, label, kind, url, docs) for every chosen tool a bot reaches through a connector."""
    out, seen = [], set()
    for role, tool, spec in chosen_specs(cfg):
        c = cat.connector(tool)
        if not c or (c[1] or tool) in seen:
            continue
        seen.add(c[1] or tool)
        out.append((role, tool, spec.get("label", tool), c[0], c[1], c[2]))
    return out


def connectors_walkthrough(cfg, yes, only=None):
    """Walk the operator through adding each tool's connector to each project's bot (decision 125).
    The runner's connectors are added in its own window and signed in by a person, so this guides and
    records; it cannot add them itself."""
    if cfg["tools"]["agent_runner"] != "orca":
        warn(f"connectors for {cfg['tools']['agent_runner']}: see its adapter; only Orca is walked through here")
        return
    conns = connector_list(cfg)
    projects = {n: p for n, p in cfg["projects"].items() if not only or n == only}
    if not conns or not projects:
        say("  No projects recorded yet; run  afp connectors  once a project and its bot exist.")
        return
    say("  Each bot needs its own connectors. In Orca: open the bot > Connectors tab > Add a connector.")
    say("  Built-in ones are in the list. For the others choose Custom > Add by URL, paste the address,")
    say("  then press Connect and finish the sign-in in the browser (an Orca bot cannot sign in by itself).")
    say("  Use the account the bot should act as, never someone else's.")
    for name, proj in projects.items():
        bot = proj.get("bot") or f"{name}'s bot"
        done = set(proj.get("connectors", []))
        say(f"\n  Bot: {bot}  (project {name})")
        for i, (role, tool, label, kind, url, docs) in enumerate(conns, 1):
            mark = "x" if tool in done else " "
            how = f"built-in: pick {docs}" if kind == "builtin" else f"Custom > Add by URL:  {url}"
            say(f"     {i:>2}. [{mark}] {label}: {how}")
            if kind != "builtin":
                say(f"           help: {docs}")
        if yes or not INTERACTIVE:
            continue
        todo = [(tool, label) for _, tool, label, *_ in conns if tool not in done]
        if not todo:
            ok(f"{bot}: every connector recorded as added"); continue
        if not confirm(f"Add {bot}'s connectors now? (press Enter after each one)", True, yes):
            continue
        for tool, label in todo:
            ans = input(f"  {label} added and signed in on {bot}? [Enter = yes, s = skip]: ").strip().lower()
            if ans != "s":
                done.add(tool)
        cfg["projects"].setdefault(name, {})["connectors"] = sorted(done)
        af.save(cfg)
        left = [label for tool, label in todo if tool not in done]
        (warn if left else ok)(f"{bot}: " + (f"still to add: {', '.join(left)}" if left else "all connectors added"))


def by_hand(cfg):
    """Lines for everything the installer cannot do itself, with the link to do it."""
    lines = []
    for role, tool, spec in chosen_specs(cfg):
        if tool == "none":
            continue
        cmds = cat.commands(spec, SYSTEM, linux_pm()) if spec.get("cli") else None
        if spec.get("cli") and not cli_found(spec, cfg) and not cmds:
            lines.append(f"{spec['label']}: install it - {spec.get('note') or spec.get('link')}")
        elif not spec.get("cli") and spec.get("link"):
            if spec.get("builtin"):
                continue
            what = "an account with access"
            lines.append(f"{spec['label']}: {what} - {spec['link']}"
                         + (f" ({spec['note']})" if spec.get("note") else ""))
    return lines


def check_signins(cfg):
    t = cfg["tools"]
    problems = []
    if shutil.which("gh") and t["code_host"] in ("github", "github-enterprise"):
        host = cfg["code_host"].get("host", "github.com")
        r = run(["gh", "auth", "status", "--hostname", host])
        (ok if r.returncode == 0 else warn)(f"GitHub CLI signed in to {host}" if r.returncode == 0
                                             else f"GitHub CLI not signed in to {host}: run  gh auth login --hostname {host}")
        if r.returncode:
            problems.append("gh")
    if "codex" in (t["builder_model"], t["reviewer_model"]) and shutil.which("codex"):
        r = run(["codex", "login", "status"])
        (ok if r.returncode == 0 else warn)("Codex signed in" if r.returncode == 0 else "Codex not signed in: run  codex login")
        if r.returncode:
            problems.append("codex")
    if t["agent_runner"] == "orca" and af.runner_cli(cfg):
        rc, out = af.orca("account", "list", "--json", cfg=cfg)
        try:
            res = json.loads(out)["result"]
            n_claude = len((res.get("claude") or {}).get("accounts") or [])
            codex_ok = bool(((res.get("codex") or {}).get("systemDefault") or {}).get("providerAccountId")) or \
                bool((res.get("codex") or {}).get("accounts"))
            if "claude" in (t["builder_model"], t["reviewer_model"]):
                (ok if n_claude else warn)(f"Orca has {n_claude} Claude account(s)" if n_claude
                                           else "Orca has no Claude account: Orca Settings > Accounts > add Claude")
            if "codex" in (t["builder_model"], t["reviewer_model"]):
                (ok if codex_ok else warn)("Orca can use Codex" if codex_ok
                                           else "Orca has no Codex account: sign in to Codex (codex login) or add it in Orca")
        except Exception:
            warn(f"could not read Orca's accounts (is Orca running, and is its data folder {af.runner_dir(cfg)}?)")
            problems.append("orca")
    tok = af.secret_get(cfg["tracker"]["token_secret"]) if cfg["tools"]["work_tracker"] == "clickup" else None
    if cfg["tools"]["work_tracker"] == "clickup":
        (ok if tok else warn)(f"ClickUp token stored as '{cfg['tracker']['token_secret']}'" if tok
                              else "no ClickUp token stored: run  afp install  (hotfixes cannot open the hours gate without it)")
    return problems


def clickup(path, token):
    req = urllib.request.Request(f"https://api.clickup.com/api/v2/{path}", headers={"Authorization": token})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


# ---------------------------------------------------------------- install

def adapter_for(category, tool):
    return af.ADAPTERS.get((category, tool))


def write_adapter_stub(category, tool):
    """A new tool needs an adapter that says how it does what the process asks. Start one."""
    name = category.replace("_", "-")
    path = REPO / "adapters" / f"{name}-{tool}.md"
    if path.exists():
        return path
    ref = next((p for (c, _), p in af.ADAPTERS.items() if c == category), None)
    path.write_text(
        f"# Adapter: {category.replace('_', ' ')} = {tool}\n\n"
        f"How {tool} implements the process. Not written yet: started by `afp install` on "
        f"{platform.node()}.\n\nWrite it to the same headings as {ref or 'the existing adapters'}, so a bot can do every step "
        f"in `process/` with {tool}. Until it is written, bots on this machine cannot use {tool} for this.\n",
        encoding="utf-8")
    return path


def afp_version():
    try:
        return "afp " + str(json.loads((REPO / "package.json").read_text(encoding="utf-8"))["version"])
    except Exception:
        return "afp (version unknown)"


def show_banner():
    """The banner that opens `afp install` (setup/banner.py). It never stops or delays set-up: whatever goes
    wrong in it (the module, the version, the terminal) is ignored."""
    try:
        try:
            version = json.loads((REPO / "package.json").read_text(encoding="utf-8")).get("version")
        except Exception:
            version = None
        sys.stdout.flush()
        import banner                                 # setup/ is on the path (see the top of this file)
        banner.print_banner(version=version if isinstance(version, str) else None)
        sys.stdout.flush()
    except Exception:
        pass


def install_settings():
    """Never normalize an ambiguous or unreadable existing registry during setup."""
    try:
        return af.load(strict=True)
    except Exception:
        bad(f"Existing settings could not be loaded safely: {af.config_path()}. "
            "Correct the settings file before install/update; it was left unchanged.")
        return None


def cmd_install(a):
    if getattr(a, "banner", True):                    # afp update sets it False: the banner opens an install only
        show_banner()
    cfg = install_settings()
    if cfg is None:
        return 1
    fresh = not af.config_path().exists()
    yes = a.yes
    if a.answers:
        cfg = af.merge(cfg, json.loads(pathlib.Path(a.answers).read_text()))
    for kv in a.set or []:
        k, _, v = kv.partition("=")
        setkey(cfg, k.strip(), v.strip())
    pre_set = {kv.partition("=")[0].strip().split(".")[-1] for kv in (a.set or [])}
    redo = a.reconfigure or fresh
    token_in = None
    if a.answers:
        token_in = json.loads(pathlib.Path(a.answers).read_text()).get("tracker_token")
    token_in = token_in or os.environ.get("AFP_TRACKER_TOKEN")

    say(f"agentic-flow set-up on {OSNAME} ({platform.machine()})")
    say(f"  process repository: {REPO}")
    say(f"  settings file:      {af.config_path()}" + ("  (new)" if fresh else "  (updating; press Enter to keep an answer)"))

    # 1. tools
    head("1. Tools")
    if redo and not a.answers and INTERACTIVE and not yes:
        roles = list(LABELS)
        while True:
            for i, r in enumerate(roles, 1):
                spec = cat.entry(r, cfg["tools"][r]) or {}
                std = "" if cfg["tools"][r] == af.DEFAULTS["tools"][r] else "   (changed)"
                say(f"     {i:>2}. {LABELS[r]}: {spec.get('label', cfg['tools'][r])}{std}")
            ans = input("  numbers of the roles to change (Enter = keep these): ").strip()
            if not ans:
                break
            for tok in ans.replace(",", " ").split():
                if tok.isdigit() and 1 <= int(tok) <= len(roles):
                    r = roles[int(tok) - 1]
                    if r in pre_set:
                        continue
                    opts = cat.choices(r)
                    cfg["tools"][r] = choose(LABELS[r], opts, cfg["tools"][r], yes,
                                             labels={o: (cat.entry(r, o) or {}).get("label", o) for o in opts})
    if cfg["tools"]["builder_model"] == cfg["tools"]["reviewer_model"]:
        warn("the builder and the reviewer are the same provider; the process needs review on a different one")
    for k, v in cfg["tools"].items():
        if v == "none" or adapter_for(k, v):
            continue
        warn(f"{LABELS[k]}: '{v}' has no adapter in this repository yet")
        if not yes and confirm(f"Start adapters/{k.replace('_', '-')}-{v}.md for it?", True, yes):
            ok(f"started {write_adapter_stub(k, v).relative_to(REPO)}  (write it, then open a pull request)")

    # models and effort (decision 124)
    head("Models and effort")
    m = cfg.setdefault("models", json.loads(json.dumps(af.DEFAULTS["models"])))
    for job, role in (("builder", "builder_model"), ("reviewer", "reviewer_model")):
        prov = cfg["tools"][role]; ch = af.MODEL_CHOICES.get(prov, {"models": [], "efforts": [], "default": {}})
        cur = m.setdefault(job, {})
        if cur.get("model") not in ch["models"] and cur.get("provider") != prov:
            cur["model"] = ch["default"].get(job, cur.get("model"))      # provider changed: start from its default
        cur["provider"] = prov
        if redo:
            what = "builds" if job == "builder" else "reviews"
            if ch["models"]:
                cur["model"] = choose(f"Model that {what} ({prov})", ch["models"], cur.get("model"), yes)
            if ch["efforts"]:
                cur["effort"] = choose(f"Effort for {what}", ch["efforts"], cur.get("effort") or "high", yes)
            else:
                cur["effort"] = None
    ok(f"builds on {m['builder']['provider']} {m['builder']['model']} ({m['builder'].get('effort') or 'default effort'}), "
       f"reviews on {m['reviewer']['provider']} {m['reviewer']['model']} ({m['reviewer'].get('effort') or 'default effort'})")

    # 2. time and limits
    head("2. Working hours and limits")
    if redo:
        cfg["timezone"] = ask("Time zone (IANA name)", cfg["timezone"], yes)
        try:
            from zoneinfo import ZoneInfo
            ZoneInfo(cfg["timezone"])
        except Exception:
            warn(f"'{cfg['timezone']}' is not a time zone name; keeping {af.DEFAULTS['timezone']}")
            cfg["timezone"] = af.DEFAULTS["timezone"]
        bh = cfg["business_hours"]
        days = ask("Working days (1 = Monday ... 7 = Sunday)", ",".join(map(str, bh["days"])), yes)
        bh["days"] = sorted({int(x) for x in str(days).replace(" ", "").split(",") if x.strip().isdigit() and 1 <= int(x) <= 7}) or bh["days"]
        bh["start"] = int(ask("Bots may start work from (hour, 0-23)", bh["start"], yes))
        bh["end"] = int(ask("and stop starting work at (hour, 1-24)", bh["end"], yes))
        lim = cfg["limits"]
        lim["reserve_percent"] = int(ask("Usage reserve kept for hotfixes and replies (percent)", lim["reserve_percent"], yes))
        dynamic = lim.get("worker_limits", "dynamic") == "dynamic"
        if confirm("Set workers per day and per run from the usage left (dynamic)? n = fixed numbers", dynamic, yes):
            lim["worker_limits"] = "dynamic"
        else:
            lim["worker_limits"] = "static"
            lim["daily_workers"] = int(ask("Workers a project may start per day", lim.get("daily_workers") or 6, yes))
            lim["workers_per_run"] = int(ask("Workers one run may start", lim.get("workers_per_run") or 2, yes))
        for k in ("default_daily_workers", "max_new_workers_per_run"):   # older setting names
            lim.pop(k, None)
    bh = cfg["business_hours"]
    ok(f"{cfg['timezone']}, days {bh['days']}, {bh['start']}:00 to {bh['end']}:00; reserve {cfg['limits']['reserve_percent']}%; "
       + (f"{cfg['limits'].get('daily_workers')} workers a day, {cfg['limits'].get('workers_per_run')} per run (fixed)"
        if cfg['limits'].get('worker_limits') == 'static'
        else "workers per day and per run set by the pacer from the usage left"))
    say("  Adaptive host capacity preference: " + cfg["host_capacity"]["mode"] +
        " (machine-wide admission must be verified separately; this setup does not activate enforcement).")

    # 3. command-line tools
    head("3. Command-line tools")
    missing = check_prereqs(cfg, yes, a.install_missing)
    sign_in(cfg, yes)
    store_tokens(cfg, yes)
    if cfg["tools"]["agent_runner"] == "orca":
        if redo:
            cfg["runner"]["data_dir"] = ask("Orca data folder the bots run on", cfg["runner"]["data_dir"], yes)
        cli = af.runner_cli(cfg)
        if cli:
            cfg["runner"]["cli"] = cli

    # 4. work tracker
    head("4. Work tracker")
    if cfg["tools"]["work_tracker"] == "clickup":
        name = cfg["tracker"]["token_secret"]
        have = af.secret_get(name)
        token = token_in
        if not token and (redo or not have) and INTERACTIVE and not yes:
            say("  A ClickUp personal API token lets the hours gate see open hotfix cards. ClickUp: avatar >")
            say("  Settings > Apps > API Token. It is stored in this system's secret store, never in a file here.")
            token = getpass.getpass("  ClickUp API token (Enter to " + ("keep the stored one" if have else "skip") + "): ").strip()
        if token:
            try:
                user = clickup("user", token)["user"]
                ok(f"token works (ClickUp user {user.get('username') or user.get('id')})")
                ok(f"stored in {af.secret_set(name, token)}")
                have = token
            except Exception as e:
                bad(f"ClickUp did not accept that token ({type(e).__name__}); nothing stored")
        elif have:
            ok(f"token already stored as '{name}'")
        else:
            warn("no token stored; hotfixes will wait for business hours. Run  afp install  again to add one")
        if have:
            try:
                teams = clickup("team", have)["teams"]
                ids = [t["id"] for t in teams]
                if cfg["tracker"]["workspace_id"] not in ids and teams:
                    say("  Workspaces this token can see: " + ", ".join(f"{t['name']} ({t['id']})" for t in teams))
                    cfg["tracker"]["workspace_id"] = ask("Workspace id", teams[0]["id"], yes)
                ok("workspace " + next((f"{t['name']} ({t['id']})" for t in teams if t["id"] == cfg["tracker"]["workspace_id"]),
                                       cfg["tracker"]["workspace_id"]))
                if (fresh or not cfg["projects"]) and confirm("Pick this machine's projects from the workspace's spaces now?", True, yes) \
                        and INTERACTIVE and not yes:
                    discover(cfg, have)
            except Exception as e:
                warn(f"could not list workspaces ({type(e).__name__})")
    else:
        warn(f"{cfg['tools']['work_tracker']}: the hotfix exception and change checks only support ClickUp today")
    ok(f"{len(cfg['projects'])} project(s) recorded: {', '.join(cfg['projects']) or 'none yet (afp project add NAME)'}")

    # 5. development tooling
    head("5. Development tooling")
    if cfg["tools"]["dev_tooling"] == "agentic-flow":
        dt_path, kind = workflow_home(cfg)
        if kind == "earlier":
            ok(f"workflow at {dt_path} (an earlier, separate checkout: this machine keeps using it until  afp workflow switch)")
        elif kind == "settings":
            ok(f"workflow at {dt_path} (named in the settings)")
        else:
            ok(f"workflow built in at {dt_path}")
        if (dt_path / "manage.py").exists():
            setup_dev_tooling(dt_path, yes, kind)
        else:
            bad(f"no workflow at {dt_path}: run  afp update")
    else:
        ok(f"{cfg['tools']['dev_tooling']}: nothing to set up here")

    # connectors for the bots (decision 125)
    head("Connectors for the bots")
    connectors_walkthrough(cfg, yes)

    # 6. save, then hook and command
    head("6. Saving and wiring")
    p = af.save(cfg)
    ok(f"settings saved to {p}")
    if cfg["tools"]["builder_model"] == "claude" or cfg["tools"]["reviewer_model"] == "claude":
        if redo:
            cfg["stop_hook"] = confirm("Run each repository's fast tests before a Claude worker may finish (Stop hook)?",
                                       cfg["stop_hook"], yes)
            af.save(cfg)
        r = run([sys.executable, str(REPO / "scripts" / "install-stop-hook.py"), "--apply" if cfg["stop_hook"] else "--remove"])
        for line in r.stdout.splitlines():
            if line.strip() and not line.startswith("Takes effect"):
                say("        " + line)
    link_command()
    for d in ("budget", "prechecks"):
        (af.runner_dir(cfg) / d).mkdir(parents=True, exist_ok=True)

    # 7. what's next
    head("7. Next")
    problems = check_signins(cfg)
    steps = []
    manual = by_hand(cfg)
    if manual:
        say("  Do by hand:")
        for line in manual:
            say(f"     - {line}")
    if missing:
        steps.append("Install what is listed as MISSING above, then run  afp install  again.")
    if cfg["tools"]["agent_runner"] == "orca":
        steps += [
            "Open Orca and sign in. Settings > Accounts: add your Claude account(s) and Codex; turn on "
            "\"Switch accounts automatically\".",
            "For each existing project use its existing bot; create a new bot only for a genuinely new project. In its chat say:  Read SETUP.md in the process repository at "
            f"{REPO} and carry it out for this project.",
            "Add each bot's connectors (the list above):  afp connectors  walks through them again.",
            "When a project's automations exist:  python3 scripts/apply-hours.py  (dry run), then  --apply.",
            "Set up each project's repository:  afp project setup <path to the repo> --name <Project>",
        ]
    steps.append("Check everything at any time:  afp status")
    for i, s in enumerate(steps, 1):
        say(f"  {i}. {s}")
    # Ordinary installer/update defaults are not permission to convert a project or start cloud work.
    reconcile_projects(cfg, interactive=getattr(a, "reconcile_interactive",
                                                INTERACTIVE and not yes and not a.answers))
    return 0


def reconcile_projects(cfg, interactive):
    """Inspect setup identities, then offer explicit per-project actions on this host only."""
    head("Project enrollment audit")
    if cfg["tools"]["dev_tooling"] != "agentic-flow":
        warn("Agentic Flow is not this host's chosen development workflow; no conversion offered.")
        interactive = False
    rows, warning = rec.orca_setups(cfg, af.orca)
    if warning:
        warn(warning)
    items = rec.audit(cfg, rows)
    audited_projects = copy.deepcopy(cfg["projects"])
    if not items:
        say("  No local project records found. This says nothing about paired remote hosts.")
    say("  This audit covers the installer's host only. Repeat on every worker host; "
        "a valid marker and AFP registration are not proof of bot runtime enforcement.")
    say("  Native chat, Run now, saved-session restore and unwrapped automations are unmanaged; "
        "no automatic native launch control or bot conversion is implied. See docs/HOST-CAPACITY.md.")
    if not interactive:
        say("  Report only: run  afp project reconcile  at a terminal for per-project choices.")

    def convert(item):
        path = item["path"]
        if item.get("host") != "local" or not rec.clean_primary_checkout(path):
            warn("conversion deferred: checkout not clean or verified; review Git status and try again")
            return None
        name = item.get("registered_name")
        if not name:
            # The operator may bind a tracker-only registration, but a name match never grants authority.
            name = ask(f"Name of the AFP project for {path} (choose the existing project name if binding it)",
                       item["name"])
            if not isinstance(name, str) or not name.strip():
                return None
        expected_names = {item["registered_name"]} if item.get("registered_name") else set()
        identity = {"path": path, "name": name, "names": expected_names,
                 "record": copy.deepcopy(audited_projects.get(name))}
        selected = identity["record"]
        if selected is not None:
            registered = selected.get("repo")
            if registered:
                if rec._path(registered) != path:
                    warn("that project name already belongs to another repository; nothing converted")
                    return None
            elif not confirm(f"Bind existing AFP project '{name}' (preserving its bot and tracker) to {path}?",
                             False):
                return None
        try:
            current = af.load(strict=True)
        except (OSError, ValueError, TypeError, AttributeError):
            warn("conversion deferred: registry cannot be read; rerun the audit")
            return None
        if not rec.registration_matches(current, identity) or not rec.clean_primary_checkout(path):
            warn("conversion deferred: registration or checkout changed during prompts; rerun the audit")
            return None
        args = argparse.Namespace(path=path, name=name, yes=False, dev=None, space=None, bot=None,
                                  reconcile_identity=identity)
        if cmd_project_setup(args, current):
            return None
        try:
            fresh = af.load(strict=True)
        except (OSError, ValueError, TypeError, AttributeError):
            warn("registration evidence unavailable after setup; review the setup receipt")
            return None
        registered = {n for n, project in fresh["projects"].items() if rec._path(project.get("repo")) == path}
        if registered != {name}:
            warn("registration identity changed during setup; review the setup receipt")
            return None
        cfg.clear()
        cfg.update(fresh)
        if rec.inspect_repository(path)["marker"] != "valid":
            warn("repository still lacks a valid enrollment marker; review its setup output")
            return None
        return name

    labels = {"convert": "Convert (run the standard repository setup, then review changes)",
              "defer": "Defer (ask next time)", "exclude": "Exclude this repository identity",
              "pilot": "Opt in to a future Claude Cloud pilot (no launch)",
              "confirm": "I authorize this repository for the future pilot"}
    rec.reconcile(cfg, items, interactive=interactive,
                  choose=lambda question, options, default: choose(question, options, default, labels=labels),
                  convert=convert, persist=af.save, cloud_check=rec.cloud_capability, say=say,
                  reload_config=lambda: af.load(strict=True))
    return 0


def workflow_home(cfg):
    """Where this machine's workflow is, and why: (path, kind).
    'settings'  the saved settings name a folder;
    'earlier'   the machine's install link points at an earlier checkout (the separate
                executable-workflow repository). It stays in use until `afp workflow switch`,
                because setting the workflow up from another folder re-points the machine's hooks;
    'built-in'  workflow/ in this clone."""
    named = ((af.saved() or {}).get("dev_tooling") or {}).get("path")
    if named:
        return af.expand(named), "settings"
    share = af.HOME / ".local" / "share" / "executable-workflow"
    try:
        if share.exists():
            target = share.resolve()
            if target != WORKFLOW.resolve() and (target / "manage.py").exists():
                return target, "earlier"
    except OSError:
        pass
    return WORKFLOW, "built-in"


def agent_sdk_found(path):
    """The terminal's Claude sessions need the Claude Agent SDK, from workflow/node_modules or an
    exec-team checkout (EXEC_TEAM_DIR)."""
    code = ("const p=require(process.argv[1]+'/paths.cjs');"
            "try{require.resolve('@anthropic-ai/claude-agent-sdk',{paths:[p.execTeamDir(),process.argv[1]]});}"
            "catch(e){process.exit(1)}")
    return shutil.which("node") is not None and run(["node", "-e", code, str(path)]).returncode == 0


def setup_dev_tooling(path, yes, kind="built-in"):
    """Python packages and the workflow command; its own global set-up is offered, not forced."""
    if (path / "package.json").exists() and not agent_sdk_found(path):
        if shutil.which("npm") and confirm("Install the Claude Agent SDK the workflow's terminal uses (npm install in workflow/)?", True, yes):
            r = subprocess.run(["npm", "install", "--omit=dev", "--no-audit", "--no-fund"], cwd=str(path))
            (ok if r.returncode == 0 else warn)("Claude Agent SDK installed" if r.returncode == 0 else "npm install failed; see above")
        else:
            warn("Claude Agent SDK not installed: the workflow's terminal cannot start Claude sessions until it is")
    r = run([sys.executable, "-c", "import tomlkit, yaml"])
    if r.returncode:
        if confirm("Install the Python packages it needs (tomlkit, pyyaml) for this user?", True, yes):
            r = run([sys.executable, "-m", "pip", "install", "--user", "tomlkit", "pyyaml"])
            if r.returncode:
                r = run([sys.executable, "-m", "pip", "install", "--user", "--break-system-packages", "tomlkit", "pyyaml"])
            (ok if r.returncode == 0 else warn)("tomlkit and pyyaml installed" if r.returncode == 0
                                               else "could not install tomlkit and pyyaml; install them for this Python")
    else:
        ok("tomlkit and pyyaml present")
    # The workflow's own set-up (globals, below) keeps the earlier name, executable-workflow, linked as well.
    share = af.HOME / ".local" / "share" / "agentic-flow"
    if SYSTEM != "Windows" and not share.exists() and not share.is_symlink():
        share.parent.mkdir(parents=True, exist_ok=True)
        share.symlink_to(path)
        ok(f"linked {share}")
    shim_dir = af.HOME / ".local" / "bin"
    shim = shim_dir / ("agentic-flow.cmd" if SYSTEM == "Windows" else "agentic-flow")
    if not shim.exists():
        shim_dir.mkdir(parents=True, exist_ok=True)
        if SYSTEM == "Windows":
            shim.write_text(f'@"{sys.executable}" "{path / "manage.py"}" %*\r\n')
        else:
            shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{path / "manage.py"}" "$@"\n'); shim.chmod(0o755)
        ok(f"command {shim}")
    # Machine-wide set-up: the workflow's skills (BMAD included), hooks and Codex settings for this user.
    if confirm("Set up the workflow for Claude and Codex on this machine (afp workflow globals)?", True, yes):
        r = subprocess.run([sys.executable, str(path / "manage.py"), "globals"])
        (ok if r.returncode == 0 else warn)("global defaults applied" if r.returncode == 0 else "manage.py globals failed; see above")


def link_command():
    """Put `afp` on PATH: ~/.local/bin/afp (macOS, Linux) or %USERPROFILE%\\.local\\bin\\afp.cmd (Windows)."""
    d = af.HOME / ".local" / "bin"
    d.mkdir(parents=True, exist_ok=True)
    if SYSTEM == "Windows":
        f = d / "afp.cmd"
        f.write_text(f'@"{sys.executable}" "{HERE / "afp.py"}" %*\r\n')
    else:
        f = d / "afp"
        f.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "afp.py"}" "$@"\n'); f.chmod(0o755)
    on_path = str(d) in os.environ.get("PATH", "").split(os.pathsep)
    ok(f"command afp: {f}" + ("" if on_path else f"   (add {d} to your PATH to type just 'afp')"))


def discover(cfg, token):
    try:
        spaces = clickup(f"team/{cfg['tracker']['workspace_id']}/space?archived=false", token)["spaces"]
    except Exception as e:
        warn(f"could not list spaces ({type(e).__name__})"); return
    say("  Spaces in the workspace:")
    for i, s in enumerate(spaces, 1):
        mark = "  (recorded)" if any(p.get("space_id") == s["id"] for p in cfg["projects"].values()) else ""
        say(f"     {i}. {s['name']}{mark}")
    picked = input("  Numbers of the projects this machine runs (comma separated, Enter for none): ").strip()
    for n in [x.strip() for x in picked.split(",") if x.strip().isdigit()]:
        s = spaces[int(n) - 1] if 0 < int(n) <= len(spaces) else None
        if s:
            name = ask(f"Project name for '{s['name']}'", s["name"])
            bot = ask(f"Its bot's name in Orca (Enter if none yet)", "")
            cfg["projects"][name] = {"space_id": s["id"], **({"bot": bot} if bot else {})}
            ok(f"{name}: space {s['id']}")


# ---------------------------------------------------------------- other commands

def cmd_status(a):
    cfg = af.load()
    say(f"agentic-flow on {OSNAME}: {REPO}")
    p = af.config_path()
    (ok if af.saved() else bad)(f"settings {p}" if af.saved() else f"no settings yet: run  afp install")
    head("Tools chosen")
    for k, v in cfg["tools"].items():
        ad = adapter_for(k, v)
        say(f"  {LABELS[k]}: {v}" + ("" if v == "none" or ad else "   (no adapter yet)"))
    head("Command-line tools")
    missing = check_prereqs(cfg, fix=False)
    head("Sign-ins")
    check_signins(cfg)
    head("Repository")
    r = run(["git", "-C", str(REPO), "status", "-sb"])
    first = r.stdout.splitlines()[0] if r.stdout else "?"
    (warn if "behind" in first or "ahead" in first else ok)(first.strip("# "))
    head("Projects")
    for n, pj in cfg["projects"].items():
        ok(f"{n}: space {pj.get('space_id', '?')}" + (f", bot {pj['bot']}" if pj.get("bot") else ""))
        left = [c[2] for c in connector_list(cfg) if c[1] not in pj.get("connectors", [])]
        if left:
            warn(f"{n}: connectors not recorded as added: {', '.join(left)}  (afp connectors {n})")
    if not cfg["projects"]:
        warn("none recorded (afp project add NAME --space ID, or afp project discover)")
    if af.runner_cli(cfg) and getattr(a, "full", False):
        head("Agent runner (scripts/check-config.py)")
        subprocess.run([sys.executable, str(REPO / "scripts" / "check-config.py")])
    elif af.runner_cli(cfg):
        say("\n  For the bots and automations themselves:  afp status --full")
    return 1 if missing else 0


def cmd_update(a):
    if install_settings() is None:
        return 1
    head("Pulling the latest process")
    git = lambda *args, **kw: run(["git", "-C", str(REPO), *args], **kw)
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    want = getattr(a, "channel", None) or ("main" if branch == "HEAD" else None)   # a clone at a release tag moves to main, as before
    if want:
        # Moving a clone is only on the owner's word (--channel), or off a tag that cannot be updated: the bots
        # on this machine read this clone live. Everything is checked and fetched before the checkout changes.
        st = git("status", "--porcelain")
        if st.returncode:
            bad("git status failed here, so this clone was left as it is"); return 1
        if st.stdout.strip():
            bad(f"this clone has local changes; commit or remove them before moving it to {want}"); return 1
        if subprocess.run(["git", "-C", str(REPO), "fetch", "origin", want]).returncode:
            bad(f"could not fetch {want} from origin; this clone was left as it is"); return 1
        if branch != want:
            if subprocess.run(["git", "-C", str(REPO), "checkout", "-B", want, "--track", f"origin/{want}"]).returncode:
                bad(f"could not move this clone to {want};  git status  shows where it is now"); return 1
            ok(f"this clone now follows {want}")
        else:                                         # already on a branch of that name: it must really be that channel
            if git("merge-base", "--is-ancestor", "HEAD", f"origin/{want}").returncode:
                bad(f"this clone's {want} holds commits that are not on origin/{want} (it followed something else); it was left as it is. "
                    f"To put it on the channel:  git -C {REPO} checkout -B {want} --track origin/{want}"); return 1
            if git("branch", f"--set-upstream-to=origin/{want}", want).returncode:
                bad(f"could not make this clone's {want} follow origin/{want}; it was left as it is"); return 1
    r = subprocess.run(["git", "-C", str(REPO), "pull", "--ff-only"])
    up = git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}").stdout.strip()
    say("  This clone follows " + {"origin/stable": "stable: releases only", "origin/main": "main: every merge, released or not (afp update --channel stable follows releases)"}.get(up, f"{up or 'no branch on origin'}: neither releases nor main"))
    if r.returncode:
        bad("git pull failed (local changes or a diverged branch); fix that, then run  afp update  again")
        return 1
    cfg = install_settings()
    if cfg is None:
        return 1
    workflow_models(workflow_home(cfg)[0], refresh=True, quiet=True)   # newest Codex versions, best effort
    # Updates have historically taken host defaults without questions. Reconciliation is separate:
    # attended updates offer each project while an explicit --yes or non-TTY is report-only.
    a.reconcile_interactive = INTERACTIVE and not getattr(a, "yes", False)
    a.yes = True; a.answers = None; a.set = None; a.reconfigure = False
    a.install_missing = getattr(a, "install_missing", False)
    a.banner = False
    return cmd_install(a)


def cmd_project(a):
    cfg = af.load(); saved = af.saved() or {}
    if a.action == "setup":
        return cmd_project_setup(a, cfg)
    if a.action == "reconcile":
        return reconcile_projects(cfg, INTERACTIVE and not a.yes)
    saved.setdefault("projects", {})
    if a.action == "list":
        for n, p in cfg["projects"].items():
            say(f"{n}: {json.dumps(p)}")
        return 0
    if a.action == "add":
        entry = saved["projects"].get(a.name, {})
        if a.space: entry["space_id"] = a.space
        if a.bot: entry["bot"] = a.bot
        saved["projects"][a.name] = entry
    elif a.action == "remove":
        saved["projects"].pop(a.name, None)
    elif a.action == "discover":
        tok = af.secret_get(cfg["tracker"]["token_secret"])
        if not tok:
            bad("no tracker token stored: run  afp install"); return 1
        merged = af.merge(cfg, saved); discover(merged, tok); saved["projects"] = merged["projects"]
    af.save(saved)
    ok("saved"); return 0


def bmad_version(root):
    """BMAD version recorded in a _bmad install (repo or baseline), or None."""
    m = pathlib.Path(root) / "_bmad" / "_config" / "manifest.yaml"
    try:
        for line in m.read_text().splitlines():
            if line.strip().startswith("version:"):
                return line.split(":", 1)[1].strip()
    except Exception:
        return None


def latest_bmad():
    if not shutil.which("npm"):
        return None
    r = run(["npm", "view", "bmad-method", "version"])
    return r.stdout.strip() or None


def guess_fast_test(repo):
    """A first guess at a fast, change-scoped test command from the repository's own files."""
    pj = repo / "package.json"
    if pj.exists():
        runner = "pnpm" if (repo / "pnpm-lock.yaml").exists() else "bun" if (repo / "bun.lock").exists() or \
            (repo / "bun.lockb").exists() else "yarn" if (repo / "yarn.lock").exists() else "npm"
        if (repo / "turbo.json").exists():
            return f"{runner} turbo run test --filter=...[origin/staging] --concurrency=2 -- --maxWorkers=4"
        try:
            scripts = json.loads(pj.read_text()).get("scripts", {})
        except Exception:
            scripts = {}
        if "test" in scripts:
            return f"{runner} {'run ' if runner == 'npm' else ''}test" + (" -- --maxWorkers=4" if "vitest" in scripts["test"] or "jest" in scripts["test"] else "")
    if (repo / "Gemfile").exists():
        return "bundle exec rspec --fail-fast" if (repo / "spec").exists() else "bin/rails test"
    if (repo / "pyproject.toml").exists() or (repo / "pytest.ini").exists():
        return "python3 -m pytest -x -q"
    return None


def set_loop_models(repo, cfg):
    """Write the chosen build and review models and efforts into the repository's bmad-loop policy (decision 124)."""
    pol = repo / ".bmad-loop" / "policy.toml"
    if not pol.exists():
        return
    try:
        import tomlkit
    except ImportError:
        warn("tomlkit is missing, so the build and review models were not written to .bmad-loop/policy.toml"); return
    doc = tomlkit.parse(pol.read_text())
    ad = doc.setdefault("adapter", tomlkit.table())
    m = cfg["models"]
    for job, sect in (("builder", "dev"), ("reviewer", "review")):
        t = ad.setdefault(sect, tomlkit.table())
        prov = m[job].get("provider") or cfg["tools"]["builder_model" if job == "builder" else "reviewer_model"]
        t["model"] = af.concrete_model(prov, m[job]["model"])
        args, cleaned, i = [str(x) for x in t.get("extra_args", [])], [], 0
        while i < len(args):                 # drop an earlier effort setting, keep everything else
            if args[i] == "--effort" or (args[i] == "-c" and i + 1 < len(args) and args[i + 1].startswith("model_reasoning_effort")):
                i += 2; continue
            cleaned.append(args[i]); i += 1
        t["extra_args"] = cleaned + af.effort_args(prov, m[job].get("effort"))
    pol.write_text(tomlkit.dumps(doc))
    ok(f"bmad-loop: builds on {m['builder']['model']}, reviews on {m['reviewer']['model']} (.bmad-loop/policy.toml; commit it through a pull request)")


BMAD7_VERSION = re.compile(r"7\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")   # ASCII digits only: \d would take others
BMAD_MODULE = re.compile(r"[a-z0-9][a-z0-9-]*")
BMAD_SKILL_FOLDERS = (".agents/skills", ".claude/skills")


def terminal():
    """A person is at the terminal: stdin and stdout are both terminals. BMAD's installer refuses to
    ask its questions without either."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def bmad_setting(cfg):
    """(version, modules) from this machine's settings; the version is None when none is pinned, which
    means BMAD's latest release. Raises ValueError for a setting that cannot be used: a version must be
    an exact 7.x.y string and the modules a non-empty list of plain names, since both go on a command
    line. The modules are checked with or without a version."""
    b = cfg.get("bmad")
    if b is None:
        b = {}
    if not isinstance(b, dict):
        raise ValueError("the bmad setting must hold bmad.version and bmad.modules")
    version = b.get("version")
    if version is None or version == "":
        version = None
    elif not isinstance(version, str) or not BMAD7_VERSION.fullmatch(version):
        raise ValueError(f"bmad.version must be an exact BMAD 7 release such as \"7.2.1\" (it is {json.dumps(version)})")
    modules = b.get("modules")
    if modules is None:
        modules = ["method"]
    if not isinstance(modules, list) or not modules or len(set(map(str, modules))) != len(modules) \
            or not all(isinstance(m, str) and BMAD_MODULE.fullmatch(m) for m in modules):
        raise ValueError(f"bmad.modules must be a list of module names such as [\"method\"] (it is {json.dumps(modules)})")
    return version, modules


def workflow_fix(kind):
    return {"built-in": "run  afp update", "earlier": "run  afp workflow switch",
            "settings": "point dev_tooling.path at a current workflow, or clear it"}[kind]


def workflow_generation(dt, repo):
    """What the selected workflow says the repository's BMAD generation is: (6 or 7, None), or
    (None, why). The rule lives in the workflow (manage.py bmad-generation) and nowhere else."""
    r = run([sys.executable, str(dt / "manage.py"), "bmad-generation", str(repo)])
    out = (r.stdout or "").strip()
    if r.returncode == 0 and out in ("6", "7"):
        return int(out), None
    if r.returncode == 3:
        return None, (r.stderr or "").strip() or "this repository's BMAD version cannot be told"
    return None, None


def bmad6_here(repo):
    """True when the repository already holds BMAD 6: a _bmad folder (its manifest included), or bmad
    skills in a skills folder. Asked only of a repository the workflow does not call BMAD 7.
    Raises OSError when a skills folder is there and cannot be listed: absence is then not established."""
    if os.path.lexists(repo / "_bmad"):
        return True
    for folder in BMAD_SKILL_FOLDERS:
        try:
            names = os.listdir(repo / folder)
        except FileNotFoundError:
            continue
        if any(n == "bmad" or n.startswith("bmad-") for n in names):
            return True
    return False


def bmad_node(version):
    """Node 22 or later, which BMAD 7's tools need; looked at only just before one of them would run.
    True, or False when no tool can run and set-up goes on without (no version is pinned), or None
    when set-up must stop (a version is pinned)."""
    if run(["node", "-e", "process.exit(+process.versions.node.split('.')[0] >= 22 ? 0 : 1)"]).returncode == 0:
        return True
    if version:
        bad(f"BMAD {version} needs Node.js 22 or later; update Node (bmad.version pins BMAD {version} on this machine)")
        return None
    warn("BMAD 7 needs Node.js 22 or later, which is not on this machine: none of BMAD's tools were run")
    return False


def bmad_tool(repo, package, args):
    """Run one of BMAD's own tools in the repository, the terminal handed to it and its output left
    alone. Its exit code, or None when it could not be started (said)."""
    cmd = ["npx", "-y", package] + args
    say("        $ " + " ".join(cmd))
    try:
        return subprocess.run(cmd, cwd=repo, shell=(SYSTEM == "Windows")).returncode
    except OSError as e:
        say(f"        npx could not be started ({e})")
        return None


BMAD_KNOWN = 7      # the BMAD generation this agentic-flow can set up; with no pin, set-up stays inside it
BMAD_PATHS = [".agents/skills", ".claude/skills", "_bmad", "skills-lock.json"]


def bmad_uncommitted(repo):
    """Uncommitted changes in the files BMAD's updater rewrites. BMAD keeps a project's own settings
    (_bmad/custom) apart and leaves them alone, but it overwrites its skills: with those committed, anything
    an update replaces is in git."""
    r = run(["git", "-C", str(repo), "status", "--porcelain", "--", *BMAD_PATHS])
    return r.returncode != 0 or bool(r.stdout.strip())


def bmad7_install(repo, cfg, dt, kind, yes):
    """BMAD installs, updates and upgrades itself; set-up finds out what is there and runs BMAD's own
    tool before the workflow's init (decision 156). Returns "installed" (BMAD 7 installed, or BMAD 6
    upgraded), "present" (BMAD 7 was there: updated or not), "bmad6" (stays on BMAD 6), "declined"
    (no BMAD, none installed), or None when set-up must stop (the reason has been printed)."""
    try:
        version, modules = bmad_setting(cfg)
    except ValueError as e:
        bad(f"{e}; fix it with  afp config set  (afp config set bmad.version null  means BMAD's latest release)")
        return None
    # With no pin: the newest release of the BMAD generation this agentic-flow knows (npm reads "@7" as the
    # highest 7.x). A new generation is taken up by a release of agentic-flow that knows it, never by a date.
    package = f"bmad-method@{version or BMAD_KNOWN}"
    attended = not yes and terminal()
    gen, why = workflow_generation(dt, repo)
    if gen is None:
        bad(why or f"the workflow at {dt} does not know BMAD 7: {workflow_fix(kind)}")
        return None

    if gen == 7:
        ok("BMAD 7 is installed here (skills-lock.json)")
        if not confirm(f"Update BMAD with its own updater (npx {package} update)?", True, not attended):
            say("        BMAD not updated")
            return "present"
        if bmad_uncommitted(repo):
            # An update on top of uncommitted edits could not be told apart from them, or undone.
            warn("BMAD's files here have uncommitted changes (" + ", ".join(BMAD_PATHS) + ")")
            if not attended or not confirm("Update anyway? What the update replaces could not be got back from git", False):
                say("        BMAD not updated: commit or stash those changes, then run  afp project setup  again")
                return "present"
        node = bmad_node(version)
        if not node:
            if node is False:
                say("        BMAD not updated")
            return None if node is None else "present"
        rc = bmad_tool(repo, package, ["update", "-d", str(repo)])
        if rc is None:
            warn("BMAD's update could not be started; this repository is still BMAD 7 (a failed update can leave some modules updated and others not: see  git status). Run  afp project setup  again to retry")
        elif rc:
            warn(f"BMAD's update failed (exit {rc}; what it said is above); this repository is still BMAD 7 (a failed update can leave some modules updated and others not: see  git status). Run  afp project setup  again to retry")
        gen, why = workflow_generation(dt, repo)
        if gen != 7:
            bad(why or "after BMAD's update the repository is no longer a BMAD 7 install (skills-lock.json does not name BMAD's bmad skill): look at  git status  here")
            return None
        if rc == 0:
            ok(f"BMAD updated ({package})")
        return "present"

    try:
        six = bmad6_here(repo)
    except OSError as e:
        bad(f"cannot tell whether this repository already has BMAD skills ({e}); nothing was installed")
        return None
    if six:
        warn("this repository has BMAD 6")
        if not attended:
            say("        left on BMAD 6: the upgrade to BMAD 7 is offered only to a person at a terminal (afp project setup  without --yes)")
            return "bmad6"
        if not confirm(f"Upgrade to BMAD 7 with BMAD's own installer (npx {package} install)? It asks you to confirm and to choose modules and tools", False):
            say("        stays on BMAD 6")
            return "bmad6"
        node = bmad_node(version)
        if not node:
            if node is False:
                say("        stays on BMAD 6")
            return None if node is None else "bmad6"
        rc = bmad_tool(repo, package, ["install", "-d", str(repo)])
        if rc != 0:
            bad("BMAD's installer " + ("could not be started" if rc is None else f"ended with exit {rc}") + ": not upgraded. If you declined at its own question nothing "
                "was changed; otherwise it may have left part of an install: look at  git status  here before running this again")
            return None
    else:
        if not confirm(f"Install BMAD with its own installer (npx {package} install)? Declining sets this repository up on the workflow's BMAD 6 baseline", True, not attended):
            warn("BMAD not installed; the workflow's init sets this repository up on its BMAD 6 baseline")
            return "declined"
        node = bmad_node(version)
        if not node:
            if node is False:
                warn("BMAD not installed; the workflow's init sets this repository up on its BMAD 6 baseline")
            return None if node is None else "declined"
        # Attended, the person chooses modules and tools in BMAD's installer; otherwise fixed answers.
        answers = [] if attended else ["-m", ",".join(modules), "-t", "claude-code,codex", "-y"]
        rc = bmad_tool(repo, package, ["install", "-d", str(repo)] + answers)
        if rc != 0:
            bad("BMAD's installer " + ("could not be started" if rc is None else f"failed (exit {rc})") + ". It may have left part of an install: look at  "
                "git status  here and discard it before running this again")
            return None
    gen, why = workflow_generation(dt, repo)
    if gen != 7:
        bad(why or "BMAD's installer finished, but the repository is not a BMAD 7 install (skills-lock.json does not name BMAD's bmad skill)")
        return None
    ok(f"BMAD 7 installed by its own installer ({package}); its skills are recorded in skills-lock.json")
    return "installed"


def cmd_project_setup(a, cfg):
    """Set one project's repository up for the process; uses whatever is already there."""
    repo = pathlib.Path(os.path.expanduser(a.path or ".")).resolve()
    if run(["git", "-C", str(repo), "rev-parse", "--show-toplevel"]).returncode:
        bad(f"{repo} is not a git repository"); return 1
    repo = pathlib.Path(run(["git", "-C", str(repo), "rev-parse", "--show-toplevel"]).stdout.strip())
    name = a.name or next((n for n, p in cfg["projects"].items() if p.get("repo") == str(repo)), None) \
        or ask("Project name (as in the tracker and Orca)", repo.name)
    say(f"Project {name}: {repo}")
    yes = getattr(a, "yes", False)
    tool = cfg["tools"]["dev_tooling"]

    head("Workflow")
    have = bmad_version(repo)
    ew = next((repo / f for f in (".agentic-flow.json", ".executable-workflow.json") if (repo / f).exists()),
              repo / ".agentic-flow.json")
    if tool == "agentic-flow":
        dt, _kind = workflow_home(cfg)
        if not (dt / "manage.py").exists():
            bad(f"the workflow is not at {dt}: run  afp install  first"); return 1
        base = bmad_version(dt / "baseline")
        if ew.exists():
            ok(f"workflow already set up here ({json.loads(ew.read_text()).get('baseline', '?')})")
        else:
            warn("workflow not set up in this repository yet")
        seven = bmad7_install(repo, cfg, dt, _kind, yes)
        if seven is None:
            bad(f"set-up stopped; {name} was not recorded")
            return 1
        # An install or upgrade just made is followed by init without a second question: the two belong together.
        # On BMAD 7 too: init is what writes and checks the mandatory review, so it is not left to a question.
        if seven in ("installed", "present") or confirm("Run the workflow's init (adds only what is missing; never replaces files)?", True, yes):
            args = [sys.executable, str(dt / "manage.py"), "init", str(repo)] + (["--dev", a.dev] if a.dev else [])
            rc = subprocess.run(args).returncode
            if rc:
                # A failed init can leave the repository without its mandatory review: stop, record nothing.
                bad(f"workflow init failed (exit {rc}); {name} was not recorded. Fix the cause, then run this again")
                return 1
            ok("workflow init done")
        have = bmad_version(repo)
        latest = latest_bmad()
        if seven in ("installed", "present"):
            say(f"  BMAD: this repository has BMAD 7 from its own installer (recorded in skills-lock.json); latest release {latest or '?'}")
        else:
            say(f"  BMAD: this repository {have or 'none'}, workflow baseline {base or '?'}, latest release {latest or '?'}")
            if latest and base and base.lstrip("v") != latest.lstrip("v"):
                warn(f"the workflow's BMAD baseline ({base}) is behind the latest release ({latest}); run  afp update")
    elif tool == "bmad-method":
        if have:
            ok(f"BMAD {have} already installed here")
        try:
            six = bmad6_here(repo)
        except OSError:
            six = True
        if six and (yes or not terminal()):
            # The same rule as the workflow's own path (decision 156): BMAD 6 is upgraded only by a person.
            say("        left as it is: BMAD's installer upgrades a BMAD 6 repository, and that is offered only to a person at a terminal")
        elif confirm("Run BMAD's own installer in this repository (npx bmad-method install)?", not have and not six, yes):
            rc = subprocess.run(["npx", "bmad-method", "install"], cwd=repo, shell=(SYSTEM == "Windows")).returncode
            if rc:
                bad(f"BMAD's installer ended with exit {rc}; {name} was not recorded")
                return 1
    else:
        ok(f"{tool}: nothing to set up in the repository")

    if tool == "agentic-flow":
        set_loop_models(repo, cfg)

    head("Fast tests before a worker stops")
    ft = repo / ".agentic" / "fast-test"
    if ft.exists():
        ok(f".agentic/fast-test: {next((l for l in ft.read_text().splitlines() if l.strip() and not l.startswith('#')), '?')}")
    else:
        guess = guess_fast_test(repo)
        cmd = ask("Fast, change-scoped test command for this repository (Enter to accept, '-' to skip)", guess or "-", yes)
        if cmd and cmd != "-":
            ft.parent.mkdir(parents=True, exist_ok=True)
            ft.write_text(f"# Fast tests for the Stop hook (decision 119): scoped to what changed, sizing line limits.\n{cmd}\n")
            ok("wrote .agentic/fast-test; commit it through a normal pull request")
        else:
            warn("no .agentic/fast-test: the Stop hook stays off for this repository")

    head("Recording the project")
    identity = getattr(a, "reconcile_identity", None)
    if identity is not None:
        entry = copy.deepcopy(cfg["projects"].get(name, {}))
    else:
        saved = af.saved() or {}
        entry = saved.setdefault("projects", {}).get(name, cfg["projects"].get(name, {}))
    entry["repo"] = str(repo)
    if a.space: entry["space_id"] = a.space
    if a.bot: entry["bot"] = a.bot
    if not entry.get("space_id") and cfg["tools"]["work_tracker"] == "clickup" and not yes:
        sp = ask("Its ClickUp space id (Enter to skip; afp project discover can find it)", "")
        if sp: entry["space_id"] = sp
    if identity is not None:
        try:
            latest_cfg = af.load(strict=True)
        except (OSError, ValueError, TypeError, AttributeError):
            bad("registry cannot be read; no registration written. Inspect setup changes before retrying.")
            return 1
        if name != identity["name"] or rec._path(str(repo)) != identity["path"] or not rec.registration_matches(latest_cfg, identity):
            bad("registry changed during setup; no registration written. Inspect setup changes and rerun audit.")
            return 1
        # Write only the selected record into the fresh config; unrelated concurrent edits are retained.
        latest_cfg["projects"][name] = entry
        af.save(latest_cfg)
    else:
        saved["projects"][name] = entry
        af.save(af.merge(af.load(), saved))
    ok(f"{name}: " + ", ".join(f"{k} {v}" for k, v in entry.items()))
    r = run(["git", "-C", str(repo), "status", "--porcelain"])
    if r.stdout.strip():
        say("  The repository now has uncommitted changes from this set-up: review them and open a pull request.")
    # BMAD's own setup creates _bmad/scripts; until it has run, init cannot write or check the review.
    unready = seven == "present" and not (repo / "_bmad" / "scripts" / "resolve_customization.py").exists()
    if tool == "agentic-flow" and unready:
        warn("the mandatory independent review is NOT configured in this repository yet (BMAD's own setup has not been run here)")
    if tool == "agentic-flow" and (seven == "installed" or unready):
        say("  Next: in an agent session in this repository say  bmad setup , then run  afp project setup  here again:")
        say("        that run configures and checks the mandatory review, which is not in place until then.")
    say(f"  Next: in Orca, tell {name}'s bot to read SETUP.md in {REPO} and carry it out.")
    return 0


def cmd_config(a):
    cfg = af.load()
    if a.action == "show":
        say(f"# {af.config_path()}"); say(json.dumps(cfg, indent=2))
    elif a.action == "get":
        say(json.dumps(getkey(cfg, a.key)))
    elif a.action == "set":
        s = af.saved() or {}
        setkey(s, a.key, a.value); af.save(s); ok(f"{a.key} = {getkey(af.load(), a.key)}")
    return 0


def cmd_connectors(a):
    cfg = af.load()
    if a.project and a.project not in cfg["projects"]:
        bad(f"no project '{a.project}' recorded; see  afp project list"); return 1
    head("Connectors for the bots")
    connectors_walkthrough(cfg, False, a.project)
    return 0


WORKFLOW = REPO / "workflow"
# afp name -> the workflow tool's own sub-command (docs/ROLLUP-PLAN.md, "Names after stage 3")
WORKFLOW_ALIASES = {"review": "q" + "a", "review-file": "q" + "a-file", "cleanup": "worktree-cleanup"}


def cmd_workflow(a):
    """Run the development workflow that lives in workflow/ of this clone (roll-up stage 3a).
    A machine set up from the earlier, separate checkout uses that until  afp workflow switch."""
    home, kind = workflow_home(af.load())
    tool = home / "manage.py"
    if not tool.exists():
        bad(f"no workflow at {home}; run  afp update"); return 1
    if kind == "earlier" and a.args and a.args[0] not in ("--", "switch"):
        say(f"  (this machine's workflow is the earlier checkout at {home}; it stays in use until  afp workflow switch)")
    args = list(a.args)
    if args and args[0] == "--":
        args = args[1:]
    if args and args[0] == "switch":
        import switch as sw
        flags = set(args[1:])
        unknown = flags - {"--undo", "--check", "--yes"}
        if unknown:
            bad("afp workflow switch takes --check, --yes or --undo"); return 1
        head("Switch this machine's workflow")
        if "--undo" in flags:
            return sw.undo(say, confirm, yes="--yes" in flags)
        return sw.switch(WORKFLOW, say, confirm, yes="--yes" in flags, check_only="--check" in flags)
    if args and args[0] == "models":
        return workflow_models(home, refresh="--refresh" in args[1:])
    if not args:
        say("usage: afp workflow <init|loop|globals|review|review-file|cleanup|switch|models|skills> [arguments]")
        say("  init PROJECT [--dev claude|codex]   set a repository up for the workflow")
        say("  loop PROJECT [--dev ...]            add the build loop to a repository")
        say("  globals                             set this machine up (skills, hooks, Codex settings)")
        say("  review OUTPUT.json PROMPT           independent review (review-file takes a prompt file)")
        say("  cleanup [--apply]                   remove merged worktrees on the owner's cleanup list")
        say("  switch [--check|--yes|--undo]       move this machine from an earlier checkout to workflow/")
        say("  models [--refresh]                  which Codex version each tier (astra, sol, luna) means here")
        say("  skills check PROJECT                whether a project's skills are its own and committed (changes nothing)")
        say("  skills own PROJECT [--dry-run] [--drop-workflow-links] [--set-aside-temporaries]")
        say("                                      make a project's skills its own: pair them, or copy the workflow's into a project with none")
        say("  skills machine check|retire|restore [--project PATH] [--except NAME-OR-PATH] [--dry-run]")
        say("                                      the machine-wide BMAD skill links: check every recorded project, remove them, put them back")
        return 0
    args[0] = WORKFLOW_ALIASES.get(args[0], args[0])
    if args[0] == "skills" and kind == "earlier":
        # The earlier checkout predates this command; running it there would only fail on its arguments.
        bad(f"the earlier checkout at {home} has no skills command: run  afp workflow switch  first"); return 1
    missing = [m for m in ("tomlkit", "yaml") if not _has_module(m)]
    if missing and args[0] in ("init", "loop", "globals", "apply-estate", "skills"):
        bad("Python packages missing: " + ", ".join("pyyaml" if m == "yaml" else m for m in missing)
            + f"  (python3 -m pip install -r {home / 'requirements.txt'})"); return 1
    return subprocess.run([sys.executable, str(tool), *args]).returncode


def workflow_models(home, refresh=False, quiet=False):
    """Show, and with refresh re-read from Codex, which version each Codex tier resolves to."""
    tool = home / "codex-models.cjs"
    if not tool.exists() or not shutil.which("node"):
        if not quiet:
            warn("this workflow checkout has no model tiers (or Node.js is missing)")
        return 1
    r = run(["node", str(tool)] + (["--refresh"] if refresh else []), timeout=40)
    try:
        info = json.loads(r.stdout)
    except ValueError:
        if not quiet:
            bad("could not read the Codex model tiers")
        return 1
    if quiet:
        return 0
    if info.get("error"):
        warn(f"Codex's model list could not be read ({info['error']}); using what was saved before")
    for tier, model in info["resolved"].items():
        ok(f"{tier}: {model}")
    say("        from Codex's own list, read " + info["at"] if info.get("at")
        else "        no list saved yet, so these are the built-in names; run  afp workflow models --refresh")
    say("        Claude's opus, sonnet, haiku and fable follow the newest version through Claude Code itself.")
    return 0


def _has_module(name):
    import importlib.util
    return importlib.util.find_spec(name) is not None


SCRIPTS = {"pace": "pace.py", "overnight": "overnight.py", "hours": "apply-hours.py", "guard": "guard.py"}


def cmd_script(a):
    """afp pace / overnight / hours: the scripts the bots and automations call, under one command."""
    args = [x for x in a.args if x != "--"]
    if a.cmd == "overnight" and not args:
        args = ["status"]
    folder = pathlib.Path(af.runner_dir(af.load()))
    if not folder.is_dir() and not (a.cmd == "guard" and args == ["uninstall"]):   # removing the schedule needs no runner
        bad(f"the agent runner's folder ({folder}) is not on this machine: afp {a.cmd} works where the bots run")
        return 1
    return subprocess.run([sys.executable, str(REPO / "scripts" / SCRIPTS[a.cmd]), *args]).returncode


def cmd_uninstall(a):
    r = run([sys.executable, str(REPO / "scripts" / "guard.py"), "uninstall"])
    if r.returncode:
        # A schedule left behind would go on stopping processes, and without the saved settings it would
        # do so without this machine's keep list: nothing else is removed until it is gone.
        bad(f"the guard's schedule could not be removed ({(r.stderr or r.stdout or '').strip()[-200:]}); nothing else was removed. Run  afp guard uninstall  and then this again")
        return 1
    run([sys.executable, str(REPO / "scripts" / "install-stop-hook.py"), "--remove"])
    ok("Stop hook removed")
    for f in (af.HOME / ".local" / "bin" / "afp", af.HOME / ".local" / "bin" / "afp.cmd"):
        if f.exists():
            f.unlink(); ok(f"removed {f}")
    if a.purge:
        p = af.config_path()
        if p.exists():
            p.unlink(); ok(f"removed {p}")
        warn("stored tokens are left in the system's secret store; remove them there if you want")
    say("The repository itself is untouched; delete the folder to remove it.")
    return 0


def main():
    ap = argparse.ArgumentParser(prog="afp", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=afp_version())
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("install", help="guided set-up (safe to run again)")
    i.add_argument("--yes", "-y", action="store_true", help="take every default, install missing tools, ask nothing")
    i.add_argument("--answers", help="JSON file with answers (settings shape; may add tracker_token)")
    i.add_argument("--set", action="append", metavar="KEY=VALUE", help="one answer, e.g. tools.work_tracker=linear")
    i.add_argument("--reconfigure", action="store_true", help="ask every question again")
    i.add_argument("--install-missing", action="store_true", help="install missing command-line tools without asking")
    sub.add_parser("host-capacity", help="report host headroom or explicitly gate an owned foreground command")
    s = sub.add_parser("status", help="what is installed, signed in and configured")
    s.add_argument("--full", action="store_true", help="also check the bots and automations")
    u = sub.add_parser("update", help="git pull, then apply anything new")
    u.add_argument("--install-missing", action="store_true")
    u.add_argument("--yes", "-y", action="store_true", help="report project enrollment only; no conversion prompts")
    u.add_argument("--channel", choices=["stable", "main"], help="follow releases (stable) or every merge (main) from now on")
    p = sub.add_parser("project", help="projects this machine runs")
    p.add_argument("action", choices=["setup", "add", "list", "remove", "discover", "reconcile"])
    p.add_argument("name", nargs="?", help="project name (add/remove), or the repository path (setup)")
    p.add_argument("--space"); p.add_argument("--bot")
    p.add_argument("--name", dest="pname", help="setup: the project's name (default: the repository folder)")
    p.add_argument("--dev", choices=["claude", "codex"], help="setup: who builds by default in this repository")
    p.add_argument("--yes", "-y", action="store_true", help="setup: accept every default; reconcile: report only")
    c = sub.add_parser("config", help="show or change the saved settings")
    c.add_argument("action", choices=["show", "get", "set"])
    c.add_argument("key", nargs="?"); c.add_argument("value", nargs="?")
    cn = sub.add_parser("connectors", help="walk through each bot's connectors to the chosen tools")
    cn.add_argument("project", nargs="?", help="only this project")
    wf = sub.add_parser("workflow", help="the development workflow in this clone (init, loop, globals, review, cleanup, skills check, skills own)")
    wf.add_argument("args", nargs=argparse.REMAINDER)
    for name, text in (("pace", "the pacer: how fast the bots may start work now, and why (--refresh, --json)"),
                       ("overnight", "let the bots run outside working hours: on [--project NAME] [--until TIME] | off | status"),
                       ("hours", "put the working-hours gate on this machine's automations: dry run, --apply, --restore"),
                       ("guard", "stop what ended agent sessions left running: look only, --apply, install | uninstall | status")):
        sp = sub.add_parser(name, help=text)
        sp.add_argument("args", nargs=argparse.REMAINDER)
    x = sub.add_parser("uninstall", help="remove the Stop hook and the afp command")
    x.add_argument("--purge", action="store_true", help="also delete the saved settings")
    if len(sys.argv) > 2 and sys.argv[1] in SCRIPTS and sys.argv[2] not in ("-h", "--help"):
        # These pass everything on to their script. argparse refuses a first argument that starts with a
        # dash there (`afp hours --apply`), so they are taken before it.
        a = argparse.Namespace(cmd=sys.argv[1], args=sys.argv[2:])
    else:
        a = ap.parse_args()
    if a.cmd == "project" and a.action == "setup":
        a.path, a.name = a.name, a.pname
    if a.cmd == "project" and a.action in ("add", "remove") and not a.name:
        ap.error("project add/remove needs a NAME")
    if a.cmd == "config" and a.action in ("get", "set") and not a.key:
        ap.error("config get/set needs a KEY")
    fn = {"install": cmd_install, "status": cmd_status, "update": cmd_update, "project": cmd_project,
          "config": cmd_config, "uninstall": cmd_uninstall, "connectors": cmd_connectors, "workflow": cmd_workflow,
          "pace": cmd_script, "overnight": cmd_script, "hours": cmd_script, "guard": cmd_script}[a.cmd]
    try:
        sys.exit(fn(a))
    except BrokenPipeError:
        # The reader closed early (afp status | head): stop quietly.
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
        sys.exit(0)
    except KeyboardInterrupt:
        say("\nstopped; nothing after the last 'ok' line was changed")
        sys.exit(130)


if __name__ == "__main__":
    main()
