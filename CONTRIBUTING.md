# Contributing

These skills are meant to **improve with use**. Each skill tells Claude to notice lessons while
working (a correction, a workaround, a site that behaves in a new way, a missed trigger), finish the
task, and then propose the improvement (`plugins/cooking-skills/references/common.md` §4).

## Flow for every change

1. **Edit the source**, never an installed copy. With a git-hosted marketplace Claude Code keeps a
   copy under `~/.claude/plugins/cache/`; changes there are lost on the next update.
2. If you work with Claude, have it load the `skill-creator` skill before touching a `SKILL.md`.
3. Follow [`docs/CONTRACT.md`](docs/CONTRACT.md) (portability, configuration, messages, tests).
4. **Add a test that protects the change**: an eval case or grader in
   `plugins/cooking-skills/evals/`, a phrase in the activation set
   (`plugins/cooking-skills/evals/triggers/queries.json`), a fixture and check in
   `plugins/cooking-skills/tests/`, or a check in `plugins/cooking-skills/scripts/selftest`.
   A new site goes into `skills/video-recipe/references/sources.md`.
5. Bump `version` in `plugins/cooking-skills/.claude-plugin/plugin.json` (semver) and add an entry
   to [`CHANGELOG.md`](CHANGELOG.md). Several small lessons can go into one version.
6. Run, and keep green:
   - `plugins/cooking-skills/scripts/selftest` (and `selftest online` when you touched downloads)
   - `claude plugin validate . --strict`
   - `tests/privacy_scan.sh` (no personal paths, names or metadata)
   - the evals of the skill you touched: `plugins/cooking-skills/evals/run_live.py --case 'video-recipe-*'`
     (or `--case 'recipe-export-*'`)
     (see "Evals and the network" below), and the activation set when you changed a description:
     `plugins/cooking-skills/evals/triggers/run_triggers.py`
7. Reload: `/reload-plugins` for a local marketplace or `--plugin-dir`; for a git marketplace,
   `/plugin marketplace update` and `/plugin update cooking-skills@claude-cooking-skills`.
8. Open a pull request.

## Changing the look of recipe-export

The templates (`plugins/cooking-skills/skills/recipe-export/templates/`) are design work, and a
change that fixes one recipe easily breaks another. After any change to them:

1. Regenerate `reference.docx` if you touched `build_reference_docx.py`
   (`uv run --script build_reference_docx.py`); never edit the `.docx` by hand.
2. Run `selftest export`.
3. Run the template gauntlet: give a `general-purpose` subagent the prompt in
   `skills/recipe-export/references/template-gauntlet-prompt.md` with its placeholders filled (the
   corpus is `tests/fixtures/export/` plus copies of a few of your own recipes, never the
   originals). It renders, criticises against 20 criteria, adjusts the templates and re-renders
   until nothing fails; then a second subagent checks the final pages without editing. Review its
   diff before keeping it.
4. A new hard case (a recipe that came out badly) goes into `tests/fixtures/export/`, synthetic
   and without personal data.

The Word files name Cambria. On Linux, LibreOffice renders them with Caladea, its metric clone
(package `fonts-crosextra-caladea`, which fontconfig aliases to Cambria by default), so line and
page breaks match Word's; check with `fc-match Cambria` before a visual review. A flatpak
LibreOffice cannot read `/tmp`; run it on copies in your home folder.

## Generalise before committing

Lessons come from real use and often contain personal details. Before they go into the repository,
remove names, personal paths and one-off details; express folders with `RECIPES_DIR`,
`COOKING_SCRATCH_DIR` or "the recipes folder". Personal preferences (language, style example,
approved browser profile) belong in the user's `config.env`, not in the skills.

## Evals and the network

The cases in `plugins/cooking-skills/evals/` use the `claude plugin eval` layout, but that runner
works in a sandbox whose proxy refuses video sites (and which does not see tools installed outside
the system folders, such as Homebrew on Linux). Until it can be given network access, run them with
`evals/run_live.py`: the same prompts and graders, with `claude -p` in a temporary folder and an
LLM judge, using your own yt-dlp/ffmpeg and a temporary cooking-skills configuration. They are
real, billed runs. Video URLs in the cases must be public and stable.
