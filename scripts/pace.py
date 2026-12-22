#!/usr/bin/env python3
"""The pacer: how fast the bots may work, from each account's usage and when it resets (decision 116).

    scripts/pace.py            refresh if older than 30 minutes, print the pace
    scripts/pace.py --refresh  read the accounts now
    scripts/pace.py --gate     exit 1 when the pace is "pause" (used by precheck-hours.sh), else 0
    scripts/pace.py --json     print ~/.orca/pace.json

Reads `orca account list --json` (weekly used percent and reset time per account; no credentials are
read or printed) and writes ~/.orca/pace.json, which the build runner and backstop read for their caps.

How it decides:
- Claude is a pool of accounts. Orca switches only when the active account is completely used, so the
  pool may run each account to 100%; the reserve (15 points) is held on the account that resets last.
- Each account's headroom is lost at its reset, so the affordable rate is the sum over accounts of
  headroom / business hours left before that account resets (all hours while the overnight switch is on).
- Codex is one account. While it is used up, Claude also covers grooming, so the pace drops one level.
- Cost per worker-hour is learned from past readings (~/.orca/pace-history.jsonl); until there is
  enough history it assumes 1.5 points per worker-hour.
- A reading that failed or is older than 6 hours is unknown, never 0%: the pace is at most "slow".
- "fast" only during business hours; overnight it is at most "normal".
- Spending, not counting (decision 126): every reading is kept in pace-history.jsonl, per account. The
  pace compares what the accounts actually spent over the last few hours with what they can afford
  (the rate above). Under budget, work starts (fast below half, normal below 85%, slow below 100%);
  at or over budget it holds (no new workers, the runs still do their bookkeeping). There is no daily
  worker count in dynamic mode; limits.max_daily_workers, or a project's "Daily worker budget"
  binding, is only a ceiling. Until there are 90 minutes of readings the pace is "normal".
- Codex is paced the same way on its own usage: Codex-run work (grooming, review) uses
  codex_max_new_workers_per_run, not Claude's.
- With limits.worker_limits "static" the settings' daily_workers and workers_per_run are used as they
  are; the pace only pauses them.
"""
import datetime as dt, json, os, subprocess, sys, time
from zoneinfo import ZoneInfo
import pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import afp_lib as af
CFG = af.load()

RDIR = af.runner_dir(CFG)
OUT = str(RDIR / 'pace.json')
HIST = str(RDIR / 'pace-history.jsonl')
RESERVE = float(CFG['limits']['reserve_percent'])
DEFAULT_COST = 1.0            # weekly percentage points per worker started, until learned
LEVELS = ['pause', 'slow', 'normal', 'fast']
CAPS = {'pause': (0, 0.0), 'hold': (0, 0.0), 'slow': (1, 0.5), 'normal': (2, 1.0), 'fast': (4, 2.0)}  # per run, daily factor
WINDOW_H = 3.0                # hours of readings the spending check looks back over
MIN_SPAN_H = 1.5              # readings needed before the check decides
GAP_H = 1.5                   # readings further apart than this are not compared (overnight, machine asleep)
def lim_static():
    return CFG['limits'].get('worker_limits') == 'static'


UNKNOWN_DAILY = 3             # per project per day while no usage can be read (same as slow before)


def day_hours(cfg, night):
    """Working hours in one day: 24 while the overnight switch is on, else the business hours."""
    return 24.0 if night else float(max(1, cfg['end'] - cfg['start']))


def daily_workers(level):
    """Dynamic mode has no daily count (decision 126): the spending check holds starts instead.
    Only an explicit ceiling is passed on."""
    if level in ('pause', 'hold'): return 0
    cap = CFG['limits'].get('max_daily_workers')
    return int(cap) if cap else None


def history(hours):
    """Readings from the last `hours`, oldest first."""
    cut, out = time.time() - hours * 3600, []
    try:
        for line in open(HIST):
            try: x = json.loads(line)
            except Exception: continue
            if x.get('t', 0) >= cut: out.append(x)
    except Exception: pass
    return out


