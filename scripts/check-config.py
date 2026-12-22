#!/usr/bin/env python3
"""Read-only check that this machine's Orca matches the process (decisions 115 and 116).

    python3 scripts/check-config.py [--since 2026-12-19T13:30]

Changes nothing. Prints OK / WARN / FAIL lines, then a summary.
"""
import datetime as dt, json, os, re, subprocess, sys, pathlib, collections
from zoneinfo import ZoneInfo

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / 'scripts'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import afp_lib as af
CFG = af.load()
env = af.runner_env(CFG)
CT = af.zone(CFG)
TZNAME = CFG['timezone']
since_arg = next((sys.argv[i + 1] for i, x in enumerate(sys.argv) if x == '--since' and i + 1 < len(sys.argv)), None)
SINCE = (dt.datetime.fromisoformat(since_arg).replace(tzinfo=CT) if since_arg
         else dt.datetime.now(CT) - dt.timedelta(hours=24))
counts = collections.Counter()


def say(kind, msg):
    counts[kind] += 1
    print(f'{kind:4}  {msg}', flush=True)


def run(cmd, timeout=60):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=timeout, cwd=REPO)
        return r.returncode, (r.stdout or '') + (r.stderr or '')
    except subprocess.TimeoutExpired:
        return 124, 'timed out'


def orca_json(*a):
    rc, out = run([af.runner_cli(CFG) or 'orca', *a, '--json'], 45)
    try: return json.loads(out)
    except Exception: return None


def walk(o, out):
    if isinstance(o, dict):
        if isinstance(o.get('id'), str) and isinstance(o.get('name'), str): out.append(o)
        for v in o.values(): walk(v, out)
    elif isinstance(o, list):
        for v in o: walk(v, out)


def ts(v):
    if v in (None, ''): return None
    if isinstance(v, (int, float)): return dt.datetime.fromtimestamp(v / 1000 if v > 1e12 else v, CT)
    try: return dt.datetime.fromisoformat(str(v).replace('Z', '+00:00')).astimezone(CT)
    except Exception: return None


print(f'== Orca configuration check, {dt.datetime.now(CT):%a %Y-%m-%d %H:%M} CT. Runs counted since {SINCE:%a %m-%d %H:%M}.\n')

# ---------- 1. repository ----------
print('-- Process repository')
rc, st = run(['git', 'status', '--porcelain'])
changed = [l for l in st.splitlines() if l.strip() and '__pycache__' not in l]
say('OK' if not changed else 'WARN', f'{REPO}: ' + ('clean' if not changed else f'{len(changed)} uncommitted change(s): ' + ', '.join(l[3:] for l in changed[:8])))
run(['git', 'fetch', '-q'], 60)
rc, sb = run(['git', 'status', '-sb'])
head = sb.splitlines()[0] if sb else '?'
say('WARN' if re.search(r'ahead|behind', head) else 'OK', f'branch: {head.strip("# ")}')
print(f'      install settings: {af.config_path()}' + ('' if af.saved() else ' (not written yet: run the installer)'))
for s in ('precheck_hours.py', 'overnight.py', 'pace.py', 'apply-hours.py', 'pointer-prompt.py', 'stop_hook_tests.py'):
    p = REPO / 'scripts' / s
    say('OK' if p.exists() and os.access(p, os.X_OK) else 'FAIL', f'scripts/{s} ' + ('present and executable' if p.exists() and os.access(p, os.X_OK) else 'missing or not executable'))

# ---------- 2. automations ----------
print('\n-- Automations (reading all of them, this takes a few minutes)')
import importlib.util
spec = importlib.util.spec_from_file_location('pp', REPO / 'scripts' / 'pointer-prompt.py'); pp = importlib.util.module_from_spec(spec); spec.loader.exec_module(pp)
lst = []; walk(orca_json('automations', 'list') or {}, lst)
ids = list(dict.fromkeys(a['id'] for a in lst))
autos = []
for i, aid in enumerate(ids, 1):
    print(f'\r  reading {i} of {len(ids)}', end='', file=sys.stderr, flush=True)
    d = orca_json('automations', 'show', aid)
    try: autos.append(d['result']['automation'])
    except Exception: autos.append(next(a for a in lst if a['id'] == aid))
print(file=sys.stderr)

KIND = [('phase-intake', r'phase-intake|intake webhook'), ('phase-development', r'phase-development|development webhook'),
        ('phase-delivery', r'phase-delivery|delivery webhook'), ('comment-handler', r'comment'),
        ('error-monitor-intake', r'error-monitor|sentry'), ('pipeline-failures', r'pipeline.failures'),
        ('build-runner', r'build.runner'), ('backstop', r'backstop'), ('release-clock', r'release.clock'),
        ('dependency-updates', r'dependenc'), ('daily-sweep', r'daily.sweep')]
