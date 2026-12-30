#!/usr/bin/env python3
"""Opt-in, local cooperative host admission gate (macOS/Linux). Not a provider quota gate."""
from __future__ import annotations
import argparse
import afp_lib
import contextlib
import dataclasses
import fcntl
import json
import math
import os
import pathlib
import re
import random
import shutil
import signal
import stat
import threading
import subprocess
import sys
import tempfile
import time
import uuid


def unique_ledger_object(pairs):
    """Reject conflicting or repeated decoded keys at every JSON object depth."""
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate object key in capacity ledger")
    return result


class Unavailable(RuntimeError):
    """Safety evidence is incomplete; callers must queue or stop, not launch."""


@dataclasses.dataclass(frozen=True)
class Sample:
    captured: float
    cores: int
    memory_gib: float
    available_gib: float
    load: float
    swap_gib: float
    io_pressure: float
    disk_free_gib: float
    io_tps: float | None = None


@dataclasses.dataclass(frozen=True)
class Policy:
    max_units: int = 6
    reserve_fraction: float = .20
    recovery_seconds: float = 30
    freshness_seconds: float = 10
    disk_reserve_gib: float = 10
    mac_io_tps_limit: float | None = None
    project_caps: dict[str, int] = dataclasses.field(default_factory=dict)
    durable_lifecycle: bool = False

    def __post_init__(self):
        if type(self.durable_lifecycle) is not bool:
            raise Unavailable("durable_lifecycle must be boolean")
        if type(self.max_units) is not int or not 3 <= self.max_units <= 6:
            raise Unavailable("max_units must be an integer from 3 to 6")
        for value in (self.reserve_fraction, self.recovery_seconds, self.freshness_seconds,
                      self.disk_reserve_gib):
            if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
                raise Unavailable("policy must use finite numeric values")
        if not .10 <= self.reserve_fraction <= .50 or not 0 <= self.recovery_seconds <= 600 or not 1 <= self.freshness_seconds <= 60 or self.disk_reserve_gib < 1:
            raise Unavailable("policy outside supported range")
        if self.mac_io_tps_limit is not None and (
            isinstance(self.mac_io_tps_limit, bool) or not isinstance(self.mac_io_tps_limit, (float, int))
            or not math.isfinite(self.mac_io_tps_limit) or self.mac_io_tps_limit <= 0
        ):
            raise Unavailable("invalid mac_io_tps_limit")

        if type(self.project_caps) is not dict or len(self.project_caps) > 64:
            raise Unavailable("project_caps must be a map of at most 64 exact project IDs")
        for project, cap in self.project_caps.items():
            try:
                valid = (type(project) is str and 1 <= len(project.encode("utf-8")) <= MAX_PROJECT_BYTES
                         and type(cap) is int and 1 <= cap <= 6)
            except UnicodeError:
                valid = False
            if not valid:
                raise Unavailable("invalid project_caps entry")
        # Capture the validated policy at load, not a caller-owned mutable map.
        object.__setattr__(self, "project_caps", dict(self.project_caps))


WEIGHTS = {"light": 1, "standard": 2, "heavy": 3}
MAX_PROJECT_BYTES = 1024
MAX_LEASE_BYTES = 16384
GIB = 1024 ** 3


def output(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=5,
                          env=dict(os.environ, LC_ALL="C", LANG="C")).stdout


