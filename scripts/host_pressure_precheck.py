"""Opt-in scheduled pressure precheck; no lease, provider call, or worker launch."""
import dataclasses
import hashlib
import json
import math
import os
import pathlib
import re
import shutil
import stat
import sys
import tempfile
import time

MAX_SNAPSHOT_BYTES = 8192
LOCK_WAIT_SECONDS = 3


class Hold(Exception):
    pass


def enrolled(cfg, project):
    projects = cfg["projects"]
    entry = projects.get(project)
    if any(type(item.get("scheduled_host_precheck", False)) is not bool for item in projects.values()):
        raise Hold("invalid project enrollment")
    # The legacy tracker accepts case-insensitive prefixes; don't let that
    # resolve an enrolled project's tracker while bypassing its exact flag.
    for name, other in projects.items():
        if name == project or not project.lower().startswith(name.lower()):
            continue
        if (other.get("scheduled_host_precheck", False)
                or (entry is not None and entry.get("scheduled_host_precheck", False))):
            raise Hold("ambiguous project enrollment")
    if entry is None:
        return None
    flag = entry.get("scheduled_host_precheck", False)
    if flag is False:
        return None
    if flag is not True:
        raise Hold("invalid project enrollment")
    if any(name != project and name.lower() == project.lower() for name in projects):
        raise Hold("ambiguous project enrollment")
    return entry


def checkout(entry):
    repo = entry.get("repo")
    if not isinstance(repo, str) or not repo or not os.path.isabs(repo):
        raise Hold("missing canonical checkout")
    path = pathlib.Path(repo)
    if str(path.resolve(strict=True)) != repo or not path.is_dir():
        raise Hold("missing canonical checkout")
    return path


def finite(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def secure_file(fd):
    s = os.fstat(fd)
    if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or (
        s.st_mode & 0o077 or s.st_nlink != 1
    ):
        raise Hold("unsafe snapshot or lock")


def validate_sample(hc, raw):
    if type(raw) is not dict or set(raw) != {f.name for f in dataclasses.fields(hc.Sample)}:
        raise Hold("invalid snapshot")
    if not all(finite(v) for k, v in raw.items() if k != "io_tps") or (
        type(raw["cores"]) is not int or raw["cores"] <= 0 or raw["memory_gib"] <= 0
        or raw["available_gib"] > raw["memory_gib"]
        or (sys.platform == "darwin" and not finite(raw["io_tps"]))
        or (sys.platform.startswith("linux") and raw["io_tps"] is not None)
    ):
        raise Hold("invalid snapshot")
    return hc.Sample(**raw)


def read_snapshot(hc, path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        if path.is_symlink():
            raise Hold("unsafe snapshot or lock")
        return None
    with os.fdopen(fd, "rb") as f:
        secure_file(f.fileno())
        raw = f.read(MAX_SNAPSHOT_BYTES+1)
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise Hold("invalid snapshot")
    rec = json.loads(raw, object_pairs_hook=hc.unique_ledger_object)
    if type(rec) is not dict or set(rec) != {"version", "policy", "wall", "sample"} or (
        type(rec["version"]) is not int or rec["version"] != 1
        or not isinstance(rec["policy"], str) or not re.fullmatch("[0-9a-f]{64}", rec["policy"])
        or not finite(rec["wall"])
    ):
        raise Hold("invalid snapshot")
    return rec, validate_sample(hc, rec["sample"])


def fresh(rec, sample, ttl):
    age = time.monotonic() - sample.captured
    wall_age = time.time() - rec["wall"]
    return 0 <= age <= ttl and 0 <= wall_age <= ttl and abs(age - wall_age) <= 1


def evaluate(cfg, project, cache_root=None):
    """None means unenrolled; (bool, reason) is a pressure-only decision."""
    try:
        entry = enrolled(cfg, project)
        if entry is None:
            return None
        if not (sys.platform == "darwin" or sys.platform.startswith("linux")) or sys.version_info < (3, 12):
            raise Hold("unsupported pressure-check runtime")
        # Keep legacy Windows/Python3.9 paths operational when not enrolled.
        import fcntl
        import host_capacity as hc
        repo = checkout(entry)
        raw_policy = cfg.get("host_capacity", {})
        if type(raw_policy) is not dict:
            raise Hold("invalid capacity policy")
        settings = dict(raw_policy)
        if settings.pop("mode", "report") not in ("report", "enforce"):
            raise Hold("invalid capacity policy")
        policy = hc.Policy(**settings)
        fingerprint = hashlib.sha256(json.dumps(dataclasses.asdict(policy), sort_keys=True,
                                                separators=(",", ":")).encode()).hexdigest()
        ttl = min(5, policy.freshness_seconds)
        root = cache_root or pathlib.Path.home() / ".local/state/agentic-flow/host-precheck"
        root = pathlib.Path(root)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        s = root.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
            raise Hold("unsafe snapshot directory")
        fd = os.open(root / "sample.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            secure_file(fd)
            end = time.monotonic() + LOCK_WAIT_SECONDS
            waited = False
            while True:
                if waited and time.monotonic() >= end:
                    raise Hold("sampler busy")
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    if waited and time.monotonic() >= end:
                        raise Hold("sampler busy")
                    break
                except BlockingIOError:
                    waited = True
                    if time.monotonic() >= end:
                        raise Hold("sampler busy")
                    time.sleep(.05)
            path = root / "snapshot.json"
            cached = read_snapshot(hc, path)
            if cached is not None and cached[0]["policy"] == fingerprint and fresh(*cached, ttl):
                rec, sample = cached
            else:
                wall = time.time()
                sample = hc.collect(repo, policy)
                raw = dataclasses.asdict(sample)
                sample = validate_sample(hc, raw)
                rec = {"version": 1, "policy": fingerprint, "wall": wall, "sample": raw}
                if not fresh(rec, sample, ttl):
                    raise Hold("stale telemetry")
                # Replace only a previously validated regular snapshot or missing path.
                with tempfile.NamedTemporaryFile(mode="w", dir=root, prefix=".sample-", delete=False) as f:
                    tmp = pathlib.Path(f.name)
                    try:
                        json.dump(rec, f, allow_nan=False)
                        f.flush()
                        os.fsync(f.fileno())
                        os.replace(tmp, path)
                    finally:
                        tmp.unlink(missing_ok=True)
            # Cache stores host signals, not another project's disk headroom.
            # Validate the current checkout and measure its volume again.
            if checkout(entry) != repo:
                raise Hold("checkout changed")
            sample = dataclasses.replace(sample, disk_free_gib=shutil.disk_usage(repo)[2]/hc.GIB)
            sample = validate_sample(hc, dataclasses.asdict(sample))
            if not fresh(rec, sample, ttl):
                raise Hold("stale telemetry")
            capacity, _ = hc.Gate(root, policy).capacity(
                {"blocked": False, "healthy_since": None, "last_swap": None, "last_sample": None},
                sample, time.monotonic())
            if not fresh(rec, sample, ttl):
                raise Hold("stale telemetry")
            return (capacity >= hc.WEIGHTS["standard"],
                    "pressure clear" if capacity >= hc.WEIGHTS["standard"] else "insufficient instantaneous capacity")
        finally:
            os.close(fd)
    except Hold as exc:
        return False, str(exc)
    except Exception:
        # Do not print filesystem paths, config values or command error payloads.
        return False, "pressure evidence unavailable"
