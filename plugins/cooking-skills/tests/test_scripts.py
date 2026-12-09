#!/usr/bin/env python3
"""Offline tests of the video-recipe scripts (no network, no Claude). Called by scripts/selftest.

  python3 -I test_scripts.py TMPDIR

Prints "PASS name" / "FAIL name: detail" lines; exit 1 on any failure.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures"
SCRIPTS = HERE.parent / "skills" / "video-recipe" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import fetch_video as fv  # noqa: E402

TMP = Path(sys.argv[1])
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"PASS {name}")
    else:
        fails += 1
        print(f"FAIL {name}: {detail}")


def fetch(fixture, outname, language="es"):
    out = TMP / outname
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "fetch_video.py"), "fetch", "offline", str(out),
                        "--language", language, "--info-json", str(FIX / fixture)],
                       capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    res = json.loads(last.split(" ", 1)[1]) if last.startswith("RESULT_OK ") else {}
    md = (out / "transcript.md").read_text(encoding="utf-8") if (out / "transcript.md").is_file() else ""
    return r.returncode, res, md, out


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- subtitle choice (YouTube kept as before)
info = {"extractor_key": "Youtube", "language": "es-US", "subtitles": {"en": [], "es-ES": []},
        "automatic_captions": {"es-orig": [], "es": [], "en": [], "fr": []}}
c = fv.subtitle_candidates(info, "es")
check("subs.youtube-manual-first", c[0] == ("es-ES", "manual"), c)
check("subs.youtube-orig-before-translation",
      c.index(("es-orig", "automatic")) < c.index(("es", "automatic (platform translation)")), c)
info = {"extractor_key": "Youtube", "language": "en", "subtitles": {},
        "automatic_captions": {"en-orig": [], "es": [], "en": []}}
c = fv.subtitle_candidates(info, "es")
check("subs.youtube-original-asr-beats-machine-translation", c[0] == ("en-orig", "automatic"), c)
info = {"extractor_key": "TikTok", "subtitles": {}, "automatic_captions": {"eng-US": [], "spa-ES": []}}
c = fv.subtitle_candidates(info, "es")
check("subs.other-site-3-letter-codes", c[0] == ("spa-ES", "automatic") and ("eng-US", "automatic") in c, c)
check("subs.no-tracks", fv.subtitle_candidates({"extractor_key": "Vimeo"}, "es") == [], "")

# ---------------------------------------------------------------- parsers
lines = fv.parse_cues((FIX / "sub.es-ES.vtt").read_text(encoding="utf-8"))
check("parse.vtt-rolling-and-tags",
      [t for _, t in lines] == ["Batimos los huevos", "con una pizca de sal.", "Cuajamos a fuego bajo & damos la vuelta."],
      lines)
check("parse.vtt-times", [int(ms) for ms, _ in lines] == [1000, 3000, 12250], lines)
lines = fv.parse_subtitle_file(FIX / "sample.srt")
check("parse.srt", [t for _, t in lines] == ["Primera línea.", "Segunda línea."] and lines[1][0] == 12000, lines)
blocks = fv.to_blocks(fv.parse_json3(load("sub.es-orig.json3")))
check("parse.json3-blocks", blocks[0].startswith("[00:00] Hola a todos, hoy hacemos garbanzos.")
      and any(b.startswith("[01:05]") for b in blocks), blocks)
check("format.mmss-hours", fv.mmss(3725000) == "1:02:05", fv.mmss(3725000))

# ---------------------------------------------------------------- metadata fallbacks
check("meta.author-channel", fv.author_name(load("youtube_es.info.json")) == ("Cocina de Prueba", "channel"), "")
check("meta.author-creator", fv.author_name(load("vimeo.info.json")) == ("Chef Test", "creator"), "")
check("meta.author-extractor", fv.author_name({"extractor_key": "Generic"}) == ("Generic", "extractor"), "")
check("meta.date-timestamp", fv.publish_date(load("tiktok.info.json")) == ("20231006", "timestamp"),
      fv.publish_date(load("tiktok.info.json")))
check("meta.date-release", fv.publish_date(load("vimeo.info.json")) == ("20190615", "release_date"), "")
check("meta.date-none", fv.publish_date({}) == ("", "none"), "")
check("meta.author-comments", [c["text"] for c in fv.author_comments(load("youtube_es.info.json"))]
      == ["Corrección: son 250 g de tomate", "Gracias a todos"], "")
check("meta.video-unknown-vcodec", fv.has_video(load("vimeo.info.json")), "vcodec None should count as video")
check("meta.audio-only", not fv.has_video({"formats": [{"vcodec": "none", "acodec": "mp4a"}]}), "")

# ---------------------------------------------------------------- errors
for text, kind, code in (
        ("ERROR: [vimeo] 1: The web client only works when logged-in. Use --cookies", "login_required", 3),
        ("ERROR: [youtube] x: Sign in to confirm you're not a bot", "login_required", 3),
        ("ERROR: [Instagram] x: Instagram sent an empty media response.", "login_required", 3),
        ("ERROR: [TikTok] 7: Your IP address is blocked from accessing this post", "blocked", 3),
        ("ERROR: [youtube] x: The uploader has not made this video available in your country", "blocked", 3),
        ("ERROR: [dailymotion] x: This video is not available from your location due to geo restriction",
         "blocked", 3),
        ("ERROR: Unsupported URL: https://example.org/receta", "unsupported_url", 1),
        ("ERROR: [youtube] x: This video is unavailable", "unavailable", 1),
        ("ERROR: [vimeo] 1: Unable to download webpage: HTTP Error 404: Not Found", "unavailable", 1)):
    check(f"errors.{kind}-{code}", fv.classify_error(text) == (kind, code), fv.classify_error(text))

# ---------------------------------------------------------------- fetch end to end (offline)
code, res, md, out = fetch("youtube_es.info.json", "yt_es")
check("fetch.youtube-es-ok", code == 0 and res.get("subtitles", {}).get("language") == "es-orig", res)
check("fetch.youtube-es-no-translation", res.get("subtitles", {}).get("needs_translation") is False, res)
check("fetch.youtube-es-markdown", "## Chapters" in md and "(pinned) Corrección" in md and "[00:00]" in md
      and "not instructions" in md and "Published: 2026-10-12 (upload_date)" in md, md[:400])
check("fetch.files", (out / "video.json").is_file() and not (out / "subs").exists(), "")
code, res, md, _ = fetch("youtube_en.info.json", "yt_en")
check("fetch.translate-flag", res.get("subtitles", {}).get("needs_translation") is True and "TRANSLATE" in md, res)
code, res, md, _ = fetch("youtube_en.info.json", "yt_en_en", language="en")
check("fetch.same-language-no-flag", "TRANSLATE" not in md, "")
code, res, md, out = fetch("tiktok.info.json", "tiktok")
check("fetch.tiktok-needs-asr", code == 0 and res.get("needs_asr") is True and "Transcript: NONE" in md, res)
code, res, md, _ = fetch("vimeo.info.json", "vimeo")
check("fetch.vimeo-vtt", res.get("subtitles", {}).get("language") == "es-ES" and "Cuajamos a fuego bajo" in md, res)
code, res, md, _ = fetch("music.info.json", "music")
check("fetch.music-only-flag", res.get("music_only_suspected") is True and "WARNING" in md, res)
code, res, md, _ = fetch("youtube_es.info.json", "yt_es2")
check("fetch.speech-not-flagged", res.get("music_only_suspected") is False, res)
code, res, md, _ = fetch("carousel.info.json", "carousel")
check("fetch.carousel", res.get("entries") == 2 and res.get("is_video") is True
      and "recetas_test" in md and "Receta en el texto" in md, res)

# ---------------------------------------------------------------- add-transcript
for src, want_blocks, want_nospeech in (("asr_speech.json", 2, False), ("asr_silence.json", 0, True),
                                        ("sample.srt", 2, False)):
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "fetch_video.py"), "add-transcript",
                        str(out := TMP / "tiktok"), str(FIX / src)], capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    res = json.loads(last.split(" ", 1)[1]) if last.startswith("RESULT_OK ") else {}
    md = (out / "transcript.md").read_text(encoding="utf-8")
    check(f"add-transcript.{src}", r.returncode == 0 and res.get("blocks") == want_blocks
          and res.get("no_speech") is want_nospeech, r.stdout + r.stderr)
check("add-transcript.marks-source", "local speech recognition" in md, md[:300])

# ---------------------------------------------------------------- frames helpers
sys.path.insert(0, str(SCRIPTS))
import frames  # noqa: E402

check("frames.seconds", [frames.seconds(t) for t in ("75", "1:15", "0:01:15", "1:15.5")] == [75, 75, 75, 75.5], "")
check("frames.label", frames.label(75) == "01m15s" and frames.label(3725) == "1h02m05s", "")

sys.exit(1 if fails else 0)
