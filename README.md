# llm-agent-framework

Two pillars, one command set on any supported harness (Claude Code,
Copilot, OpenCode):

1. **Durable project knowledge that the repository cannot state itself.**
   `.ai/notes.md` (decisions and why, gotchas, unwritten rules, runbooks) as
   private memory across sessions, plus a short requirements block in
   `AGENTS.md` holding the commands this project is checked with and the
   tools it requires or forbids.
2. **An opt-in plan-and-do path for any task.** `/task create` writes down
   what the agent intends before any work is done, so you can redirect it;
   `/task do` works the plan, records findings as they happen, and reviews
   the result against the task's done-when criteria. A task is a code
   change, a bug, an investigation or a test, and each has its own
   definition of done. You start it. By default the agent just does the
   task.

Concept: CONCEPT.md.

What the benchmarks support and what they do not (CONCEPT.md Part II
and sections 36 to 39). A plan-and-review chain on every task costs two to three
times a bare agent and did not make later tasks on the same repo cheaper or
more correct with Sonnet 5, so 6.1 made it opt-in. An always-loaded
repository overview does not help agents find anything (ETH Zurich
evaluation of context files, measured on repos from django to 12 niche
ones), so 6.0 stopped emitting one and 7.0 stopped writing one anywhere.
What does measure: naming a required tool causes it to be used, and the
notes carry real gotchas between sessions for almost nothing.

**This framework does not make a session cheaper.** Every round measured
more tokens, by design. It is economical about its own text (`AGENTS.md`
under 700 words, everything else read on demand), which is a different
claim. Untested: weak models, projects dense in non-derivable context, and
sessions where a human answers the questions.

