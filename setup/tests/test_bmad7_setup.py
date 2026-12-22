"""BMAD 7 at project set-up (setup/afp.py): every branch that decides whether BMAD's installer runs,
that a failed installer or a failed init stops the set-up, and that the detector here and the one in
workflow/manage.py agree. Run:  python3 -m unittest discover -s setup/tests -p 'test_*.py'
"""
import argparse, importlib.util, json, os, pathlib, subprocess, sys, tempfile, unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "setup"))
import afp  # noqa: E402

LOCK7 = {"version": 2, "skills": {"bmad": {"source": "bmad-code-org/BMAD-METHOD"}}}


class Done:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class Installer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.repo = pathlib.Path(self.tmp.name) / "repo"; self.repo.mkdir()
        self.calls = []; self.node_ok = True; self.install_rc = 0
        self.saved = (afp.run, afp.subprocess.run, afp.say)
        afp.say = lambda *a, **k: None
        afp.run = lambda cmd, **k: Done(0 if self.node_ok else 1)           # only the Node version probe uses run()
        def fake(cmd, **k):
            self.calls.append((list(cmd), k.get("cwd")))
            if self.install_rc == 0:
                (self.repo / "skills-lock.json").write_text(json.dumps(LOCK7))
            return Done(self.install_rc)
        afp.subprocess.run = fake
        self.cfg = {"bmad": {"version": "7.2.1", "modules": ["method", "tea"]}}

    def tearDown(self):
        afp.run, afp.subprocess.run, afp.say = self.saved; self.tmp.cleanup()

    def test_no_version_set_runs_nothing(self):
        for cfg in ({}, {"bmad": None}, {"bmad": {"version": None, "modules": ["method"]}}, {"bmad": {"version": ""}}):
            self.assertTrue(afp.bmad7_install(self.repo, cfg, True)); self.assertEqual(self.calls, [])

    def test_existing_bmad7_lock_runs_nothing(self):
        (self.repo / "skills-lock.json").write_text(json.dumps(LOCK7))
        self.assertTrue(afp.bmad7_install(self.repo, self.cfg, True)); self.assertEqual(self.calls, [])

    def test_a_bmad6_repository_is_left_on_bmad6(self):
        (self.repo / "_bmad/_config").mkdir(parents=True); (self.repo / "_bmad/_config/manifest.yaml").write_text("version: 6.11.0\n")
        for lock in (None, '{"skills":null}', '{"skills":{"bmad":{"source":"someone/BMAD-METHOD-examples"}}}'):
            if lock: (self.repo / "skills-lock.json").write_text(lock)
            self.assertTrue(afp.bmad7_install(self.repo, self.cfg, True)); self.assertEqual(self.calls, [])

    def test_old_node_stops_the_set_up_without_installing(self):
        self.node_ok = False
        self.assertFalse(afp.bmad7_install(self.repo, self.cfg, True)); self.assertEqual(self.calls, [])

    def test_a_failed_installer_stops_the_set_up(self):
        self.install_rc = 3
        self.assertFalse(afp.bmad7_install(self.repo, self.cfg, True)); self.assertEqual(len(self.calls), 1)

    def test_success_runs_the_pinned_installer_once_in_the_repository(self):
        for lock in (None, '{"skills":null}', "[]", "{not json"):            # a lock of another shape is not BMAD 7
            self.calls.clear(); (self.repo / "skills-lock.json").unlink(missing_ok=True)
            if lock: (self.repo / "skills-lock.json").write_text(lock)
            self.assertTrue(afp.bmad7_install(self.repo, self.cfg, True))
            self.assertEqual(self.calls, [(["npx", "-y", "bmad-method@7.2.1", "install", "-m", "method,tea",
                                            "-t", "claude-code,codex", "-y"], self.repo)])
            self.assertTrue(afp.bmad7_lock(self.repo))

    def test_declining_the_installer_leaves_the_repository_alone(self):
        saved = afp.confirm; afp.confirm = lambda *a, **k: False
        try:
            self.assertTrue(afp.bmad7_install(self.repo, self.cfg, False)); self.assertEqual(self.calls, [])
        finally:
            afp.confirm = saved