def collect(workspace, policy):
    """Capture current OS metrics. Darwin disk TPS is diagnostic unless operator calibrates it."""
    captured = time.monotonic()
    try:
        if sys.platform == "darwin":
            memory = int(output("sysctl", "-n", "hw.memsize").strip()) / GIB
            cores = int(output("sysctl", "-n", "hw.logicalcpu").strip())
            free = float(re.search(r"free percentage:\s*(\d+)%", output("memory_pressure", "-Q"))[1])
            swap = float(re.search(r"used = ([\d.]+)M", output("sysctl", "-n", "vm.swapusage"))[1]) / 1024
            rows = output("iostat", "-d", "-w", "1", "-c", "2").strip().splitlines()
            values = [float(word) for word in rows[-1].split()]
            if len(values) < 3 or len(values) % 3:
                raise ValueError("unrecognized iostat")
            tps = sum(values[1::3])
            io = .20 * tps / policy.mac_io_tps_limit if policy.mac_io_tps_limit else 0
            available = memory * free / 100
        elif sys.platform.startswith("linux"):
            info = dict((k, int(v.split()[0])) for k, v in
                        (line.split(":", 1) for line in pathlib.Path("/proc/meminfo").read_text().splitlines()))
            cores = len(os.sched_getaffinity(0))
            memory, available = info["MemTotal"] / 1024**2, info["MemAvailable"] / 1024**2
            swap = (info["SwapTotal"] - info["SwapFree"]) / 1024**2
            # Linux PSI "some" measures time tasks are blocked on I/O; no reliable PSI means no admission.
            pressure = pathlib.Path("/proc/pressure/io").read_text()
            io = float(re.search(r"^some avg10=([\d.]+)", pressure, re.M)[1]) / 100
            tps = None
        else:
            raise Unavailable("unsupported operating system")
        return Sample(captured, cores, memory, available, os.getloadavg()[0],
                      swap, io, shutil.disk_usage(workspace).free / GIB, tps)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, subprocess.SubprocessError) as exc:
        raise Unavailable("host telemetry unavailable: " + str(exc)) from exc


class Ticket:
    def __init__(self, gate, token, fd):
        self.gate, self.token, self.fd = gate, token, fd

    def close(self):
        # Closing, not LOCK_UN: a child inheriting this open description keeps the lease.
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


