# The automations every project runs

Eleven per project. Each one stores a **pointer prompt**, not a copy: a few lines telling the agent to
read the rules and then its file here, on every run. Print a pointer with
`scripts/pointer-prompt.py <name>`. A change to a file here reaches every project on its next run after
a `git pull` on the machine that runs the agents. Nothing is pushed into the agents.

| Name | File | Woken by | Model | Hours gate |
| --- | --- | --- | --- | --- |
| phase-intake | phase-intake.prompt.template.txt | Webhook from the tracker's Intake rules | mid-tier | yes, hotfix passes |
| phase-development | phase-development.prompt.template.txt | Webhook from the tracker's Development rules | mid-tier | yes, hotfix passes |
| phase-delivery | phase-delivery.prompt.template.txt | Webhook from the tracker's Delivery rules | mid-tier | yes, hotfix passes |
| comment-handler | comment-handler.prompt.template.txt | Webhook: a comment on any card | small | no |
| error-monitor-intake | sentry-clickup.template.txt | Webhook from the error monitor's alert | small | no |
| pipeline-failures | pipeline-failures.prompt.template.txt | The code host: a failed build, check or deploy | mid-tier | no |
| build-runner | build-runner.prompt.template.txt | Every 2 hours at 15 past (`15 */2 * * *`) | mid-tier | yes, hotfix passes |
| backstop | backstop.prompt.template.txt | Every 2 hours at 45 past, odd hours (`45 1-23/2 * * *`) | mid-tier | yes, hotfix passes |
| release-clock | release-clock.prompt.template.txt | The freeze, the ship time, and noon on the ship day | mid-tier | no |
| dependency-updates | dependency-updates.template.txt | Weekly, the day after the ship day | mid-tier | yes |
| daily-sweep | daily-sweep.prompt.template.txt | Once each morning at 8:05 (`5 8 * * *`) | mid-tier | yes |

Times are in the project's time zone from its bindings, and each automation is created in that zone.

**Business hours (from 2026-12-19, decision 115).** Every automation marked "yes" above has the
precheck `scripts/precheck-hours.sh "<Project>" --space <workspace id> <space id>` (on Windows:
`python scripts/precheck_hours.py ...`), so it runs only on
weekdays from 8:00 to before 18:00 in the project's time zone. A skipped run costs no model usage. In
business hours the gated scheduled jobs land at 8:15, 10:15, 12:15, 2:15 and 4:15 (build runner) and
9:45, 11:45, 1:45, 3:45 and 5:45 (backstop). Outside them a run still goes ahead when:

- the overnight switch is on for the project: `scripts/overnight.py on [--project "<Project>"] [--until <time>]`
  (with no `--until` it ends at 8:00 on the next weekday; `off` and `status` do what they say);
- the project's tracker space has a card tagged hotfix that an agent can move (triage, backlog, ready to
  start, in progress, in code review). One waiting in staging or for delivery does not hold the gate open.

An automation that already has a precheck keeps it, after the gate:
`scripts/precheck-hours.sh "<Project>" --space <ws> <space> -- scripts/precheck-clickup-changed.sh <state> <ws> <space>`.
To put the gate on a machine's existing automations, run `scripts/apply-hours.py` (dry run first,
then `--apply`; `--restore` undoes it). Inside those hours the gate also asks the pacer, `scripts/pace.py`: at pause (the usage pool down to its
reserve) it skips everything but hotfixes. `scripts/pace.py` with no argument prints the pace and why.
The hours, the time zone and the limits are this machine's install answers (`afp config show`); the
project's space can also come from them (`afp project add`), in which case `--space` may be left out.
A webhook missed while the gate was closed is picked up by the first backstop of the morning. The
hours themselves can be changed on the machine in `~/.orca/business-hours.json`, overall or per project.

Nothing about a project is written into a prompt or a file here. Lists, people, branches, the error
monitor's organisation and the comment signature are read from the project's bindings. A credential
(a webhook address, a heartbeat address) is never stored in a prompt: it lives in the tool that uses it
and is looked up at run time.

`local-models-watch.prompt.txt` is not a project automation.