class Detector(unittest.TestCase):
    def test_this_detector_and_the_workflows_agree(self):
        spec = importlib.util.spec_from_file_location("manage_for_parity", REPO / "workflow/manage.py")
        try:
            manage = importlib.util.module_from_spec(spec); spec.loader.exec_module(manage)
        except ImportError as e:                                             # tomlkit or pyyaml not installed here
            self.skipTest(f"workflow/manage.py cannot be imported: {e}")
        self.assertEqual(afp.BMAD7_SOURCE, manage.BMAD7_SOURCE)
        texts = ['{not json', 'null', '[]', '{}', '{"skills":null}', '{"skills":[]}', '{"skills":{"bmad":null}}',
                 '{"skills":{"bmad":{"source":7}}}', '{"skills":{"other":{"source":"bmad-code-org/BMAD-METHOD"}}}']
        for source in ["bmad-code-org/BMAD-METHOD", "BMAD-Code-Org/bmad-method", "https://github.com/bmad-code-org/BMAD-METHOD.git",
                       "git@github.com:bmad-code-org/BMAD-METHOD.git", "github.com/bmad-code-org/BMAD-METHOD/",
                       "someone/BMAD-METHOD-examples", "someone/BMAD-METHOD", "bmad-code-org/BMAD-METHOD-fork", ""]:
            texts.append(json.dumps({"skills": {"bmad": {"source": source}}}))
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            self.assertEqual(afp.bmad7_lock(d), manage.bmad7_lock(d)); self.assertFalse(afp.bmad7_lock(d))
            for text in texts:
                (d / "skills-lock.json").write_text(text)
                self.assertEqual(afp.bmad7_lock(d), manage.bmad7_lock(d), text)
        self.assertTrue(any("examples" in t for t in texts))


class SetUpStops(unittest.TestCase):
    """afp project setup must not record a project, or report success, when a step it depends on failed."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); base = pathlib.Path(self.tmp.name)
        self.repo = base / "repo"; self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.repo = pathlib.Path(subprocess.run(["git", "-C", str(self.repo), "rev-parse", "--show-toplevel"],
                                                capture_output=True, text=True).stdout.strip())
        self.config = base / "config.json"
        self.env = os.environ.get("AGENTIC_FLOW_CONFIG"); os.environ["AGENTIC_FLOW_CONFIG"] = str(self.config)
        self.saved = (afp.subprocess.run, afp.say, afp.bmad7_install, afp.workflow_home, afp.latest_bmad)
        afp.say = lambda *a, **k: None
        afp.workflow_home = lambda cfg: (REPO / "workflow", "built-in")
        afp.latest_bmad = lambda: None
        self.init_rc = 0; self.ran = []
        real = self.saved[0]
        def fake(cmd, **k):
            if len(cmd) > 2 and str(cmd[1]).endswith("manage.py") and cmd[2] == "init":
                self.ran.append("init"); return Done(self.init_rc)
            return real(cmd, **k)
        afp.subprocess.run = fake
        self.args = argparse.Namespace(path=str(self.repo), name="Scratch", yes=True, dev=None, space=None, bot=None)

    def tearDown(self):
        afp.subprocess.run, afp.say, afp.bmad7_install, afp.workflow_home, afp.latest_bmad = self.saved
        if self.env is None: os.environ.pop("AGENTIC_FLOW_CONFIG", None)
        else: os.environ["AGENTIC_FLOW_CONFIG"] = self.env
        self.tmp.cleanup()

    def recorded(self):
        try:
            return "Scratch" in json.loads(self.config.read_text()).get("projects", {})
        except (OSError, ValueError):
            return False

    def test_a_failed_init_stops_and_records_nothing(self):
        afp.bmad7_install = lambda *a: True; self.init_rc = 1
        self.assertEqual(afp.cmd_project_setup(self.args, afp.af.load()), 1)
        self.assertEqual(self.ran, ["init"]); self.assertFalse(self.recorded())
        self.assertFalse((self.repo / ".agentic").exists())

    def test_a_failed_bmad_installer_stops_before_init_and_records_nothing(self):
        afp.bmad7_install = lambda *a: False
        self.assertEqual(afp.cmd_project_setup(self.args, afp.af.load()), 1)
        self.assertEqual(self.ran, []); self.assertFalse(self.recorded())

    def test_a_successful_init_goes_on_and_records_the_project(self):
        afp.bmad7_install = lambda *a: True
        self.assertEqual(afp.cmd_project_setup(self.args, afp.af.load()), 0)
        self.assertEqual(self.ran, ["init"]); self.assertTrue(self.recorded())


if __name__ == "__main__":
    unittest.main()
