#!/usr/bin/env python3
"""PreToolUse hook (cloud sessions): before a Codex review handoff runs, make sure Codex is
signed in, so a review doesn't quietly fall back to Claude just because this fresh
cloud machine has no Codex sign-in. Covers `afp workflow review|review-file`, `executable-workflow qa|qa-file`,
`manage.py qa|qa-file` and running any repo's `qa-runner.cjs` with node (reading or
searching that file is not a review and is let through).

Skipped in QA sessions, bmad-loop runs (unattended), when /tmp/codex-signin.skip exists
(the user chose to skip Codex for this session) or AGENTIC_FLOW_CODEX_SIGNIN_GUARD=0
(or EXECUTABLE_CODEX_SIGNIN_GUARD=0)."""
import json
import os
import re
import shutil
import subprocess
import sys

QA_COMMAND = re.compile(
    r'(\bnode\s+(?:--\S+\s+)*\S*qa-runner\.cjs|(?:executable-workflow|agentic-flow)\s+qa(-file)?\b|manage\.py\s+qa(-file)?\b'
    r'|\bafp\s+workflow\s+review(-file)?\b)')
SKIP_FILE = '/tmp/codex-signin.skip'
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
    if ('1' in (os.environ.get('EXECUTABLE_QA_SESSION'), os.environ.get('AGENTIC_FLOW_REVIEW_SESSION')) or os.environ.get('BMAD_LOOP_TASK_ID')
            or '0' in (os.environ.get('EXECUTABLE_CODEX_SIGNIN_GUARD'), os.environ.get('AGENTIC_FLOW_CODEX_SIGNIN_GUARD'))
            or os.path.exists(SKIP_FILE)):
        return
    if not shutil.which('codex'):
        if not os.path.exists(BOOTSTRAP_DONE):
            deny('Codex is still installing in the background (about a minute after the '
                 'session starts). Wait 30 seconds and run the review command again.')
        return  # install finished without Codex: genuinely unavailable, fallback applies
    try:
        signed_in = subprocess.run(['codex', 'login', 'status'], capture_output=True,
                                   timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return
    if signed_in:
        return
    deny("Codex isn't signed in on this cloud machine, so this review would fall back to "
         "Claude. Run `codex-signin` (or, if it doesn't exist, `nohup codex login "
         "--device-auth > /tmp/codex-signin.log 2>&1 &`, wait 10 seconds and read "
         "/tmp/codex-signin.log), show the user the link and one-time code, and ask them with "
         "AskUserQuestion to approve it (options: 'Approved' / 'Skip Codex this session'). "
         "When `codex login status` succeeds, run the review command again. If they skip, run "
         "`touch /tmp/codex-signin.skip` and run the review command again; the Claude fallback "
         "then applies.")


if __name__ == '__main__':
    main()
