"""Shared helpers for the agentic-flow scripts: this machine's settings, secrets and runner.

Standard library only, so every script runs on a fresh machine (Python 3.9 or later).

The machine's settings live outside the repository, in one JSON file written by `install`:
    macOS and Linux:  ~/.config/agentic-flow/config.json   (or $XDG_CONFIG_HOME/agentic-flow/)
    Windows:          %APPDATA%\\agentic-flow\\config.json
    Any system:       $AGENTIC_FLOW_CONFIG overrides the path.
A script that finds no file uses DEFAULTS, which are the team's standard tools and values.
"""
import copy, json, os, pathlib, platform, shutil, subprocess, sys

REPO = pathlib.Path(__file__).resolve().parent.parent
SYSTEM = platform.system()          # 'Darwin', 'Linux' or 'Windows'
HOME = pathlib.Path.home()

# The team's standard set-up. `install` offers each of these as the default answer.
DEFAULTS = {
    "version": 1,
    "timezone": "America/Chicago",
    "business_hours": {"days": [1, 2, 3, 4, 5], "start": 8, "end": 18},
    "tools": {
        "agent_runner": "orca",
        "work_tracker": "clickup",
        "code_host": "github",
        "document_store": "notion",
        "error_monitor": "sentry",
        "uptime": "betterstack",
        "api_reference": "postman",
        "preview_host": "cloudflare",
        "builder_model": "claude",
        "reviewer_model": "codex",
        "dev_tooling": "agentic-flow",
    },
    "runner": {"data_dir": "~/.orca", "cli": None},
    "tracker": {"workspace_id": None, "token_secret": "clickup-morphe-token"},   # the installer asks for the workspace
    # Projects the config check treats differently (scripts/check-config.py), by name prefix, lower case.
    "check": {"gate_without_space": [], "not_on_process": []},
    "code_host": {"host": "github.com"},
    # The workflow is workflow/ in this clone. "path" is only for a machine that keeps it elsewhere.
    "dev_tooling": {"path": None},
    # BMAD: `afp project setup` runs BMAD's own install, update or upgrade (decision 156). A version here (an exact
    # 7.x.y) pins the package; None means BMAD's latest release. The modules are used only by a run nobody attends.
    "bmad": {"version": None, "modules": ["method"]},
    # The machine guard (scripts/guard.py, decision 152): where the runner keeps worktrees, how long a process
    # left behind by an ended session may live, how long a session must be quiet to be reported as idle, and
    # command patterns it must never stop.
    "guard": {"workspaces": ["~/orca/workspaces"], "leftover_minutes": 30, "idle_minutes": 30, "keep": []},
    "projects": {},                  # "<Project>": {"space_id": "...", "bot": "..."}
    # Decisions are keyed by canonical local checkout path and carry the Orca project identity.
    "project_reconciliation": {"decisions": {}},
    # Report is the safe migration default; an owner may enable enforcement once host-wide
    # integration has been independently verified. Six is a ceiling, not a fixed worker count.
    "host_capacity": {"mode": "report", "max_units": 6, "reserve_fraction": 0.20,
                      "recovery_seconds": 30, "freshness_seconds": 10, "disk_reserve_gib": 10,
                      "mac_io_tps_limit": None, "project_caps": {}, "durable_lifecycle": False},
    "limits": {"reserve_percent": 15, "active_projects": 7,
               "worker_limits": "dynamic",   # dynamic: the pacer sets workers per day and per run; static: the two below
               "daily_workers": 6, "workers_per_run": 2,
               "max_daily_workers": None},   # ceiling on the dynamic daily number
    "stop_hook": True,
    # Model and effort per job (decision 124). The builder's provider is tools.builder_model, the reviewer's
    # tools.reviewer_model; the names here are what that provider's command line takes.
    "models": {"builder": {"model": "opus", "effort": "high"},
               "reviewer": {"model": "sol", "effort": "high"}},
}

# Models and effort levels each provider's command line accepts (decision 124). The names follow the
# newest version by themselves (decision 137): Claude's are its own aliases, which Claude Code resolves;
# Codex's are tiers, which workflow/codex-models.cjs resolves against Codex's model list. A full model
# name saved in the settings pins that version.
MODEL_CHOICES = {
    "claude": {"models": ["opus", "sonnet", "haiku", "fable"], "efforts": ["low", "medium", "high", "xhigh", "max"],
               "default": {"builder": "opus", "reviewer": "opus"}},
    "codex": {"models": ["astra", "sol", "luna"], "efforts": ["minimal", "low", "medium", "high", "xhigh"],
              "default": {"builder": "sol", "reviewer": "sol"}},
    "gemini": {"models": ["gemini-3-pro", "gemini-3-flash"], "efforts": [], "default": {"builder": "gemini-3-pro", "reviewer": "gemini-3-pro"}},
}


