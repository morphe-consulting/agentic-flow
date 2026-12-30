"""Offline launcher boundary: exact existing governor with synthetic telemetry."""
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="afp-launcher-")
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.clone = self.base / "clone with spaces"
        self.setup = self.clone / "setup"
        self.scripts = self.clone / "scripts"
        self.home = self.base / "home"
        self.work = self.base / "work with spaces"
        for path in (self.setup, self.scripts, self.home, self.work):
            path.mkdir(parents=True)
        shutil.copy(ROOT / "setup/afp.py", self.setup / "afp.py")
        shutil.copy(ROOT / "scripts/afp_lib.py", self.scripts / "afp_lib.py")
        shutil.copy(ROOT / "scripts/host_capacity.py", self.scripts / "_real_host_capacity.py")
        # No real host probes in a subprocess, regardless of validation bugs.
        (self.scripts / "host_capacity.py").write_text(
            "import os,sys,time\nimport _real_host_capacity as h\n"
            "h.collect=lambda *_:h.Sample(time.monotonic(),6,64,40,float(os.getenv('TEST_LOAD','0')),0,0,100)\n"
            "sys.exit(h.main())\n"
        )
        self.config = self.home / "config.json"
        self.config.write_text('{"host_capacity":{"mode":"enforce","recovery_seconds":0}}')
        self.config_before = self.config.read_bytes()
        self.env = {"HOME": str(self.home), "USERPROFILE": str(self.home),
                    "AGENTIC_FLOW_CONFIG": str(self.config),
                    "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C", "PYTHONUTF8": "1"}
        self.marker = self.base / "marker"
        self.child = [sys.executable, "-c", "import pathlib,sys;pathlib.Path(sys.argv[1]).touch()", str(self.marker)]

    def call(self, *args, cwd=None, env=None):
        return subprocess.run([sys.executable, str(self.setup / "afp.py"), "host-capacity", *args],
                              cwd=cwd or self.work, env=env or self.env, capture_output=True, text=True, timeout=12)

    def assert_no_state(self):
        self.assertFalse(self.marker.exists())
        self.assertFalse((self.home / ".local").exists())
        self.assertEqual(self.config.read_bytes(), self.config_before)

    def test_help_and_default_report_ignore_saved_enforce(self):
        r = self.call("--help")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("foreground", r.stdout)
        for args in ((), ("--mode", "report")):
            r = self.call(*args)
            self.assertEqual(r.returncode, 0, r.stderr)
            v = json.loads(r.stdout)
            self.assertEqual(v["mode"], "report")
            self.assertFalse(v["launch"])
        self.assert_no_state()
        self.assertFalse((self.scripts / "__pycache__").exists())

    def test_invalid_arguments_fail_before_gate(self):
        for args in [
            ("--mode", "report", "--", *self.child),
            ("--project", "test"), ("--mod", "enforce"), ("--mode=enforce", "--", *self.child),
            ("--mode", "enforce", "--mode", "report", "--", *self.child),
            ("--mode", "enforce"), ("--mode", "enforce", "--"), ("--mode", "enforce", "--", ""),
            ("--mode", "enforce", "--kind", "bad", "--", *self.child),
            ("--mode", "enforce", "--wait", "NaN", "--", *self.child),
            ("--mode", "enforce", "--wait", "inf", "--", *self.child),
            ("--mode", "enforce", "--wait", "-1", "--", *self.child),
            ("--mode", "enforce", "--project", "あ"*342, "--", *self.child),
            ("--mode", "enforce", "--project", "", "--", *self.child),
            ("--mode", "enforce", "--project", "--kind", "heavy", "--", *self.child),
            ("--help", "--mode", "enforce", "--", *self.child),
            ("private-secret-value",),
        ]:
            with self.subTest(args=args[:3]):
                r = self.call(*args)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertNotIn("private-secret-value", r.stderr)
                self.assert_no_state()

    def test_clone_cwd_refused_prevents_older_npm_launcher(self):
        r = self.call("--mode","enforce","--",*self.child,cwd=self.clone)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("clone", r.stderr.lower())
        self.assert_no_state()

    def test_runtime_fails_closed_before_exec(self):
        # Use a fake runtime only in a subprocess; interception is before module imports.
        for platform, version in (("darwin", (3, 11)), ("linux", (3, 11)), ("win32", (3, 15))):
            code = ("import runpy,sys;sys.platform=" + repr(platform) + ";sys.version_info=" + repr(version) +
                    ";sys.argv=" + repr([str(self.setup/"afp.py"),"host-capacity","--mode","enforce","--",*self.child]) +
                    ";runpy.run_path(sys.argv[0],run_name='__main__')")
            r=subprocess.run([sys.executable,"-c",code],cwd=self.work,env=self.env,capture_output=True,text=True,timeout=8)
            self.assertEqual(r.returncode,2,r.stderr)
            self.assertIn("supported" if platform=="win32" else "3.12",r.stderr)
            self.assert_no_state()

    @unittest.skipUnless(sys.version_info >= (3, 12) and (sys.platform == "darwin" or sys.platform.startswith("linux")), "enforce requires supported interpreter")
    def test_pressure_refusal_has_no_child_marker(self):
        r=self.call("--mode","enforce","--wait","0","--",*self.child,env={**self.env,"TEST_LOAD":"100"})
        self.assertEqual(r.returncode,75,r.stderr)
        self.assertEqual(json.loads(r.stderr.splitlines()[0])["reason"],"host pressure")
        self.assertFalse(self.marker.exists())

    @unittest.skipUnless(sys.version_info >= (3, 12) and (sys.platform == "darwin" or sys.platform.startswith("linux")), "enforce requires supported interpreter")
    def test_child_argv_cwd_exit_and_no_extra_waiting_parent(self):
        args=["--","--repo","--directory","--ref","a b","",";literal"]
        code="import json,os,sys;print(json.dumps({'argv':sys.argv[1:],'cwd':os.getcwd(),'parent':os.getppid()}))"
        p=subprocess.Popen([sys.executable,str(self.setup/"afp.py"),"host-capacity","--mode","enforce","--",sys.executable,"-c",code,*args],
                           cwd=self.work,env=self.env,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        out,err=p.communicate(timeout=10)
        self.assertEqual(p.returncode,0,err)
        self.assertEqual(json.loads(out),{"argv":args,"cwd":str(self.work.resolve()),"parent":p.pid})
        for child,expected in [([sys.executable,"-c","raise SystemExit(7)"],7),([sys.executable,"-c","raise SystemExit(75)"],74),(["/nonexistent-afp-canary"],126),([sys.executable,"-c","import os,signal;os.kill(os.getpid(),signal.SIGTERM)"],143)]:
            r=self.call("--mode","enforce","--",*child)
            self.assertEqual(r.returncode,expected,r.stderr)
        self.assertEqual(self.config.read_bytes(), self.config_before)

    @unittest.skipUnless(sys.version_info >= (3, 12) and (sys.platform == "darwin" or sys.platform.startswith("linux")), "enforce requires supported interpreter")
    def test_foreground_lease_survives_wrapper_sigint_and_blocks_competitor(self):
        code="import sys;print('ready',flush=True);sys.stdin.read()"
        p=subprocess.Popen([sys.executable,str(self.setup/"afp.py"),"host-capacity","--mode","enforce","--kind","heavy","--",sys.executable,"-c",code],
                           cwd=self.work,env=self.env,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            import select
            self.assertTrue(select.select([p.stdout],[],[],5)[0],"child not ready")
            self.assertEqual(p.stdout.readline().strip(),"ready")
            os.kill(p.pid,signal.SIGINT)
            self.assertIsNone(p.poll())
            r=self.call("--mode","enforce","--kind","heavy","--",*self.child)
            self.assertEqual(r.returncode,75,r.stderr)
            self.assertFalse(self.marker.exists())
            p.communicate(timeout=5)
            self.assertEqual(p.returncode,0)
            r=self.call("--mode","enforce","--kind","heavy","--",*self.child)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertTrue(self.marker.exists())
        finally:
            if p.poll() is None:
                p.communicate(timeout=5)

    @unittest.skipUnless(shutil.which("node"),"Node required")
    def test_npm_launcher_refuses_before_any_clone_or_probe(self):
        target=self.base/"must-not-exist"
        env={**self.env,"PATH":"/nonexistent"}
        for args in (["host-capacity"],["--directory",str(target),"--ref","stable","host-capacity","--mode","enforce","--",*self.child]):
            r=subprocess.run([shutil.which("node"),str(ROOT/"bin/cli.js"),*args],cwd=self.work,env=env,capture_output=True,text=True,timeout=8)
            self.assertEqual(r.returncode,2,r.stderr)
            self.assertIn("installed afp",r.stderr)
            self.assertFalse(target.exists())
        self.assert_no_state()

    @unittest.skipUnless(shutil.which("node"),"Node required")
    def test_npm_global_option_value_named_host_capacity_preserves_other_command(self):
        # Existing launcher behavior is tested with fake tools and existing clone.
        tools = self.base / "fake-bin"
        tools.mkdir()
        git = tools / "git"
        git.write_text("#!/bin/sh\nexit 0\n")
        git.chmod(0o755)
        py = tools / "python3"
        py.write_text("#!/bin/sh\nif [ \"$1\" = -c ]; then exit 0; fi\nprintf '%s\\n' \"$@\"\n")
        py.chmod(0o755)
        r=subprocess.run([shutil.which("node"),str(ROOT/"bin/cli.js"),"--directory",str(self.clone),"--ref","host-capacity","status"],
                         cwd=self.work,env={**self.env,"PATH":str(tools)+":/usr/bin:/bin"},capture_output=True,text=True,timeout=8)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertTrue(r.stdout.strip().endswith("status"),r.stdout)
        self.assert_no_state()

    def test_installed_posix_shim_preserves_caller_directory(self):
        import shlex
        shim=self.base/"actual afp"
        shim.write_text("#!/bin/sh\nexec "+shlex.quote(sys.executable)+" "+shlex.quote(str(self.setup/"afp.py"))+" \"$@\"\n")
        shim.chmod(0o755)
        r=subprocess.run([str(shim),"host-capacity","--help"],cwd=self.work,env=self.env,capture_output=True,text=True,timeout=8)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn("foreground",r.stdout)
        self.assert_no_state()


if __name__ == "__main__":
    unittest.main()
