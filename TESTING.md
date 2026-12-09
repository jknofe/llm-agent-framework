# Testing

How to validate a change to this framework. Two layers: fast mechanical checks
(run on every code change) and live agent-behavior cases (run for behavior changes
worth shipping). The generator renders templates, so the tests are "does it render,
does it run, does an agent behave" plus a property check over the templates
themselves.

## Layer 1: Mechanical checks (code changes, <1 min; docs only: check_templates alone)

0. **Template properties and unit suites**
   ```bash
   python3 tests/check_templates.py
   python3 tests/test_harness_switch.py
   python3 tests/test_tasks_table.py
   python3 tests/test_git_guard.py
   python3 tests/test_reviewer_guard.py
   python3 tests/test_settings.py
   python3 tests/test_claude_md.py
   python3 tests/test_models.py
   python3 tests/test_notes.py
   python3 tests/test_notes_link.py
   python3 tests/test_session_hook.py
   python3 tests/test_inject.py
   python3 tests/test_worker_contract.py
   python3 tests/test_opencode_config.py
   python3 tests/test_opencode_plugin.py
   python3 tests/test_context_watch.py
   ```
   The reviewer guard test feeds the Claude reviewer's hook allowed and
   blocked shell commands (bare, behind `rtk`, compound), checks that it
   fails open on unparsable input, and that the OpenCode reviewer's shell
   rules name the same list.
   The settings test scaffolds a claude project and checks that auto memory
   is off, that a user's own `autoMemoryEnabled` survives `-y`, and that
   OpenCode and Copilot get no such key.
   The CLAUDE.md test covers the `@AGENTS.md` import on the claude harness:
   absent, present without the import, present with it, re-init, the
   `--ensure-agents-import` flag, and that the file is never a recorded
   framework file.
   The notes test runs the notes freshness check of `tasks.py` (section 82)
   on temp projects: each flag, each deliberate silence, exit codes, the
   `/task list` line, and odd input (missing, binary, unreadable).
   The notes-link test (section 89) scaffolds claude and opencode projects:
   `tasks.py notes --link` creates, retargets and removes the symlinks of
   path-scoped leaves, is idempotent, leaves a leaf without frontmatter, a
   frontmatter it cannot trust, and a user's own files and links under
   `.claude/rules/` alone, adds one gitignore line, runs on init and
   re-init, does nothing on opencode, does not fail where symlinks cannot be
   made, and the freshness check flags a dead glob (every glob form), a
   missing or stale link and an untrusted frontmatter.
   The session-hook test runs the SessionStart hook script (section 83) as
   Claude Code does: hub under its header, silence for a stub, no hub or a
   worker, fail open on a broken or hung tool, the output under the 10,000
   character cap, and the claude-only wiring in the generated settings.
   The injection test checks the one `!`...`` command of `/framework-models`
   (section 84): argument-free, alone on its line, pre-approved on Claude,
   absent on Copilot, runs in a real scaffold with the roles unset (exit 0
   with `--exit-zero`) and set, and that `check_templates` rejects a stray
   or argument-carrying injection.
   The worker-contract test scaffolds each harness and checks that the
   Claude Code and OpenCode worker body holds all of `work.md` (section 85)
   with the model-check guard first, Copilot's is the pointer, the spawn
   prompt in `supervise.md` differs accordingly, step 1 reads three files in one
   turn, and a `model:` line survives a forced re-init once.
   The OpenCode config test checks `instructions` in the generated
   `opencode.json` (section 86): the hub by default, a user's entries and
   their order kept on a forced re-init, the hub added once, a bad value
   replaced, a user's other keys (a model, MCP servers) kept (section 87),
   and the update body's merge case.
   The plugin test runs the rendered OpenCode plugin under node against a fake
   host: a guarded command throws the script's reason, a dirty `.ai` gets one
   synthetic message and the next idle passes, a sub-agent is left alone. It
   skips without node. A fake host only proves the plugin against what we
   assume OpenCode does; the OpenCode smoke check in Layer 2 tests that
   assumption against the installed binary.
   The fourth runs the git guard hook on the commands it must block, bare
   and behind a proxy (`rtk gh ...`, `rtk run "<line>"`), and on read-only
   ones it must let through.
   The last one checks everything `tasks.py` promises, without an agent: the
   `/task list` table (live tasks only, sort order, emoji and legend, the
   flags, the resume pointer, no ANSI through a pipe) and the `/task`
   create-or-do resolver (every verdict, near-duplicates), `tick`
   (named items only, refuses a missing number, no "all"), and parallel
   tasks (own pointers, `claim` refusals, resume, the list marks). Agent behavior of
   `/task` is covered by [tests/task-commands.md](tests/task-commands.md),
   run after changing it.
   The harness-switch test scaffolds one harness, switches to another, and
   checks that the old command set is gone, that a user-added skill next to
   it is not, that retired files land in the backup, and that a switch is
   never silent.
   `check_templates.py` asserts no orphaned template, every declared slot
   filled, no `${...}` left in any rendered artifact, rendered tools parse
   as Python, rendered settings parse as JSON, no em dash in a template
   (CONCEPT.md section 8), the same command names on every harness, and
   AGENTS.md under 800 words before its generated section on every harness
   (CONCEPT.md sections 36, 72, 97, 105) with no leftover text describing retired
   pre-10.0 artifacts. `safe_substitute` leaves a mistyped slot in place
   silently, so the slot check is the only thing between a typo and a broken
   scaffold.
1. **Syntax**
   ```bash
   python3 -c "import ast; ast.parse(open('init_agent.py').read())"
   for f in agentgen/*.py; do python3 -c "import ast; ast.parse(open('$f').read())"; done
   ```
