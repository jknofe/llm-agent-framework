# /task: Steps

The working steps of a task, read by the worker from `work.md` and by a
session that works a task itself instead of handing it to a worker. Both roles work the steps the same way.

1. Work the steps in order. Explore the real code, logs, and docs with
   read/search tools as needed; do not load the whole tree. Tick a step
   when it is done (`tasks.py tick <id> steps <n>...`, several numbers
   in one call); a session working the task itself may leave the ticks to
   its closing call (`finish ... --tick-steps`). Code ships through
   the review gate (step 5): before its first commit, before a push of
   code changed since the last review, and before finishing on unreviewed
   host changes, review the uncommitted diff.
2. Record findings as they happen, not at the end: append each to
   `## Findings`, dated, telegraphic, one line of at most ~200
   characters: the claim and one pointer to its evidence (file and line,
   a command and its result line, a URL), never the evidence itself.
   Group checks of the same kind in one line (`checks: yamllint,
   xmllint, bash -n OK`). Evidence too long for that (a list of
   commands, a log, a summary of a document read) goes into
   `.ai/tasks/<id>/evidence.md`, and the finding points at it; often it
   is not worth keeping at all. Do not restate a rule, or what you did
   not do (`no merge, no push`): the rules hold without it.
   `tasks.py` flags a Findings line over 300 characters, except a
   `Supervisor round` line: a correction stays as long as it must to be
   exact. A finding the file does not hold is lost at the next session. Commit `.ai` after each finding that changes the
   direction of the task.
3. Re-plan openly. When a result invalidates the plan (a hypothesis is
   ruled out, a new lead appears, a scenario cannot run), edit `##
   Steps`: mark the dead step `- [x] ~~H1~~ ruled out: <evidence>`, add
   the new steps, and say so in Findings. Do not drift away from the
   written plan without changing it. If the new direction changes the
   Goal or a Done-when criterion, stop and ask the user: they approved
   the old ones (a worker asks with a `question` report). When the task
   cannot continue without something outside your reach (hardware,
   access, another team), put the detail in Findings and run `python3 ${tools_dir}/tasks.py finish <id> blocked
   <reason in one line> --commit`: it sets `status: blocked` and the `blocked:`
   line `/task list` shows, keeps the pointer and commits `.ai` with the
   task's paths. `tasks.py start`
   clears the block when the task resumes.
4. Whenever the task changes code, whatever its type: run the tests
   that cover the change, every one that exercises the changed code and
   not only one a criterion names, and lint on the changed files; that
   is also all a review round needs. The project's full suite is not the
   task's: CI on a push or the user's run on the target covers it. While
   a task runs in parallel, those tests also see its unfinished edits: a failure in a
   file that task claimed is not yours to fix; record it in Findings and
   rerun once that task finishes.
   What gets a test: tests are for logic, code that computes, branches or
   transforms, and every piece of logic the task adds or changes gets one
   that stays in the suite; running it once by hand is not a test. Declarative files only state what they are:
   configuration, manifests, build files, CI workflows, package metadata,
   data (YAML, JSON, TOML, XML, CMake, Dockerfiles, workflow files and
   the like). Their check is the linter or validator that reads the changed file
   (`actionlint`, `yamllint`, a schema validator, `hadolint`, `terraform
   validate`). A build, a CI run, a plan or a start on the target is CI's
   or the user's, never the task's unless the user asks for it.
   Before you keep any test, ask: could this assertion fail for a reason
   other than someone editing, on purpose, the file it reads? If not, it
   is a change-detector test: do not write it. A test that loads a
   declarative file and compares its values to literals is one. A
   test's expected value comes from the requirement, never from the file
   or the code under test. Code inside a declarative file (a workflow's
   `run:` step, a CMake function with logic) and code that generates or
   rewrites one is logic and gets tested like other code. A rule across
   files that no linter expresses is a policy check, not a change
   detector, and is kept: it asserts a rule, not a value (every database
   module passes its storage size; the cleanup workflow removes every
   deployment the deploy script registers).
5. Review gate on code changes. Run it after covering tests and lint pass
   on the code to ship:
   - What to check: that the task's diff (`git diff --` its claimed files,
     against the branch's base once committed; a file another running task
     claimed is that task's, not scope creep) meets every Done-when
     criterion, changes nothing outside the task, honors the test rules of
     step 4, and, when it touches build, test or CI wiring, honors every
     build, test or CI gotcha in `.ai/notes.md`.
   - How: size and kind decide, not the number of steps. Check inline when
     the diff is under ~30 lines, or when it is mechanical: a rename, a
     move, a reformat, or a regenerated file, with no logic changed.
     Otherwise spawn a fresh `reviewer` sub-agent, passing no model (its
     agent file names one), with the one-line prompt
     `Review task <id> (.ai/tasks/<id>/task.md); claimed files: <paths> (uncommitted diff)`
     (or `base <ref>` once committed), and wait for its `VERDICT:` line:
     nothing is reviewed until it arrives, and there is no fallback to
     another agent and no self-review of a diff that needs a fresh
     context. A review reads and runs nothing: no test, lint, build or run
     of the code; a check missing from Findings or contradicted by the
     diff is a `BLOCKING:` finding.
   - Findings and shipping gate: `reviewer` labels items `BLOCKING:` or
     `NOTE:` and ends with `VERDICT: PASS` or `VERDICT: FIX` (do not
     reclassify its items yourself). Fix every `BLOCKING:` item, rerun
     covering tests and lint on the changed files, and re-run `reviewer`
     until it ends with `VERDICT: PASS`; never file a `BLOCKING:` item
     under `Not fixed:`. Never edit code for a `NOTE:` item: record each
     unfixed as `- <today> Not fixed: <note>` in Findings. Append
     `- <today> Review: <kind>: <result>` to Findings, naming the diff
     line count (`inline (<n> lines): PASS ...`, `inline (mechanical:
     <why>, <n> lines): PASS`, or `reviewer sub-agent (<n> lines):
     VERDICT: PASS ...` with any `BLOCKING:` items fixed). No host commit,
     push, pull request or tracker comment may run without `PASS` /
     `VERDICT: PASS` on the exact diff being shipped.

Decide what the task file lets you decide. A choice that can be undone
and stays inside the `## Autonomy` section and the Notes is yours: take
the smallest option, record it in Findings as `- <today> Decision:
<what>, because <why>`, and go on; report it as made, never ask the user
to confirm it. An outward action the Autonomy section
lists needs no question. Do no extra work and offer none: a defect you
find outside the task is one line, `- <today> Out of scope: <what>,
<pointer>`, never a question or a proposal. What can be checked by
looking (a link, a page, a run's status), check yourself rather than ask.
A question goes to the user once (a worker's goes in its report); a later
turn does not ask it again until it is answered.

Escalate instead of improvising: on missing context, do bounded
discovery then ask the user; if a test fails twice on the same step, or
two hypotheses in a row die without a new lead, stop and rethink the
approach rather than make a third blind attempt.
