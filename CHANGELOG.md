# Changelog

All notable changes to `cooking-skills`. Versions follow [semver](https://semver.org).

## [0.2.0] - 2026-12-09

### recipe-export (new)
- Exports Markdown recipes to an A4, cookbook-style PDF (pandoc + Typst, fonts embedded in Typst
  only, so the PDF looks the same on every computer) and to Word (`reference.docx` with named
  recipe styles), one recipe or a whole book with cover, table of contents with page numbers,
  running heads and optional section dividers per folder (`export_recipe.py single|book`).
- `recipe.lua` reads the recipe's structure (title, source, metadata card, ingredients with their
  quantities, steps, notes, pictures) for both formats, including older recipes with uppercase
  headings (`INGREDIENTES`, `ELABORACIÓN`), a loose `**NOTA:**` or no title.
- The templates were tuned with a maintainers' review loop, `references/template-gauntlet-prompt.md`:
  an art-director agent renders a hard corpus (`tests/fixtures/export/`), criticises it against 20
  criteria and adjusts the templates; a second agent checks the result without editing.
- Never overwrites a file without `--force`; never installs pandoc or Typst on its own.

### video-recipe
- At the end, offers a PDF or Word copy of the new recipe through recipe-export.

### Plugin
- `env_detect` reports pandoc and Typst (`recipe_export`); `cooking-config` knows the new skill;
  the permission hook lets `export_recipe.py check` run without a prompt.
- `selftest export` renders the corpus (PDF and Word, single and book) and checks text, accents,
  fonts, styles, contents and page breaks; new activation phrases and three behavioural cases.
- `run_live.py` copies a case's `files/` into the working folder and shows the judge the text of
  PDFs and the styles of .docx files.

## [0.1.1] - 2026-12-09

### video-recipe
- New error `blocked` (exit code 3) for IP blocks and geo restrictions, e.g. TikTok's "Your IP
  address is blocked from accessing this post", which used to be a generic `failed` (and a geo
  restriction an `unavailable`). The skill says it is not its fault and offers approved cookies or
  another network instead of retrying on its own. Documented in `references/sources.md`.

## [0.1.0] - 2026-12-09

### video-recipe
- First version, from a personal YouTube-only skill. Same five steps (collect, enrich, write,
  adversarial review by a second agent, fix) and the same writing rules: no invented quantities,
  doneness cues, 1-3 pictures only where they prevent a mistake, no video jargon.
- Any site supported by yt-dlp: `fetch_video.py probe` to explore a site, subtitles in json3, VTT
  or SRT, fallbacks for author and date, author comments on any site, carousels and photo posts.
  YouTube keeps the previous subtitle priority (manual > original speech recognition > platform
  translation) and gives the same transcript as before.
- Videos without subtitles: the audio is transcribed with the media-skills `transcribe` skill when
  available, else with a bundled faster-whisper script (`transcribe_audio.py`), after asking.
- Music-only videos are detected (few words per minute, or no speech) so the recipe comes from the
  description and the text on screen instead of recognition noise.
- Sites that need a login: browser cookies only with the user's explicit approval, per video or
  saved as `YTDLP_COOKIES_FROM_BROWSER`.
- Recipe language, units, style example and recipes folder are configuration (`cooking-config`).
- Recipe pages the description links to or names are read verbatim (not summarised), cited with
  their URL; every converted unit is listed with its original measure in Notes.
- `frames.py` replaces the inline shell commands for frames, contact sheet and stills (portable).

### repository
- Plugin layout, configuration tool, environment detection, read-only permission hook, offline
  `selftest` with fixtures, evals and privacy scan, following claude-media-skills.
- `evals/run_live.py` runs the behavioural cases with network access and a 3-vote LLM judge
  (`--regrade` re-judges saved traces), because the `claude plugin eval` sandbox cannot reach video
  sites; `evals/triggers/run_triggers.py` accepts `--plugin-dir`.
