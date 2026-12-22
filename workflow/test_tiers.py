#!/usr/bin/env python3
"""Test tiers: decide how much testing a change needs, run only that, keep a receipt.

Tier 0 docs only, 1 small (related tests), 2 medium (affected packages), 3 full suite.
A project describes its paths and commands in .test-tiers.json at its root.
Usage: agentic-flow test-tier [show|run|init|check|report|pr] [--base REF] [--json] [--tier N] [--pr N]
"""
import argparse, fcntl, fnmatch, json, os, re, shlex, subprocess, sys, time, uuid
from pathlib import Path

DEFAULTS = {
    'version': 1,
    # Changes made only of these never need tests.
    'docs': ['*.md', '**/*.md', 'docs/**', 'LICENSE', '.gitignore'],
    # Any of these forces the full suite: they can change behaviour everywhere.
    'full_paths': ['package.json', 'pnpm-lock.yaml', 'pnpm-workspace.yaml', 'package-lock.json', 'yarn.lock',
                   'bun.lock', 'bun.lockb', 'Gemfile', 'Gemfile.lock', 'turbo.json', 'tsconfig*.json',
                   '.github/workflows/**', 'lefthook.yml', '.test-tiers.json', 'Dockerfile*',
                   '**/migrations/**', 'db/migrate/**', 'db/schema.rb', 'config/**', 'infra/**'],
    'full_branches': ['release', 'release/*', 'uat'],
    'package_roots': ['apps/*', 'packages/*'],
    'small_max_files': 8, 'small_max_lines': 300, 'small_max_packages': 1,
    'full_max_files': 40, 'full_max_lines': 2000,
    'max_workers': 4, 'load_wait_minutes': 20,
    'report': 'none',  # or 'commit-status': post the result to the commit on GitHub (uses no Actions minutes)
    # When a command fails: 'off' stop there; 'report' run the failed commands at the merge base too and say
    # which failures are not new (the run still fails); 'allow' the same, and pass if nothing new failed.
    'base_compare': 'off',
    # Commands that make a fresh worktree runnable (install dependencies): used by base_compare and `pr`.
    'worktree_setup': [],
    'commands': {'1': [], '2': [], '3': []},
}
PRESETS = {
    'turbo': {'1': ['pnpm turbo run typecheck lint --filter=...[{base}] --concurrency=2',
                    'pnpm turbo run test --filter=[{base}] --concurrency=2 -- --changed {base} --maxWorkers={max_workers}'],
              '2': ['pnpm turbo run typecheck lint --filter=...[{base}] --concurrency=2',
                    'pnpm turbo run test --filter=...[{base}] --concurrency=2 -- --maxWorkers={max_workers}'],
              '3': ['pnpm turbo run typecheck lint --concurrency=2',
                    'pnpm turbo run test --concurrency=2 -- --maxWorkers={max_workers}']},
    'vitest': {'1': ['{pm} run lint', '{px} vitest run --changed {base} --maxWorkers={max_workers}'],
               '2': ['{pm} run lint', '{px} vitest run --maxWorkers={max_workers}'],
               '3': ['{pm} run lint', '{pm} run build', '{px} vitest run --maxWorkers={max_workers}']},
    'jest': {'1': ['{pm} run lint', '{px} jest --changedSince={base} --maxWorkers={max_workers}'],
             '2': ['{pm} run lint', '{px} jest --maxWorkers={max_workers}'],
             '3': ['{pm} run lint', '{px} jest --maxWorkers={max_workers}']},
    'rails': {'1': ['bin/rubocop {changed:*.rb}', 'bin/rails test {related_tests}'],
              '2': ['bin/rubocop', 'bin/rails test'],
              '3': ['bin/rubocop', 'bin/brakeman --no-pager', 'bin/rails db:test:prepare test', 'bin/rails test:system']},
}