2. **Scaffold every harness** into a throwaway dir (init writes to CWD;
   never scaffold into this repo root):
   ```bash
   d=$(mktemp -d)
   for h in claude copilot opencode; do
     mkdir -p "$d/$h"
     ( cd "$d/$h" && python3 /path/to/init_agent.py \
         --name t --description d --harness $h -y >/dev/null )
   done
   ```
3. **Grep the rendered output** for your template change in every affected
   variant. A change that renders on only one harness is usually a bug.
4. **Referenced paths exist and run.** Any tool path a template mentions
   (e.g. `.ai/agent/tools/probe.py`) must exist in the scaffold and exit 0. A dangling path in a template is a silent break.
5. **Re-init preservation:** scaffold, hand-edit a KB node / notes.md / the
   `GENERATED:project-context` section, re-run init, confirm the report says
   `preserved` and nothing reverted to a stub.
6. **Update plumbing** (after any change to the file set or the stamp):
   `--emit-reference` renders into an empty dir with no git side effects,
   `--detect` prints the stamp for a stamped scaffold and the inspected
   fallback for one without, and every path in `framework_files` exists in
   the scaffold that recorded it. Retiring a file means removing its
   `write()` call: verify the old scaffold's `framework_files` still lists it
   so `/framework-update` can delete it.
7. **Byte-identity** (after any refactor that must not change output):
   capture all three rendered variants before the change, re-render after, and
   require an empty diff. This is the only cheap guard against silent
   corruption when moving content between templates and code; it caught two
   real defects during the v5.17 restructuring that reading the diff did not.
8. **Leakage sweep** (after changing normative text): grep the scaffolds for
   terms specific to any test target (satty, debian, cargo deb, angular,
   sqlite-utils, bats, ros, nav2, navigation2, colcon, ...). Generated
   artifacts must stay ecosystem-neutral; named linters are allowed only as
   diverse example lists.

## Layer 2: Agent behavior (behavior changes)

Run the affected cases of [tests/task-commands.md](tests/task-commands.md)
live on the pinned target repository, before and after the change. It covers
`/task create`, `/task do`, `/task list` and the create-or-do resolver, each
case with its prompt, pass criteria and the command that decides it. A FAIL that comes from
the skill text gets a template fix, a CONCEPT.md version entry citing the
case, and a rerun of that case before the commit.

Judge a run from the task files, the `.ai` git log and the session
transcript, never from the agent's own summary.

### OpenCode compaction smoke check (any change to the OpenCode plugin)

The plugin depends on details of the installed OpenCode that a fake host
cannot vouch for: the compaction hook, the `session.compaction.ended` event,
instruction entries and the headings of a summary (15.5's `Goal` against the
host's `Objective` passed every fake-host test). Run this once per plugin
change and once per OpenCode upgrade, on the OpenCode you actually use. It
costs two or three calls on a small model.

```bash
d=$(mktemp -d) && cd "$d" && git init -q
python3 <framework>/init_agent.py --name smoke --description smoke \
  --harness opencode -y --no-test
opencode run --format json -m <small-model> \
  "Create notes.txt with one line 'smoke' and stop." > run.jsonl
sid=$(jq -r '.sessionID // empty' run.jsonl | head -1)
opencode api post "/api/session/$sid/compact" --data '{}'
sleep 60   # compaction is asynchronous; it ends with session.compaction.ended
cat "$(git -C .ai rev-parse --path-format=absolute --git-path llm-agent-compaction.jsonl)"
opencode session export "$sid" | jq -r '.messages[] | select(.type=="compaction") | .summary'
opencode api get "/api/experimental/session/$sid/instructions/entries"
```

Pass when all hold:
- the log has a `started` and an `ended` record for the session, and
  `ended.validation.semantics` is `not_checked` (the framework's policy was
  recognized; `custom_policy_not_checked` means it was not);
- each `validation` flag matches the summary as you read it (a `false` flag
  on a section that is there is a validator bug);
- the entries hold `llm-agent-recovery` with the exact search line;
- across projects (the service shares one plugin instance per project): scaffold
  a second project, run one short call in it before the compaction, and after it
  that project's log holds no record of the first project's session and its
  `.../instructions/entries` for its own session holds no `llm-agent` entry.

A small model may leave out the recovery line or a section; the
`llm-agent-recovery` entry supplies the line regardless. Record the
OpenCode version that passed in CONCEPT.md's current section.

**Live 150k idle check (2026-12-09, OpenCode 2.4.4, framework `13ce5fc`).**
In a clean, disposable Project A project copy, a root session was driven in a
visible Herdr tab through two planned-but-unstarted task records and read-only
analysis. No `/compact` was issued for this checkpoint. The last assistant
request measured 151,533 input plus cache tokens. The plugin log recorded
`threshold_crossed`, `eligible`, `request_start`, `request_admitted`, `started`
and `ended` with the same request ID and `source: framework`. The checkpoint
used `github-copilot/gpt-6.1-terra`, completed in 10.3 seconds, and carried
the latest objective, both tasks' planned status and the recovery reference.
The next request used 23,414 input plus cache tokens. This checks one safe-idle
root trigger and handoff, not the 85% native fallback, workers, a full Project A
production transcript or net billing savings. The copy's older TUI alert was
not updated, so this run does not check the alert. Detailed evidence is in the
private project notes, `.ai/notes/opencode-setup.md`, and the copy's Git-metadata
compaction log; neither is part of the framework repository.

Retired benchmarks live in git history: `benchmarks/` at commit `3fe749a` and
`tests/harness-bench/` (`tests/harness-benchmark.md`) at commit `6bd2e92`.
Their results are summarized in CONCEPT.md Part II.
