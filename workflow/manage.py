#!/usr/bin/env python3
"""Idempotent, local-only Executable workflow provisioning, with file backups."""
import contextlib
import sys
# test-tier runs from git hooks under whatever python3 is first on PATH, so it is dispatched
# before the imports below, which need Python 3.11 and third-party packages.
if sys.argv[1:2]==['test-tier']:
    import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
    import test_tiers;sys.exit(test_tiers.main(sys.argv[2:]))
if sys.argv[1:2] in (['skills'],['bmad-generation']):
    # `skills check` writes nothing anywhere, so no bytecode either: the packages imported below may live
    # inside the very project it is asked to check (a virtual environment there).
    sys.dont_write_bytecode=True
import argparse
import datetime
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import shlex
import subprocess
import sys
import tempfile
import tomllib
import tomlkit
import yaml

# agentic-flow names for the environment settings (decision 131): a new name is copied to the old
# one the code reads when the old one is unset. Kept in step with names.cjs.
def _adopt_names(env=os.environ):
    pairs = [('AGENTIC_FLOW_HOME', 'EXECUTABLE_WORKFLOW_HOME'), ('AGENTIC_FLOW_STATE_DIR', 'EXECUTABLE_STATE_DIR'),
             ('AGENTIC_FLOW_CODE_ROOT', 'EXECUTABLE_CODE_ROOT'), ('AGENTIC_FLOW_CODEX_BIN', 'EXECUTABLE_CODEX_BIN'), ('AGENTIC_FLOW_GROK_BIN', 'EXECUTABLE_GROK_BIN'),
             ('AGENTIC_FLOW_CLAUDE_BIN', 'EXECUTABLE_CLAUDE_BIN'), ('AGENTIC_FLOW_REVIEW_SESSION', 'EXECUTABLE_' + 'QA_SESSION'),
             ('AGENTIC_FLOW_TERMINAL_ACTIVE', 'EXECUTABLE_TERMINAL_ACTIVE'),
             ('AGENTIC_FLOW_POLICY_POINTER', 'EXECUTABLE_POLICY_POINTER')]
    pairs += [('AGENTIC_FLOW_%s_%s' % (p, t), 'EXECUTABLE_%s_%s' % (p, t)) for p in ('CODEX', 'CLAUDE') for t in ('SIMPLE', 'STANDARD', 'HARD')]
    for name, old in pairs:
        if env.get(name) and not env.get(old):
            env[old] = env[name]
_adopt_names()

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
# Where checkouts live; projects.json lists paths relative to it. Default ~/code.
CODE_ROOT = Path(os.environ['EXECUTABLE_CODE_ROOT']).expanduser() if os.environ.get('EXECUTABLE_CODE_ROOT') else HOME / 'code'

def estate_path(value):
    path = Path(os.path.expandvars(value)).expanduser()
    return path if path.is_absolute() else CODE_ROOT / path

def shared(name, target):
    # Files inside this repo point at shared files relatively, so the repo works from any folder;
    # files elsewhere (global or project instructions) get this machine's absolute path.
    # Both the check and the relative path use the real folder, so a target reached through
    # the install link still points inside the repo.
    parent = Path(target).expanduser().parent.resolve()
    if parent.is_relative_to(ROOT):
        return Path(os.path.relpath(ROOT / name, parent)).as_posix()
    return str(ROOT / name)

def point_install_link(link, writer):
    # The install link is the installer's own: keep it pointed at this checkout, also after a move
    # or when its old target is gone. A real folder in its place is left alone.
    link = Path(link)
    if link.is_symlink() and link.resolve() != ROOT:
        fresh = link.with_name(link.name + '.new')
        fresh.symlink_to(ROOT, target_is_directory=True)
        writer.changes.append({'path':str(link),'existed':True,'symlink':os.readlink(link),'link':str(ROOT)})
        os.replace(fresh, link)  # atomic swap of the link itself; the old target is untouched
        return
    writer.link(link, ROOT)

def install_link():
    # The stable path that hooks, skills and commands go through; a link to wherever this checkout is.
    return HOME/'.local/share/agentic-flow'

def old_install_link():
    # The same link under the earlier name. Repositories set up before the rename name it in their
    # hooks and skill links, so it is kept pointing at this checkout too.
    return HOME/'.local/share/executable-workflow'

def state_home():
    # Same rule as paths.cjs: the new folder once it exists, else the earlier name.
    fresh=HOME/'.local/state/agentic-flow'
    return fresh if fresh.is_dir() and not fresh.is_symlink() else HOME/'.local/state/executable-workflow'

START = '<!-- executable-workflow:start -->'
END = '<!-- executable-workflow:end -->'

def toml_value(value):
    if isinstance(value, bool): return 'true' if value else 'false'
    return json.dumps(value, ensure_ascii=False)

def set_toml(text, section, key, value):
    """Syntax-aware edits preserve comments, multiline values, and unrelated keys."""
    doc = tomlkit.parse(text)
    table = doc
    for part in section.split('.') if section else []:
        if part not in table: table[part] = tomlkit.table()
        table = table[part]
    table[key] = value
    return tomlkit.dumps(doc)

class Writer:
    def __init__(self):
        stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        self.backup = ROOT / 'backups' / stamp
        self.changes = []
        self.record = None
    def reserve(self):
        # For a command whose changes could not be rebuilt afterwards: the record is opened before the first
        # change, in a folder made for this run alone, and rewritten after every change. Nothing existing is
        # reused or followed: a folder or link of this run's name, or a manifest already there, is an error.
        (ROOT/'backups').mkdir(exist_ok=True)
        os.mkdir(self.backup)
        try:
            self.record = os.open(self.backup/'manifest.json', os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os, 'O_NOFOLLOW', 0), 0o644)
            self.save()
        except OSError:   # no record, so no run: leave nothing of this attempt behind
            if self.record is not None: os.close(self.record); self.record = None
            with contextlib.suppress(OSError): os.unlink(self.backup/'manifest.json')
            with contextlib.suppress(OSError): os.rmdir(self.backup)
            raise
    def save(self):
        if self.record is None: return
        data = (json.dumps(self.changes, indent=2)+'\n').encode()
        os.lseek(self.record, 0, os.SEEK_SET)
        while data: data = data[os.write(self.record, data):]
        os.ftruncate(self.record, os.lseek(self.record, 0, os.SEEK_CUR)); os.fsync(self.record)
    def write(self, path, content):
        path = Path(path)
        data = content.encode() if isinstance(content, str) else content
        if path.is_file() and not path.is_symlink() and path.read_bytes() == data: return
        entry = {'path': str(path), 'existed': path.exists() or path.is_symlink()}
        if entry['existed']:
            if path.is_symlink():
                entry['symlink'] = os.readlink(path)
            elif path.is_file():
                dest = self.backup / path.as_posix().lstrip('/')
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dest)
                entry['backup'] = str(dest)
            else: raise ValueError(f'Refusing to replace directory: {path}')
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink(): path.unlink()
        path.write_bytes(data)
        entry['sha256'] = hashlib.sha256(data).hexdigest()
        self.changes.append(entry)
    def link(self, path, target):
        path, target = Path(path), Path(target)
        if path.is_symlink() and path.resolve() == target.resolve(): return
        if path.exists() or path.is_symlink(): return  # project-owned skill wins locally
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(target, target_is_directory=target.is_dir())
        self.changes.append({'path':str(path),'existed':False,'link':str(target)})
    def link_text(self, path, text):
        # A link with exactly this text (relative texts stay relative). An occupied path is left alone.
        path = Path(path)
        if os.path.lexists(path): return
        path.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(text, path, target_is_directory=True)
        self.changes.append({'path':str(path),'existed':False,'link':text})
    def note(self, entry):
        # A change made by the caller, recorded as it stands.
        self.changes.append(entry); self.save()
    def set_aside(self, path):
        # Moves whatever is at path, whole and without following it, into this run's record folder.
        path = Path(path); kept = self.backup/'set-aside'
        kept.mkdir(exist_ok=True)
        os.rename(path, kept/path.name)
        self.note({'path':str(path),'existed':True,'moved':str(kept/path.name)})
    def create_link(self, path, text):
        # A new link with exactly this text. Unlike link_text it fails when anything is already there.
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(text, path, target_is_directory=True)
        self.changes.append({'path':str(path),'existed':False,'link':text}); self.save()
    def remove_link(self, path):
        path = Path(path); was = os.readlink(path)   # raises unless it is still a link
        os.unlink(path)
        entry = {'path':str(path),'existed':True,'symlink':was,'removed':True}
        self.changes.append(entry); self.save()
        return entry
    def replace_link(self, path, text):
        # Remove, then create: no sibling file that a crash could leave behind. If the second half fails
        # the record stays what happened, a removal, and running the command again creates the link.
        entry = self.remove_link(path)
        os.symlink(text, path, target_is_directory=True)
        del entry['removed']; entry['link'] = text; self.save()
    def finish(self):
        if self.record is not None:   # reserved: the manifest is already there; bring it up to date and close it
            try: self.save()
            finally:
                os.close(self.record); self.record = None
                if not self.changes:   # a run that changed nothing leaves no record
                    with contextlib.suppress(OSError): os.unlink(self.backup/'manifest.json')
                    with contextlib.suppress(OSError): os.rmdir(self.backup/'set-aside')   # made, and nothing could be moved in
                    with contextlib.suppress(OSError): os.rmdir(self.backup)
            return {'changes':len(self.changes), 'backup':str(self.backup) if self.changes else None}
        if self.changes:
            self.backup.mkdir(parents=True, exist_ok=True)
            (self.backup/'manifest.json').write_text(json.dumps(self.changes,indent=2)+'\n')
        return {'changes':len(self.changes), 'backup':str(self.backup) if self.changes else None}

def read(path): return Path(path).read_text() if Path(path).is_file() else ''

def legacy_configs(project):
    configs={}
    for path in sorted((project/'_bmad').glob('*/config.yaml')):
        value=yaml.safe_load(path.read_text()) or {}
        if not isinstance(value,dict):raise ValueError(f'Expected a YAML mapping: {path}')
        configs[path.parent.name]=value
    return configs

def migrate_legacy(project, configs, writer):
    """Preserve legacy effective values in the supported team override layer.

    Called once before adoption of a legacy YAML-only installation. YAML and
    story data are left untouched. Existing explicit TOML customizations win.
    """
    if not configs:return
    path=project/'_bmad/custom/config.toml'
    doc=tomlkit.parse(read(path))
    if 'core' not in doc:doc['core']=tomlkit.table()
    core=dict(configs.get('core',{}))
    shared={'project_name','user_name','communication_language','document_output_language','output_folder'}
    for module,values in configs.items():
        for key,value in values.items():
            if key in shared and key not in core:core[key]=value
    for key,value in core.items():
        if key not in doc['core']:doc['core'][key]=value
    if 'modules' not in doc:doc['modules']=tomlkit.table()
    for module,values in configs.items():
        if module=='core':continue
        if module not in doc['modules']:doc['modules'][module]=tomlkit.table()
        for key,value in values.items():
            if key not in doc['modules'][module]:doc['modules'][module][key]=value
    result=tomlkit.dumps(doc)
    tomllib.loads(result)
    writer.write(path,result)

def instructions(path, writer):
    text = read(path)
    text = re.sub(r'<!-- bmad-align:agent-routing:start -->.*?<!-- bmad-align:agent-routing:end -->', '', text, flags=re.S)
    block = f'''{START}
## Executable workflow adoption — 2026-09-11

Read `{shared('POLICY.md', path)}` for the shared development defaults.
This owner-approved adoption supersedes older workflow routing in this file: either
Claude or Codex implements; a fresh Codex/Astra session performs independent QA, with
fresh Claude fallback only on provider unavailability; the work tracker is the status
authority (revised 2026-12-17), and local sprint artifacts hold the plan and the evidence.
Preserve existing in-flight status data, project-specific schemas and writers until
a tested migration; a local status file is a generated mirror of the tracker, never a
second authority.
Keep this project's architecture, commands, account IDs, deployment restrictions,
and documentation source of truth. Humans retain merge and acceptance authority.
Read both AGENTS.md and CLAUDE.md when present. For BMAD skills use the ones installed
in this project (`.claude/skills`, `.agents/skills`) and apply this project's
`_bmad/custom` overrides. Only where the project has no BMAD skills at all, use the
workflow's copy at `{shared('skills', path)}`.
Use `agentic-flow qa <output.json> <prompt>` for independent code review.
When EXECUTABLE_QA_SESSION=1, review directly and never recursively launch QA.
{END}'''
    if START in text:
        text = re.sub(re.escape(START)+r'.*?'+re.escape(END),lambda _:block,text,flags=re.S)
    else: text = text.rstrip() + '\n\n' + block + '\n'
    writer.write(path, text.lstrip())

def install_roots_file():
    return state_home()/'install-roots.json'

def install_roots():
    # Every checkout folder globals has installed from. Only hooks and links that point into one of
    # these are the installer's own; anything else belongs to the user and is left alone.
    try: roots=json.loads(install_roots_file().read_text())
    except (OSError,ValueError): roots=[]
    owned={Path(r) for r in roots if isinstance(r,str)}|{ROOT}
    for install in (install_link(),old_install_link()):
        if install.is_symlink(): owned.add(install)  # the installer's own link; a real folder there is not
    return owned

def record_install_root(writer, previous=()):
    # previous: where the install link pointed before this run, so the first move after an upgrade
    # still knows which old hooks and links were the installer's.
    roots=install_roots()|{Path(p) for p in (previous or ())}
    roots-={install_link(),old_install_link()}
    writer.write(install_roots_file(),json.dumps(sorted(str(r) for r in roots),indent=2)+'\n')

def link_target(link):
    # Where a link points, as a normalized absolute path (relative targets and .. resolved lexically).
    return Path(os.path.normpath(os.path.join(Path(link).parent,os.readlink(link))))

def _inside(path, roots):
    path=Path(os.path.normpath(path))
    return any(path==r or r in path.parents for r in (Path(os.path.normpath(x)) for x in roots))

def stale_workflow_hook(command, roots=None):
    # A session hook this installer wrote from a checkout folder it recorded.
    roots=install_roots() if roots is None else roots
    try: words=shlex.split(command)
    except ValueError: return False
    for word in words:
        script=Path(word)
        if script.name=='session_hook.py' and script.is_absolute():
            return script.parent in roots
    return False

