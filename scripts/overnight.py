#!/usr/bin/env python3
"""The overnight switch: let scheduled automations run outside business hours.

    scripts/overnight.py on [--project NAME ...] [--until 2026-12-21T06:00] [--tz America/Chicago]
    scripts/overnight.py off
    scripts/overnight.py status

Business hours come from this machine's install settings (default weekdays 8:00 to before 18:00).
Outside them, every automation gated by precheck-hours.sh skips at no cost unless this switch is on.
`on` with no --project covers every project; with no --until it ends when the next working day starts.
The switch is a file in the agent runner's folder on this machine (overnight.json), not part of this
repository. It is read on each precheck, so it takes effect on the next scheduled run.
"""
import argparse, datetime as dt, json, os, pathlib, sys
from zoneinfo import ZoneInfo
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import afp_lib as af

CFG = af.load()
F = str(af.runner_dir(CFG) / 'overnight.json')
TZ = CFG['timezone']


def status():
    try:
        o = json.load(open(F))
    except Exception:
        print('Overnight switch: OFF (business hours only)'); return
    tz = ZoneInfo(o.get('tz', TZ))
    until = dt.datetime.fromisoformat(o['until']).replace(tzinfo=tz)
    live = dt.datetime.now(tz) < until
    print(f"Overnight switch: {'ON' if live else 'EXPIRED'} for {', '.join(o.get('projects', ['all']))} "
          f"until {o['until']} {o.get('tz', TZ)} (turned on {o.get('turned_on', '?')})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['on', 'off', 'status'])
    ap.add_argument('--project', action='append')
    ap.add_argument('--until')
    ap.add_argument('--tz', default=TZ)
    a = ap.parse_args()
    if a.action == 'status':
        return status()
    if a.action == 'off':
        if os.path.exists(F): os.remove(F)
        return status()
    tz = ZoneInfo(a.tz); now = dt.datetime.now(tz)
    if a.until:
        until = dt.datetime.fromisoformat(a.until)
        if until.replace(tzinfo=tz) <= now: sys.exit('--until is in the past')
    else:
        h = af.business_hours(CFG)            # the start of the next working day
        until = now.replace(hour=h['start'], minute=0, second=0, microsecond=0, tzinfo=None)
        if until <= now.replace(tzinfo=None): until += dt.timedelta(days=1)
        while until.isoweekday() not in h['days']: until += dt.timedelta(days=1)
    os.makedirs(os.path.dirname(F), exist_ok=True)
    json.dump({'projects': a.project or ['all'], 'until': until.strftime('%Y-%m-%dT%H:%M'), 'tz': a.tz,
               'turned_on': now.strftime('%Y-%m-%dT%H:%M')}, open(F, 'w'), indent=1)
    status()


if __name__ == '__main__':
    main()
