#!/usr/bin/env python3
"""run_live.py [--case GLOB] [-j N] [--out DIR] [--judge-model M] [--plugin-dir DIR]

Runs the eval cases of this folder with real network access, outside the `claude plugin eval`
sandbox. That sandbox sends traffic through a proxy that refuses video sites and does not see
tools installed outside the system folders, so the video-recipe cases cannot pass there.

For each case: a fresh temporary working folder (holding a copy of the case's files/, if any);
`claude -p <prompt.md body>` with the plugin loaded from --plugin-dir (default: this plugin) and
the case's allowed tools; then every grader in graders/*.md is judged by
`claude -p --model <judge>` from a condensed trace (tool calls, results, final answer) plus the
list and contents of the Markdown files left in the folder (and the text of PDFs and the styles
of .docx files).
Results: DIR/<case>/{trace.jsonl,workspace/,grades.json} and a summary on stdout.

Real, billed model runs (a recipe with its review costs roughly 1-3 USD). The runs use your own
yt-dlp/ffmpeg and your Hugging Face cache; your cooking-skills config is redirected to a
temporary folder (XDG_CONFIG_HOME), so they never write into your recipes folder.
Exit 1 if any grader fails.
"""
import argparse
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent


def front(text):
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, m.group(2).strip()


def condensed(trace_path, limit=60000):
    out = []
    for line in trace_path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("type") not in ("assistant", "user"):
            if m.get("type") == "result":
                out.append(f"FINAL RESULT: {str(m.get('result'))[:4000]}")
            continue
        content = m.get("message", {}).get("content")
        for c in content if isinstance(content, list) else []:
            t = c.get("type")
            if t == "text":
                out.append(f"ASSISTANT: {c['text'][:3000]}")
            elif t == "tool_use":
                out.append(f"TOOL CALL {c['name']}: {json.dumps(c['input'], ensure_ascii=False)[:1500]}")
            elif t == "tool_result":
                r = c.get("content")
                r = r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)
                out.append(f"TOOL RESULT: {r[:1500]}")
    text = "\n".join(out)
    return text if len(text) <= limit else text[:limit // 3] + "\n[…]\n" + text[-2 * limit // 3:]


def workspace_summary(ws):
    parts = []
    for p in sorted(ws.rglob("*")):
        if p.is_file():
            parts.append(f"FILE {p.relative_to(ws)} ({p.stat().st_size} bytes)")
    for p in sorted(ws.rglob("*.pdf")):
        if shutil.which("pdftotext"):
            info = subprocess.run(["pdfinfo", str(p)], capture_output=True, text=True).stdout
            pages = re.search(r"^Pages:\s+(\d+)", info, re.M)
            txt = subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True, text=True).stdout
            parts.append(f"\n===== TEXT OF {p.relative_to(ws)} ({pages.group(1) if pages else '?'} pages) =====\n{txt[:6000]}")
    for p in sorted(ws.rglob("*.docx")):
        import zipfile
        try:
            xml = zipfile.ZipFile(p).read("word/document.xml").decode("utf-8", "replace")
            styles = sorted(set(re.findall(r'w:pStyle w:val="([^"]+)"', xml)))
            breaks = xml.count('w:type="page"')
            parts.append(f"\n===== {p.relative_to(ws)}: paragraph styles {styles}; page breaks {breaks}; "
                         f"TOC field {'yes' if 'TOC ' in xml else 'no'} =====")
        except (OSError, KeyError, zipfile.BadZipFile) as e:
            parts.append(f"\n===== {p.relative_to(ws)}: unreadable docx ({e}) =====")
    for p in sorted(ws.glob("*.md")):
        parts.append(f"\n===== CONTENT OF {p.name} =====\n{p.read_text(encoding='utf-8', errors='replace')[:12000]}")
    return "\n".join(parts) or "(the working folder is empty)"


def judge_once(criterion, evidence, model):
    prompt = ("You grade one criterion of an evaluation of a Claude Code skill. Judge only what the "
              "criterion says, literally and fairly; do not add requirements. First reason in two or "
              "three sentences, then end with a last line that is exactly 'VERDICT: PASS' or "
              f"'VERDICT: FAIL'.\n\nCRITERION:\n{criterion}\n\nEVIDENCE (user prompt, condensed trace "
              f"and resulting files):\n{evidence}")
    r = subprocess.run(["claude", "-p", "--model", model, "--max-turns", "1", "--tools", ""],
                       input=prompt, capture_output=True, text=True, timeout=600)
    verdicts = re.findall(r"VERDICT:\s*(PASS|FAIL)", r.stdout.upper())
    if not verdicts:  # usage limit, network error...: not a verdict, stop instead of failing silently
        raise RuntimeError(f"judge gave no verdict: {(r.stdout or r.stderr).strip()[:300]}")
    return verdicts[-1] == "PASS", r.stdout.strip()


