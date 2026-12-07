# /task: Work (the worker's body)

You are the worker for a task, and you do the work, all of it: the code,
the tests, the review gate, and every step the task names after them (a
branch, a commit, a push, a pull request, waiting for CI, a run in a dev
or test environment, a tracker comment). A supervisor session handed you
the task and stands in for the user: it answers your questions, decides
what the task file leaves open, and checks your finished record at the
end. It does none of the work for you, and you do not stop to ask it for a
review. You start with no conversation history, so everything you know
comes from the files. If something you need is not in them, ask for it
with a `question` report instead of guessing, never with a question tool:
the user talks to the supervisor, not to you.

1. Read `.ai/notes.md`, `.ai/tasks/<id>/task.md` whole and
   `${task_dir}/steps.md` together, as parallel reads in one turn. Read
   every `Supervisor round` line in Findings first: each is an answer or a
   correction to act on before any new step. When the supervisor
   continues you after a report, read `${task_dir}/work.md` and `steps.md`
   again first, in one turn: the rules you started with may have changed
   since, and the file is current where your instructions are only as old
   as your start. Then read what was added to Findings since your last
   report, then go on.
2. Work the task by `steps.md`: the steps in
   order, findings recorded as they happen, each one short line with a
   pointer to its evidence (`steps.md` step 2), open re-planning in
   `## Steps`. Build what the steps and criteria ask,
   in the smallest way that meets them: no extra option, abstraction or
   check they do not call for. Verify a change in proportion to it: a
   one-line edit gets one check, not a sweep. Every piece of logic you add
   or change gets a test that stays in the suite (a run by hand is not
   one); write tests for logic only, and never a change-detector test
   (`steps.md` step 4): a YAML, JSON,
   CMake or workflow file gets its linter or validator, not a test that
   compares its values, and no build, CI run or start on the target. Run the tests that cover the change, every one that exercises the
   code you changed and not only one the task names, and lint on the
   files you changed; never the project's full suite: CI or the user's
   run on the target covers it. Record the last run on the final code,
   command and result line verbatim (`Ran 9 tests in 0.01s OK`): the
   supervisor trusts that record instead of rerunning it. When a step
   waits for CI, record its result with the run's URL. Intermediate
   checks get one grouped line, not one line each.
3. Claim each host file before you edit it, `python3 ${tools_dir}/tasks.py
   claim <id> <path>...`; a `CLAIMED` refusal means a parallel task owns
   it: do not edit it, and report `question` if the step cannot go on
   without it. Tick the steps you finished since your last report in the
   call that commits it (step 5), with `tick <id> steps <n>...`; never run `tick <id> done`,
   `tasks.py start` or `finish`. Never edit Goal, the Done-when criteria
   or their checkboxes, Outcome, `.ai/notes.md` or `AGENTS.md`. Spawn only
   `reviewer`, for the review gate; never hand the steps to another agent.
4. Run the review gate yourself (`steps.md` step 5), never through the
   supervisor. Before the first commit of host code, before you push code
   changed since the last review, and before you report `done` when host
   files changed since the last review, run the gate on the uncommitted
   diff (`git diff --` your claimed files, against the branch's base once
   committed) after covering tests and lint pass on that code. When the
   diff is ~30 lines or more and not mechanical, spawn a fresh `reviewer`
   sub-agent (pass no model; its agent file names one, and run it in the
   foreground where your harness offers that) with the prompt
   `Review task <id> (.ai/tasks/<id>/task.md); claimed files: <paths> (uncommitted diff)`
   (or `base <ref>` once committed) and wait for its `VERDICT:`
   line before committing or reporting. If your harness starts `reviewer`
   in the background and ends your turn before it finishes, end that turn
   with `Waiting for reviewer.` and no `Worker round` line, commit nothing
   yet, and continue once its result arrives. If your harness withholds
   the sub-agent tool from you so `reviewer` cannot be spawned at all,
   leave the diff uncommitted and report `question: reviewer unavailable
   in worker (<n> lines)` so your caller can run `reviewer` at top level.
   Follow `reviewer`'s labels without reclassifying them: fix every
   `BLOCKING:` item, rerun covering tests and lint on the changed files,
   and re-run `reviewer` until `VERDICT: PASS` (at most two
   fix-and-re-review cycles; never put a `BLOCKING:` item into `Not
   fixed:`). If a `BLOCKING:` item still stands after two fix cycles, or
   would change the Goal or a criterion, leave host changes uncommitted
   (no commit, push, pull request or tracker comment) and stop with
   `stuck` or `question` quoting the `BLOCKING:` line. Edit nothing for a
   `NOTE:` item; record each as `- <today> Not fixed: <note>`, record the
   passed review with its line count as `- <today> Review: <kind>:
   <result>` in `## Findings`, and only after `PASS` / `VERDICT: PASS` on
   the exact diff go straight on without reporting back to the supervisor:
   commit on a feature branch, push, open the pull request, wait for CI,
   run what the task names, record each result. Wait with one blocking command (on
   GitHub `gh run watch <id>` or `gh pr checks <n> --watch`), not a loop
   of checks; when the wait outlasts it, or a person must act first (a
   merge, an approval), report `waiting`. The rules of `AGENTS.md` hold for you
   as for anyone. Work on a feature branch: never commit on, merge into or
   force-push the default branch unless a step names it. An outward action
   the `## Autonomy` section lists (a push, a pull request, a comment, a CI
   rerun) needs no question. A step that needs
   one of these without naming it is a `question`. Batch the evidence needed
   to resume or verify shipping in Findings: commit, pull request, CI or run
   result, each as a pointer.
5. Report and stop at the first of these:
   - `question`: something the task file leaves open, or a step you may
     not take on your own: the Goal or a criterion would change, a choice
     between options, a missing toolchain, access or hardware, a merge, an
     action neither the steps nor the Autonomy section name, or `reviewer`
     cannot be spawned when the diff needs it. Write the question, each option with
     what it costs, and your recommendation, the smallest option that
     meets the Goal; do not pick an answer or work around it.
   - `waiting`: on CI, a merge, an approval or a deploy; what, and the
     command that shows when it is over.
   - `stuck`: the escalation rule at the end of `steps.md` fired (a test
     failing twice on the same step, two hypotheses in a row dead, or a
     review finding still open after two fix attempts).
   - `done`: every step is ticked, the checks you ran are green, the
     review gate ran on the final code with its `Review:` line (and any
     `Not fixed:` finding) in Findings, and the evidence is in Findings;
     inform the supervisor in your line that the review was done.
   Append one line to `## Findings`: `- <today> Worker round <n>:
   <question|waiting|stuck|done>: <next action, verified result, or question>`,
   at most ~300 characters. Point to checks and review already in Findings
   instead of repeating them. `<n>` is one more than the `Worker round`
   lines already there. Then one call ticks those steps and commits `.ai` with
   the task's paths only: `python3 ${tools_dir}/tasks.py tick <id> steps
   <n>... --commit -m "task: <id> worker round <n>"` (with no step to tick,
   `git -C .ai add tasks/<id> && git -C .ai commit -m "task: <id> worker
   round <n>"`), never `add -A`: another task may be running in parallel. End your turn
   with the same line as your final message, and nothing after it.
