#!/usr/bin/env python3
"""Read-only context hook plus BMAD event relay; never provisions a project."""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent

ASK_RULE = ('\nWhen you need the user\'s answer, decision or feedback, ask with the '
            'AskUserQuestion tool (2-4 options, recommended first) instead of a '
            'question in plain text.\n')
CODEX_RULE = ('\nCodex needs its own sign-in on each cloud machine. Before a Codex review '
              'handoff, if `codex login status` says Not logged in, run `codex-signin` and '
              'ask the user to approve it; do not fall back to Claude only because Codex is '
              'signed out.\n')

def main():
    event = sys.argv[1] if len(sys.argv) > 1 else 'SessionStart'
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    # A repo relay already registered by bmad-loop owns its events. Avoid doubles.
    cwd = Path(payload.get('cwd') or os.getcwd()).resolve()
    local_relay = any((p / '.bmad-loop/bmad_loop_hook.py').exists()
                      for p in [cwd, *cwd.parents])
    if os.environ.get('BMAD_LOOP_TASK_ID') and not local_relay:
        subprocess.run([sys.executable, str(ROOT / 'relay.py'), event],
                       input=raw, text=True, check=False, timeout=2)
    if event != 'SessionStart':
        return
    policy = ROOT / 'POLICY.md'
    if '1' in (os.environ.get('EXECUTABLE_POLICY_POINTER'), os.environ.get('AGENTIC_FLOW_POLICY_POINTER')):
        # Cloud sessions show only ~2KB of hook context inline, so the full policy
        # would be cut off. Point at the file and make reading it mandatory.
        context = (
            '# agentic-flow workflow defaults\n\n'
            'This session follows the agentic-flow workflow policy (owner-approved, '
            f'adopted 2026-09-11). The full policy is in `{policy}`. Read that whole file '
            'before any implementation, grooming, review, pull request or merge work in '
            'this session, and follow it; it supersedes older workflow routing in '
            'repository files, and explicit user instructions still win. It is not '
            'inlined here because hook context is truncated at about 2KB.\n')
        context += ASK_RULE + CODEX_RULE
    else:
        context = policy.read_text()
    if '1' in (os.environ.get('EXECUTABLE_QA_SESSION'), os.environ.get('AGENTIC_FLOW_REVIEW_SESSION')):
        context += '\nYou are the independent read-only QA session. Do not bootstrap or delegate QA again.\n'
    print(json.dumps({'hookSpecificOutput': {
        'hookEventName': 'SessionStart', 'additionalContext': context}}))

if __name__ == '__main__':
    main()
