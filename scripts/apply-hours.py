#!/usr/bin/env python3
"""Put the hours gate (decision 115) on this machine's Orca automations.

    python3 scripts/apply-hours.py            dry run: show what would change
    python3 scripts/apply-hours.py --apply    back up, then change
    python3 scripts/apply-hours.py --restore  put back the triggers and prechecks from the backup

Gated: every enabled scheduled automation except the release clock, plus the three phase webhooks.
Not gated: comment handler, error-monitor intake, pipeline failures, release clock.
Build runner and backstop move to every 2 hours (automations/README.md); a legacy "drive" job keeps its
minute and runs every 2 hours. An existing precheck is kept, after the gate. The hotfix exception needs
the project's ClickUp space, which is taken from an existing precheck-clickup-changed.sh precheck.
"""
import json, os, re, shlex, subprocess, sys, pathlib

import time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import afp_lib as af

CFG = af.load()
REPO = af.REPO
GATE = REPO / 'scripts' / ('precheck_hours.py' if af.SYSTEM == 'Windows' else 'precheck-hours.sh')
GATE_CMD = (f'{shlex.quote(sys.executable)} {shlex.quote(str(GATE))}' if af.SYSTEM == 'Windows' else shlex.quote(str(GATE)))
env = af.runner_env(CFG)
BK = os.path.expanduser('~/orca-backups/hours-gate')
if '--restore' in sys.argv and not os.path.isdir(BK):   # older backups were dated
    import glob
    BK = (sorted(glob.glob(BK + '-*')) or [BK])[-1]
APPLY = '--apply' in sys.argv
UNGATED = re.compile(r'comment|error-monitor|sentry|pipeline-failures|release-clock|release clock', re.I)
PHASE = re.compile(r'phase-(intake|development|delivery)|(intake|development|delivery) webhook', re.I)
LEGACY = re.compile(r'triage watch|backlog grooming|release prep|drive ', re.I)
TRIGGERS = {'build-runner': '15 */2 * * *', 'backstop': '45 1-23/2 * * *', 'daily-sweep': '5 8 * * *'}
F = r'([\d*/,\-]+|[\d*/,\-A-Za-z?#L]{1,20})'
CRON = re.compile(r'^(?:CRON_TZ=\S+\s+)?([\d*/,\-]+)\s+([\d*/,\-]+)\s+([\d*/,\-LW?]+)\s+([\d*/,\-]+|[A-Za-z*/,\-]+)\s+([\d*/,\-?#L]+|[A-Za-z*/,\-]+)$')


def orca(*a, check=True):
    try:
        r = subprocess.run([af.runner_cli(CFG) or 'orca', *a], capture_output=True, text=True, env=env, timeout=45)
    except subprocess.TimeoutExpired:
        print(f'  orca {" ".join(a[:3])} timed out after 45s', file=sys.stderr, flush=True)
        if check: sys.exit('stopped: the orca CLI is not answering')
        return subprocess.CompletedProcess(a, 1, '', 'timeout')
    if check and r.returncode: sys.exit(f'orca {" ".join(a[:3])} failed: {(r.stderr or r.stdout)[:300]}')
    return r


def walk(o, out):
    if isinstance(o, dict):
        if isinstance(o.get('id'), str) and isinstance(o.get('name'), str): out.append(o)
        for v in o.values(): walk(v, out)
    elif isinstance(o, list):
        for v in o: walk(v, out)


def find(o, pred, depth=0):
    if depth > 4: return None
    if isinstance(o, dict):
        for k, v in o.items():
            if pred(k, v): return v
        for v in o.values():
            r = find(v, pred, depth + 1)
            if r is not None: return r
    elif isinstance(o, list):
        for v in o:
            r = find(v, pred, depth + 1)
            if r is not None: return r
    return None


def cron_of(a):
    v = find(a, lambda k, v: isinstance(v, str) and len(v) < 80 and CRON.match(v.strip())
             and k.lower() not in ('prompt', 'name'))
    return v.strip() if v else None


def precheck_of(a):
    v = find(a, lambda k, v: 'precheck' in k.lower() and v not in (None, '', {}, []))
    if isinstance(v, dict): v = v.get('command') or v.get('script') or v.get('cmd') or json.dumps(v)
    if isinstance(v, list): v = ' '.join(map(str, v))
    return v


def enabled(a):
    if 'enabled' in a: return bool(a['enabled'])
    if 'disabled' in a: return not a['disabled']
    return str(a.get('status') or 'enabled').lower() not in ('disabled', 'paused')


def is_webhook(a):
    return bool(find(a, lambda k, v: k.lower() in ('type', 'kind', 'triggertype', 'source') and
                     isinstance(v, str) and 'webhook' in v.lower()))


