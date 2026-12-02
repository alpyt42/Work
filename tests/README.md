# tests/

Tests of the scripts in `tools/`, with no remote service or private data, on temporary `Work/` workspaces: `uv run --with pytest --with markdown-it-py --with tzdata pytest tests/` from the `Work/` root (`tzdata` gives Python a time zone database on Windows, which has none of its own). The interface tests only open an ephemeral port on `127.0.0.1`.

Fictitious names only in tests and fixtures (`acme`, `globex`, `initech`, `brain-acme`…): see the rule in [`AGENTS.md`](../AGENTS.md), « Keep repository boundaries ».

- `test_check_links.py` — brain link check (including links to another brain and the ignored templates of `skills/<name>/assets/`) and `check-links.sh` on several brains.
- `test_gitignore.py` — ignore rules of the root: hidden local files of `tools/` and the `priorities/` exports are never tracked.
- `test_claude_bash_guard.py` — the Claude Code hook: direct `python` refused, nothing deleted or moved out of `artifacts/` (except into `artifacts/archive/`), no Git hook bypass.
- `test_claude_session_start.py` — the SessionStart hook run for real on a temporary Work: short state, local Git only, setup block and session context block after it, both dropped when failing or too slow, never fails.
- `test_session_project.py` — `session_project.py`: slugs, sidebar section read from a fake desktop prefs file, `WORK_PROJECT` precedence, matching of a name to a project, client or brain on a fake map, and the `Session context` text.
- `test_preflight_push.py` — checks before a push (identity origin, `GIT_SSH*`, `brain.json` boundary, SSH account with a stub, fast-forward) and the `pre-push` hook through real pushes to a local bare remote.
- `test_client_repos.py` — catalog and cloning of client repositories.
- `test_brain_state.py` — list of the brains (scope, description), merge of the states across brains, and `map` (projects, pages, registers, counts, archived, JSON keys).
- `test_brain_state_extras.py` — `brain-state.py`: transcript names in NFC and NFD, `transcripts --set` and `--preview`, `section` on the Markdown files of `kit/`, `find --fuzzy` and the suggestions after a `no match`.
- `test_source.py` — `source.py`: minutes checks (duration parsing, word caps, summary and key points, sections and their order, tags, index line) and `index add` (both index styles, date and time order, dry run, creation from the template, refusals).
- `test_new_brain.py` — creation of a blank brain from `kit/brain/seed/`, its boundary (`.data/brain.json`), its `.gitignore` (local caches and `.data/local-paths.json` ignored), its local `.data/local-paths.json` copied from the template, its Git hooks (absent with `--no-git`) and the rule of `skills/README.md` for finding the Work root.
- `test_tasks_web_new_brain.py` — `POST /api/brains` of the local app: write guards, validation, conflicts, and a real creation (repository, Git hooks, boundary) in a temporary Work.
- `test_brain_boundaries.py` — boundaries between brains: client names of another brain (`check-no-client.py`), the `brain-pre-commit` hook and the **New action** form; in Work, the names of every brain and the employer name, and the `work-pre-commit` hook.
- `test_action.py`, `test_action_board.py`, `test_decision.py` — registers, views and transitions of actions and decisions, and the link targets given from the brain or Work root, rewritten relative to the register.
- `test_timeline.py` — timeline entries at their date, past months rolled into `journal/YYYY-MM.md` (link correction, previous-months line, English wording written while the earlier French one is still read, idempotence) and the current-state block.
- `test_migrate_english.py` — conversion of a brain from the French format to the English structure (`migrate-english.py`): register labels, headings, front matter, header labels, tags and boilerplate lines; content untouched, idempotent.
- `test_tasks_web.py` — local interface, API, document search and the Sync view (saving and sending on scratch brains with local bare remotes and the real hooks).
- `test_tasks_web_install.py` — installation of the local app on macOS, Windows and Linux (`install-app.py`: the generated `.app`, Start Menu shortcut and `.desktop` entry, dry run, uninstall, the artifacts folder never overwritten) and its cross-platform launcher (`launch.py`).
- `test_setup.py` — the setup checklist (`setup.py status`, `set`, `default`): where each answer is written, defaults, items without default, owner actions, a missing `local-paths.json` created from its template and one still tracked by Git.
- `test_machine_doctor.py` — machine diagnosis: brains, a missing or Git-tracked `local-paths.json`, skill configuration, links and orphan folders of `.agents/skills/`, boundary of each brain.
- `test_work_config.py` — layers of the skill configuration (defaults, brains, local), the default brain (`defaultBrain`, `default-brain`), lock, `adopt`, fingerprint.
- `test_link_skills.py` — `link-skills.sh` and `sync-house-skills.py`: links and copies of skills from several brains, third-party skills (setting aside and re-enabling), cleanup, migration from the old organization.
