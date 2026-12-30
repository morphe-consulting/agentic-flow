"""Project reconciliation must never treat default answers or remote paths as authority."""
import copy
import argparse
import os
import pathlib
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2] / "setup")]
import reconcile as rec


def row(path, project="github:acme/a", name="a", host="local", kind="git", setup="ready"):
    return dict(path=str(path), projectId=project, displayName=name, hostId=host,
                kind=kind, setupState=setup, repoId="repo-1")


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = pathlib.Path(self.temp.name) / "a"
        self.path.mkdir()
        self.path = self.path.resolve()
        self.cfg = {"projects": {}, "tools": {"agent_runner": "orca", "dev_tooling": "agentic-flow"},
                    "project_reconciliation": {"decisions": {}}}
        self.inspect = Mock(return_value={"marker": "missing", "convertible": True, "reason": "missing marker",
                                          "cloud_repository": "acme/a"})

    def audit(self, rows=None, cfg=None):
        return rec.audit(cfg or self.cfg, rows if rows is not None else [row(self.path)],
                         inspect=self.inspect)

    def test_local_path_and_matching_registration_are_required(self):
        result = self.audit()
        self.assertEqual(result[0]["state"], "unenrolled")
        cfg = copy.deepcopy(self.cfg)
        cfg["projects"]["A"] = {"repo": str(self.path), "space_id": "saved"}
        self.inspect.return_value["marker"] = "valid"
        self.assertEqual(self.audit(cfg=cfg)[0]["state"], "enrolled")
        self.assertEqual(self.audit(cfg=cfg)[0]["registered_name"], "A")

    def test_remote_and_unready_paths_never_inspected_or_mutated(self):
        result = self.audit([row(self.path, host="ssh:other"),
                             row(self.path, setup="setup-needed"),
                             row(self.path, kind="folder")])
        self.inspect.assert_not_called()
        self.assertTrue(all(item["state"] == "unknown" for item in result))

    def test_name_only_records_preserved_and_path_deduped(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["projects"]["a"] = {"space_id": "old", "bot": "old-bot"}
        rows = [row(self.path), row(self.path)]
        result = self.audit(rows, cfg)
        self.assertEqual({i["state"] for i in result}, {"unenrolled", "unknown"})
        self.assertEqual(sum(i.get("path") == str(self.path) for i in result), 1)
        self.assertEqual(result[0]["name_collision"], "a")
        self.inspect.assert_called_once()

    def test_exclusion_is_identity_bound_and_defer_is_retryable(self):
        self.cfg["project_reconciliation"]["decisions"][str(self.path)] = {
            "decision": "exclude", "project_id": "github:acme/a"}
        self.assertEqual(self.audit()[0]["state"], "excluded")
        self.assertEqual(self.audit([row(self.path, project="github:other/a")])[0]["state"], "unenrolled")
        self.cfg["project_reconciliation"]["decisions"][str(self.path)]["decision"] = "defer"
        self.assertEqual(self.audit()[0]["state"], "unenrolled")
        self.assertEqual(self.audit()[0]["prior_decision"], "defer")

    def test_unready_orca_path_cannot_be_reintroduced_by_registration(self):
        self.cfg["projects"]["A"] = {"repo": str(self.path)}
        self.inspect.return_value["marker"] = "valid"
        items = self.audit([row(self.path, setup="setup-needed")])
        self.assertTrue(all(i["state"] == "unknown" for i in items))
        self.inspect.assert_not_called()

    def test_afp_only_exclusion_without_identity_is_not_persisted_or_inherited(self):
        self.cfg["projects"]["A"] = {"repo": str(self.path)}
        self.cfg["project_reconciliation"]["decisions"][str(self.path)] = {"decision": "exclude", "project_id": None}
        items = self.audit([])
        self.assertEqual(items[0]["state"], "unenrolled")
        choose, persist = Mock(return_value="exclude"), Mock()
        rec.reconcile(self.cfg, items, interactive=True, choose=choose, convert=Mock(), persist=persist,
                      cloud_check=Mock(), say=lambda msg: None)
        self.assertNotIn("exclude", choose.call_args.args[1])
        persist.assert_not_called()

    def test_cloud_origin_change_during_consent_invalidates_approval(self):
        self.cfg["projects"]["A"] = {"repo": str(self.path)}
        self.inspect.return_value["marker"] = "valid"
        items = self.audit()
        verify = Mock(side_effect=[self.inspect.return_value, {**self.inspect.return_value, "cloud_repository": "other/repo"}])
        persist = Mock()
        rec.reconcile(self.cfg, items, interactive=True, choose=Mock(side_effect=["pilot", "confirm"]), convert=Mock(),
                      persist=persist, cloud_check=Mock(return_value={"ready": True, "reason": "test"}),
                      say=lambda msg: None, inspect=verify)
        self.assertNotIn("cloud_pilot", self.cfg["projects"]["A"])
        persist.assert_not_called()

    def test_cloud_registration_removed_during_consent_is_not_restored(self):
        self.cfg["projects"]["A"] = {"repo": str(self.path)}
        self.inspect.return_value["marker"] = "valid"
        items = self.audit()
        fresh = copy.deepcopy(self.cfg)
        fresh["projects"] = {"B": {"repo": str(self.path.parent / "b")}}
        persist = Mock()
        rec.reconcile(self.cfg, items, interactive=True, choose=Mock(side_effect=["pilot", "confirm"]), convert=Mock(),
                      persist=persist, cloud_check=Mock(return_value={"ready": True, "reason": "test"}),
                      say=lambda msg: None, inspect=self.inspect, reload_config=lambda: fresh)
        self.assertEqual(self.cfg["projects"], fresh["projects"])
        persist.assert_not_called()

    def test_conversion_callback_supplies_actual_setup_namespace_and_preserves_record(self):
        import afp
        self.cfg["projects"]["a"] = {"repo": str(self.path), "bot": "existing", "space_id": "saved"}
        fresh = copy.deepcopy(self.cfg)
        fresh["projects"]["unrelated"] = {"repo": str(self.path.parent / "elsewhere"), "bot": "new"}
        def setup(args, cfg):
            self.assertEqual(cfg["projects"]["unrelated"]["bot"], "new")
            self.assertEqual((args.dev, args.space, args.bot, args.yes), (None, None, None, False))
            self.assertEqual(cfg["projects"]["a"]["bot"], "existing")
            self.assertEqual(args.path, str(self.path))
            self.assertEqual(args.name, "a")
            return 0
        with patch.object(afp.rec, "orca_setups", return_value=([row(self.path)], None)), patch.object(afp.rec, "audit", return_value=self.audit()), patch.object(afp.rec, "clean_primary_checkout", return_value=True), patch.object(afp.rec, "inspect_repository", return_value={"marker":"valid"}), patch.object(afp.af, "load", return_value=fresh), patch.object(afp.af, "save"), patch.object(afp, "cmd_project_setup", side_effect=setup) as convert, patch.object(afp, "choose", side_effect=["convert", "defer"]), patch.object(afp, "say"), patch.object(afp, "head"):
            self.assertEqual(afp.reconcile_projects(self.cfg, interactive=True), 0)
            convert.assert_called_once()

    def test_report_only_does_not_prompt_or_convert_or_persist(self):
        before = copy.deepcopy(self.cfg)
        choose, convert, persist, cloud = (Mock() for _ in range(4))
        rec.reconcile(self.cfg, self.audit(), interactive=False, choose=choose, convert=convert,
                      persist=persist, cloud_check=cloud, say=lambda msg: None)
        self.assertEqual(self.cfg, before)
        for fn in (choose, convert, persist, cloud):
            fn.assert_not_called()

    def test_explicit_choice_and_failed_conversion(self):
        choose = Mock(return_value="convert")
        convert = Mock(return_value=False)
        persist = Mock()
        rec.reconcile(self.cfg, self.audit(), interactive=True, choose=choose, convert=convert,
                      persist=persist, cloud_check=Mock(), say=lambda msg: None)
        convert.assert_called_once()
        persist.assert_not_called()

    def test_defer_and_exclude_only_record_the_path(self):
        for choice in ("defer", "exclude"):
            with self.subTest(choice=choice):
                cfg = copy.deepcopy(self.cfg)
                convert, persist = Mock(), Mock()
                rec.reconcile(cfg, self.audit(), interactive=True, choose=Mock(return_value=choice),
                              convert=convert, persist=persist, cloud_check=Mock(), say=lambda msg: None)
                convert.assert_not_called()
                persist.assert_called_once()
                self.assertEqual(cfg["project_reconciliation"]["decisions"][str(self.path)]["decision"], choice)
                self.assertEqual(cfg["projects"], {})

    def test_cloud_opt_in_is_explicit_and_pending_if_local_checks_fail(self):
        self.cfg["projects"]["A"] = {"repo": str(self.path), "space_id": "saved"}
        self.inspect.return_value["marker"] = "valid"
        for ready, expected in ((False, "requested"), (True, "approved")):
            with self.subTest(ready=ready):
                cfg = copy.deepcopy(self.cfg)
                choose = Mock(side_effect=["pilot", "confirm"])
                rec.reconcile(cfg, self.audit(cfg=cfg), interactive=True, choose=choose, convert=Mock(),
                              persist=Mock(), cloud_check=Mock(return_value={"ready": ready, "reason": "check"}),
                              say=lambda msg: None, inspect=self.inspect)
                p = cfg["projects"]["A"]["cloud_pilot"]
                self.assertEqual(p["state"], expected)
                self.assertEqual(p["repository"], "acme/a")
                self.assertEqual(p["scope"], "github-branch-only")
                self.assertTrue(p["owner_opt_in"])
                self.assertFalse(p["execution_enabled"])
                self.assertNotIn("secret", p)

    def test_invalid_orca_receipt_is_not_empty_inventory(self):
        mock = Mock(return_value=(0, '{"ok":true,"result":{}}'))
        rows, warning = rec.orca_setups(self.cfg, mock)
        self.assertEqual(rows, [])
        self.assertTrue(warning)
        mock.assert_called_once_with("project", "setups", "--environment", "local", "--json",
                                     timeout=10, cfg=self.cfg)

    def test_cloud_origin_multiple_values_or_effective_push_mismatch(self):
        def git(*args):
            return subprocess.run(["git", "-C", str(self.path), *args], check=True, capture_output=True, text=True)
        with patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}):
            git("init", "-q")
            first = "https://github.com/acme/a.git"
            for second in ("https://github.com/other/b.git", first, "git@github.com:acme/a.git", ""):
                with self.subTest(second=second):
                    git("config", "--replace-all", "remote.origin.url", first)
                    git("config", "--add", "remote.origin.url", second)
                    inspected = rec.inspect_repository(str(self.path))
                    self.assertTrue(inspected["convertible"])
                    self.assertEqual(inspected["marker"], "missing")
                    self.assertIsNone(inspected["cloud_repository"])
            git("config", "--replace-all", "remote.origin.url", first)
            self.assertEqual(rec.inspect_repository(str(self.path))["cloud_repository"], "acme/a")
            git("config", "remote.origin.pushurl", "https://github.com/other/b.git")
            self.assertIsNone(rec.inspect_repository(str(self.path))["cloud_repository"])
            git("config", "--unset-all", "remote.origin.pushurl")
            git("config", "url.https://github.com/other/.insteadOf", "https://github.com/acme/")
            self.assertIsNone(rec.inspect_repository(str(self.path))["cloud_repository"])

    def test_whitespace_push_url_change_during_consent_is_not_authorized(self):
        def git(*args):
            return subprocess.run(["git", "-C", str(self.path), *args], check=True, capture_output=True)
        with patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}):
            git("init", "-q")
            git("remote", "add", "origin", "https://github.com/acme/a.git")
            shared = self.path.parent / "workflow"
            shared.mkdir()
            (shared / "manage.py").write_text("")
            (self.path / ".agentic-flow.json").write_text(__import__("json").dumps({"version": 1, "shared_root": str(shared)}))
            self.cfg["projects"]["a"] = {"repo": str(self.path)}
            for value in (" https://github.com/acme/a.git", "https://github.com/acme/a.git ", "https://github.com/acme/a.git\r"):
                with self.subTest(value=repr(value)):
                    self.cfg["projects"]["a"].pop("cloud_pilot", None)
                    subprocess.run(["git", "-C", str(self.path), "config", "--unset-all", "remote.origin.pushurl"], capture_output=True)
                    items = rec.audit(self.cfg, [row(self.path)])
                    def choose(question, options, default):
                        if "confirm" in options:
                            git("config", "remote.origin.pushurl", value)
                            return "confirm"
                        return "pilot"
                    persist = Mock()
                    rec.reconcile(self.cfg, items, interactive=True, choose=choose, convert=Mock(),
                                  persist=persist, cloud_check=Mock(return_value={"ready": True, "reason": "test"}),
                                  say=lambda _: None)
                    persist.assert_not_called()
                    self.assertNotIn("cloud_pilot", self.cfg["projects"]["a"])

    @unittest.skipIf(os.name == "nt", "fixture requires POSIX byte-valued argv")
    def test_undecodable_git_url_leaves_ordinary_checkout_eligible(self):
        def git(*args):
            return subprocess.run(["git", "-C", str(self.path), *args], check=True, capture_output=True)
        with patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}):
            git("init", "-q")
            for key in ("remote.origin.url", "remote.origin.pushurl"):
                with self.subTest(key=key):
                    git("config", "remote.origin.url", "https://github.com/acme/a.git")
                    git("config", key, b"https://github.com/acme/\xff.git")
                    result = rec.inspect_repository(str(self.path))
                    self.assertTrue(result["convertible"])
                    self.assertIsNone(result["cloud_repository"])
                    self.assertTrue(rec.clean_primary_checkout(str(self.path)))

    def test_cloud_origin_becomes_ambiguous_during_confirmation(self):
        def git(*args):
            return subprocess.run(["git", "-C", str(self.path), *args], check=True, capture_output=True, text=True)
        with patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}):
            git("init", "-q")
            git("remote", "add", "origin", "https://github.com/acme/a.git")
            shared = self.path.parent / "workflow"
            shared.mkdir()
            (shared / "manage.py").write_text("")
            (self.path / ".agentic-flow.json").write_text(__import__("json").dumps({"version": 1, "shared_root": str(shared)}))
            self.cfg["projects"]["a"] = {"repo": str(self.path)}
            items = rec.audit(self.cfg, [row(self.path)])
            def choose(question, options, default):
                if "confirm" in options:
                    git("config", "--add", "remote.origin.url", "https://github.com/other/b.git")
                    return "confirm"
                return "pilot"
            persist = Mock()
            rec.reconcile(self.cfg, items, interactive=True, choose=choose, convert=Mock(),
                          persist=persist, cloud_check=Mock(return_value={"ready": True, "reason": "test"}),
                          say=lambda _: None)
            persist.assert_not_called()
            self.assertNotIn("cloud_pilot", self.cfg["projects"]["a"])

    def test_convert_callback_rechecks_registration_after_prompt(self):
        import afp
        alias = self.path.parent / "alias"
        alias.symlink_to(self.path, target_is_directory=True)
        for existing in (False, True):
            with self.subTest(existing=existing):
                cfg = copy.deepcopy(self.cfg)
                if existing:
                    cfg["projects"]["a"] = {"repo": str(self.path), "bot": "existing"}
                fresh = copy.deepcopy(cfg)
                fresh["projects"]["other"] = {"repo": str(alias)}
                with patch.object(afp.rec, "orca_setups", return_value=([row(self.path)], None)), \
                     patch.object(afp.rec, "audit", return_value=self.audit(cfg=cfg)), \
                     patch.object(afp.rec, "clean_primary_checkout", return_value=True), \
                     patch.object(afp.af, "load", return_value=fresh), patch.object(afp.af, "save") as save, \
                     patch.object(afp, "cmd_project_setup", return_value=1) as setup, \
                     patch.object(afp, "choose", return_value="convert"), patch.object(afp, "ask", return_value="a"), \
                     patch.object(afp, "say"), patch.object(afp, "head"):
                    self.assertEqual(afp.reconcile_projects(cfg, interactive=True), 0)
                    setup.assert_not_called()
                    save.assert_not_called()

    def test_convert_tracker_binding_reloads_after_confirmation(self):
        import afp
        cfg = copy.deepcopy(self.cfg)
        cfg["projects"]["a"] = {"bot": "original", "space_id": "saved"}
        fresh = copy.deepcopy(cfg)
        def confirm(*args, **kwargs):
            fresh["projects"]["a"]["bot"] = "different"
            return True
        with patch.object(afp.rec, "orca_setups", return_value=([row(self.path)], None)), \
             patch.object(afp.rec, "audit", return_value=self.audit(cfg=cfg)), \
             patch.object(afp.rec, "clean_primary_checkout", return_value=True), \
             patch.object(afp.af, "load", side_effect=lambda **_: copy.deepcopy(fresh)), patch.object(afp.af, "save") as save, \
             patch.object(afp, "cmd_project_setup", return_value=1) as setup, \
             patch.object(afp, "choose", return_value="convert"), patch.object(afp, "ask", return_value="a"), \
             patch.object(afp, "confirm", side_effect=confirm), patch.object(afp, "say"), patch.object(afp, "head"):
            self.assertEqual(afp.reconcile_projects(cfg, interactive=True), 0)
            setup.assert_not_called()
            save.assert_not_called()

    def test_guarded_standard_setup_checks_before_registry_write(self):
        import afp
        cfg = copy.deepcopy(self.cfg)
        cfg["tools"]["work_tracker"] = "clickup"
        cfg["projects"]["a"] = {"repo": str(self.path), "bot": "existing"}
        workflow = self.path.parent / "workflow"
        workflow.mkdir()
        (workflow / "manage.py").write_text("")
        fast = self.path / ".agentic" / "fast-test"
        fast.parent.mkdir()
        fast.write_text("fixture-test")
        args = argparse.Namespace(path=str(self.path), name="a", yes=False, dev=None, space=None, bot=None,
                                  reconcile_identity={"path": str(self.path), "names": {"a"}, "name": "a",
                                                   "record": copy.deepcopy(cfg["projects"]["a"])})
        def git_result(command, **kwargs):
            stdout = str(self.path) if "--show-toplevel" in command else ""
            return subprocess.CompletedProcess(command, 0, stdout, "")
        for conflict in (True, False):
            with self.subTest(conflict=conflict):
                current = copy.deepcopy(cfg)
                current["projects"]["other"] = {"repo": str(self.path if conflict else self.path.parent / "elsewhere"),
                                                "bot": "new"}
                with patch.object(afp, "run", side_effect=git_result), patch.object(afp, "workflow_home", return_value=(workflow, "fixture")), \
                     patch.object(afp, "bmad_version", return_value=None), patch.object(afp, "bmad7_install", return_value="bmad6"), \
                     patch.object(afp, "latest_bmad", return_value=None), patch.object(afp, "set_loop_models"), \
                     patch.object(afp, "confirm", return_value=False), patch.object(afp, "ask", return_value="new-space"), \
                     patch.object(afp.af, "saved", return_value=copy.deepcopy(cfg)), patch.object(afp.af, "load", return_value=current), \
                     patch.object(afp.af, "save") as save, patch.object(afp, "say"), patch.object(afp, "head"):
                    self.assertEqual(afp.cmd_project_setup(args, cfg), 1 if conflict else 0)
                    if conflict:
                        save.assert_not_called()
                    else:
                        saved = save.call_args.args[0]
                        self.assertEqual(saved["projects"]["other"]["bot"], "new")
                        self.assertEqual(saved["projects"]["a"]["bot"], "existing")
                        self.assertEqual(saved["projects"]["a"]["space_id"], "new-space")

    def test_strict_registry_reload_rejects_unreadable_or_ambiguous_records(self):
        import afp
        config = self.path / "fixture-settings.json"
        for text in ('{broken', '{"projects": []}', '{"projects": {"a": null}}',
                     '{"projects": {"a": {"bot": "old", "bot": "different"}}}'):
            with self.subTest(text=text):
                config.write_text(text)
                with patch.object(afp.af, "config_path", return_value=config):
                    with self.assertRaises(ValueError):
                        afp.af.load(strict=True)

    def test_cloud_preference_not_saved_when_registry_reload_fails(self):
        self.cfg["projects"]["A"] = {"repo": str(self.path)}
        self.inspect.return_value["marker"] = "valid"
        items = self.audit()
        persist = Mock()
        rec.reconcile(self.cfg, items, interactive=True, choose=Mock(side_effect=["pilot", "confirm"]),
                      convert=Mock(), persist=persist, cloud_check=Mock(return_value={"ready": True, "reason": "test"}),
                      say=lambda msg: None, inspect=self.inspect, reload_config=Mock(side_effect=ValueError("bad registry")))
        persist.assert_not_called()
        self.assertNotIn("cloud_pilot", self.cfg["projects"]["A"])


    def test_real_git_inspection_primary_marker_and_linked_worktree(self):
        def git(*args):
            return subprocess.run(["git", "-C", str(self.path), *args], check=True, capture_output=True, text=True)
        git("init", "-q")
        git("remote", "add", "origin", "https://github.com/acme/a.git")
        missing = rec.inspect_repository(str(self.path))
        self.assertTrue(missing["convertible"])
        self.assertEqual(missing["cloud_repository"], "acme/a")
        self.assertTrue(rec.clean_primary_checkout(str(self.path)))
        shared = self.path.parent / "workflow"
        shared.mkdir()
        (shared / "manage.py").write_text("")
        marker = self.path / ".agentic-flow.json"
        marker.write_text(__import__("json").dumps({"version": 1, "shared_root": str(shared)}))
        self.assertEqual(rec.inspect_repository(str(self.path))["marker"], "valid")
        self.assertFalse(rec.clean_primary_checkout(str(self.path)))
        git("add", "-A")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
        lane = self.path.parent / "lane"
        git("worktree", "add", "--detach", str(lane), "HEAD")
        self.assertFalse(rec.inspect_repository(str(lane))["convertible"])
        marker.write_text('{"version":1,"shared_root":"/missing-afp-fixture"}')
        self.assertFalse(rec.inspect_repository(str(self.path))["convertible"])

    def test_cloud_check_never_calls_cloud_launch(self):
        from subprocess import CompletedProcess
        def runner(command):
            if command[-1] == "--help":
                return CompletedProcess(command, 0, "  --cloud [description|session_id|url]\n", "")
            return CompletedProcess(command, 0,
                                    '{"loggedIn":true,"authMethod":"claude.ai","apiProvider":"firstParty","subscriptionType":"max"}', "")
        call = Mock(side_effect=runner)
        self.assertTrue(rec.cloud_capability(run=call, which=lambda _: "/fake/claude", environ={})["ready"])
        self.assertEqual([c.args[0] for c in call.call_args_list], [
            ["/fake/claude", "--help"], ["/fake/claude", "auth", "status", "--json"]])
        self.assertFalse(rec.cloud_capability(run=call, which=lambda _: "/fake/claude",
                                             environ={"ANTHROPIC_API_KEY": "not-a-real-key"})["ready"])


if __name__ == "__main__":
    unittest.main()
