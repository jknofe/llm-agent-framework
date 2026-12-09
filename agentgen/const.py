"""Shared constants: paths, markers, and the skill roster.

Split out so `content` (which renders) and `scaffold` (which writes) can both
import them without importing each other.
"""

from datetime import date

TODAY = date.today().isoformat()

FRAMEWORK_VERSION = "15.7"

FRAMEWORK_JSON = ".ai/agent/framework.json"

# OpenCode compaction (CONCEPT.md sections 110 and 112). OpenCode's own
# trigger and its one overflow recovery stay on (`auto`); the framework's idle
# trigger compacts earlier at a task boundary. A short verbatim tail keeps the
# latest exact details beside the summary. 15.4/15.5 wrote the legacy block,
# which still counts as the framework's and is replaced on re-init and update.
OPENCODE_COMPACTION = {"auto": True, "background": False,
                       "keep": {"tokens": 10000}}
OPENCODE_COMPACTION_LEGACY = {"auto": False, "background": False,
                              "keep": {"tokens": 0}}

TOOLS_DIR = ".ai/agent/tools"

# /task's Create and Do bodies, read on demand by the dispatching skill
# (CONCEPT.md section 42): one harness-neutral copy beside the tools, so
# `/task list` loads only the dispatcher.
TASK_DIR = ".ai/agent/task"

# The `instructions` entry that puts the notes hub in every OpenCode session
# (CONCEPT.md section 86), relative to the project root.
NOTES_INSTRUCTION = ".ai/notes.md"

# OpenCode defaults `experimental.subagent_depth` to 1, which blocks a sub-agent
# from starting another; 2 lets `worker` spawn `reviewer` (CONCEPT.md section
# 101). Role permissions still deny `subagent` everywhere else.
OPENCODE_SUBAGENT_DEPTH = 2

# The one line a Claude Code project's CLAUDE.md must hold for AGENTS.md to
# load in every case (CONCEPT.md section 81).
AGENTS_IMPORT = "@AGENTS.md"

GEN_BEGIN = ("<!-- BEGIN GENERATED:project-context "
             "(source: /explore, requirements only, max 300 tokens) -->")

GEN_END = "<!-- END GENERATED:project-context -->"

# Three commands (CONCEPT.md sections 38, 39 and 41). /tidy-up, /import-kb and
# /import-agent were retired in v7.0: a hygiene sweep serves neither pillar,
# the KB profile they imported into is gone, and converting an existing setup
# is a plain request to the agent now that the scaffold is six files. 8.0
# replaced /spec and /build with the typed task path: most of a working day
# is investigating, bug hunting and testing, not only changing code. 9.0
# folded /task-create, /task-do and /task-list-all into one /task whose
# create-or-do decision is made by `tasks.py resolve`, not by the agent.
# 12.0 added /framework-models: it shows the models of /task do's worker and
# reviewer and prints the command that sets them (CONCEPT.md section 62).
SKILLS = ["explore", "task", "framework-models", "framework-update"]

# Claude Code `effort` frontmatter per skill (CONCEPT.md section 42). It
# overrides the session level only for the turn that invokes the skill, so
# the direct path keeps the user's own /effort default. Claude only: no
# equivalent is documented for copilot.
SKILL_EFFORT = {"explore": "medium", "task": "medium",
                "framework-models": "low", "framework-update": "high"}

# Claude Code `allowed-tools` per skill: the script a skill's injected command
# runs, pre-approved for the turn (CONCEPT.md section 84), so a project whose
# permission list lacks it does not abort the invocation.
SKILL_ALLOWED_TOOLS = {"framework-models": "tasks.py"}

# The harnesses this generator renders.
HARNESSES = ["claude", "copilot", "opencode"]
# Each harness's tool for asking the user a question in a dialog (CONCEPT.md
# section 76). Claude Code's and Copilot's own prompts push theirs; OpenCode's
# does not, so AGENTS.md names it.
ASK_TOOL = {"claude": "AskUserQuestion", "copilot": "ask_user",
            "opencode": "question"}

COPILOT_HOOKS_DIR = ".github/hooks"

OPENCODE_DIR = ".opencode"

