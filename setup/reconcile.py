"""Read-only discovery and attended opt-in for project reconciliation.

This module cannot launch workers, upload repositories, change Orca, or convert projects by
itself. The setup CLI supplies the existing project setup entry point after a person's choice.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess


def orca_setups(cfg, call):
    """Inventory only the runner host on which the installer is actually executing."""
    if cfg.get("tools", {}).get("agent_runner") != "orca":
        return [], "Orca is not the configured runner; only recorded repositories can be inspected."
    try:
        rc, output = call("project", "setups", "--environment", "local", "--json", timeout=10, cfg=cfg)
        payload = json.loads(output)
        rows = payload.get("result", {}).get("setups")
        if rc != 0 or payload.get("ok") is not True or not isinstance(rows, list):
            raise ValueError("incomplete receipt")
        if not all(isinstance(row, dict) for row in rows):
            raise ValueError("invalid rows")
        return rows, None
    except (OSError, ValueError, TypeError, AttributeError):
        return [], "Orca inventory unavailable; recorded repositories only (coverage incomplete)."


def _path(value):
    try:
        if isinstance(value, str) and pathlib.Path(value).expanduser().is_absolute():
            return str(pathlib.Path(value).expanduser().resolve())
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def _run(command):
    """No shell, no network Git calls, no credential or raw process output printed."""
    try:
        raw = subprocess.run(command, capture_output=True, timeout=8,
                             env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
        # No universal-newline translation: CR/whitespace can change Git's actual URL.
        return subprocess.CompletedProcess(command, raw.returncode, raw.stdout.decode("utf-8"),
                                           raw.stderr.decode("utf-8", errors="replace"))
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return subprocess.CompletedProcess(command, 1, "", "")


def _repo_slug(url):
    # Only the canonical github.com SSH/HTTPS forms. No tokens, alternate hosts, or local
    # bundle fallback. Never persist the remote URL (it can contain credentials).
    match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                         r"([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?", url)
    if match and all(piece not in (".", "..") for piece in match.groups()):
        return "/".join(match.groups()).lower()
    return None


def unique_cloud_origin(path, run):
    """A cloud consent identity must match the sole raw, effective fetch and effective push URL."""
    git = ["git", "-C", str(path)]
    raw = run(git + ["config", "--null", "--get-all", "remote.origin.url"])
    # NUL delimiters count even empty values and do not conflate multiline values.
    if raw.returncode or not raw.stdout.endswith("\0") or raw.stdout.count("\0") != 1:
        return None
    url = raw.stdout[:-1]
    if "\n" in url or "\r" in url:
        return None
    slug = _repo_slug(url)
    if not slug:
        return None
    for flags in (["--all"], ["--push", "--all"]):
        effective = run(git + ["remote", "get-url", *flags, "origin"])
        # Remove exactly the command's final LF, not any URL whitespace or CR.
        if (effective.returncode or not effective.stdout.endswith("\n")
                or effective.stdout.count("\n") != 1 or _repo_slug(effective.stdout[:-1]) != slug):
            return None
    return slug


def registration_matches(cfg, guard):
    """Compare the audited path's complete registration set and the selected record snapshot."""
    projects = cfg.get("projects", {})
    path, name = guard["path"], guard["name"]
    if _path(path) != path or not isinstance(projects, dict):
        return False
    if not all(isinstance(project, dict) for project in projects.values()):
        return False
    names = {n for n, project in projects.items() if _path(project.get("repo")) == path}
    selected = guard["record"]
    return names == guard["names"] and ((name not in projects) if selected is None else projects.get(name) == selected)


def inspect_repository(path, run=_run):
    """Inspect a registered local primary checkout, without reading its project data or secrets."""
    root = pathlib.Path(path)
    result = {"marker": "unknown", "convertible": False, "reason": "not a verified local Git root",
              "cloud_repository": None}
    if not root.is_dir():
        return result
    command = ["git", "-C", str(root), "rev-parse"]
    r = run(command + ["--show-toplevel", "--absolute-git-dir", "--git-common-dir"])
    lines = r.stdout.strip().splitlines()
    if r.returncode or len(lines) != 3 or _path(lines[0]) != str(root):
        return result
    try:
        # Treat linked worktrees as report-only. Their conversion would change one lane, not the
        # project's primary checkout. A git common dir may be relative to the checkout.
        if (root / lines[1]).resolve() != (root / lines[2]).resolve():
            result["reason"] = "linked worktree; audit the primary checkout instead"
            return result
    except (OSError, RuntimeError, ValueError):
        return result
    result["marker"] = "missing"
    for filename in (".agentic-flow.json", ".executable-workflow.json"):
        marker = root / filename
        if marker.is_symlink():
            return {**result, "marker": "unknown", "reason": "symlinked enrollment marker; inspect manually"}
        if marker.exists():
            try:
                if not marker.is_file() or marker.stat().st_size > 65536:
                    raise ValueError("invalid marker")
                data = json.loads(marker.read_text(encoding="utf-8"))
                if not isinstance(data, dict) or data.get("version") != 1 or not _path(data.get("shared_root")):
                    raise ValueError("not an enrollment marker")
                if not (pathlib.Path(_path(data["shared_root"])) / "manage.py").is_file():
                    return {**result, "marker": "unknown", "reason": "enrollment marker names unavailable workflow; inspect manually"}
                result["marker"] = "valid"
            except (OSError, ValueError, UnicodeError):
                return {**result, "marker": "unknown", "reason": "invalid enrollment marker; inspect manually"}
    result["convertible"] = True
    result["reason"] = "verified primary checkout"
    result["cloud_repository"] = unique_cloud_origin(root, run)
    return result


