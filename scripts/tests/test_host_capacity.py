import multiprocessing as mp
import json
import fcntl
import os
import signal
from unittest.mock import patch
import pathlib
import sys
import subprocess
import tempfile
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import host_capacity as hc


def sample(**kw):
    values = dict(captured=time.monotonic(), cores=14, memory_gib=64,
                  available_gib=40, load=2, swap_gib=0, io_pressure=0,
                  disk_free_gib=100)
    return hc.Sample(**(values | kw))


def contender(path, start, result, finish, available=40, project_caps=None):
    gate = hc.Gate(pathlib.Path(path), hc.Policy(max_units=4, recovery_seconds=0, **({"project_caps": project_caps} if project_caps is not None else {})))
    with gate.ticket("race", "light") as ticket:
        start.wait()
        deadline = time.monotonic() + 1
        admitted = False
        while time.monotonic() < deadline:
            if gate.ready_to_sample(ticket):
                admitted = gate.attempt(ticket, sample(available_gib=available))["admitted"]
                if admitted:
                    break
            time.sleep(.01)
        result.put(admitted)
        finish.wait(5)


class CapacityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = pathlib.Path(self.tmp.name)
        self.gate = hc.Gate(self.path, hc.Policy(max_units=6, recovery_seconds=30))

    def test_weighted_and_fifo(self):
        with self.gate.ticket("one", "heavy") as one, self.gate.ticket("two", "heavy") as two, self.gate.ticket("three", "light") as three:
            self.assertTrue(self.gate.attempt(one, sample())["admitted"])
            self.assertFalse(self.gate.attempt(two, sample())["admitted"])
            self.assertFalse(self.gate.attempt(three, sample())["admitted"])
            one.close()
            self.assertTrue(self.gate.attempt(two, sample())["admitted"])
            self.assertTrue(self.gate.attempt(three, sample())["admitted"])

    def test_project_cap_one_preserves_fifo_and_distinct_projects(self):
        gate = hc.Gate(self.path, hc.Policy(max_units=6, project_caps={"enrolled": 1}))
        with gate.ticket("enrolled", "light") as first, gate.ticket("enrolled", "light") as second, gate.ticket("other", "light") as other:
            self.assertTrue(gate.attempt(first, sample())["admitted"])
            refused = gate.attempt(second, sample())
            self.assertFalse(refused["admitted"])
            self.assertEqual(refused["reason"], "project concurrency cap")
            self.assertFalse(gate.attempt(other, sample())["admitted"])  # FIFO remains
            first.close()
            self.assertTrue(gate.attempt(second, sample())["admitted"])
            self.assertTrue(gate.attempt(other, sample())["admitted"])

    def test_project_cap_two_and_weighted_host_stricter(self):
        gate = hc.Gate(self.path, hc.Policy(max_units=3, project_caps={"enrolled": 2}))
        with gate.ticket("enrolled", "standard") as first, gate.ticket("enrolled", "standard") as second:
            self.assertTrue(gate.attempt(first, sample())["admitted"])
            self.assertFalse(gate.attempt(second, sample())["admitted"])
            first.close()
            self.assertTrue(gate.attempt(second, sample())["admitted"])
        gate = hc.Gate(self.path, hc.Policy(max_units=6, project_caps={"enrolled": 2}))
        with gate.ticket("enrolled", "light") as first, gate.ticket("enrolled", "light") as second, gate.ticket("enrolled", "light") as third:
            self.assertTrue(gate.attempt(first, sample())["admitted"])
            self.assertTrue(gate.attempt(second, sample())["admitted"])
            self.assertFalse(gate.attempt(third, sample())["admitted"])

    def test_project_cap_higher_does_not_override_heavy_or_pressure(self):
        gate = hc.Gate(self.path, hc.Policy(max_units=6, project_caps={"enrolled": 3}))
        with gate.ticket("enrolled", "heavy") as first, gate.ticket("enrolled", "heavy") as second:
            self.assertTrue(gate.attempt(first, sample())["admitted"])
            self.assertFalse(gate.attempt(second, sample())["admitted"])
        with gate.ticket("enrolled", "light") as ticket:
            self.assertFalse(gate.attempt(ticket, sample(available_gib=4))["admitted"])

    def test_project_cap_lower_retains_existing_and_unenrolled_legacy(self):
        gate = hc.Gate(self.path, hc.Policy(max_units=6, project_caps={"enrolled": 2}))
        with gate.ticket("enrolled", "light") as first, gate.ticket("enrolled", "light") as second:
            self.assertTrue(gate.attempt(first, sample())["admitted"])
            self.assertTrue(gate.attempt(second, sample())["admitted"])
            changed = hc.Gate(self.path, hc.Policy(max_units=6, project_caps={"enrolled": 1}))
            self.assertTrue(changed.attempt(first, sample())["admitted"])
            self.assertTrue(changed.attempt(second, sample())["admitted"])
            with changed.ticket("enrolled", "light") as third:
                self.assertFalse(changed.attempt(third, sample())["admitted"])
            with changed.ticket("not-enrolled", "light") as other, changed.ticket("not-enrolled", "light") as other2:
                self.assertTrue(changed.attempt(other, sample())["admitted"])
                self.assertTrue(changed.attempt(other2, sample())["admitted"])

    def test_project_cap_invalid_and_policy_copies_input(self):
        for caps in ([], {"enrolled": True}, {"enrolled": 0}, {"enrolled": 7},
                     {"": 1}, {"x"*1025: 1}, {12: 1}, {"enrolled": 1.0},
                     {str(n): 1 for n in range(65)}):
            with self.subTest(caps=caps), self.assertRaises(hc.Unavailable):
                hc.Policy(project_caps=caps)
        caps = {"enrolled": 1}
        policy = hc.Policy(project_caps=caps)
        caps["enrolled"] = 6
        self.assertEqual(policy.project_caps["enrolled"], 1)

    def test_project_cap_policy_load_and_duplicate_keys(self):
        cfg = self.path / "config.json"
        with patch.object(hc.afp_lib, "config_path", return_value=cfg):
            cfg.write_text('{"host_capacity":{"project_caps":{"verified":1}}}')
            self.assertEqual(hc.load_policy()[1].project_caps, {"verified": 1})
            cfg.write_text('{"host_capacity":{"project_caps":{"verified":1,"verified":6}}}')
            with self.assertRaises(hc.Unavailable):
                hc.load_policy()

    def test_critical_pressure_then_hysteresis(self):
        with self.gate.ticket("one", "light") as ticket:
            now = time.monotonic()
            self.assertFalse(self.gate.attempt(ticket, sample(available_gib=4), now=now)["admitted"])
            for offset in range(5, 35, 5):
                self.assertFalse(self.gate.attempt(ticket, sample(captured=now+offset), now=now+offset)["admitted"])
            self.assertTrue(self.gate.attempt(ticket, sample(captured=now+35), now=now+35)["admitted"])

    def test_stale_sample_blocks(self):
        with self.gate.ticket("one", "light") as ticket:
            self.assertFalse(self.gate.attempt(ticket, sample(captured=time.monotonic()-60))["admitted"])

    def test_unknown_or_bad_state_fails_closed(self):
        (self.path / "ledger.json").write_text("{broken")
        with self.assertRaises(hc.Unavailable):
            with self.gate.ticket("one", "light"):
                pass

    def test_child_keeps_lease_when_wrapper_releases(self):
        with self.gate.ticket("one", "heavy") as one:
            self.assertTrue(self.gate.attempt(one, sample())["admitted"])
            child = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                                     stdin=subprocess.PIPE, pass_fds=(one.fd,))
            one.close()
            try:
                with self.gate.ticket("two", "heavy") as two:
                    self.assertFalse(self.gate.attempt(two, sample())["admitted"])
                    child.communicate(timeout=5)
                    self.assertTrue(self.gate.attempt(two, sample())["admitted"])
            finally:
                if child.poll() is None:
                    child.communicate(timeout=5)

    def test_adaptive_memory_and_io_reduce_capacity(self):
        with self.gate.ticket("one", "heavy") as one:
            self.assertFalse(self.gate.attempt(one, sample(available_gib=17))["admitted"])
            self.assertFalse(self.gate.attempt(one, sample(io_pressure=.15, available_gib=23))["admitted"])
            self.assertTrue(self.gate.attempt(one, sample())["admitted"])

    def test_existing_lease_retained_under_pressure(self):
        with self.gate.ticket("one", "standard") as one, self.gate.ticket("two", "light") as two:
            self.assertTrue(self.gate.attempt(one, sample())["admitted"])
            self.assertTrue(self.gate.attempt(one, sample(load=50))["admitted"])
            self.assertFalse(self.gate.attempt(two, sample(load=50))["admitted"])

    def test_lease_replacement_fails_closed(self):
        with self.gate.ticket("one", "heavy") as one:
            self.assertTrue(self.gate.attempt(one, sample())["admitted"])
            child = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                                     stdin=subprocess.PIPE, pass_fds=(one.fd,))
            one.close()
            try:
                lease = self.path / (one.token + ".lease")
                lease.rename(lease.with_suffix(".retained"))
                lease.touch()
                with self.assertRaises(hc.Unavailable):
                    with self.gate.ticket("two", "heavy"):
                        pass
            finally:
                child.communicate(timeout=5)

    def test_valid_json_ledger_tampering_detected(self):
        for key, changed in (("kind", "light"), ("status", "queued")):
            with self.subTest(key=key):
                with self.gate.ticket("one", "heavy") as one:
                    self.assertTrue(self.gate.attempt(one, sample())["admitted"])
                    path = self.path / "ledger.json"
                    original = path.read_text()
                    state = json.loads(original)
                    state["tickets"][0][key] = changed
                    path.write_text(json.dumps(state))
                    try:
                        with self.assertRaises(hc.Unavailable):
                            with self.gate.ticket("two", "heavy"):
                                pass
                    finally:
                        path.write_text(original)

    def test_recovery_gap_restarts_interval(self):
        with self.gate.ticket("one", "light") as ticket:
            now = time.monotonic()
            self.gate.attempt(ticket, sample(available_gib=1), now=now)
            self.gate.attempt(ticket, sample(captured=now+1), now=now+1)
            self.assertFalse(self.gate.attempt(ticket, sample(captured=now+60), now=now+60)["admitted"])

    def test_max_units_ceiling(self):
        self.assertEqual(hc.Policy(max_units=6).max_units, 6)
        with self.assertRaises(hc.Unavailable):
            hc.Policy(max_units=7)

    def test_only_fifo_head_samples(self):
        with self.gate.ticket("one", "light") as one, self.gate.ticket("two", "light") as two:
            self.assertTrue(self.gate.ready_to_sample(one))
            self.assertFalse(self.gate.ready_to_sample(two))
            self.gate.attempt(one, sample())
            self.assertTrue(self.gate.ready_to_sample(two))

    def test_exit_codes_are_not_retried(self):
        with self.gate.ticket("one", "light") as one:
            self.assertTrue(self.gate.attempt(one, sample())["admitted"])
            self.assertEqual(hc.run_workload([sys.executable, "-c", "raise SystemExit(75)"], one.fd), 74)
            self.assertEqual(hc.run_workload(["/nonexistent-mock-command"], one.fd), 126)

    def test_collector_dates_oldest_observation(self):
        with patch.object(hc.sys, "platform", "darwin"), patch.object(hc.time, "monotonic", side_effect=[100, 104]), patch.object(hc, "output", side_effect=[
                str(64 * hc.GIB), "14", "System-wide memory free percentage: 70%",
                "used = 0.00M", "disk0\nKB/t tps MB/s\n2 3 4"]), patch.object(hc.os, "getloadavg", return_value=(2, 2, 2)):
            observed = hc.collect(self.path, hc.Policy())
        self.assertEqual(observed.captured, 100)
        gate = hc.Gate(self.path, hc.Policy(freshness_seconds=1))
        with gate.ticket("one", "light") as one:
            self.assertFalse(gate.attempt(one, observed, now=104)["admitted"])

    def test_cli_deferral_never_launches(self):
        with patch.object(hc, "load_policy", return_value=("enforce", hc.Policy())), \
             patch.object(hc.pathlib.Path, "home", return_value=self.path), \
             patch.object(hc, "collect", return_value=sample(available_gib=1)), \
             patch.object(hc, "run_workload") as run, \
             patch.object(hc.sys, "argv", ["host_capacity.py", "--", "never-run"]):
            self.assertEqual(hc.main(), 75)
            run.assert_not_called()

    def test_completion_write_failure_not_deferred(self):
        with self.gate.ticket("one", "light") as one:
            self.assertTrue(self.gate.attempt(one, sample())["admitted"])
            with patch.object(hc.sys.stderr, "write", side_effect=OSError("broken log")):
                self.assertEqual(hc.run_workload([sys.executable, "-c", "pass"], one.fd), 0)

    def test_delayed_processing_does_not_count_as_healthy(self):
        with self.gate.ticket("one", "light") as ticket:
            now = time.monotonic()
            self.gate.attempt(ticket, sample(available_gib=1), now=now)
            self.gate.attempt(ticket, sample(captured=now+1), now=now+1)
            self.gate.attempt(ticket, sample(captured=now+11), now=now+11)
            self.assertFalse(self.gate.attempt(ticket, sample(captured=now+21), now=now+31)["admitted"])
            self.assertTrue(self.gate.attempt(ticket, sample(captured=now+31), now=now+31)["admitted"])

    def test_inconsistent_recovery_ledger_rejected(self):
        with self.gate.ticket("one", "light") as one:
            self.gate.attempt(one, sample(available_gib=1))
            path = self.path / "ledger.json"
            state = json.loads(path.read_text())
            state["healthy_since"] = state["last_sample"] - 100
            path.write_text(json.dumps(state))
            with self.assertRaises(hc.Unavailable):
                self.gate.attempt(one, sample())

    def test_oversized_project_rejected_before_registration(self):
        with self.assertRaises(hc.Unavailable):
            with self.gate.ticket("x" * 20000, "light"):
                pass
        with self.gate.ticket("valid", "light") as one:
            self.assertTrue(self.gate.attempt(one, sample())["admitted"])

    def test_wrapper_only_sigint_preserves_child_and_lease(self):
        ready, release, done = (self.path / name for name in ("ready", "release", "done"))
        worker = ("import pathlib,sys,time; r,q,d=map(pathlib.Path,sys.argv[1:]); "
                  "r.touch(); deadline=time.monotonic()+8; "
                  "exec('while not q.exists() and time.monotonic()<deadline: time.sleep(.02)'); "
                  "d.touch() if q.exists() else None; sys.exit(7 if q.exists() else 1)")
        script = """
import pathlib, sys
sys.path.insert(0, sys.argv[1])
import host_capacity as hc
from test_host_capacity import sample
gate = hc.Gate(pathlib.Path(sys.argv[2]), hc.Policy())
with gate.ticket("wrapper", "heavy") as ticket:
    assert gate.attempt(ticket, sample())["admitted"]
    sys.exit(hc.run_workload([sys.executable, "-c", sys.argv[3], *sys.argv[4:]], ticket.fd))
"""
        env = dict(os.environ, PYTHONPATH=str(pathlib.Path(__file__).resolve().parent))
        proc = subprocess.Popen([sys.executable, "-c", script, str(pathlib.Path(hc.__file__).parent),
                                 str(self.path), worker, str(ready), str(release), str(done)],
                                start_new_session=True, env=env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 5
            while not ready.exists() and time.monotonic() < deadline and proc.poll() is None:
                time.sleep(.02)
            self.assertTrue(ready.exists())
            os.kill(proc.pid, signal.SIGINT)
            time.sleep(.35)
            self.assertIsNone(proc.poll(), "wrapper exited on first wrapper-only SIGINT")
            os.kill(proc.pid, signal.SIGINT)
            time.sleep(.35)
            self.assertIsNone(proc.poll(), "wrapper exited on second wrapper-only SIGINT")
            with self.gate.ticket("other", "heavy") as other:
                self.assertFalse(self.gate.attempt(other, sample())["admitted"])
                release.touch()
                self.assertEqual(proc.wait(timeout=5), 7)
                self.assertTrue(done.exists(), "child did not finish normally")
                self.assertTrue(self.gate.attempt(other, sample())["admitted"])
        finally:
            release.touch()
            proc.wait(timeout=10)

    def test_orphan_blocks_registration_preserves_stale_and_ledger(self):
        with self.gate.ticket("stale", "light") as stale:
            stale_path = self.path / (stale.token + ".lease")
        ledger = self.path / "ledger.json"
        orphan = self.path / ("f" * 32 + ".lease")
        orphan.write_bytes(b"corrupted lease evidence")
        before = [(p, p.read_bytes(), p.stat().st_ino) for p in (ledger, stale_path, orphan)]
        with self.assertRaises(hc.Unavailable):
            with self.gate.ticket("one", "light"):
                pass
        for path, data, inode in before:
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(path.stat().st_ino, inode)

    def test_unregistered_valid_record_preserved(self):
        with self.gate.ticket("dropped", "heavy") as dropped:
            path = self.path / (dropped.token + ".lease")
        ledger = self.path / "ledger.json"
        state = json.loads(ledger.read_text())
        state["tickets"] = []
        ledger.write_text(json.dumps(state))
        original = path.read_bytes()
        with self.assertRaises(hc.Unavailable):
            with self.gate.ticket("other", "heavy"):
                pass
        self.assertEqual(path.read_bytes(), original)

    def test_orphan_blocks_existing_waiter(self):
        with self.gate.ticket("waiting", "light") as waiting:
            orphan = self.path / ("d" * 32 + ".lease")
            orphan.write_bytes(b"bad evidence")
            ledger = self.path / "ledger.json"
            before = ledger.read_bytes()
            for operation in (lambda: self.gate.ready_to_sample(waiting),
                              lambda: self.gate.attempt(waiting, sample())):
                with self.assertRaises(hc.Unavailable):
                    operation()
                self.assertEqual(orphan.read_bytes(), b"bad evidence")
                self.assertEqual(ledger.read_bytes(), before)

    def test_registered_stale_lease_reclaimed(self):
        with self.gate.ticket("queued", "light") as queued:
            qpath = self.path / (queued.token + ".lease")
        with self.gate.ticket("leased", "heavy") as leased:
            lpath = self.path / (leased.token + ".lease")
            self.assertTrue(self.gate.attempt(leased, sample())["admitted"])
            self.assertFalse(qpath.exists())
        with self.gate.ticket("new", "heavy") as new:
            self.assertFalse(lpath.exists())
            self.assertTrue(self.gate.attempt(new, sample())["admitted"])

    def test_reclaim_save_failure_preserves_lease(self):
        with self.gate.ticket("stale", "light") as stale:
            path = self.path / (stale.token + ".lease")
        before = path.read_bytes()
        with patch.object(self.gate, "save", side_effect=OSError("simulated write failure")):
            with self.assertRaises(OSError):
                with self.gate.ticket("new", "light"):
                    pass
        self.assertEqual(path.read_bytes(), before)

    def test_sigint_disposition_restored_and_child_default(self):
        original = signal.getsignal(signal.SIGINT)
        with self.gate.ticket("one", "light") as one:
            self.assertTrue(self.gate.attempt(one, sample())["admitted"])
            self.assertEqual(hc.run_workload([sys.executable, "-c",
                "import signal; assert signal.getsignal(signal.SIGINT)==signal.default_int_handler"], one.fd), 0)
            self.assertEqual(signal.getsignal(signal.SIGINT), original)
            self.assertEqual(hc.run_workload(["/nonexistent-mock-command"], one.fd), 126)
            self.assertEqual(signal.getsignal(signal.SIGINT), original)
            try:
                signal.signal(signal.SIGINT, signal.SIG_IGN)
                self.assertEqual(hc.run_workload([sys.executable, "-c",
                    "import signal; assert signal.getsignal(signal.SIGINT)==signal.SIG_IGN"], one.fd), 0)
                self.assertEqual(signal.getsignal(signal.SIGINT), signal.SIG_IGN)
            finally:
                signal.signal(signal.SIGINT, original)

    def test_orphan_locked_or_symlink_preserved(self):
        with self.gate.ticket("initial", "light"):
            pass
        orphan = self.path / ("e" * 32 + ".lease")
        target = self.path / "target"
        target.write_bytes(b"leave me alone")
        for kind in ("locked", "symlink"):
            with self.subTest(kind=kind):
                fd = None
                if kind == "locked":
                    fd = os.open(orphan, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
                    fcntl.flock(fd, fcntl.LOCK_EX)
                else:
                    orphan.symlink_to(target)
                inode = orphan.lstat().st_ino
                try:
                    with self.assertRaises(hc.Unavailable):
                        with self.gate.ticket("other", "light"):
                            pass
                    self.assertEqual(orphan.lstat().st_ino, inode)
                    self.assertEqual(target.read_bytes(), b"leave me alone")
                finally:
                    if fd is not None:
                        os.close(fd)
                    orphan.unlink()

    def test_reclaim_replacement_after_save_preserved(self):
        with self.gate.ticket("stale", "heavy") as stale:
            path = self.path / (stale.token + ".lease")
        original_save = self.gate.save
        preserved = path.with_suffix(".retained")
        def replace_after_save(state):
            original_save(state)
            path.rename(preserved)
            path.write_bytes(b"replacement evidence")
        with patch.object(self.gate, "save", side_effect=replace_after_save):
            with self.assertRaises(hc.Unavailable):
                with self.gate.ticket("new", "light"):
                    pass
        self.assertEqual(path.read_bytes(), b"replacement evidence")
        self.assertTrue(preserved.exists())
        with self.assertRaises(hc.Unavailable):
            with self.gate.ticket("retry", "light"):
                pass
        self.assertEqual(path.read_bytes(), b"replacement evidence")

    def test_complete_lease_bytes_required_and_evidence_preserved(self):
        for suffix in (b" ", b"{}", b"\x00", b" " * 16384 + b"broken", b" " * 16384):
            with self.subTest(suffix_length=len(suffix)), tempfile.TemporaryDirectory() as temp:
                root = pathlib.Path(temp)
                gate = hc.Gate(root, hc.Policy())
                with gate.ticket("first", "light") as first, gate.ticket("second", "heavy") as second:
                    first_path = root / (first.token + ".lease")
                    second_path = root / (second.token + ".lease")
                    first.close()
                    second.close()
                    original = second_path.read_bytes()
                    # The legacy prefix reader accepts canonical JSON followed by padding.
                    if len(suffix) > 16384:
                        corrupted = original + b" " * (16384 - len(original)) + b"broken"
                    else:
                        corrupted = original + suffix
                    second_path.write_bytes(corrupted)
                    ledger = root / "ledger.json"
                    evidence = [(p, p.read_bytes(), p.stat().st_ino) for p in (ledger, first_path, second_path)]
                    with self.assertRaises(hc.Unavailable):
                        with gate.ticket("next", "light"):
                            pass
                    for path, data, inode in evidence:
                        self.assertEqual(path.read_bytes(), data)
                        self.assertEqual(path.stat().st_ino, inode)

    def test_enumeration_error_preserves_everything(self):
        with self.gate.ticket("stale", "light") as stale, self.gate.ticket("waiting", "light") as waiting:
            stale.close()
            ledger = self.path / "ledger.json"
            paths = [ledger, self.path / (stale.token + ".lease"), self.path / (waiting.token + ".lease")]
            evidence = [(p, p.read_bytes(), p.stat().st_ino) for p in paths]
            listdir = os.listdir
            for fail_at in (1, 2):
                for action in (lambda: self.gate.ready_to_sample(waiting),
                               lambda: self.gate.attempt(waiting, sample())):
                    calls = 0
                    def scan(path):
                        nonlocal calls
                        calls += 1
                        if calls == fail_at:
                            raise PermissionError("mock incomplete enumeration")
                        return listdir(path)
                    with patch.object(hc.os, "listdir", side_effect=scan):
                        with self.assertRaises(hc.Unavailable):
                            action()
                    for path, data, inode in evidence:
                        self.assertEqual(path.read_bytes(), data)
                        self.assertEqual(path.stat().st_ino, inode)

    def test_enumeration_failure_missing_ledger_does_not_initialize(self):
        with patch.object(hc.os, "listdir", side_effect=PermissionError("mock failed enumeration")):
            with self.assertRaises(hc.Unavailable):
                with self.gate.ticket("new", "light"):
                    pass
        self.assertFalse((self.path / "ledger.json").exists())
        self.assertEqual(list(self.path.glob("*.lease")), [])

    def test_sample_expires_during_cleanup(self):
        with self.gate.ticket("stale", "light") as stale, self.gate.ticket("waiting", "light") as waiting:
            stale.close()
            now = time.monotonic()
            clock = [now]
            original = self.gate.reclaim
            def slow_reclaim(state):
                original(state)
                clock[0] = now + 2
            with patch.object(self.gate, "reclaim", side_effect=slow_reclaim), patch.object(hc.time, "monotonic", side_effect=lambda: clock[0]):
                result = self.gate.attempt(waiting, sample(captured=now-9))
            self.assertEqual(result["capacity"], 0)
            self.assertFalse(result["admitted"])
            self.assertEqual(result["reason"], "missing or stale telemetry")
            state = json.loads((self.path / "ledger.json").read_text())
            self.assertTrue(state["blocked"])
            self.assertIsNone(state["healthy_since"])

    def test_freshness_exact_boundary(self):
        with self.gate.ticket("exact", "light") as ticket:
            now = time.monotonic()
            self.assertTrue(self.gate.attempt(ticket, sample(captured=now-10), now=now)["admitted"])

    def test_complete_lease_short_reads_and_canonical_mismatch(self):
        with self.gate.ticket("first", "light") as first:
            path = self.path / (first.token + ".lease")
            original_read = os.read
            with patch.object(hc.os, "read", side_effect=lambda fd, count: original_read(fd, min(count, 7))):
                self.assertTrue(self.gate.ready_to_sample(first))
            # Same length but different bytes cannot masquerade as canonical evidence.
            original = path.read_bytes()
            path.write_bytes(original.replace(b"first", b"FIRST"))
            before = (self.path / "ledger.json").read_bytes()
            with self.assertRaises(hc.Unavailable):
                self.gate.ready_to_sample(first)
            self.assertEqual((self.path / "ledger.json").read_bytes(), before)

    def test_enumeration_fault_cli_defers_without_launch(self):
        with patch.object(hc, "load_policy", return_value=("enforce", hc.Policy())), \
             patch.object(hc.pathlib.Path, "home", return_value=self.path), \
             patch.object(hc.os, "listdir", side_effect=PermissionError("mock scan failure")), \
             patch.object(hc, "run_workload") as run, \
             patch.object(hc.sys, "argv", ["host_capacity.py", "--", "never-run"]):
            self.assertEqual(hc.main(), 75)
            run.assert_not_called()

    def test_sample_expires_during_admission_persistence(self):
        with self.gate.ticket("one", "light") as ticket:
            now = time.monotonic()
            clock = [now]
            original = self.gate.save
            def slow_save(state):
                original(state)
                clock[0] = now + 2
            with patch.object(self.gate, "save", side_effect=slow_save), patch.object(hc.time, "monotonic", side_effect=lambda: clock[0]):
                result = self.gate.attempt(ticket, sample(captured=now-9))
            self.assertFalse(result["admitted"])
            self.assertEqual(result["reason"], "missing or stale telemetry")
            state = json.loads((self.path / "ledger.json").read_text())
            self.assertTrue(state["blocked"])
            self.assertEqual(state["tickets"][0]["status"], "queued")

    def test_duplicate_ledger_keys_rejected_recursively_without_mutation(self):
        cases = [
            ('"blocked": false', '"blocked": true, "blocked": false'),
            ('"blocked": false', '"blocked": false, "blocked": false'),
            ('"blocked": false', '"bl\\u006fcked": true, "blocked": false'),
            ('"tickets": [', '"tickets": [], "tickets": ['),
            ('"last_sample": null', '"last_sample": 5, "last_sample": null'),
            ('"kind": "light"', '"kind": "heavy", "kind": "light"'),
            ('"status": "queued"', '"status": "leased", "status": "queued"'),
            ('"inode": ', '"inode": 0, "inode": '),
        ]
        for field, replacement in cases:
            for operation in ("register", "ready", "attempt"):
                with self.subTest(field=field, operation=operation), tempfile.TemporaryDirectory() as temp:
                    root = pathlib.Path(temp)
                    gate = hc.Gate(root, hc.Policy())
                    with gate.ticket("stale", "light") as stale, gate.ticket("waiting", "light") as waiting:
                        stale.close()
                        ledger = root / "ledger.json"
                        original = ledger.read_text()
                        self.assertIn(field, original)
                        ledger.write_text(original.replace(field, replacement, 1))
                        paths = [ledger, root / (stale.token + ".lease"), root / (waiting.token + ".lease")]
                        evidence = [(p, p.read_bytes(), p.stat().st_dev, p.stat().st_ino) for p in paths]
                        with self.assertRaises(hc.Unavailable):
                            if operation == "register":
                                with gate.ticket("next", "light"):
                                    pass
                            elif operation == "ready":
                                gate.ready_to_sample(waiting)
                            else:
                                gate.attempt(waiting, sample())
                        for path, data, device, inode in evidence:
                            self.assertEqual(path.read_bytes(), data)
                            self.assertEqual((path.stat().st_dev, path.stat().st_ino), (device, inode))
                        self.assertEqual(len(list(root.glob("*.lease"))), 2)

    def test_duplicate_ledger_cli_defers_before_telemetry_or_launch(self):
        root = self.path / ".local/state/agentic-flow/host-capacity"
        gate = hc.Gate(root, hc.Policy())
        with gate.ticket("stale", "light") as stale:
            pass
        ledger = root / "ledger.json"
        prior = ledger.read_text()
        ledger.write_text(prior.replace('"blocked": false', '"blocked": true, "blocked": false'))
        lease = root / (stale.token + ".lease")
        before = [(p, p.read_bytes(), p.stat().st_ino) for p in (ledger, lease)]
        with patch.object(hc, "load_policy", return_value=("enforce", hc.Policy())), \
             patch.object(hc.pathlib.Path, "home", return_value=self.path), \
             patch.object(hc, "collect") as collect, patch.object(hc, "run_workload") as run, \
             patch.object(hc.sys, "argv", ["host_capacity.py", "--", "never-run"]):
            self.assertEqual(hc.main(), 75)
            collect.assert_not_called()
            run.assert_not_called()
        for path, data, inode in before:
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(path.stat().st_ino, inode)

    def test_cross_process_race(self):
        self.race(40, 4)

    def test_cross_process_race_reduced_headroom(self):
        self.race(17, 2)

    def test_project_cap_cross_process_race(self):
        self.race(40, 1, {"race": 1})

    def race(self, available, expected, project_caps=None):
        ctx = mp.get_context("spawn")
        start, finish, result = ctx.Event(), ctx.Event(), ctx.Queue()
        children = [ctx.Process(target=contender, args=(str(self.path), start, result, finish, available, project_caps)) for _ in range(8)]
        for child in children:
            child.start()
        try:
            start.set()
            self.assertEqual(sum(result.get(timeout=10) for _ in children), expected)
        finally:
            finish.set()
            for child in children:
                child.join(timeout=10)
        self.assertTrue(all(child.exitcode == 0 for child in children))


class DurableNativeLeaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=pathlib.Path(self.tmp.name).resolve()
        self.home=self.root/'home';self.home.mkdir(mode=0o700)
        self.config=self.root/'config.json'
        self.config.write_text(json.dumps({'host_capacity':{'durable_lifecycle':True,'project_caps':{'p':1}}}))
        self.config.chmod(0o600)
        self.env={**os.environ,'HOME':str(self.home),'AGENTIC_FLOW_CONFIG':str(self.config)}
        self.ledger=self.home/'.local/state/agentic-flow/host-capacity/ledger.json'
        self.scripts=str(pathlib.Path(hc.__file__).resolve().parent)
    def tearDown(self):self.tmp.cleanup()
    def launch(self,child,*args,arm_failure=False,injection=""):
        code=("import sys,time;sys.path.insert(0,sys.argv.pop(1));import host_capacity as h;"
              "h.collect=lambda *a:h.Sample(time.monotonic(),14,64,48,1,0,0,100);")
        if arm_failure:
            code+="setattr(h.Gate,'arm_launch',lambda *a:(_ for _ in ()).throw(h.Unavailable('fixture arm failure')));"
        if injection:
            code+="exec("+repr(injection)+");"
        code+="sys.argv=[h.__file__,*sys.argv[1:]];raise SystemExit(h.main())"
        return subprocess.Popen([sys.executable,'-I','-B','-c',code,self.scripts,'--mode','enforce',
                                 '--project','p','--kind','standard','--wait','0','--',sys.executable,'-c',child,*map(str,args)],cwd=self.root,env=self.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    def wait_ready(self,path,process):
        deadline=time.monotonic()+5
        while not path.exists() and process.poll() is None and time.monotonic()<deadline:time.sleep(.02)
        self.assertTrue(path.exists(),process.stderr.read() if process.poll() is not None else 'no ready marker')
    def cleanup(self,process):
        if process.poll() is None:process.kill();process.wait(timeout=5)
        for stream in (process.stdout,process.stderr):
            if stream:stream.close()
    def test_durable_policy_and_mixed_ledger_fail_closed(self):
        root=self.root/'ledger'
        v1=hc.Gate(root,hc.Policy())
        with v1.ticket('p','light'):pass
        with self.assertRaises(hc.Unavailable):
            with hc.Gate(root,hc.Policy(durable_lifecycle=True)).ticket('p','light'):pass
        with hc.Gate(self.root/'v2',hc.Policy(durable_lifecycle=True)).ticket('p','light'):pass
        with self.assertRaises(hc.Unavailable):
            with hc.Gate(self.root/'v2',hc.Policy()).ticket('p','light'):pass
    def test_normal_durable_completion_releases_with_exact_child_identity(self):
        p=self.launch('import os; print(os.getpid(),flush=True)')
        out,err=p.communicate(timeout=5)
        self.assertEqual(p.returncode,0,err)
        rows=json.loads(self.ledger.read_text())['tickets']
        self.assertEqual(rows[0]['status'],'finished')
        self.assertEqual(rows[0]['child']['pid'],int(out.strip()))
        self.assertEqual(rows[0]['child']['pgid'],int(out.strip()))
        p2=self.launch('raise SystemExit(75)')
        _,err2=p2.communicate(timeout=5)
        self.assertEqual(p2.returncode,74,err2)
    def test_inherited_ignored_sigchld_does_not_forge_success(self):
        p=self.launch('raise SystemExit(7)',injection="import signal;signal.signal(signal.SIGCHLD,signal.SIG_IGN)")
        _,err=p.communicate(timeout=5)
        self.assertEqual(p.returncode,7,err)
        row=json.loads(self.ledger.read_text())['tickets'][0]
        self.assertEqual((row['status'],row['exit']),('finished',7))
    def test_unavailable_actual_wait_status_preserves_hold(self):
        injection="""def unavailable(*args):raise ChildProcessError('fixture ECHILD')
h.os.waitpid=unavailable
"""
        p=self.launch('raise SystemExit(7)',injection=injection)
        _,err=p.communicate(timeout=5)
        self.assertEqual(p.returncode,126,err)
        row=json.loads(self.ledger.read_text())['tickets'][0]
        self.assertEqual((row['status'],row['phase']),('leased','armed'))
        before=self.ledger.read_bytes()
        p2=self.launch('raise SystemExit(0)')
        _,err2=p2.communicate(timeout=5)
        self.assertEqual(p2.returncode,75,err2)
        self.assertEqual(self.ledger.read_bytes(),before)
    def test_closing_fd_child_wrapper_sigkill_retains_unknown(self):
        ready=self.root/'ready';release=self.root/'release'
        child="import os,pathlib,sys,time;os.closerange(3,1024);pathlib.Path(sys.argv[1]).write_text(str(os.getpid()));p=pathlib.Path(sys.argv[2]);\nwhile not p.exists():time.sleep(.02)"
        p=self.launch(child,ready,release)
        try:
            self.wait_ready(ready,p)
            pid=int(ready.read_text())
            p.kill();p.wait(timeout=5);os.kill(pid,0)
            before=self.ledger.read_bytes()
            p2=self.launch('raise SystemExit(0)')
            out,err=p2.communicate(timeout=5)
            self.assertEqual(p2.returncode,75,err)
            self.assertEqual(out,'')
            self.assertEqual(self.ledger.read_bytes(),before)
        finally:
            release.touch();self.cleanup(p)
    def test_pregrant_failure_never_executes_provider(self):
        marker=self.root/'never'
        p=self.launch('import pathlib,sys;pathlib.Path(sys.argv[1]).touch()',marker,arm_failure=True)
        _,err=p.communicate(timeout=5)
        self.assertNotEqual(p.returncode,0)
        self.assertFalse(marker.exists())
        p2=self.launch('raise SystemExit(0)')
        _,err2=p2.communicate(timeout=5)
        self.assertEqual(p2.returncode,75,err2)
    def test_term_forwarded_to_owned_group_then_waited(self):
        marker=self.root/'term-ready'
        child="import pathlib,signal,sys,time;signal.signal(signal.SIGTERM,lambda *a:sys.exit(12));pathlib.Path(sys.argv[1]).touch();\nwhile True:time.sleep(.02)"
        p=self.launch(child,marker)
        try:
            self.wait_ready(marker,p)
            p.send_signal(signal.SIGTERM)
            _,err=p.communicate(timeout=5)
            self.assertEqual(p.returncode,12,err)
            self.assertEqual(json.loads(self.ledger.read_text())['tickets'][0]['status'],'finished')
        finally:self.cleanup(p)
    def test_transient_identity_lookup_retains_cancellation(self):
        marker=self.root/'term-ready';release=self.root/'term-release'
        child=("import pathlib,signal,sys,time;signal.signal(signal.SIGTERM,lambda *a:sys.exit(12));"
               "pathlib.Path(sys.argv[1]).touch();p=pathlib.Path(sys.argv[2]);\nwhile not p.exists():time.sleep(.02)")
        injection="""source=h.process_identity
calls=0
def transient(pid):
    global calls
    calls+=1
    if calls==2:raise h.Unavailable('fixture temporary ps failure')
    return source(pid)
h.process_identity=transient
"""
        p=self.launch(child,marker,release,injection=injection)
        try:
            self.wait_ready(marker,p)
            p.send_signal(signal.SIGTERM)
            _,err=p.communicate(timeout=5)
            self.assertEqual(p.returncode,12,err)
            self.assertEqual(json.loads(self.ledger.read_text())['tickets'][0]['status'],'finished')
        finally:
            release.touch();self.cleanup(p)
    def test_wrapper_sigkill_before_grant_never_executes_provider(self):
        marker=self.root/'no-execution'
        injection="""import os,signal
source=h.Gate.arm_launch
def crash(self,ticket,identity):
    source(self,ticket,identity)
    os.kill(os.getpid(),signal.SIGKILL)
h.Gate.arm_launch=crash
"""
        p=self.launch('import pathlib,sys;pathlib.Path(sys.argv[1]).touch()',marker,injection=injection)
        _,err=p.communicate(timeout=5)
        self.assertEqual(p.returncode,-signal.SIGKILL,err)
        time.sleep(.1)
        self.assertFalse(marker.exists())
        self.assertEqual(json.loads(self.ledger.read_text())['tickets'][0]['phase'],'armed')
        p2=self.launch('raise SystemExit(0)')
        _,err2=p2.communicate(timeout=5)
        self.assertEqual(p2.returncode,75,err2)
    def test_catchable_signal_before_grant_never_executes_provider(self):
        marker=self.root/'no-execution'
        injection="""import os,signal
source=h.Gate.arm_launch
def cancel(self,ticket,identity):
    source(self,ticket,identity)
    os.kill(os.getpid(),signal.SIGTERM)
h.Gate.arm_launch=cancel
"""
        p=self.launch('import pathlib,sys;pathlib.Path(sys.argv[1]).touch()',marker,injection=injection)
        _,err=p.communicate(timeout=5)
        self.assertEqual(p.returncode,126,err)
        self.assertFalse(marker.exists())
    def test_durable_tty_refuses_before_allocating(self):
        import pty
        marker=self.root/'no-execution'
        master,slave=pty.openpty()
        try:
            p=subprocess.Popen([sys.executable,'-B',hc.__file__,'--mode','enforce','--project','p','--',
                '/usr/bin/touch',str(marker)],cwd=self.root,env=self.env,stdin=slave,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            _,err=p.communicate(timeout=5)
            self.assertEqual(p.returncode,75,err)
            self.assertFalse(marker.exists())
            self.assertFalse(self.ledger.exists())
        finally:
            os.close(slave);os.close(master)
    def test_arm_persistence_failures_never_grant(self):
        for failure in ('file','rename','directory'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as sub:
                original_home,original_config,original_ledger=self.home,self.config,self.ledger
                self.home=pathlib.Path(sub).resolve()/'home';self.home.mkdir(mode=0o700)
                self.ledger=self.home/'.local/state/agentic-flow/host-capacity/ledger.json'
                self.env['HOME']=str(self.home)
                marker=self.root/('never-'+failure)
                injection="failure="+repr(failure)+"""
import stat
source=h.Gate.save
native=h.os.fsync
native_replace=h.os.replace
def fault(self,state):
    if not any(e.get('phase')=='armed' for e in state['tickets']):
        return source(self,state)
    def fsync(fd):
        if ((failure=='directory' and stat.S_ISDIR(h.os.fstat(fd).st_mode)) or
            (failure=='file' and stat.S_ISREG(h.os.fstat(fd).st_mode))):
            raise OSError('fixture persistence failure')
        return native(fd)
    def replace(a,b):
        if failure=='rename':raise OSError('fixture rename failure')
        return native_replace(a,b)
    h.os.fsync=fsync;h.os.replace=replace
    try:return source(self,state)
    finally:h.os.fsync=native;h.os.replace=native_replace
h.Gate.save=fault
"""
                try:
                    p=self.launch('import pathlib,sys;pathlib.Path(sys.argv[1]).touch()',marker,injection=injection)
                    _,err=p.communicate(timeout=5)
                    self.assertEqual(p.returncode,126,err)
                    self.assertFalse(marker.exists())
                    before=self.ledger.read_bytes()
                    p2=self.launch('raise SystemExit(0)')
                    _,err2=p2.communicate(timeout=5)
                    self.assertEqual(p2.returncode,75,err2)
                    self.assertEqual(self.ledger.read_bytes(),before)
                finally:
                    self.home,self.config,self.ledger=original_home,original_config,original_ledger
                    self.env['HOME']=str(self.home)
    def test_group_survivor_holds_after_parent_exit(self):
        ready=self.root/'group-ready';release=self.root/'group-release'
        child=("import subprocess,sys;subprocess.Popen([sys.executable,'-c',"
               "\"import pathlib,sys,time;pathlib.Path(sys.argv[1]).touch();p=pathlib.Path(sys.argv[2]);\\nwhile not p.exists():time.sleep(.02)\","
               "sys.argv[1],sys.argv[2]],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)")
        p=self.launch(child,ready,release)
        try:
            _,err=p.communicate(timeout=5)
            self.assertEqual(p.returncode,126,err)
            p2=self.launch('raise SystemExit(0)')
            _,err2=p2.communicate(timeout=5)
            self.assertEqual(p2.returncode,75,err2)
        finally:release.touch();self.cleanup(p)


if __name__ == "__main__":
    unittest.main()