def sh(args, cwd, check=False):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode: raise SystemExit(f"{' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()

def match_anchored(path, pattern):
    """A pattern that starts with / matches from the repository root, one path segment at a time."""
    want = pattern.split('/'); have = path.split('/')
    if want[-1] == '**': return len(have) >= len(want) and all(fnmatch.fnmatch(a, b) for a, b in zip(have, want[:-1]))
    return len(have) == len(want) and all(fnmatch.fnmatch(a, b) for a, b in zip(have, want))

def match(path, patterns):
    name = path.rsplit('/', 1)[-1]
    for p in patterns:
        if p.startswith('/'):
            if match_anchored(path, p[1:]): return p
            continue
        if fnmatch.fnmatch(path, p) or ('/' not in p and fnmatch.fnmatch(name, p)): return p
        if p.endswith('/**') and path.startswith(p[:-2]): return p
        if p.startswith('**/') and fnmatch.fnmatch(path, p[3:]): return p
    return None

def package_of(path, roots):
    parts = path.split('/')
    for root in roots:
        want = root.split('/')
        if len(parts) > len(want) and all(fnmatch.fnmatch(a, b) for a, b in zip(parts, want)):
            return '/'.join(parts[:len(want)])
    return '(root)'

def classify(files, lines, config, branch=''):
    """Return (tier, reasons). files: changed paths; lines: added+deleted line count."""
    c = {**DEFAULTS, **config}
    if not files: return 0, ['no changed files']
    code = [f for f in files if not match(f, c['docs'])]
    if not code: return 0, ['only documentation changed']
    if branch and match(branch, c['full_branches']): return 3, [f'branch {branch} always gets the full suite']
    forced = sorted({f for f in code if match(f, c['full_paths'])})
    if forced: return 3, ['touches full-suite paths: ' + ', '.join(forced[:5]) + (' ...' if len(forced) > 5 else '')]
    if len(code) > c['full_max_files']: return 3, [f"{len(code)} files changed (over {c['full_max_files']})"]
    if lines > c['full_max_lines']: return 3, [f"{lines} lines changed (over {c['full_max_lines']})"]
    packages = sorted({package_of(f, c['package_roots']) for f in code})
    why = []
    if len(code) > c['small_max_files']: why.append(f"{len(code)} files changed (over {c['small_max_files']})")
    if lines > c['small_max_lines']: why.append(f"{lines} lines changed (over {c['small_max_lines']})")
    if len(packages) > c['small_max_packages']: why.append(f"{len(packages)} packages touched: " + ', '.join(packages[:6]))
    if why: return 2, why
    return 1, [f"{len(code)} files, {lines} lines, in {packages[0]}"]

def related_tests(files, root, within=''):
    """Convention-based tests for changed files: Rails (also when the app sits in a subdirectory),
    JS/TS beside the file or in __tests__, and Python test_NAME.py / NAME_test.py anywhere in the repo.
    within: keep only tests under that directory and return them relative to it."""
    found = []; tracked = None
    for f in files:
        p = Path(f); stem = p.stem; cands = []
        if any(x in p.name for x in ('_test.', '_spec.', '.test.', '.spec.')) or (p.suffix == '.py' and p.name.startswith('test_')): cands.append(f)
        if p.suffix == '.rb':
            for part in ('app', 'lib'):
                m = re.match(rf'^(.*/)?{part}/(.+)\.rb$', f)
                if not m: continue
                pre = m.group(1) or ''; rest = m.group(2) if part == 'app' else f'lib/{m.group(2)}'
                cands += [f'{pre}test/{rest}_test.rb', f'{pre}spec/{rest}_spec.rb']
        if p.suffix in ('.ts', '.tsx', '.js', '.jsx', '.mjs'):
            for kind in ('test', 'spec'):
                cands += [str(p.with_name(f'{stem}.{kind}{p.suffix}')), str(p.parent / '__tests__' / f'{stem}.{kind}{p.suffix}')]
        if p.suffix == '.py' and stem != '__init__':
            if tracked is None: tracked = sh(['git', 'ls-files', '*.py'], root).splitlines()
            cands += [t for t in tracked if t.rsplit('/', 1)[-1] in (f'test_{stem}.py', f'{stem}_test.py')]
        found += [c for c in dict.fromkeys(cands) if (Path(root) / c).is_file() and c not in found]
    if within:
        pre = within.rstrip('/') + '/'; found = [c[len(pre):] for c in found if c.startswith(pre)]
    return found

def git_facts(root, base_ref=None, docs=None, rev='HEAD'):
    head = sh(['git', 'rev-parse', rev], root, True)
    branch = sh(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], root) if rev == 'HEAD' else ''
    if not base_ref:
        default = sh(['git', 'symbolic-ref', '--short', 'refs/remotes/origin/HEAD'], root) or 'origin/main'
        base_ref = default
    base = sh(['git', 'merge-base', base_ref, head], root)
    if not base: return {'head': head, 'branch': branch, 'base': '', 'files': None, 'lines': 0}
    files = [f for f in sh(['git', 'diff', '--name-only', base, head], root).splitlines() if f]
    lines = 0
    for row in sh(['git', 'diff', '--numstat', base, head], root).splitlines():
        a, d, name = (row.split('\t') + ['', ''])[:3]
        if not match(name, docs or DEFAULTS['docs']): lines += (int(a) if a.isdigit() else 0) + (int(d) if d.isdigit() else 0)
    return {'head': head, 'branch': branch, 'base': base, 'files': files, 'lines': lines}

