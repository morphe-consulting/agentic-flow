#!/usr/bin/env python3
"""PreToolUse hook (cloud sessions): before a review handoff runs, make sure Codex and Grok are
signed in, so a review pass doesn't quietly fall back to Claude just because this fresh
cloud machine has no sign-in. Covers `afp workflow review|review-file`, `executable-workflow qa|qa-file`,
`manage.py qa|qa-file` and running any repo's `qa-runner.cjs` with node (reading or
searching that file is not a review and is let through).

Each provider is checked on its own. Skipped in QA sessions and bmad-loop runs (unattended); Codex
is also skipped when /tmp/codex-signin.skip exists or AGENTIC_FLOW_CODEX_SIGNIN_GUARD=0 (or
EXECUTABLE_CODEX_SIGNIN_GUARD=0); Grok when /tmp/grok-signin.skip exists or
AGENTIC_FLOW_GROK_SIGNIN_GUARD=0 (or EXECUTABLE_GROK_SIGNIN_GUARD=0)."""
import json
import os
import re
import shutil
import subprocess
import sys

QA_COMMAND = re.compile(
    r'(\bnode\s+(?:--\S+\s+)*\S*qa-runner\.cjs|(?:executable-workflow|agentic-flow)\s+qa(-file)?\b|manage\.py\s+qa(-file)?\b'
    r'|\bafp\s+workflow\s+review(-file)?\b)')
BOOTSTRAP_DONE = '/tmp/executable-workflow-bootstrap.done'


def deny(reason):
    print(json.dumps({'hookSpecificOutput': {
        'hookEventName': 'PreToolUse',
        'permissionDecision': 'deny',
        'permissionDecisionReason': reason}}))


def main():
    try:
        payload = json.loads(sys.stdin.read() or '{}')
    except ValueError:
        return
    command = ((payload.get('tool_input') or {}).get('command') or '')
    if payload.get('tool_name') != 'Bash' or not QA_COMMAND.search(command):
        return
    if ('1' in (os.environ.get('EXECUTABLE_QA_SESSION'), os.environ.get('AGENTIC_FLOW_REVIEW_SESSION')) or os.environ.get('BMAD_LOOP_TASK_ID')):
        return
    for provider in PROVIDERS:
        reason = check(provider)
        if reason:
            deny(reason)
            return


def grok_signed_in():
    out = subprocess.run(['grok', 'models'], capture_output=True, text=True, timeout=30)
    text = (out.stdout or '') + (out.stderr or '')
    return out.returncode == 0 and 'logged in' in text.lower() and 'not logged in' not in text.lower()


def codex_signed_in():
    return subprocess.run(['codex', 'login', 'status'], capture_output=True, timeout=20).returncode == 0


PROVIDERS = {
    'codex': dict(label='Codex', skip='/tmp/codex-signin.skip', envs=('EXECUTABLE_CODEX_SIGNIN_GUARD', 'AGENTIC_FLOW_CODEX_SIGNIN_GUARD'),
                  signed_in=codex_signed_in, script='codex-signin', manual='codex login --device-auth', log='/tmp/codex-signin.log',
                  status='codex login status', fallback_from='Codex'),
    'grok': dict(label='Grok', skip='/tmp/grok-signin.skip', envs=('EXECUTABLE_GROK_SIGNIN_GUARD', 'AGENTIC_FLOW_GROK_SIGNIN_GUARD'),
                 signed_in=grok_signed_in, script='grok-signin', manual='grok login --device-auth', log='/tmp/grok-signin.log',
                 status='grok models', fallback_from='Grok'),
}


def check(name):
    p = PROVIDERS[name]
    binary = name
    if '0' in tuple(os.environ.get(e) for e in p['envs']) or os.path.exists(p['skip']):
        return None
    if not shutil.which(binary):
        if not os.path.exists(BOOTSTRAP_DONE):
            return (p['label'] + ' is still installing in the background (about a minute after the '
                    'session starts). Wait 30 seconds and run the review command again.')
        return None  # install finished without it: genuinely unavailable, fallback applies
    try:
        if p['signed_in']():
            return None
    except (OSError, subprocess.TimeoutExpired):
        return None
    return ("%s isn't signed in on this cloud machine, so that review pass would fall back to "
            "Claude. Run `%s` (or, if it doesn't exist, `nohup %s > %s 2>&1 &`, wait 10 seconds and read "
            "%s), show the user the link and one-time code, and ask them with "
            "AskUserQuestion to approve it (options: 'Approved' / 'Skip %s this session'). "
            "When `%s` succeeds, run the review command again. If they skip, run "
            "`touch %s` and run the review command again; the Claude fallback "
            "then applies to that pass." % (p['label'], p['script'], p['manual'], p['log'], p['log'],
                                           p['label'], p['status'], p['skip']))


if __name__ == '__main__':
    main()