GATED = {'phase-intake', 'phase-development', 'phase-delivery', 'build-runner', 'backstop', 'dependency-updates', 'daily-sweep'}
LEGACY = re.compile(r'triage watch|backlog grooming|release prep|drive ', re.I)
WANT_TRIGGER = {'build-runner': '15 */2 * * *', 'backstop': '45 1-23/2 * * *', 'daily-sweep': '5 8 * * *'}

def kind_of(name):
    for k, rx in KIND:
        if re.search(rx, name, re.I): return k
    return 'legacy' if LEGACY.search(name) else None

def trig(a):
    for k in ('trigger', 'cron', 'schedule', 'rrule'):
        v = a.get(k)
        if isinstance(v, str) and v.strip(): return v.strip()
    return None

def enabled(a):
    if 'enabled' in a: return bool(a['enabled'])
    return not a.get('disabled', False)

projects = collections.defaultdict(dict)
gated_ids = {}
disabled = []
for a in autos:
    name = a['name']; k = kind_of(name)
    if not enabled(a):
        if k: disabled.append(name)
        continue
    if a.get('once') or not k: continue
    proj = name.split(':')[0].strip()
    projects[proj][k] = a
    pre = a.get('precheck') or ''
    if isinstance(pre, dict): pre = pre.get('command') or json.dumps(pre)
    pre = str(pre)
    gate = ('precheck-hours.sh' in pre or 'precheck_hours.py' in pre)
    should = k in GATED or k == 'legacy'
    if should and not gate: say('FAIL', f'{name}: no hours gate (precheck: {pre or "none"})')
    elif not should and gate: say('FAIL', f'{name}: gated, but this kind must run any time')
    if should and gate:
        gated_ids[a['id']] = name
        if '--space' not in pre and not proj.lower().startswith(tuple(CFG['check']['gate_without_space']) or ('\0',)): say('WARN', f'{name}: gate has no --space, so no hotfix exception')
    t = trig(a)
    if k in WANT_TRIGGER and t != WANT_TRIGGER[k]: say('FAIL', f'{name}: schedule {t!r}, expected {WANT_TRIGGER[k]!r}')
    tz = a.get('timezone')
    if t and tz != TZNAME:
        say('WARN', f'{name}: timezone {tz!r} (expected {TZNAME})')
    nxt = ts(a.get('nextRunAt'))
    if nxt and k in ('build-runner', 'backstop', 'daily-sweep') and nxt < dt.datetime.now(CT) - dt.timedelta(minutes=5):
        say('FAIL', f'{name}: next run {nxt:%a %H:%M} is in the past (scheduler stalled?)')
    if k in pp.FILES:
        want = pp.POINTER.format(name=k, repo=pp.repo_path(None), file=pp.FILES[k], event=pp.EVENT if k in pp.WEBHOOK else '')
        if ' '.join((a.get('prompt') or '').split()) != ' '.join(want.split()):
            say('WARN', f'{name}: prompt is not the exact pointer for {k}')

# models no longer offered (Sonnet 4.6 left the model list in December 2026)
OLD_MODEL = re.compile(r'sonnet[-_ ]?4[-_.]?6\b|claude-sonnet-4-6', re.I)
def old_models(o, path=''):
    if isinstance(o, dict):
        for k, v in o.items():
            if k != 'prompt': yield from old_models(v, f'{path}.{k}')
    elif isinstance(o, list):
        for i, v in enumerate(o): yield from old_models(v, f'{path}[{i}]')
    elif isinstance(o, str) and len(o) < 120 and OLD_MODEL.search(o):
        yield path.lstrip('.'), o
for a in autos:
    for where, val in old_models(a):
        say('FAIL', f'{a["name"]}: retired model {val!r} at {where}')
home = pathlib.Path.home()
for f in [home / '.claude' / 'settings.json', *sorted((af.runner_dir(CFG) / 'claude-profiles').glob('*/settings.json')),
          *sorted((af.runner_dir(CFG) / 'bots').glob('*/bot.json'))]:
    try: d = json.loads(f.read_text())
    except Exception: continue
    for where, val in old_models(d):
        say('FAIL', f'{f}: retired model {val!r} at {where}')
hooked = [f for f in [home / '.claude' / 'settings.json', *sorted((af.runner_dir(CFG) / 'claude-profiles').glob('*/settings.json'))]
          if f.exists() and 'stop-hook-tests.sh' in f.read_text()]