class Gate:
    """One per host/login, all callers share a durable FIFO and kernel locks.
    A lease persists while any process retaining its descriptor lives. No stale-PID timeout.
    """
    def __init__(self, root, policy):
        self.root, self.policy = pathlib.Path(root), policy

    def lease_names(self):
        """An enumeration fault is unknown evidence, never an empty directory."""
        try:
            return {name for name in os.listdir(self.root) if name.endswith(".lease")}
        except OSError as exc:
            raise Unavailable("cannot enumerate capacity leases; preserve for inspection") from exc

    @contextlib.contextmanager
    def locked(self):
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.root.is_symlink() or self.root.stat().st_uid != os.getuid() or self.root.stat().st_mode & 0o077:
            raise Unavailable("capacity directory must be private and owned by current user")
        with open(self.root / "gate.lock", "a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            path = self.root / "ledger.json"
            if path.exists():
                try:
                    state = json.loads(path.read_text(), object_pairs_hook=unique_ledger_object)
                    self.validate(state)
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    raise Unavailable("capacity ledger is unreadable; inspect before resetting") from exc
            elif path.is_symlink() or self.lease_names():
                raise Unavailable("capacity ledger missing while lease files exist")
            else:
                state = {"version": 2 if self.policy.durable_lifecycle else 1, "tickets": [], "blocked": False,
                         "healthy_since": None, "last_swap": None, "last_sample": None}
            yield state

    def validate(self, state):
        if state["version"] != (2 if self.policy.durable_lifecycle else 1) or not isinstance(state["tickets"], list) or type(state["blocked"]) is not bool:
            raise ValueError("invalid ledger")
        seen = set()
        for entry in state["tickets"]:
            token = entry["token"]
            if not isinstance(token, str) or not re.fullmatch("[0-9a-f]{32}", token) or token in seen or entry["kind"] not in WEIGHTS or entry["status"] not in (("queued", "leased", "finished") if self.policy.durable_lifecycle else ("queued", "leased")) or not isinstance(entry["project"], str) or not entry["project"] or len(entry["project"].encode("utf-8")) > MAX_PROJECT_BYTES or type(entry["inode"]) is not int or type(entry["device"]) is not int:
                raise ValueError("invalid lease entry")
            if self.policy.durable_lifecycle:
                if set(entry) != {"token","project","kind","status","device","inode","phase","child","exit"}:
                    raise ValueError("invalid durable lease fields")
                status,phase,child,exit_code = entry["status"],entry["phase"],entry["child"],entry["exit"]
                if status=="queued":
                    valid = phase=="queued" and child is None and exit_code is None
                elif status=="leased":
                    valid = (phase in ("admitted","intent") and child is None or
                             phase=="armed" and valid_child_identity(child)) and exit_code is None
                else:
                    valid = phase=="completed" and valid_child_identity(child) and type(exit_code) is int
                if not valid:
                    raise ValueError("inconsistent durable lease")
            seen.add(token)
        for key in ("healthy_since", "last_swap", "last_sample"):
            value = state[key]
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise ValueError("invalid ledger telemetry")
        previous, swap, healthy = state["last_sample"], state["last_swap"], state["healthy_since"]
        if (previous is None) != (swap is None) or any(v is not None and v < 0 for v in (previous, swap, healthy)):
            raise ValueError("inconsistent telemetry history")
        if healthy is not None and (not state["blocked"] or previous is None or
                                    healthy > previous or previous - healthy >= self.policy.recovery_seconds):
            raise ValueError("inconsistent recovery timestamps")


    def save(self, state):
        fd, name = tempfile.mkstemp(dir=self.root, prefix=".ledger-")
        try:
            with os.fdopen(fd, "w") as file:
                json.dump(state, file)
                file.flush()
                os.fsync(file.fileno())
            os.replace(name, self.root / "ledger.json")
            if self.policy.durable_lifecycle:
                # The grant cannot follow a rename which is only in directory cache.
                directory = os.open(self.root, os.O_RDONLY | getattr(os,"O_DIRECTORY",0))
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    @staticmethod
    def record(fd, entry):
        data = json.dumps(entry, sort_keys=True).encode()
        if len(data) > MAX_LEASE_BYTES:
            raise Unavailable("oversized lease record")
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        if os.write(fd, data) != len(data):
            raise Unavailable("incomplete lease record")
        os.fsync(fd)

    @staticmethod
    def verify(fd, entry):
        st = os.fstat(fd)
        if (st.st_dev, st.st_ino) != (entry["device"], entry["inode"]):
            raise Unavailable("lease file identity changed")
        expected = json.dumps(entry, sort_keys=True).encode()
        if not stat.S_ISREG(st.st_mode) or len(expected) > MAX_LEASE_BYTES or st.st_size != len(expected):
            raise Unavailable("lease record size or type disagrees with ledger")
        os.lseek(fd, 0, os.SEEK_SET)
        chunks = bytearray()
        # Read through EOF or one byte beyond the exact expected record, tolerating short reads.
        while len(chunks) <= len(expected):
            chunk = os.read(fd, len(expected) + 1 - len(chunks))
            if not chunk:
                break
            chunks.extend(chunk)
        if bytes(chunks) != expected or os.fstat(fd).st_size != len(expected):
            raise Unavailable("lease evidence disagrees with ledger")

    def reclaim(self, state):
        """Retire only verified registered files, holding exclusive locks through unlink."""
        registered = {entry["token"] + ".lease" for entry in state["tickets"]}

        def check_orphans():
            if self.lease_names() - registered:
                raise Unavailable("unregistered capacity lease; preserve for inspection")

        check_orphans()
        live, retired = [], []
        try:
            for entry in state["tickets"]:
                path = self.root / (entry["token"] + ".lease")
                try:
                    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW)
                except OSError as exc:
                    raise Unavailable("cannot verify lease ownership") from exc
                retained = False
                try:
                    self.verify(fd, entry)
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        live.append(entry)
                    else:
                        if self.policy.durable_lifecycle and entry["status"] == "leased":
                            raise Unavailable("unresolved durable lease; preserve for owner inspection")
                        retired.append((path, fd, entry))
                        retained = True
                finally:
                    if not retained:
                        os.close(fd)
            check_orphans()
            if not retired:
                return
            # Retain independent evidence and locked descriptors until the reduced ledger is durable.
            # If interrupted after saving but before unlink, next admission preserves the orphan.
            state["tickets"] = live
            self.save(state)
            for path, fd, entry in retired:
                self.verify(fd, entry)
                try:
                    current = path.lstat()
                except OSError as exc:
                    raise Unavailable("retired lease path unavailable") from exc
                if (current.st_dev, current.st_ino) != (entry["device"], entry["inode"]):
                    raise Unavailable("retired lease path identity changed")
                path.unlink()
        finally:
            for _, fd, _ in retired:
                os.close(fd)

    @contextlib.contextmanager
    def ticket(self, project, kind):
        if kind not in WEIGHTS or not isinstance(project, str) or not project or len(project.encode("utf-8")) > MAX_PROJECT_BYTES:
            raise Unavailable("invalid project or workload class")
        token = uuid.uuid4().hex
        with self.locked() as state:
            self.reclaim(state)
            path = self.root / (token + ".lease")
            fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                identity = os.fstat(fd)
                entry = {"token": token, "project": project, "kind": kind, "status": "queued",
                         "device": identity.st_dev, "inode": identity.st_ino}
                if self.policy.durable_lifecycle:
                    entry.update(phase="queued",child=None,exit=None)
                self.record(fd, entry)
                state["tickets"].append(entry)
                self.save(state)
            except BaseException:
                os.close(fd)
                raise
        ticket = Ticket(self, token, fd)
        try:
            yield ticket
        finally:
            ticket.close()

    def ready_to_sample(self, ticket):
        """Only the FIFO head samples the host. Other waiters poll the cheap ledger."""
        if ticket.fd is None:
            raise Unavailable("ticket already released")
        with self.locked() as state:
            self.reclaim(state)
            queued = [item for item in state["tickets"] if item["status"] == "queued"]
            return bool(queued and queued[0]["token"] == ticket.token)

    def attempt(self, ticket, sample, now=None):
        if ticket.fd is None:
            raise Unavailable("ticket already released")
        with self.locked() as state:
            self.reclaim(state)
            clock = time.monotonic if now is None else lambda: now
            decision_time = clock()
            entry = next((item for item in state["tickets"] if item["token"] == ticket.token), None)
            if not entry:
                raise Unavailable("ticket lost")
            capacity, reason = self.capacity(state, sample, decision_time)
            already_leased = entry["status"] == "leased"
            active = [item for item in state["tickets"] if item["status"] == "leased"]
            used = sum(WEIGHTS[item["kind"]] for item in active)
            queued = [item for item in state["tickets"] if item["status"] == "queued"]
            if entry["status"] == "leased":
                admitted, reason = True, "existing lease retained"
            elif queued[0] != entry:
                admitted, reason = False, "FIFO queue"
            elif entry["kind"] == "heavy" and any(item["kind"] == "heavy" for item in active):
                admitted, reason = False, "heavy job already active"
            elif used + WEIGHTS[entry["kind"]] <= capacity:
                project_cap = self.policy.project_caps.get(entry["project"])
                if project_cap is not None and sum(item["project"] == entry["project"] for item in active) >= project_cap:
                    admitted, reason = False, "project concurrency cap"
                else:
                    entry["status"] = "leased"
                    if self.policy.durable_lifecycle:entry["phase"]="admitted"
                    self.record(ticket.fd, entry)
                    admitted, reason = True, "admitted"
            else:
                admitted = False
            self.save(state)
            # Persistence can itself consume the freshness window. A newly acquired
            # lease has not launched yet; return it to FIFO and block rather than
            # hand the caller stale admission. Never revoke a running lease.
            if admitted and not already_leased and not 0 <= clock() - sample.captured <= self.policy.freshness_seconds:
                entry["status"] = "queued"
                if self.policy.durable_lifecycle:entry["phase"]="queued"
                self.record(ticket.fd, entry)
                capacity, reason = self.capacity(state, None, clock())
                self.save(state)
                admitted = False
            return {"admitted": admitted, "reason": reason, "capacity": capacity,
                    "used_before": used, "queued": len(queued), "weight": WEIGHTS[entry["kind"]]}

    def _durable_entry(self, state, ticket, phase):
        if not self.policy.durable_lifecycle or ticket.fd is None:
            raise Unavailable("durable ticket unavailable")
        entry = next((e for e in state["tickets"] if e["token"]==ticket.token),None)
        if not entry or entry["status"]!="leased" or entry["phase"]!=phase:
            raise Unavailable("durable launch phase changed")
        self.verify(ticket.fd,entry)
        return entry

    def begin_launch(self,ticket):
        with self.locked() as state:
            self.reclaim(state)
            entry=self._durable_entry(state,ticket,"admitted")
            entry["phase"]="intent"
            self.record(ticket.fd,entry)
            self.save(state)

    def arm_launch(self,ticket,identity):
        if not valid_child_identity(identity):
            raise Unavailable("unverified child identity")
        with self.locked() as state:
            self.reclaim(state)
            entry=self._durable_entry(state,ticket,"intent")
            entry.update(phase="armed",child=identity)
            self.record(ticket.fd,entry)
            self.save(state)
            if state["last_sample"] is None or not 0<=time.monotonic()-state["last_sample"]<=self.policy.freshness_seconds:
                raise Unavailable("telemetry expired before grant")

    def finish_launch(self,ticket,identity,exit_code):
        with self.locked() as state:
            # A different orphan should not prevent recording our witnessed completion.
            entry=self._durable_entry(state,ticket,"armed")
            if entry["child"]!=identity or type(exit_code) is not int:
                raise Unavailable("child completion identity changed")
            entry.update(status="finished",phase="completed",exit=exit_code)
            self.record(ticket.fd,entry)
            self.save(state)

    def capacity(self, state, sample, now):
        p = self.policy
        if sample is None or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0 for v in (
            sample.captured, sample.cores, sample.memory_gib, sample.available_gib, sample.load,
            sample.swap_gib, sample.io_pressure, sample.disk_free_gib
        )) or sample.cores <= 0 or sample.memory_gib <= 0 or sample.available_gib > sample.memory_gib or not 0 <= now - sample.captured <= p.freshness_seconds:
            state["blocked"], state["healthy_since"] = True, None
            return 0, "missing or stale telemetry"
        reserve = sample.memory_gib * p.reserve_fraction
        previous = state["last_sample"]
        # Reboot/reordered observations cannot prove a swap trend or a healthy interval.
        growth = state["last_swap"] is not None and previous is not None and 0 < sample.captured - previous <= 60 and sample.swap_gib - state["last_swap"] >= .25
        if previous is not None and sample.captured < previous:
            state["blocked"], state["healthy_since"] = True, None
        if previous is None or sample.captured - previous > p.freshness_seconds:
            state["healthy_since"] = None
        state["last_swap"], state["last_sample"] = sample.swap_gib, sample.captured
        load_ratio = sample.load / sample.cores
        if sample.available_gib <= reserve or load_ratio >= 1 or growth or sample.io_pressure >= .20 or sample.disk_free_gib <= p.disk_reserve_gib:
            state["blocked"], state["healthy_since"] = True, None
            return 0, "host pressure"
        if state["blocked"]:
            if state["healthy_since"] is None or sample.captured < state["healthy_since"]:
                state["healthy_since"] = sample.captured
            if sample.captured - state["healthy_since"] < p.recovery_seconds:
                return 0, "recovery hysteresis"
            state["blocked"], state["healthy_since"] = False, None
        # Conservative workload units, derived from CPU count and headroom, not token quota.
        units = min(p.max_units, max(1, sample.cores // 2),
                    int((sample.available_gib - reserve) / 2),
                    max(1, int(sample.cores * (1 - load_ratio))))
        if sample.io_pressure >= .10:
            units //= 2
        return units, "weighted capacity"


def load_policy():
    """Read the host's configured settings strictly; never drop invalid settings to defaults."""
    path = afp_lib.config_path()
    try:
        config = json.loads(path.read_text(), object_pairs_hook=unique_ledger_object)
    except FileNotFoundError as exc:
        if path.is_symlink():
            raise Unavailable("capacity configuration is a broken link") from exc
        config = {}
    except (OSError, ValueError) as exc:
        raise Unavailable("cannot read capacity configuration") from exc
    if not isinstance(config, dict) or not isinstance(config.get("host_capacity", {}), dict):
        raise Unavailable("invalid host_capacity configuration")
    settings = dict(config.get("host_capacity", {}))
    mode = settings.pop("mode", "report")
    if mode not in ("report", "enforce"):
        raise Unavailable("invalid host_capacity mode")
    try:
        return mode, Policy(**settings)
    except TypeError as exc:
        raise Unavailable("unknown host_capacity setting") from exc


def completion_status(record):
    # Reporting failure must not change a completed job into a retryable deferral.
    try:
        print(json.dumps(record), file=sys.stderr)
    except OSError:
        pass


def run_workload(command, fd):
    """75 is reserved for pre-launch deferral; a launched command is never retryable on that code."""
    previous = None
    # Handle wrapper-only SIGINT without throwing into CPython's waitpid bookkeeping.
    # A caught signal handler resets to its default on exec; preserve an inherited ignore.
    if threading.current_thread() is threading.main_thread():
        original = signal.getsignal(signal.SIGINT)
        if original != signal.SIG_IGN:
            signal.signal(signal.SIGINT, lambda _signum, _frame: None)
            previous = original
    try:
        try:
            child = subprocess.Popen(command, pass_fds=(fd,))
        except OSError as exc:
            completion_status({"stage": "launch_failed", "reason": str(exc)})
            return 126
        code = child.wait()
    finally:
        if previous is not None:
            signal.signal(signal.SIGINT, previous)
    completion_status({"stage": "completed", "child_returncode": code})
    return 74 if code == 75 else 128 - code if code < 0 else code



def valid_child_identity(identity):
    return (isinstance(identity,dict) and set(identity)=={"pid","pgid","birth"} and
            type(identity["pid"]) is int and identity["pid"]>1 and
            type(identity["pgid"]) is int and identity["pgid"]==identity["pid"] and
            isinstance(identity["birth"],str) and 1<=len(identity["birth"])<=128 and
            all(32<=ord(c)<=126 for c in identity["birth"]))


def process_identity(pid):
    # The trampoline is still our living child, blocked on its private gate pipe.
    result=subprocess.run(["/bin/ps","-p",str(pid),"-o","pid=","-o","pgid=","-o","lstart="],
                          env={**os.environ,"LC_ALL":"C"},capture_output=True,text=True,timeout=2,check=False)
    parts=result.stdout.strip().split(None,2)
    if result.returncode!=0 or len(parts)!=3:
        raise Unavailable("child birth identity unavailable")
    try:
        identity={"pid":int(parts[0]),"pgid":int(parts[1]),"birth":parts[2]}
    except ValueError as exc:
        raise Unavailable("child birth identity invalid") from exc
    if identity["pid"]!=pid or not valid_child_identity(identity):
        raise Unavailable("child is not its isolated process group")
    return identity


def group_empty(pgid):
    try:
        os.killpg(pgid,0)
    except ProcessLookupError:
        return True
    except OSError:
        return False
    return False


# A blocked child cannot execute provider code until the parent has durably armed it.
_DURABLE_CHILD = """import os,signal,sys
fd=int(sys.argv[1])
grant=os.read(fd,1)
os.close(fd)
if grant!=b'G':
    raise SystemExit(126)
signal.signal(signal.SIGPIPE,signal.SIG_DFL)
try:
    os.execvpe(sys.argv[2],sys.argv[2:],os.environ)
except OSError:
    raise SystemExit(126)
"""


def run_durable_workload(command,ticket):
    if any(os.isatty(fd) for fd in (0,1,2)):
        raise Unavailable("durable native lease requires non-interactive stdio")
    pending=[]
    signals=(signal.SIGINT,signal.SIGTERM,signal.SIGHUP,signal.SIGQUIT)
    # An inherited SIG_IGN would let the kernel reap the child before we
    # obtain its actual exit status. Never infer success from ECHILD.
    old_sigchld=signal.signal(signal.SIGCHLD,signal.SIG_DFL)
    old={sig:signal.signal(sig,lambda received,_frame:pending.append(received)) for sig in signals}
    read_fd=write_fd=None
    child=None
    granted=False
    try:
        ticket.gate.begin_launch(ticket)
        if pending:
            raise Unavailable("cancelled before native child creation")
        read_fd,write_fd=os.pipe()
        child=subprocess.Popen([sys.executable,"-I","-B","-c",_DURABLE_CHILD,str(read_fd),*command],
                               pass_fds=(ticket.fd,read_fd),start_new_session=True)
        os.close(read_fd);read_fd=None
        identity=process_identity(child.pid)
        ticket.gate.arm_launch(ticket,identity)
        if pending or child.poll() is not None:
            raise Unavailable("cancelled or child ended before grant")
        # The grant is the launch boundary. Defer a concurrently arriving signal
        # until after the durable checks, and never grant an already pending one.
        previous=signal.pthread_sigmask(signal.SIG_BLOCK,signals)
        try:
            if pending or set(signals)&signal.sigpending():
                raise Unavailable("cancelled before native grant")
            if os.write(write_fd,b"G")!=1:
                raise Unavailable("incomplete native grant")
            granted=True
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK,previous)
        os.close(write_fd);write_fd=None
        while True:
            try:
                waited,status=os.waitpid(child.pid,os.WNOHANG)
            except InterruptedError:
                continue
            except ChildProcessError as exc:
                raise Unavailable("actual child wait status unavailable") from exc
            if waited==child.pid:
                if not (os.WIFEXITED(status) or os.WIFSIGNALED(status)):
                    raise Unavailable("child wait status is not terminal")
                code=os.waitstatus_to_exitcode(status)
                child.returncode=code
                break
            if waited!=0:
                raise Unavailable("unexpected child wait identity")
            if pending:
                received=pending[0]
                try:
                    if process_identity(child.pid)==identity:
                        os.killpg(identity["pgid"],received)
                        pending.pop(0)
                except (Unavailable,OSError,subprocess.SubprocessError):
                    # Keep cancellation pending until the owned group can be verified.
                    pass
            time.sleep(.1)
        if code==126 or not group_empty(identity["pgid"]):
            raise Unavailable("provider exit or process-group settlement unknown")
        ticket.gate.finish_launch(ticket,identity,code)
        completion_status({"stage":"completed","child_returncode":code})
        return 74 if code==75 else 128-code if code<0 else code
    except (subprocess.SubprocessError,OSError) as exc:
        raise Unavailable("native launch outcome unknown") from exc
    finally:
        for fd in (read_fd,write_fd):
            if fd is not None:
                os.close(fd)
        if child is not None and not granted and child.poll() is None:
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        for sig,handler in old.items():
            signal.signal(sig,handler)
        signal.signal(signal.SIGCHLD,old_sigchld)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["report", "enforce"], help="override the configured mode explicitly")
    parser.add_argument("--project", default="manual")
    parser.add_argument("--kind", choices=WEIGHTS, default="standard")
    parser.add_argument("--wait", type=float, default=0, help="seconds to wait before returning 75 (queued)")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    launch_attempted = False
    try:
        mode, policy = load_policy()
        mode = args.mode or mode
        if mode == "report":
            metrics = collect(pathlib.Path.cwd(), policy)
            capacity, reason = Gate(pathlib.Path.cwd(), policy).capacity(
                {"blocked": False, "healthy_since": None, "last_swap": None, "last_sample": None}, metrics, time.monotonic())
            print(json.dumps({"mode": "report", "sample": dataclasses.asdict(metrics),
                              "instantaneous_capacity": capacity, "reason": reason,
                              "includes_live_leases_or_history": False,
                              "darwin_io_calibrated": policy.mac_io_tps_limit is not None,
                              "launch": False}))
            return 0
        if not command or not math.isfinite(args.wait) or args.wait < 0:
            parser.error("enforce requires an explicit command and nonnegative finite wait")
        if policy.durable_lifecycle and any(os.isatty(fd) for fd in (0,1,2)):
            raise Unavailable("durable native lease requires non-interactive stdio")
        gate = Gate(pathlib.Path.home() / ".local/state/agentic-flow/host-capacity", policy)
        deadline = time.monotonic() + args.wait
        with gate.ticket(args.project, args.kind) as ticket:
            while True:
                if gate.ready_to_sample(ticket):
                    try:
                        metrics = collect(pathlib.Path.cwd(), policy)
                    except Unavailable:
                        metrics = None
                    outcome = gate.attempt(ticket, metrics)
                else:
                    outcome = {"admitted": False, "reason": "FIFO queue"}
                print(json.dumps(outcome), file=sys.stderr, flush=True)
                if outcome["admitted"]:
                    # Pass the open lease to the actual foreground workload. A daemon that
                    # closes all FDs is outside this cooperative contract.
                    launch_attempted = True
                    return run_durable_workload(command,ticket) if policy.durable_lifecycle else run_workload(command, ticket.fd)
                if time.monotonic() >= deadline:
                    return 75
                time.sleep(min(random.uniform(2, 3), max(0, deadline - time.monotonic())))
    except (Unavailable, OSError) as exc:
        completion_status({"stage": "launch_outcome_unknown" if launch_attempted else "deferred", "reason": str(exc)})
        return 126 if launch_attempted else 75


if __name__ == "__main__":
    sys.exit(main())
