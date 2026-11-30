---
name: worker
description: ${desc}
maxTurns: ${max_turns}
hooks:
  PreToolUse:
    - matcher: "Agent"
      hooks:
        - type: command
          command: 'python3 "${project_dir}/.claude/hooks/reviewer_guard.py"'
---
${body}
