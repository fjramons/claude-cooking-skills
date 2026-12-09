# Permissions

## What the plugin approves by itself

`plugins/cooking-skills/hooks/permissions.py` is a `PreToolUse` hook. It auto-approves only these
exact, single, read-only commands (no `;`, `&&`, pipes, redirections or substitutions), and only
when the script path resolves to this plugin's own copy:

| Command | Why it is safe |
|---|---|
| `…/scripts/env_detect [tool]` | Looks for yt-dlp, ffmpeg, uv… and prints versions |
| `…/scripts/cooking-config path\|show\|get\|setup-status\|learnings-path` | Reads the configuration |
| `python3 -I …/skills/recipe-export/scripts/export_recipe.py check` | Prints the pandoc and Typst versions |

For anything else the hook gives no decision, so Claude Code asks as usual: `fetch_video.py`
(it contacts the video site), `frames.py`, `transcribe_audio.py` (it may download packages and a
model), `export_recipe.py single|book` (it writes files), configuration changes, installs. Your own `deny` and `ask` rules always win over the hook.

## Optional rules you may add

If you make many recipes, you can allow the download scripts in `~/.claude/settings.json` (or in
the recipes folder's `.claude/settings.json`). The plugin path depends on how you installed it, so
use a wildcard:

```json
{
  "permissions": {
    "allow": [
      "Bash(python3 -I */cooking-skills/skills/video-recipe/scripts/fetch_video.py *)",
      "Bash(python3 -I */cooking-skills/skills/video-recipe/scripts/frames.py *)",
      "Bash(python3 -I */cooking-skills/skills/recipe-export/scripts/export_recipe.py *)"
    ],
    "ask": [
      "Bash(*--cookies-from-browser*)"
    ]
  }
}
```

Keep the `ask` rule for `--cookies-from-browser`: it is the last line of defence for your browser
sessions.
