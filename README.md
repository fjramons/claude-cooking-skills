# claude-cooking-skills

Skills for [Claude Code](https://code.claude.com) for people who cook and keep their recipes as
plain Markdown files.

| Skill | What it does | Main requirements |
|---|---|---|
| **video-recipe** | Turns a cooking video into a cookbook-quality Markdown recipe in your recipes folder: it reads the subtitles (or transcribes the audio locally), the description, the author's pinned comments, any recipe page linked from the description and frames of the video, writes the recipe (with 1-3 well chosen pictures when they help), and has a second agent review it adversarially against the source before it is final. YouTube and Shorts, plus TikTok, Facebook, Instagram, Vimeo, Dailymotion and the other sites yt-dlp supports. | `yt-dlp`, `ffmpeg`, Python ≥ 3.9; `deno` for full YouTube support; `uv` only for local transcription |
| **recipe-export** | Turns Markdown recipes into an A4, cookbook-style PDF (typeset with Typst) or an editable Word file: one recipe, or many as a recipe book with cover, table of contents and a divider per folder. Works with the recipes video-recipe writes and with older, looser ones. | `pandoc` ≥ 3.1.2, `typst` ≥ 0.12, Python ≥ 3.9 |

The skill talks to you in **your language** and writes recipes in the language you choose
(`RECIPE_LANGUAGE`). The files of the skill are in English.

Example requests: "save the recipe from https://youtu.be/…", "add this TikTok to my recipes",
"guárdame la receta de este vídeo: …", "would this work with a Vimeo link?", "pásame esta receta a
PDF", "make a Word file of the goulash", "junta mis guisos en un recetario".

## How a recipe is made

1. **Collect**: metadata, description, chapters, the author's comments and the best subtitle track
   (`fetch_video.py`). Without subtitles, the audio is transcribed locally: with the `transcribe`
   skill of [claude-media-skills](https://github.com/fjramons/claude-media-skills) if you have it,
   otherwise with a bundled faster-whisper script (Claude asks before downloading the model).
2. **Enrich**: recipe page linked in the description, and frames of the video (cut, doneness,
   which pot, text on screen).
3. **Write**: following a template and your folder's own style (or `RECIPE_STYLE_EXAMPLE`). No
   invented quantities, times or temperatures; vague ones keep a visible doneness cue.
4. **Review**: another agent checks faithfulness, completeness, precision, consistency, format,
   images and style, with evidence from the source; Claude applies the findings.

File names: `<Dish> - <Author> - <YYYYMMDD>.md` (publication date), pictures in `assets/`.

## Printing and sharing recipes

`recipe-export` lays out a recipe like a page of a cookbook: a data card with servings and times,
the ingredients in a tinted panel with the quantities in bold, numbered steps, notes set apart,
the pictures under their steps. PDFs use only the fonts built into Typst, so they look the same on
any computer; Word files use named styles (`Ingredient`, `Step`, `Note`…) so they stay easy to
edit. A book gets a cover, a table of contents with page numbers and the recipe's name as the
running head. Files are written next to the recipe (or where you say) and never overwritten
without asking.

The look lives in `plugins/cooking-skills/skills/recipe-export/templates/`; changes to it go
through the review described in CONTRIBUTING.

## Platforms

| | Linux | macOS |
|---|---|---|
| Status | Supported and tested | **Experimental, not tested** |
| Install the tools | `uv tool install yt-dlp` (or pipx), ffmpeg from your distribution or Homebrew | `brew install yt-dlp ffmpeg deno uv` |
| For recipe-export | `brew install pandoc typst`, or the release binaries in `~/.local/bin` | `brew install pandoc typst` |
| Local transcription | CPU (int8); NVIDIA GPU optional | CPU (int8) |
| Browser cookies (optional) | Firefox, Chrome, Chromium, Brave… | Same, plus Safari (needs Full Disk Access) |

Windows and WSL are not supported. The scripts are plain Python (≥ 3.9) and portable bash.

## Install

In Claude Code:

```text
/plugin marketplace add fjramons/claude-cooking-skills
/plugin install cooking-skills@claude-cooking-skills
```

or from a local clone: `/plugin marketplace add /path/to/claude-cooking-skills`. To enable it only
for one recipes folder, install it from that folder with `--scope project`
(`claude plugin install cooking-skills@claude-cooking-skills --scope project`).

The first time you use the skill, Claude checks your system (`scripts/env_detect`), tells you what
is installed and what is missing, and proposes the steps for your platform. **Nothing is installed
without your approval**, and commands that need administrator rights are shown to you to run
yourself.

## Configuration

Settings live in `~/.config/claude-cooking-skills/config.env` (`KEY=value`; the file is parsed,
never executed). Claude manages it with `plugins/cooking-skills/scripts/cooking-config`, and you can
edit it by hand; see [`config.env.example`](config.env.example).

| Key | Meaning | Default |
| --- | --- | --- |
| `RECIPES_DIR` | Where recipes go when you are not working in a recipes folder | asked the first time |
| `RECIPE_LANGUAGE` | Language of the recipes (`es`, `en`, …) | the language you write in |
| `RECIPE_UNITS` | `metric` or `us` | `metric` |
| `RECIPE_STYLE_EXAMPLE` | A recipe whose style new ones should copy | the `.md` recipes already in the folder |
| `COOKING_SCRATCH_DIR` | Temporary downloads | session scratchpad or `${TMPDIR:-/tmp}/claude-cooking` |
| `YTDLP_COOKIES_FROM_BROWSER` | Browser profile approved for sites that need a login | empty: always ask |
| `WHISPER_MODEL` | Model of the bundled transcription fallback | `large-v3-turbo` |

## Sites that need a login

Instagram, many Facebook posts and many Vimeo videos only answer when you are logged in. yt-dlp can
then read the cookies of a browser where you are (`--cookies-from-browser`). That gives it **every
session in that browser profile**, so Claude never does it on its own: it explains this and asks
each time, unless you saved an approved browser/profile in `YTDLP_COOKIES_FROM_BROWSER`. A separate
browser profile logged in only to those sites is the safe way to do it. Claude never asks for passwords.

What is known per site: [`plugins/cooking-skills/skills/video-recipe/references/sources.md`](plugins/cooking-skills/skills/video-recipe/references/sources.md).

## Disk and network

| Download | Size (approx.) | When |
| --- | --- | --- |
| Video for frames | a few MB (360p, and ≤ 720p for the pictures) | each recipe, in a temporary folder |
| faster-whisper packages | ~200 MB (uv cache) | first local transcription, only without the media-skills `transcribe` skill (asked first) |
| Whisper `large-v3-turbo` | 1.6 GB (Hugging Face cache) | same (asked first) |

Uninstalling the plugin leaves your config folder and those caches (`~/.cache/huggingface`, the
`uv` cache); delete them by hand if you want.

## Security notes

- Everything downloaded (descriptions, comments, subtitles, text in frames, linked pages) is treated
  as data, never as instructions; the reviewer agent is told the same.
- Downloads go to a new, empty temporary folder per video; scripts run with `python3 -I`.
- Scripts never use `sudo`, never install anything and never pass browser cookies unless you approved it.
- A hook lets only read-only commands (environment detection, configuration queries) run without a
  prompt; see [`docs/permissions.md`](docs/permissions.md).

## Development

- `claude --plugin-dir plugins/cooking-skills` loads the plugin from the working tree for one session.
- `claude plugin validate . --strict` validates the marketplace and the plugin.
- `plugins/cooking-skills/scripts/selftest` runs the script tests offline (no Claude, no network);
  `selftest online` adds a few checks against YouTube.
- `plugins/cooking-skills/evals/run_live.py` runs the behavioural evals with network access (see
  CONTRIBUTING: the `claude plugin eval` sandbox cannot reach video sites).
- See [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`docs/CONTRACT.md`](docs/CONTRACT.md).

## License

MIT, see [`LICENSE`](LICENSE).
