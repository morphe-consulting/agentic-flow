import fcntl, json, os, shlex, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_tiers as t

def git(root, *a): subprocess.run(['git', *a], cwd=root, check=True, capture_output=True)

class Classify(unittest.TestCase):
    def test_docs_only_is_tier_0(self):
        self.assertEqual(t.classify(['README.md', 'docs/a/b.txt'], 0, {})[0], 0)
    def test_small_change_is_tier_1(self):
        self.assertEqual(t.classify(['apps/web/src/a.ts', 'apps/web/src/a.test.ts'], 40, {})[0], 1)
    def test_two_packages_is_tier_2(self):
        tier, why = t.classify(['apps/web/src/a.ts', 'packages/ui/b.ts'], 40, {})
        self.assertEqual(tier, 2); self.assertIn('2 packages', why[0])
    def test_many_files_or_lines_is_tier_2(self):
        self.assertEqual(t.classify([f'apps/web/f{i}.ts' for i in range(9)], 10, {})[0], 2)
        self.assertEqual(t.classify(['apps/web/a.ts'], 301, {})[0], 2)
    def test_risky_paths_are_tier_3(self):
        for f in ['pnpm-lock.yaml', 'db/migrate/1_x.rb', '.github/workflows/ci.yml', 'apps/api/migrations/0001.sql', 'apps/web/package.json', 'tsconfig.base.json']:
            self.assertEqual(t.classify([f, 'README.md'], 1, {})[0], 3, f)
    def test_huge_change_is_tier_3(self):
        self.assertEqual(t.classify([f'apps/web/f{i}.ts' for i in range(41)], 10, {})[0], 3)
        self.assertEqual(t.classify(['apps/web/a.ts'], 2001, {})[0], 3)
    def test_release_branch_is_tier_3_but_docs_stay_0(self):
        self.assertEqual(t.classify(['apps/web/a.ts'], 1, {}, 'release/1.2')[0], 3)
        self.assertEqual(t.classify(['README.md'], 1, {}, 'release/1.2')[0], 0)
    def test_project_config_overrides_defaults(self):
        self.assertEqual(t.classify(['src/billing/x.ts'], 1, {'full_paths': ['src/billing/**']})[0], 3)
        self.assertEqual(t.classify(['a.ts', 'b.ts', 'c.ts'], 1, {'small_max_files': 2})[0], 2)
    def test_a_leading_slash_anchors_a_pattern_at_the_root(self):
        cfg = {'full_paths': ['/package.json', '/tools/**'], 'docs': ['/README.md']}
        self.assertEqual(t.classify(['package.json'], 1, cfg)[0], 3); self.assertEqual(t.classify(['web/package.json'], 1, cfg)[0], 1)
        self.assertEqual(t.classify(['tools/x/y.py'], 1, cfg)[0], 3); self.assertEqual(t.classify(['a/tools/y.py'], 1, cfg)[0], 1)
        self.assertEqual(t.classify(['README.md'], 1, cfg)[0], 0); self.assertEqual(t.classify(['pkg/README.md'], 1, cfg)[0], 1)
    def test_remote_slug_handles_hosts_and_drops_credentials(self):
        self.assertEqual(t.remote_slug('https://github.com/o/r.git'), ('github.com', 'o/r'))
        self.assertEqual(t.remote_slug('git@ghe.example.com:o/r.git'), ('ghe.example.com', 'o/r'))
        self.assertEqual(t.remote_slug('https://user:secret@ghe.example.com/o/r'), ('ghe.example.com', 'o/r'))
        self.assertEqual(t.remote_slug('ssh://git@ghe.example.com:22/o/r.git'), ('ghe.example.com', 'o/r'))
        self.assertEqual(t.remote_slug('/tmp/somewhere/origin.git'), (None, None))