def clean_primary_checkout(path):
    """Recheck at the moment of conversion; don't modify a dirty lane."""
    path = _path(path)
    if not path or not inspect_repository(path)["convertible"]:
        return False
    status = _run(["git", "-C", path, "status", "--porcelain", "--untracked-files=normal"])
    return status.returncode == 0 and not status.stdout.strip()


def audit(cfg, setups, inspect=inspect_repository):
    """Merge local ready Orca Git roots with explicit AFP registrations, dedup by canonical path."""
    projects = cfg.get("projects", {})
    decisions = cfg.get("project_reconciliation", {}).get("decisions", {})
    registered = {}
    unknown = []
    for name, project in projects.items():
        path = _path(project.get("repo"))
        if path:
            registered.setdefault(path, []).append(name)
        else:
            unknown.append({"name": name, "host": "local-registration", "state": "unknown",
                            "reason": "AFP registration has no verified repository path; bind it explicitly"})
    candidates = {}
    unresolved_local = set()
    for row in setups:
        name = row.get("displayName") or row.get("projectId") or "Unnamed Orca setup"
        host = row.get("hostId")
        pid = row.get("projectId")
        path = _path(row.get("path")) if host == "local" else None
        if (host != "local" or row.get("setupState") != "ready" or row.get("kind") != "git"
                or not row.get("repoId") or not pid or not path):
            if path:
                unresolved_local.add(path)
            unknown.append({"name": name, "host": host or "unknown", "project_id": pid,
                            "state": "unknown", "reason": "nonlocal, unready or non-Git Orca setup; no conversion"})
            continue
        if path in candidates and candidates[path]["project_id"] != pid:
            candidates[path]["collision"] = True
            continue
        candidates.setdefault(path, {"name": name, "project_id": pid, "path": path, "host": "local"})
    for path, names in registered.items():
        candidates.setdefault(path, {"name": names[0], "project_id": None, "path": path, "host": "local"})

    result = []
    for path, item in sorted(candidates.items()):
        names = registered.get(path, [])
        item["registered_name"] = names[0] if len(names) == 1 else None
        if path in unresolved_local or item.get("collision") or len(names) > 1:
            result.append({**item, "state": "unknown", "reason": "unresolved or ambiguous project identity; reconcile manually"})
            continue
        inspection = inspect(path)
        item.update(inspection)
        if not inspection["convertible"]:
            result.append({**item, "state": "unknown"})
            continue
        if inspection["marker"] == "valid" and len(names) == 1:
            result.append({**item, "state": "enrolled"})
            continue
        if not names and item["name"] in projects:
            item["name_collision"] = item["name"]
        prior = decisions.get(path, {})
        if (item["project_id"] and prior.get("project_id") == item["project_id"]
                and prior.get("decision") in ("defer", "exclude")):
            item["prior_decision"] = prior["decision"]
        item["state"] = "excluded" if item.get("prior_decision") == "exclude" else "unenrolled"
        item["reason"] = ("repository marker missing" if inspection["marker"] != "valid"
                          else "valid marker, AFP repository registration missing")
        result.append(item)
    return result + unknown


def cloud_capability(run=_run, which=shutil.which, environ=None):
    """This is authentication evidence only; no GitHub authorization or cloud execution is tested."""
    environ = os.environ if environ is None else environ
    # Don't use an API/third-party provider as proof of subscription entitlements.
    override_names = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                      "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY")
    if any(environ.get(k) for k in override_names):
        return {"ready": False, "reason": "provider/API override present; cloud subscription auth unverified"}
    cli = which("claude")
    if not cli:
        return {"ready": False, "reason": "Claude CLI not found"}
    help_result = run([cli, "--help"])
    if help_result.returncode or not re.search(r"(?m)^\s+--cloud(?:\s|\[|=)", help_result.stdout):
        return {"ready": False, "reason": "installed Claude CLI does not advertise cloud sessions"}
    status = run([cli, "auth", "status", "--json"])
    try:
        auth = json.loads(status.stdout)
        if (status.returncode or auth.get("loggedIn") is not True or auth.get("authMethod") != "claude.ai"
                or auth.get("apiProvider") != "firstParty" or
                auth.get("subscriptionType") not in {"pro", "max", "ultra", "team", "enterprise"}):
            raise ValueError("unverified")
    except (ValueError, TypeError, AttributeError):
        return {"ready": False, "reason": "first-party subscription sign-in unverified in this CLI context"}
    return {"ready": True, "reason": "CLI supports cloud and first-party subscription sign-in; "
                                      "organization policy and repository access still require verification"}