def spent(rows, key):
    """Points actually spent across the readings: the sum of each account's rises between consecutive
    readings no more than GAP_H apart. A fall is a reset and counts as nothing. Returns (points, hours)."""
    pts = hrs = 0.0
    for a, b in zip(rows, rows[1:]):
        gap = (b['t'] - a['t']) / 3600
        if gap <= 0 or gap > GAP_H: continue
        if key == 'claude' and isinstance(a.get('accounts'), dict) and isinstance(b.get('accounts'), dict):
            for name, u in b['accounts'].items():
                if u is not None and a['accounts'].get(name) is not None:
                    pts += max(0.0, u - a['accounts'][name])
        else:
            u0, u1 = a.get(key + '_used' if key == 'codex' else 'claude_used_total'), b.get(key + '_used' if key == 'codex' else 'claude_used_total')
            if u0 is not None and u1 is not None: pts += max(0.0, u1 - u0)
        hrs += gap
    return pts, hrs


def spend_level(rate, key, now_level):
    """Compare actual spending with the affordable rate. Returns (level, why)."""
    pts, hrs = spent(history(WINDOW_H), key)
    if hrs < MIN_SPAN_H:
        lv0 = 'normal' if now_level == 'fast' else now_level
        return lv0, f'{key}: {hrs:.1f} h of readings so far (needs {MIN_SPAN_H:g}): {lv0} until then'
    budget = rate * hrs
    if budget <= 0:
        return 'pause', f'{key}: nothing affordable before reset'
    r = pts / budget
    lv = 'fast' if r < 0.5 else 'normal' if r < 0.85 else 'slow' if r < 1.0 else 'hold'
    return lv, f'{key}: spent {pts:.1f} points in the last {hrs:.1f} h against {budget:.1f} affordable ({r:.0%}): {lv}'


def load(f, d):
    try: return json.load(open(f))
    except Exception: return d


def hours_cfg():
    return af.business_hours(CFG)


def overnight_on(now):
    o = load(str(RDIR / 'overnight.json'), None)
    if not o: return False
    try: return now < dt.datetime.fromisoformat(o['until']).replace(tzinfo=af.zone(CFG, o.get('tz')))
    except Exception: return False


def work_hours(now, until, cfg, all_hours):
    """Hours from now to until that the bots may work."""
    if until <= now: return 0.0
    if all_hours: return (until - now).total_seconds() / 3600
    h, t = 0.0, now
    while t < until:
        nxt = min(until, (t + dt.timedelta(hours=1)).replace(minute=0, second=0, microsecond=0))
        if t.isoweekday() in cfg['days'] and cfg['start'] <= t.hour < cfg['end']:
            h += (nxt - t).total_seconds() / 3600
        t = nxt
    return h


def readings():
    rc, out = af.orca('account', 'list', '--json', cfg=CFG)
    res = json.loads(out)['result']; rl = res.get('rateLimits') or {}
    now_ms = time.time() * 1000
    def one(acct, x):
        w = (x or {}).get('weekly') or {}
        age_h = (now_ms - (x or {}).get('updatedAt', 0)) / 3.6e6
        ok = (x or {}).get('status') == 'ok' and age_h < 6 and 'usedPercent' in w
        return {'account': acct, 'used': w.get('usedPercent'), 'resets_at': w.get('resetsAt'),
                'reset': w.get('resetDescription'), 'ok': ok, 'status': (x or {}).get('status'),
                'problem': ((x or {}).get('usageMetadata') or {}).get('failureKind')}
    claude = {}
    names = {a['id']: (a.get('displayName') or a.get('organizationName') or a['id'][:8])
             for a in (res.get('claude') or {}).get('accounts', [])}
    active = (res.get('claude') or {}).get('activeAccountId')
    if rl.get('claude'): claude[active or 'active'] = one(names.get(active, 'active'), rl['claude'])
    for x in rl.get('inactiveClaudeAccounts') or []:
        aid = x.get('accountId')
        if aid in claude or aid == 'claude-system-default': continue   # the system default is the active one
        claude[aid] = one(names.get(aid, aid), x.get('rateLimits'))
    for aid, nm in names.items():                                       # signed-in accounts Orca could not read
        if aid not in claude: claude[aid] = one(nm, None)
    codex = one('codex', rl.get('codex'))
    credits = ((rl.get('codex') or {}).get('rateLimitResetCredits') or {}).get('availableCount', 0)
    return list(claude.values()), codex, credits, active