def concrete_model(provider, model):
    """The name to hand a tool that passes it straight to the provider: a Codex tier becomes the newest
    version this machine has seen listed; everything else is returned as given."""
    if provider != "codex" or model not in MODEL_CHOICES["codex"]["models"]:
        return model
    try:
        out = subprocess.run(["node", str(REPO / "workflow" / "codex-models.cjs"), model],
                             capture_output=True, text=True, timeout=20).stdout
        return json.loads(out)["resolved"][model]
    except Exception:
        return {"astra": "gpt-6.3-astra", "sol": "gpt-6.2-sol", "luna": "gpt-6-luna"}[model]


def effort_args(provider, effort):
    """Command-line arguments that set the effort for one provider's session."""
    if not effort: return []
    if provider == "claude": return ["--effort", effort]
    if provider == "codex": return ["-c", f'model_reasoning_effort="{effort}"']
    return []

# The tools `install` offers per role, with how to install and sign in to each: setup/catalog.py.
# Which adapter file covers which tool today.
ADAPTERS = {
    ("agent_runner", "orca"): "adapters/agent-runner-orca.md",
    ("work_tracker", "clickup"): "adapters/work-tracker-clickup.md",
    ("code_host", "github"): "adapters/code-host-github.md",
    ("code_host", "github-enterprise"): "adapters/code-host-github.md",
    ("dev_tooling", "agentic-flow"): "adapters/dev-tooling-agentic-flow.md",
    ("document_store", "notion"): "adapters/other-tools.md",
    ("error_monitor", "sentry"): "adapters/other-tools.md",
    ("uptime", "betterstack"): "adapters/other-tools.md",
    ("api_reference", "postman"): "adapters/other-tools.md",
    ("preview_host", "cloudflare"): "adapters/other-tools.md",
    ("builder_model", "claude"): "adapters/other-tools.md",
    ("builder_model", "codex"): "adapters/other-tools.md",
    ("reviewer_model", "codex"): "adapters/other-tools.md",
    ("reviewer_model", "claude"): "adapters/other-tools.md",
}


def config_path():
    if os.environ.get("AGENTIC_FLOW_CONFIG"):
        return pathlib.Path(os.path.expanduser(os.environ["AGENTIC_FLOW_CONFIG"]))
    if SYSTEM == "Windows":
        return pathlib.Path(os.environ.get("APPDATA", HOME / "AppData" / "Roaming")) / "agentic-flow" / "config.json"
    base = os.environ.get("XDG_CONFIG_HOME") or str(HOME / ".config")
    return pathlib.Path(base) / "agentic-flow" / "config.json"


def merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _unique_settings_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate configuration object key")
    return result


def load(*, strict=False, require_present=False):
    """Load settings with defaults; require_present also rejects a missing file."""
    p = config_path()
    try:
        saved = json.loads(p.read_text(encoding="utf-8"),
                           object_pairs_hook=_unique_settings_object if strict else None)
    except FileNotFoundError:
        if require_present or (strict and p.is_symlink()):
            raise
        saved = {}
    except Exception as e:
        if strict:
            raise
        print(f"warning: {p} is not valid JSON ({e}); using defaults", file=sys.stderr)
        saved = {}
    if strict:
        if not isinstance(saved, dict):
            raise ValueError("registry settings must be an object")
        projects = saved.get("projects", {})
        if not isinstance(projects, dict) or not all(isinstance(value, dict) for value in projects.values()):
            raise ValueError("registry projects must be objects")
    return renamed(merge(DEFAULTS, saved))


# Tool ids that were renamed: a machine that saved the earlier id keeps working, and the new id is
# what gets saved the next time its settings are written.
RENAMED_TOOLS = {("dev_tooling", "executable-workflow"): "agentic-flow"}


def renamed(cfg):
    tools = cfg.get("tools") or {}
    for (role, old), new in RENAMED_TOOLS.items():
        if tools.get(role) == old:
            tools[role] = new
    return cfg


def saved():
    """Only what this machine has saved, without defaults (None when nothing is saved yet)."""
    try:
        return json.loads(config_path().read_text(encoding="utf-8"))
    except Exception:
        return None


def diff(cfg, base=None, top=True):
    """Only what differs from the defaults, so later changes to the team defaults still reach this machine."""
    base = DEFAULTS if base is None else base
    out = {}
    for k, v in cfg.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            d = diff(v, base[k], top=False)
            if d or k == "projects":
                out[k] = d if k != "projects" else v
        elif base.get(k, object()) != v:
            out[k] = v
    if top:   # the settings file's own version; a nested key named version (bmad.version) is a setting like any other
        out.pop("version", None)
        out["version"] = cfg.get("version", DEFAULTS["version"])
    return out