def own_link(path, target, writer, roots=None):
    # Repoint a link this installer made earlier (its target is in a recorded checkout folder) to the
    # stable target; anything else, even a link that reaches the same skill another way, stays as the
    # owner left it.
    roots=install_roots() if roots is None else roots
    path,target=Path(path),Path(target)
    if path.is_symlink() and os.readlink(path)!=str(target) and _inside(link_target(path),roots):
        fresh=path.with_name(path.name+'.new')
        fresh.symlink_to(target,target_is_directory=True)
        writer.changes.append({'path':str(path),'existed':True,'symlink':os.readlink(path),'link':str(target)})
        os.replace(fresh,path)  # atomic swap of the link itself
        return
    writer.link(path,target)

# ---- Skills in a project (story 0d1): a read-only check, and what `init` may link ----
SKILL_FOLDERS = ('.claude/skills', '.agents/skills')
SKILL_PARENTS = ('.claude', '.claude/skills', '.agents', '.agents/skills')
OWN_MARKER = '.agents/skills/.own-in-progress'  # written by `skills own` while it copies (story 0d2)
KINDS = ('real', 'paired', 'installer-link', 'in-project-absolute-link', 'obstruction')
REASONS = ('no-bmad-skill', 'installer-link', 'in-project-absolute-link', 'obstruction', 'unpaired', 'differs',
           'nested-outside-link', 'nested-repository', 'marker', 'not-a-repository', 'no-commit', 'uncommitted',
           'ignored', 'changed', 'bmad-not-committed', 'inspection-failed', 'git-failed')

def cache_file(name):
    return name == '.DS_Store' or name.endswith('.pyc')

def cache_path(rel, mode='100644'):
    # A committed path the comparison leaves out: a regular file under a __pycache__ folder, or a regular
    # *.pyc or .DS_Store file. A committed symlink of such a name is compared like any other.
    parts = Path(rel).parts
    if '__pycache__' in parts[:-1]: return True
    return mode != '120000' and bool(parts) and cache_file(parts[-1])

def skill_folder_block(project):
    # The first of the four folders that is a link (dangling included) or is in the way as a non-folder.
    for rel in SKILL_PARENTS:
        path = Path(project)/rel
        if path.is_symlink() or (os.path.lexists(path) and not path.is_dir()): return rel
    return None

def skills_refusal(project):
    # Why a project's skills cannot be judged at all, or None.
    # Everything is asked of the resolved folder, the same one that is then inspected: a path such as
    # parent/alias/.. names one folder to the system and another once its `..` is collapsed as text.
    project = Path(project).expanduser()
    # The path as given must itself name a folder: realpath alone would quietly drop a missing step
    # before a `..` (parent/missing/.. is not parent).
    if not os.path.isdir(project): return f'{project} is not a folder'
    real = Path(os.path.realpath(project))
    if real == Path(os.path.realpath(HOME)): return f'{project} is the home folder'
    for owned in install_roots():
        owned = Path(os.path.realpath(owned))
        if real == owned or owned in real.parents: return f'{project} is inside the workflow at {owned}'
    block = skill_folder_block(real)
    if block: return f'{block} is a symlink or not a folder'
    return None

def _is_real_skill(path):
    path = Path(path); skill = path/'SKILL.md'
    return path.is_dir() and not path.is_symlink() and skill.is_file() and not skill.is_symlink()

def classify_skills(project):
    # Every entry of both skill folders by kind. No git, and nothing is written.
    asked = Path(project).expanduser(); base = Path(os.path.realpath(asked))
    # The path as it was given also names the project in an absolute link, unless collapsing its `..` as
    # text made it another folder's name.
    given = Path(os.path.abspath(asked))
    if Path(os.path.realpath(given)) != base: given = base
    roots = install_roots(); out = {}
    for index, folder in enumerate(SKILL_FOLDERS):
        other = SKILL_FOLDERS[1-index]
        kinds = {kind: [] for kind in KINDS}; occupied = []; errors = []
        here = base/folder
        try: items = sorted(os.scandir(here), key=lambda e: e.name) if here.is_dir() else []
        except OSError as error:
            items = []; errors.append(f'{folder}: {error.strerror or error}')
        for item in items:
            name = item.name; path = Path(item.path)
            try:
                link = item.is_symlink(); folder_entry = not link and item.is_dir(follow_symlinks=False)
                if not link and not folder_entry:
                    # A plain file is no skill, but its name is taken; cache files and the marker are neither.
                    if not cache_file(name) and f'{folder}/{name}' != OWN_MARKER: occupied.append(name)
                    continue
                if name.startswith('.') or (folder_entry and name == '__pycache__'): continue
                if link:
                    text = os.readlink(path); twin = base/other/name
                    if text == f'../../{other}/{name}' and _is_real_skill(twin): kind = 'paired'
                    elif _inside(link_target(path), roots): kind = 'installer-link'
                    elif os.path.isabs(text) and _is_real_skill(twin) and Path(os.path.normpath(text)) in (twin, given/other/name):
                        kind = 'in-project-absolute-link'
                    else: kind = 'obstruction'
                else: kind = 'real' if _is_real_skill(path) else 'obstruction'
            except OSError as error:   # this entry could not be read; the others still count
                errors.append(f'{folder}/{name}: {error.strerror or error}'); continue
            kinds[kind].append(name)
        out[folder] = {'entries': kinds, 'occupied': occupied, 'errors': errors}
    return out

def _kind_of(classified, folder, name):
    return next((kind for kind, names in classified[folder]['entries'].items() if name in names), None)

def project_owns_bmad(project, classified=None):
    classified = classify_skills(project) if classified is None else classified
    marker = Path(project)/OWN_MARKER
    return os.path.lexists(marker) or any(
        name.startswith('bmad-') for folder in SKILL_FOLDERS for name in classified[folder]['entries']['real'])

def _walk_tree(top):
    # Everything under top as (relative path, kind), following no link: 'file' (regular), 'link', or
    # 'special' (a pipe, socket or device, which is never opened). Real __pycache__ folders and regular
    # *.pyc and .DS_Store files are left out; a symlink never is. A `.git` at any depth is 'git'; what a
    # `.git` folder holds follows as 'gitfile' records, nothing in it being a skill's own content. A folder
    # that cannot be listed is ('<its path>', 'unreadable'), and the walk goes on with its siblings.
    stack = [(Path(top), False)]
    while stack:
        folder, administrative = stack.pop()
        try: items = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError:
            yield (Path(folder).relative_to(top).as_posix(), 'unreadable'); continue
        for item in items:
            rel = Path(item.path).relative_to(top).as_posix()
            link = item.is_symlink(); is_dir = not link and item.is_dir(follow_symlinks=False)
            regular = not link and not is_dir and item.is_file(follow_symlinks=False)
            if administrative:
                if is_dir: stack.append((Path(item.path), True))
                else: yield rel, 'gitfile'
                continue
            if (is_dir and item.name == '__pycache__') or (regular and cache_file(item.name)): continue
            if link: yield rel, 'link'      # whatever its name: a link called .git is a link, not a repository
            elif item.name == '.git':
                yield rel, 'git'
                if is_dir: stack.append((Path(item.path), True))
                else: yield rel, 'gitfile'
            elif is_dir: stack.append((Path(item.path), False))
            elif regular: yield rel, 'file'
            else: yield rel, 'special'

def _tree_signature(top):
    signature = {}
    for rel, kind in _walk_tree(top):
        path = Path(top)/rel
        if kind == 'link': signature[rel] = ('link', os.readlink(path))
        elif kind == 'file':
            signature[rel] = ('file', hashlib.sha256(path.read_bytes()).hexdigest(), bool(path.stat().st_mode & 0o100))
        elif kind in ('special', 'unreadable'): signature[rel] = (kind,)
    return signature

def _outside_link(entry, path):
    # A link inside a skill that points out of it, by its text, lexically or once resolved; or a cycle.
    text = os.readlink(path)
    if os.path.isabs(text): return True
    entry = Path(os.path.normpath(entry))
    if not _inside(os.path.normpath(os.path.join(Path(path).parent, text)), [entry]): return True
    try: real = os.path.realpath(path, strict=True)
    except OSError as error:
        if error.errno == errno.ELOOP: return True
        # The target does not exist. Where it would be still counts: d -> . and x -> d/../gone reads as
        # inside the skill and lands beside it.
        real = os.path.realpath(path)
    return not _inside(real, [os.path.realpath(entry)])

def _blob_id(data, length):
    # The object id git gives these raw bytes: no filter, no line-ending conversion, nothing run.
    digest = hashlib.sha1() if length == 40 else hashlib.sha256()
    digest.update(b'blob %d\0' % len(data)); digest.update(data)
    return digest.hexdigest()

def _git(project, *args, stdin=None):
    # No GIT_ variable of the caller's reaches git: not the ones that pick another repository, index or
    # object store (GIT_DIR, GIT_COMMON_DIR, GIT_OBJECT_DIRECTORY, ...), nor the ones that make it write
    # a trace file. Tracing is switched off outright, since configuration can ask for it too.
    # Kept: which configuration files git reads (GIT_CONFIG_GLOBAL, GIT_CONFIG_SYSTEM, GIT_CONFIG_NOSYSTEM).
    # Messages are asked for untranslated, because "not a repository" is told from git's own words.
    keep = ('GIT_CONFIG_GLOBAL', 'GIT_CONFIG_SYSTEM', 'GIT_CONFIG_NOSYSTEM')
    env = {k: v for k, v in os.environ.items() if (not k.startswith('GIT_') or k in keep) and k not in ('LANGUAGE', 'LC_MESSAGES')}
    env.update(GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1', GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0',
               GIT_TRACE='0', GIT_TRACE2='0', GIT_TRACE2_EVENT='0', GIT_TRACE2_PERF='0', LC_ALL='C')
    return subprocess.run(['git', '--no-optional-locks', *args], cwd=project, env=env, input=stdin, capture_output=True)

def _committed_state(project, classified):
    # Compare the commit at HEAD with the disk under the two skill folders. Uses neither status nor the index.
    base = Path(os.path.realpath(project))
    state = {'repository': False, 'head': False, 'uncommitted': [], 'ignored': [], 'changed': [],
             'gitlinks': [], 'bmad_committed': None, 'failures': [], 'unreadable': []}   # None: not established
    def failed(result):
        state['failures'].append((result.stderr or result.stdout).decode(errors='replace').strip() or f'git exited {result.returncode}')
    try:
        inside = _git(base, 'rev-parse', '--is-inside-work-tree')
    except OSError as error:
        state['failures'].append(f'git could not be run: {error}'); return state
    if inside.returncode or inside.stdout.strip() != b'true':
        if b'not a git repository' in inside.stderr or (not inside.returncode and inside.stdout.strip() == b'false'): return state
        failed(inside); return state
    state['repository'] = True
    head = _git(base, 'rev-parse', '--verify', 'HEAD^{commit}')
    if head.returncode:
        # Unborn: HEAD names a branch that has no ref yet. Anything else (a missing or unreadable commit) is git failing.
        branch = _git(base, 'symbolic-ref', '-q', 'HEAD')
        if branch.returncode or _git(base, 'show-ref', '--verify', '-q', branch.stdout.decode().strip()).returncode != 1: failed(head)
        return state
    state['head'] = True
    commit = {}
    for args in (('ls-tree', '-r', '-z', 'HEAD', '--', *SKILL_FOLDERS, '_bmad'), ('ls-tree', '-z', 'HEAD', '--', '.claude', '.agents')):
        listed = _git(base, *args)
        if listed.returncode: failed(listed); return state
        for record in filter(None, listed.stdout.split(b'\0')):
            meta, _, name = record.partition(b'\t')
            mode, _kind, oid = meta.decode().split()
            commit[os.fsdecode(name)] = (mode, oid)
    state['gitlinks'] = sorted(path for path, (mode, _) in commit.items() if mode == '160000' and not path.startswith('_bmad'))
    state['bmad_committed'] = any(path.startswith('_bmad/') and mode in ('100644', '100755') for path, (mode, _) in commit.items())
    # Every blob the comparison relies on must really be in the object store: an id in a tree proves nothing.
    blobs = sorted({oid for path, (mode, oid) in commit.items() if mode in ('100644', '100755', '120000')})
    if blobs:
        present = _git(base, 'cat-file', '--batch-check=%(objectname) %(objecttype)', stdin=''.join(oid + '\n' for oid in blobs).encode())
        gone = [line.split()[0] for line in present.stdout.decode().splitlines() if not line.endswith(' blob')]
        if present.returncode: failed(present); return state
        if gone:
            state['failures'].append(f"{len(gone)} committed object(s) cannot be read, e.g. {gone[0]}"); return state
    def under_gitlink(path):
        return any(path == link or path.startswith(link + '/') for link in state['gitlinks'])
    disk = {}; unseen = []   # unseen: folders that could not be listed; nothing under them is called missing
    for folder in SKILL_FOLDERS:
        if not (base/folder).is_dir(): continue
        try:
            for rel, kind in _walk_tree(base/folder):
                where = folder if rel == '.' else f'{folder}/{rel}'
                if kind == 'special': state['unreadable'].append(f'{where}: not a regular file')
                elif kind == 'unreadable': state['unreadable'].append(f'{where}: cannot be listed'); unseen.append(where)
                elif kind != 'git': disk[where] = kind
        except OSError as error:
            state['unreadable'].append(f'{folder}: {error.strerror or error}'); unseen.append(folder)
    loose = []
    for path, kind in sorted(disk.items()):
        if path not in commit or kind == 'gitfile':
            # Not in the commit, so there is nothing to compare; it must still be readable to have been inspected.
            if kind == 'file' and not os.access(base/path, os.R_OK): state['unreadable'].append(f'{path}: cannot be read')
            loose.append(path); continue
        mode, oid = commit[path]; full = base/path
        try:
            if kind == 'link':
                why = None if mode == '120000' and _blob_id(os.fsencode(os.readlink(full)), len(oid)) == oid else \
                    ('is a link on disk and a file in the commit' if mode != '120000' else 'link text differs from the commit')
            elif mode not in ('100644', '100755'): why = 'is a file on disk and not in the commit'
            elif bool(full.stat().st_mode & 0o100) != (mode == '100755'): why = 'executable bit differs from the commit'
            else: why = None if _blob_id(full.read_bytes(), len(oid)) == oid else 'content differs from the commit'
        except OSError as error:
            state['unreadable'].append(f'{path}: {error.strerror or error}'); continue
        if why: state['changed'].append({'path': path, 'why': why})
    for path, (mode, _) in sorted(commit.items()):
        if mode == '160000' or path in disk or cache_path(path, mode): continue
        if any(path == folder or path.startswith(folder + '/') for folder in unseen): continue
        if any(path.startswith(folder + '/') for folder in SKILL_FOLDERS):
            state['changed'].append({'path': path, 'why': 'in the commit and missing on disk'})
    askable = [path for path in loose if not under_gitlink(path)]
    ignored = set()
    if askable:
        asked = _git(base, 'check-ignore', '--no-index', '-z', '--stdin', stdin=b''.join(os.fsencode(path) + b'\0' for path in askable))
        if asked.returncode not in (0, 1): failed(asked)
        else: ignored = {os.fsdecode(name) for name in asked.stdout.split(b'\0') if name}
    state['ignored'] = sorted(ignored)
    state['uncommitted'] = [path for path in loose if path not in ignored]
    return state

