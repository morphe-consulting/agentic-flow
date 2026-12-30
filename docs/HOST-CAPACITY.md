# Cooperative adaptive host capacity

Provider headroom (the pacer and account quotas) and machine headroom are independent.
A provider decision to start work is not a machine admission decision. This module is
local host infrastructure, not an Orca scheduling API. The release provides an
opt-in command and precheck; installation alone does not activate them. The explicit launcher is a separate
cooperating foreground path, not an automatic worker or scheduler hook.

## Owner settings (default report-only)

In the existing Agentic Flow settings object, an optional section:

```json
{
  "host_capacity": {
    "mode": "report",
    "max_units": 6,
    "reserve_fraction": 0.20,
    "recovery_seconds": 30,
    "freshness_seconds": 10,
    "disk_reserve_gib": 10,
    "mac_io_tps_limit": null,
    "project_caps": {},
    "durable_lifecycle": false
  }
}
```

Report is the default when no setting is present; invalid settings stop rather than
silently allowing starts. No automatic conversion, deployment, or installation is
performed by capacity diagnostics. The settings may be shared by both providers on the **same
host/login**; cloud workers have their own capacity and separate provider-budget
decisions. Do not share the ledger over a network filesystem.

## Adaptive budget

Six units is a hard upper safety ceiling (settings permit 3–6), not a constant launch allowance. A
light job costs one unit; regular development two; heavyweight build/test three.
At most one heavyweight job at a time may hold a lease. The scheduler takes the
minimum of the ceiling, half the detected logical CPUs, load-adjusted CPU
headroom, and estimated remaining memory headroom at 2 GiB per unit, after keeping
20% memory available for the OS and other work. An I/O pressure signal can halve
the result. The initial weights are conservative workload estimates, not measured
per-job forecasts; validate against observed job RSS, CPU and I/O before modifying
the profile. No ML or automatically trained weights in this increment.

Load of at least one per logical core, available memory at or below the reserve,
rapid swap growth (0.25 GiB between sample observations within 60 seconds),
critical I/O pressure or insufficient disk space closes admission. A blocked gate
must observe healthy headroom for 30 seconds of captured observations (no farther apart than the freshness interval; processing delay never counts) before admitting new work; unknown or
stale telemetry closes it too. Freshness is checked after cleanup and again after persisting a new admission; if the new lease went stale before return, it is returned to FIFO without launching. Existing jobs are never terminated to make space.
An OS memory-pressure/capacity change after admission may make the machine busy:
admission is preventive, not a per-process operating-system resource guarantee.

macOS: system-wide memory pressure/free percentage, load average, swap, disk
free space and disk transactions/sec are reported. Disk TPS alone does not prove
saturation. If an operator establishes a sustained overload baseline and sets
`mac_io_tps_limit`, the gate reduces capacity at half that threshold and closes
admission at the threshold. Without calibration, TPS is diagnostic only, explicitly
marked uncalibrated. Linux: /proc/meminfo, load, process affinity CPU count, swap,
disk free space and ten-second Linux I/O PSI (`some`) are used. The current
implementation is intended for native host sessions, not resource-limited
containers; cgroup budgets and Windows are not supported. Do not use it as a
distributed/cloud admission gate.

## Launch integration contract

```sh
afp host-capacity
afp host-capacity --mode report
# Run this from the actual project's directory; the command must already be authorized.
afp host-capacity --mode enforce --project example --kind standard --wait 45 -- existing-approved-foreground-command
```

The release installs or updates the command through the normal Agentic Flow
checkout; it does not silently opt projects into enforcement. Use the installed POSIX `afp` shim, or
an explicit absolute Python 3.12+ and absolute `setup/afp.py` path from the
project directory. The npm launcher deliberately refuses this command because
it changes directories and takes launcher flags out of child argv. The
process clone root is also refused for enforce: older npm launchers always
change into it and could otherwise silently damage child arguments. Do not
use an older global npm launcher for this job.

Report is explicit default even with a saved enforce setting: one sample,
no launch or lease. Only `--mode report` (or omission) is accepted; any supplied
command or additional options is an error, not false success.
Enforce accepts exactly separate-value options `--mode enforce`, optional
`--project NAME` (default manual), `--kind light|standard|heavy` (standard),
`--wait SECONDS` (0); no duplicates, abbreviations or `--key=value`. Wait is
finite decimal seconds, nonnegative, and 0 makes a single admission attempt.
Only literal `--` followed by a nonempty executable begins the original child
argv, passed unchanged, with no shell expansion by the launcher. The dedicated
raw dispatch replaces itself with the governor via exec, retaining original
working directory, foreground PID, signal behavior and exit status.

Enforce requires native macOS/Linux and Python **3.12 or later**. Some macOS
system Python 3.9 interpreters have process-relative monotonic clocks, unsafe
for shared lease telemetry. If the installed shim pins such an interpreter,
the command refuses before launching; explicitly use a supported Python.
Direct
`scripts/host_capacity.py --mode enforce` bypasses this CLI interpreter guard
and is not a supported production launch route, particularly below 3.12.
Help and input failures never initialize a gate; invalid input/unsupported
runtime returns 2, missing or failed governor exec returns 126. Report remains
available on native macOS/Linux supported interpreters.

