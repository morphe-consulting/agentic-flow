# Convert a project that is already set up to pointer prompts

**For a person:** on the machine that runs the bots, `git pull` in the process repository. Then, in
the project's bot chat, say:

> Read `CONVERT.md` in the process repository at `<where it is cloned>` and carry it out.

**For the agent:** your automations and your soul used to hold copies of the process. From now on they
hold pointers and you read the process from the repository on every run. Do this once.

1. Read `automations/README.md`. All paths here are relative to the process repository, which is the
   folder this file is in. Run the scripts from inside it; they write its real path for you.
2. Build your new soul: run
   `scripts/assemble-soul.py <your bot name> --project "<Project name>" --bindings-page <link>`
   and give the operator the two copy commands with the real path filled in. Wait for "soul applied",
   then read your `SOUL.md` again.
3. For each of your automations that is one of the eleven in the README: replace its stored prompt
   with the output of `scripts/pointer-prompt.py <name>`, unchanged. Keep its id, trigger and
   whether it is on. Set its model to the one the README gives (an old automation often has none,
   and then runs on the bot's default, the most expensive model). If a scheduled automation has a
   precheck with its own list of times, make it match the schedule. Rename it "<Project>: <name>" if it is named otherwise.
4. Anything you had added to a prompt for this project does not go back into the prompt:
   - project values (the error monitor's organisation, list routing, a field mapping, people) go on
     the Bindings page, under the heading they belong to;
   - a heartbeat or webhook address is deleted from the prompt and looked up from its tool at run
     time. If it was ever printed anywhere, rotate it and say so;
   - a rule the owner gave you for this project goes on the Bindings page under "Project rules".
   List everything you moved.
5. The process now speaks of the owner and the operator, not of one named person, and reads every time
   in the project's time zone. Check your Bindings page names the owner, the operator and the time
   zone (and the owner channel, where the owner is not the operator). If any is missing, ask the
   operator, one tap question per missing item with your recommendation first, and record the
   answers there.
5b. Fast tests: add `.agentic/fast-test` to the client repository (first line: its fast test command,
   scoped to what changed) through a normal pull request, and on the runner machine run
   `scripts/install-stop-hook.py --apply` once (decision 119).
6. Schedules and the hours gate: the triggers in `automations/README.md` (build runner `15 */2 * * *`,
   backstop `45 1-23/2 * * *`, daily sweep `5 8 * * *`), and on every automation the README marks as
   gated, the precheck `scripts/precheck-hours.sh "<Project>" --space <workspace id> <space id>`, with
   any precheck it already had placed after ` -- `.
7. Read every automation back and confirm each prompt equals its pointer exactly. Leave automations
   that are not among the eleven alone, and list them.
8. Report as a table: automation, id, prompt is the pointer (yes/no), model, trigger, on or off. Under
   it: what you moved to the bindings, anything rotated, and anything you could not do.