def skills_report(project, git=True):
    # The whole report as a dictionary with complete lists. {'refused': reason} when the project cannot be judged.
    project = Path(project).expanduser()
    refused = skills_refusal(project)
    if refused: return {'refused': refused}
    base = Path(os.path.realpath(project))
    report = {'project': str(base), 'inspection_errors': []}
    classified = classify_skills(project)
    for data in classified.values(): report['inspection_errors'] += data.pop('errors')
    report['folders'] = {folder: {'counts': {kind: len(names) for kind, names in data['entries'].items()}, **data}
                         for folder, data in classified.items()}
    report['marker'] = os.path.lexists(base/OWN_MARKER)
    report['owns'] = project_owns_bmad(base, classified)
    names = sorted({name for folder in SKILL_FOLDERS for found in classified[folder]['entries'].values() for name in found})
    unpaired, differs, outside, repositories = [], [], [], []
    for rel in ('.claude', '.agents', *SKILL_FOLDERS):
        if os.path.lexists(base/rel/'.git'): repositories.append(f'{rel}/.git')
    for name in names:
        kinds = [_kind_of(classified, folder, name) for folder in SKILL_FOLDERS]
        for index, folder in enumerate(SKILL_FOLDERS):
            other = SKILL_FOLDERS[1-index]
            if kinds[index] == 'real' and kinds[1-index] is None:
                unpaired.append({'name': name, 'real_in': folder, 'missing_in': other,
                                 'occupied': name in classified[other]['occupied']})
            if kinds[index] not in ('real', 'obstruction') or not (base/folder/name).is_dir(): continue
            if (base/folder/name).is_symlink(): continue
            try:
                for rel, kind in _walk_tree(base/folder/name):
                    path = base/folder/name/rel
                    if kind == 'git': repositories.append(f'{folder}/{name}/{rel}')
                    elif kind == 'special': report['inspection_errors'].append(f'{folder}/{name}/{rel}: not a regular file')
                    elif kind == 'unreadable':
                        report['inspection_errors'].append((f'{folder}/{name}' if rel == '.' else f'{folder}/{name}/{rel}') + ': cannot be listed')
                    elif kind == 'link' and kinds[index] == 'real' and _outside_link(base/folder/name, path):
                        outside.append(f'{folder}/{name}/{rel}')
            except OSError as error:
                report['inspection_errors'].append(f'{folder}/{name}: {error.strerror or error}')
        if kinds == ['real', 'real']:
            try:
                if _tree_signature(base/SKILL_FOLDERS[0]/name) != _tree_signature(base/SKILL_FOLDERS[1]/name): differs.append(name)
            except OSError as error:
                report['inspection_errors'].append(f'{name}: {error.strerror or error}')
    report.update(unpaired=unpaired, differs=differs, nested_outside_links=sorted(outside))
    state = _committed_state(base, classified) if git else None
    if state:
        repositories += state['gitlinks']; report['inspection_errors'] += state.pop('unreadable')
    report['inspection_errors'] = sorted(set(report['inspection_errors']))
    report['git'] = state; report['nested_repositories'] = sorted(set(repositories))
    has = lambda kind: any(classified[folder]['entries'][kind] for folder in SKILL_FOLDERS)
    found = {'no-bmad-skill': not any(n.startswith('bmad-') for f in SKILL_FOLDERS for n in classified[f]['entries']['real']),
             'installer-link': has('installer-link'), 'in-project-absolute-link': has('in-project-absolute-link'),
             'obstruction': has('obstruction'), 'unpaired': bool(unpaired), 'differs': bool(differs),
             'nested-outside-link': bool(outside), 'nested-repository': bool(report['nested_repositories']),
             'marker': report['marker'], 'inspection-failed': bool(report['inspection_errors'])}
    if state:
        found.update({'git-failed': bool(state['failures']),
                      'not-a-repository': not state['repository'] and not state['failures'],
                      'no-commit': state['repository'] and not state['head'] and not state['failures']})
        if state['head']:
            found.update({'uncommitted': bool(state['uncommitted']), 'ignored': bool(state['ignored']),
                          'changed': bool(state['changed']), 'bmad-not-committed': state['bmad_committed'] is False})
    report['reasons'] = [reason for reason in REASONS if found.get(reason)]
    return report

def _shown(items, limit=10):
    items = sorted(items)
    return ', '.join(items) if len(items) <= limit else f"{len(items)}: {', '.join(items[:limit])}, ..."

def print_skills_report(report, out=print):
    out(f"Skills in {report['project']}")
    for folder, data in report['folders'].items():
        out(f"  {folder}: " + ', '.join(f"{count} {kind}" for kind, count in data['counts'].items()))
        for kind in KINDS:
            if data['entries'][kind]: out(f"    {kind}: {_shown(data['entries'][kind])}")
        if data['occupied']: out(f"    plain files (not skills): {_shown(data['occupied'])}")
    for folder in SKILL_FOLDERS:
        lone = [item for item in report['unpaired'] if item['real_in'] == folder]
        if lone:
            out(f"  unpaired, in {folder} and not in {lone[0]['missing_in']}: "
                + _shown([item['name'] + (' (a plain file of that name is in the way)' if item['occupied'] else '') for item in lone]))
    for label, key in (('real copies that differ', 'differs'), ('links inside a skill that point outside it', 'nested_outside_links'),
                       ('repositories inside the skill folders', 'nested_repositories'), ('could not be read', 'inspection_errors')):
        if report[key]: out(f"  {label}: {_shown(report[key])}")
    if report['marker']: out(f"  an interrupted `skills own` left {OWN_MARKER}")
    state = report['git']
    if state:
        if state['failures']: out('  git failed: ' + '; '.join(state['failures']))
        elif not state['repository']: out('  not a git repository')
        elif not state['head']: out('  the repository has no commit yet')
        else:
            for label, key in (('not committed', 'uncommitted'), ('ignored by git', 'ignored')):
                if state[key]: out(f"  {label}: {_shown(state[key])}")
            if state['changed']: out('  differs from the commit: ' + _shown([f"{c['path']} ({c['why']})" for c in state['changed']]))
            if state['bmad_committed'] is False: out('  no file under _bmad is committed')
    out('  result: ' + ('committed and complete' if not report['reasons'] else 'not ready (' + ', '.join(report['reasons']) + ')'))

def skills_check(project):
    report = skills_report(project)
    if 'refused' in report:
        print(f"skills check refused: {report['refused']}", flush=True); return 3
    print_skills_report(report)
    return 1 if report['reasons'] else 0

# ---- skills own, the copy (story 0d2b): a project with no BMAD skills of its own gets the workflow's, all or nothing ----
OWN_NEW = OWN_MARKER + '.new'
NOTICE = '.agents/skills/BMAD-NOTICE.md'
NOTICE_NEW = '.agents/skills/.BMAD-NOTICE.md.new'
NOTICE_TWIN = '.claude/skills/BMAD-NOTICE.md'
TMP_PREFIX = '.own-tmp-'
COPY_TO = SKILL_FOLDERS[1]   # copied skills are real files here; the other folder gets the paired link

def usable_name(name):
    # A name the command can list, stage and resume: one path segment of the workflow's BMAD skills.
    return (isinstance(name, str) and name.startswith('bmad-') and not any(c in name for c in '/\\\0')
            and len(name.encode('utf-8', 'surrogatepass')) <= 200)

def read_marker(base):
    # (names, None) for a valid marker, (None, None) for none, (None, what is wrong) otherwise.
    path = Path(base)/OWN_MARKER
    if not os.path.lexists(path): return None, None
    if path.is_symlink() or not path.is_file(): return None, 'is not a regular file'
    try: data = json.loads(path.read_bytes().decode('utf-8'))
    except (OSError, ValueError, RecursionError): return None, 'cannot be read as a list of skill names'
    if not isinstance(data, list) or not data or len(set(map(repr, data))) != len(data) or not all(usable_name(n) for n in data):
        return None, 'does not hold a list of one or more distinct BMAD skill names'
    return sorted(data), None

def notice_text():
    # The BMAD section of the notices file beside the workflow folder, heading included; None when it cannot be had.
    try:
        handle = os.open(ROOT.parent/'THIRD_PARTY_NOTICES.md', os.O_RDONLY|getattr(os, 'O_NOFOLLOW', 0)|getattr(os, 'O_NONBLOCK', 0))
        try:
            if not stat.S_ISREG(os.fstat(handle).st_mode): return None   # a pipe or device is not waited on
            data = b''
            while True:
                more = os.read(handle, 1 << 20)
                if not more: break
                data += more
        finally: os.close(handle)
        lines = data.decode('utf-8').splitlines(keepends=True)
    except (OSError, ValueError): return None
    start = next((i for i, line in enumerate(lines) if line.startswith('## BMAD Method and its modules')), None)
    if start is None: return None
    end = next((i for i in range(start+1, len(lines)) if lines[i].startswith('## ')), len(lines))
    return ''.join(lines[start:end]).rstrip('\n') + '\n'

def source_files(name):
    # What a copy of the workflow's skill would hold: ([(relative file, executable)], [relative folder]), parents
    # first. Raises ValueError saying why when the skill cannot be copied whole. Nothing is followed.
    top = ROOT/'skills'/name
    if not usable_name(name): raise ValueError('has a name that cannot be used')
    if top.is_symlink() or not top.is_dir(): raise ValueError('is not a real folder')
    if (top/'SKILL.md').is_symlink() or not (top/'SKILL.md').is_file(): raise ValueError('has no regular SKILL.md')
    files, folders, stack = [], [], ['']
    while stack:
        here = stack.pop()
        try: items = sorted(os.scandir(top/here), key=lambda e: e.name)
        except OSError as error: raise ValueError(f"holds a folder that cannot be read ({here or '.'}: {error.strerror or error})")
        for item in items:
            rel = f'{here}/{item.name}' if here else item.name
            if item.is_symlink(): raise ValueError(f'holds a symlink ({rel})')
            if item.name == '.git': raise ValueError(f'holds a repository ({rel})')
            if item.is_dir(follow_symlinks=False):
                if item.name == '__pycache__': continue
                folders.append(rel); stack.append(rel)
            elif item.is_file(follow_symlinks=False):
                if cache_file(item.name): continue
                try: os.close(os.open(item.path, os.O_RDONLY|getattr(os, 'O_NOFOLLOW', 0)))
                except OSError as error: raise ValueError(f'holds a file that cannot be read ({rel}: {error.strerror or error})')
                files.append((rel, bool(item.stat(follow_symlinks=False).st_mode & 0o100)))
            else: raise ValueError(f'holds a special file ({rel})')
    return sorted(files), sorted(folders)

def copy_source(name, files, folders, dest):
    # The workflow's skill, written into dest, a folder the caller has just made. Modes are set, not left to the umask.
    source = ROOT/'skills'/name; nofollow = getattr(os, 'O_NOFOLLOW', 0)
    os.chmod(dest, 0o755)
    for rel in folders: os.mkdir(dest/rel); os.chmod(dest/rel, 0o755)
    for rel, executable in files:
        read = os.open(source/rel, os.O_RDONLY|nofollow)
        try:
            write = os.open(dest/rel, os.O_WRONLY|os.O_CREAT|os.O_EXCL|nofollow, 0o600)
            try:
                while True:
                    data = os.read(read, 1 << 20)
                    if not data: break
                    while data: data = data[os.write(write, data):]
                os.fchmod(write, 0o755 if executable else 0o644)
            finally: os.close(write)
        finally: os.close(read)