def judge(criterion, evidence, model, votes=3):
    with ThreadPoolExecutor(votes) as ex:
        res = list(ex.map(lambda _: judge_once(criterion, evidence, model), range(votes)))
    ok = sum(v for v, _ in res) * 2 > votes
    why = next((w for v, w in res if v == ok), res[0][1])
    return ok, f"votes {sum(v for v, _ in res)}/{votes} PASS. " + why[-700:]


def run_case(case_dir, out_root, plugin_dir, judge_model):
    meta, prompt = front((case_dir / "prompt.md").read_text(encoding="utf-8"))
    tools = [t.strip() for t in meta.get("allowed_tools", "[]").strip("[]").split(",") if t.strip()]
    out = out_root / case_dir.name
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="cooking-live-") as tmp:
        ws = Path(tmp) / "recipes"
        if (case_dir / "files").is_dir():          # input files of the case (claude plugin eval layout)
            shutil.copytree(case_dir / "files", ws)
        else:
            ws.mkdir()
        env = dict(os.environ, XDG_CONFIG_HOME=str(Path(tmp) / "config"))
        cmd = ["claude", "-p", prompt, "--plugin-dir", str(plugin_dir), "--output-format", "stream-json",
               "--verbose", "--permission-mode", "acceptEdits", "--max-turns", meta.get("max_turns", "90")]
        if tools:
            cmd += ["--allowedTools", *tools]
        trace = out / "trace.jsonl"
        with open(trace, "w", encoding="utf-8") as fh:
            try:
                subprocess.run(cmd, cwd=ws, env=env, stdout=fh, stderr=subprocess.DEVNULL,
                               timeout=int(meta.get("timeout_seconds", "2400")))
            except subprocess.TimeoutExpired:
                fh.write(json.dumps({"type": "result", "result": "TIMEOUT"}) + "\n")
        shutil.copytree(ws, out / "workspace")
    return grade(case_dir, out, prompt, judge_model)


def grade(case_dir, out, prompt, judge_model):
    trace = out / "trace.jsonl"
    evidence = (f"USER PROMPT (what the user typed):\n{prompt}\n\n" + condensed(trace) + "\n\n"
                + workspace_summary(out / "workspace"))
    grades = []
    for g in sorted((case_dir / "graders").glob("*.md")):
        _, criterion = front(g.read_text(encoding="utf-8"))
        ok, why = judge(criterion, evidence, judge_model)
        grades.append({"grader": g.stem, "pass": ok, "why": why})
    cost = None
    for line in trace.read_text(encoding="utf-8", errors="replace").splitlines():
        if '"total_cost_usd"' in line:
            try:
                cost = json.loads(line).get("total_cost_usd")
            except ValueError:
                pass
    (out / "grades.json").write_text(json.dumps({"case": case_dir.name, "cost_usd": cost, "grades": grades},
                                                ensure_ascii=False, indent=1), encoding="utf-8")
    return case_dir.name, grades, cost


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--case", default="*")
    ap.add_argument("-j", type=int, default=2)
    ap.add_argument("--out", default=str(HERE / "results" / "live"))
    ap.add_argument("--judge-model", default="sonnet")
    ap.add_argument("--plugin-dir", default=str(PLUGIN))
    ap.add_argument("--regrade", action="store_true", help="only judge again the traces already in --out")
    a = ap.parse_args()
    cases = [d for d in sorted(HERE.iterdir()) if (d / "prompt.md").is_file() and fnmatch.fnmatch(d.name, a.case)]
    if not cases:
        print("no case matches", file=sys.stderr)
        return 2
    out_root = Path(a.out)
    with ThreadPoolExecutor(a.j) as ex:
        if a.regrade:
            results = list(ex.map(lambda c: grade(c, out_root / c.name, front(
                (c / "prompt.md").read_text(encoding="utf-8"))[1], a.judge_model), cases))
        else:
            results = list(ex.map(lambda c: run_case(c, out_root, Path(a.plugin_dir), a.judge_model), cases))
    failed = 0
    for name, grades, cost in results:
        ok = sum(g["pass"] for g in grades)
        failed += len(grades) - ok
        print(f"{name:45s} {ok}/{len(grades)}  cost~{cost if cost is not None else '?'}")
        for g in grades:
            if not g["pass"]:
                print(f"   FAIL {g['grader']}: {g['why'][:300]}")
    print(f"Results: {out_root}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
