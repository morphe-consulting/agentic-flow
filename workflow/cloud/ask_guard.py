#!/usr/bin/env python3
"""Stop hook (cloud sessions): if the reply ends by asking the user something in plain
text instead of using AskUserQuestion, send Claude back once to ask it properly.

Off when AGENTIC_FLOW_ASK_GUARD=0 (or EXECUTABLE_ASK_GUARD=0), in bmad-loop and QA sessions (unattended), and on
the second stop in a row (stop_hook_active), so it can never loop."""
import json
import os
import re
import sys

ASK_TOOL = 'AskUserQuestion'
REASON = (
    "You ended by asking the user something in plain text. They want every question that "
    "needs their answer or decision asked with the AskUserQuestion tool (2-4 options, "
    "recommended option first) so they can answer in the prompt. Ask it now with "
    "AskUserQuestion and don't repeat the rest of your reply. If the question was "
    "rhetorical or AskUserQuestion isn't available here, just stop.")


def is_prompt(entry):
    """A real user prompt (not a tool result) starts a new turn."""
    if entry.get('type') != 'user':
        return False
    content = (entry.get('message') or {}).get('content')
    if isinstance(content, str):
        return True
    return isinstance(content, list) and any(
        isinstance(b, dict) and b.get('type') == 'text' for b in content)


def last_turn(path):
    used_ask, text = False, ''
    try:
        with open(path, encoding='utf-8') as fh:
            for line in fh:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if is_prompt(entry):
                    used_ask, text = False, ''
                    continue
                if entry.get('type') != 'assistant':
                    continue
                for block in (entry.get('message') or {}).get('content') or []:
                    if not isinstance(block, dict):
                        continue
                    if block.get('type') == 'tool_use' and block.get('name') == ASK_TOOL:
                        used_ask = True
                    elif block.get('type') == 'text' and block.get('text', '').strip():
                        text = block['text']
    except OSError:
        pass
    return used_ask, text


def ends_with_question(text):
    text = re.sub(r'```.*?```', '', text, flags=re.S)
    lines = [l.strip().strip('*_>`) ').strip() for l in text.strip().splitlines()]
    lines = [l for l in lines if l]
    return any(l.endswith('?') for l in lines[-3:])


def main():
    try:
        payload = json.loads(sys.stdin.read() or '{}')
    except ValueError:
        payload = {}
    if (payload.get('stop_hook_active') or '0' in (os.environ.get('EXECUTABLE_ASK_GUARD'), os.environ.get('AGENTIC_FLOW_ASK_GUARD'))
            or os.environ.get('BMAD_LOOP_TASK_ID')
            or '1' in (os.environ.get('EXECUTABLE_QA_SESSION'), os.environ.get('AGENTIC_FLOW_REVIEW_SESSION'))):
        return
    used_ask, text = last_turn(payload.get('transcript_path') or '')
    if not text and isinstance(payload.get('last_assistant_message'), str):
        text = payload['last_assistant_message']
    if not used_ask and ends_with_question(text):
        print(json.dumps({'decision': 'block', 'reason': REASON}))


if __name__ == '__main__':
    main()
