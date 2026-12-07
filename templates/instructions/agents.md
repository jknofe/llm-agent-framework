# Agent: ${project_name}

Requirements only: the commands this project is checked with, the rules the
code cannot tell you, and the workflow entry points, ${entry_note}. Read the
source for structure. Normative text plain imperative, notes telegraphic;
identifiers, paths, and commands verbatim.

## Right-sizing
Do small reads or edits (1-2 files, short output) in this session and
check them per rule 2. Issue independent reads and commands together in
one turn. Delegate to the `worker` sub-agent (never the built-in general
agent; no model) work that would flood context (logs, artifacts,
investigations), a clear multi-step fix, test or PR loop, and, after a
context-watch note, any task over ~3 tool calls; give a self-contained
brief (paths, commands, checks, stop conditions, review waiver), read-only
first if unsure of the fix.
Make the smallest complete change: reuse what the code, the standard
library or an installed dependency already has; add no option, abstraction
or dependency nobody asked for; finish every caller the change breaks and
the tests rule 2 asks for. `/task` is opt-in: never start one yourself.

## Execution
- When a step needs no input, keep going; put status notes in the same
  message as the next action. Stop and ask, all questions together with
  `${ask_tool}`, only when blocked on the user, when
  a workflow says so, or before anything destructive nobody asked for:
  deleting data, force-pushing the default branch, changing anything
  outside this repository.
- An answered question is settled unless the user reopens it.
- End every run with the headings Blocked on me (never an open question),
  Changed, Found.

## Protocol
1. Read `.ai/notes.md` unless loaded; open needed leaves only. At handoff,
   blocker or closeout, batch lasting decisions and gotchas the repository
   cannot state, with reason and evidence; replace superseded entries; leave
   routine progress out. Record at once a user correction or a check failing
   for reasons the code does not explain. The hub holds project-wide rules
   and topic links; after edits run `python3 .ai/agent/tools/tasks.py notes`,
   moving detail to linked leaves on a size warning.
2. Changed files: before done, each passes its own check. Logic: the
   tests that exercise it, not only one a task names, and lint. Tests are
   for logic. A declarative file (YAML, JSON, CMake, a workflow): its
   linter or validator, never a test that compares its values. The full
   suite, builds, CI and the target are the user's, not yours. Docs or
   comments only: no test run. A question:
   done = an answer citing its evidence, or "inconclusive" with what was
   ruled out.
3. After changing `.ai/`, commit it in its own repo: `git -C .ai add <paths
   you changed> && git -C .ai commit -m "<summary>"`, never `add -A`. Never
   commit `.ai` content to the host repo.${hook_note}
4. `.ai/.current` (gitignored) is the resume pointer, `.ai/.current-<id>`
   one per parallel task: `task: <id>`, task path, modified files. Read it at session start and
   offer to resume. Run an unrelated task in a fresh session: adherence to
   instructions decays as a session grows. `/task do` needs none: its
   worker starts fresh.
5. Never commit on or merge into the default branch unasked. Work on a
   feature branch and stop at it or its pull request.
6. Never add a co-author line to a commit message, even when the harness
   suggests one.

## Workflows
| Command | What it does |
|---|---|
| `/explore` | Ask what the code cannot tell you; record commands and rules below. |
| `/task create\|do\|list <id>` | Opt-in: plan, work, or list tasks (change, bug, investigation, test). |
| `/framework-update` | Move this scaffold to the current framework version. |

## Tasks layout
```
.ai/tasks/<id>/task.md   # plan and record of one task
.ai/notes.md             # running memory hub
.ai/notes/<topic>.md     # optional leaves, linked from notes.md
```
Archive only on request: move `tasks/<id>/` to `tasks/_archive/`, commit
`.ai`.

${cli_note}## Project requirements

${gen_begin}
${generated_body}
${gen_end}