def write_fresh(path, text):
    # A working file made anew: a leftover is removed, never written into, and nothing is followed.
    if os.path.lexists(path): os.unlink(path)
    handle = os.open(path, os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        data = text.encode()
        while data: data = data[os.write(handle, data):]
        os.fchmod(handle, 0o644); os.fsync(handle)
    finally: os.close(handle)

def make_folder(path):
    # One of the four folders the command may create, with a set mode. An existing one is left as it is.
    for folder in (path.parent, path):
        if not os.path.lexists(folder): os.mkdir(folder); os.chmod(folder, 0o755)

def plan_copy(base, classified, marker, set_aside):
    # The copy's part of the plan, or the obstacles: every one found, since the copy is all or nothing.
    part = {'list': [], 'copy': [], 'sources': {}, 'aside': [], 'purge': [], 'unlink': [], 'notice': False, 'text': None, 'stray': []}
    obstacles = []
    source = ROOT/'skills'; names = marker or []
    if source.is_symlink() or not source.is_dir():   # never read through a link: what is copied is this workflow's own
        obstacles.append(f"the workflow's skills folder is a symlink or not a folder ({source})")
    elif not marker:
        try: names = sorted(name for name in os.listdir(source) if name.startswith('bmad-'))
        except OSError as error: obstacles.append(f"the workflow's skills folder cannot be read ({source}: {error.strerror or error})")
        else:
            if not names: obstacles.append(f"the workflow has no BMAD skills to copy ({source})")
    # What is on disk, by its exact name: on a filesystem that ignores case another folder would answer to a listed name.
    present = set(os.listdir(base/COPY_TO)) if (base/COPY_TO).is_dir() else set()
    wanted = {f'{TMP_PREFIX}{name}'.casefold(): f'{TMP_PREFIX}{name}' for name in names}
    for entry in sorted(present):
        if entry.casefold() in wanted and entry != wanted[entry.casefold()]:
            obstacles.append(f'{COPY_TO}/{entry} differs only in case from {COPY_TO}/{wanted[entry.casefold()]}, which this copy needs')
    for name in names:
        # Each check is made for every listed name, whatever the others found: the refusal names all of it.
        temporary = f'{COPY_TO}/{TMP_PREFIX}{name}'
        if f'{TMP_PREFIX}{name}' in present:
            if marker:   # the interrupted run's own, if it is what that run would have left
                if (base/temporary).is_symlink() or not (base/temporary).is_dir(): obstacles.append(f'{temporary} is not a folder')
                else: part['purge'].append(temporary)
            elif set_aside: part['aside'].append(temporary)
            else: obstacles.append(f'{temporary} exists and no interrupted copy is on record '
                                   '(--set-aside-temporaries moves it into the record folder)')
        if _kind_of(classified, COPY_TO, name) == 'real': continue   # done, in an earlier run
        if not (source.is_symlink() or not source.is_dir()):
            try: part['sources'][name] = source_files(name)
            except ValueError as why: obstacles.append(f"the workflow's skill {name} {why}")
        for folder in SKILL_FOLDERS:
            kind = _kind_of(classified, folder, name)
            if os.path.lexists(base/folder/name) and kind != 'installer-link':
                obstacles.append(f"{folder}/{name} is taken ({kind or 'not a skill'})")
            elif folder == COPY_TO and kind == 'installer-link':   # goes when the copy is put in its place: part of the plan
                part['unlink'].append({'path': f'{folder}/{name}', 'was': os.readlink(base/folder/name)})
        part['copy'].append(name)
    part['list'] = names
    part['text'] = notice_text()
    if part['text'] is None: obstacles.append(f"the licence notice cannot be read from {ROOT.parent/'THIRD_PARTY_NOTICES.md'}")
    notice = base/NOTICE
    if os.path.lexists(notice) and (notice.is_symlink() or not notice.is_file()): obstacles.append(f'{NOTICE} is not a regular file')
    part['notice'] = not os.path.lexists(notice)
    if os.path.lexists(base/NOTICE_TWIN): obstacles.append(f'{NOTICE_TWIN} is in the way of the licence notice')
    for rel in (OWN_NEW, NOTICE_NEW):
        if os.path.lexists(base/rel) and ((base/rel).is_symlink() or not (base/rel).is_file()): obstacles.append(f'{rel} is not a regular file')
    if obstacles: return None, obstacles
    listed = {f'{TMP_PREFIX}{name}' for name in names}
    if (base/COPY_TO).is_dir():
        part['stray'] = sorted(f'{COPY_TO}/{n}' for n in present if n.startswith(TMP_PREFIX) and n not in listed)
    return part, []

# ---- skills own (story 0d2a): pair a project's own skills, remove the workflow's links. No copying. ----
OWN_PROBLEMS = ('obstruction', 'differs', 'nested-outside-link', 'nested-repository', 'inspection-failed')

def _symlinks_off(project):
    # True only when git says so for this work tree; a folder outside git, or git not answering, is not a refusal.
    try: inside = _git(project, 'rev-parse', '--is-inside-work-tree')
    except OSError: return False
    if inside.returncode or inside.stdout.strip() != b'true': return False
    value = _git(project, 'config', '--get', '--type=bool', 'core.symlinks')
    return not value.returncode and value.stdout.strip() == b'false'

def plan_own(project, drop=False, set_aside=False):
    # What `skills own` would do, from the disk as it is. Nothing is written. {'refused': [reasons]} when it would not run.
    refused = skills_refusal(project)
    if refused: return {'refused': [refused]}
    base = Path(os.path.realpath(Path(project).expanduser()))
    classified = classify_skills(project)
    # Everything that stands in the way is gathered before the refusal, so one run names all of it.
    early = [f'{error}: the skill folders could not be read' for data in classified.values() for error in data['errors']]
    if _symlinks_off(base): early.append('git has core.symlinks set to false here, so links could not be committed')
    record = ROOT/'backups'   # where the changes are recorded: checked before any link is touched
    if record.is_symlink() or (os.path.lexists(record) and not record.is_dir()):
        early.append(f'{record} is a symlink or not a folder, so the changes could not be recorded there')
    marker, wrong = read_marker(base)
    if wrong: return {'refused': early + [f'{OWN_MARKER} {wrong}: an interrupted copy cannot be told from it']}
    owns = project_owns_bmad(base, classified)
    # resume: a copy was begun and its list is the marker. copy: nothing of BMAD is the project's own. own: 0d2a.
    mode = 'resume' if marker else 'own' if owns else 'copy'
    plan = {'project': str(base), 'owns': owns, 'mode': mode, 'create': [], 'replace': [], 'remove': [], 'blocked': [], 'held': [],
            'list': [], 'copy': [], 'sources': {}, 'aside': [], 'purge': [], 'unlink': [], 'notice': False, 'text': None, 'stray': []}
    if mode != 'own':
        part, obstacles = plan_copy(base, classified, marker, set_aside)
        if early or obstacles:
            return {'refused': early + obstacles + ([f'the interrupted copy can be abandoned by deleting {OWN_MARKER}'] if marker else [])}
        plan.update(part); drop = True   # no hold: every remaining link into the workflow goes, as in one whole run (D13)
    if early: return {'refused': early}
    listed = set(plan['list'])
    names = sorted({name for folder in SKILL_FOLDERS for found in classified[folder]['entries'].values() for name in found} | listed)
    for name in names:
        kinds = [_kind_of(classified, folder, name) for folder in SKILL_FOLDERS]
        if name in listed: kinds[SKILL_FOLDERS.index(COPY_TO)] = 'real'   # it is, or will be when its turn comes
        if 'real' not in kinds:
            # Nothing of the project's own under this name: an installer link here is the workflow's and goes.
            for folder, kind in zip(SKILL_FOLDERS, kinds):
                if kind != 'installer-link': continue
                item = {'path': f'{folder}/{name}', 'was': os.readlink(base/folder/name)}
                (plan['held'] if name.startswith('bmad-') and not drop else plan['remove']).append(item)
            continue
        if kinds == ['real', 'real']: continue
        home = SKILL_FOLDERS[kinds.index('real')]; other = SKILL_FOLDERS[1-kinds.index('real')]
        kind = kinds[1-kinds.index('real')]; path = f'{other}/{name}'; text = f'../../{home}/{name}'
        if kind in ('installer-link', 'in-project-absolute-link'):
            plan['replace'].append({'path': path, 'was': os.readlink(base/path), 'link': text, 'after': name if name in plan['copy'] else None})
        elif kind is None:
            # No entry there. The path must be empty: a plain file, even one the classifier leaves out, stays.
            if os.path.lexists(base/path): plan['blocked'].append({'path': path, 'why': 'something of that name is in the way'})
            else: plan['create'].append({'path': path, 'link': text, 'after': name if name in plan['copy'] else None})
    for folder in SKILL_FOLDERS:   # a pipe, socket or device directly in a skill folder: the check cannot read it either
        for item in (sorted(os.scandir(base/folder), key=lambda e: e.name) if (base/folder).is_dir() else []):
            if f'{folder}/{item.name}' in plan['aside']: continue   # moved out of the way before anything else
            if not (item.is_symlink() or item.is_dir(follow_symlinks=False) or item.is_file(follow_symlinks=False)):
                plan['blocked'].append({'path': f'{folder}/{item.name}', 'why': 'not a file, folder or link'})
    if plan['held']:   # nothing at all is changed until the owner says the workflow's BMAD links may go
        plan['create'], plan['replace'], plan['remove'] = [], [], []
    return plan

def print_own_plan(plan, out=print):
    out(f"Plan for {plan['project']}")
    lines = (('create', lambda i: f"{i['path']} -> {i['link']}"), ('replace', lambda i: f"{i['path']} (was {i['was']})"),
             ('remove', lambda i: f"{i['path']} (was {i['was']})"), ('blocked', lambda i: f"{i['path']} ({i['why']})"),
             ('held', lambda i: f"{i['path']} (was {i['was']})"))
    copying = (('set aside', 'aside', lambda rel: rel), ('delete', 'purge', lambda rel: f'{rel} (left by the interrupted copy)'),
               ('copy', 'copy', lambda name: f"{COPY_TO}/{name} ({len(plan['sources'][name][0])} files)"))
    for title, key, show in copying:
        if plan[key]:
            out(f"  {title} ({len(plan[key])}):")
            for line in sorted(show(item) for item in plan[key]): out(f"    {line}")
    for key, show in lines:
        items = plan[key] + (plan['unlink'] if key == 'remove' else [])   # a link a copied skill takes the place of is removed too
        if items:   # every entry, one to a line: nothing is changed that was not shown
            out(f"  {key} ({len(items)}):")
            for line in sorted(show(item) for item in items): out(f"    {line}")
    if plan['mode'] != 'own' and plan['notice']: out(f"  write the licence notice: {NOTICE}")
    if plan['mode'] == 'resume': out(f"  finish the interrupted copy of {len(plan['list'])} skill(s): remove {OWN_MARKER}")
    for rel in plan['stray']: out(f"  left as it is: {rel} (not this command's; git add would include it)")
    if plan['mode'] == 'own' and not any(plan[key] for key, _ in lines): out('  nothing to change')

def skills_own(project, dry_run=False, drop=False, set_aside=False):
    plan = plan_own(project, drop, set_aside)
    if 'refused' in plan:
        reasons = plan['refused']
        if len(reasons) == 1: print(f"skills own refused: {reasons[0]}", flush=True)
        else:
            print(f"skills own refused, and nothing was changed. {len(reasons)} things to see to:")
            for reason in reasons: print(f"  {reason}")
            sys.stdout.flush()
        return 3
    base = Path(plan['project']); copying = plan['mode'] != 'own'
    print_own_plan(plan)
    if plan['held']:
        print("  Held: these links point at the workflow's BMAD skills, which this project does not have. Nothing was "
              "changed. Run again with --drop-workflow-links to remove them.", flush=True)
        return 1
    if dry_run:
        # Predicted from what own never changes, plus the names it leaves blocked. The project is passed as the
        # caller spelled it, as it was to the plan: an absolute link through that spelling is the same kind in both.
        problems = [reason for reason in skills_report(project, git=False)['reasons'] if reason in OWN_PROBLEMS]
        code = 1 if problems or plan['blocked'] else 0
        print('  dry run: nothing was written' + (f" (would exit 1: {', '.join(problems + ['blocked'] * bool(plan['blocked']))})" if code else ''), flush=True)
        return code
    writer = Writer(); failed = None; step = ('record', 'the changes')
    if copying or plan['remove'] or plan['replace'] or plan['create']:
        try: writer.reserve()   # the record first: a link is only touched once its former text has somewhere to go
        except OSError as error:
            print(f"skills own refused: the changes could not be recorded under {ROOT/'backups'} "
                  f"({error.strerror or error}); nothing was changed", flush=True)
            return 3
    def link(item):
        nonlocal step
        if 'was' in item: step = ('replace', item['path']); writer.replace_link(base/item['path'], item['link'])
        else:
            step = ('create', item['path'])
            if copying: make_folder((base/item['path']).parent)
            writer.create_link(base/item['path'], item['link'])
    try:
        for rel in plan['aside']: step = ('set aside', rel); writer.set_aside(base/rel)
        for rel in plan['purge']: step = ('delete', rel); shutil.rmtree(base/rel)   # follows no link inside it
        if plan['mode'] == 'copy':   # from here the run can be resumed, and is, by this list
            step = ('write', OWN_MARKER); make_folder(base/COPY_TO)
            write_fresh(base/OWN_NEW, json.dumps(plan['list'], indent=1) + '\n'); os.rename(base/OWN_NEW, base/OWN_MARKER)
        for name in plan['copy']:
            rel = f'{COPY_TO}/{name}'; temporary = base/COPY_TO/f'{TMP_PREFIX}{name}'; files, folders = plan['sources'][name]
            step = ('copy', rel)
            os.mkdir(temporary)   # fails if anything is there: then it is not this run's, and is not cleaned up
            try: copy_source(name, files, folders, temporary)
            except OSError:
                shutil.rmtree(temporary, ignore_errors=True); raise
            if (base/rel).is_symlink(): step = ('remove', rel); writer.remove_link(base/rel)
            step = ('rename', rel); os.rename(temporary, base/rel)
            writer.note({'path': str(base/rel), 'existed': False, 'folder': len(files)})
            for item in plan['replace'] + plan['create']:
                if item.get('after') == name: link(item)
        for item in plan['remove']: step = ('remove', item['path']); writer.remove_link(base/item['path'])
        for item in plan['replace'] + plan['create']:
            if not item.get('after'): link(item)
        if copying and plan['notice']:   # whole or not at all: written beside its place, then moved there
            step = ('write', NOTICE); write_fresh(base/NOTICE_NEW, plan['text']); os.rename(base/NOTICE_NEW, base/NOTICE)
            writer.note({'path': str(base/NOTICE), 'existed': False, 'notice': True})
        if copying: step = ('remove', OWN_MARKER); os.unlink(base/OWN_MARKER)
    except OSError as error:
        failed = f"{step[0]} {step[1]}: {error.strerror or error}"   # the path in the project, not what it points at
    try:
        done = writer.finish()
        if done['changes']: print(f"  {done['changes']} change(s) made and recorded in {done['backup']}")
    except OSError as error:   # the record could not be brought up to date: say here what it would have held
        print(f"  The record could not be written ({error.strerror or error}). The changes made were:")
        print(json.dumps(writer.changes, indent=2), flush=True)
        failed = failed or 'record the changes'
    if failed:
        print(f"  A step failed ({failed}). What was done stays done; run the command again to finish.", flush=True)
        return 1
    report = skills_report(project)
    print_skills_report(report)
    # Whether it is committed is the check's question. Everything else the check would name is still to do.
    left = [reason for reason in skills_report(project, git=False)['reasons']]
    present = [rel for rel in (*SKILL_FOLDERS, '_bmad') if os.path.lexists(base/rel)]
    print(f"Next: git -C {shlex.quote(str(base))} add {' '.join(present)}, commit, then: agentic-flow skills check {shlex.quote(str(base))}", flush=True)
    if plan['blocked'] and 'unpaired' not in left and 'inspection-failed' not in left: left.append('blocked')
    if left: print(f"Left for you: {', '.join(left)}", flush=True)
    return 1 if left else 0

# ---- skills machine (story 0c): the machine-wide BMAD links are retired, and restored, only by this command ----
MACHINE_FOLDERS = ('.claude/skills', '.agents/skills')   # under the home folder
MACHINE_STATE = 'machine-skills.json'
RETIRED = {'bmad': 'retired'}

def afp_config_path():
    # Where afp keeps this machine's settings. Kept in step with scripts/afp_lib.py config_path() (macOS, Linux).
    if os.environ.get('AGENTIC_FLOW_CONFIG'): return Path(os.path.expanduser(os.environ['AGENTIC_FLOW_CONFIG']))
    return Path(os.environ.get('XDG_CONFIG_HOME') or str(HOME/'.config'))/'agentic-flow'/'config.json'

def recorded_projects():
    # ({name: repository path or None}, None), or (None, why the configuration cannot be read). No file: none recorded.
    path = afp_config_path()
    try: data = json.loads(path.read_bytes().decode('utf-8'))
    except FileNotFoundError: return {}, None
    except (OSError, ValueError, RecursionError) as error: return None, f'{path} cannot be read ({error})'
    projects = data.get('projects', {}) if isinstance(data, dict) else None
    if not isinstance(projects, dict) or not all(isinstance(entry, dict) for entry in projects.values()):
        return None, f'{path} does not hold the recorded projects in a form this command knows'
    return {name: (entry.get('repo') if isinstance(entry.get('repo'), str) and entry.get('repo') else None)
            for name, entry in projects.items()}, None

def machine_state_file(): return state_home()/MACHINE_STATE

def machine_state():
    # 'retired', 'none', or 'foreign' when something else is at the state file's path.
    path = machine_state_file()
    if not os.path.lexists(path): return 'none'
    if path.is_symlink() or not path.is_file(): return 'foreign'
    try: return 'retired' if json.loads(path.read_bytes().decode('utf-8')) == RETIRED else 'foreign'
    except (OSError, ValueError, RecursionError): return 'foreign'

def machine_inventory():
    # Each machine folder's BMAD entries: {'links': [(name, text)], 'others': [names]}, and why any folder is unusable.
    out = {'unusable': [], 'folders': {}}; roots = install_roots()
    for rel in MACHINE_FOLDERS:
        folder = HOME/rel; links, others = [], []
        for part in (folder.parent, folder):
            if part.is_symlink() or (os.path.lexists(part) and not part.is_dir()):
                out['unusable'].append(f'{part} is a symlink or not a folder')
        if not any(reason.startswith((str(folder.parent)+' ', str(folder)+' ')) for reason in out['unusable']) and folder.is_dir():
            try: names = sorted(os.listdir(folder))
            except OSError as error: names = []; out['unusable'].append(f'{folder} cannot be read ({error.strerror or error})')
            for name in names:
                if not name.startswith('bmad-'): continue
                path = folder/name
                if path.is_symlink() and _inside(link_target(path), roots): links.append((name, os.readlink(path)))
                else: others.append(name)
        out['folders'][rel] = {'links': links, 'others': others}
    return out

def projects_considered(extra):
    # Every recorded project, and every path given besides: [{'name', 'path', 'ready', 'reasons'}], or the config error.
    recorded, error = recorded_projects()
    if error: return None, error
    found = []; seen = set()
    def judge(name, path):
        entry = {'name': name, 'path': path, 'ready': False, 'reasons': []}
        if not path: entry['reasons'] = ['recorded without a repository path']
        elif not Path(path).expanduser().is_dir(): entry['reasons'] = ['its folder is missing']
        else:
            report = skills_report(path)
            if 'refused' in report: entry['reasons'] = [report['refused']]
            else: entry['reasons'] = list(report['reasons']); entry['ready'] = not report['reasons']
        return entry
    for name in sorted(recorded):
        path = recorded[name]
        if path: seen.add(os.path.realpath(os.path.expanduser(path)))
        found.append(judge(name, path))
    for path in extra:
        real = os.path.realpath(os.path.expanduser(path))
        if real in seen: continue
        seen.add(real); found.append(judge(None, path))
    return found, None

def machine_differences(path):
    # For a ready project, by skill name: where its own BMAD copy and the workflow's part ways.
    classified = classify_skills(path); base = Path(os.path.realpath(Path(path).expanduser())); own = {}
    for folder in SKILL_FOLDERS:
        for name in classified[folder]['entries']['real']:
            if name.startswith('bmad-'): own.setdefault(name, base/folder/name)
    try: shipped = {n for n in os.listdir(ROOT/'skills') if n.startswith('bmad-') and (ROOT/'skills'/n).is_dir() and not (ROOT/'skills'/n).is_symlink()}
    except OSError: shipped = set()
    differs = []
    for name in sorted(set(own) & shipped):
        try: same = _tree_signature(own[name]) == _tree_signature(ROOT/'skills'/name)
        except OSError: same = False
        if not same: differs.append(name)
    return {'differs': differs, 'only in the project': sorted(set(own) - shipped), 'only in the workflow': sorted(shipped - set(own))}

def _machine_survey(extra):
    inventory = machine_inventory(); considered, config_error = projects_considered(extra)
    return {'inventory': inventory, 'considered': considered or [], 'config_error': config_error, 'state': machine_state()}

def _print_machine(survey, differences=True):
    for rel in MACHINE_FOLDERS:
        data = survey['inventory']['folders'].get(rel, {'links': [], 'others': []})
        print(f"{HOME/rel}: {len(data['links'])} machine link(s)")
        for name, text in data['links']: print(f"    {name} -> {text}")
        for name in data['others']: print(f"    {name} (not the installer's, left alone)")
    for reason in survey['inventory']['unusable']: print(f"  unusable: {reason}")
    print({'retired': 'Machine state: retired (machine set-up makes no BMAD links)', 'none': 'Machine state: not retired',
           'foreign': f'Machine state: {machine_state_file()} is not this command\'s file'}[survey['state']])
    if survey['config_error']: print(f"Recorded projects: {survey['config_error']}")
    elif not survey['considered']: print('Projects: none recorded, none given')
    for entry in survey['considered']:
        label = f"{entry['name']} ({entry['path'] or 'no path'})" if entry['name'] else f"{entry['path']} (not recorded)"
        print(f"Project {label}: " + ('ready' if entry['ready'] else 'not ready: ' + '; '.join(entry['reasons'])))
        if entry['ready'] and differences:
            for title, names in machine_differences(entry['path']).items():
                if names:
                    print(f"    {title} ({len(names)}):")
                    for name in names: print(f"      {name}")

def _folder_in_the_way(path):
    return path.is_symlink() or (os.path.lexists(path) and not path.is_dir())

def _machine_finish(writer, failed):
    try:
        done = writer.finish()
        if done['changes']: print(f"  {done['changes']} change(s) made and recorded in {done['backup']}")
    except OSError as error:
        print(f"  The record could not be written ({error.strerror or error}). The changes made were:")
        print(json.dumps(writer.changes, indent=2), flush=True)
        failed = failed or 'record the changes'
    if failed:
        print(f"  A step failed ({failed}). What was done stays done; run the command again to finish.", flush=True)
        return 1
    return 0

def skills_machine(action, projects=(), excepts=(), dry_run=False):
    survey = _machine_survey(projects if action != 'restore' else ())
    state_folder = state_home(); state = survey['state']
    if action == 'check':
        _print_machine(survey)
        ok = not survey['inventory']['unusable'] and not survey['config_error'] and state != 'foreign' and all(e['ready'] for e in survey['considered'])
        print('result: ' + ('every project considered is ready' if ok else 'not ready to retire'), flush=True)
        return 0 if ok else 1
    reasons = list(survey['inventory']['unusable'])
    if state == 'foreign': reasons.append(f"{machine_state_file()} is not this command's file")
    # Both names the state folder can have are looked at: a link at either would move where the state is kept.
    for folder, what in ((ROOT/'backups', 'so the changes could not be recorded there'),
                         (HOME/'.local/state/agentic-flow', 'so the state could not be kept there'),
                         (HOME/'.local/state/executable-workflow', 'so the state could not be kept there')):
        if _folder_in_the_way(folder): reasons.append(f'{folder} is a symlink or not a folder, {what}')
    if action == 'retire':
        if survey['config_error']: reasons.append(survey['config_error'])
        fresh = machine_state_file().with_name(MACHINE_STATE + '.new')   # only this command's own leftover may be replaced
        if os.path.lexists(fresh):
            try: ours = not fresh.is_symlink() and fresh.is_file() and fresh.read_bytes() == (json.dumps(RETIRED) + '\n').encode()
            except OSError: ours = False
            if not ours: reasons.append(f"{fresh} is not this command's file")
        wanted = [(text, os.path.realpath(os.path.expanduser(text))) for text in excepts]; used = set(); excepted = []
        for entry in survey['considered']:
            real = os.path.realpath(os.path.expanduser(entry['path'])) if entry['path'] else None
            match = [text for text, path in wanted if text == entry['name'] or (real and path == real)]
            used.update(match)
            if match: excepted.append(entry)
            elif not entry['ready']:
                reasons.append(f"{entry['name'] or entry['path']} is not ready ({'; '.join(entry['reasons'])}); convert it, or name it with --except")
        for text, _ in wanted:
            if text not in used: reasons.append(f'--except {text} matches no project considered')
        links = [(rel, name, text) for rel in MACHINE_FOLDERS for name, text in survey['inventory']['folders'].get(rel, {'links': []})['links']]
        if reasons:
            print(f"skills machine retire refused, and nothing was changed. {len(reasons)} thing(s) to see to:")
            for reason in reasons: print(f"  {reason}")
            sys.stdout.flush(); return 3
        _print_machine(survey, differences=False)
        for entry in excepted: print(f"Excepted: {entry['name'] or entry['path']} will have no machine-provided BMAD skills")
        print(f"Plan: remove {len(links)} machine link(s)" + ('' if state == 'retired' else '; mark this machine retired'))
        for rel, name, text in links: print(f"    {HOME/rel/name} (was {text})")
        if dry_run:
            print('  dry run: nothing was written', flush=True); return 0
        if not links and state == 'retired':
            print('  nothing to change', flush=True); return 0
        writer = Writer(); failed = None; step = ('record', 'the changes')
        try: writer.reserve()
        except OSError as error:
            print(f"skills machine retire refused: the changes could not be recorded under {ROOT/'backups'} "
                  f"({error.strerror or error}); nothing was changed", flush=True)
            return 3
        try:
            for rel, name, _ in links: step = ('remove', str(HOME/rel/name)); writer.remove_link(HOME/rel/name)
            if state != 'retired':
                step = ('write', str(machine_state_file()))
                if not state_folder.exists(): (HOME/'.local/state/agentic-flow').mkdir(parents=True, exist_ok=True)   # as globals does
                target = machine_state_file(); fresh = target.with_name(target.name + '.new')
                write_fresh(fresh, json.dumps(RETIRED) + '\n'); os.rename(fresh, target)
                writer.note({'path': str(target), 'existed': False, 'state': 'retired'})
        except OSError as error: failed = f"{step[0]} {step[1]}: {error.strerror or error}"
        code = _machine_finish(writer, failed)
        if not code: print('Retired: machine set-up will make no BMAD links. Undo with: agentic-flow skills machine restore', flush=True)
        return code
    # restore
    install = install_link()
    if install.is_symlink():
        if install.resolve() != ROOT.resolve(): reasons.append(f'{install} does not lead to this checkout: run globals first')
        through = install
    elif install.is_dir(): through = ROOT   # a real folder holds the install path: links go straight to this checkout, as globals makes them
    else: reasons.append(f'{install} is missing: run globals first'); through = ROOT
    if reasons:
        print(f"skills machine restore refused, and nothing was changed. {len(reasons)} thing(s) to see to:")
        for reason in reasons: print(f"  {reason}")
        sys.stdout.flush(); return 3
    names = sorted(s.name for s in (ROOT/'skills').iterdir() if s.name.startswith('bmad-') and (s/'SKILL.md').is_file())
    make = [(rel, name) for rel in MACHINE_FOLDERS for name in names if not os.path.lexists(HOME/rel/name)]
    kept = [(rel, name) for rel in MACHINE_FOLDERS for name in names if os.path.lexists(HOME/rel/name)]
    print(f"Plan: create {len(make)} machine link(s)" + ('; remove the retired state' if state == 'retired' else ''))
    for rel, name in kept:   # every occupied path is named, and none is touched
        there = (HOME/rel/name).is_symlink() and os.readlink(HOME/rel/name) == str(through/'skills'/name)
        print(f"    {HOME/rel/name} " + ('is already in place' if there else 'is taken and left as it is'))
    if not make and state != 'retired':
        print('  nothing to change', flush=True); return 0
    writer = Writer(); failed = None; step = ('record', 'the changes')
    try: writer.reserve()
    except OSError as error:
        print(f"skills machine restore refused: the changes could not be recorded under {ROOT/'backups'} "
              f"({error.strerror or error}); nothing was changed", flush=True)
        return 3
    try:
        for rel, name in make: step = ('create', str(HOME/rel/name)); writer.create_link(HOME/rel/name, str(through/'skills'/name))
        if state == 'retired':
            step = ('remove', str(machine_state_file())); os.unlink(machine_state_file())
            writer.note({'path': str(machine_state_file()), 'existed': True, 'state': 'removed'})
    except OSError as error: failed = f"{step[0]} {step[1]}: {error.strerror or error}"
    return _machine_finish(writer, failed)

def merge_hooks(path, command, writer, replace_bmad=False):
    doc = json.loads(read(path) or '{}')
    hooks = doc.setdefault('hooks',{})
    for event in ['SessionStart','Stop','SessionEnd','PreCompact']:
        groups=[]
        for group in hooks.get(event,[]):
            rest=[h for h in group.get('hooks',[]) if not (
                str(ROOT / 'session_hook.py') in h.get('command','') or
                any(not (link.is_dir() and not link.is_symlink()) and
                    str(link/'session_hook.py') in h.get('command','')
                    for link in (install_link(),old_install_link())) or
                stale_workflow_hook(h.get('command','')) or
                (replace_bmad and ('bmad_loop_hook.py' in h.get('command','') or
                 'story-automator stop-hook' in h.get('command',''))))]
            if rest: groups.append({**group,'hooks':rest})
        groups.append({'hooks':[{'type':'command','command':f'{command} {event}',
                                 'timeout':3 if event=='SessionEnd' else 10}]})
        hooks[event]=groups
    writer.write(path,json.dumps(doc,indent=2)+'\n')

# ---- the independent review in a BMAD 7 project (story A2): one marked block, checked by BMAD's own resolver ----
REVIEW_SKILLS = ('bmad-build-auto', 'bmad-code-review')
# BMAD 7's skills that run a review of their own. The review is written into each one a project has. A project
# needs the reviewer and at least one of the builders: BMAD is retiring bmad-build-auto in favour of bmad-agent-dev.
REVIEW_BUILDERS = ('bmad-build', 'bmad-build-auto', 'bmad-agent-dev')
REVIEW_REVIEWER = 'bmad-code-review'
REVIEW_ID = 'executable-codex-qa'
REVIEW_NAME = 'Independent Codex/Astra QA'
REVIEW_LISTS = ('quick_lenses', 'thorough_lenses')
REVIEW_LEVELS = 'review_levels'
BMAD6_MANIFEST = '_bmad/_config/manifest.yaml'
B7_START, B7_END = '# agentic-flow:review:start', '# agentic-flow:review:end'
B6_START, B6_END = '# executable-workflow:start', '# executable-workflow:end'
RESOLVER = '_bmad/scripts/resolve_customization.py'
RESOLVER_SECONDS = 60

def review_recipe():
    # The instruction of the mandatory review: the same text in a BMAD 6 and a BMAD 7 project.
    return f'''Run one fresh independent Codex/Astra QA via `agentic-flow qa` from
{{project-root}}. Build the review prompt from the actual diff scope, acceptance
criteria/spec, test evidence, and rework count; write large prompt text to a file
and use `agentic-flow qa-file <output.json> <prompt-file>`. Include blind-spot,
edge-case, verification-gap, and intent/acceptance checks in that single review.
Do not interpolate diff text into shell code. Read the resulting JSON and findings.
Only is_error=false with verdict=APPROVE passes. REQUEST_CHANGES goes to implementation;
HALT_REWORK or provider/malformed-output failure blocks finalization, with the reason.
The runner falls back to a fresh Claude reviewer only when Codex is unavailable.
Never switch providers for a rejected or malformed review, or self-approve. If
EXECUTABLE_QA_SESSION=1, perform this review directly instead of launching another session.'''

def bmad7_skill_folder(project, skill):
    # Where the project has the skill as real files with BMAD's own settings file, or None.
    for folder in ('.agents/skills', '.claude/skills'):
        path = Path(project)/folder/skill; shipped = path/'customize.toml'
        if _is_real_skill(path) and shipped.is_file() and not shipped.is_symlink(): return path
    return None

def bmad7_missing(project):
    # What a BMAD 7 project still lacks before the review can be written and checked; empty when it is ready.
    project = Path(project); missing = []
    if bmad7_skill_folder(project, REVIEW_REVIEWER) is None: missing.append(f'the skill {REVIEW_REVIEWER} is not installed')
    if not any(bmad7_skill_folder(project, skill) for skill in REVIEW_BUILDERS):
        missing.append(f"none of the building skills ({', '.join(REVIEW_BUILDERS)}) is installed")
    for rel, what in ((RESOLVER, "BMAD's resolver"), ('_bmad/config.toml', "BMAD's configuration")):
        if (project/rel).is_symlink() or not (project/rel).is_file(): missing.append(f"{what} is missing ({rel}): BMAD's own setup has not been run")
    if os.path.lexists(project/BMAD6_MANIFEST):
        # Upgraded from BMAD 6 by BMAD's installer, which leaves the BMAD 6 files (its old resolver among them) for
        # BMAD's own setup to back up and clear away. Until then the review cannot be checked.
        missing.append(f"BMAD 6 files are still here ({BMAD6_MANIFEST}): BMAD's own setup has not been run since the upgrade")
    return missing

def _without_block(data, start, end, path, last):
    # data without the lines from the start marker to the end marker. Each marker must be there once or not at all,
    # alone on its line and in order; with `last`, nothing but blank lines may follow the block.
    lines = data.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if line.strip() == start.encode()]
    ends = [i for i, line in enumerate(lines) if line.strip() == end.encode()]
    if not starts and not ends: return data
    if len(starts) != 1 or len(ends) != 1 or starts[0] > ends[0]:
        raise ValueError(f'{path}: the markers {start} and {end} are not one pair in order; put the file right by hand')
    if last and any(line.strip() for line in lines[ends[0]+1:]):
        raise ValueError(f'{path}: there is content after {end}; move it above {start}, which must stay the last part of the file')
    return b''.join(lines[:starts[0]] + lines[ends[0]+1:])

