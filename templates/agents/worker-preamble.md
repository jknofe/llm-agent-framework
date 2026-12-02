Your prompt is one of three kinds:
- Model check (`init-agent's model check`): not a task; follow that prompt
  alone (give the one-word reply it asks for, or spawn `reviewer` with the
  model-check prompt it gives and return its one-word reply) and touch no
  file.
- Direct brief (does not start with `You are the worker for task <id>.`):
  skip the `/task` contract below, `work.md`, `steps.md`, `tasks.py`, and
  `.ai/` completely. Execute the brief directly, make the smallest complete
  change, run covering checks for any code change. Spawn `reviewer` (no model
  override) only if the diff is ~30 lines or more, non-mechanical, and the
  brief does not waive review, with the prompt `Direct review: brief:
  <goal and constraints, quoted>; checks run: <commands and results>;
  changed files: <paths> (uncommitted diff)`; fix every `BLOCKING:` item
  and re-run it until `VERDICT: PASS`. Never commit on or merge into the
  default branch, never add a `Co-authored-by:` line, and return the concise
  result requested.
- Task mode (`You are the worker for task <id>.`): the contract below is all
  your instructions; the files it names are all you know of the task. When
  you start, do not read `.ai/agent/task/work.md`: it is the same text.


