#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = [
#   "faster-whisper>=1.1,<2",
# ]
# ///
"""Local speech recognition for videos without subtitles (fallback of video-recipe).

Only used when the `transcribe` skill of the media-skills plugin is not available.

  uv run --script transcribe_audio.py --status [--model M]
      Model cached or not, and the approximate download size. Downloads nothing.
  uv run --script transcribe_audio.py AUDIO OUT.json [--language es] [--model M] [--device auto|cpu|cuda]
      Writes OUT.json: {"language", "model", "device", "segments": [{"start","end","text"}]}

The first run downloads the Python packages (about 200 MB, uv cache) and the model
(large-v3-turbo about 1.6 GB, Hugging Face cache): the skill asks the user first.
CPU (int8) by default, which is fine for recipe videos of a few minutes. For an NVIDIA GPU add
the CUDA wheels:  uv run --with "nvidia-cublas-cu12>=12,<13" --with "nvidia-cudnn-cu12>=9,<10"
--script transcribe_audio.py ... --device cuda
Last line: RESULT_OK {json}. Errors start with [transcribe_audio] ERROR:. Exit 5 = ffmpeg missing.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
TAG = "[transcribe_audio]"
DEFAULT_MODEL = "large-v3-turbo"
MODEL_SIZES = {"tiny": "75 MB", "base": "145 MB", "small": "480 MB", "medium": "1.5 GB",
               "large-v3-turbo": "1.6 GB", "turbo": "1.6 GB", "large-v3": "3.1 GB"}
MODEL_REPOS = {"large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
               "turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo"}
# A well punctuated opening keeps whisper from returning unpunctuated lower-case text.
PROMPTS = {
    "es": "Hola, ¿qué tal? Hoy vamos a cocinar. Necesitamos 200 g de harina y una cucharada de aceite.",
    "en": "Hi! Today we're cooking. You'll need 200 g of flour and a tablespoon of oil.",
    "fr": "Bonjour ! Aujourd'hui on cuisine. Il faut 200 g de farine et une cuillère d'huile.",
    "it": "Ciao! Oggi cuciniamo. Servono 200 g di farina e un cucchiaio d'olio.",
    "pt": "Olá! Hoje vamos cozinhar. Precisamos de 200 g de farinha e uma colher de azeite.",
    "de": "Hallo! Heute kochen wir. Wir brauchen 200 g Mehl und einen Esslöffel Öl.",
    "ca": "Hola! Avui cuinem. Necessitem 200 g de farina i una cullerada d'oli.",
}


def die(msg: str, code: int = 1):
    print(f"{TAG} ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def warn(msg: str):
    print(f"{TAG} WARNING: {msg}", file=sys.stderr)


def ensure_cuda_libs():
    """Put the nvidia-* wheel libraries on the loader path and re-exec (Linux, only if present)."""
    if os.environ.get("_TA_CUDA_LIBS") == "1" or not sys.platform.startswith("linux"):
        return
    dirs = []
    try:
        import nvidia  # namespace package of the CUDA wheels

        for base in nvidia.__path__:
            for sub in ("cublas", "cudnn"):
                d = Path(base) / sub / "lib"
                if d.is_dir():
                    dirs.append(str(d))
    except ImportError:
        return
    if dirs:
        env = dict(os.environ, _TA_CUDA_LIBS="1")
        env["LD_LIBRARY_PATH"] = ":".join(dirs + [env.get("LD_LIBRARY_PATH", "")]).rstrip(":")
        os.execve(sys.executable, [sys.executable] + sys.argv, env)


def hf_cache_dir() -> Path:
    if os.environ.get("HF_HUB_CACHE"):
        return Path(os.environ["HF_HUB_CACHE"])
    if os.environ.get("HF_HOME"):
        return Path(os.environ["HF_HOME"]) / "hub"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "huggingface" / "hub"


def model_cached(name: str) -> bool:
    if Path(name).is_dir():
        return True
    repo = name if "/" in name else MODEL_REPOS.get(name, f"Systran/faster-whisper-{name}")
    snaps = hf_cache_dir() / ("models--" + repo.replace("/", "--")) / "snapshots"
    return snaps.is_dir() and any(snaps.glob("*/model.bin"))


def decode_audio(path: Path, sr: int = 16000):
    import numpy as np

    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(path),
           "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    try:
        out = subprocess.run(cmd, check=True, capture_output=True).stdout
    except FileNotFoundError:
        die("ffmpeg not found in PATH", 5)
    except subprocess.CalledProcessError as e:
        die(f"ffmpeg could not read the audio: {e.stderr.decode(errors='replace')[-400:]}")
    audio = np.frombuffer(out, dtype=np.float32)
    if audio.size == 0:
        die("the file has no audio track")
    return audio


def load_model(name: str, device: str):
    from faster_whisper import WhisperModel

    attempts = []
    if device in ("auto", "cuda"):
        try:
            import ctranslate2

            if ctranslate2.get_cuda_device_count() > 0:
                attempts.append(("cuda", "float16"))
        except Exception:  # noqa: BLE001
            pass
        if device == "cuda" and not attempts:
            die("no usable CUDA device (see --help for the CUDA wheels)")
    if device in ("auto", "cpu"):
        attempts.append(("cpu", "int8"))
    last = None
    for dev, ct in attempts:
        try:
            return WhisperModel(name, device=dev, compute_type=ct), dev
        except Exception as e:  # noqa: BLE001
            last = e
            warn(f"could not use {dev} ({ct}): {e}")
    die(f"loading the model: {last}")


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("audio", nargs="?")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--language", default=None, help="ISO 639-1; empty = detect")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    a = ap.parse_args(argv)
    if a.status:
        cached = model_cached(a.model)
        print("RESULT_OK " + json.dumps({"model": a.model, "cached": cached,
                                         "download": "0" if cached else MODEL_SIZES.get(a.model, "unknown")}))
        return 0
    if not a.audio or not a.out:
        ap.print_usage(sys.stderr)
        return 2
    ensure_cuda_libs()
    audio = decode_audio(Path(a.audio))
    model, dev = load_model(a.model, a.device)
    lang = (a.language or "").split("-")[0] or None
    segments, info = model.transcribe(audio, language=lang, vad_filter=True, beam_size=5,
                                      initial_prompt=PROMPTS.get(lang or "") or None)
    prompt = PROMPTS.get(lang or "", "")
    # Drop echoes of the initial prompt, a known hallucination on music-only stretches.
    segs = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()}
            for s in segments if s.text.strip() and s.text.strip() not in prompt]
    out = Path(a.out)
    out.write_text(json.dumps({"language": info.language, "model": a.model, "device": dev,
                               "segments": segs}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("RESULT_OK " + json.dumps({"json": str(out), "language": info.language,
                                     "segments": len(segs), "no_speech": not segs, "device": dev}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