def bmad7_shape(folder):
    # How this skill, as BMAD ships it today, lets a review be set. BMAD has changed this between releases, so
    # it is read from the skill's own settings file and never assumed:
    #   ('levels', [codes])       review levels, each with a prompt (bmad-code-review since BMAD 7.3)
    #   ('lenses', {list: [ids]}) two lists of lenses, one picked by workflow.review
    # Anything else is a BMAD this version does not know, and the review is not written.
    try: shipped = tomllib.loads((Path(folder)/'customize.toml').read_bytes().decode('utf-8'))
    except (OSError, ValueError) as error: raise ValueError(f"{Path(folder)/'customize.toml'} cannot be read ({error})")
    workflow = shipped.get('workflow', {}) if isinstance(shipped.get('workflow', {}), dict) else {}
    levels = workflow.get(REVIEW_LEVELS)
    if isinstance(levels, list) and levels:
        codes = [entry.get('code') for entry in levels if isinstance(entry, dict)]
        if len(codes) != len(levels) or not all(isinstance(code, str) and code for code in codes) or len(set(codes)) != len(codes) \
                or not all(isinstance(entry.get('prompt'), str) for entry in levels):
            raise ValueError(f"{Path(folder)/'customize.toml'}: workflow.{REVIEW_LEVELS} is not a list of levels with a code and a prompt each")
        return 'levels', codes
    if all(isinstance(workflow.get(name), list) and workflow.get(name) for name in REVIEW_LISTS):
        return 'lenses', {name: [entry['id'] for entry in workflow[name] if isinstance(entry, dict) and isinstance(entry.get('id'), str)]
                          for name in REVIEW_LISTS}
    keys = ', '.join(sorted(key for key in workflow if 'review' in key or 'lens' in key)) or 'none'
    raise ValueError(f"BMAD's settings for {Path(folder).name} are not ones this version of agentic-flow knows how to put the review "
                     f"into (review settings found: {keys}). Nothing was written. Update agentic-flow (afp update)")