# Where a harness switch parks the entry files of the harness it replaces.
# Inside `.ai` so it travels with the scaffold, gitignored there because it is
# a rescue snapshot rather than history.
HARNESS_BACKUP_DIR = ".ai/agent/.harness-backup"

# The directories and files each harness owns as its command entry points.
# Used to report what a switch left behind: anything still sitting there that
# the version stamp did not record is the user's own, not the framework's.
HARNESS_ENTRY_PATHS = {
    "claude": [".claude", "CLAUDE.md"],
    "copilot": [".github/prompts", ".github/agents", COPILOT_HOOKS_DIR],
    # Not all of .opencode: a user's own config can sit beside these.
    "opencode": [f"{OPENCODE_DIR}/commands", f"{OPENCODE_DIR}/agents",
                 f"{OPENCODE_DIR}/plugins", f"{OPENCODE_DIR}/hooks",
                 f"{OPENCODE_DIR}/opencode.json"],
}

# The sub-agents and where each harness keeps their agent files: the two of
# /task do, and the `updater` /framework-update hands the update to
# (CONCEPT.md section 64). The model of a role is the `model:` line of its
# file and nothing else (section 59); `tasks.py models` carries a copy of
# these paths, and a test keeps the two equal. /task do needs TASK_ROLES; an
# updater without a model only means the update runs inline.
ROLES = ("worker", "reviewer", "updater")
TASK_ROLES = ("worker", "reviewer")
# Turn limit of each role: `maxTurns` on Claude Code, `steps` on OpenCode
# (CONCEPT.md section 78). A tripwire against a tool-call loop, not a budget.
# The shell the reviewer may use, all of it read-only (CONCEPT.md section 79).
# OpenCode's reviewer rules are written from this list; the Claude hook
# templates/hooks/reviewer_guard.py carries a copy and a test keeps them equal.
REVIEWER_SHELL = ["git diff", "git show", "git log", "git status", "grep",
                  "rg", "cat", "ls", "head", "tail", "wc", "gh pr view",
                  "gh pr diff", "gh pr checks", "gh run view"]
ROLE_TURNS = {"worker": 200, "reviewer": 50, "updater": 100}
AGENT_FILES = {
    "claude": {"worker": ".claude/agents/worker.md",
               "reviewer": ".claude/agents/reviewer.md",
               "updater": ".claude/agents/updater.md"},
    "copilot": {"worker": ".github/agents/worker.agent.md",
                "reviewer": ".github/agents/reviewer.agent.md",
                "updater": ".github/agents/updater.agent.md"},
    "opencode": {"worker": f"{OPENCODE_DIR}/agents/worker.md",
                 "reviewer": f"{OPENCODE_DIR}/agents/reviewer.md",
                 "updater": f"{OPENCODE_DIR}/agents/updater.md"},
}

# Where each harness keeps the /framework-update command file, which the
# updater reads as its contract.
UPDATE_FILES = {
    "claude": ".claude/skills/framework-update/SKILL.md",
    "copilot": ".github/prompts/framework-update.prompt.md",
    "opencode": f"{OPENCODE_DIR}/commands/framework-update.md",
}

# A command name that collides with a harness built-in is renamed on every
# harness, not just the one that reserves it (CONCEPT.md sections 34 and 35).
# Hermes reserved /update, so this framework ships /framework-update
# everywhere; the name stayed when hermes support was dropped (10.0), since
# renaming it would break every existing project. There is deliberately no per-harness name table any more: one
# command, one name, so every document can name a command without asking
# where it is being read.

# Bodies composed in Python because they vary on harness beyond slot filling.
# Their descriptions live here because they have no template frontmatter.
_SKILL_DESCRIPTIONS = {
    "framework-update": ("Update this scaffold to the current framework "
                         "version: merge the framework files, migrate notes "
                         "and specs, never re-explore"),
}

ARG_HINTS = {
    "explore": "[focus]",
    "task": "[create|do|list|tree] <id> [title...|inline]",
    "framework-models": "[worker=<model>] [reviewer=<model>] "
                        "[updater=<model>]",
    "framework-update": "[dry-run] [inline]",
}
