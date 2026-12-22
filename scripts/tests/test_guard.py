"""The machine guard (scripts/guard.py): which processes it may stop, and that it stops nothing else."""
import contextlib, io, json, os, pathlib, plistlib, re, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import guard as g   # noqa: E402

ME = 501
ROOT = "/Users/u/orca/workspaces"
CFG = {"roots": [ROOT], "keep": [], "leftover_minutes": 30.0, "idle_minutes": 30.0}
T0 = 1_800_000_000.0


def P(pid, ppid, cmd, cwd=None, uid=ME, tty="??", start=None, cpu=1.0, comm=None):
    return {"pid": pid, "ppid": ppid, "uid": uid, "tty": tty, "start": start or f"Tue Dec 22 10:00:{pid % 60:02d} 2026",
            "cpu": cpu, "cmd": cmd, "comm": comm if comm is not None else cmd.split(" ")[0], "cwd": cwd}


def base():
    """launchd, the runner's daemon, and one live session in project/live with a test server below it."""
    return [P(1, 0, "/sbin/launchd", "/", uid=0),
            P(100, 1, "/Users/u/.orca/orcad-artifacts/x/bin/node /Users/u/.orca/orcad-artifacts/x/orcad-server.js", "/Users/u/.orca/orcad-artifacts/x"),
            P(200, 100, "/Users/u/.orca/orcad-artifacts/x/bin/orca-provider-exec --cli-input-fd7 session", "/Users/u/.orca"),
            P(201, 200, "claude --resume", f"{ROOT}/project/live"),
            P(202, 201, "node server.js", f"{ROOT}/project/live/app")]


def left(procs, cfg=CFG, me=999999):
    return sorted(p["pid"] for p in g.classify(procs, cfg, ME, me)["leftovers"])


class Classify(unittest.TestCase):
    def test_an_orphan_in_a_worktree_with_no_session_is_a_leftover(self):
        procs = base() + [P(300, 1, "node src/local-server.ts", f"{ROOT}/project/gone/infra"), P(301, 300, "esbuild --service", f"{ROOT}/project/gone/infra")]
        self.assertEqual(left(procs), [300, 301])
        self.assertEqual({p["worktree"] for p in g.classify(procs, CFG, ME, 999999)["leftovers"]}, {f"{ROOT}/project/gone"})

    def test_nothing_under_a_live_session_or_in_its_worktree_is_one(self):
        procs = base() + [P(300, 1, "node detached-by-the-agent.js", f"{ROOT}/project/live")]   # the agent's own detached job
        self.assertEqual(left(procs), [])

    def test_a_worktree_a_session_only_names_in_a_command_is_busy(self):
        procs = base() + [P(203, 201, f"git -C {ROOT}/project/other status", "/tmp"), P(300, 1, "node x.js", f"{ROOT}/project/other")]
        self.assertEqual(left(procs), [])

    def test_any_agent_protects_its_tree_and_worktree_however_it_was_started(self):
        for agent in (P(400, 1, "claude -p go", f"{ROOT}/project/tm"),                        # launchd, tmux or by hand: no runner parent
                      P(400, 1, "node /opt/homebrew/lib/node_modules/@openai/codex/bin/codex.js exec", f"{ROOT}/project/tm", comm="node"),
                      P(400, 1, "/Users/u/.local/share/claude/versions/2.1.0/claude", f"{ROOT}/project/tm", comm="/Users/u/.local/share/claude/versions/2.1.0/claude")):
            procs = base() + [agent, P(401, 400, "node build.js", f"{ROOT}/project/tm"), P(402, 1, "node orphan.js", f"{ROOT}/project/tm")]
            self.assertEqual(left(procs), [], agent["cmd"])

    def test_what_has_a_terminal_and_everything_below_it_is_left_alone(self):
        procs = base() + [P(500, 1, "-zsh", f"{ROOT}/project/term", tty="ttys004"), P(501, 500, "node dev.js", f"{ROOT}/project/term"),
                          P(502, 1, "node orphan.js", f"{ROOT}/project/term")]
        self.assertEqual(left(procs), [])           # and a terminal working there makes the worktree busy

    def test_shared_programs_and_what_they_run_are_left_alone(self):
        for cmd in ("tmux new -s bots", "ssh -MN host", "git fsmonitor--daemon run", "/Applications/Orca.app/Contents/MacOS/Orca --serve"):
            procs = base() + [P(600, 1, cmd, f"{ROOT}/project/shared"), P(601, 600, "node child.js", f"{ROOT}/project/elsewhere")]
            self.assertEqual(left(procs), [], cmd)

    def test_the_runners_own_children_are_not_orphans(self):
        procs = base() + [P(700, 100, "zsh -c sleep", f"{ROOT}/project/pty"), P(701, 200, "node helper.js", f"{ROOT}/project/pty")]
        self.assertEqual(left(procs), [])

    def test_only_this_users_processes_and_only_where_they_work(self):
        procs = base() + [P(800, 1, "node x.js", f"{ROOT}/project/a", uid=502),              # another user's
                          P(801, 1, f"tail -f {ROOT}/project/b/log.txt", "/tmp"),                # only names a worktree
                          P(802, 1, "node x.js", f"{ROOT}/project"),                             # not inside a worktree
                          P(803, 1, "node x.js", f"{ROOT}-old/project/c"),                       # a folder that only starts the same
                          P(804, 1, "node x.js", None),                                          # working folder unknown
                          P(805, 802, "node y.js", f"{ROOT}/project/d"),                         # run by an orphan that works outside any worktree (a service)
                          P(806, 4242, "node z.js", f"{ROOT}/project/e")]                        # parent missing from the list, and not the first process
        self.assertEqual(left(procs), [])
        procs = base() + [P(810, 1, "turbo run test", f"{ROOT}/project/a"), P(811, 810, "node y.js", f"{ROOT}/project/b")]   # an orphan in one worktree, its child in another
        self.assertEqual(left(procs), [810, 811])
        self.assertEqual(left(procs + [P(400, 1, "claude", f"{ROOT}/project/a")]), [])                                         # busy at the top: the whole chain stays
        self.assertEqual(left(procs + [P(400, 1, "claude", f"{ROOT}/project/b")]), [])                                         # busy where the child works: its parent stays too

    def test_the_keep_list(self):
        procs = base() + [P(300, 1, "node storybook-server.js", f"{ROOT}/project/gone"), P(301, 300, "esbuild", f"{ROOT}/project/gone"), P(302, 1, "node other.js", f"{ROOT}/project/gone2")]
        self.assertEqual(left(procs, dict(CFG, keep=[re.compile("storybook")])), [302])    # and what a kept process runs, and its worktree

    def test_the_guard_never_lists_itself_or_what_started_it(self):
        procs = base() + [P(900, 1, "bash run-guard.sh", f"{ROOT}/project/gone"), P(901, 900, "python3 guard.py --apply", f"{ROOT}/project/gone"), P(902, 1, "node x.js", f"{ROOT}/project/gone"), P(903, 1, "node x.js", f"{ROOT}/project/gone2")]
        self.assertEqual(left(procs, me=901), [903])            # and where the guard's launcher works is busy

    def test_a_busy_worktree_anywhere_along_the_chain_protects(self):
        procs = base() + [P(820, 1, "sh run.sh", f"{ROOT}/project/a"), P(821, 820, "node mid.js", f"{ROOT}/project/live"), P(822, 821, "node leaf.js", f"{ROOT}/project/c")]
        self.assertEqual(left(procs), [])

    def test_agents_and_named_worktrees_are_recognised_in_any_letter_case_and_with_spaces(self):
        for cmd in ("node /opt/CODEX.js exec", "node /opt/lib/Claude.mjs", "/usr/local/bin/CLAUDE -p x"):
            procs = base() + [P(400, 1, cmd, f"{ROOT}/project/up", comm=cmd.split(" ")[0]), P(401, 400, "node build.js", f"{ROOT}/project/up")]
            self.assertEqual(left(procs), [], cmd)
        spaced = f"{ROOT}/project/other work"
        procs = base() + [P(203, 201, f'git -C "{spaced}" status', "/tmp"), P(300, 1, "node x.js", spaced), P(301, 1, "node x.js", f"{ROOT}/project/elsewhere")]
        self.assertEqual(left(procs), [301])                     # the quoted worktree, spaces and all, is busy
        escaped = spaced.replace(" ", "\\ ")
        procs = base() + [P(203, 201, f"sh -c cd {escaped} && make", "/tmp"), P(300, 1, "node x.js", spaced), P(301, 1, "node x.js", f"{ROOT}/project/elsewhere")]
        self.assertEqual(left(procs), [301])                     # and so is one named with a shell-escaped space

    def test_an_agent_whose_working_folder_cannot_be_read_stops_the_run(self):
        with self.assertRaises(g.Stop):
            g.classify(base() + [P(400, 1, "claude", None)], CFG, ME, 999999)

    def test_sessions_are_the_runners_agents(self):
        procs = base() + [P(400, 1, "claude", f"{ROOT}/project/tm")]
        s = g.classify(procs, CFG, ME, 999999)["sessions"]
        self.assertEqual([(x["pid"], x["worktree"], x["cpu"]) for x in s], [(201, f"{ROOT}/project/live", 2.0)])


