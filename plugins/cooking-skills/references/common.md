# Shared rules for the cooking-skills skills

Every skill in this plugin follows these rules. Each SKILL.md points here; read the section you
need when it applies. `${CLAUDE_PLUGIN_ROOT}` below is the plugin folder (already expanded when
this file is shown through a skill; otherwise it is two folders above the skill folder).

## 1. Language

- Answer in the user's language, whatever language this file or the scripts use.
- Scripts print short English messages or JSON (`RESULT_OK {…}`, `RESULT_ERROR {…}`, `STATUS …`).
  **Never paste them to the user as they are**: relay what matters, translated.
- Recipes are written in `RECIPE_LANGUAGE`, or in the user's language when it is empty.

## 2. Configuration

Settings live in `config.env`, managed only through `${CLAUDE_PLUGIN_ROOT}/scripts/cooking-config`
(`path`, `show`, `get`, `set`, `unset`). The file is parsed, never executed; unknown keys are refused.

| Key | Meaning | Default |
|---|---|---|
| `RECIPES_DIR` | Where recipes go when the session folder is not a recipes folder | *(ask once)* |
| `RECIPE_LANGUAGE` | Language of the recipes (ISO 639-1) | the user's language |
| `RECIPE_UNITS` | `metric` or `us` | `metric` |
| `RECIPE_STYLE_EXAMPLE` | A recipe whose style new ones copy | the folder's `.md` recipes |
| `COOKING_SCRATCH_DIR` | Downloads, frames, audio | session scratchpad, else `${TMPDIR:-/tmp}/claude-cooking` |
| `YTDLP_COOKIES_FROM_BROWSER` | `browser[:profile]` the user approved for sites that need a login | *(empty = ask every time)* |
| `WHISPER_MODEL` | Model of the bundled transcription fallback | `large-v3-turbo` |
| `ACCEPTED_LIMITATIONS_<SKILL>` | What the user agreed to run without, e.g. `no-ffmpeg` | *(empty)* |
| `SETUP_DONE_<SKILL>` | Date the first-run setup finished | *(empty = first run)* |

User preferences (folders, language, a favourite style example, the approved browser profile) are
configuration: store them with `cooking-config set`, never in the skill files.

## 3. First-run setup

Run it when `cooking-config setup-status <skill>` prints `pending`, or when a script reports that a
tool is missing.

**Quick path:** if `"${CLAUDE_PLUGIN_ROOT}/scripts/env_detect"` ends with `STATUS ok`, tell the user
in one line what was found (e.g. "yt-dlp 2026.11.23, ffmpeg 8 and uv available"), run
`cooking-config setup-done <skill>` and carry on. Optional extras that are installed on demand
(the transcription model) are not limitations.

Full steps, when something is missing:

1. Tell the user, in their language, what is there and what is missing, and what each tool is for:
   `yt-dlp` (required: metadata, subtitles, downloads), `ffmpeg`/`ffprobe` (frames and audio),
   `uv` (only for the bundled transcription fallback), a JavaScript runtime such as `deno` (recent
   yt-dlp versions use it for YouTube; without it some videos fail or give fewer formats).
   For `recipe-export`, only `pandoc` (≥ 3.1.2) and `typst` (≥ 0.12) matter (`env_detect` shows
   them as `recipe_export`; `export_recipe.py check` tests the versions).
2. Propose only the steps that fit their platform, and **ask before installing anything**:
   - macOS (Homebrew): `brew install yt-dlp ffmpeg deno uv`.
     For recipe-export: `brew install pandoc typst` (also Homebrew on Linux).
   - Linux without administrator rights, recipe-export: pandoc's release tarball unpacked into
     `~/.local` (distribution packages are often older than 3.1.2), and Typst with
     `cargo install --locked typst-cli` or its release binary in `~/.local/bin`.
   - Linux without administrator rights: `uv tool install yt-dlp` or `pipx install yt-dlp`
     (distribution packages of yt-dlp are often months old), the official `uv` installer
     (`curl -LsSf https://astral.sh/uv/install.sh | sh`), and Homebrew on Linux if the user has it.
   - Linux packages that need `sudo` (`apt/dnf/pacman install ffmpeg`): never run them and never
     try to work around `sudo`. Give the user the exact commands, one per line, with a sentence on
     what each does and how to check afterwards (run `env_detect` again).
3. `env_detect` marks yt-dlp as `stale` after about 60 days. Sites change often and an old yt-dlp
   is the first suspect when an extractor fails: offer to update it with the same tool that
   installed it (`brew upgrade yt-dlp`, `uv tool upgrade yt-dlp`, `pipx upgrade yt-dlp`,
   `yt-dlp -U` for the standalone binary). Ask first.
4. If something cannot be installed, explain what stays limited (no ffmpeg: no frames and no
   transcription of videos without subtitles) and **ask whether to continue that way**.
5. Record it: `cooking-config setup-done <skill> "<comma list of accepted limitations>"`.
   `cooking-config reset <skill>` forgets it.

Downloads over about 500 MB (a transcription model): say roughly how much and ask first.

## 4. Improving the skills as you use them

These skills are meant to get better with use. A **lesson** is any of: the user corrected you or
the result; an error you had to work around, and how; a site that behaved in a new way (worked,
needed a login, gave no subtitles); a step you had to repeat or a script you wrote by hand that the
skill could provide; a request that should have triggered the skill and did not, or the other way round.

1. **Finish the user's task first.** Never interrupt it and never change the skill silently.
2. At the end, tell the user in one line and propose the improvement.
3. If they say "not now", append it to the lessons inbox (`cooking-config learnings-path`;
   Markdown, one entry per lesson: date, skill, what happened, proposed change). Mention pending
   entries for a skill once, the next time it is used.
4. If they accept, the change goes to the plugin's source (see `CONTRIBUTING.md` in the
   repository) together with a test that protects it, generalised first: no personal paths,
   names or one-off details.
