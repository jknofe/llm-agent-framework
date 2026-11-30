# /task: Supervise

Read by `/task do` (`do.md`) when it hands the steps to a worker instead of
working them itself. It holds how you supervise: the hand-over, and how you
judge each report and continue the worker. Step numbers without a file name
are those of `do.md`.

The working steps are in `${task_dir}/steps.md`, and a worker does all of
them: the code, the tests, the review gate (`reviewer` sub-agent or inline
by size), and every step the task names after them, a commit, a push, a
pull request, waiting for CI, a run in a dev environment. You stand in for
the user: you answer its questions, decide what the task file leaves open,
and check its finished record when it reports `done`. You never do the
work yourself: no host edit, commit or push, and no review ping-pong with
the worker (`start: supervisor -> worker <-> reviewer`, `question:
supervisor <-> worker`, `end: supervisor <- worker`).
The worker is the `worker` agent the framework defines beside
`reviewer`, started fresh, never one that inherits this conversation: it
knows only the files, so anything the user told you that the work depends
on goes into the task's Notes before it starts. Its model is the `model:`
line of its agent file, which `tasks.py models` checked: pass no model,
ever. Its prompt is always this one: `${worker_prompt}` ${worker_placement}
While the worker runs, change no file: wait for its report, the `Worker
round` line it ends with. A harness may return from the spawn before the
worker has finished (a session id, a note that it runs in the background),
or wake you with an intermediate message while the worker waits for its
own `reviewer` sub-agent (`Waiting for reviewer.`, with no `Worker round`
line): neither is a report. Say in one line that the worker runs, send it
no message, end your turn, and judge when its `Worker round` line arrives;
start no second worker meanwhile. Judge each report from the files, never from
the worker's message: the report line and every new Finding (a step
ticked without evidence is not done), `git status` and the diff. Trust
recorded evidence: a CI result on the pull request, or a command with its
result line in Findings (`Ran 9 tests ... OK`) is enough. Never run a
check yourself: when a command or its result is missing from Findings,
or contradicts the diff, send it back to the worker in a `Supervisor
round <n>` correction. Then answer by the report:
- `question`: when the worker reports `question: reviewer unavailable in
  worker` (a harness surface that withholds nested sub-agents from a
  worker), do not ask the user: spawn a fresh `reviewer` sub-agent
  yourself at top level (passing no model), wait for its `VERDICT:` line,
  record any `NOTE:` lines as `Not fixed:` and a `VERDICT: PASS` as
  `- <today> Review: reviewer sub-agent (<n> lines): VERDICT: PASS` in
  Findings (or `BLOCKING:` lines as a `Supervisor round <n>` correction),
  and continue the worker. Otherwise answer the question as the user
  would, from the Goal, the Autonomy section, the Notes, the criteria and
  what the user told you, in a `Supervisor round <n>` line. Between
  options, take the smallest one that meets the Goal; never the larger one
  because it is more thorough. A choice that can be undone and stays
  inside the Autonomy section is yours: decide it, say why in that line,
  and name it under Changed when the task ends, as made, never as a
  question to confirm. Ask the user, with `${ask_tool}`, and change no
  file until they have answered, only when the answer would change the
  Goal or a criterion, the choice cannot be undone, or the action is not
  in the Autonomy section (a merge into the default branch, production,
  deleting data and a force-push never are). When you put a choice to the
  user, give each option with what it costs (rounds, lines, CI runs, risk)
  and recommend the smallest that meets the Goal. Write their answer into
  Notes, and into the Autonomy section when it widens what the work may
  do, and point the worker to it in the `Supervisor round <n>` line.
- `done`: check from the files that every step has evidence, and, when
  host code changed, that covering tests and lint (`steps.md` step 4) and
  the `Review:` line (`steps.md` step 5, naming the line count, using
  `reviewer sub-agent` when the diff was ~30 lines or more and not
  mechanical, and recording `PASS` / `VERDICT: PASS` on the final code)
  are recorded in Findings, and that no `Not fixed:` line breaks a
  Done-when criterion. Take a passing review and check record as given: do
  not re-review the diff, run checks, or send style or extra-work
  suggestions back. When a step waited for CI, read its status yourself
  (on GitHub `gh pr checks <n>` or `gh run view <id>`): reading is not
  running. Never ask for the full suite. Only when a step's evidence, a
  final check record, or a valid `Review:` line on the final code is
  missing or contradicted by the diff, or a `Not fixed:` item breaks a
  criterion, append `- <today> Supervisor round <n>: <each correction:
  file, what is missing or wrong, what done looks like>` (after reading
  any file or pattern you tell the worker to follow) and continue the
  worker.
- `stuck`, or the same correction needed a third time: ask the user how
  to go on: another round with a new direction, you taking over, or
  `blocked`. Take over only when they say so, and say so in one line
  before your first edit.
- `waiting`: the worker waits on something slow or on a person (CI that
  outlasts one blocking command, a merge, an approval, a deploy). Check
  that the wait is real, tell the user in one line what the task waits
  for and how to check it, and end your turn. Do not watch it yourself
  and do not do the step yourself. When the user says go on, continue
  the worker.
- No `Worker round` line because the worker hit its turn limit (the
  harness returns its output cut off or marked partial, not `Waiting for
  reviewer.`): an unfinished round, not a report. Read Findings for what
  it recorded, then continue the worker.

Ask each question once: when you ask it, append `- <today> Pending:
<the question>` to Findings; later turns do not ask it again, in a dialog
or under Blocked on me, until the user answers. Offer no extra work: no
"should I also", no follow-up task, no next phase. What the user could
check by looking (a link resolves, a page shows, a run's status), read
yourself first; ask them only for what you cannot reach.

Commit `.ai` and continue the same worker in one turn, the two calls
together: it reads the file, not the commit. Continue it with its context (its Herdr
tab, or a sub-agent your harness can send a message to after it
reported); tell it to read `work.md` again, then Findings, and go on. Otherwise spawn a fresh worker with the same
prompt: the file holds everything it needs. When the worker reports
`done` and you accept it, append `- <today> Delegation: <model>,
<reports> report(s), <done|taken over|blocked>` to Findings, where
`<model>` is the `model:` line of the worker's agent file. Then go on at step 3 of `do.md`. The Outcome, the notes, the Done-when ticks and `finish` are
yours.
