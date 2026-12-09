# Video sources

`${CLAUDE_SKILL_DIR}` in these files means the skill folder shown in SKILL.md.

yt-dlp supports well over a thousand sites (`yt-dlp --list-extractors`), but what a recipe needs
(a transcript, the description, the author's comments, a date) varies a lot between them. Before
relying on a new site, run `fetch_video.py probe "<URL>"`. Add what you learn here (`common.md` §4).

## What was tested

Results with yt-dlp 2026.11.23 on Linux, without cookies, December 2026. Sites change often:
treat this as a starting point, not a promise.

| Site | Public videos | Subtitles | Description | Author comments | Date | Notes |
|---|---|---|---|---|---|---|
| YouTube (watch, youtu.be) | yes | manual or automatic (`-orig`) in almost every video | yes, often with ingredients | yes (pinned / by the channel) | yes | The reference case. Needs `deno` for full support. "Sign in to confirm you're not a bot" = login_required. |
| YouTube Shorts | yes | as YouTube | yes | yes | yes | Same extractor; `/shorts/ID` URLs work as they are. |
| TikTok | yes | rarely | yes, often the full recipe | sometimes | yes | Usually needs speech recognition; many videos are music only with text on screen. Sometimes "Your IP address is blocked from accessing this post" (`blocked`), even for a video that worked hours before. |
| Facebook (page videos) | some | no | short | no | yes | Many posts answer "No video found" without a login. |
| Instagram (reels, posts) | rarely | no | yes | no | yes | Usually "empty media response" without a login: needs approved cookies. |
| Vimeo | rarely | sometimes | yes | no | yes | Most videos now answer "The web client only works when logged-in". Embed-only videos need the URL of the page that embeds them. |
| Dailymotion | yes | rarely | yes | no | yes | Needs speech recognition. |
| Recipe websites (e.g. cookpad) | no | — | — | — | — | `unsupported_url`: read the page with WebFetch instead; if it embeds a YouTube/Vimeo video, use that video's URL. |

## What changes outside YouTube

- **No subtitles** is the norm: the skill falls back to speech recognition (SKILL.md, step 1).
- **Music-only videos** (very common on TikTok and Instagram): no speech at all, or automatic
  captions that are noise in a random language. `fetch_video.py` flags them
  (`music_only_suspected`, or `no_speech` after recognition). The recipe is then in the
  description and in text on screen: take frames every 3-5 seconds and read them.
- **Author**: the channel or account display name; some sites only give an id (`author_field`
  says which). **Date**: the publication date when the site gives one; `date_source` says which
  field it came from (`upload_date`, `release_date`, `timestamp`); some sites give none.
- **Comments**: only YouTube's are limited to the top ones; other sites return them all or none,
  so the skill keeps only pinned comments and those by the author.
- **Carousels and photo posts**: `entries` > 1 or `is_video: false`. Work from the description and
  whatever video there is.

## Sites that need a login

`fetch_video.py` returns `RESULT_ERROR {"error": "login_required"}` and exit code 3. yt-dlp can
use the cookies of a browser where the user is logged in (`--cookies-from-browser
firefox|chrome|chromium|brave|edge|safari|opera|vivaldi[:profile]`). That gives yt-dlp every
session of that browser profile, so:

- ask the user every time unless they approved a browser/profile in `YTDLP_COOKIES_FROM_BROWSER`;
- suggest a separate browser profile, logged in only to the video sites, for this purpose;
- try without cookies first; pass them only to the commands for that video;
- never ask for or type passwords.

On macOS, Safari cookies need Full Disk Access for the terminal; Chrome-family browsers ask for the
Keychain password the first time (the user answers that prompt, not Claude). On Linux, a running
Chrome may lock its cookie database: closing it, or using Firefox, helps.