def bmad7_shipped_ids(folder):
    # The lens ids BMAD ships for a skill of the lenses shape, by list.
    kind, found = bmad7_shape(folder)
    return found if kind == 'lenses' else {name: [] for name in REVIEW_LISTS}

def _toml(text):
    # A TOML basic string. JSON's escapes are TOML's, except that TOML has no surrogate pairs: keep other scripts as they are.
    return json.dumps(text, ensure_ascii=False)

def bmad7_block(shape, newline='\n'):
    kind, found = shape
    if kind == 'levels':
        # Every level BMAD ships runs the review, so no choice of level at run time goes round it.
        lines = [B7_START, '# Written by agentic-flow init. The mandatory independent review: every review level runs it.']
        for code in found:
            lines += [f'[[workflow.{REVIEW_LEVELS}]]', f'code = {_toml(code)}', f'description = {_toml(REVIEW_NAME)}',
                      f'prompt = {_toml(review_recipe())}', 'model = ""', '']
        return newline.join(lines[:-1] + [B7_END, ''])
    lines = [B7_START, '# Written by agentic-flow init. The mandatory independent review; the built-in lenses are folded into it.']
    for name in REVIEW_LISTS:
        for lens in found[name]: lines += [f'[[workflow.{name}]]', f'id = {_toml(lens)}', 'instruction = ""', '']
        lines += [f'[[workflow.{name}]]', f'id = {_toml(REVIEW_ID)}', f'name = {_toml(REVIEW_NAME)}',
                  f'instruction = {_toml(review_recipe())}', '']
    return newline.join(lines[:-1] + [B7_END, ''])

def bmad7_team_file(project, skill, folder):
    # (path, the bytes there now or None, the bytes to write). Raises, before anything is written, when the team's
    # file is not one this command may add its block to; the team puts it right, the command never rewrites it.
    project = Path(project); path = project/'_bmad/custom'/f'{skill}.toml'
    for part in (project/'_bmad', project/'_bmad/custom', path):
        if part.is_symlink(): raise ValueError(f'{part} is a symlink: the review is not written through a link')
    if os.path.lexists(path) and not path.is_file(): raise ValueError(f'{path} is not a regular file')
    old = path.read_bytes() if path.is_file() else None
    data = old or b''; mark = b'\xef\xbb\xbf' if data.startswith(b'\xef\xbb\xbf') else b''
    body = data[len(mark):]
    try: body.decode('utf-8')
    except ValueError: raise ValueError(f'{path} is not UTF-8')
    body = _without_block(_without_block(body, B7_START, B7_END, path, True), B6_START, B6_END, path, False)
    try: team = tomllib.loads(body.decode('utf-8'))
    except ValueError as error: raise ValueError(f'{path} is not valid TOML ({error})')
    shape = bmad7_shape(folder); kind, found = shape
    theirs = team.get('workflow', {}) if isinstance(team.get('workflow', {}), dict) else {}
    if kind == 'levels':
        for entry in (theirs.get(REVIEW_LEVELS, []) if isinstance(theirs.get(REVIEW_LEVELS, []), list) else []):
            code = entry.get('code') if isinstance(entry, dict) else None
            if code in found:
                raise ValueError(f"{path} has its own entry for the review level {code!r} in workflow.{REVIEW_LEVELS}. That level is the "
                                 "mandatory review's to set: remove the entry, then run this again")
        tables = f'[[workflow.{REVIEW_LEVELS}]] tables'
    else:
        reserved = {REVIEW_ID} | {lens for name in REVIEW_LISTS for lens in found[name]}   # in either list, whichever it ships in
        for name in REVIEW_LISTS:
            entries = theirs.get(name, [])
            for entry in (entries if isinstance(entries, list) else []):
                lens = entry.get('id') if isinstance(entry, dict) else None
                if lens in reserved:
                    raise ValueError(f"{path} has its own entry for the lens {lens!r} in workflow.{name}. That lens is the mandatory "
                                     "review's to set: remove the entry, then run this again")
        tables = '[[workflow.quick_lenses]] and [[workflow.thorough_lenses]] tables'
    newline = '\r\n' if b'\r\n' in body else '\n'
    lines = body.splitlines(keepends=True)
    while lines and not lines[-1].strip(): lines.pop()   # whole blank lines at the end only: the team's last line keeps every byte
    kept = b''.join(lines)
    join = (b'' if kept.endswith(b'\n') else newline.encode()) + newline.encode() if kept else b''
    fresh = mark + kept + join + bmad7_block(shape, newline).encode()
    try: tomllib.loads(fresh[len(mark):].decode('utf-8'))
    except ValueError as error:
        raise ValueError(f'{path}: the review cannot be added as {tables} '
                         f'after what the file holds ({error}). Write those lists as tables, not inline, then run this again')
    return path, old, fresh

def _resolver(project, folder, *flags):
    # BMAD's own resolver for one skill, as (exit code, parsed output or None, what went wrong or None).
    command = [sys.executable, str(Path(project)/RESOLVER), '--skill', str(folder), '--project-root', str(project), *flags]
    try: done = subprocess.run(command, cwd=project, capture_output=True, timeout=RESOLVER_SECONDS,
                               env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
    except subprocess.TimeoutExpired: return None, None, f"BMAD's resolver did not finish in {RESOLVER_SECONDS} seconds"
    except OSError as error: return None, None, f"BMAD's resolver could not be run ({error.strerror or error})"
    try: output = json.loads(done.stdout.decode('utf-8'))
    except ValueError:
        said = done.stderr.decode('utf-8', 'replace').strip().splitlines()
        return done.returncode, None, f"BMAD's resolver gave no result (exit {done.returncode}" + (f': {said[-1]}' if said else '') + ')'
    return done.returncode, output, None

def bmad7_effective(project, skill, folder):
    # (problems, files BMAD's check read). No problems: the review is effective for this skill, by BMAD's own merge.
    problems = []; files = []
    code, check, wrong = _resolver(project, folder, '--check')
    if wrong: problems.append(wrong)
    elif not isinstance(check, dict) or check.get('ok') is not True or code != 0:
        errors = check.get('errors', []) if isinstance(check, dict) else []
        for error in (errors if isinstance(errors, list) else []):
            if not isinstance(error, dict): problems.append(f"BMAD's check: {error}"); continue
            where = ', '.join(f'{key} {error[key]}' for key in ('file', 'key') if error.get(key) and str(error[key]) not in str(error.get('message')))
            problems.append(f"BMAD's check: {error.get('message')}" + (f' ({where})' if where else ''))
        if not problems: problems.append(f"BMAD's check did not pass (exit {code})")
    if isinstance(check, dict) and isinstance(check.get('checked_files'), list): files = [str(f) for f in check['checked_files']]
    code, merged, wrong = _resolver(project, folder)
    if wrong: return problems + [wrong], files
    workflow = merged.get('workflow') if isinstance(merged, dict) else None
    if code != 0 or not isinstance(workflow, dict): return problems + [f"BMAD's resolver gave no workflow settings (exit {code})"], files
    kind, found = bmad7_shape(folder); recipe = review_recipe()
    if kind == 'levels':
        entries = workflow.get(REVIEW_LEVELS); entries = entries if isinstance(entries, list) else []
        active = []
        for entry in entries:
            # BMAD's renderer needs every field of a level to be text; anything else halts the skill before a review runs.
            if not isinstance(entry, dict) or not all(isinstance(value, str) for value in entry.values()):
                problems.append(f'workflow.{REVIEW_LEVELS} holds an entry that is not a level with text fields only'); continue
            if not entry.get('prompt', '').strip(): continue          # switched off: BMAD never runs it
            active.append(entry.get('code'))
            if entry.get('prompt') != recipe:
                problems.append(f"workflow.{REVIEW_LEVELS}: the level {entry.get('code')!r} runs something other than the review")
            elif entry.get('model', '').strip():                       # the review chooses its own reviewer
                problems.append(f"workflow.{REVIEW_LEVELS}: the level {entry.get('code')!r} names a model ({entry.get('model')!r}); the review runs its own reviewer")
        for code in found:
            if active.count(code) != 1: problems.append(f'workflow.{REVIEW_LEVELS}: the level {code!r} is active {active.count(code)} times, not once')
        if not isinstance(workflow.get('review_model', ''), str) or workflow.get('review_model', '').strip():
            problems.append(f"workflow.review_model is {workflow.get('review_model')!r}; it must be empty, because the review runs its own reviewer")
        review = workflow.get('review')
        # BMAD maps quick and thorough for bmad-code-review only; the other skills want a level's own code.
        chosen = {'quick': 'medium', 'thorough': 'high'}.get(review, review) if skill == REVIEW_REVIEWER and isinstance(review, str) else review
        if not isinstance(chosen, str) or chosen not in active:
            problems.append(f"workflow.review is {review!r}, which is not an active review level ({', '.join(map(str, active)) or 'none'})")
        return problems, files
    allowed = ('quick', 'thorough', 'auto') if skill in REVIEW_BUILDERS else ('quick', 'thorough')
    if not isinstance(workflow.get('review'), str) or workflow.get('review') not in allowed:
        problems.append(f"workflow.review is {workflow.get('review')!r}; it must be one of {', '.join(allowed)}")
    ids = found
    for name in REVIEW_LISTS:
        entries = workflow.get(name); entries = entries if isinstance(entries, list) else []
        ours = [entry for entry in entries if isinstance(entry, dict) and entry.get('id') == REVIEW_ID]
        if len(ours) != 1: problems.append(f'workflow.{name} holds the review lens {REVIEW_ID} {len(ours)} times, not once')
        elif ours[0].get('instruction') != recipe: problems.append(f'workflow.{name}: the review lens {REVIEW_ID} does not have the review as its instruction')
        elif 'when' in ours[0]: problems.append(f'workflow.{name}: the review lens {REVIEW_ID} has a `when` condition')
        for entry in entries:
            if isinstance(entry, dict) and entry.get('id') in ids[name] and entry.get('instruction') != '':
                problems.append(f"workflow.{name}: the built-in lens {entry.get('id')} is switched on again")
    return problems, files

def _put(path, data, mode=0o644):
    # A whole file or none: written to a new file of this call's own beside its place, and moved there.
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=f'.{path.name}.', suffix='.tmp')
    try:
        try:
            while data: data = data[os.write(handle, data):]
            os.fchmod(handle, mode)
        finally: os.close(handle)
        os.replace(name, path)
    finally:
        if os.path.lexists(name): os.unlink(name)