The explicit enforce wrapper obtains a weighted lease immediately before launching
the provided foreground command, inherits the lease descriptor into the child,
and waits for its normal completion. SIGINT delivered only to the wrapper does not kill or interrupt the admitted child or release its lease; the wrapper waits for the child's actual exit, then restores its previous signal handler. A foreground-group SIGINT still reaches the child in the usual way. Exit 75 means admission was deferred or its
evidence was unavailable; the caller may retry with backoff. A launch failure returns 126 and reports stage launch_failed. A child returning 75 is remapped to 74, with the original child result in the JSON stage completed record; a signal termination maps to 128 plus the signal number. Only the pre-launch deferral 75 may be retried as a queue action, not a completed workload or launch failure. Completion-log failures never map to deferral; an uncertain post-launch gate failure returns 126. The wrapper doesn't call a provider or submit tasks on its own.

Project identifiers must be nonempty and at most 1,024 UTF-8 bytes. Python callers may use `Gate.ticket(project, kind)`, `Gate.attempt(ticket, sample)`
and hold the context open for the entire actual worker lifetime. For a spawned
foreground worker use `pass_fds=(ticket.fd,)`; don't close the parent lease until
the workload exits. The kernel lock survives the wrapper ending if the actual
worker still retains that inherited descriptor. If a workload daemonizes or
deliberately closes inherited file descriptors, the launcher must itself retain
the lease until it verifies the real workload has ended; otherwise it is not a
supported launch integration. No age-based or PID-based reclamation. Crash recovery prunes only kernel-unlocked entries with independently matching lease evidence (file device/inode and workload/phase record). Unknown/unregistered files, mismatched identity, incomplete directory enumeration, oversized or noncanonical lease contents (including trailing data), duplicate decoded JSON keys anywhere in the ledger, and missing or malformed ledger/lease evidence all fail closed, preserving files for operator inspection. A crash after ledger save and before stale-file unlink intentionally leaves an orphan and blocks new admission; stop cooperating launchers, verify no process holds the lease, and move the preserved orphan aside only after inspection. Never blindly reset the ledger.

All cooperating launches share the same per-login directory and atomic lock.
Only the FIFO head samples host metrics, so queued workers do not multiply sysctl/memory_pressure/iostat load. Others poll the cheap ledger with jittered 2–3 second backoff. Strict FIFO preserves waiting job order (including heavier jobs); head-of-line
blocking is an intentional conservative trade-off. A timed-out invocation
releases its ticket, so its next retry enters at the back of the queue.
After pressure closes the gate it may need 30 seconds of fresh healthy readings;
a wait of at least 45 seconds is useful for an attended recovery attempt.
No automatic retries are introduced by the CLI; stop invoking it to roll back.
Existing admitted workloads finish normally; do not reset a shared ledger.
The gate cannot account for arbitrary Orca manual launches, bots using old
instructions, nonintegrated remote tasks, or detached descendants with no
retained descriptor. It sees their aggregate OS pressure, not their reservations.
Orca needs explicit pre-launch and lifecycle integration across local and remote
clients before this can be called a global governor. Existing provider quotas,
independent QA, and the old heavy-test lock remain unchanged.

## Pilot

First gather diagnostics in report mode; review machine telemetry and workload
classification. After separate owner approval, wire one compatible launch path
with the explicit foreground ownership contract, verify queues/child exits and
unchanged provider gates, then expand to other cooperating paths. Do not claim
Orca-wide enforcement until its manual and automated dispatch paths share the
same lifecycle gate and the actual execution host has been tested. No current job is killed
or paused by the admission module.

### Scheduled precheck (separate opt-in; instantaneous only)

For a registered local project already running the supported
`scripts/precheck-hours.sh` / `precheck_hours.py`, an owner can explicitly
set `projects["<exact existing name>"].scheduled_host_precheck` to JSON
`true` after verifying the existing `repo` is its canonical absolute local
checkout and the actual scheduled-runtime Python is 3.12+ on macOS/Linux.
Missing or false retains the previous checks on valid settings. The global
launcher `host_capacity.mode` remains report unless separately changed;
the explicit per-project opt-in is independent of that mode. Aliases or
ambiguous enrolled names hold rather than bypass the check. Missing, invalid or
unreadable install settings (including any malformed enrollment flag) hold all callers because otherwise enrollment
could be silently lost; no hotfix overrides that hold.