def reconcile(cfg, items, *, interactive, choose, convert, persist, cloud_check, say,
              inspect=inspect_repository, reload_config=None):
    """Audit all candidates; only a person's concrete choice can result in mutation."""
    capability = None

    def refresh():
        if reload_config is not None:
            try:
                updated = reload_config()
            except (OSError, ValueError, TypeError, AttributeError):
                say("  Decision deferred: current registry cannot be read; rerun the audit.")
                return False
            cfg.clear()
            cfg.update(updated)
        return True

    for item in items:
        state = item["state"]
        # Only print audit fields; never print raw runner responses, process output or auth details.
        where = item.get("path") or item.get("host", "unknown")
        say(f"  {item['name']} ({where}): {state} — {item.get('reason', '')}")
        if not interactive or state in ("unknown", "excluded"):
            continue
        name = item.get("registered_name")
        if state == "unenrolled":
            options = ["convert", "defer", "exclude"] if item.get("project_id") else ["convert", "defer"]
            decision = choose(f"{item['name']}: choose a repository action "
                              "(Exclude requires a verified Orca identity).", options, "defer")
            if decision not in options:
                continue
            if decision in ("defer", "exclude"):
                if not refresh():
                    continue
                decisions = cfg.setdefault("project_reconciliation", {}).setdefault("decisions", {})
                decisions[item["path"]] = {"decision": decision, "project_id": item["project_id"]}
                persist(cfg)
                continue
            if decision != "convert":
                continue
            name = convert(item)
            if not isinstance(name, str) or name not in cfg["projects"]:
                say("  Conversion incomplete; no enrollment decision was recorded. Review the setup receipt.")
                continue
            # The setup callback verifies the actual marker and AFP record, and preserves existing
            # preferences. Do not record success if the path was reassigned.
            if _path(cfg["projects"][name].get("repo")) != item["path"]:
                say("  Conversion identity did not match; cloud pilot was not offered.")
                continue
            cfg.setdefault("project_reconciliation", {}).setdefault("decisions", {}).pop(item["path"], None)
            persist(cfg)
            say("  Repository setup recorded; bot-side SETUP.md/CONVERT.md, independent review and activation are separate.")

        repo = item.get("cloud_repository")
        if not repo or name not in cfg["projects"]:
            say("  Cloud pilot not offered: a canonical GitHub origin and AFP enrollment are required.")
            continue
        current = inspect(item["path"])
        if (not current.get("convertible") or current.get("marker") != "valid"
                or current.get("cloud_repository") != repo):
            say("  Cloud pilot deferred: enrollment or repository identity changed; rerun the audit.")
            continue
        entry = cfg["projects"][name]
        existing = entry.get("cloud_pilot") or {}
        if (existing.get("state") in ("requested", "approved") and existing.get("owner_opt_in") is True
                and existing.get("repository") == repo and existing.get("path") == item["path"]):
            say(f"  Cloud pilot already {existing['state']}; execution remains unverified.")
            continue
        if capability is None:
            capability = cloud_check()
        say(f"  Claude cloud capability: {capability['reason']}")
        if choose(f"{item['name']}: record an optional Claude Cloud worker pilot for {repo}? "
                  "No job launches or repository uploads during setup.",
                  ["pilot", "defer"], "defer") != "pilot":
            continue
        if choose(f"Confirm this repository is authorized for an Anthropic cloud pilot "
                  f"using only a pushed GitHub branch of {repo}; no local bundle upload, "
                  "secrets, production data, or automatic deployment.",
                  ["confirm", "defer"], "defer") != "confirm":
            continue
        if not refresh():
            continue
        current = inspect(item["path"])
        registrations = [n for n, p in cfg.get("projects", {}).items() if _path(p.get("repo")) == item["path"]]
        if (not current.get("convertible") or current.get("marker") != "valid"
                or current.get("cloud_repository") != repo or registrations != [name]):
            say("  Cloud pilot deferred: repository identity changed during consent; rerun and confirm again.")
            continue
        entry = cfg["projects"][name]
        entry["cloud_pilot"] = {"backend": "claude-code-cloud", "state": "approved" if capability["ready"] else "requested",
                                "path": item["path"], "repository": repo,
                                "scope": "github-branch-only", "owner_opt_in": True, "execution_enabled": False}
        persist(cfg)
        say("  Cloud pilot preference recorded, not active; verify organization/repo access and a separately "
            "approved test before any dispatch.")