def started_total():
    """Workers started so far, all projects, all days: the lines of the budget ledgers."""
    n = 0
    for root, _, files in os.walk(str(RDIR / 'budget')):
        for f in files:
            if f.endswith('.log'):
                try: n += sum(1 for _ in open(os.path.join(root, f)))
                except Exception: pass
    return n


def learned_cost():
    """Weekly points per worker started, run overhead included: used / started over spans with no reset."""
    pts = []
    try:
        for line in open(HIST):
            x = json.loads(line)
            if 'started' in x: pts.append(x)
    except Exception: pass
    used = started = 0.0
    for a, b in zip(pts, pts[1:]):
        d, w = b['claude_used_total'] - a['claude_used_total'], b['started'] - a['started']
        if d < 0 or w < 0 or b['t'] - a['t'] > 6 * 3600: continue      # a reset, a ledger cleanup, or a gap
        used += d; started += w
    if started < 5: return DEFAULT_COST, f'assumed, {int(started)} worker(s) observed so far'
    return max(0.2, used / started), f'learned: {used:.0f} points over {int(started)} workers started'


def compute():
    cfg = hours_cfg(); tz = ZoneInfo(cfg['tz']); now = dt.datetime.now(tz)
    night = overnight_on(now)
    in_hours = now.isoweekday() in cfg['days'] and cfg['start'] <= now.hour < cfg['end']
    claude, codex, credits, active = readings()
    why = []
    known = [a for a in claude if a['used'] is not None and a['resets_at']]
    unread = [a for a in claude if a not in known]
    for a in unread:
        why.append(f"{a['account']}: no usage reading ({a['status'] or 'none'}{', ' + a['problem'] if a['problem'] else ''}): sign it in again in Orca")
    if not known:
        return dict(level='slow', max_new_workers_per_run=1, daily_budget_factor=0.5, daily_workers=UNKNOWN_DAILY,
                    why=['no Claude usage reading: treated as unknown'], claude=claude, codex=codex)
    last = max(known, key=lambda a: a['resets_at'])
    rate, total_head = 0.0, 0.0
    for a in known:
        head = max(0.0, 100 - a['used'] - (RESERVE if a is last else 0))
        total_head += head
        until = dt.datetime.fromtimestamp(a['resets_at'] / 1000, tz)
        h = work_hours(now, until, cfg, night)
        a['work_hours_to_reset'] = round(h, 1)
        if head > 0:
            rate += head / max(h, 1.0)
        why.append(f"{a['account']}: {a['used']}% used, resets {a['reset']}, {round(h)} working hours left"
                   + ('' if a['ok'] else f" (reading {a['status']}: {a['problem'] or 'stale'})"))
    cost, how = learned_cost()
    lim = load(str(RDIR / 'limits.json'), {})
    projects = max(1, int(lim.get('active_projects', CFG['limits']['active_projects'])))
    starts_per_hour = rate / cost                     # workers the pool can afford per working hour, all projects
    per_project_hour = starts_per_hour / projects     # each project runs the build runner and backstop once an hour between them
    level = 0 if total_head <= 0 else 3          # before the spending check: anything left allows up to fast
    day_factor = min(2.0, max(0.25, round(starts_per_hour * 10 / projects / 6 * 4) / 4))
    why.append(f'affordable: {rate:.1f} points per working hour across the Claude accounts (each one\'s headroom spread to its reset)')
    codex_out = codex['used'] is not None and codex['used'] >= 98
    if codex_out:
        level = max(0 if total_head <= 0 else 1, level - 1)
        why.append(f"Codex used up until {codex['reset']}: Claude covers grooming, one level slower"
                   + (f'; {credits} Codex reset credit(s) available (owner decision to use)' if credits else ''))
    if (unread or not all(a['ok'] for a in known)) and level > 1:
        level = 1; why.append('a Claude reading is stale or failed: at most slow')
    if level == 3 and not in_hours:
        level = 2; why.append('outside business hours: at most normal')
    lv = LEVELS[level]
    if lv != 'pause':
        slv, swhy = spend_level(rate, 'claude', lv); why.append(swhy)
        order = ['hold', 'slow', 'normal', 'fast']
        cap_lv = lv                                   # the stale-reading and hours caps above still apply
        lv = slv if order.index(slv) <= order.index(cap_lv) or slv == 'hold' else cap_lv
        if lv == 'fast' and not in_hours: lv = 'normal'
    per_run, factor = CAPS[lv]
    if lv not in ('pause', 'hold'): factor = max(0.25, min(factor, day_factor))
    daily = daily_workers(lv)
    if lim_static():
        per_run, daily = (0, 0) if lv == 'pause' else (int(CFG['limits']['workers_per_run']), int(CFG['limits']['daily_workers']))
        why.append('worker limits are fixed in the settings (static); the pace only pauses them')
    why.append('daily: no count (spending decides)' if daily is None else f'daily: at most {daily} per project')
    # Codex, paced on its own usage
    c_per_run, c_lv = 0, 'pause'
    if codex.get('used') is not None and codex.get('resets_at') and not codex_out:
        c_head = max(0.0, 100 - codex['used'] - RESERVE)
        c_h = work_hours(now, dt.datetime.fromtimestamp(codex['resets_at'] / 1000, tz), cfg, night)
        c_rate = c_head / max(c_h, 1.0)
        c_lv, cwhy = spend_level(c_rate, 'codex', 'normal' if c_head > 0 else 'pause')
        if c_lv == 'fast' and not in_hours: c_lv = 'normal'
        c_per_run = CAPS[c_lv][0]
        why.append(f"codex: {codex['used']}% used, resets {codex['reset']}, {c_rate:.1f} points per working hour affordable; " + cwhy.split(': ', 1)[1])
    elif codex_out:
        why.append('codex: used up; its work falls to Claude')
    return dict(level=lv, max_new_workers_per_run=per_run, daily_budget_factor=factor, daily_workers=daily, why=why,
                codex_level=c_lv, codex_max_new_workers_per_run=c_per_run,
                claude=claude, codex=codex, active_claude_account=active, codex_reset_credits=credits)