def load_config(root, rev=None):
    """The project's settings: as committed at rev when given, else as they stand in the checkout."""
    if rev:
        text = sh(['git', 'show', f'{rev}:.test-tiers.json'], root)
        return json.loads(text) if text else {}
    p = Path(root) / '.test-tiers.json'
    return json.loads(p.read_text()) if p.is_file() else {}

def config_base(root, config):
    """The project's "base" branch (for repos whose pull requests target something other than the default branch)."""
    name = config.get('base')
    if not name: return None
    for ref in (f'origin/{name}', name):
        if sh(['git', 'rev-parse', '--verify', '--quiet', ref], root): return ref
    return None

def decide(root, base_ref=None, force=None, branch=None, rev=None):
    """rev: decide for that commit from its committed settings, without a checkout of it.
    branch: the branch the commit is on, when the checkout cannot tell (a detached test worktree)."""
    config = load_config(root, rev); facts = git_facts(root, base_ref or config_base(root, config), config.get('docs'), rev or 'HEAD')
    if branch: facts['branch'] = branch
    if facts['files'] is None: tier, why = 3, ['no merge base with the default branch: cannot scope, running everything']
    else: tier, why = classify(facts['files'], facts['lines'], config, facts['branch'])
    if force is not None and force > tier: tier, why = force, why + [f'raised to tier {force} by request']
    return {**facts, 'tier': tier, 'reasons': why, 'config': {**DEFAULTS, **config},
            'inputs': {'base_ref': base_ref, 'force': force, 'branch': facts['branch']}}

def receipt_path(root, head):
    # In the shared git dir, so every worktree of the repo sees the same receipts.
    return Path(root) / sh(['git', 'rev-parse', '--git-common-dir'], root) / 'test-receipts' / f'{head}.json'

def read_receipt(root, head):
    p = receipt_path(root, head)
    try: return json.loads(p.read_text())
    except Exception: return None

def expand(command, d, root):
    c = d['config']; files = d['files'] or []
    pm = 'pnpm' if (Path(root) / 'pnpm-lock.yaml').exists() else 'bun' if any((Path(root) / n).exists() for n in ('bun.lock', 'bun.lockb')) else 'yarn' if (Path(root) / 'yarn.lock').exists() else 'npm'
    px = {'pnpm': 'pnpm exec', 'bun': 'bunx', 'yarn': 'yarn', 'npm': 'npx'}[pm]
    out = command.replace('{base}', d['base']).replace('{head}', d['head']).replace('{max_workers}', str(c['max_workers'])).replace('{pm}', pm).replace('{px}', px)
    for m in re.finditer(r'\{related_tests(?::([^}]*))?\}', out):  # {related_tests} or {related_tests:web/}
        tests = related_tests(files, root, m.group(1) or '')
        if not tests: return None
        out = out.replace(m.group(0), ' '.join(shlex.quote(t) for t in tests))
    while '{changed:' in out:
        start = out.index('{changed:'); end = out.index('}', start); pat = out[start + 9:end]
        hit = [f for f in files if fnmatch.fnmatch(f, pat) or fnmatch.fnmatch(f.rsplit('/', 1)[-1], pat)]
        hit = [f for f in hit if (Path(root) / f).is_file()]
        if not hit: return ''
        out = out[:start] + ' '.join(shlex.quote(f) for f in hit) + out[end + 1:]
    return out

