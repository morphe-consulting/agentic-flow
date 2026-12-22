# Compatibility recovery — 2026-09-11

The broad rollout review reached three REQUEST_CHANGES verdicts. The repeated
review loop was halted and the remaining compatibility work was re-groomed here.

Root cause: treating file preservation as equivalent to preservation of effective
configuration across different BMAD generations. The earlier fixes addressed TOML
editing, developer overrides, required QA overrides, and nested loop identity;
the remaining defect was YAML-only installations gaining a TOML baseline that
did not carry their original artifact paths.

Corrective scope: migrate existing YAML configuration values into the supported
TOML team-override layer before introducing central TOML; preserve explicit TOML
overrides, legacy YAML, and existing story data. Repair the 13 affected existing
installations using the rollout's original-file inventory. No tracker data moves,
external writes, or unattended runs are part of this correction.

Acceptance: the actual shared resolver must retain a fixture's nondefault planning
and implementation paths; a second initialization must make no changes; the existing
two existing projects' custom paths must resolve correctly after repair. Configuration
and QA regression tests remain required. The original review history is retained;
this corrective compatibility scope receives a separate review before completion.

Outcome: independent Codex/Astra corrective QA APPROVE. Exact corrective-diff evidence and the reviewer result are retained under reviews/. Twelve Python and six Node tests pass; all 126 project roots passed configuration checks and a repeated rollout made zero changes. Native hook trust remains an explicit first-use step.
