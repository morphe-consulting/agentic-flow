"""No real host sampling, project workers, provider/ClickUp calls or live state."""
import json
import fcntl
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from contextlib import ExitStack
import io

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import host_capacity as hc
import precheck_hours as ph
import host_pressure_precheck as hp


class PressureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name).resolve()
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.cache = self.root / 'cache'
        self.cfg = {'projects': {'Project': {'repo': str(self.repo), 'scheduled_host_precheck': True}},
                    'host_capacity': {}}
        self.sample = lambda **kw: hc.Sample(**(dict(captured=time.monotonic(), cores=14, memory_gib=64,
            available_gib=40, load=2, swap_gib=0, io_pressure=0, disk_free_gib=100,
            io_tps=100 if sys.platform == 'darwin' else None) | kw))

    def check(self, project='Project'):
        return hp.evaluate(self.cfg, project, self.cache)

    def test_default_disabled_without_telemetry(self):
        for enabled in ({}, {'scheduled_host_precheck': False}):
            self.cfg['projects']['Project'] = enabled
            with patch('host_capacity.collect') as collect:
                self.assertIsNone(self.check())
                collect.assert_not_called()
        self.assertFalse(self.cache.exists())

    def test_alias_and_ambiguous_or_invalid_flags_hold(self):
        with patch('host_capacity.collect') as collect:
            for name in ('project', 'Project Old'):
                self.assertFalse(self.check(name)[0])
            self.cfg['projects']['project'] = {}
            self.assertFalse(self.check()[0])
            del self.cfg['projects']['project']
            self.cfg['projects']['Project']['scheduled_host_precheck'] = 'true'
            self.assertFalse(self.check()[0])
            collect.assert_not_called()

    def test_exact_enrolled_legacy_prefix_conflicts_hold_before_sampling(self):
        # Both registry orders, and both directions of enrollment: the legacy
        # tracker recognizes both names for "Project Web", but only exact
        # enrollment is authoritative for the pressure precheck.
        short = {'repo': str(self.repo)}
        long = {'repo': str(self.repo), 'scheduled_host_precheck': True}
        cases = [
            [('Project', short), ('Project Web', long)],
            [('Project Web', long), ('Project', short)],
            [('Project', long), ('Project Web', short)],
            [('Project Web', short), ('Project', long)],
            [('Project', long), ('Project Web', long)],
        ]
        for items in cases:
            with self.subTest(items=items):
                self.cfg['projects'] = dict(items)
                with patch('host_capacity.collect') as collect:
                    self.assertEqual(self.check('Project Web'), (False, 'ambiguous project enrollment'))
                    collect.assert_not_called()
                self.assertFalse(self.cache.exists())

    def test_invalid_other_project_flag_holds_unrelated_caller(self):
        self.cfg['projects']['Project']['scheduled_host_precheck'] = 1
        self.assertEqual(self.check('Other'), (False, 'invalid project enrollment'))

    def test_unrelated_unknown_keeps_legacy(self):
        self.assertIsNone(self.check('Other'))

    def test_opt_in_holds_unsupported_python_or_os_before_import(self):
        with patch.object(hp.sys, 'version_info', (3, 9, 0)), patch('host_capacity.collect') as c:
            self.assertFalse(self.check()[0])
            c.assert_not_called()
        with patch.object(hp.sys, 'platform', 'win32'), patch('host_capacity.collect') as c:
            self.assertFalse(self.check()[0])
            c.assert_not_called()

    def test_policy_and_repo_validation(self):
        for item in ('missing', '', str(self.root / 'absent')):
            self.cfg['projects']['Project']['repo'] = item
            with patch('host_capacity.collect') as c:
                self.assertFalse(self.check()[0]); c.assert_not_called()
        self.cfg['projects']['Project']['repo'] = str(self.repo)
        for policy in ({'mode': 'invalid'}, {'reserve_fraction': True}, {'bogus': 1}):
            self.cfg['host_capacity'] = policy
            with patch('host_capacity.collect') as c:
                self.assertFalse(self.check()[0]); c.assert_not_called()

    def test_pressure_zero_one_and_two_units(self):
        with patch('host_pressure_precheck.shutil.disk_usage', return_value=(0,0,100*hc.GIB)):
            for load, allowed in ((15,False),(13,False),(12,True)):
                if self.cache.exists():
                    (self.cache/'snapshot.json').unlink()
                with patch('host_capacity.collect', side_effect=lambda *_: self.sample(load=load)):
                    self.assertEqual(self.check()[0], allowed)

    def test_one_shared_sample_disk_each_project(self):
        repo2 = self.root / 'other'; repo2.mkdir()
        self.cfg['projects']['Other'] = {'repo':str(repo2),'scheduled_host_precheck':True}
        with patch('host_capacity.collect', side_effect=lambda *_: self.sample()) as c, \
            patch('host_pressure_precheck.shutil.disk_usage', side_effect=lambda p:(0,0,(100 if p==self.repo else 1)*hc.GIB)):
            self.assertTrue(self.check()[0]); self.assertFalse(self.check('Other')[0])
            self.assertEqual(c.call_count, 1)
        self.assertFalse((self.cache/'ledger.json').exists())

    def test_cache_corruption_preserved_and_no_resample(self):
        self.cache.mkdir(mode=0o700)
        path = self.cache / 'snapshot.json'
        path.write_text('{"version":1,"version":1}')
        path.chmod(0o600)
        with patch('host_capacity.collect') as c:
            self.assertFalse(self.check()[0]); c.assert_not_called()
        self.assertEqual(path.read_text(), '{"version":1,"version":1}')

    def test_expired_future_or_changed_policy_refresh(self):
        with patch('host_pressure_precheck.shutil.disk_usage', return_value=(0,0,100*hc.GIB)), \
            patch('host_capacity.collect',side_effect=lambda *_: self.sample()) as c:
            self.assertTrue(self.check()[0])
            path = self.cache / 'snapshot.json'
            for wall in (time.time()-60,time.time()+60):
                rec = json.loads(path.read_text()); rec['wall']=wall
                path.write_text(json.dumps(rec))
                self.assertTrue(self.check()[0])
            self.cfg['host_capacity']['max_units']=5
            self.assertTrue(self.check()[0])
            self.assertEqual(c.call_count,4)

    def test_stale_new_or_failed_collection_holds_and_no_snapshot(self):
        with patch('host_capacity.collect',side_effect=lambda *_: self.sample(captured=time.monotonic()-60)):
            self.assertFalse(self.check()[0]); self.assertFalse((self.cache/'snapshot.json').exists())
        with patch('host_capacity.collect',side_effect=hc.Unavailable('private text')):
            result=self.check(); self.assertFalse(result[0]); self.assertNotIn('private text', result[1])

    def test_symlink_snapshot_holds(self):
        self.cache.mkdir(mode=0o700)
        target=self.root/'target'; target.write_text('x')
        (self.cache/'snapshot.json').symlink_to(target)
        with patch('host_capacity.collect') as c:
            self.assertFalse(self.check()[0]); c.assert_not_called()
        self.assertEqual(target.read_text(),'x')

    def test_concurrent_miss_only_one_collection(self):
        entered=threading.Event(); release=threading.Event(); results=[]
        def collect(*_):
            entered.set(); release.wait(2); return self.sample()
        with patch('host_capacity.collect',side_effect=collect) as c, \
            patch('host_pressure_precheck.shutil.disk_usage',return_value=(0,0,100*hc.GIB)):
            a=threading.Thread(target=lambda: results.append(self.check())); a.start()
            self.assertTrue(entered.wait(1))
            b=threading.Thread(target=lambda: results.append(self.check())); b.start()
            release.set(); a.join(3); b.join(3)
            self.assertFalse(a.is_alive() or b.is_alive())
            self.assertEqual(c.call_count,1)
            self.assertEqual(len(results),2)
            self.assertTrue(all(x[0] for x in results))

    def test_busy_lock_never_samples(self):
        self.cache.mkdir(mode=0o700)
        lock = self.cache / 'sample.lock'
        lock.touch(mode=0o600)
        with lock.open('r+') as fd:
            fcntl.flock(fd, fcntl.LOCK_EX)
            with patch.object(hp, 'LOCK_WAIT_SECONDS', 0), patch('host_capacity.collect') as c:
                self.assertEqual(self.check(), (False, 'sampler busy'))
                c.assert_not_called()

    def test_lock_late_wakeup_skips_even_if_now_available(self):
        clocks=iter([0,0,4])
        with patch.object(hp.time,'monotonic',side_effect=lambda: next(clocks)), \
            patch.object(hp.time,'sleep'), \
            patch('fcntl.flock',side_effect=[BlockingIOError(),None]) as lock, \
            patch('host_capacity.collect') as c:
            self.assertEqual(self.check(),(False,'sampler busy'))
            self.assertEqual(lock.call_count,1); c.assert_not_called()

    def test_invalid_corrupt_mode_and_bad_snapshot_values_hold(self):
        with patch('host_pressure_precheck.shutil.disk_usage',return_value=(0,0,100*hc.GIB)), \
            patch('host_capacity.collect',side_effect=lambda *_: self.sample()) as c:
            self.assertTrue(self.check()[0])
            path = self.cache / 'snapshot.json'
            rec = json.loads(path.read_text()); rec['sample']['cores']=True
            path.write_text(json.dumps(rec))
            self.assertFalse(self.check()[0]); self.assertEqual(c.call_count,1)
            self.assertEqual(json.loads(path.read_text()),rec)

    def test_fresh_telemetry_expires_before_final_decision(self):
        with patch('host_capacity.collect',side_effect=lambda *_: self.sample()), \
            patch('host_pressure_precheck.shutil.disk_usage',return_value=(0,0,100*hc.GIB)), \
            patch.object(hp,'fresh',side_effect=[True,True,False]), \
            patch.object(hc.Gate,'capacity',return_value=(6,'weighted capacity')) as capacity:
            self.assertEqual(self.check(),(False,'stale telemetry'))
            capacity.assert_called_once()

    def test_missing_config_holds_before_downstream_real_loader(self):
        missing=self.root/'missing.json'
        # The new strict gate must not change ordinary legacy callers.
        with patch.object(ph.af,'config_path',return_value=missing):
            self.assertEqual(ph.af.load(strict=True)['projects'],{})
        with patch.object(sys,'argv',['precheck','Project']), \
            patch.object(ph.af,'config_path',return_value=missing), \
            patch.object(hp,'evaluate') as check, patch.object(ph,'in_hours') as hours, \
            patch('sys.stdout',io.StringIO()):
            with self.assertRaises(SystemExit) as ex: ph.main()
            self.assertEqual(ex.exception.code,1)
            check.assert_not_called(); hours.assert_not_called()

    def test_invalid_config_does_not_use_old_default_or_hotfix(self):
        with patch.object(sys,'argv',['precheck','Project']), \
            patch.object(ph.af,'load',side_effect=ValueError('invalid')) as load, \
            patch.object(hp,'evaluate') as check, patch.object(ph,'hotfixes') as hotfix, \
            patch('sys.stdout',io.StringIO()):
            with self.assertRaises(SystemExit) as ex: ph.main()
            self.assertEqual(ex.exception.code,1)
            load.assert_called_once_with(strict=True, require_present=True)
            check.assert_not_called(); hotfix.assert_not_called()

    def test_opted_in_report_global_still_checks_and_hotfix_passes_only_after_gate(self):
        self.cfg['host_capacity']['mode']='report'
        with patch.object(sys,'argv',['precheck','Project','--space','team','space']), \
            patch.object(ph.af,'load',return_value=self.cfg), \
            patch.object(hp,'evaluate',return_value=(True,'pressure clear')) as check, \
            patch.object(ph,'in_hours',return_value=(False,None)), \
            patch.object(ph,'overnight_on',return_value=None), \
            patch.object(ph,'hotfixes',return_value=1) as hotfix, patch('sys.stdout',io.StringIO()):
            with self.assertRaises(SystemExit) as ex: ph.main()
            self.assertEqual(ex.exception.code,0)
            check.assert_called_once_with(self.cfg,'Project'); hotfix.assert_called_once()

    def test_hold_precedes_every_downstream_path(self):
        with ExitStack() as stack:
            stack.enter_context(patch.object(sys,'argv',['precheck','Project','--space','team','space','--','next']))
            stack.enter_context(patch.object(ph.af,'load',return_value=self.cfg))
            stack.enter_context(patch.object(hp,'evaluate',return_value=(False,'pressure')))
            calls=[stack.enter_context(patch.object(obj,name)) for obj,name in
                   ((ph.af,'project_space'),(ph,'in_hours'),(ph,'overnight_on'),(ph,'hotfixes'),(ph.subprocess,'run'))]
            stack.enter_context(patch('sys.stdout',io.StringIO()))
            with self.assertRaises(SystemExit) as ex: ph.main()
            self.assertEqual(ex.exception.code,1)
            for call in calls: call.assert_not_called()

    def test_pass_keeps_pacer_and_chained_exit(self):
        with patch.object(sys,'argv',['precheck','Project','--space','team','space','--','not-real-next']), \
            patch.object(ph.af,'load',return_value=self.cfg),patch.object(hp,'evaluate',return_value=(True,'ok')), \
            patch.object(ph,'in_hours',return_value=(True,None)), \
            patch.object(ph.subprocess,'run',side_effect=[subprocess.CompletedProcess([],0,'pace',''),subprocess.CompletedProcess([],7)]) as run, \
            patch('sys.stdout',io.StringIO()):
            with self.assertRaises(SystemExit) as ex: ph.main()
            self.assertEqual(ex.exception.code,7); self.assertEqual(run.call_count,2)


if __name__ == '__main__':
    unittest.main()
