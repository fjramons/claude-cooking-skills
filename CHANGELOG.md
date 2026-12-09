# Changelog

All notable changes to `cooking-skills`. Versions follow [semver](https://semver.org).

## [0.2.2] - 2026-12-09

### recipe-export
- A recipe without an ingredients or steps heading is still exported as it is, but the result's
  `warnings` now say so (naming the recipe, in PDF and Word), and the skill tells the user and
  offers to add the heading to the `.md`.
- Section headings are also read by their first or last word when they are short: "Instrucciones
  de elaboración" is the steps (it was printed as a plain section), "Notas de elaboración" the
  notes; "instrucciones" joins the step headings.
- Word: a title of four or more words keeps a short last word with the one before it, so it no
  longer sits alone on the second line ("Roast chicken with lemon / and thyme").
- Word: no direct formatting left in the folio and the data card: the folio uses the reference's
  "Footer" style and the cells take their alignment from "Recipe Meta". The header and footer
  styles carry Word's built-in names (`header`, `footer`) and the ids the running head and the
  folio refer to (`Header`, `Footer`); before, their ids were lower case and did not match.
- Tests: the eval case `recipe-export-missing-sections`; a new fixture (Empanada gallega) with
  headings named that way (two "Ingredientes de…" panels, "Instrucciones de elaboración",
  "Notas de elaboración"); `selftest export` checks the warning, the heading words, the title's
  last word and the styles without direct formatting.

## [0.2.1] - 2026-12-09

### recipe-export
- Word: the metadata is a data card like the PDF's (a table with the label over each value,
  thin accent rules, columns sized by their content) instead of a run-on line.
- Word: Cambria (with Caladea, its metric clone on Linux, as the alternative) replaces Georgia,
  whose old-style figures took the weight off the quantities. It is there wherever Word is, and
  Linux puts Caladea in its place with nothing to configure, so lines and pages break alike.
- Word: ingredient groups (`### Para el caldo` or a `Verduras:` item) become group titles over
  first-level ingredients, and step sub-bullets become small grey notes behind a dash, as in the
  PDF; no second-level "o" bullets remain.
- Word books: recipes are always level 2 of the contents and sections level 1, set in tracked
  small caps in the accent; section dividers start their page through their style (no manual
  break) and give Word's navigation pane a section > recipe outline.
- Word books: the cover and contents sit in a first section without page numbers and the body is
  numbered from 1, as in the PDF; a single recipe is numbered from its first page.
- Word: a numeric range ("3–4 minutos") no longer breaks after its dash, and an emoji removed from
  a title leaves no double space.
- Word books: section dividers print no folio, as in the PDF; recipes and their own sections nest
  under the dividers in Word's navigation pane.
- Word: bullets and step numbers in the accent, as in the PDF; the ingredients panel has an inner
  margin left of the bullets; a one-letter word ("y", "o") never ends a line of a title.
- PDF: a fraction leading a quantity ("¼ de gallina") is set a little larger
  (`qty-fraction-scale`), so it weighs as much as a full figure in bold.
- Books: the first recipe is page 1 in both formats (with sections the first divider, which
  prints no folio, is page 0); the PDF contents no longer put an invisible word joiner (U+2060)
  before the page numbers.
- Word: the data card keeps each label right over its value (one row); a metadata value, like a
  title, never ends a line with a one-letter word ("calor arriba y / abajo"); recipes are indented
  under their section in the contents; a loose `**NOTA:**` aligns with the listed notes; a date in
  italics stays italic in the source line; the ingredients panel starts at the margin.
- Word: a picture's description is its caption, no longer the file's local path (which a shared
  .docx carried, and screen readers read out).
- Word: a step's text stays on the page of its notes and photo, and a step note's later lines
  hang after its dash.
- Word: the data card's columns take the width their content wants while the card fits the
  line; only then are the longest values capped. The source's lines (video, recipe, date) are
  one paragraph, together as in the PDF. In a book without sections the contents entries start
  at the margin.
- Word books: the contents field takes its entries from TC fields in each divider and recipe
  title (`TOC \f \l "1-2"`) instead of a style list, whose separator follows the reader's locale
  (";" in a Spanish Word would have rebuilt it empty). A divider has the PDF's short accent rule
  under its name; the cover's subtitle is no longer letter-spaced; a link in the source line is
  italic like the rest of it. Once Word updates the contents, sections show no page number
  (`\n "1-1"`), as in the PDF; the contents styles carry Word's built-in names (`toc 1`,
  `toc 2`), and no blank line opens the contents.
- A ratio such as "1-2-3" keeps its hyphens (only a pair of numbers is a range, set with an en
  dash); in Word "≈ 270 g" no longer breaks after the sign.
- Word: an ingredient's sub-bullet reads "– remark" with its dash at the ingredient's text, as in
  the PDF, and the panel's tint stays unbroken beside it.
- Word books: every divider and every recipe is its own Word section (no manual page breaks), so
  a recipe's later pages carry its title as running head (a STYLEREF field in the reference's
  "Header" style), and neither its first page, the dividers, the cover nor the contents do.
- PDF: the two ingredient columns are cut between groups unless that costs more than six lines of
  imbalance (`group-split-penalty`), and there is more air between ingredients than between the
  lines of one wrapped ingredient.
- Test corpus: the Bizcocho fixture has a `Para el glaseado:` group; `selftest export` checks the
  data card, groups, step notes, the Word font, whole groups in the PDF columns and book folios.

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