LOCK = Path(os.environ.get('TEST_TIER_LOCK', str(Path.home() / '.cache/executable-workflow/heavy.lock')))
_held = None  # the open lock file while this process holds the machine

def lock_file():
    # A plain file held with flock: the kernel keeps it exclusive from the first instant and
    # releases it when the holder exits, so a crashed run never leaves a lock to take over.
    return LOCK.with_name(LOCK.name + '.flock')

def acquire_host(minutes, say):
    """One heavy run on this machine at a time, and none while it is already overloaded."""
    global _held
    cores = os.cpu_count() or 4; deadline = time.time() + minutes * 60; told = False
    path = lock_file(); path.parent.mkdir(parents=True, exist_ok=True)
    while True:
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
        try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            try: holder = json.loads(os.read(fd, 65536) or b'{}')
            except Exception: holder = {}
            os.close(fd)
        else:
            load = os.getloadavg()[0]
            if load <= cores:
                os.ftruncate(fd, 0); os.write(fd, json.dumps({'pid': os.getpid(), 'cwd': os.getcwd(), 'since': time.strftime('%F %T')}).encode())
                _held = fd; return True
            os.close(fd); holder = {'cwd': f'load {load:.0f} on {cores} cores'}
        if time.time() > deadline: return False
        if not told: say(f"waiting for the machine: {holder.get('cwd', 'another heavy run')}"); told = True
        time.sleep(15)

def release_host():
    global _held
    if _held is None: return
    try: os.ftruncate(_held, 0)
    except OSError: pass
    os.close(_held); _held = None

def remote_slug(url):
    """(host, owner/repo) from a git remote URL, without any credentials it carries."""
    m = re.match(r'^(?:[a-z+]+://)?(?:[^@/]*@)?([^:/]+)[:/](?:\d+/)?(.+?)(?:\.git)?/?$', url.strip())
    return (m.group(1), m.group(2)) if m else (None, None)

def report_status(root, head, attempts=1, wait=0):
    """Post the receipt for a commit as a commit status (no Actions minutes), on github.com or a GitHub
    Enterprise host that `gh` is signed in to. A pre-push hook runs before the commit exists on the
    server, so the first try can fail: retry."""
    r = read_receipt(root, head)
    host, slug = remote_slug(sh(['git', 'remote', 'get-url', 'origin'], root))
    if not r or r.get('reported') or not slug: return bool(r and r.get('reported'))
    known = r.get('base_failures', 0)
    text = f'tier {r["tier"]} {"passed" if r["ok"] else "failed"} locally' + (f', {known} failing at base too' if known else '') + f', {r.get("at", "")}'
    where = [] if host == 'github.com' else ['--hostname', host]
    for i in range(attempts):
        if wait: time.sleep(wait)
        done = subprocess.run(['gh', 'api', *where, f'repos/{slug}/statuses/{head}', '-f', f'state={"success" if r["ok"] else "failure"}',
                               '-f', 'context=local-tests', '-f', f'description={text[:140]}'],
                              cwd=root, capture_output=True).returncode == 0
        if done:
            r['reported'] = True; receipt_path(root, head).write_text(json.dumps(r, indent=1)); return True
    return False

def temp_worktree(root, sha, name, setup, env, say):
    """A detached worktree of sha inside the shared git dir, made runnable with the project's setup commands."""
    # A name of its own for every invocation: two runs (two checks of one pull request, say) never
    # share a checkout, and each removes only the one it made.
    wt = (Path(root) / sh(['git', 'rev-parse', '--git-common-dir'], root) / 'test-tier-worktrees' / f'{name}-{os.getpid()}-{uuid.uuid4().hex[:8]}').resolve()
    made = subprocess.run(['git', 'worktree', 'add', '--detach', str(wt), sha], cwd=root, capture_output=True, text=True)
    if made.returncode: say(f'could not make a worktree of {sha[:9]}: {made.stderr.strip()}'); return None
    for c in setup:
        say(f'({name}) $ {c}')
        if subprocess.run(c, shell=True, cwd=wt, env=env).returncode:
            say(f'worktree setup failed: {c}'); drop_worktree(root, wt); return None
    return wt