print('checking the orca CLI...', file=sys.stderr, flush=True)
help_txt = orca('automations', 'edit', '--help', check=False)
help_txt = (help_txt.stdout or '') + (help_txt.stderr or '')
flag = next(iter(re.findall(r'(--pre-?check[\w-]*)', help_txt)), None)
if not flag:
    print('This Orca CLI has no precheck option on `automations edit`. Its options:\n')
    print(help_txt[:3000]); sys.exit(1)

if '--restore' in sys.argv:
    for f in sorted(os.listdir(BK)):
        a = json.load(open(os.path.join(BK, f)))
        args = ['automations', 'edit', a['id']]
        if cron_of(a): args += ['--trigger', cron_of(a)]
        args += [flag, precheck_of(a) or '']
        r = orca(*args, check=False)
        print('restored' if r.returncode == 0 else 'FAILED  ', a['name'])
    sys.exit()

lst = []
walk(json.loads(orca('automations', 'list', '--json').stdout or '{}'), lst)
seen, autos = set(), []
for x in lst:
    if x['id'] in seen: continue
    seen.add(x['id'])
    print(f'\r  reading automation {len(seen)} of {len({y["id"] for y in lst})}', end='', file=sys.stderr, flush=True)
    try: autos.append(json.loads(orca('automations', 'show', x['id'], '--json', check=False).stdout)['result']['automation'])
    except Exception: autos.append(x)
print(file=sys.stderr)

plan, left = [], []
for a in autos:
    name = a['name']
    if not enabled(a): continue
    c = cron_of(a)
    if UNGATED.search(name): left.append(('not gated', name)); continue
    once = bool(a.get('once'))
    scheduled = bool(c) or (bool(a.get('rrule')) and not once)
    if once: left.append(('one-time, not gated', name)); continue
    if not scheduled and not PHASE.search(name): left.append(('event-driven, not gated', name)); continue
    if scheduled and not LEGACY.search(name) and not PHASE.search(name) and not re.search(
            r'build.runner|backstop|daily.sweep|dependenc|grooming|triage', name, re.I):
        left.append((f'own schedule [{c or a.get("rrule")}], not a process automation, not gated', name)); continue
    pre = precheck_of(a) or ''
    if 'precheck-hours.sh' in pre or 'precheck_hours.py' in pre: left.append(('already gated', name)); continue
    project = name.split(':')[0].strip() if ':' in name else str(a.get('botName') or a.get('bot') or name)
    space = ''
    m = re.search(r'precheck-clickup-changed\.sh\s+(\S+)\s+(\S+)\s+(\S+)', pre)
    if m: space = f' --space {m.group(2)} {m.group(3)}'
    else:
        ws, sp = af.project_space(project, CFG)
        if sp: space = f' --space {ws} {sp}'
    new_pre = f'{GATE_CMD} {shlex.quote(project)}{space}' + (f' -- {pre}' if pre else '')
    new_c = c
    key = next((k for k in TRIGGERS if k in name.lower().replace(' ', '-')), None)
    if key: new_c = TRIGGERS[key]
    elif c and 'drive' in name.lower():
        mm = CRON.match(c.strip()); new_c = f'{mm.group(1)} */2 {mm.group(3)} {mm.group(4)} *'
    plan.append(dict(a=a, project=project, old_c=c, new_c=new_c, old_pre=pre, new_pre=new_pre, hotfix=bool(space)))

print(f'{"APPLYING" if APPLY else "DRY RUN"} (precheck option: {flag}). Gate: {GATE}\n')
if not APPLY and autos: print('sample automation keys:', sorted(autos[0].keys()), '\n')
for p in sorted(plan, key=lambda p: p['a']['name']):
    ch = p['new_c'] if p['new_c'] != p['old_c'] else '(same)'
    print(f"{p['a']['name']}\n    trigger {p['old_c'] or p['a'].get('rrule') or 'webhook'} -> {ch}"
          f"\n    precheck {p['old_pre'] or '(none)'}\n          -> {p['new_pre']}"
          + ('' if p['hotfix'] else '\n    note: no tracker space for this project in the install settings (afp project add), so no hotfix exception'))
print('\nLeft alone:')
for why, n in sorted(left): print(f'  {why}: {n}')
if not APPLY:
    print('\nNothing changed. Re-run with --apply.'); sys.exit()

os.makedirs(BK, exist_ok=True)
fails = 0
for p in plan:
    a = p['a']; f = os.path.join(BK, a['id'] + '.json')
    if not os.path.exists(f): json.dump(a, open(f, 'w'), indent=1)
    args = ['automations', 'edit', a['id'], flag, p['new_pre']]
    if p['new_c'] and p['new_c'] != p['old_c']: args += ['--trigger', p['new_c']]
    r = orca(*args, check=False)
    if r.returncode: fails += 1; print('FAILED', a['name'], (r.stderr or r.stdout).strip()[:200])
print(f'\nDone: {len(plan)} automations, {fails} failures. Backups: {BK}. Undo: python3 {__file__} --restore')