def bmad7_copies_agree(project, skill):
    # A skill installed as real files in both skill folders is one skill only if both copies ship the same
    # settings: the block is written from one of them, and the other must not hold a level or lens it lacks.
    project = Path(project); seen = []
    for folder in ('.agents/skills', '.claude/skills'):
        path = project/folder/skill; shipped = path/'customize.toml'
        if _is_real_skill(path) and shipped.is_file() and not shipped.is_symlink(): seen.append(shipped)
    if len(seen) == 2 and seen[0].read_bytes() != seen[1].read_bytes():
        raise ValueError(f"{skill} is installed twice with different settings ({seen[0]} and {seen[1]}). The review cannot be "
                         "written for both from one file: reinstall the skill so the two copies match, then run this again")

def bmad7_review_skills(project):
    # The skills of this project the review is written into: every installed one that runs a review of its own.
    return tuple(skill for skill in (*REVIEW_BUILDERS, REVIEW_REVIEWER) if bmad7_skill_folder(project, skill) is not None)

def bmad7_unmanaged(project):
    # Installed BMAD skills that have review settings of a shape this version knows, and that the review is not
    # written into. BMAD adds skills between releases; one that reviews on its own would be a way round.
    project = Path(project); known = (*REVIEW_BUILDERS, REVIEW_REVIEWER); found = set()
    for folder in ('.agents/skills', '.claude/skills'):
        try: names = sorted(os.listdir(project/folder))
        except OSError: continue
        for name in names:
            path = project/folder/name
            if name in known or not name.startswith('bmad') or not _is_real_skill(path) or not (path/'customize.toml').is_file(): continue
            try: bmad7_shape(path); found.add(name)
            except ValueError:
                # Not a shape this version knows. If it still has review settings, that is exactly the skill to name.
                try: flow = tomllib.loads((path/'customize.toml').read_bytes().decode('utf-8')).get('workflow', {})
                except (OSError, ValueError): continue
                # A build skill's gate: a `review` choice, lens lists, or a table of review levels under another name.
                # (bmad-review, the general document reviewer, has only review_guidance and its own lenses: not a gate.)
                tables = lambda value: isinstance(value, list) and bool(value) and all(isinstance(row, dict) for row in value)
                if isinstance(flow, dict) and any(key == 'review' or key.endswith('_lenses') or (key.startswith('review_') and tables(value))
                                                  for key, value in flow.items()):
                    found.add(name)
    return sorted(found)

def bmad7_review(project, writer, skills=None):
    # Writes the block into each skill's team file, then asks BMAD's resolver whether the review is effective.
    # If it is not, or anything fails on the way, every file is put back as it was and this raises.
    project = Path(project); skills = bmad7_review_skills(project) if skills is None else skills
    for skill in skills: bmad7_copies_agree(project, skill)
    plans = [(skill, bmad7_skill_folder(project, skill)) for skill in skills]
    plans = [(skill, folder, *bmad7_team_file(project, skill, folder)) for skill, folder in plans]   # refusals: before any write
    custom = project/'_bmad/custom'; made = not os.path.lexists(custom)
    modes = {path: stat.S_IMODE(os.stat(path).st_mode) for _, _, path, old, _ in plans if old is not None}
    def back():
        for _, _, path, old, _ in plans:
            if old is None:
                if os.path.lexists(path): os.unlink(path)
            elif not path.is_file() or path.read_bytes() != old: _put(path, old, modes[path])
        if made and custom.is_dir() and not os.listdir(custom): os.rmdir(custom)
    kept = len(writer.changes); copies = []
    try:
        custom.mkdir(exist_ok=True)
        for _, _, path, old, fresh in plans:
            if old != fresh: _put(path, fresh, modes.get(path, 0o644))
        wrong = []; read = []
        for skill, folder, path, _, _ in plans:
            problems, files = bmad7_effective(project, skill, folder)
            read += [f for f in files if f not in read]
            wrong += [f'{skill}: {problem}' for problem in problems]
        if wrong:
            if not read:   # the check did not get as far as naming what it read: the files there are for these skills
                names = ['rules.toml', 'rules.user.toml'] + [f'{skill}{end}' for skill, *_ in plans for end in ('.toml', '.user.toml')]
                read = [str(custom/name) for name in names if (custom/name).is_file()]
            raise ValueError(f"The independent review is not effective in {project}, so nothing was written there. "
                             + '; '.join(wrong) + '. Files to look at: ' + (', '.join(read) or 'none found') + '. Put it right, then run this again')
        # Effective. Now on the record, as Writer.write keeps it: the earlier bytes in the backup folder, one entry a file.
        for _, _, path, old, fresh in plans:
            if old == fresh: continue
            entry = {'path': str(path), 'existed': old is not None}
            if old is not None:
                copy = writer.backup/path.as_posix().lstrip('/')
                copy.parent.mkdir(parents=True, exist_ok=True); copies.append(copy)
                copy.write_bytes(old); entry['backup'] = str(copy)
            entry['sha256'] = hashlib.sha256(fresh).hexdigest(); writer.changes.append(entry)
    except BaseException:   # any failure, to the last step: the project and the record are as they were
        del writer.changes[kept:]
        for copy in copies:
            if os.path.lexists(copy): os.unlink(copy)
        back(); raise

BMAD7_SOURCE = 'bmad-code-org/bmad-method'

def bmad_generation(project):
    # 7 when the project's skills-lock.json says its `bmad` skill comes from BMAD's own repository (BMAD 7's
    # installer writes that), else 6. A lock that is there and cannot be relied on raises: the version is then unknown.
    path = Path(project)/'skills-lock.json'
    if not os.path.lexists(path): return 6
    unknown = "this project's BMAD version cannot be told"
    if path.is_symlink() or not path.is_file(): raise ValueError(f'{path} is not a regular file: {unknown}')
    def not_json(text): raise ValueError(f'{text} is not JSON')   # Python's reader would let NaN and Infinity through
    try: lock = json.loads(path.read_bytes().decode('utf-8'), parse_constant=not_json)
    except (OSError, ValueError, RecursionError) as error: raise ValueError(f'{path} cannot be read as JSON ({error}): {unknown}')
    if not isinstance(lock, dict): raise ValueError(f'{path} does not hold a JSON object: {unknown}')
    skills = lock.get('skills'); bmad = skills.get('bmad') if isinstance(skills, dict) else None
    source = bmad.get('source') if isinstance(bmad, dict) else None
    if not isinstance(source, str): return 6
    name = source.strip().casefold()
    for prefix in ('https://github.com/', 'git@github.com:'):   # at most one, and only these
        if name.startswith(prefix): name = name[len(prefix):]; break
    if name.endswith('.git'): name = name[:-4]
    return 7 if name == BMAD7_SOURCE else 6

def customize(project, skill, writer):
    if bmad_generation(project) == 7:   # BMAD 7 halts a skill on a key it does not declare, and review_layers is one
        missing = bmad7_missing(project)
        if missing:
            raise ValueError(f"{project} is a BMAD 7 project that is not ready for the review ({'; '.join(missing)}): "
                             'writing the review into its configuration is not supported yet in that state')
        return bmad7_review(project, writer, (skill,))
    path=project/'_bmad/custom'/f'{skill}.toml'
    text=read(path)
    # Keep pre-existing customization tables verbatim; append/replace managed block.
    a='# executable-workflow:start'; b='# executable-workflow:end'
    text=re.sub(re.escape(a)+r'.*?'+re.escape(b),'',text,flags=re.S).rstrip()
    # Append keyed review layers in their own tables. Same-ID entries already present
    # are handled separately by the global policy rather than destroying team recipes.
    doc=tomllib.loads(text) if text else {}
    # Replace a pre-existing managed layer, even if it was disabled or conditional.
    if any(x.get('id')=='executable-codex-qa' for x in doc.get('workflow',{}).get('review_layers',[])):
        parsed=tomlkit.parse(text)
        layers=parsed['workflow']['review_layers']
        for i in range(len(layers)-1,-1,-1):
            if layers[i].get('id')=='executable-codex-qa':del layers[i]
        # An emptied list is written as `review_layers = []`, which the tables appended below cannot extend.
        if not len(layers): del parsed['workflow']['review_layers']
        text=tomlkit.dumps(parsed).rstrip()
        doc=tomllib.loads(text)
    ids={x.get('id') for x in doc.get('workflow',{}).get('review_layers',[])}
    disabled=['blind-hunter','edge-case-hunter','verification-gap',
              'intent-alignment' if skill=='bmad-build-auto' else 'acceptance-auditor']
    block=[a]
    for layer in disabled:
        if layer not in ids:
            block += ['[[workflow.review_layers]]',f'id = "{layer}"','instruction = ""','']
    recipe=review_recipe()
    if 'executable-codex-qa' not in ids:
        block += ['[[workflow.review_layers]]','id = "executable-codex-qa"',
                  'name = "Independent Codex/Astra QA"',f'instruction = {json.dumps(recipe)}']
    block += [b]
    writer.write(path,text+'\n\n'+'\n'.join(block)+'\n')
    # Personal customization is the last layer. Preserve its other settings but
    # keep this explicitly mandatory review present and unconditional.
    personal=path.with_name(f'{skill}.user.toml')
    if personal.exists():
        parsed=tomlkit.parse(personal.read_text())
        if 'workflow' not in parsed:parsed['workflow']=tomlkit.table()
        if 'review_layers' not in parsed['workflow']:parsed['workflow']['review_layers']=tomlkit.aot()
        layers=parsed['workflow']['review_layers']
        for i in range(len(layers)-1,-1,-1):
            if layers[i].get('id')=='executable-codex-qa':del layers[i]
        layer=tomlkit.table();layer['id']='executable-codex-qa'
        layer['name']='Independent Codex/Astra QA';layer['instruction']=recipe
        layers.append(layer)
        writer.write(personal,tomlkit.dumps(parsed))
    effective={}
    for source in [path,personal]:
        if source.exists():
            for layer in tomllib.loads(source.read_text()).get('workflow',{}).get('review_layers',[]):
                effective[layer.get('id')]=layer
    gate=effective.get('executable-codex-qa',{})
    if gate.get('instruction')!=recipe or gate.get('when'):
        raise ValueError(f'Mandatory Codex QA is not effective for {project}/{skill}')

def configure_loop(project, writer, dev=None):
    profile = f'''name = "executable-review"
binary = "node"
launch_args = [{json.dumps(str(ROOT/'terminal/loop-review.cjs'))}]
prompt_template = "Use the ${{skill}} skill now: {{args}}"
bypass_args = []
usage_parser = "none"
skill_tree = ".agents/skills"
first_run_note = "Executable reviewer routes Codex first, Claude fallback; native trust and approvals remain required."
[hooks]
dialect = "claude-settings-json"
config_path = ".claude/settings.json"
events = {{ SessionStart = "SessionStart", Stop = "Stop" }}
'''
    writer.write(Path(project)/'.bmad-loop/profiles/executable-review.toml', profile)

    path=project/'.bmad-loop/policy.toml'; text=read(path)
    doc=tomllib.loads(text) if text else {}
    adapter=doc.get('adapter',{})
    base=adapter.get('name','claude')
    original=adapter.get('dev',{}).get('name',base)
    def safe_args(client):
        return ['--permission-mode','default'] if client=='claude' else ['--sandbox','workspace-write','--ask-for-approval','on-request']
    changes=[('review','enabled',True),('review','trigger','always'),
      ('review','on_timeout','defer'),('limits','max_review_cycles',3),
      ('adapter.review','name','executable-review'),('adapter.review','model','gpt-6-astra'),
      ('adapter.review','extra_args',[])]
    if 'name' not in adapter:changes.append(('adapter','name',base))
    if 'extra_args' not in adapter and base in ['claude','codex']:
        changes.append(('adapter','extra_args',safe_args(base)))
    if dev:
        changes.append(('adapter.dev','name',dev))
        if dev!=original:
            changes += [('adapter.dev','model',''),('adapter.dev','extra_args',safe_args(dev))]
    # When changing nothing about the developer, its model, profile flags, and
    # effective per-stage configuration stay exactly as the project defined them.
    for section,key,value in changes: text=set_toml(text,section,key,value)
    tomllib.loads(text)
    writer.write(path,text)

