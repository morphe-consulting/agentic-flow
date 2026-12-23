#!/usr/bin/env python3
"""The BMAD canary: install the latest BMAD Method and set a repository up with it, end to end.

BMAD's installer takes each module from the module repository's main branch, so what a project gets changes
from day to day. This runs the real installer and BMAD's own setup in a fresh folder, then `init`, and fails
loudly at the first step that no longer works. It is run nightly (.github/workflows/canary.yml) and by hand:

    python3 workflow/tests/canary_bmad7.py --keep

Not a unit test: it needs the network, Node (npx), uv and git, and is not collected by `unittest discover`.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

MANAGE = Path(__file__).resolve().parents[1]/'manage.py'
INSTALL_SECONDS, SECONDS = 600, 300
REVIEWER = 'bmad-code-review'
SKILLS = (REVIEWER, 'bmad-build', 'bmad-build-auto', 'bmad-agent-dev')
SKILL_FOLDERS = ('.agents/skills', '.claude/skills')
REVIEW_TEXT = 'agentic-flow qa-file'
GIT = ['git', '-c', 'user.name=canary', '-c', 'user.email=canary@example.invalid', '-c', 'commit.gpgsign=false']


class Failed(Exception):
    pass


class Run:
    def __init__(self, scenario, home, package):
        self.scenario, self.package = scenario, package
        self.repo = home/scenario; self.repo.mkdir()
        self.answers = home/f'{scenario}-answers.toml'
        self.env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), CI='1', PYTHONDONTWRITEBYTECODE='1')

    def fail(self, step, why, command=None, code=None, output=''):
        lines = [f'CANARY FAILED: scenario "{self.scenario}", step {step}', f'  {why}']
        if command is not None: lines.append('  command: ' + ' '.join(str(part) for part in command))
        if code is not None: lines.append(f'  exit code: {code}')
        if output.strip(): lines += ['  last 40 lines of its output:'] + ['    ' + line for line in output.splitlines()[-40:]]
        raise Failed('\n'.join(lines))

    def run(self, step, command, seconds=SECONDS, check=True):
        # (exit code, stdout, stdout and stderr together). A command that cannot start or does not finish fails the step.
        print(f'[{self.scenario}] {step}', flush=True)
        try:
            done = subprocess.run([str(part) for part in command], cwd=self.repo, env=self.env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=seconds)
        except subprocess.TimeoutExpired as error:
            both = b''.join(part or b'' for part in (error.stdout, error.stderr)).decode('utf-8', 'replace')
            self.fail(step, f'the command did not finish in {seconds} seconds', command, None, both)
        except OSError as error:
            self.fail(step, f'the command could not be started ({error})', command)
        out, err = done.stdout.decode('utf-8', 'replace'), done.stderr.decode('utf-8', 'replace')
        both = out + ('\n' if out and not out.endswith('\n') else '') + err
        if check and done.returncode != 0: self.fail(step, 'the command failed', command, done.returncode, both)
        return done.returncode, out, both

    # ---- the steps ----
    def empty_repository(self):
        self.run('a: git init', ['git', 'init', '-q', '.'])
        self.run('a: an empty commit', GIT + ['commit', '-q', '--allow-empty', '-m', 'empty'])

    def install(self, step):
        self.run(f"{step}: BMAD's installer ({self.package})",
                 ['npx', '-y', self.package, 'install', '-m', 'method', '-t', 'claude-code,codex', '-y'], INSTALL_SECONDS)

    def generation(self, step, expected):
        command = [sys.executable, MANAGE, 'bmad-generation', self.repo]
        code, out, both = self.run(f'{step}: bmad-generation says {expected}', command)
        if out.strip() != str(expected):
            self.fail(f'{step}: bmad-generation', f'expected {expected} on stdout, got {out.strip()!r}', command, code, both)

    def bmad_setup(self, step):
        skill = self.repo/'.agents/skills/bmad'; script = skill/'scripts/setup.py'
        if not script.is_file():
            self.fail(f"{step}: BMAD's setup", f"BMAD's setup script is not where it was ({script}): the installer changed what it lays down")
        base = ['uv', 'run', '--no-cache', '.agents/skills/bmad/scripts/setup.py', '--project-root', self.repo, '--skill', skill]
        command = base + ['--list-config-questions']
        code, out, both = self.run(f"{step}: BMAD's setup lists its questions", command)
        try:
            questions = json.loads(out)
            if not isinstance(questions, list): raise ValueError('not a list')
            answers = {}
            for question in questions:
                module, key, default = question['module'], question['key'], question.get('default')
                if key == 'repo_topology' and default in (None, ''): default = 'monorepo'
                answers.setdefault(module, {})[key] = default
        except (ValueError, KeyError, TypeError) as error:
            self.fail(f"{step}: BMAD's setup lists its questions",
                      f'its output is not the JSON list of questions (module, key, default) it was ({error!r})', command, code, both)
        self.answers.write_text(''.join(
            f'[modules.{json.dumps(module)}]\n' + ''.join(f'{json.dumps(key)} = {toml_value(value)}\n' for key, value in keys.items()) + '\n'
            for module, keys in answers.items()), encoding='utf-8')
        self.run(f"{step}: BMAD's setup, unattended ({sum(len(keys) for keys in answers.values())} answers)",
                 base + ['--module-answers', self.answers])
        for rel in ('_bmad/config.toml', '_bmad/scripts/resolve_customization.py'):
            if not (self.repo/rel).is_file():
                self.fail(f"{step}: BMAD's setup", f"BMAD's setup exited 0 but {rel} is not there")

    def init(self, step, what):
        command = [sys.executable, MANAGE, 'init', self.repo]
        code, out, both = self.run(f'{step}: init ({what})', command)
        return command, code, both

    def init_configures(self, step):
        command, code, both = self.init(step, 'configures the review')
        if "checked by BMAD's resolver" not in both:
            self.fail(f'{step}: init', 'init did not say the review is "checked by BMAD\'s resolver"', command, code, both)
        for bad in ('NOT COVERED', 'not yet configured'):
            if bad in both: self.fail(f'{step}: init', f'init said "{bad}"', command, code, both)
        found = re.search(r"configured in its team files for (.+?), and checked by BMAD's resolver", both)
        named = [skill for skill in SKILLS if found and re.search(rf'(?<![\w-]){re.escape(skill)}(?![\w-])', found.group(1))]
        if not named: self.fail(f'{step}: init', 'init did not name the skills it configured', command, code, both)
        return named

    def rendered(self, step, skills):
        # BMAD's own renderer for each configured skill: the review must be in what an agent is given.
        where = {}
        script = self.repo/'_bmad/scripts/render_skill.py'
        for skill in skills:
            folder = next((self.repo/base/skill for base in SKILL_FOLDERS if (self.repo/base/skill/'SKILL.md').is_file()), None)
            if folder is None: continue   # named by init but not installed as files here
            command = [sys.executable, script, '--project-root', self.repo, '--skill', folder]
            code, out, both = self.run(f"{step}: BMAD renders {skill}", command)
            if REVIEW_TEXT in out: where[skill] = 'stdout'; continue
            render = self.repo/'_bmad/render'/skill
            files = [path for path in sorted(render.rglob('*')) if path.is_file()
                     and REVIEW_TEXT in path.read_bytes().decode('utf-8', 'replace')] if render.is_dir() else []
            if not files:
                self.fail(f'{step}: BMAD renders {skill}', f'"{REVIEW_TEXT}" is neither in what the renderer printed nor in a file under '
                          f'{render}: the review init wrote does not reach the rendered skill', command, code, both)
            where[skill] = ', '.join(str(path.relative_to(self.repo)) for path in files)
        if not where: self.fail(f'{step}: BMAD renders the skills', f'none of {", ".join(skills)} is installed as files in {self.repo}')
        return where

    def commits(self):
        # The BMAD commit(s) the installer recorded for the reviewer in skills-lock.json.
        try: lock = json.loads((self.repo/'skills-lock.json').read_text(encoding='utf-8'))
        except (OSError, ValueError) as error: return f'skills-lock.json not readable ({error})'
        found = []
        def walk(node, inside):
            if isinstance(node, dict):
                inside = inside or node.get('name') == REVIEWER or node.get('skill') == REVIEWER
                for key, value in node.items():
                    if isinstance(value, str) and inside and re.fullmatch(r'[0-9a-f]{7,40}', value) and re.search(r'commit|sha|rev|ref', key, re.I):
                        if value not in found: found.append(value)
                    walk(value, inside or key == REVIEWER)
            elif isinstance(node, list):
                for value in node: walk(value, inside)
        walk(lock, False)
        return ', '.join(found) or f'no commit recorded for {REVIEWER}'

    # ---- the scenarios ----
    def fresh(self):
        self.empty_repository()
        self.install('b')
        self.generation('c', 7)
        self.bmad_setup('d')
        return self.rendered('f', self.init_configures('e'))

    def upgrade(self):
        self.empty_repository()
        self.init('a', 'the BMAD 6 baseline')
        self.generation('a', 6)
        self.run('a: add', ['git', 'add', '-A'])
        self.run('a: commit the BMAD 6 project', GIT + ['commit', '-q', '--allow-empty', '-m', 'BMAD 6 baseline'])
        self.install('b')
        self.generation('b', 7)
        before = tree(self.repo/'_bmad/custom')
        command, code, both = self.init('c', 'BMAD 6 files still here')
        if 'not yet configured' not in both or 'BMAD 6 files are still here' not in both:
            self.fail('c: init', 'init did not say the review is "not yet configured" because BMAD 6 files are still here', command, code, both)
        after = tree(self.repo/'_bmad/custom')
        if after != before:
            changed = sorted(name for name in set(before) | set(after) if before.get(name) != after.get(name))
            self.fail('c: init', f"init wrote under _bmad/custom while the review was not ready: {', '.join(changed)}", command, code, both)
        self.bmad_setup('d')
        skill = self.repo/'.agents/skills/bmad'
        self.run("d: BMAD's clean-up of BMAD 6",
                 ['uv', 'run', '--no-cache', '.agents/skills/bmad/scripts/migrate_v6.py', '--project-root', self.repo, '--skill', skill,
                  '--root', self.repo/'.agents/skills', '--root', self.repo/'.claude/skills', '--clean'])
        return self.rendered('f', self.init_configures('e'))


def toml_value(value):
    if isinstance(value, bool): return 'true' if value else 'false'
    if isinstance(value, (int, float)): return repr(value)
    if isinstance(value, list): return '[' + ', '.join(toml_value(item) for item in value) + ']'
    return json.dumps('' if value is None else str(value))   # a JSON string is a valid TOML basic string


def tree(folder):
    # Every file under folder as {relative path: bytes}; a link as its target.
    found = {}
    if not folder.is_dir() or folder.is_symlink(): return {'.': os.readlink(folder).encode()} if folder.is_symlink() else found
    for path in sorted(folder.rglob('*')):
        rel = str(path.relative_to(folder))
        if path.is_symlink(): found[rel] = b'link:' + os.readlink(path).encode()
        elif path.is_file(): found[rel] = path.read_bytes()
        else: found[rel] = b'folder'
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--only', choices=['fresh', 'upgrade'])
    parser.add_argument('--keep', action='store_true', help='do not delete the temporary folder; print its path')
    parser.add_argument('--package', default='bmad-method@latest', help='the npm package the installer is run from')
    args = parser.parse_args(argv)
    for tool in ('git', 'npx', 'uv'):
        if not shutil.which(tool): print(f'CANARY CANNOT RUN: {tool} is not on PATH', file=sys.stderr); return 2
    home = Path(tempfile.mkdtemp(prefix='bmad-canary-')).resolve()
    if args.keep: print(f'kept: {home}', flush=True)
    results = []
    try:
        for scenario in ([args.only] if args.only else ['fresh', 'upgrade']):
            run = Run(scenario, home, args.package)
            where = getattr(run, scenario)()
            results.append(f'canary ok: {scenario}: {REVIEWER} at BMAD commit {run.commits()}; the review is rendered in '
                           + '; '.join(f'{skill} ({place})' for skill, place in where.items()))
    except Failed as failure:
        for line in results: print(line, flush=True)
        print(failure, file=sys.stderr, flush=True)
        return 1
    finally:
        if not args.keep: shutil.rmtree(home, ignore_errors=True)
    for line in results: print(line, flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
