"""The installer's banner (setup/banner.py): plain where colour does not belong, bounded where it does, and
printed once by `afp install`, never by `afp update`, never in the way of either."""
import argparse, contextlib, importlib.util, io, json, os, pathlib, re, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
ESC = re.compile(r"\x1b\[[0-9;]*m")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


b = load("banner_under_test", REPO / "setup" / "banner.py")
VERSION = json.loads((REPO / "package.json").read_text(encoding="utf-8"))["version"]
TITLE = f"Agentic Flow  {VERSION}"


class Stream(io.StringIO):
    """A stream that says what it is: a terminal or not, and in which encoding."""
    def __init__(self, tty=True, encoding="utf-8"):
        super().__init__()
        self.tty, self.enc = tty, encoding

    def isatty(self):
        return self.tty

    @property
    def encoding(self):
        return self.enc


def env(**kw):
    """The environment with NO_COLOR and COLORTERM out of it and TERM a colour terminal, then kw on top."""
    clean = {k: v for k, v in os.environ.items() if k not in ("NO_COLOR", "COLORTERM")}
    clean["TERM"] = "xterm-256color"
    clean.update(kw)
    return mock.patch.dict(os.environ, clean, clear=True)


def visible(line):
    return ESC.sub("", line)


class Plain(unittest.TestCase):
    def plain(self, out):
        self.assertEqual(out, TITLE)
        self.assertNotIn("\x1b", out)

    def test_a_terminal_with_colour_is_the_baseline_these_tests_take_away_from(self):
        with env():
            self.assertIn("\x1b[", b.render_banner(VERSION, columns=80, stream=Stream()))

    def test_piped_output_is_the_title_only(self):
        with env():
            self.plain(b.render_banner(VERSION, columns=80, stream=Stream(tty=False)))
            self.plain(b.render_banner(VERSION, columns=80, stream=io.StringIO()))

    def test_no_color_is_the_title_only(self):
        with env(NO_COLOR="1"):
            self.plain(b.render_banner(VERSION, columns=80, stream=Stream()))

    def test_a_dumb_terminal_is_the_title_only(self):
        with env(TERM="dumb"):
            self.plain(b.render_banner(VERSION, columns=80, stream=Stream()))

    def test_a_narrow_terminal_is_the_title_only(self):
        with env():
            for columns in (49, 20, 1):
                self.plain(b.render_banner(VERSION, columns=columns, stream=Stream()))
                self.plain(b.render_banner(VERSION, columns=columns, color=True, stream=Stream()))

    def test_a_stream_that_cannot_encode_the_blocks_is_the_title_only(self):
        with env():
            for encoding in ("ascii", "latin-1", "no-such-encoding"):
                self.plain(b.render_banner(VERSION, columns=80, stream=Stream(encoding=encoding)))
                self.plain(b.render_banner(VERSION, columns=80, color=True, stream=Stream(encoding=encoding)))

    def test_no_version_is_the_bare_name(self):
        with env():
            self.assertEqual(b.render_banner(columns=80, stream=Stream(tty=False)), "Agentic Flow")
            self.assertEqual(b.render_banner("", columns=80, stream=Stream(tty=False)), "Agentic Flow")

    def test_print_banner_writes_to_the_stream_it_is_given(self):
        out = Stream(tty=False)
        with env():
            b.print_banner(version=VERSION, stream=out)
        self.assertEqual(out.getvalue(), TITLE + "\n")