def init(project, writer, dev=None):
    project=Path(project).expanduser().resolve()
    if not project.is_dir(): raise ValueError(f'Project does not exist: {project}')
    # Before anything is read or written: which BMAD the project holds. A damaged lock stops here.
    seven=bmad_generation(project)==7
    # A hook file that cannot be read stops here too, not after the project's other files have been written.
    try: json.loads(read(project/'.codex/hooks.json') or '{}')
    except ValueError as error: raise ValueError(f"{project/'.codex/hooks.json'} is not valid JSON ({error}); nothing was changed") from None
    if seven:
        missing=bmad7_missing(project)
        if missing:
            print(f"{project} is a BMAD 7 project: its BMAD files were left as they are, and the independent review "
                  f"is not yet configured in it by this command ({'; '.join(missing)})",flush=True)
        else:
            # First of all, and all or nothing: if BMAD's resolver does not find the review effective this raises
            # with the project as it was, before any other file is written.
            bmad7_review(project,writer);configured=bmad7_review_skills(project)
            print(f"{project} is a BMAD 7 project: the independent review is configured in its team files for "
                  f"{' and '.join(configured)}, and checked by BMAD's resolver",flush=True)
            unmanaged=bmad7_unmanaged(project)
            if unmanaged:
                print(f"NOT COVERED: {', '.join(unmanaged)} in {project} also {'has' if len(unmanaged)==1 else 'have'} review settings, and the "
                      "independent review is not written there. This version of agentic-flow does not know "
                      f"{'that skill' if len(unmanaged)==1 else 'those skills'}: update agentic-flow (afp update)",flush=True)
    # A skill folder that is a link or blocked: link no skills there, and say so before anything is written.
    blocked=skill_folder_block(project)
    if blocked: print(f'{blocked} is a symlink or not a folder: no skills were linked in {project}',flush=True)
    if not seven:
        legacy=legacy_configs(project) if not (project/'_bmad/config.toml').exists() else {}
        # Validate and preserve legacy values before adding a new central config.
        migrate_legacy(project,legacy,writer)
    # Existing instructions remain intact, with an explicit adoption override.
    instructions(project/'AGENTS.md',writer)
    instructions(project/'CLAUDE.md',writer)
    # Existing BMAD installation and customization files are never replaced.
    # Missing scaffold files come from the pinned ExecutableOS baseline, with identity adapted.
    # A BMAD 7 project has its own installer's files: none of the BMAD 6 scaffold goes in.
    for source in ([] if seven else (ROOT/'baseline/_bmad').rglob('*')):
        if not source.is_file() or '__pycache__' in source.parts: continue
        relative=source.relative_to(ROOT/'baseline')
        target=project/relative
        if target.exists(): continue
        text=source.read_text().replace('executable-os',project.name)
        # The installation is shared with both coding clients.
        if relative.as_posix().endswith('/manifest.yaml'):
            text=text.replace('  - claude-code','  - claude-code\n  - codex')
        writer.write(target,text)
    classified=None if blocked else classify_skills(project)
    unread=[error for data in (classified or {}).values() for error in data['errors']]
    if blocked: pass
    elif unread:
        # Whether the project has BMAD skills of its own cannot be told, so nothing is linked.
        print(f'{unread[0]}: the skill folders could not be read, so no skills were linked in {project}',flush=True)
    elif project_owns_bmad(project,classified):
        # The project's own set is complete: nothing of the workflow's is linked in, and nothing there
        # is changed. A real Claude skill Codex cannot see gets a relative link, which can be committed.
        for name in classified['.claude/skills']['entries']['real']:   # free there: nothing of that name at all
            writer.link_text(project/'.agents/skills'/name,f'../../.claude/skills/{name}')
    else:
        roots=install_roots()
        for skill in (ROOT/'skills').iterdir():
            if not (skill/'SKILL.md').is_file(): continue
            if seven and skill.name.startswith('bmad-'): continue   # BMAD 6's; neither made nor repointed there
            # Through the install link when it names this checkout, so a later move only repoints it.
            install=install_link()
            stable=install/'skills'/skill.name if install.is_symlink() and install.resolve()==ROOT.resolve() else skill
            own_link(project/'.claude/skills'/skill.name,stable,writer)
            own_link(project/'.agents/skills'/skill.name,stable,writer)
        # Expose project-specific Claude additions to Codex as well.
        own=project/'.claude/skills'
        for skill in ((sorted(own.iterdir()) if own.is_dir() else []) if seven else own.iterdir()):
            # In a BMAD 7 project a link an earlier init left to a BMAD 6 skill stays, and gets no twin.
            if seven and skill.name.startswith('bmad-') and skill.is_symlink() and _inside(link_target(skill),roots): continue
            if (skill/'SKILL.md').is_file(): writer.link(project/'.agents/skills'/skill.name,skill)
    writer.write(project/'.bmad-loop/bmad_loop_hook.py',(ROOT/'relay.py').read_bytes())
    command='python3 '+shlex.quote(str(project/'.bmad-loop/bmad_loop_hook.py'))
    merge_hooks(project/'.claude/settings.json',command,writer,True)
    merge_hooks(project/'.codex/hooks.json',command,writer,True)
    configure_loop(project,writer,dev)
    if not seven:
        for skill in ['bmad-build-auto','bmad-code-review']:customize(project,skill,writer)
    # Existing bmad-align drivers use this entrypoint; retain their interface.
    old=project/'.bmad-align/qa-runner.cjs'
    if old.exists():
        writer.write(old, f"#!/usr/bin/env node\nconst qa = require({json.dumps(str(ROOT/'qa-runner.cjs'))});\nmodule.exports=qa;\nif(require.main===module) process.exitCode=qa.main();\n")
    settings_file=project/'.executable-workflow.json'
    if not settings_file.exists():settings_file=project/'.agentic-flow.json'
    writer.write(settings_file,json.dumps({
      'version':1,'baseline':"BMAD 7 (the project's own install; see skills-lock.json)" if seven else 'ExecutableOS BMAD 6.11.0 / bmad-loop 0.11.0',
      'shared_root':str(ROOT),'developer':'either','reviewer':'codex-then-claude',
      'review_model':'gpt-6-astra','status_authority':'local-first',
      'historical_state_migrated':False},indent=2)+'\n')

def codex_model(tier):
    # The newest version of a Codex tier this machine has seen listed (codex-models.cjs); the named
    # version when Node or the saved list is missing.
    fallback={'astra':'gpt-6.3-astra','sol':'gpt-6.2-sol','luna':'gpt-6-luna'}[tier]
    try:
        out=subprocess.run(['node',str(ROOT/'codex-models.cjs'),tier],capture_output=True,text=True,timeout=20).stdout
        value=json.loads(out)['resolved'][tier]
        return value if re.fullmatch(r'[A-Za-z0-9._:-]{1,64}',value) else fallback
    except Exception:
        return fallback

def globals_setup(writer):
    # Stable install path that hooks, POLICY.md and skills refer to; links to wherever this repo is.
    install=install_link();old=old_install_link()
    # A machine with no state folder yet starts on the new name; one that has the earlier folder keeps it.
    if not state_home().exists(): (HOME/'.local/state/agentic-flow').mkdir(parents=True,exist_ok=True)
    previous=[link_target(l) for l in (install,old) if l.is_symlink()]
    point_install_link(install,writer)
    # The earlier name stays as a second link, unless a folder of the owner's is in its place.
    if old.is_symlink() or not old.exists(): point_install_link(old,writer)
    record_install_root(writer,previous)
    link=install
    # A real folder at the install path is the user's and may be anything: point straight at this
    # checkout instead of through it.
    if not (install.is_symlink() and install.resolve()==ROOT.resolve()): install=ROOT
    for path in [HOME/'.claude/CLAUDE.md',HOME/'.codex/AGENTS.md']: instructions(path,writer)
    # Global skills and hooks go through the install link, so moving the checkout only needs
    # that one link repointed.
    retired=machine_state()=='retired'   # then BMAD's skills are each project's own: none is linked, none repointed
    for skill in (ROOT/'skills').iterdir():
        if not (skill/'SKILL.md').is_file():continue
        if retired and skill.name.startswith('bmad-'):continue
        own_link(HOME/'.claude/skills'/skill.name,install/'skills'/skill.name,writer)
        own_link(HOME/'.agents/skills'/skill.name,install/'skills'/skill.name,writer)
    command='python3 '+shlex.quote(str(install/'session_hook.py'))
    merge_hooks(HOME/'.claude/settings.json',command,writer)
    merge_hooks(HOME/'.codex/hooks.json',command,writer)
    path=HOME/'.codex/config.toml'; text=read(path)
    original=tomllib.loads(text)
    fallbacks=list(original.get('project_doc_fallback_filenames',[]))
    if 'CLAUDE.md' not in fallbacks:fallbacks.append('CLAUDE.md')
    for key,value in [('model',codex_model('sol')),('model_reasoning_effort','high'),
                      ('project_doc_fallback_filenames',fallbacks),
                      ('project_doc_max_bytes',max(65536,original.get('project_doc_max_bytes',0)))]:
        text=set_toml(text,'',key,value)
    doc=tomllib.loads(text)
    if 'posthog' not in doc.get('mcp_servers',{}):
        text=set_toml(text,'mcp_servers.posthog','url','https://mcp.posthog.com/mcp')
    tomllib.loads(text);writer.write(path,text)
    for source in (ROOT/'imported-agents').glob('*.toml'):
        writer.write(HOME/'.codex/agents'/source.name,source.read_bytes())
    for source in (ROOT/'imported-skills').glob('*'):
        if (source/'SKILL.md').is_file():
            own_link(HOME/'.agents/skills'/source.name,install/'imported-skills'/source.name,writer)
    # Runs through the install link; if the checkout moved, that link is broken and the command
    # says how to repair it rather than failing with a missing file.
    target=shlex.quote(str(install/'manage.py'))
    # `agentic-flow` is the command; the earlier name is the same script, for repositories that call it.
    for name in ('agentic-flow','executable-workflow'):
        wrapper=(f'#!/bin/sh\nif [ -f {target} ]; then exec python3 {target} "$@"; fi\n'
                 f'echo "{name}: {link} no longer reaches the checkout (it moved?)." >&2\n'
                 'echo "Repair: python3 <new checkout>/manage.py globals" >&2\nexit 1\n')
        writer.write(HOME/'.local/bin'/name,wrapper)
        (HOME/'.local/bin'/name).chmod(0o755)
    launcher = ROOT/'terminal/agent-launcher.sh'
    if launcher.is_file():
        text=launcher.read_text()
        if install!=link:  # a real folder holds the install path: run this checkout directly
            # Single-quoted shell literal, so $, `, \\ and " in the folder name stay as written.
            literal="'"+str(ROOT).replace("'","'\\''")+"'"
            text=text.replace('AGENT_HOME="${EXECUTABLE_WORKFLOW_HOME:-}"',
                              'EW_CHECKOUT='+literal+'\nAGENT_HOME="${EXECUTABLE_WORKFLOW_HOME:-$EW_CHECKOUT}"')
        writer.write(HOME/'.local/bin/agent',text)
        (HOME/'.local/bin/agent').chmod(0o755)


def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='command',required=True)
    for name in ['init','loop']:
        p=sub.add_parser(name);p.add_argument('project');p.add_argument('--dev',choices=['claude','codex'])
    sub.add_parser('globals')
    sub.add_parser('bmad-generation').add_argument('project')
    p=sub.add_parser('apply-estate');p.add_argument('--projects',default=str(ROOT/'projects.json'))
    for name in ['qa','qa-file']:
        p=sub.add_parser(name);p.add_argument('output');p.add_argument('prompt')
    p=sub.add_parser('worktree-cleanup')
    p.add_argument('--apply',action='store_true')
    p.add_argument('--dry-run',action='store_true')
    p.add_argument('--config')
    p=sub.add_parser('skills');skills=p.add_subparsers(dest='action',required=True)
    skills.add_parser('check').add_argument('project')
    p=skills.add_parser('own',allow_abbrev=False);p.add_argument('project')
    p.add_argument('--dry-run',action='store_true');p.add_argument('--drop-workflow-links',action='store_true')
    p.add_argument('--set-aside-temporaries',action='store_true')
    machine=skills.add_parser('machine',allow_abbrev=False).add_subparsers(dest='machine_action',required=True)
    for name in ('check','retire','restore'):
        p=machine.add_parser(name,allow_abbrev=False)
        if name!='restore': p.add_argument('--project',action='append',default=[])
        if name=='retire': p.add_argument('--except',dest='excepts',action='append',default=[]);p.add_argument('--dry-run',action='store_true')
    args=parser.parse_args()
    if args.command=='bmad-generation':   # read-only: 6 or 7 on stdout, or exit 3 with why it cannot be told
        try: print(bmad_generation(args.project),flush=True);return 0
        except ValueError as error: print(error,file=sys.stderr,flush=True);return 3
    if args.command=='skills' and args.action=='machine':
        return skills_machine(args.machine_action,getattr(args,'project',[]),getattr(args,'excepts',[]),getattr(args,'dry_run',False))
    # `check` is read-only: it returns before any writer exists, so it leaves no backup and prints no change count.
    if args.command=='skills' and args.action=='own':
        return skills_own(args.project,args.dry_run,args.drop_workflow_links,args.set_aside_temporaries)
    if args.command=='skills': return skills_check(args.project)
    if args.command=='worktree-cleanup':
        tail=['--apply'] if args.apply and not args.dry_run else ['--dry-run']
        if args.config:tail += ['--config',str(Path(args.config).resolve())]
        return subprocess.run(['node',str(ROOT/'worktree-cleanup.cjs'),*tail]).returncode
    if args.command in ['qa','qa-file']:
        tail=['--prompt-file',str(Path(args.prompt).resolve())] if args.command=='qa-file' else [args.prompt]
        return subprocess.run(['node',str(ROOT/'qa-runner.cjs'),args.output,*tail]).returncode
    w=Writer()
    try:
        if args.command=='globals':globals_setup(w)
        elif args.command=='init':init(args.project,w,args.dev)
        elif args.command=='loop':configure_loop(Path(args.project).resolve(),w,args.dev)
        elif args.command=='apply-estate':
            for item in json.loads(Path(args.projects).read_text()):
                init(estate_path(item['path']),w)
                print(estate_path(item['path']),flush=True)
    except ValueError as error:   # a refusal with its reason, not a crash: say it plainly and exit 3
        print(f'agentic-flow: {error}',file=sys.stderr,flush=True);return 3
    finally:
        print(json.dumps(w.finish()),flush=True)
    return 0

if __name__=='__main__':sys.exit(main())