class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = str(Path(self.tmp.name).resolve())
        os.environ['TEST_TIER_NO_REPORT'] = '1'
        os.environ['TEST_TIER_LOCK'] = str(Path(self.root) / '.lock'); t.LOCK = Path(os.environ['TEST_TIER_LOCK'])
        self._load = t.os.getloadavg; t.os.getloadavg = lambda: (0.0, 0.0, 0.0)  # tests must not depend on how busy the machine is
        git(self.root, 'init', '-q', '-b', 'main'); git(self.root, 'config', 'user.email', 'a@b.c'); git(self.root, 'config', 'user.name', 'x')
        self.write('.test-tiers.json', json.dumps({'commands': {'1': ['echo one {related_tests} >> ran.log'], '2': ['echo two >> ran.log'], '3': ['echo three >> ran.log']}}))
        self.write('.gitignore', 'ran.log\n.lock*\nbin/\ngh.log\n'); self.write('src/a.js', '1\n'); self.write('src/a.test.js', '1\n'); self.write('src/b.js', '1\n')
        git(self.root, 'add', '-A'); git(self.root, 'commit', '-qm', 'base'); git(self.root, 'switch', '-qc', 'work')
    def tearDown(self): t.os.getloadavg = self._load; self.tmp.cleanup()
    def write(self, name, text):
        p = Path(self.root) / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
    def commit(self, name, text):
        self.write(name, text); git(self.root, 'add', '-A'); git(self.root, 'commit', '-qm', name)
    def go(self): return t.run(self.root, t.decide(self.root, 'main'), say=lambda m: None)
    def ran(self): p = Path(self.root) / 'ran.log'; return p.read_text().split('\n')[:-1] if p.exists() else []

    def test_small_change_runs_only_related_tests_and_reuses_receipt(self):
        self.commit('src/a.js', '2\n')
        self.assertEqual(self.go(), 0); self.assertEqual(self.ran(), ['one src/a.test.js'])
        self.assertEqual(self.go(), 0); self.assertEqual(len(self.ran()), 1)  # same commit: not run twice
    def test_base_setting_scopes_the_change_to_the_named_branch(self):
        # work is cut from staging, which is far ahead of main: only work's own change must count
        git(self.root, 'switch', '-qc', 'staging', 'main'); self.commit('package-lock.json', '{}\n')
        git(self.root, 'switch', '-qc', 'feature'); self.commit('src/a.js', '2\n')
        self.assertEqual(t.decide(self.root)['tier'], 3)  # no origin/HEAD, falls back; lockfile in range
        cfg = json.loads((Path(self.root) / '.test-tiers.json').read_text()); cfg['base'] = 'staging'
        self.write('.test-tiers.json', json.dumps(cfg)); d = t.decide(self.root)
        self.assertEqual(d['files'], ['src/a.js']); self.assertEqual(d['tier'], 1)
        self.assertEqual(t.decide(self.root, 'main')['tier'], 3)  # an explicit base still wins
        cfg['base'] = 'nope'; self.write('.test-tiers.json', json.dumps(cfg)); self.assertEqual(t.decide(self.root)['tier'], 3)
    def test_small_change_without_related_test_goes_up_a_tier(self):
        self.commit('src/b.js', '2\n'); self.assertEqual(self.go(), 0); self.assertEqual(self.ran(), ['two'])
    def test_docs_run_nothing(self):
        self.commit('README.md', 'hi\n'); self.assertEqual(self.go(), 0); self.assertEqual(self.ran(), [])
    def test_lockfile_runs_full_and_failure_is_reported(self):
        self.commit('package-lock.json', '{}\n'); self.assertEqual(self.go(), 0); self.assertEqual(self.ran(), ['three'])
        self.write('.test-tiers.json', json.dumps({'commands': {'3': ['false']}})); git(self.root, 'add', '-A'); git(self.root, 'commit', '-qm', 'cfg')
        self.assertEqual(self.go(), 1); self.assertFalse(t.read_receipt(self.root, t.decide(self.root, 'main')['head'])['ok'])
    def hold(self):
        """Hold the machine lock from another open file, as another heavy run would."""
        p = t.lock_file(); p.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(p, os.O_RDWR | os.O_CREAT); fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.write(fd, json.dumps({'pid': 1, 'cwd': 'other run'}).encode()); return fd
    def test_heavy_run_waits_for_a_live_holder_and_starts_once_it_is_gone(self):
        fd = self.hold()
        self.assertFalse(t.acquire_host(0, lambda m: None))
        os.close(fd)  # the holder exits: the kernel drops its lock, nothing to clean up
        self.commit('package-lock.json', '{}\n'); self.assertEqual(self.go(), 0)
    def test_a_lock_file_left_by_a_crashed_run_is_not_a_lock(self):
        t.lock_file().parent.mkdir(parents=True, exist_ok=True); t.lock_file().write_text(json.dumps({'pid': 999999, 'cwd': 'gone'}))
        self.assertTrue(t.acquire_host(0, lambda m: None)); t.release_host()
    def test_concurrent_heavy_runs_get_the_lock_one_at_a_time(self):
        probe = ('import sys, time; sys.path.insert(0, sys.argv[1]); import test_tiers as t; from pathlib import Path; '
                 't.LOCK = Path(sys.argv[2]); t.os.getloadavg = lambda: (0.0, 0.0, 0.0); '
                 'got = t.acquire_host(0, lambda m: None); print(int(got), flush=True); time.sleep(1.5); t.release_host()')
        here = str(Path(t.__file__).resolve().parent)
        runs = [subprocess.Popen([sys.executable, '-c', probe, here, str(t.LOCK)], stdout=subprocess.PIPE, text=True) for _ in range(6)]
        got = [int(r.communicate()[0].strip()) for r in runs]
        self.assertEqual(sum(got), 1, got)
    def test_heavy_run_does_not_start_on_an_overloaded_machine(self):
        t.os.getloadavg = lambda: (10000.0, 0.0, 0.0)
        self.commit('package-lock.json', '{}\n'); d = t.decide(self.root, 'main'); d['config']['load_wait_minutes'] = 0
        self.assertEqual(t.run(self.root, d, say=lambda m: None), 3); self.assertEqual(self.ran(), [])
        self.assertTrue(t.acquire_host(0, lambda m: None) is False)  # still overloaded, and nothing was left held
    def test_uncommitted_changes_are_not_certified_as_the_commit(self):
        self.write('.test-tiers.json', json.dumps({'commands': {n: ['test "$(cat src/a.js)" = 1 && echo ok >> ran.log'] for n in ('1', '2', '3')}}))
        git(self.root, 'add', '-A'); git(self.root, 'commit', '-qm', 'cfg')
        self.commit('src/a.js', 'broken\n'); head = t.decide(self.root, 'main')['head']
        self.write('src/a.js', '1\n')  # the fix, not committed: it must not make the broken commit pass
        self.assertEqual(self.go(), 1); r = t.read_receipt(self.root, head); self.assertFalse(r['ok'])
        self.assertEqual((Path(self.root) / 'src/a.js').read_text(), '1\n')  # the working copy is left alone
    def test_a_commit_during_the_run_records_no_receipt(self):
        self.commit('src/a.js', '2\n'); d = t.decide(self.root, 'main')
        d['config']['commands']['1'] = [f'echo one >> ran.log && git -C {shlex.quote(self.root)} commit -q --allow-empty -m sneaky']
        self.assertEqual(t.run(self.root, d, say=lambda m: None), 1); self.assertIsNone(t.read_receipt(self.root, d['head']))
    def test_report_posts_once_and_marks_the_receipt(self):
        self.commit('src/a.js', '2\n'); self.assertEqual(self.go(), 0); head = t.decide(self.root, 'main')['head']
        git(self.root, 'remote', 'add', 'origin', 'https://github.com/example/repo.git')
        fake = Path(self.root) / 'bin'; fake.mkdir(); (fake / 'gh').write_text('#!/bin/sh\necho "$@" >> "%s/gh.log"\n' % self.root); (fake / 'gh').chmod(0o755)
        old = os.environ['PATH']; os.environ['PATH'] = f'{fake}:{old}'
        try:
            self.assertTrue(t.report_status(self.root, head)); self.assertTrue(t.report_status(self.root, head))
        finally: os.environ['PATH'] = old
        log = (Path(self.root) / 'gh.log').read_text().splitlines()
        self.assertEqual(len(log), 1); self.assertIn(f'repos/example/repo/statuses/{head}', log[0]); self.assertIn('state=success', log[0])

    def fake_gh(self, body):
        fake = Path(self.root) / 'bin'; fake.mkdir(exist_ok=True); (fake / 'gh').write_text('#!/bin/sh\necho "$@" >> "%s/gh.log"\n%s\n' % (self.root, body)); (fake / 'gh').chmod(0o755)
        old = os.environ['PATH']; os.environ['PATH'] = f'{fake}:{old}'; self.addCleanup(os.environ.__setitem__, 'PATH', old)
    def test_line_count_uses_the_projects_docs_list(self):
        self.write('.test-tiers.json', json.dumps({'docs': ['notes/**'], 'commands': {}})); git(self.root, 'add', '-A'); git(self.root, 'commit', '-qm', 'cfg')
        self.commit('notes/big.yaml', 'x\n' * 5000); self.commit('src/a.js', '2\n')
        d = t.decide(self.root, 'main'); self.assertLess(d['lines'], 10)
    def test_related_tests_for_python_nested_rails_and_dunder_tests(self):
        for f in ('pkg/util.py', 'tests/unit/test_util.py', 'web/app/models/user.rb', 'web/test/models/user_test.rb', 'ui/x.ts', 'ui/__tests__/x.test.ts'): self.write(f, '1\n')
        git(self.root, 'add', '-A'); git(self.root, 'commit', '-qm', 'more')
        self.assertEqual(t.related_tests(['pkg/util.py'], self.root), ['tests/unit/test_util.py'])
        self.assertEqual(t.related_tests(['web/app/models/user.rb'], self.root), ['web/test/models/user_test.rb'])
        self.assertEqual(t.related_tests(['web/app/models/user.rb', 'pkg/util.py'], self.root, 'web/'), ['test/models/user_test.rb'])
        self.assertEqual(t.related_tests(['ui/x.ts'], self.root), ['ui/__tests__/x.test.ts'])
        d = {'config': t.DEFAULTS, 'files': ['web/app/models/user.rb'], 'base': 'b', 'head': 'h'}
        self.assertEqual(t.expand('cd web && bin/rails test {related_tests:web/}', d, self.root), 'cd web && bin/rails test test/models/user_test.rb')
    def compare(self, mode, base_ok):
        # "check" passes only when the file ok exists; at the base it exists or not depending on base_ok.
        git(self.root, 'switch', '-q', 'main')
        self.write('.test-tiers.json', json.dumps({'base_compare': mode, 'worktree_setup': ['echo setup >> "%s/ran.log"' % self.root],
                                                   'commands': {'3': ['test -f ok', 'echo after >> "%s/ran.log"' % self.root]}}))
        if base_ok: self.write('ok', '1\n')
        git(self.root, 'add', '-A'); git(self.root, 'commit', '-qm', 'cfg'); git(self.root, 'switch', '-qC', 'work')
        if base_ok: git(self.root, 'rm', '-q', 'ok')
        self.commit('package-lock.json', '{}\n'); code = self.go()
        return code, t.read_receipt(self.root, t.decide(self.root, 'main')['head'])
    def test_base_compare_allows_a_failure_that_also_fails_at_the_base(self):
        code, r = self.compare('allow', base_ok=False)
        self.assertEqual(code, 0); self.assertEqual(r['base_failures'], 1); self.assertEqual(self.ran(), ['after', 'setup'])
        self.assertFalse((Path(self.root) / '.git/test-tier-worktrees/base').exists())
    def test_base_compare_still_fails_a_new_failure(self):
        code, r = self.compare('allow', base_ok=True); self.assertEqual(code, 1); self.assertEqual(r['base_failures'], 0)
    def test_base_compare_report_never_passes_a_failing_run(self):
        code, r = self.compare('report', base_ok=False); self.assertEqual(code, 1); self.assertEqual(r['base_failures'], 1)
    def test_enterprise_host_is_passed_to_gh(self):
        self.commit('src/a.js', '2\n'); self.assertEqual(self.go(), 0); head = t.decide(self.root, 'main')['head']
        git(self.root, 'remote', 'add', 'origin', 'https://ghe.example.com/o/r.git'); self.fake_gh('')
        self.assertTrue(t.report_status(self.root, head))
        self.assertIn('--hostname ghe.example.com repos/o/r/statuses/', (Path(self.root) / 'gh.log').read_text())
    def test_pr_tests_a_commit_made_on_the_server_without_touching_this_checkout(self):
        origin = str(Path(self.tmp.name).resolve().parent / (Path(self.root).name + '-origin.git')); self.addCleanup(subprocess.run, ['rm', '-rf', origin])
        git(self.root, 'init', '-q', '--bare', origin); git(self.root, 'remote', 'add', 'origin', origin); git(self.root, 'push', '-q', 'origin', 'main')
        self.commit('src/a.js', '2\n'); head = t.decide(self.root, 'main')['head']
        git(self.root, 'push', '-q', 'origin', 'HEAD:refs/pull/7/head'); git(self.root, 'switch', '-q', 'main'); git(self.root, 'branch', '-qD', 'work')
        self.fake_gh('case "$*" in *"pr view"*) echo \'{"headRefOid":"%s","baseRefName":"main","isCrossRepository":false,"author":{"login":"bot"}}\';; esac' % head)
        code = t.run_pr(self.root, 7, say=lambda m: None)
        self.assertEqual(code, 1)  # ran and passed, but a local-path origin has nowhere to post the status
        r = t.read_receipt(self.root, head); self.assertTrue(r['ok']); self.assertEqual(r['tier'], 1)
        self.assertEqual(subprocess.run(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], cwd=self.root, capture_output=True, text=True).stdout.strip(), 'main')
    def test_overlapping_pr_checks_do_not_remove_each_others_checkout(self):
        origin = str(Path(self.tmp.name).resolve().parent / (Path(self.root).name + '-origin2.git')); self.addCleanup(subprocess.run, ['rm', '-rf', origin])
        git(self.root, 'init', '-q', '--bare', origin); git(self.root, 'remote', 'add', 'origin', origin); git(self.root, 'push', '-q', 'origin', 'main')
        self.commit('src/a.js', '2\n'); head = t.decide(self.root, 'main')['head']
        git(self.root, 'push', '-q', 'origin', 'HEAD:refs/pull/7/head'); git(self.root, 'switch', '-q', 'main'); git(self.root, 'branch', '-qD', 'work')
        # Another check of the same pull request is mid-run in its own checkout.
        other = Path(self.root) / '.git' / 'test-tier-worktrees' / 'pr-7'
        git(self.root, 'worktree', 'add', '-q', '--detach', str(other), head); (other / 'in-use').write_text('busy')
        self.fake_gh('case "$*" in *"pr view"*) echo \'{"headRefOid":"%s","baseRefName":"main","isCrossRepository":false,"author":{"login":"bot"}}\';; esac' % head)
        t.run_pr(self.root, 7, say=lambda m: None)
        self.assertEqual((other / 'in-use').read_text(), 'busy')
        self.assertEqual([p.name for p in other.parent.iterdir()], ['pr-7'])  # this run removed only its own
    def test_uncommitted_settings_do_not_decide_what_certifies_the_commit(self):
        self.write('.test-tiers.json', json.dumps({'commands': {n: ['false'] for n in ('1', '2', '3')}}))
        git(self.root, 'add', '-A'); git(self.root, 'commit', '-qm', 'failing cfg')
        self.commit('src/a.js', '2\n'); head = t.decide(self.root, 'main')['head']
        self.write('.test-tiers.json', json.dumps({'commands': {n: ['true'] for n in ('1', '2', '3')}}))  # not committed
        self.assertEqual(self.go(), 1); self.assertFalse(t.read_receipt(self.root, head)['ok'])
    def test_an_untracked_helper_cannot_make_an_incomplete_commit_pass(self):
        self.write('.test-tiers.json', json.dumps({'commands': {n: ['test -f src/helper.js && echo ok >> ran.log'] for n in ('1', '2', '3')}}))
        git(self.root, 'add', '-A'); git(self.root, 'commit', '-qm', 'cfg')
        self.commit('src/a.js', '2\n'); head = t.decide(self.root, 'main')['head']
        self.write('src/helper.js', 'needed\n')  # never committed
        self.assertEqual(self.go(), 1); self.assertFalse(t.read_receipt(self.root, head)['ok'])
    def test_cleanup_leaves_other_worktree_registrations_alone(self):
        away = Path(self.tmp.name) / 'elsewhere'; git(self.root, 'worktree', 'add', '-q', '--detach', str(away), 'HEAD')
        moved = Path(self.tmp.name) / 'unmounted'; away.rename(moved)  # its folder is briefly gone
        head = t.decide(self.root, 'main')['head']
        wt = t.temp_worktree(self.root, head, 'head', [], dict(os.environ), lambda m: None); t.drop_worktree(self.root, wt)
        listed = subprocess.run(['git', 'worktree', 'list', '--porcelain'], cwd=self.root, capture_output=True, text=True).stdout
        self.assertIn(str(away.resolve()), listed); self.assertNotIn(str(wt), listed)
    def test_pr_on_a_release_branch_gets_the_full_suite_and_ignores_a_smaller_receipt(self):
        origin = str(Path(self.tmp.name).resolve().parent / (Path(self.root).name + '-origin3.git')); self.addCleanup(subprocess.run, ['rm', '-rf', origin])
        git(self.root, 'init', '-q', '--bare', origin); git(self.root, 'remote', 'add', 'origin', origin); git(self.root, 'push', '-q', 'origin', 'main')
        self.commit('src/a.js', '2\n'); head = t.decide(self.root, 'main')['head']
        p = t.receipt_path(self.root, head); p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({'head': head, 'tier': 1, 'ok': True}))  # from the small-change run on a feature branch
        git(self.root, 'push', '-q', 'origin', 'HEAD:refs/pull/8/head'); git(self.root, 'switch', '-q', 'main'); git(self.root, 'branch', '-qD', 'work')
        self.fake_gh('case "$*" in *"pr view"*) echo \'{"headRefOid":"%s","headRefName":"release/1.2","baseRefName":"main","isCrossRepository":false,"author":{"login":"bot"}}\';; esac' % head)
        t.run_pr(self.root, 8, say=lambda m: None)
        self.assertEqual(t.read_receipt(self.root, head)['tier'], 3)
    def test_setup_output_in_the_clean_checkout_does_not_start_another(self):
        self.write('.test-tiers.json', json.dumps({'worktree_setup': ['echo made > generated.txt'],
                                                   'commands': {n: ['test -f generated.txt'] for n in ('1', '2', '3')}}))
        git(self.root, 'add', '-A'); git(self.root, 'commit', '-qm', 'cfg')
        self.commit('src/a.js', '2\n'); head = t.decide(self.root, 'main')['head']
        self.write('scratch.txt', 'x\n')  # untracked here: the run moves to a clean checkout, once
        made = []; real = t.temp_worktree
        t.temp_worktree = lambda *a, **k: made.append(1) or real(*a, **k); self.addCleanup(setattr, t, 'temp_worktree', real)
        self.assertEqual(self.go(), 0); self.assertEqual(len(made), 1); self.assertTrue(t.read_receipt(self.root, head)['ok'])
    def test_the_reporter_is_told_which_commit_was_tested(self):
        self.write('.test-tiers.json', json.dumps({'report': 'commit-status', 'commands': {n: ['true'] for n in ('1', '2', '3')}}))
        git(self.root, 'add', '-A'); git(self.root, 'commit', '-qm', 'cfg')
        self.commit('src/a.js', '2\n'); tested = t.decide(self.root, 'main')['head']
        self.write('scratch.txt', 'x\n')  # isolated run, while this checkout may move on
        spawned = []; real = t.subprocess.Popen
        t.subprocess.Popen = lambda args, *a, **k: spawned.append(args) if 'report' in args else real(args, *a, **k); self.addCleanup(setattr, t.subprocess, 'Popen', real)
        os.environ.pop('TEST_TIER_NO_REPORT'); self.addCleanup(os.environ.__setitem__, 'TEST_TIER_NO_REPORT', '1')
        self.assertEqual(self.go(), 0)
        self.assertEqual(len(spawned), 1); args = spawned[0]
        self.assertEqual(args[args.index('--head') + 1], tested); self.assertEqual(args[args.index('--project') + 1], self.root)
        # The reporter posts for that commit even after the checkout has moved on.
        self.commit('src/b.js', '2\n'); asked = []; real_report = t.report_status
        t.report_status = lambda root, head, **k: asked.append(head) or True; self.addCleanup(setattr, t, 'report_status', real_report)
        t.main(['report', '--project', self.root, '--head', tested]); self.assertEqual(asked, [tested])
    def test_pr_from_a_fork_is_refused(self):
        self.fake_gh('echo \'{"headRefOid":"abc","baseRefName":"main","isCrossRepository":true,"author":{"login":"x"}}\'')
        self.assertEqual(t.run_pr(self.root, 9, say=lambda m: None), 2)

if __name__ == '__main__': unittest.main()