class Decide(unittest.TestCase):
    def found(self, *pids):
        return {"leftovers": [dict(P(pid, 1, "node x.js", f"{ROOT}/p/w"), worktree=f"{ROOT}/p/w") for pid in pids], "sessions": []}

    def test_first_seen_then_asked_after_30_minutes_then_killed_five_minutes_later(self):
        a, s = g.decide(self.found(300), {}, CFG, T0); self.assertEqual(a, [])
        a, s = g.decide(self.found(300), s, CFG, T0 + 29 * 60); self.assertEqual(a, [])
        a, s = g.decide(self.found(300), s, CFG, T0 + 30 * 60); self.assertEqual([(x["signal"], x["pid"]) for x in a], [("TERM", 300)])
        a2, s2 = g.decide(self.found(300), s, CFG, T0 + 31 * 60); self.assertEqual([x["signal"] for x in a2], ["TERM"])   # not marked as asked: asked again, never killed
        g.mark_asked(s, a[0], T0 + 30 * 60)
        a, s = g.decide(self.found(300), s, CFG, T0 + 34 * 60); self.assertEqual(a, [])
        a, s = g.decide(self.found(300), s, CFG, T0 + 35 * 60); self.assertEqual([(x["signal"], x["pid"]) for x in a], [("KILL", 300)])

    def test_a_process_that_stops_being_a_leftover_starts_again_from_nothing(self):
        _, s = g.decide(self.found(300), {}, CFG, T0)
        a, s = g.decide(self.found(300), s, CFG, T0 + 40 * 60); g.mark_asked(s, a[0], T0 + 40 * 60)
        _, s = g.decide(self.found(), s, CFG, T0 + 41 * 60)                      # a session started in its worktree
        self.assertEqual(s["leftovers"], {})
        a, s = g.decide(self.found(300), s, CFG, T0 + 50 * 60); self.assertEqual(a, [])   # neither asked nor killed straight away

    def test_the_same_id_with_another_start_time_is_another_process(self):
        _, s = g.decide(self.found(300), {}, CFG, T0)
        other = {"leftovers": [dict(P(300, 1, "node x.js", f"{ROOT}/p/w", start="Tue Dec 22 11:11:11 2026"), worktree=f"{ROOT}/p/w")], "sessions": []}
        a, s = g.decide(other, s, CFG, T0 + 60 * 60); self.assertEqual(a, [])

    def sess(self, cpu, tree=("201:a", "202:b")):
        return {"leftovers": [], "sessions": [{"pid": 201, "start": "a", "key": "201:a", "worktree": None, "cwd": "/x", "cpu": cpu, "tree": sorted(tree)}]}

    def test_idle_needs_unbroken_quiet_samples_over_the_whole_window(self):
        s = {}
        for minute, cpu, idle in ((0, 10.0, False), (10, 12.0, False), (20, 14.0, False), (30, 16.0, True), (40, 60.0, False), (50, 61.0, False)):
            f = self.sess(cpu); _, s = g.decide(f, s, CFG, T0 + minute * 60); self.assertEqual(f["sessions"][0]["idle"], idle, minute)

    def test_a_gap_a_changed_tree_or_falling_cpu_proves_nothing(self):
        for breaker in (lambda: self.sess(11.0, tree=("201:a",)), lambda: self.sess(5.0)):   # a child went, or CPU fell
            s = {}
            for minute in (0, 10, 20):
                _, s = g.decide(self.sess(10.0), s, CFG, T0 + minute * 60)
            f = breaker(); _, s = g.decide(f, s, CFG, T0 + 30 * 60); self.assertFalse(f["sessions"][0]["idle"])
            self.assertEqual(f["sessions"][0]["watched_minutes"], 0)
        s = {}
        _, s = g.decide(self.sess(10.0), s, CFG, T0)
        f = self.sess(10.0); _, s = g.decide(f, s, CFG, T0 + 40 * 60); self.assertFalse(f["sessions"][0]["idle"])   # 40 minutes unseen: the machine slept, or the guard did not run


