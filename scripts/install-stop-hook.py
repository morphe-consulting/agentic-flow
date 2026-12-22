#!/usr/bin/env python3
"""Install (or remove) the fast-test Stop hook in every Claude config on this machine (decision 119).

    python3 scripts/install-stop-hook.py            dry run: list the settings files it would change
    python3 scripts/install-stop-hook.py --apply    add the hook (backs each file up first)
    python3 scripts/install-stop-hook.py --remove   take it out again

Claude configs found: ~/.claude, every folder under the agent runner's claude-profiles, and any folder
listed in its claude-observed-config-dirs.json. Other settings in each file are left as they are.
"""
import json, os, pathlib, shutil, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import afp_lib as af

REPO = af.REPO
HOME = pathlib.Path.home()
RDIR = af.runner_dir()
if af.SYSTEM == 'Windows':
    HOOK = f'"{sys.executable}" "{REPO / "scripts" / "stop_hook_tests.py"}"'
else:
    HOOK = str(REPO / 'scripts' / 'stop-hook-tests.sh')
MARK = ('stop-hook-tests', 'stop_hook_tests')


def config_dirs():
    dirs = {HOME / '.claude'}
    prof = RDIR / 'claude-profiles'
    if prof.is_dir():
        for p in prof.iterdir():
            if p.is_dir(): dirs.add(p)
    obs = RDIR / 'claude-observed-config-dirs.json'
    try:
        data = json.loads(obs.read_text())
        items = data if isinstance(data, list) else list(data.values()) if isinstance(data, dict) else []
        for x in items:
            if isinstance(x, str): dirs.add(pathlib.Path(os.path.expanduser(x)))
            elif isinstance(x, dict) and isinstance(x.get('path'), str): dirs.add(pathlib.Path(os.path.expanduser(x['path'])))
    except Exception:
        pass
    return sorted(d for d in dirs if d.is_dir())


def has_hook(s):
    return any(m in json.dumps(g) for g in (s.get('hooks') or {}).get('Stop', []) for m in MARK)


def main():
    apply, remove = '--apply' in sys.argv, '--remove' in sys.argv
    stamp = time.strftime('%Y%m%d-%H%M%S')
    dirs = config_dirs()
    if not dirs:
        print('no Claude settings folders yet: start Claude Code once, then run this again')
    for d in dirs:
        f = d / 'settings.json'
        try: s = json.loads(f.read_text()) if f.exists() else {}
        except Exception as e:
            print(f'SKIP  {f}: not valid JSON ({e})'); continue
        present = has_hook(s)
        if remove:
            if not present: print(f'ok    {f}: no hook'); continue
            s['hooks']['Stop'] = [g for g in s['hooks']['Stop'] if not any(m in json.dumps(g) for m in MARK)]
            if not s['hooks']['Stop']: del s['hooks']['Stop']
            action = 'removed'
        else:
            if present: print(f'ok    {f}: hook already installed'); continue
            s.setdefault('hooks', {}).setdefault('Stop', []).append(
                {'hooks': [{'type': 'command', 'command': HOOK, 'timeout': 900}]})
            action = 'installed'
        if not (apply or remove):
            print(f'would install  {f}'); continue
        if f.exists(): shutil.copy2(f, f.with_name(f'settings.json.bak-{stamp}'))
        tmp = f.with_suffix('.tmp'); tmp.write_text(json.dumps(s, indent=2) + '\n'); os.replace(tmp, f)
        print(f'{action:9} {f}')
    if not (apply or remove): print('\nNothing changed. Re-run with --apply.')
    else: print('\nTakes effect for Claude sessions started from now on.')


if __name__ == '__main__':
    main()