This check occurs **before** business hours, the overnight switch, quota
pacer, tracker hotfix access and any chained precheck. On pressure, a
missing/invalid/stale observation or busy sampler it returns exit 1 (skip);
it never takes a lease or launches a worker. Only an instantaneous budget
of at least two standard units continues to the unchanged downstream
checks. A private per-login snapshot in
`~/.local/state/agentic-flow/host-precheck/` uses a bounded 3-second kernel
lock wait. The same policy's raw host data may be shared for up to five
seconds or the configured freshness interval, whichever is shorter. A
corrupt or unsafe existing snapshot is preserved and holds for inspection;
well-formed expired, clock-reset or policy-changed samples are refreshed.
The registered checkout's disk volume is remeasured for each evaluation;
it may not be Orca's separate worker volume. Slow collection or persistence
that expires a sample cannot permit a start. Invalid policy holds.

The precheck **does not reserve capacity**, include active leases, prove
continuous recovery, or measure swap growth over time. A sparse scheduled
sample cannot prove the governor's recovery interval and would permanently
hold schedules hours apart if we reused that history here. Several scheduled
checks can pass against one sample and later start together. The explicit
cooperative foreground launcher is the independent lifecycle admission
mechanism. Only existing automations actually invoking this precheck are
covered; native Run now bypass, manual chats, restore, catch-up without a
precheck, worker handoff and ungated comment/error/pipeline/release jobs are
not covered. Actual native scheduler integration is not implied by this release. No automation
registration or configuration is changed automatically. Re-discovery currently replaces a
project's registry record, potentially dropping `repo` and its opt-in:
reconcile enrollment after discovery before relying on it. Do not enable a project's flag merely because the code is installed.
Rollback of an enrolled pilot is the
exact owner's flag removal, not an active process kill or lease reset.


## Enroll an existing project without replacing its bot

On each actual execution host, use the installed commands after its normal update:

```sh
afp project reconcile --yes    # read-only audit; no conversion
afp project reconcile          # attended Convert/Defer/Exclude per verified repository
afp project list                # exact saved project names
afp host-capacity --mode report # machine telemetry only
```

Review the repository path and preserve any existing tracker/bot identity. For
an example registered project named `Example`, explicitly opt compatible paths
in only after confirming the actual launch command and host. Inspect and preserve
your existing cap map first; setting the whole map replaces it.

```sh
afp config get host_capacity.project_caps
afp config set host_capacity.project_caps '{"Example":1}'
# Only for an existing registered project whose real scheduled automation already
# calls precheck-hours, using the verified canonical repository and Python 3.12+:
afp config set projects.Example.scheduled_host_precheck true
# From the actual project directory, wrap an already-approved foreground command:
afp host-capacity --mode enforce --project Example --kind standard --wait 45 -- existing-approved-foreground-command
```

Use the same exact registration name on every participating launch. The governor
does not infer a native bot ID from a name; a different alias, missing project
flag, direct native chat, native Run now, saved-session restore, or unwrapped
automation must be reported as **unmanaged**, not counted as a governed launch.
The `host_capacity.mode` setting defaults to report; explicit `--mode enforce`
is the foreground admission choice, and the scheduled flag controls the separate
instantaneous precheck. Provider quota/hours/pacer and independent review remain
separate requirements. A project registration is not runtime proof.

## Cooperating project concurrency cap

The policy accepts a bounded map (at most 64 exact project identifiers) of
integer caps 1–6, e.g. `{ "Example": 1 }`. Start at one concurrent admitted
item per enrolled project; an empty map preserves earlier behavior. At the same
atomic host ledger admission point, weighted capacity, fresh pressure, and the
one-heavy-job rule remain mandatory, and the project must have room under its
cap. A blocked FIFO head can delay later requests. Lowering a cap does not revoke
existing active work. The report and scheduled precheck do not reserve a slot.
Legacy clients, aliases and native direct work remain outside this guarantee.

## Optional durable non-interactive lease lifecycle

The original v1 cooperative lease assumes the foreground child retains its
inherited descriptor. A child closing descriptors and surviving a wrapper-only
SIGKILL demonstrated that v1 can release admission while that child still runs.
Do not use v1 for daemonizing or untracked descendants. The optional
`host_capacity.durable_lifecycle=true` adds the reviewed v2 ledger for compatible
non-interactive commands only (macOS/Linux, Python 3.12+). TTY use holds before
admission. It is not a native Orca provider adapter or process sandbox. The same
weighted host/project ledger and lock are used; v1 clients reject v2 and v2
rejects existing v1 ledgers. No automatic migration or cleanup is provided.

Before opting into v2, stop new cooperating launches, verify already-running
work and all old lease records are drained, preserve the original config and
ledger evidence, and get the owner's approval for a separate cutover. Do not
reset an old ledger or move live records just to enable v2. On an approved
fresh/drained installation, use `afp config set host_capacity.durable_lifecycle
true` only once the v2 provisioning plan is verified.

V2 persists intent, starts a blocked trampoline in an isolated process group,
records the child PID/PGID/birth and durable grant evidence before exec, and
records observed terminal exit plus empty group before releasing. Failure,
unverified identity, unexpected surviving group or unlocked unresolved lease
holds new admissions and preserves evidence. The owner can inspect exact
recorded identities; missing PID for a launch intent is not proof no child
started. Do not automatically reclaim or kill anything. A process can leave
its group; only compatible foreground work is in scope.