say('OK' if hooked else 'WARN', f'fast-test Stop hook installed in {len(hooked)} Claude config(s)'
    + ('' if hooked else ': run scripts/install-stop-hook.py --apply'))

print()
NEED = [k for k, _ in KIND]
for proj in sorted(projects):
    have = projects[proj]
    if proj.lower().startswith(tuple(CFG['check']['not_on_process']) or ('\0',)):
        say('WARN', f'{proj}: not on the new process ({", ".join(sorted(have))})'); continue
    missing = [k for k in NEED if k not in have]
    ok = len(have) - len([k for k in have if k == 'legacy'])
    say('OK' if not missing else 'WARN', f'{proj}: {ok} process automations' + (f'; missing: {", ".join(missing)}' if missing else ''))
    for k in ('build-runner', 'backstop'):
        n = ts(have.get(k, {}).get('nextRunAt')) if k in have else None
        if n: print(f'        next {k}: {n:%a %m-%d %H:%M} CT')
if disabled: say('WARN', f'{len(disabled)} process automation(s) disabled: ' + ', '.join(disabled))

# ---------- 3. runs since the change ----------
print(f'\n-- Gated runs since {SINCE:%a %H:%M} (should be skipped outside business hours)')
cfgh = {"days": [1, 2, 3, 4, 5], "start": 8, "end": 18}
leaks = 0; tally = collections.Counter()
for aid, name in gated_ids.items():
    d = orca_json('automations', 'runs', '--id', aid)
    runs = ((d or {}).get('result') or {}).get('runs') or []
    for r in runs:
        t = ts(r.get('startedAt') or r.get('createdAt') or r.get('scheduledFor') or r.get('firedAt'))
        if not t or t < SINCE: continue
        st = str(r.get('status') or '?').lower()
        tally[st] += 1
        inside = t.isoweekday() in cfgh['days'] and cfgh['start'] <= t.hour < cfgh['end']
        if not inside and not re.search(r'skip|precheck|cancel', st):
            leaks += 1
            if leaks <= 15: print(f'        ran {t:%a %H:%M}: {name} [{st}]')
say('OK' if not leaks else 'WARN', f'gated runs by status: {dict(tally) or "none"}; outside hours and not skipped: {leaks}'
    + (' (a hotfix card or the overnight switch may explain these)' if leaks else ''))

# ---------- 4. switch, pacer, accounts ----------
print('\n-- Hours gate, overnight switch, pacer')
for proj in sorted(projects):
    a = projects[proj].get('build-runner') or projects[proj].get('backstop')
    if not a or not re.search(r'precheck[-_]hours', str(a.get('precheck') or '')): continue
    import shlex
    pre = a['precheck']
    if isinstance(pre, dict): pre = pre.get('command') or pre.get('script') or ''
    try: argv = shlex.split(str(pre))
    except Exception: continue
    rc, out = run(argv, 60)
    say('OK' if out.strip() else 'FAIL', f'gate now for {proj}: exit {rc}, "{out.strip().splitlines()[-1] if out.strip() else "no output"}"')
rc, out = run([sys.executable, str(REPO / 'scripts' / 'overnight.py'), 'status'])
say('OK', out.strip())
for f in ('business-hours.json', 'limits.json'):
    p = af.runner_dir(CFG) / f
    print(f'        {af.runner_dir(CFG)}/{f}: ' + (p.read_text().strip().replace('\n', ' ')[:200] if p.exists() else 'not present (defaults apply)'))
rc, out = run([sys.executable, str(REPO / 'scripts' / 'pace.py'), '--refresh'], 90)
say('OK' if rc == 0 and 'Pace:' in out else 'FAIL', 'pacer:\n        ' + out.strip().replace('\n', '\n        '))
if 'stale-token' in out or 'error' in out.split('affordable')[0]:
    say('FAIL', 'a Claude account reading still fails: sign it in again (Orca Settings > Accounts)')
hist = af.runner_dir(CFG) / 'pace-history.jsonl'
n = sum(1 for _ in open(hist)) if hist.exists() else 0
say('OK' if n else 'WARN', f'pace history: {n} reading(s) (the cost of a worker-hour is learned after about 7 while workers run)')
bud = af.runner_dir(CFG) / 'budget'
logs = sorted(bud.glob('*/*.log')) if bud.exists() else []
print(f'        budget ledgers: {len(logs)} file(s)' + (': ' + ', '.join(f'{p.parent.name}/{p.name} ({sum(1 for _ in open(p))})' for p in logs[-6:]) if logs else ''))

print(f'\n== Summary: {counts["OK"]} OK, {counts["WARN"]} WARN, {counts["FAIL"]} FAIL')