def save(cfg, full=False):
    """Save the settings. By default only what differs from DEFAULTS is written."""
    cfg = cfg if full else diff(cfg)
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    if SYSTEM != "Windows":
        os.chmod(p, 0o600)
    return p


def expand(path):
    return pathlib.Path(os.path.expanduser(str(path)))


# ---------- agent runner ----------

def runner_dir(cfg=None):
    """The agent runner's data folder (Orca: the profile the bots run on)."""
    cfg = cfg or load()
    if os.environ.get("ORCA_USER_DATA_PATH"):
        return expand(os.environ["ORCA_USER_DATA_PATH"])
    return expand(cfg["runner"]["data_dir"])


def runner_cli(cfg=None):
    """The Orca command: `orca` on macOS and Windows, `orca-ide` on Linux. None when not installed."""
    cfg = cfg or load()
    names = [cfg["runner"]["cli"]] if cfg["runner"].get("cli") else ["orca", "orca-ide"]
    for n in names:
        if n and shutil.which(n):
            return n
    return None


def runner_env(cfg=None):
    return dict(os.environ, ORCA_USER_DATA_PATH=str(runner_dir(cfg)))


def orca(*args, timeout=60, cfg=None):
    """Run the Orca CLI against the bots' profile. Returns (exit code, stdout+stderr)."""
    cli = runner_cli(cfg)
    if not cli:
        return 127, "the Orca CLI is not installed or not on PATH"
    try:
        r = subprocess.run([cli, *args], capture_output=True, text=True, env=runner_env(cfg), timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, f"{cli} {' '.join(args[:3])} timed out"


# ---------- secrets ----------
# macOS: the login Keychain (generic password, service = the secret's name).
# Linux: the Secret Service through `secret-tool` when present, otherwise a file only you can read.
# Windows: a file only you can read, under %APPDATA%\agentic-flow\secrets\.
# Nothing ever prints a secret.

def _secret_file(name):
    return config_path().parent / "secrets" / name


def secret_get(name):
    if SYSTEM == "Darwin":
        r = subprocess.run(["security", "find-generic-password", "-s", name, "-w"], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    elif SYSTEM == "Linux" and shutil.which("secret-tool"):
        r = subprocess.run(["secret-tool", "lookup", "service", name], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    f = _secret_file(name)
    try:
        return f.read_text(encoding="utf-8").strip() or None
    except Exception:
        return None


def secret_set(name, value):
    """Store a secret; returns where it went (never the value)."""
    if SYSTEM == "Darwin":
        user = os.environ.get("USER", "agentic-flow")
        r = subprocess.run(["security", "add-generic-password", "-U", "-s", name, "-a", user, "-w", value],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return f"macOS Keychain (service {name})"
    elif SYSTEM == "Linux" and shutil.which("secret-tool"):
        r = subprocess.run(["secret-tool", "store", f"--label={name}", "service", name],
                           input=value, capture_output=True, text=True)
        if r.returncode == 0:
            return f"Secret Service (service {name})"
    f = _secret_file(name)
    f.parent.mkdir(parents=True, exist_ok=True)
    if SYSTEM != "Windows":
        os.chmod(f.parent, 0o700)
    f.write_text(value, encoding="utf-8")
    if SYSTEM != "Windows":
        os.chmod(f, 0o600)
    return f"{f} (readable only by you)"


# ---------- time ----------

def zone(cfg=None, name=None):
    from zoneinfo import ZoneInfo
    cfg = cfg or load()
    try:
        return ZoneInfo(name or cfg["timezone"])
    except Exception:
        return ZoneInfo("UTC")


def business_hours(cfg=None, project=None):
    """Days (1 = Monday), first and last-plus-one hour, and time zone; the runner-folder
    business-hours.json (older setting) still overrides, overall or per project."""
    cfg = cfg or load()
    h = dict(cfg["business_hours"], tz=cfg["timezone"])
    try:
        old = json.loads((runner_dir(cfg) / "business-hours.json").read_text())
        h.update({k: v for k, v in old.items() if k in h})
        h.update((old.get("projects") or {}).get(project or "", {}))
    except Exception:
        pass
    h.update((cfg.get("projects", {}).get(project or "", {}) or {}).get("business_hours", {}))
    return h


def project_space(project, cfg=None):
    """(workspace id, space id) of a project in the work tracker, or (None, None)."""
    cfg = cfg or load()
    for name, p in (cfg.get("projects") or {}).items():
        if name.lower() == (project or "").lower() or project.lower().startswith(name.lower()):
            return cfg["tracker"].get("workspace_id"), p.get("space_id")
    return None, None