class Colour(unittest.TestCase):
    def art(self, columns, **kw):
        with env():
            out = b.render_banner(VERSION, columns=columns, color=True, stream=Stream(), **kw)
        lines = out.split("\n")
        self.assertIn("\x1b[", out)
        self.assertEqual(lines[-1], TITLE)
        return lines[:-1]

    def test_80_columns_is_the_72_wide_art_and_no_line_is_wider(self):
        for truecolor in (True, False):
            lines = self.art(80, truecolor=truecolor)
            self.assertEqual(len(lines), len(b.PIXEL_ROWS[72]) // 2)
            self.assertLessEqual(max(len(visible(line)) for line in lines), 72)
            self.assertGreater(max(len(visible(line)) for line in lines), 48)
        self.assertIn("\x1b[38;2;", "\n".join(self.art(80, truecolor=True)))
        self.assertIn("\x1b[38;5;", "\n".join(self.art(80, truecolor=False)))
        self.assertNotIn(";2;", "\n".join(self.art(80, truecolor=False)))

    def test_60_columns_is_the_48_wide_art(self):
        for columns in (50, 60, 73):
            lines = self.art(columns)
            self.assertEqual(len(lines), len(b.PIXEL_ROWS[48]) // 2)
            self.assertLessEqual(max(len(visible(line)) for line in lines), 48)
        self.assertEqual(len(self.art(74)), len(b.PIXEL_ROWS[72]) // 2)

    def test_every_colour_is_switched_off_again(self):
        for line in self.art(80):
            if "\x1b[" in line:
                self.assertTrue(line.endswith("\x1b[0m"), repr(line))

    def test_the_art_is_what_it_declares(self):
        self.assertEqual(sorted(b.PIXEL_ROWS), [48, 72])
        for width, rows in b.PIXEL_ROWS.items():
            self.assertEqual(len(rows) % 2, 0, width)
            for row in rows:
                cells = row.split()
                self.assertEqual(len(cells), width, row)
                for cell in cells:
                    self.assertTrue(cell == "-" or re.fullmatch(r"[0-9a-f]{6}", cell), cell)


class Installer(unittest.TestCase):
    """setup/afp.py in this process, as workflow/tests/test_manage.py's AfpProjectSetup runs it: settings and HOME
    in a temporary folder, every command it would run played by a fake, no network."""
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO / "scripts"))
        cls.afp = load("afp_for_banner_test", REPO / "setup" / "afp.py")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.base = pathlib.Path(tmp.name).resolve()
        self.home = self.base / "home"; self.home.mkdir(); self.calls = []

        def boom(*a, **k):
            raise OSError("no network in a test")
        away = {"AGENTIC_FLOW_CONFIG": str(self.base / "config.json"), "HOME": str(self.home),
                "ORCA_USER_DATA_PATH": str(self.base / "orca-data"), "XDG_CONFIG_HOME": str(self.base / "xdg"),
                "APPDATA": str(self.base / "appdata")}
        for patch in (mock.patch.dict(os.environ, away), mock.patch.object(self.afp.af, "HOME", self.home),
                      mock.patch.object(self.afp, "INTERACTIVE", False), mock.patch.object(self.afp.subprocess, "run", self.fake),
                      mock.patch.object(self.afp.subprocess, "Popen", boom), mock.patch.object(self.afp.subprocess, "check_output", boom),
                      mock.patch.object(self.afp.urllib.request, "urlopen", boom),
                      mock.patch.object(self.afp.shutil, "which", lambda name: f"/usr/bin/{name}")):
            patch.start(); self.addCleanup(patch.stop)

    def fake(self, cmd, **kw):
        cmd = [cmd] if isinstance(cmd, (str, bytes)) else [str(part) for part in cmd]
        self.calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    def run_cmd(self, fn, **ns):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = fn(argparse.Namespace(**ns))
        return rc, out.getvalue()

    def install(self):
        return self.run_cmd(self.afp.cmd_install, cmd="install", yes=True, answers=None, set=None, reconfigure=False, install_missing=False)

    def titles(self, out):
        return [line for line in out.split("\n") if line.startswith("Agentic Flow")]

    def test_install_opens_with_the_banner_once(self):
        rc, out = self.install()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.titles(out), [TITLE], out)
        self.assertEqual(out.split("\n")[0], TITLE)              # before the installer's first line
        self.assertIn("agentic-flow set-up on", out)
        self.assertNotIn("\x1b", out)                            # not a terminal: no colour codes

    def test_update_does_not_print_it(self):
        rc, out = self.run_cmd(self.afp.cmd_update, cmd="update")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.titles(out), [], out)
        self.assertIn("agentic-flow set-up on", out)             # it did go through the install
        self.assertTrue([c for c in self.calls if c[0] == "git" and "pull" in c], self.calls)

    def test_install_and_update_report_only_preserve_existing_bot_and_no_cloud_opt_in(self):
        # Actual installer/update entry points; synthetic project inventory and no external commands.
        project = {"repo": str(self.base / "existing"), "bot": "existing-bot", "space_id": "existing-tracker"}
        (self.base / "existing").mkdir()
        self.afp.af.save({"projects": {"Example": project}})
        item = {"name": "Example", "path": project["repo"], "state": "unenrolled", "reason": "missing marker",
                "registered_name": "Example", "project_id": "fixture-project", "host": "local"}
        with mock.patch.object(self.afp.rec, "orca_setups", return_value=([], None)), \
             mock.patch.object(self.afp.rec, "audit", return_value=[item]), \
             mock.patch.object(self.afp, "cmd_project_setup") as convert, \
             mock.patch.object(self.afp.rec, "cloud_capability") as cloud:
            for command in (lambda: self.install(), lambda: self.run_cmd(self.afp.cmd_update, cmd="update", yes=True)):
                rc, output = command()
                self.assertEqual(rc, 0, output)
                self.assertIn("Example (", output)
                self.assertIn("Report only", output)
                self.assertIn("Native chat, Run now, saved-session restore and unwrapped automations are unmanaged", output)
                saved = self.afp.af.saved()
                self.assertEqual(saved["projects"]["Example"], project)
                self.assertFalse(saved.get("project_reconciliation", {}).get("decisions"))
                self.assertEqual(self.afp.af.load()["host_capacity"]["mode"], "report")
            convert.assert_not_called()
            cloud.assert_not_called()

    def test_existing_ambiguous_settings_hold_install_and_update_without_writes(self):
        config = self.afp.af.config_path()
        for raw in (
            b'{"projects":{"Example":{"scheduled_host_precheck":true,"scheduled_host_precheck":false}}}',
            b'{"projects":{"Example":{"scheduled_host_precheck":false,"scheduled_host_precheck":true}}}',
            b'{"projects":{"Example":{"scheduled_host_precheck":true}',
        ):
            for command in (lambda: self.install(), lambda: self.run_cmd(self.afp.cmd_update, cmd="update", yes=True)):
                with self.subTest(raw=raw, command=command):
                    config.write_bytes(raw)
                    before = config.stat()
                    self.calls.clear()
                    rc, output = command()
                    self.assertNotEqual(rc, 0, output)
                    self.assertIn("Existing settings could not be loaded safely", output)
                    self.assertEqual(config.read_bytes(), raw)
                    self.assertEqual(config.stat().st_mtime_ns, before.st_mtime_ns)
                    self.assertEqual(self.calls, [])

    def test_a_banner_that_raises_does_not_stop_the_install(self):
        import banner                                            # the module afp imports (setup/ is on its path)
        def broken(*a, **k):
            raise RuntimeError("the banner broke")
        with mock.patch.object(banner, "print_banner", broken):
            rc, out = self.install()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.titles(out), [], out)
        self.assertIn("agentic-flow set-up on", out)
        self.assertNotIn("the banner broke", out)

    def test_a_missing_or_unreadable_version_prints_the_bare_name(self):
        for text in (None, "not json", '{"version": 7}', "[]"):
            with self.subTest(text=text):
                repo = self.base / f"repo-{abs(hash(text))}"; repo.mkdir()
                if text is not None:
                    (repo / "package.json").write_text(text)
                out = io.StringIO()
                with mock.patch.object(self.afp, "REPO", repo), contextlib.redirect_stdout(out):
                    self.afp.show_banner()
                self.assertEqual(out.getvalue(), "Agentic Flow\n")


class SmallInstallerFixes(unittest.TestCase):
    def test_version_flag(self):
        import subprocess, json
        root = pathlib.Path(__file__).resolve().parents[2]
        r = subprocess.run([sys.executable, str(root / "setup" / "afp.py"), "--version"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "afp " + json.loads((root / "package.json").read_text())["version"])

    def test_n_in_a_checklist_is_none_and_done(self):
        import importlib, io, contextlib
        from unittest import mock
        root = pathlib.Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(root / "setup"))
        afp = importlib.import_module("afp")
        with mock.patch.object(afp, "INTERACTIVE", True), mock.patch("builtins.input", side_effect=["n"]) as asked, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(afp.checklist("Sign in now?", [("a", "A", True), ("b", "B", False)]), [])
        self.assertEqual(asked.call_count, 1)


if __name__ == "__main__":
    unittest.main()