Framework 8.0 replaced `/spec` and `/build` with the typed task commands;
7.0 cut `/tidy-up`, `/import-kb`, `/import-agent` and the generated module
map; 5.22 removed the large (knowledge-base) profile. See
[One profile](#one-profile).

Framework 14.0 closes a review of 12.14 against the published practice for
coding agents (harness documentation and studies as of 2026-11-14). What it
changed, 12.15 to 12.30: the worker reads only its own steps and has its
contract in its agent file, every sub-agent has a turn limit and its role is
enforced by the harness, Claude Code keeps one memory and always loads
`AGENTS.md`, the notes hub is in context at session start and has a
freshness check, and a task starts and ends in fewer model calls. Measured
on the harness benchmark (OpenCode, two runs per version): a run of 12.30
reads about 17% fewer tokens from cache than 12.14 and passes 6 of 6 tasks.
That is the framework against its own earlier versions, not against a bare
agent. The versions compared are tagged `alpha` (11.6), `bravo` (12.14) and
`charlie` (12.30); CONCEPT.md section 95 has the changes, the numbers, the
sources and how to repeat the review.

## Install

```
git clone https://github.com/jknofe/llm-agent-framework.git
cd llm-agent-framework
./install.sh
```

Adds an `init-agent` function to your shell rc (zsh or bash). On every call
it pulls the latest version from git (when a remote is configured) and runs
`init_agent.py`. Re-running `install.sh` is safe; it replaces its own rc
block. Without a checkout: `LLM_AGENT_REPO_URL=<url> bash install.sh` clones
to `~/.llm-agent-framework` first.

## How to use

The CLI has exactly one job: scaffolding. Run `init-agent` (no arguments)
in your project root and answer the prompts (project name, one-line
description, claude/copilot/opencode); Enter accepts the defaults. If a
scaffold already exists it asks before regenerating framework files
(instructions, skills, hooks, settings); hand-filled notes and tasks are
always preserved, never reverted to stubs. `init-agent -h` shows help.
Everything after init is done by the agent through skills and folder
conventions:

**Updating an existing project to a newer framework:** run
`/framework-update` in the project. Updating is a merge, not a regeneration, so the agent does it rather
than the CLI. It reads the scaffold's version stamp
(`.ai/agent/framework.json`), renders a pristine reference scaffold of the
current framework, and then works file by file: adds what is new, takes the
framework's version of files you never touched, **merges** the ones you did
(extra permissions in `.claude/settings.json`, rules you appended to
AGENTS.md), and **deletes** files the framework has retired along with the
instructions that still referenced them. Your knowledge is migrated in place,
never rebuilt: `notes.md`, task files, and the generated project-context
section are carried into the new shape, so `/framework-update` never re-runs
`/explore`. It reports every file it touched and what it kept.
`/framework-update dry-run` prints that report without changing anything.

The merge itself runs on a small model when you set one for the `updater`
(`init-agent --models --updater haiku`, see
[Sub-agent models](#sub-agent-models)). Your session then hands the update
over and checks the result from the files: the new version stamp, every
framework file present, retired ones gone, the `.ai` commit, your `model:`
lines and your project section. The updater is your harness's
sub-agent. With no updater model, or with `/framework-update inline`, the
session does the update itself.

Before touching anything it commits `.ai` and copies the host-repo framework
files to `.ai/agent/.update-backup/`, so the whole update is revertable. It
commits `.ai` itself and leaves host-repo changes for you to review. Do
**not** re-run plain `init-agent` to update an existing scaffold: a plain
re-run regenerates framework files if you confirm the overwrite prompt (or
pass `-y`), which discards rules you appended to AGENTS.md and permissions
you added to `.claude/settings.json`, and cannot merge or retire dropped
files. (The command is named `/framework-update` rather than `/update` so no
harness reserves it.)

**Switching harness** (say claude to copilot) is not an update either: the
entry files are pure framework output with nothing to merge, so the CLI does
it. Run `init-agent --harness copilot` in the project. It writes the new
command set, then retires the old one: every file the version stamp recorded
for the previous harness is **moved** to
`.ai/agent/.harness-backup/<old-harness>/`, never deleted, and directories it
empties are removed. Files it did not record are yours, so a skill you added
next to the framework's stays where it is and is reported. Notes, task
files and the generated project-context section are preserved as in any
re-init, and AGENTS.md is regenerated so it describes the harness you are
actually on. It asks first unless you pass `-y`; a scaffold with no recorded
file list retires nothing and prints what to remove by hand.

1. **Ground the agent**: run `/explore` and answer it. It detects the
   build/test/lint commands as a starting point, then asks you what the code
   cannot tell it (the commands you actually run before pushing, tools to use
   or avoid, unwritten rules, domain terms) and writes those requirements
   into `AGENTS.md`. Your answers are the part that measured positive, so
   letting it run unattended gets you most of the cost and little of the
   benefit.
2. **Work**: ask for what you want. Small reads or edits (1-2 files, short
   output) run directly in session; context-heavy work (CI logs, artifacts,
   investigations) or clear multi-step fixes, tests, or PR loops are
   automatically delegated to the `worker` sub-agent with a concrete,
   self-contained brief and zero `/task` ceremony (using a read-only
   investigation brief first if the exact fix is not yet known). Either way,
   the agent makes the smallest complete change, runs covering tests and lint,
   and saves durable project knowledge at handoffs, blockers, or closeout.
   Routine progress stays in the conversation. This is the default path
   for every task.
3. **Opt in to a plan** when you want a task written down and reviewed:
   `/task create BUG-7 Nav goal lost after reboot` asks you for its type
   (`change`, `bug`, `investigation`, `test`) unless you named it, and
   whether a tracker issue (GitHub, Jira) exists for it: a fetched issue
   feeds the plan and its key prefixes the task id
   (`12345-fix-ci-crash`); declining leaves an ordinary issueless task.
   It writes `.ai/tasks/BUG-7/task.md` (goal, done-when criteria for that
   type, steps; for bugs and investigations the steps are hypotheses with a
   check each). For a change, bug or test it also asks, in the same dialog,
   what would otherwise stop the work later: what proves each criterion and
   what happens when that cannot be produced, where it is proven, the scope,
   and which pushes, pull requests and comments may happen without asking.
   The answers go into the task's `## Autonomy` section; `/task do` decides
   what that leaves open, asks you each question once, and offers no extra
   work. `/task BUG-7 ...` without `create` or `do` works too: a
   script checks whether BUG-7 exists and picks create or do, and asks
   first if a similar id is already there. An investigation is planned and
   worked in one go, with no questions after the type. Anything else waits
   for you: `/task do BUG-7`, in the same session or a later one, works it,
   records findings needed to resume or verify the work, re-plans in the
   file when a hypothesis dies, and ends
   with a fresh-context review (the `reviewer` subagent where the harness
   has one): a diff against the criteria, an outcome against its evidence.
   The work itself, through to the pull request, goes to a
   worker, a sub-agent of the harness that starts fresh from the task
   file; the session you talk to reviews, answers and decides for you (see
   [Supervised workers](#supervised-workers)). `/task do BUG-7 inline`
   keeps the work in your session.
   Findings that will help with future work can go in project notes as a
   short decision or gotcha with an evidence link. The agent never starts
   a task plan on its own.
4. **See where things stand**: `/task list` prints every live task as
   one table (type, status, steps and criteria checked, last update),
   read-only, and flags stale, blocked and half-done tasks below it.
   `/task tree` prints the same tasks as a dependency tree, built from
   the optional `depends:` frontmatter line: a task that blocks others
   is the root and what waits on it nests below. A script produces all
   of it; to skip the model entirely, run
   `python3 .ai/agent/tools/tasks.py` in a shell (in Claude Code:
   `! python3 .ai/agent/tools/tasks.py`). Archived tasks are only counted.
5. **Archive**: just ask the agent ("archive BUG-7"). It verifies
   `status: done` and moves the task to `.ai/tasks/_archive/`.

What counts as done, by type:

| `type` | Done when |
|---|---|
| `change` | your criteria, plus the tests covering the change and lint on the changed files green |
| `bug` | root cause with evidence; a reproduction that fails before the fix and passes after; covering tests green (or, cause only, a write-up someone can act on) |
| `investigation` | the question answered with every claim citing evidence, or "inconclusive" naming what was ruled out; covers research |
| `test` | every named scenario run and its result recorded; new tests pass with the tests beside them |

Every changed file gets the cheap check that reads only that file:

| Changed file | The agent runs | Left to CI or you |
|---|---|---|
| Logic (code that computes, branches or transforms) | every test that exercises it, not only one the task names, plus lint | the full suite |
| A declarative file (YAML, JSON, TOML, CMake, a Dockerfile, a CI workflow, a manifest) | its linter or validator (`actionlint`, `yamllint`, a schema validator, `hadolint`, `terraform validate`), never a test that compares its values | the build, the CI run, a plan, the start on the target |
| Docs or comments only | nothing | |

Tests are for logic; logic inside a declarative file (a workflow's `run:`
step) counts as logic. The agent runs a build, a CI run or a start on the
target only when you put it into the task. The review runs nothing: it judges the diff and the results the
worker recorded.

The framework is model-agnostic: it never picks a model. The session runs on
the model you chose in the harness. The two sub-agents of `/task do` run on
the models you set per project (see [Sub-agent models](#sub-agent-models)); a
project that has not set them cannot run `/task do`. The self-contained task
file and the fresh-context review gate are what keep cheap execution safe.
If you do split models, keep the direction: `/task create` on the strong one.

## One profile

Framework 5.22 removed the large profile. What is left is what used to be the
small one, and it is now the only shape the generator emits:

- **AGENTS.md** is the canonical, short instructions file: protocol,
  right-sizing rule, workflow table, and a generated project-requirements
  section holding only build/test/lint commands, required or forbidden
  tools, project rules, and pointers to docs the repo already has (cap
  ~300 tokens).
- **`.ai/`** is a private nested git repo (gitignored from the host) holding
  `notes.md` (running memory: decisions, gotchas, domain terms), optional
  topic leaves under `notes/`, and per-task plans under
  `tasks/<id>/task.md`.
- **Five skills**, listed under [Skills](#skills).
- **Kept from the framework machinery:** the `reviewer` subagent, the
  `.ai`-clean Stop hook, the read-only permission allow list, `probe.py`
  (command and documentation detection), `tasks.py` (the task table,
  the create-or-do resolver, and `start`/`tick`/`finish`, the bookkeeping of
  `/task do`; `finish <id> done --tick-steps <n>... --tick <n>... --commit`
  ticks, closes and commits `.ai` with the task's paths in one call).

Gone with the large profile: the `manifest.yaml`/`INDEX.md` knowledge base
with hot/cold tiers and per-task token budgets, drift detection, the
staleness/index tools (`gen_index.py`, `check_stale.py`, `gen_rules.py`), the
on-demand phase docs, the `kb-delta.yaml` patches, the ticket pipeline
(`/add-ticket`, `/plan`, `/implement`, `/add-reference`), and the second
review gate. The agent re-reads the real source instead of maintaining a
synced index of it.

**Existing large-profile scaffolds** cannot be carried across with
`/framework-update`: there is no reference to render for them, so it stops
and says so. Scaffold fresh with `init-agent`, then ask the agent to carry
the old `.ai/` across: the commands and rules into the requirements section,
the gotchas and decisions into `notes.md`, and any in-flight work into
`tasks/<id>/task.md`. Framework 7.0 dropped the `/import-agent` skill that
used to script this; with the scaffold at six files it is a plain request.

## Skills

`init` scaffolds the workflow as Agent Skills, the open SKILL.md standard
read by Claude Code and a growing set of other harnesses
(`.claude/skills/<name>/SKILL.md`); the copilot harness gets the same
bodies as VS Code prompt files (`.github/prompts/*.prompt.md`), the opencode
harness as commands (`.opencode/commands/*.md`). On claude
the skills carry `disable-model-invocation: true`: they are pipeline steps
with side effects (notes writes, code changes, `.ai` commits), so only an
explicit `/name` from you triggers them, never the model mid-conversation.
Every harness invokes them the same way, under the same names:

| Command | What it does |
|---|---|
| `/explore [focus]` | Detects the build/test/lint commands, asks you what the code cannot tell it, writes the answers into the AGENTS.md requirements section and `notes.md`. Optional free-text focus. |
| `/task create <id> <title...>` | Opt-in. Plans a task you name in `.ai/tasks/<id>/task.md`: type (`change`, `bug`, `investigation`, `test`), goal, done-when criteria for that type (any code change includes its covering tests and lint green), steps or hypotheses. Asks first whether a tracker issue exists; its content feeds the plan and its key prefixes the task id. A change, bug or test stops there; an investigation runs straight on into `do`. |
| `/task do [<id>] [inline]` | Opt-in. A `worker` sub-agent works the steps under the session's supervision; a small task (at most one step that edits a file) and `inline` are worked by the session itself. Works that plan, records findings with evidence as they happen, re-plans in the file when a result invalidates it, then one review of the result (diff, outcome, or both) against the done-when criteria, every cited file and line checked. Distills durable findings into `notes.md`. Without an id: the task `.ai/.current` points at. |
| `/task list` | Read-only. Every live task as one table (archived ones are only counted): type, status, steps and criteria checked, last update, the one `.ai/.current` points at, flags for stale, blocked, half-done and unreviewed tasks, and for stale notes. The output of `.ai/agent/tools/tasks.py`, shown as printed; run the script directly to skip the model. |
| `/task tree` | Read-only. The same live tasks as an ASCII dependency tree under the project name, built from the optional `depends:` frontmatter line (`tasks.py tree`): tasks that block others stand on the first level, what waits on them nests below, each task appears once at its shallowest position, and tasks with no dependency ties stand on the first level too, after the tasks that block others. Unknown ids and cycles are flagged below the tree. |
| `/task <id> [title...]` | `.ai/agent/tools/tasks.py resolve <id>` decides: an existing, unfinished task is worked (and printed whole, so the session need not read its file), a new id is created, a done or archived one is reported, a similar existing id is asked about. |
| `/framework-models [worker=<model>] [reviewer=<model>]` | Read-only. Shows the models of `/task do`'s `worker` and `reviewer` and prints the command that sets them, written for your harness, with the names you pass filled in. The output of `tasks.py models`, shown as printed; on Claude Code and OpenCode the harness runs the script before the model sees the command, so it answers without a tool call. |
| `/framework-update [dry-run] [inline]` | Moves the scaffold to the current framework version: merges the framework files, retires what the framework dropped, migrates hand-filled content into the new shape. Never re-explores. Hands the merge to the `updater` sub-agent when it has a model, then checks the result; `inline` keeps it in the session. |

Every skill body is self-contained; there is no phase-doc layer to follow.
Archiving has no command: prompt the agent; the rules live in AGENTS.md.

### Autonomous dispatch with Claude Code's `/goal`

Not part of the framework, but the way to run one of these unattended.
`/goal` changes only whether the agent stops to ask between steps, so use it
when the finish line is machine-checkable and no judgment call is expected.
Point the condition at the artifact that defines done (the gate command, or
for a planned task its done-when criteria), make the agent show it in
output, and cap the turns:

```
/goal the transcript shows the covering tests and lint exiting 0; or
stop after 20 turns
```

If two consecutive turns make no progress on the same blocker, have it stop
and report rather than make a third blind attempt. This note used to sit in
every scaffold's `AGENTS.md`; 7.0 moved it here, because it is advice about
a harness, not a requirement of your project.

## Instructions file: AGENTS.md

The canonical, vendor-neutral instructions file is `AGENTS.md` (protocol,
right-sizing rule, change layout, generated project-requirements
section). Copilot and OpenCode read it natively. Claude Code reads
`AGENTS.md` since 2.1.277, but only when no `CLAUDE.md` or
`CLAUDE.local.md` exists in the project directory or any directory above it
(a personal `~/.claude/CLAUDE.md` does not count), and before 2.1.281 not
at all through Amazon Bedrock or with telemetry disabled. So on the
claude harness `init-agent` makes sure the project root has a `CLAUDE.md`
containing `@AGENTS.md`: none there, it writes that one line; one there
without the import, it appends the line and leaves the rest; one there with
it, nothing changes. `/framework-update` does the same through
`init-agent --ensure-agents-import`. The file is yours, not framework
output: it is not in the recorded file list and no update or harness switch
deletes it, so add your Claude-specific notes below the import. Claude Code
loads `AGENTS.md` once either way. Scaffolds from 7.0 and earlier carried the
same pointer; 7.1 to 12.18 wrote none.

## One memory on Claude Code

Claude Code keeps a second memory of its own, auto memory, whose
`MEMORY.md` it loads every session beside `.ai/notes.md`. A durable fact can
land in either, so the generated `.claude/settings.json` sets
`"autoMemoryEnabled": false` for the project: this turns a Claude Code
feature off in your project, and `.ai/notes.md` is the one memory. To turn
it back on, put `"autoMemoryEnabled": true` in `.claude/settings.local.json`
(it overrides the shared file and stays out of git), or change the line in
`.claude/settings.json`: a re-init with `-y` and `/framework-update` keep a
value you set there. OpenCode and Copilot have no second memory, so nothing
changes on them.

## Deterministic tools and hooks

Protocol rules that can be enforced mechanically are not left to model
obedience:

- `.ai/agent/tools/probe.py` prints the build/test/lint commands it can
  detect, the dependency manifests, and the documentation the repo already
  has. The agent runs it first in `/explore` as a starting point for the
  questions; your answers override it. It deliberately prints no module map
  or LOC table: that is a repository overview, and an overview does not help
  an agent find anything.
- `tasks.py notes` checks the notes for staleness without a model: the hub
  `.ai/notes.md` over 100 lines or 8,000 bytes, a backticked repository path
  in a note that no longer exists, a hub link to a leaf that is missing, a
  leaf no hub line links. One short line per finding; nothing and exit 0 when
  clean, exit 1 otherwise. It is deliberately quiet: only plain relative
  file paths are checked, and a line that says a path was removed or is
  planned is skipped. The agent runs it when it edits the hub and responds
  to size warnings by moving topic details to linked leaves. The same
  warnings appear in `/task list`.
- **Path-scoped leaves (Claude Code).** A leaf `.ai/notes/<topic>.md` about
  one directory or file pattern may start with a frontmatter
  (`---`, `paths:`, one `  - "src/api/**"` line per quoted glob, `---`),
  with its one-line pointer in the hub as always. Claude Code then loads the
  leaf when a matching file is read or edited, in the main session and in
  sub-agents, instead of the agent having to think to open it.
  `python3 .ai/agent/tools/tasks.py notes --link` makes that happen: one
  relative symlink `.claude/rules/ai-notes-<topic>.md` per such leaf, into
  `.ai/notes/`. The links are gitignored in the host repository (one line,
  `.claude/rules/ai-notes-*.md`), so nothing from `.ai/` becomes tracked.
  The step touches only symlinks with that prefix pointing into
  `.ai/notes/`, never your own rule files, and runs on init, a re-init,
  `/framework-update` and when the agent changes a leaf. Where symlinks
  cannot be made it says so in one line and goes on. The check flags a glob
  that matches no file and a link that is missing or stale. On OpenCode and
  Copilot the frontmatter is inert and the leaf is read on demand, as
  before. The frontmatter must be exactly that shape; anything else is not
  linked and is flagged, because Claude Code loads a rule whose frontmatter
  it cannot parse at every session start.
- `notes_session.py` (Claude Code, session start) puts the notes hub
  `.ai/notes.md` into the session's context, on start, resume, clear and
  after a compaction, so the agent neither spends a turn reading it nor
  skips it. Capped at 100 lines or 8,000 bytes, with the freshness flags
  above (at most three lines) under it; nothing for a missing or untouched
  hub. The leaves are still read on demand. This adds up to about 2,000
  tokens to every session (CONCEPT.md Part I, Property 4). On OpenCode the
  generated `.opencode/opencode.json` lists `.ai/notes.md` under
  `instructions`, which loads it whole, with no cap and no flags; your own
  entries there survive a re-init and an update, as does any other key you
  add to that file (a model, MCP servers). Copilot reads the hub itself.
- `ai_repo_clean.py` (turn end) blocks ending a turn while the `.ai` repo
  has uncommitted changes, so notes and task files are not silently dropped.
  If `.ai/` has no repository (the scaffolder's `git init` failed), it
  creates one and asks for the first commit. Not
  absolute: every harness overrides a turn-end block after a few consecutive
  passes, so the protocol rule in `AGENTS.md` remains the backstop.
- `context_watch.py` (Claude Code before a prompt, OpenCode at turn end)
  tells the agent once its session holds more than 120k tokens: every model
  call re-sends the whole session, so it writes durable notes, suggests a
  fresh session for the next unrelated topic, delegates larger tasks to the
  `worker`. It adds no turn. On OpenCode it also acts: from 150k, at a
  root session's idle with `.ai` clean and no busy descendants, the plugin
  requests compaction. The gate counts cache reads and writes. With the
  model's window known, both thresholds scale down for small windows (the
  reminder at 50% of the window, compaction at 65%, never above 120k and
  150k); `context_watch.py` holds them, and the terminal plugin's copy is
  kept equal by a test. Claude Code gets the reminder only; Copilot gets the
  `AGENTS.md` rule only.
- **OpenCode compaction profile.** The scaffold keeps a 10k verbatim tail
  and writes no speculative background summary. The prompt asks for the
  latest substantive ask and a recovery command that searches the history
  instead of loading it, `opencode session export <session-id> | grep -n -i
  <term>`: the export is the whole session. Earlier messages remain stored.
  The visible summary target is 1,000–2,000 tokens when needed; the model's
  generation budget stays intact. This applies to OpenCode summaries, not
  provider-native encrypted checkpoints. The plugin checks the completed
  summary for the exact recovery line under Relevant Files and populated
  Objective, Work State and Next Move sections, including manual summaries.
  The Active subsection may explicitly say `(none)` when work is complete.
  These are structural checks, not proof that every current requirement survived.
  A keyed session instruction keeps the exact recovery line independently
  of the model-written summary. A summary that fails these checks leaves a
  second keyed instruction naming what is missing and where to recover it,
  removed again by the next complete summary. Validation never rewrites
  history, retries compaction or adds a model call. The server plugin, like
  the terminal one, judges the effective merged config: a global or managed
  document that overrides the scaffold's block leaves that policy in charge.

  Diagnostics record threshold crossings, skip reasons, request admission
  and actual started/ended/failed events. The log distinguishes framework
  requests from external manual requests even though OpenCode calls both
  `manual`. It contains timestamps, IDs, token counts and validation flags,
  never prompts, summaries or provider error messages. Read it with
  `cat "$(git -C .ai rev-parse --path-format=absolute --git-path llm-agent-compaction.jsonl)"`.
  The log lives in `.ai`'s Git metadata, so it does not dirty `.ai` or the
  host repo. It rotates at 256 KiB with one previous file. An unavailable
  logger or event stream fails open; missed events remain unknown. Session
  state is capped at 256 entries; at capacity, new automatic requests stop
  rather than evict an in-flight guard. Deleted sessions free their entries.
  The terminal UI shows a warning once per compaction cycle when a root
  session reaches 120k input tokens. If one step crosses 150k directly,
  the warning reports that the compaction threshold has already been reached.

  OpenCode's own trigger stays on (`compaction.auto: true`) as the safety
  net: it compacts near the model's limit and recovers once when a provider
  rejects a request as too long, for the cases the idle gate cannot reach (a
  long single turn, an uncommitted `.ai`, a model window under 150k). The
  lean prompt applies to every summary compaction. A 10k verbatim tail
  (`keep.tokens: 10000`) keeps the latest exact details beside the summary;
  speculative background summaries stay off. Re-init and `/framework-update`
  replace 15.4/15.5's block (`auto: false`, no tail) and keep any other custom
  project policy (`buffer`, `auto`, `background` or `keep.tokens`) that differs
  from the scaffold's. The plugin leaves such a policy in charge. Keep other
  global or managed compaction overrides and hooks out of locations that use
  the scaffold profile; the framework does not edit those settings.
- `git_guard.py` (before a shell command) blocks the two git guardrails at
  the shell: merging into the default branch (`git merge` while on it,
  `git push` targeting it, `gh pr merge`) and any commit whose message, or
  `-F` message file, carries a co-author line. The reason is fed back to the
  agent, which stops at the branch or pull request instead. Only tool calls
  carrying a shell command are inspected; a command the hook cannot parse as
  one of those cases passes.

Both scripts are identical on every harness. Claude Code and Copilot
pipe the same JSON shape (`cwd`, `tool_name`, `tool_input.command`)
to stdin and accept the same `{"decision": "block", "reason": ...}` on
stdout; only where they live and how they are registered differs:

| Harness | Scripts | Registered in |
|---|---|---|
| claude | `.claude/hooks/` | `.claude/settings.json` (`PreToolUse` on `Bash`, `Stop`) |
| opencode | `.opencode/hooks/` | `.opencode/plugins/llm-agent.js`, a small plugin that calls the scripts from `tool.hook("execute.before")` and `session.hook("experimental.idle")` |
| copilot | `.github/hooks/` | `.github/hooks/llm-agent.json` (`preToolUse`, `agentStop`); Copilot CLI, VS Code and the cloud agent read it, the cloud agent from the default branch. Loaded only from a trusted folder: the CLI asks on first interactive start in the repo, and a non-interactive run needs `COPILOT_ALLOW_ALL=true` (exactly `true`) to trust its working directory |

- `reviewer` and `worker` are the two sub-agents of `/task do`: the
  fresh-context adversarial reviewer of its review gate, and the worker that
  does the steps. The roles are enforced by the harness where it can: the
  Claude Code worker may not spawn agents (`disallowedTools: Agent`), the
  Claude Code reviewer's own `reviewer_guard.py` hook blocks any shell
  command outside `git diff|show|log|status`, `grep`, `rg`, `cat`, `ls`, `head`, `tail`, `wc`,
  `gh pr view|diff|checks` and `gh run view`, and the OpenCode reviewer
  carries the same list as `shell` rules. Their agent files are `.claude/agents/{reviewer,worker}.md`,
  `.opencode/agents/{reviewer,worker}.md` and
  `.github/agents/{reviewer,worker}.agent.md`.

During `/explore` the agent additionally offers a project-specific turn-end
hook that runs your lint/tests, turning "done = checks pass" into a hard
gate. Where the `reviewer` cannot be spawned, `/task do` stops and asks you:
there is no fallback to another agent.

Hooks only fire when the scaffolded repo is the session's working directory
(on claude: the active project directory, `$CLAUDE_PROJECT_DIR`). Driving
the agent from a parent directory, a monorepo subdir, or a sub-agent means
the hooks do not run; in that case the protocol rules in `AGENTS.md` are the
only guarantee, so commit `.ai` by hand and do not assume a hook ran. On
opencode the git guard does run inside a sub-agent.

## Supervised workers

`/task do` runs as two roles, after Google's Elephant-Goldfish Model
(CONCEPT.md sections 50 and 53). The worker is a junior who does the
whole job; the session you talk to is its lead and stands in for you.

- **The worker** is the `worker` sub-agent, on the model its agent file
  names (see [Sub-agent models](#sub-agent-models)). A small
  task, where at most one step edits a file, gets no worker: the
  session works it itself and says why. It starts fresh and knows only `notes.md`, the task file and
  its contract, which points it to the working steps in
  `.ai/agent/task/steps.md`: the contract is the body of its agent file on
  Claude Code and OpenCode (so it starts without a read turn), and
  `.ai/agent/task/work.md` on Copilot, which stays on every harness for a
  continued worker to re-read. It does every step the task names: the code,
  the tests, the review gate (`worker <-> reviewer`, inline only when the
  diff is under ~30 lines or mechanical), and after them the branch,
  commit, push, pull request, waiting for CI, dev runs, a tracker comment.
  `reviewer` labels its items `BLOCKING:` or `NOTE:` and ends with
  `VERDICT: PASS` or `VERDICT: FIX`, so the worker does not triage findings
  itself: it fixes every `BLOCKING:` item and re-runs `reviewer` until
  `VERDICT: PASS`, logs `NOTE:` items unfixed as `Not fixed:` and the
  verdict with its diff line count as `Review:` in Findings, and commits or
  pushes only after `PASS` / `VERDICT: PASS`, without looping back to the
  supervisor. It stops and reports with a `Worker round <n>` line in
  Findings only at `question`, `waiting`, `stuck` or `done`.
- **The supervisor** (`start: supervisor -> worker <-> reviewer`,
  `question: supervisor <-> worker`, `end: supervisor <- worker`) answers
  questions as you would from the task file, asks you only what it cannot
  decide for you (a changed goal or criterion, an irreversible choice, a
  merge, production, deleting data), and checks the finished record at
  `done` without review ping-pong. It trusts CI, the check outputs and the
  `Review:` verdict in Findings and runs no check or diff re-review
  itself: only a missing or contradicted step record, final check output or
  `Review:` line goes back to the worker as a `Supervisor round` line. The
  Outcome, `notes.md`, the done-when ticks and `finish` stay with the
  supervisor.

Both aim at the smallest thing that meets the task's goal (CONCEPT.md
section 66). Only what keeps a done-when criterion from being met is fixed
in review; any other review finding stays one `Not fixed:` line
in Findings, yours to pick up. Between options the smaller one is taken
and recommended, and a choice put to you comes with each option's cost.
When you ask for more than the task's criteria once it runs, or reopen one
it already met, the supervisor first offers to ship what is done and open
a follow-up task; it folds the ask in only when you say so, and logs it as
a `User round` line. While the task waits on CI or a merge, the worker
reports `waiting` and the supervisor tells you what it waits for and stops,
instead of watching. A finding is one short line, a claim and a pointer
(at most ~200 characters); long evidence goes to the task's `evidence.md`,
and `/task list` flags any Findings line over 300 characters on an
unfinished task, a supervisor's correction excepted.

The supervisor is the session you type `/task do` in, the one that planned
the task included: no fresh session needed, the worker is the fresh one.
The worker is the harness's sub-agent on Claude Code, Copilot and
OpenCode alike. After a report the supervisor continues the same worker
(a sub-agent the harness can resume), and spawns a fresh one that reads
the task file otherwise. It
works the steps itself only with `/task do <id> inline`, when it cannot
spawn a sub-agent, or when you tell it to take over. The
worker's commits, pushes and pull requests go through the same guards as
yours: the git guard hook blocks a merge into the default branch, and
`AGENTS.md` keeps every agent off the default branch, committing on a
feature branch and stopping at it or its pull request. A commit on the
default branch is not blocked by a hook: ask for one and the agent makes it. Delegation
is not claimed to be cheaper: reviews and decisions stay on your model.

## Parallel tasks

Two `/task create` or `/task do` sessions can run side by side in the same
project, for example in two terminals, each with its own worker sub-agent
(CONCEPT.md section 51). Nothing to switch on:

- The first running task holds `.ai/.current`; a task started while it
  runs gets `.ai/.current-<id>`, and `tasks.py start` names every task
  already running and the files it has claimed. `/task list` marks all
  running tasks.
- Before editing a file, a task claims it: `python3
  .ai/agent/tools/tasks.py claim <id> <path>...`. A file another running
  task claimed is refused, so two tasks never edit the same file.
- `.ai` commits name their own paths (`git -C .ai add tasks/<id>`), never
  `add -A`, so one session never commits the other's half-written files.

Both tasks still share one working tree: a test run sees the other task's
unfinished edits. Give parallel tasks disjoint files, and expect a
failure in a file the other task claimed to be its business, not yours.

## GitHub Copilot support

Choosing `copilot` at the harness prompt targets Copilot instead of Claude
Code:

- instructions file: `AGENTS.md` (read natively, no pointer file)
- prompt files: `.github/prompts/*.prompt.md` instead of skills, invoked
  the same way (`/explore`, `/task`, ...) in VS Code Copilot Chat;
  arguments are passed as input variables, e.g.
  `/task: ticket=do FEAT-42`
- hooks: `.github/hooks/llm-agent.json` plus the two scripts (see
  [Deterministic tools and hooks](#deterministic-tools-and-hooks))
- `reviewer` and `worker` as custom agents in `.github/agents/` (Copilot CLI
  honors their `model:` line)
- no `.claude/settings.json` (no equivalent); Copilot CLI asks before each
  command and file edit unless you allow tools

Prompt files require VS Code with the `chat.promptFiles` setting enabled.
Copilot CLI does not load prompt files; it does read `AGENTS.md`, which
therefore contains the kickoff lines to type instead (also printed at the end
of `init`), e.g.
`Run task do FEAT-42: read .github/prompts/task.prompt.md and follow it.`

## OpenCode support

Choosing `opencode` at the harness prompt targets OpenCode V2 (written
against 2.2.5 and run on 2.3.0; V1 is not supported). The commands work as they do with
Claude Code's slash commands:

- instructions file: `AGENTS.md` (read natively, no pointer file)
- commands: `.opencode/commands/*.md`, invoked the same way (`/explore`,
  `/task do FEAT-42`, `/framework-update dry-run`)
- reviewer: `.opencode/agents/reviewer.md`, a sub-agent that cannot edit
  and whose shell is limited to read-only commands
- permissions: `.opencode/opencode.json`, the same read-only list as `shell`
  rules. OpenCode allows by default, so these matter if your global config
  asks about shell commands
- hooks: the two scripts in `.opencode/hooks/`, run by
  `.opencode/plugins/llm-agent.js` (needs `python3`)

Two differences from Claude Code: OpenCode has no per-command `effort`, and a
sub-agent cannot be given a model when it is spawned, so both sub-agents take
theirs from the `model:` line of their agent files. The turn-end `.ai` check uses a hook
OpenCode marks experimental.

From OpenCode 2.3.0 a sub-agent runs in the background: the spawn returns at
once, the session says the worker (or the reviewer) is running and ends its
turn, and it goes on by itself when the report arrives. You can type in
between; the task is not finished until the session has judged the report.

## Sub-agent models

`/task do` has two sub-agents, `worker` and `reviewer`, and runs only when
both have a model set for this project. A third, `updater`, is optional:
with a model set, `/framework-update` hands the merge to it, so a small
model is the right pick; without one the update runs in your session. The
framework picks nothing and assumes nothing: no tier, no default, no
inheriting the session's model.

- **See what you can pick:** `/framework-models` also lists the models
  your setup can name, where it can list them: `opencode models` on
  OpenCode, your backend's `/v1/models` on Claude Code (a Copilot proxy
  answers it, with prices; Azure Foundry does not), and a pointer to the
  `/model` picker on Copilot. It shows; you choose.
- **Set them:** `/framework-models` shows what is set and prints the exact
  line to type (`/framework-models worker=haiku reviewer=sonnet` fills the
  names in). The line is `init-agent --models --worker <name> --reviewer
  <name>`, plus `--updater <name>` if you want one; in a terminal, `init-agent --models` alone asks for the names.
  From a coding-agent session type it with `!` in front. Restart Claude Code
  or Copilot sessions after changing the files. OpenCode reloads agent files
  when they change. Names are written as
  your harness or provider uses them, so a model served through a proxy
  (`gpt-6.1-sol`) works; `inherit` is not a model.
- **Turn limits:** each sub-agent file carries a limit against tool-call
  loops, `maxTurns` on Claude Code and `steps` on OpenCode: worker 200,
  reviewer 50, updater 100. They are tripwires, not budgets; edit the
  number in the agent file if a run legitimately needs more (a re-init
  resets it). Copilot's agent files have none.
- **OpenCode names** are written as `opencode models` prints them,
  `<provider>/<model>`, optionally with a variant: `claude-agent/sonnet#medium`.
  Without one the sub-agent runs on the model's default variant, not the
  session's. OpenCode watches agent files for changes; the tool also runs
  `opencode reload` after saving, and `opencode debug agents` shows what each
  agent resolved to.
- **The test:** on Claude Code and OpenCode the tool starts a fresh headless
  session (`claude -p`, `opencode run`) that spawns each role as a
  sub-agent and expects "hello" back. On OpenCode it also reads the
  sub-agent's session back and fails unless it ran on exactly the name in
  the file. Its headless test approves the chosen sub-agent when a permission
  would ask, blocks other tools, and respects explicit denials. A name that
  fails is not saved. On Copilot the line is written
  without a test for now; check it with a small `/task do`.
- **The check:** `/task do` first runs `python3 .ai/agent/tools/tasks.py
  models`. If either role has no model it refuses, changes nothing and says
  which file needs which line. Run the script yourself to see the same.
- **Where it lives:** the `model:` line of the agent files
  (`.claude/agents/{worker,reviewer,updater}.md`,
  `.github/agents/{worker,reviewer,updater}.agent.md` or
  `.opencode/agents/{worker,reviewer,updater}.md`). Nothing else sets a model, and
  the session never passes one when it spawns a sub-agent.
- Keep the reviewer at least as strong as the worker: it is the gate that
  catches what a cheaper worker gets wrong.
- `/framework-update` keeps your `model:` lines.
- On Claude Code, `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` in your environment
  overrides the files; the framework cannot see it.

## What init creates

`init` creates `.ai/notes.md` (running memory for gotchas, runbooks and
domain terms), `.ai/tasks/` (per-task plans, with `_archive/` for
finished ones), `.ai/agent/tools/probe.py` and `tasks.py`, the canonical
`AGENTS.md`, the
skills above and, for Claude Code, the reviewer
subagent, the Stop hook script and `.claude/settings.json` with that hook
plus a read-only permission allow list (grep, find, ls, cat, awk, read-only
git, `git -C .ai`, `probe.py`, `tasks.py`) so exploration and `.ai` commits run without a
confirmation prompt per command. Compound commands (`a && b`) only skip the
prompt when every part of the chain is allowed, so common chain members like
`cd`, `echo` and `pwd` are included. If you work interactively, Claude Code's
auto permission mode (a classifier reviews commands and blocks only risky
ones) is a lower-maintenance alternative; the allowlist is what keeps
headless and CI runs deterministic. `AGENTS.md` and `.claude/` /
`.github/` / `.opencode/` belong to the host repo.

The name and description prompted at init are recorded in
`.ai/agent/framework.json`, and the description is also seeded into the
project-context section of `AGENTS.md`, so the agent's first ramp-up starts
from a known project intent instead of discovering it from scratch.
`/explore` verifies and refines it against the code, overwriting that
section, which is why the stamp keeps its own copy: re-running init, switching
harness and `/framework-update` all read the name and description back from there
instead of falling back to the directory name and a blank line. On an existing
scaffold the prompts are pre-filled with them, so Enter keeps the project as
it is.

Re-running init never reverts agent or user work: `.ai/notes.md` and tasks
that differ from their stubs are reported as `preserved`, and an existing
`GENERATED:project-context` section is carried over into the regenerated
`AGENTS.md` (also from legacy `CLAUDE.md` scaffolds).

`.ai/` is versioned in its own git repo (`.ai/.git`) and excluded from the
host project via a `.gitignore` entry written by `init`. `init` makes the
first commit; afterwards the agent commits `.ai` changes itself (a protocol
rule in `AGENTS.md`, enforced by the Stop hook on the claude harness). The
`/framework-update` rescue backup stays out of that repo, as does `.ai/.current`, a
gitignored task cursor (active change id, modified files) the agent reads at
session start to resume work after a break, independent of session
compaction.
