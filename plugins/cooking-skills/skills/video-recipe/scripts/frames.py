#!/usr/bin/env python3
"""Video frames for writing and illustrating a recipe (yt-dlp + ffmpeg).

  frames.py download URL OUTDIR [--quality low|high] [--cookies-from-browser B]
      low  (~360p, to look at)   -> OUTDIR/video_low.<ext>
      high (<=720p, for stills)  -> OUTDIR/video_high.<ext>
  frames.py grab VIDEO OUTDIR TIME [TIME...] [--cols 4]
      One small frame per time (mm:ss, h:mm:ss or seconds) in OUTDIR/frames/ and a labelled
      contact sheet OUTDIR/mosaic.jpg to look at with Read. Times past the end are skipped.
  frames.py still VIDEO TIME OUT.jpg [--width 960]
      One good-quality frame for the recipe's assets/ folder.

Last line: RESULT_OK {json}. Errors start with [frames] ERROR:. Exit 5 = ffmpeg/yt-dlp missing.
Python >= 3.9, standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
TAG = "[frames]"
# Video-only streams are fine: frames need no audio, and this avoids merging with ffmpeg.
FORMATS = {
    "low": "wv*[height>=360][ext=mp4]/wv*[height>=360]/b[height<=480]/wv*/b",
    "high": "bv*[height<=720][ext=mp4]/bv*[height<=720]/b[height<=720]/bv*/b",
}


def die(msg: str, code: int = 1):
    print(f"{TAG} ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def need(tool: str):
    if not shutil.which(tool):
        die(f"{tool} is not installed", 5)


def seconds(t: str) -> float:
    if re.fullmatch(r"\d+(\.\d+)?", t):
        return float(t)
    parts = t.split(":")
    if not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts) or len(parts) > 3:
        die(f"bad time: {t} (use mm:ss, h:mm:ss or seconds)", 2)
    total = 0.0
    for p in parts:
        total = total * 60 + float(p)
    return total


def label(sec: float) -> str:
    s = int(sec)
    return f"{s // 3600}h{(s % 3600) // 60:02d}m{s % 60:02d}s" if s >= 3600 else f"{s // 60:02d}m{s % 60:02d}s"


def duration(video: Path) -> float | None:
    if not shutil.which("ffprobe"):
        return None
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "default=nw=1:nk=1", str(video)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def ffmpeg_frame(video: Path, sec: float, out: Path, width: int, quality: int) -> bool:
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{sec:.2f}",
                        "-i", str(video), "-frames:v", "1", "-vf", f"scale={width}:-2",
                        "-q:v", str(quality), str(out)], capture_output=True, text=True)
    return r.returncode == 0 and out.is_file() and out.stat().st_size > 0


def sheet_args(done: list, cols: int, labels: bool) -> list:
    """ffmpeg arguments for a contact sheet of equally sized 320-px tiles."""
    inputs, chains = [], []
    for i, (sec, path) in enumerate(done):
        inputs += ["-i", str(path)]
        chain = f"[{i}:v]scale=320:-2"
        if labels:
            chain += (f",pad=320:ih+24:0:24:black,"
                      f"drawtext=text='{label(sec)}':x=6:y=4:fontsize=16:fontcolor=white")
        chains.append(chain + f"[t{i}]")
    n = len(done)
    if n == 1:
        graph = chains[0].replace("[t0]", "[out]")
    else:
        pos = "|".join(f"{(i % cols) * 320}_{'+'.join(['h0'] * (i // cols)) or '0'}" for i in range(n))
        graph = ";".join(chains) + ";" + "".join(f"[t{i}]" for i in range(n)) + \
            f"xstack=inputs={n}:layout={pos}:fill=black[out]"
    return [*inputs, "-filter_complex", graph, "-map", "[out]", "-frames:v", "1", "-q:v", "4"]


def cmd_download(a) -> int:
    need("yt-dlp")
    outdir = Path(a.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    base = f"video_{a.quality}"
    cmd = ["yt-dlp", "--no-warnings", "--no-playlist", "-f", FORMATS[a.quality],
           "-o", str(outdir / f"{base}.%(ext)s")]
    if a.cookies_from_browser:
        cmd += ["--cookies-from-browser", a.cookies_from_browser]
    r = subprocess.run(cmd + [a.url], capture_output=True, text=True)
    files = sorted(p for p in outdir.glob(f"{base}.*") if not p.name.endswith((".part", ".ytdl")))
    if r.returncode != 0 or not files:
        die(f"download failed: {r.stderr.strip()[-400:]}")
    print("RESULT_OK " + json.dumps({"video": str(files[0]), "duration": duration(files[0])}))
    return 0


def cmd_grab(a) -> int:
    need("ffmpeg")
    video, outdir = Path(a.video), Path(a.outdir)
    fdir = outdir / "frames"
    fdir.mkdir(parents=True, exist_ok=True)
    dur = duration(video)
    done, skipped = [], []
    for t in a.times:
        sec = seconds(t)
        if dur is not None and sec >= dur:
            skipped.append(t)
            continue
        out = fdir / f"f_{label(sec)}.jpg"
        if ffmpeg_frame(video, sec, out, 480, 4):
            done.append((sec, out))
        else:
            skipped.append(t)
    if not done:
        die("no frame could be extracted")
    # Contact sheet: each tile labelled with its time so the frames can be matched to the transcript.
    cols = max(1, min(a.cols, len(done)))
    rows = (len(done) + cols - 1) // cols
    mosaic = outdir / "mosaic.jpg"
    labelled = True
    if subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *sheet_args(done, cols, True),
                       str(mosaic)], capture_output=True, text=True).returncode != 0:
        labelled = False  # drawtext needs a font; build the sheet without labels
        r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y",
                            *sheet_args(done, cols, False), str(mosaic)], capture_output=True, text=True)
        if r.returncode != 0:
            die(f"contact sheet failed: {r.stderr.strip()[-400:]}")
    print("RESULT_OK " + json.dumps({"mosaic": str(mosaic), "frames": [str(p) for _, p in done],
                                     "order": [label(s) for s, _ in done], "columns": cols, "rows": rows,
                                     "labelled": labelled, "skipped": skipped, "duration": dur}))
    return 0


def cmd_still(a) -> int:
    need("ffmpeg")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not ffmpeg_frame(Path(a.video), seconds(a.time), out, a.width, 3):
        die("could not extract the frame")
    print("RESULT_OK " + json.dumps({"still": str(out), "bytes": out.stat().st_size}))
    return 0


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(prog="frames", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download")
    d.add_argument("url")
    d.add_argument("outdir")
    d.add_argument("--quality", choices=("low", "high"), default="low")
    d.add_argument("--cookies-from-browser")
    g = sub.add_parser("grab")
    g.add_argument("video")
    g.add_argument("outdir")
    g.add_argument("times", nargs="+")
    g.add_argument("--cols", type=int, default=4)
    s = sub.add_parser("still")
    s.add_argument("video")
    s.add_argument("time")
    s.add_argument("out")
    s.add_argument("--width", type=int, default=960)
    a = ap.parse_args(argv)
    return {"download": cmd_download, "grab": cmd_grab, "still": cmd_still}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