def drop_worktree(root, wt):
    # Only this worktree: never `git worktree prune`, which would also drop the registration of
    # someone else's worktree that is briefly missing (an unmounted volume, a checkout being moved).
    subprocess.run(['git', 'worktree', 'remove', '--force', str(wt)], cwd=root, capture_output=True)

def pair(command):
    """A command is a string, or {"run": ..., "at_base": ...} when the base run needs a different form
    (for example a filter that is empty when the base is compared with itself)."""
    return (command, command) if isinstance(command, str) else (command['run'], command.get('at_base', command['run']))

def clean_at(root, head, untracked=True):
    """True when the checkout is exactly the commit: HEAD is it, no tracked file differs and (unless
    untracked=False) no file that git does not ignore is lying around for the tests to pick up."""
    return sh(['git', 'rev-parse', 'HEAD'], root) == head and \
        sh(['git', 'status', '--porcelain', f'--untracked-files={"normal" if untracked else "no"}'], root) == ''

def run(root, d, say=lambda m: print(f'[test-tier] {m}', file=sys.stderr, flush=True), report_root=None, isolated=False):
    if not isolated and not clean_at(root, d['head']):
        # A receipt certifies a commit, so the tests run on exactly that commit, with the settings,
        # tier and branch it has, not with whatever is uncommitted or untracked here. Once only: in the
        # fresh worktree any untracked file came from its own setup, which is part of the test.
        say(f"uncommitted or untracked files here: testing a clean checkout of {d['head'][:9]} instead")
        inputs = d.get('inputs', {})
        setup = load_config(root, d['head']).get('worktree_setup', DEFAULTS.get('worktree_setup', []))
        wt = temp_worktree(root, d['head'], 'head', setup, {**os.environ, 'TEST_TIER_NO_REPORT': '1'}, say)
        if not wt: return 2
        try: return run(str(wt), decide(str(wt), inputs.get('base_ref'), inputs.get('force'), inputs.get('branch') or d.get('branch')), say, report_root=report_root or root, isolated=True)
        finally: drop_worktree(root, wt)
    tier = d['tier']; say(f"tier {tier}: " + '; '.join(d['reasons']))
    old = read_receipt(root, d['head'])
    if old and old.get('ok') and old.get('tier', -1) >= tier:
        say(f"already passed at tier {old['tier']} for this commit ({old.get('at')}); not running again"); return 0
    commands = []; raised = False
    while tier > 0:
        raw = d['config']['commands'].get(str(tier), [])
        commands = [expand(pair(c)[0], d, root) for c in raw]; at_base = [expand(pair(c)[1], d, root) for c in raw]
        if None in commands and tier < 3:  # a small change with no related test found gets the next tier up
            tier += 1; raised = True; continue
        break
    both = [(c, b or c) for c, b in zip(commands, at_base) if c] if commands else []
    commands = [c for c, _ in both]; mode = d['config'].get('base_compare', 'off') if d['base'] else 'off'
    if raised: say(f"no related tests found for the changed files: raised to tier {tier}")
    if tier > 0 and not commands: say(f"no commands configured for tier {tier} in .test-tiers.json"); return 2
    ok = True; ran = []; failed = []; heavy = tier >= 2
    if heavy and not acquire_host(d['config']['load_wait_minutes'], say):
        say('the machine stayed busy; not starting a heavy run. Push again later, or run `agentic-flow test-tier run`.'); return 3
    try:
        env = {**os.environ, 'VITEST_MAX_WORKERS': str(d['config']['max_workers']), 'TEST_TIER': str(tier)}
        for c, b in both:
            say(f'$ {c}'); t = time.time(); code = subprocess.run(c, shell=True, cwd=root, env=env).returncode
            ran.append({'command': c, 'exit': code, 'seconds': round(time.time() - t)})
            if code:
                ok = False; failed.append((ran[-1], b))
                if mode == 'off': break  # otherwise keep going, so every failure can be compared with the base
        if failed and mode != 'off':
            # Head first, then the base, one after the other and under the same lock: never both at once.
            say(f"{len(failed)} command(s) failed; running them at the merge base {d['base'][:9]} to see which failures are new")
            wt = temp_worktree(root, d['base'], 'base', d['config'].get('worktree_setup', []), env, say)
            if wt:
                try:
                    for entry, b in failed:
                        say(f'(base) $ {b}'); entry['base_exit'] = subprocess.run(b, shell=True, cwd=wt, env=env).returncode
                finally: drop_worktree(root, wt)
                new = [e for e, _ in failed if not e['base_exit']]
                for e, _ in failed: say(f"{'NEW failure' if not e['base_exit'] else 'fails at the base too'}: {e['command']}")
                if mode == 'allow' and not new: ok = True
    finally:
        if heavy: release_host()
    if not clean_at(root, d['head'], untracked=False):
        say('the checkout changed while the tests ran (a new commit or edited files): not recording a receipt; run again'); return 1
    p = receipt_path(root, d['head']); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({'head': d['head'], 'base': d['base'], 'tier': tier, 'reasons': d['reasons'], 'ok': ok,
                             'base_failures': len([1 for e, _ in failed if e.get('base_exit')]),
                             'commands': ran, 'at': time.strftime('%F %T')}, indent=1))
    if d['config'].get('report') == 'commit-status' and not os.environ.get('TEST_TIER_NO_REPORT'):
        # Detached: the push that follows this hook has to land before GitHub will accept the status.
        subprocess.Popen([sys.executable, os.path.abspath(__file__), 'report', '--project', report_root or root, '--head', d['head'], '--retry'],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    say(f"tier {tier} {'passed' if ok else 'FAILED'}; receipt {p}")
    return 0 if ok else 1

def run_pr(root, number, say=lambda m: print(f'[test-tier] {m}', file=sys.stderr, flush=True)):
    """Run the tiers for a pull request whose head commit never went through a hook (made on GitHub:
    "Update branch", an accepted suggestion, Dependabot) and post its local-tests status. The checkout
    you are in is not touched: the commit is tested in a temporary worktree."""
    got = subprocess.run(['gh', 'pr', 'view', str(number), '--json', 'headRefOid,headRefName,baseRefName,isCrossRepository,author'],
                         cwd=root, capture_output=True, text=True)
    if got.returncode: say(f'could not read pull request {number}: {got.stderr.strip()}'); return 2
    pr = json.loads(got.stdout); head = pr['headRefOid']; base = pr['baseRefName']; source = pr.get('headRefName') or ''
    if pr.get('isCrossRepository'):
        say('this pull request comes from a fork: not running its code here. Review it and test it by hand.'); return 2
    if subprocess.run(['git', 'fetch', '--quiet', 'origin', f'pull/{number}/head', f'+refs/heads/{base}:refs/remotes/origin/{base}'],
                      cwd=root, capture_output=True).returncode: say('git fetch failed'); return 2
    # The tier this commit needs on its own branch (a release branch gets the full suite), decided from
    # the commit itself; an earlier receipt counts only if it reached that tier.
    need = decide(root, f'origin/{base}', branch=source, rev=head)['tier']
    old = read_receipt(root, head)
    if not (old and old.get('ok') and old.get('tier', -1) >= need):
        env = {**os.environ, 'TEST_TIER_NO_REPORT': '1'}; config = {**DEFAULTS, **load_config(root, head)}
        say(f"pull request {number} by {pr.get('author', {}).get('login', '?')}: testing {head[:9]} ({source or '?'}) against {base}")
        wt = temp_worktree(root, head, f'pr-{number}', config['worktree_setup'], env, say)
        if not wt: return 2
        try:
            os.environ['TEST_TIER_NO_REPORT'] = '1'
            code = run(str(wt), decide(str(wt), f'origin/{base}', branch=source), say)
        finally: drop_worktree(root, wt)
        if code in (2, 3): return code
    posted = report_status(root, head)
    say('posted the local-tests status' if posted else 'the run finished but the status was not posted (is `gh` signed in?)')
    r = read_receipt(root, head)
    return 0 if r and r.get('ok') and posted else 1

def detect_preset(root):
    r = Path(root); pkg = {}
    try: pkg = json.loads((r / 'package.json').read_text())
    except Exception: pass
    deps = {**pkg.get('dependencies', {}), **pkg.get('devDependencies', {})}
    if (r / 'turbo.json').exists(): return 'turbo'
    if (r / 'Gemfile').exists() and (r / 'bin/rails').exists(): return 'rails'
    if 'vitest' in deps: return 'vitest'
    if 'jest' in deps: return 'jest'
    return None

LEFTHOOK = "pre-push:\n  commands:\n    test-tier:\n      run: agentic-flow test-tier run\n"

def init(root):
    p = Path(root) / '.test-tiers.json'; preset = detect_preset(root); notes = []
    if p.exists(): notes.append(f'{p.name} already exists: left as it is')
    else:
        cfg = {'version': 1, 'preset': preset or 'none', 'report': 'none', 'commands': PRESETS.get(preset, {'1': [], '2': [], '3': []})}
        if preset == 'turbo':
            cfg['package_roots'] = [w for w in sh(['sh', '-c', "sed -n 's/^ *- *[\"\\x27]\\{0,1\\}\\([^\"\\x27#]*\\).*/\\1/p' pnpm-workspace.yaml"], root).split() if w] or DEFAULTS['package_roots']
        p.write_text(json.dumps(cfg, indent=2) + '\n'); notes.append(f'wrote {p.name} (preset: {preset or "none: fill in the commands"})')
    hook = next((Path(root) / n for n in ('lefthook.yml', 'lefthook.yaml', '.lefthook.yml') if (Path(root) / n).exists()), None)
    if hook is None:
        (Path(root) / 'lefthook.yml').write_text(LEFTHOOK); notes.append('wrote lefthook.yml with the pre-push step; run `lefthook install` in each checkout')
    elif 'test-tier' in hook.read_text(): notes.append(f'{hook.name} already runs test-tier')
    else: notes.append(f'{hook.name} exists: add under pre-push > commands:\n    test-tier:\n      run: agentic-flow test-tier run')
    return notes

def main(argv=None):
    ap = argparse.ArgumentParser(prog='agentic-flow test-tier')
    ap.add_argument('action', nargs='?', default='show', choices=['show', 'run', 'init', 'check', 'report', 'pr'])
    ap.add_argument('--base'); ap.add_argument('--tier', type=int, choices=[0, 1, 2, 3]); ap.add_argument('--json', action='store_true')
    ap.add_argument('--project', default='.'); ap.add_argument('--retry', action='store_true'); ap.add_argument('--pr', type=int)
    ap.add_argument('--head', help='report: the commit to post for (default: HEAD)')
    a = ap.parse_args(argv)
    root = sh(['git', 'rev-parse', '--show-toplevel'], a.project, True)
    if a.action == 'init':
        print('\n'.join(init(root))); return 0
    if a.action == 'pr':
        if not a.pr: ap.error('pr needs --pr NUMBER')
        return run_pr(root, a.pr)
    if a.action == 'report':
        head = a.head or sh(['git', 'rev-parse', 'HEAD'], root, True)
        ok = report_status(root, head, attempts=6 if a.retry else 1, wait=20 if a.retry else 0)
        if not a.retry: print('posted the local-tests status' if ok else 'nothing posted (no receipt, `gh` not signed in to that host, or the commit is not pushed yet)')
        return 0 if ok else 1
    d = decide(root, a.base, a.tier)
    if a.action == 'run': return run(root, d)
    if a.action == 'check':  # for a one-minute CI job: is there a passing receipt of the right tier?
        r = read_receipt(root, d['head']); ok = bool(r and r.get('ok') and r.get('tier', -1) >= d['tier'])
        print(f"tier {d['tier']} needed; receipt: {('tier %s, passed' % r['tier']) if r and r.get('ok') else 'none or failed'}"); return 0 if ok or d['tier'] == 0 else 1
    out = {k: d[k] for k in ('tier', 'reasons', 'head', 'base', 'branch', 'lines')}; out['files'] = len(d['files'] or [])
    out['commands'] = [c for c in (expand(pair(c)[0], d, root) for c in d['config']['commands'].get(str(d['tier']), [])) if c]
    if a.json: print(json.dumps(out, indent=1))
    else:
        print(f"tier {out['tier']}: " + '; '.join(out['reasons'])); [print('  $', c) for c in out['commands']]
    return 0

if __name__ == '__main__': sys.exit(main())