class Run(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.base = pathlib.Path(tmp.name).resolve()
        self.runner = self.base / "runner"; self.runner.mkdir(); self.ws = self.base / "home" / "orca" / "workspaces"; self.ws.mkdir(parents=True)
        self.config = self.base / "config.json"; self.config.write_text(json.dumps({"version": 1, "guard": {"workspaces": [str(self.ws)]}}))
        for patch in (mock.patch.dict(os.environ, {"AGENTIC_FLOW_CONFIG": str(self.config), "ORCA_USER_DATA_PATH": str(self.runner), "HOME": str(self.base / "home")}),
                      mock.patch.object(g.os, "getuid", lambda: ME), mock.patch.object(g.os, "getpid", lambda: 999999)):
            patch.start(); self.addCleanup(patch.stop)
        self.sent = []; self.same = True; self.takes = []

    def procs(self, extra=True):
        b = [dict(p, cwd=(p["cwd"] or "").replace(ROOT, str(self.ws)) or None, cmd=p["cmd"].replace(ROOT, str(self.ws))) for p in base()]
        return b + ([P(300, 1, "node x.js", f"{self.ws}/project/gone")] if extra else [])

    def go(self, apply=True, now=T0, take=None):
        out = []
        def taker():
            self.takes.append(1); return (take or self.procs)()
        rc = g.run(apply, now=now, take=taker, same=lambda pid, start: self.same, signal_fn=lambda a: self.sent.append((a["signal"], a["pid"])), out=out.append)
        return rc, "\n".join(out)

    def test_looking_signals_nothing_however_old_the_leftover(self):
        self.go(apply=False); rc, out = self.go(apply=False, now=T0 + 3600)
        self.assertEqual(self.sent, []); self.assertIn("--apply would signal 1 now; nothing was signalled", out); self.assertIn("Leftovers: 1 processes in 1 worktrees", out)
        self.assertFalse((self.runner / "guard.log").exists())
        self.assertEqual(sorted(p.name for p in self.runner.iterdir()), ["guard-state.json", "guard.lock"])

    def test_apply_asks_then_kills_and_logs_without_command_lines(self):
        self.go(); self.assertEqual(self.sent, [])
        self.go(now=T0 + 1800); self.assertEqual(self.sent, [("TERM", 300)])
        self.go(now=T0 + 1800 + 120); self.assertEqual(self.sent, [("TERM", 300)])
        rc, out = self.go(now=T0 + 1800 + 300); self.assertEqual(self.sent, [("TERM", 300), ("KILL", 300)]); self.assertIn("Stopped now: 1", out)
        log = (self.runner / "guard.log").read_text(); self.assertEqual(len(log.splitlines()), 2); self.assertNotIn("x.js", log); self.assertIn(f"{self.ws}/project/gone", log)

    def test_a_process_that_is_no_longer_the_same_one_is_not_signalled(self):
        self.go(); self.same = False; rc, out = self.go(now=T0 + 1800)
        self.assertEqual(self.sent, []); self.assertIn("had changed and were left alone", out)
        self.same = True; self.go(now=T0 + 1900); self.assertEqual(self.sent, [("TERM", 300)])   # asked, never killed unasked

    def test_a_session_that_starts_between_the_two_looks_saves_it(self):
        self.go()
        looks = iter([self.procs, lambda: self.procs() + [P(400, 1, "claude", f"{self.ws}/project/gone")]])
        self.go(now=T0 + 1800, take=lambda: next(looks)()); self.assertEqual(self.sent, [])

    def test_a_session_that_starts_while_signals_are_going_out_saves_the_rest(self):
        two = lambda: self.procs() + [P(310, 1, "node y.js", f"{self.ws}/project/zzz")]
        self.go(take=two)
        looks = iter([two, two, lambda: two() + [P(400, 1, "claude", f"{self.ws}/project/zzz")]])   # first look, then one before each worktree
        self.go(now=T0 + 1800, take=lambda: next(looks)()); self.assertEqual(self.sent, [("TERM", 300)])
        state = json.loads((self.runner / "guard-state.json").read_text())["leftovers"]
        self.assertEqual([k.split(":")[0] for k in state], ["300"])   # and the saved record is the latest look: 310 is no leftover now

    def test_protection_seen_on_the_second_look_clears_the_timers(self):
        self.go(); self.go(now=T0 + 1800); self.assertEqual(self.sent, [("TERM", 300)])
        looks = iter([self.procs, lambda: self.procs() + [P(400, 1, "claude", f"{self.ws}/project/gone")]])
        self.go(now=T0 + 2200, take=lambda: next(looks)()); self.assertEqual(self.sent, [("TERM", 300)])   # no kill: a session is there now
        self.go(now=T0 + 2300); self.assertEqual(self.sent, [("TERM", 300)])                                # session gone again: counting starts over
        self.assertIsNone(json.loads((self.runner / "guard-state.json").read_text())["leftovers"][f"300:{self.procs()[-1]['start']}"]["asked"])

    def test_the_grace_period_counts_from_when_the_signal_went_out(self):
        self.go(); out = []
        g.run(True, now=T0 + 1800, take=self.procs, same=lambda *a: True, signal_fn=lambda a: self.sent.append((a["signal"], a["pid"])), out=out.append, clock=lambda: T0 + 1800 + 240)
        self.go(now=T0 + 1800 + 300); self.assertEqual(self.sent, [("TERM", 300)])            # asked 240 s later than the run began: one minute is not five
        self.go(now=T0 + 1800 + 540); self.assertEqual(self.sent, [("TERM", 300), ("KILL", 300)])

    def test_a_machine_that_cannot_be_read_again_stops_the_signals_and_keeps_what_was_asked(self):
        two = lambda: self.procs() + [P(310, 1, "node y.js", f"{self.ws}/project/zzz")]
        self.go(take=two); n = []
        def same(pid, start):
            n.append(pid)
            if len(n) > 1: raise g.Stop("ps failed")
            return True
        with self.assertRaises(g.Stop):
            g.run(True, now=T0 + 1800, take=two, same=same, signal_fn=lambda a: self.sent.append((a["signal"], a["pid"])), out=lambda *_: None)
        self.assertEqual(self.sent, [("TERM", 300)])
        self.assertIsNotNone(json.loads((self.runner / "guard-state.json").read_text())["leftovers"][f"300:{self.procs()[-1]['start']}"]["asked"])

    def test_a_timer_cleared_by_one_look_stays_cleared_for_the_rest_of_the_run(self):
        two = lambda: self.procs() + [P(310, 1, "node y.js", f"{self.ws}/project/zzz")]
        agent = lambda: two() + [P(400, 1, "claude", f"{self.ws}/project/zzz")]
        self.go(take=two); self.go(now=T0 + 1800, take=two); self.assertEqual(sorted(self.sent), [("TERM", 300), ("TERM", 310)])
        looks = iter([two, agent, two])                   # at kill time: a session is in zzz during the first group's look, gone by the second's
        self.go(now=T0 + 2200, take=lambda: next(looks)())
        self.assertEqual(sorted(self.sent), [("KILL", 300), ("TERM", 300), ("TERM", 310)])   # 310 is not killed on old timers
        rec = json.loads((self.runner / "guard-state.json").read_text())["leftovers"]
        self.assertEqual([(v["first"], v["asked"]) for k, v in rec.items() if k.startswith("310:")], [(T0 + 2200, None)])

    def test_a_reader_that_was_killed_or_failed_stops_the_run(self):
        done = lambda rc, out="": subprocess.CompletedProcess([], rc, out, "")
        ps = "    7     1   501 ??       Mon Dec  7 09:08:07 2026        0:01.25 node a b\n"
        for rc, stops in ((0, False), (1, False), (-9, True), (2, True)):
            answers = iter([done(0, "    7 node\n"), done(0, ps), done(rc, "p7\nfcwd\nn/tmp\n")])
            with mock.patch.object(g, "_run", lambda cmd: next(answers)), mock.patch.object(g.os, "getuid", lambda: 501):
                if stops:
                    with self.assertRaises(g.Stop): g.snapshot()
                else: self.assertEqual(g.snapshot()[0]["cwd"], "/tmp")

    def test_an_agent_that_ended_between_the_two_readings_is_dropped_and_one_still_there_is_kept(self):
        done = lambda rc, out="", err="": subprocess.CompletedProcess([], rc, out, err)
        ps = ("    7     1   501 ??       Mon Dec  7 09:08:07 2026        0:01.25 node a b\n"
              "    8     1   501 ??       Mon Dec  7 09:08:08 2026        0:01.25 claude --resume\n")
        first = [done(0, "    7 node\n    8 claude\n"), done(0, ps), done(1, "p7\nfcwd\nn/tmp\n")]
        def snap(*recheck):
            answers = iter(first + list(recheck))
            with mock.patch.object(g, "_run", lambda cmd: next(answers)), mock.patch.object(g.os, "getuid", lambda: 501):
                return [p["pid"] for p in g.snapshot()]
        self.assertEqual(snap(done(1)), [7])                                                        # gone: dropped
        self.assertEqual(snap(done(0, "8\n"), done(0, "Mon Dec  7 09:08:08 2026\n")), [7, 8])     # still there: kept, and classify stops the run
        with self.assertRaises(g.Stop): snap(done(0, "8\n"), done(0, "Tue Dec  8 01:01:01 2026\n"))   # its id is another process now
        with self.assertRaises(g.Stop): snap(done(2))                                               # the re-check itself failed
        with self.assertRaises(g.Stop): snap(done(1, "", "ps: error"))

    def test_a_stop_part_way_says_how_many_signals_went_out(self):
        two = lambda: self.procs() + [P(310, 1, "node y.js", f"{self.ws}/project/zzz")]
        self.go(take=two); n = []
        def same(pid, start):
            n.append(pid)
            if len(n) > 1: raise g.Stop("ps failed")
            return True
        err = io.StringIO()
        real = g.run
        with mock.patch.object(g, "run", lambda apply, quiet=False: real(apply, quiet, now=T0 + 1800, take=two, same=same, signal_fn=lambda a: None, out=lambda *_: None)), contextlib.redirect_stderr(err):
            self.assertEqual(g.main(["--apply"]), 3)
        self.assertIn("after sending 1 signal", err.getvalue()); self.assertNotIn("stopped, nothing was signalled", err.getvalue())

    def test_still_same_tells_gone_from_unreadable(self):
        done = lambda rc, out="", err="": subprocess.CompletedProcess([], rc, out, err)
        for result, want in ((done(0, "Tue Dec 22 10:00:00 2026\n"), True), (done(0, "Tue Dec 22 10:00:01 2026\n"), False), (done(1), False)):
            with mock.patch.object(g, "_run", lambda cmd: result): self.assertEqual(g.still_same(5, "Tue Dec 22 10:00:00 2026"), want)
        for result in (done(2), done(1, "", "ps: cannot read"), done(137)):
            with mock.patch.object(g, "_run", lambda cmd: result), self.assertRaises(g.Stop): g.still_same(5, "x")

    def test_settings_are_read_once_and_only_an_absent_file_means_the_defaults(self):
        self.config.unlink(); cfg, s = g.load_settings(); self.assertEqual(s["keep"], [])
        self.config.write_text(json.dumps({"version": 1, "guard": {"keep": ["storybook"]}}))
        self.assertEqual([k.pattern for k in g.load_settings()[1]["keep"]], ["storybook"])
        self.config.write_text("[]")
        with self.assertRaises(g.Stop): g.load_settings()
        self.config.unlink(); self.config.symlink_to(self.base / "nowhere.json")       # a link to nothing is not "no settings"
        with self.assertRaises(g.Stop): g.load_settings()
        self.config.unlink()
        real = pathlib.Path.read_text
        def denied(path, *a, **k):
            if path == self.config: raise PermissionError(13, "Permission denied")
            return real(path, *a, **k)
        with mock.patch.object(pathlib.Path, "read_text", denied), self.assertRaises(g.Stop): g.load_settings()
        def hidden(path, *a, **k):
            if path == self.config: raise FileNotFoundError(2, "No such file")
            return real(path, *a, **k)
        def stat(path, *a, **k): raise PermissionError(13, "Permission denied")
        with mock.patch.object(pathlib.Path, "read_text", hidden), mock.patch.object(g.os, "stat", stat), self.assertRaises(g.Stop): g.load_settings()

    def test_the_report_names_what_would_be_signalled_and_how_long_sessions_have_been_open(self):
        self.go(apply=False); rc, out = self.go(apply=False, now=T0 + 3600)
        self.assertRegex(out, r"TERM\s+300\s+node\s+" + re.escape(f"{self.ws}/project/gone")); self.assertRegex(out, r"201\s+open\s+\d+ (min|h|d)")
        self.assertEqual((g.span(5), g.span(119), g.span(120), g.span(2879), g.span(2880)), ("5 min", "119 min", "2 h", "47 h", "2 d"))
        self.assertEqual(g.age_minutes("Tue Dec 22 10:00:00 2026", g.dt.datetime(2026, 12, 22, 11, 30).timestamp()), 90)

    def test_a_failed_signal_is_not_counted_as_asked(self):
        self.go()
        def gone(a): raise ProcessLookupError()
        out = []
        g.run(True, now=T0 + 1800, take=self.procs, same=lambda *a: True, signal_fn=gone, out=out.append)
        self.assertIsNone(json.loads((self.runner / "guard-state.json").read_text())["leftovers"][f"300:{self.procs()[-1]['start']}"]["asked"])

    def test_settings_that_cannot_be_used_stop_before_the_machine_is_read(self):
        bad = [{"workspaces": "x"}, {"workspaces": []}, {"workspaces": ["/"]}, {"workspaces": ["~"]}, {"workspaces": [str(self.base / "home")]}, {"workspaces": ["/Users"]},
               {"leftover_minutes": True}, {"leftover_minutes": 0}, {"leftover_minutes": "30"}, {"idle_minutes": -1}, {"keep": "x"}, {"keep": ["("]}, {"keep": [1]}]
        for b in bad:
            self.config.write_text(json.dumps({"version": 1, "guard": dict({"workspaces": [str(self.ws)]}, **b)})); self.takes.clear()
            with self.assertRaises(g.Stop, msg=b): self.go()
            self.assertEqual(self.takes, [], b)
        self.config.write_text("{not json")
        with self.assertRaises(g.Stop): self.go()
        self.assertEqual(self.takes, [])

    def test_a_broken_record_starts_counting_again(self):
        (self.runner / "guard-state.json").write_text("{"); self.go(now=T0 + 99999); self.assertEqual(self.sent, [])

    def test_a_second_run_at_the_same_time_stops_at_once(self):
        import fcntl
        with open(self.runner / "guard.lock", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            code = ("import sys;sys.path.insert(0,%r);import guard as g;out=[];"
                    "print(g.run(True,take=lambda:(_ for _ in ()).throw(SystemExit(9)),out=out.append),out)" % str(HERE.parent))
            r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(os.environ))
        self.assertIn("another guard run is going", r.stdout); self.assertEqual(r.returncode, 0, r.stderr)

    def test_main_reports_a_stop_and_refuses_unknown_arguments(self):
        self.config.write_text("{")
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(g.main(["--apply"]), 3); self.assertEqual(g.main(["--force"]), 2); self.assertEqual(g.main(["install", "status"]), 2)
        self.assertIn("nothing was signalled", err.getvalue())


class Reading(unittest.TestCase):
    def test_this_machines_own_process_list_reads_into_the_fields_the_rules_use(self):
        procs = g.snapshot(); me = [p for p in procs if p["pid"] == os.getpid()]
        self.assertEqual(len(me), 1); self.assertEqual(me[0]["uid"], os.getuid()); self.assertEqual(me[0]["cwd"], os.getcwd())
        self.assertRegex(me[0]["start"], r"^\w{3} \w{3} \d+ [\d:]{8} \d{4}$"); self.assertTrue(g.still_same(os.getpid(), me[0]["start"]))
        self.assertFalse(g.still_same(os.getpid(), "Thu Jan 1 00:00:00 1970")); self.assertGreaterEqual(me[0]["cpu"], 0)
        g.classify(procs, dict(CFG, roots=["/nonexistent/workspaces"]), os.getuid(), os.getpid())

    def test_ps_and_lsof_text(self):
        names = g.parse_names("  201 /Applications/My App/bin/claude\n  7 node\n")
        procs = g.parse_ps("  201   200   501 ??       Tue Dec 22 10:00:01 2026   1-02:03:04.50 /Applications/My App/bin/claude --resume  x\n"
                           "    7     1   501 ttys001  Mon Dec  7 09:08:07 2026        0:01.25 node a b\n", names)
        self.assertEqual((procs[0]["cpu"], procs[0]["comm"], procs[0]["cmd"], procs[0]["start"]), (93784.5, "/Applications/My App/bin/claude", "/Applications/My App/bin/claude --resume  x", "Tue Dec 22 10:00:01 2026"))
        self.assertEqual((procs[1]["tty"], procs[1]["start"], procs[1]["cpu"]), ("ttys001", "Mon Dec 7 09:08:07 2026", 1.25))
        self.assertEqual(g.program(procs[0]), "claude"); self.assertTrue(g.is_agent(procs[0])); self.assertFalse(g.is_agent(procs[1]))
        nobody = g.parse_ps("  561     1    -2 ??       Tue Dec 15 05:29:16 2026       0:07.11 /usr/sbin/distnoted agent\n", {})   # as the mini printed it
        self.assertEqual((nobody[0]["uid"], nobody[0]["pid"], nobody[0]["cmd"]), (-2, 561, "/usr/sbin/distnoted agent"))
        with self.assertRaises(g.Stop): g.parse_ps("garbage line\n", {})
        with self.assertRaises(g.Stop): g.parse_ps("", {})
        self.assertEqual(g.parse_cwd("p12\nfcwd\nn/a b/c\np13\nfcwd\nn/d\n"), {12: "/a b/c", 13: "/d"})
        self.assertEqual(g.worktree_of(f"{ROOT}/p/w/deep/er", [ROOT]), f"{ROOT}/p/w"); self.assertIsNone(g.worktree_of(f"{ROOT}/p", [ROOT])); self.assertIsNone(g.worktree_of("relative/p/w", [ROOT]))


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.base = pathlib.Path(tmp.name).resolve()
        (self.base / "runner").mkdir(); self.calls = []
        env = {"AGENTIC_FLOW_CONFIG": str(self.base / "config.json"), "ORCA_USER_DATA_PATH": str(self.base / "runner"), "HOME": str(self.base)}
        self.rc = 0; self.still = False
        def fake(cmd, **kw):
            self.calls.append(list(cmd))
            if "print" in cmd: return subprocess.CompletedProcess(cmd, 5 if self.still is None else 0 if self.still else 113, "", "")
            return subprocess.CompletedProcess(cmd, self.rc if "bootstrap" in cmd else 0, "", "nope")
        for patch in (mock.patch.dict(os.environ, env), mock.patch.object(g.subprocess, "run", fake), mock.patch.object(g.pathlib.Path, "home", lambda: self.base)):
            patch.start(); self.addCleanup(patch.stop)
        self.plist = self.base / "Library/LaunchAgents/com.morphe.agentic-flow.guard.plist"

    def test_mac_install_uninstall_and_status(self):
        out = []
        with mock.patch.object(g.af, "SYSTEM", "Darwin"), mock.patch.dict(os.environ, {"AGENTIC_FLOW_CONFIG": "rel/config.json"}):
            os.makedirs(self.base / "rel", exist_ok=True)
            with contextlib.chdir(self.base): g.install(out.append)
            d = plistlib.loads(self.plist.read_bytes())
            self.assertEqual(d["ProgramArguments"][1:], [str(HERE.parent / "guard.py"), "--apply", "--quiet"]); self.assertEqual(d["StartInterval"], 600)
            self.assertEqual(d["EnvironmentVariables"]["ORCA_USER_DATA_PATH"], str(self.base / "runner"))
            self.assertEqual(d["EnvironmentVariables"]["AGENTIC_FLOW_CONFIG"], str(self.base / "rel/config.json"))   # a relative setting is pinned down
            self.assertEqual([c[:2] for c in self.calls], [["launchctl", "bootout"], ["launchctl", "print"], ["launchctl", "bootstrap"]])
            self.assertTrue(self.calls[0][2].endswith("/com.morphe.agentic-flow.guard"))
            g.status(out.append); self.assertIn("installed: yes", "\n".join(out))
            g.uninstall(out.append); self.assertFalse(self.plist.exists()); self.assertEqual([c[1] for c in self.calls[-2:]], ["bootout", "print"])
            g.uninstall(out.append); self.assertIn("not installed", out[-1])
            self.rc = 5
            with self.assertRaises(g.Stop): g.install(out.append)
            self.assertFalse(self.plist.exists())

    def test_a_schedule_that_will_not_unload_is_not_reported_as_removed(self):
        with mock.patch.object(g.af, "SYSTEM", "Darwin"):
            g.install(lambda *_: None); self.still = True
            with self.assertRaises(g.Stop): g.uninstall(lambda *_: None)
            self.assertTrue(self.plist.exists())                       # left in place, so it can still be seen and removed
            before = self.plist.read_bytes()
            with self.assertRaises(g.Stop): g.install(lambda *_: None)
            self.assertEqual(self.plist.read_bytes(), before); self.assertNotIn("bootstrap", [c[1] for c in self.calls[3:]])
            self.plist.unlink(); out = []
            with self.assertRaises(g.Stop): g.uninstall(out.append)    # loaded with its file gone is still not "not installed"

    def test_launchd_not_answering_is_not_taken_for_gone(self):
        with mock.patch.object(g.af, "SYSTEM", "Darwin"):
            g.install(lambda *_: None); self.still = None              # launchctl print fails for another reason
            with self.assertRaises(g.Stop): g.uninstall(lambda *_: None)
            self.assertTrue(self.plist.exists())
        answers = {0: True, 113: False}
        for rc, want in answers.items():
            with mock.patch.object(g.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, rc, "", "")): self.assertEqual(g.loaded(), want)
        with mock.patch.object(g.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "Could not find service")): self.assertFalse(g.loaded())
        with mock.patch.object(g.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 5, "", "Input/output error")), self.assertRaises(g.Stop): g.loaded()

    def test_elsewhere_install_changes_nothing_and_prints_the_cron_line(self):
        out = []
        with mock.patch.object(g.af, "SYSTEM", "Linux"): g.install(out.append)
        self.assertFalse(self.plist.exists()); self.assertEqual(self.calls, []); self.assertIn("*/10 * * * *", out[-1]); self.assertIn("--apply --quiet", out[-1])
        self.assertIn(f"ORCA_USER_DATA_PATH={self.base / 'runner'} ", out[-1]); self.assertIn(f"AGENTIC_FLOW_CONFIG={self.base / 'config.json'} ", out[-1])   # the scheduled run reads what this one reads