def main():
    a = sys.argv[1:]
    p = load(OUT, None)
    stale = not p or time.time() - p.get('t', 0) > 1800
    if '--refresh' in a or stale:
        try:
            p = compute()
        except Exception as e:
            p = dict(level='slow', max_new_workers_per_run=1, daily_budget_factor=0.5, daily_workers=UNKNOWN_DAILY,
                     why=[f'could not read accounts ({type(e).__name__}): treated as unknown'])
        p['t'] = time.time(); p['computed_at'] = dt.datetime.now().isoformat(timespec='minutes')
        tmp = OUT + '.tmp'; json.dump(p, open(tmp, 'w'), indent=1); os.replace(tmp, OUT)
        try:
            tot = sum(x['used'] for x in p.get('claude', []) if x.get('used') is not None)
            accts = {x['account']: x.get('used') for x in p.get('claude', [])}
            with open(HIST, 'a') as f:
                f.write(json.dumps({'t': p['t'], 'claude_used_total': tot, 'accounts': accts,
                                    'codex_used': (p.get('codex') or {}).get('used'), 'started': started_total(),
                                    'level': p['level']}) + '\n')
        except Exception as e:                    # never silent again: this line is what the pace learns from
            print(f'pace: could not write {HIST}: {type(e).__name__}: {e}', file=sys.stderr)
    if '--gate' in a:
        if p['level'] == 'pause': print('skip: pace is pause (' + '; '.join(p['why'][-2:]) + ')'); sys.exit(1)
        print(f"pace {p['level']}"); sys.exit(0)
    if '--json' in a: print(json.dumps(p, indent=1)); return
    d = p.get('daily_workers')
    print(f"Pace: {p['level'].upper()}  (Claude: max {p.get('max_new_workers_per_run')} new workers per run, "
          f"{'no daily count' if d is None else f'{d} per project today'}; Codex: {p.get('codex_level', '?')}, "
          f"max {p.get('codex_max_new_workers_per_run', '?')} per run)  computed {p.get('computed_at')}")
    for w in p['why']: print('  - ' + w)


if __name__ == '__main__':
    main()
