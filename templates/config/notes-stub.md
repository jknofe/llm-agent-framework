# Project Notes

<!-- Running memory for the agent: durable decisions, gotchas, domain
terms, unwritten rules, operational runbooks (validation loops, CI
quirks, merge-order rules), and pointers to related repos/paths this
project depends on (e.g. a sibling repo's venv used for tests, prior-art
to mirror). Write short entries and replace superseded ones.
Build/test/lint commands and project rules live in the AGENTS.md
project-requirements section (/explore writes it). Do not duplicate
them here.
The test for what belongs in this file: the repository cannot state it
itself. A summary of code you just read fails that test and is not
written down anywhere; the code is the source of truth for structure,
and it is read on demand.
Keep project-wide rules and one-line topic links here. When the hub changes,
run `python3 .ai/agent/tools/tasks.py notes`. If it warns about size, move
topic details into linked leaves under .ai/notes/. Read the hub first and
open only the leaves a task needs.
A gotcha that concerns one directory or file pattern goes in a leaf that
starts with a frontmatter of quoted globs (a `---` line, `paths:`, one
`  - "src/api/**"` line per glob, a `---` line); the hub keeps its
one-line pointer to it, and never carries a frontmatter itself. After
writing or changing such a leaf, run
`python3 .ai/agent/tools/tasks.py notes --link`: where the harness loads a
leaf only when a matching file is read (Claude Code) it links it for that,
elsewhere it says there is nothing to do and the leaf is read on demand. -->