class ThroughAfp(unittest.TestCase):
    AFP = HERE.parent.parent / "setup" / "afp.py"

    def afp(self, *args, runner=True):
        with tempfile.TemporaryDirectory() as tmp:
            base = pathlib.Path(tmp); (base / "runner").mkdir(); (base / "home/orca/workspaces").mkdir(parents=True)
            (base / "config.json").write_text(json.dumps({"version": 1, "guard": {"workspaces": [str(base / "home/orca/workspaces")]}}))
            env = dict(os.environ, AGENTIC_FLOW_CONFIG=str(base / "config.json"), ORCA_USER_DATA_PATH=str(base / ("runner" if runner else "absent")), HOME=str(base / "home"))
            return subprocess.run([sys.executable, str(self.AFP), *args], capture_output=True, text=True, env=env)

    def test_afp_guard_passes_its_arguments_on(self):
        r = self.afp("guard"); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("nothing was signalled", r.stdout)
        r = self.afp("guard", "--apply"); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("Stopped now: 0", r.stdout)   # a first argument with a dash used to be refused
        r = self.afp("guard", "status"); self.assertIn("installed: no", r.stdout)
        r = self.afp("guard", "--force"); self.assertEqual(r.returncode, 2)
        r = self.afp("guard", runner=False); self.assertEqual(r.returncode, 1); self.assertIn("works where the bots run", r.stdout + r.stderr)
        r = self.afp("guard", "uninstall", runner=False); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn("not installed", r.stdout)

    def test_only_the_guards_own_install_schedules_it_and_afp_uninstall_removes_it(self):
        import importlib.util, inspect
        sys.path.insert(0, str(HERE.parent))
        spec = importlib.util.spec_from_file_location("afp_for_guard_test", self.AFP); afp = importlib.util.module_from_spec(spec); spec.loader.exec_module(afp)
        for fn in (afp.cmd_install, afp.cmd_update, afp.cmd_project_setup):
            self.assertNotIn("guard", inspect.getsource(fn), fn.__name__)
        self.assertIn('"guard.py"), "uninstall"', inspect.getsource(afp.cmd_uninstall))
        with tempfile.TemporaryDirectory() as tmp:        # a schedule that will not go stops the uninstall before anything is deleted
            base = pathlib.Path(tmp); cfg = base / "config.json"; cfg.write_text("{}"); (base / ".local/bin").mkdir(parents=True); shim = base / ".local/bin/afp"; shim.write_text("x")
            calls = []
            def fake(cmd, **kw):
                calls.append([str(c) for c in cmd]); return subprocess.CompletedProcess(cmd, 3 if "guard.py" in " ".join(map(str, cmd)) else 0, "", "still scheduled")
            import argparse
            with mock.patch.dict(os.environ, {"AGENTIC_FLOW_CONFIG": str(cfg)}), mock.patch.object(afp.subprocess, "run", fake), mock.patch.object(afp.af, "HOME", base), contextlib.redirect_stdout(io.StringIO()) as said:
                self.assertEqual(afp.cmd_uninstall(argparse.Namespace(purge=True)), 1)
            self.assertTrue(cfg.exists()); self.assertTrue(shim.exists()); self.assertEqual(len(calls), 1); self.assertIn("nothing else was removed", said.getvalue())

    def test_afp_update_moves_between_channels_only_when_asked_and_only_when_clean(self):
        import importlib.util, argparse
        sys.path.insert(0, str(HERE.parent))
        spec = importlib.util.spec_from_file_location("afp_for_channel_test", self.AFP); afp = importlib.util.module_from_spec(spec); spec.loader.exec_module(afp)
        def go(channel, branch="main", dirty="", fail=None, upstream=None):
            calls = []
            def fake(cmd, **kw):
                cmd = [str(c) for c in cmd]; calls.append(cmd[3:] if cmd[:2] == ["git", "-C"] else cmd)
                moved = ["checkout", "-B"] in [c[:2] for c in calls] or any(c[0] == "branch" for c in calls)
                out = (upstream or f"origin/{channel if moved and channel else branch}") + "\n" if "@{u}" in cmd else branch + "\n" if "--abbrev-ref" in cmd else dirty if "--porcelain" in cmd else ""
                return subprocess.CompletedProcess(cmd, 1 if fail and fail in cmd else 0, out, "")
            said = io.StringIO()
            with mock.patch.object(afp.subprocess, "run", fake), mock.patch.object(afp, "cmd_install", lambda a: 0), mock.patch.object(afp, "workflow_models", lambda *a, **k: None), contextlib.redirect_stdout(said):
                rc = afp.cmd_update(argparse.Namespace(cmd="update", channel=channel))
            return rc, calls, said.getvalue()
        changed = lambda calls: [c for c in calls if c[0] in ("checkout", "branch", "pull")]
        rc, calls, said = go(None); self.assertEqual(rc, 0); self.assertEqual(changed(calls), [["pull", "--ff-only"]]); self.assertIn("follows main: every merge", said)
        rc, calls, said = go("stable"); self.assertEqual(rc, 0); self.assertIn("follows stable: releases only", said)
        self.assertEqual([c for c in calls if c[0] in ("fetch", "checkout", "pull")], [["fetch", "origin", "stable"], ["checkout", "-B", "stable", "--track", "origin/stable"], ["pull", "--ff-only"]])
        for case in (dict(dirty=" M README.md\n"), dict(fail="--porcelain"), dict(fail="fetch")):          # dirty, status failed, branch not on origin
            rc, calls, said = go("stable", **case); self.assertEqual(rc, 1, case); self.assertEqual(changed(calls), [], case)
        rc, calls, said = go("stable", branch="HEAD", fail="fetch"); self.assertEqual(rc, 1); self.assertEqual(changed(calls), [])   # at a tag: not moved to main on the way
        rc, calls, said = go(None, branch="HEAD"); self.assertIn(["checkout", "-B", "main", "--track", "origin/main"], calls)       # at a tag with no channel named: main, as before
        rc, calls, said = go("stable", branch="stable", upstream="origin/main")                                                      # a branch named stable that follows main
        self.assertIn(["branch", "--set-upstream-to=origin/stable", "stable"], calls)
        rc, calls, said = go("stable", branch="stable", upstream="origin/main", fail="merge-base")                                    # and holds commits the channel does not
        self.assertEqual(rc, 1); self.assertEqual(changed(calls), []); self.assertIn("holds commits that are not on origin/stable", said)
        rc, calls, said = go(None, branch="stable", upstream="origin/main"); self.assertIn("follows main: every merge", said); self.assertNotIn("releases only", said)
        rc, calls, said = go(None, branch="feature", upstream="origin/feature"); self.assertIn("neither releases nor main", said)

    def test_a_stable_branch_ahead_of_the_release_is_refused_in_a_real_repository(self):
        import importlib.util, argparse
        spec = importlib.util.spec_from_file_location("afp_for_real_channel_test", self.AFP); afp = importlib.util.module_from_spec(spec); spec.loader.exec_module(afp)
        with tempfile.TemporaryDirectory() as tmp:
            base = pathlib.Path(tmp); env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            def git(cwd, *args):
                r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main", *args], cwd=cwd, capture_output=True, text=True, env=env)
                self.assertEqual(r.returncode, 0, r.stderr); return r.stdout.strip()
            origin = base / "origin"; origin.mkdir(); git(origin, "init", "-q"); (origin / "f").write_text("1"); git(origin, "add", "-A"); git(origin, "commit", "-qm", "release")
            git(origin, "branch", "stable"); (origin / "f").write_text("2"); git(origin, "commit", "-qam", "unreleased")
            clone = base / "clone"; git(base, "clone", "-q", str(origin), str(clone)); git(clone, "checkout", "-q", "-b", "stable", "--track", "origin/main")   # named stable, holding main
            head = git(clone, "rev-parse", "HEAD")
            with mock.patch.object(afp, "REPO", clone), mock.patch.object(afp, "cmd_install", lambda a: 0), mock.patch.object(afp, "workflow_models", lambda *a, **k: None), \
                 mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}), contextlib.redirect_stdout(io.StringIO()) as said:
                rc = afp.cmd_update(argparse.Namespace(cmd="update", channel="stable"))
                self.assertEqual(rc, 1, said.getvalue()); self.assertNotIn("releases only", said.getvalue())
                self.assertEqual((git(clone, "rev-parse", "HEAD"), git(clone, "rev-parse", "--abbrev-ref", "@{u}")), (head, "origin/main"))   # left exactly as it was
                git(clone, "checkout", "-q", "main")
                rc = afp.cmd_update(argparse.Namespace(cmd="update", channel="stable"))                                                  # from main: moved to the released commit
                self.assertEqual(rc, 0, said.getvalue()); self.assertEqual(git(clone, "rev-parse", "HEAD"), git(origin, "rev-parse", "stable"))
                self.assertIn("follows stable: releases only", said.getvalue())


if __name__ == "__main__":
    unittest.main()
