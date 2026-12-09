#!/usr/bin/env python3
"""export_recipe.py - Markdown recipes -> cookbook-style PDF (Typst) and Word (.docx), via pandoc.

  export_recipe.py single RECIPE.md [--to pdf|docx|both] [-o OUT] [--force]
  export_recipe.py book R1.md R2.md ... -o BOOK.pdf|BOOK.docx [--to pdf|docx|both]
                   [--title T] [--subtitle S] [--sections none|from-folders] [--force]
  export_recipe.py check                       # are pandoc and typst usable?

Common options: --lang xx (when a recipe does not say it), --keep-work DIR (keep the generated
.typ / .json there, for template work), --templates DIR (another templates folder, for testing).

The look lives in ../templates (cookbook-style.typ, recipe.lua, reference.docx); this script only
wires pandoc and typst together. PDF fonts are the ones embedded in Typst plus templates/fonts,
never the computer's (--ignore-system-fonts), so a PDF looks the same everywhere.

Never overwrites an existing file without --force. Last line: RESULT_OK {json} or
RESULT_ERROR {json} ("error": bad_arguments, output_exists, missing_tool, pandoc_failed,
typst_failed). Exit codes (docs/CONTRACT.md): 0 ok, 1 conversion failed, 2 usage error or output
exists, 5 pandoc/typst missing or too old.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
DEFAULT_TEMPLATES = HERE.parent / "templates"
MIN_PANDOC = (3, 1, 2)   # first pandoc with a Typst writer usable as PDF engine
MIN_TYPST = (0, 12, 0)
PAGE_BREAK_DOCX = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'


def result(ok: bool, payload: dict, code: int = 0):
    print(("RESULT_OK " if ok else "RESULT_ERROR ") + json.dumps(payload, ensure_ascii=False))
    sys.exit(code)


def fail(error: str, detail: str = "", code: int = 1, **extra):
    result(False, {"error": error, "detail": detail[-2000:], **extra}, code)


def version(tool: str) -> tuple[str, tuple]:
    path = shutil.which(tool)
    if not path:
        return "", ()
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return "", ()
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", out)
    if not m:
        return out.strip(), ()
    v = tuple(int(x or 0) for x in m.groups())
    return ".".join(map(str, v)), v


def tools_status() -> dict:
    st = {}
    for tool, need in (("pandoc", MIN_PANDOC), ("typst", MIN_TYPST)):
        txt, v = version(tool)
        st[tool] = {"found": bool(v), "version": txt, "ok": bool(v) and v >= need,
                    "minimum": ".".join(map(str, need))}
    return st


def need_tools(formats: set[str]):
    st = tools_status()
    needed = ["pandoc"] + (["typst"] if "pdf" in formats else [])
    bad = [t for t in needed if not st[t]["ok"]]
    if bad:
        fail("missing_tool", f"needs {', '.join(bad)}", code=5, tools=st)
    return st


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


# ------------------------------------------------------------------ pandoc per recipe
def pandoc_recipe(md: Path, target: str, templates: Path, lang: str) -> str:
    cmd = ["pandoc", str(md), "-f", "markdown", "--lua-filter", str(templates / "recipe.lua"),
           "-M", f"export-target={target}", "-M", f"recipe-dir={md.parent.resolve()}",
           "-M", f"fallback-title={md.stem.split(' - ')[0]}",
           "-t", "typst" if target == "typst" else "json"]
    if lang:
        cmd += ["-M", f"recipe-lang={lang}"]
    p = run(cmd)
    if p.returncode != 0:
        fail("pandoc_failed", p.stderr, recipe=str(md))
    return p.stdout


def fragment_lang(fragment: str) -> str:
    m = re.search(r'^\s*lang: "([a-z]{2})"', fragment, re.M)
    return m.group(1) if m else ""


def typst_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)   # "..." with \" and \\ : valid Typst strings


# ------------------------------------------------------------------ PDF
def build_pdf(recipes: list[Path], out: Path, mode: str, templates: Path, lang: str,
              title: str, subtitle: str, sections: bool, work: Path) -> dict:
    frags, langs = [], []
    for md in recipes:
        f = pandoc_recipe(md, "typst", templates, lang)
        frags.append((md, f))
        langs.append(fragment_lang(f) or lang or "es")
    book_lang = lang or max(set(langs), key=langs.count)
    style = (templates / "cookbook-style.typ").resolve()
    lines = [f"#import {typst_str(str(style))}: *",
             "#show: cookbook.with(mode: {}, lang: {}, title: {}, subtitle: {}, sections: {})".format(
                 typst_str(mode), typst_str(book_lang),
                 typst_str(title) if title else "none",
                 typst_str(subtitle) if subtitle else "none",
                 "true" if sections else "false"), ""]
    current = None
    for md, f in frags:
        if sections and md.parent.name != current:
            current = md.parent.name
            lines.append(f"#section-page({typst_str(current)})")
        lines += [f, ""]
    main = work / "main.typ"
    main.write_text("\n".join(lines), encoding="utf-8")
    cmd = ["typst", "compile", "--root", "/", "--ignore-system-fonts"]
    fonts = templates / "fonts"
    if fonts.is_dir():
        cmd += ["--font-path", str(fonts.resolve())]
    p = run(cmd + [str(main), str(out)])
    warnings = [l for l in p.stderr.splitlines() if l.startswith("warning")]
    if p.returncode != 0:
        fail("typst_failed", p.stderr, main=str(main))
    return {"path": str(out), "format": "pdf", "pages": pdf_pages(out), "lang": book_lang,
            "recipe_langs": langs, "warnings": warnings}


def pdf_pages(pdf: Path):
    if not shutil.which("pdfinfo"):
        return None
    p = run(["pdfinfo", str(pdf)])
    m = re.search(r"^Pages:\s+(\d+)", p.stdout, re.M)
    return int(m.group(1)) if m else None


# ------------------------------------------------------------------ DOCX
def first_header(blocks: list):
    """The recipe's H1 (recipe.lua may wrap the recipe in a Div, e.g. for its language)."""
    for b in blocks:
        if b.get("t") == "Header" and b["c"][0] == 1:
            return b
        if b.get("t") == "Div":
            h = first_header(b["c"][1])
            if h is not None:
                return h
    return None


def xml_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def fill_toc(docx: Path, entries: list, sections: bool):
    """Write the book's table of contents into the TOC field pandoc leaves empty.

    pandoc writes the field with no result and w:dirty="true", so only Word fills it (on open). We
    put one line per entry (section or recipe, linked to its bookmark, without page numbers) as
    the field's result, so LibreOffice, ONLYOFFICE, previews and phones show a real contents page;
    the field stays dirty, so Word still rebuilds it with page numbers. With sections the field
    takes its entries from the styles "Section Title" (level 1) and "Heading 1" (level 2).
    """
    import zipfile
    tmp = docx.with_name(docx.name + ".tmp")
    with zipfile.ZipFile(docx) as zi:
        xml = zi.read("word/document.xml").decode("utf-8")
        m = re.search(r'<w:p><w:r><w:fldChar w:fldCharType="begin"([^>]*)/>'
                      r'<w:instrText xml:space="preserve">(TOC [^<]*)</w:instrText>'
                      r'<w:fldChar w:fldCharType="separate" /><w:fldChar w:fldCharType="end" /></w:r></w:p>', xml)
        if not m:
            return False
        instr = 'TOC \\h \\z \\t &quot;Section Title,1,Heading 1,2&quot;' if sections else m.group(2)
        lines = [f'<w:p><w:r><w:fldChar w:fldCharType="begin"{m.group(1)}/>'
                 f'<w:instrText xml:space="preserve">{instr}</w:instrText>'
                 f'<w:fldChar w:fldCharType="separate" /></w:r></w:p>']
        # pandoc renames bookmarks (a hash of the id): take them from the recipe titles, in order
        marks = re.findall(r'<w:pStyle w:val="Heading1" /></w:pPr><w:bookmarkStart w:id="\d+" w:name="([^"]+)"', xml)
        n = 0
        for level, text, anchor in entries:
            if anchor:
                anchor = marks[n] if n < len(marks) else ""
                n += 1
            run = f'<w:r><w:t xml:space="preserve">{xml_escape(text)}</w:t></w:r>'
            if anchor:
                run = f'<w:hyperlink w:anchor="{anchor}" w:history="1">{run}</w:hyperlink>'
            lines.append(f'<w:p><w:pPr><w:pStyle w:val="TOC{level}" /></w:pPr>{run}</w:p>')
        lines.append('<w:p><w:r><w:fldChar w:fldCharType="end" /></w:r></w:p>')
        xml = xml[:m.start()] + "".join(lines) + xml[m.end():]
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
            for it in zi.infolist():
                zo.writestr(it, xml.encode("utf-8") if it.filename == "word/document.xml" else zi.read(it.filename))
    os.replace(tmp, docx)
    return True


MEDIA_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif",
               "bmp": "image/bmp", "tif": "image/tiff", "tiff": "image/tiff", "svg": "image/svg+xml",
               "webp": "image/webp", "emf": "image/x-emf", "wmf": "image/x-wmf"}


def fix_content_types(docx: Path) -> bool:
    """pandoc declares each picture with an Override but no <Default Extension=...>, which the
    OOXML schema check rejects (Word opens it, strict validators do not). Add the missing ones."""
    import zipfile
    with zipfile.ZipFile(docx) as zi:
        names = zi.namelist()
        ct = zi.read("[Content_Types].xml").decode("utf-8")
        have = {e.lower() for e in re.findall(r'<Default Extension="([^"]+)"', ct)}
        exts = sorted({n.rsplit(".", 1)[1].lower() for n in names
                       if n.startswith("word/media/") and "." in n} - have)
        add = "".join(f'<Default Extension="{e}" ContentType="{MEDIA_TYPES[e]}"/>'
                      for e in exts if e in MEDIA_TYPES)
        if not add:
            return False
        ct = re.sub(r"(<Types[^>]*>)", lambda m: m.group(1) + add, ct, count=1)
        tmp = docx.with_name(docx.name + ".tmp")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
            for it in zi.infolist():
                zo.writestr(it, ct.encode("utf-8") if it.filename == "[Content_Types].xml" else zi.read(it.filename))
    os.replace(tmp, docx)
    return True


def build_docx(recipes: list[Path], out: Path, mode: str, templates: Path, lang: str,
               title: str, subtitle: str, sections: bool, work: Path) -> dict:
    docs = [json.loads(pandoc_recipe(md, "docx", templates, lang)) for md in recipes]
    langs = []
    for d in docs:
        rl = d.get("meta", {}).get("recipe-lang", {})
        langs.append(rl.get("c", "") if isinstance(rl, dict) else "")
    langs = [l or lang or "es" for l in langs]
    book_lang = lang or max(set(langs), key=langs.count)
    merged = {"pandoc-api-version": docs[0]["pandoc-api-version"], "meta": {}, "blocks": []}
    brk = {"t": "RawBlock", "c": ["openxml", PAGE_BREAK_DOCX]}
    toc, current = [], None
    for i, (md, d) in enumerate(zip(recipes, docs)):
        if sections and md.resolve().parent.name != current:
            # a divider page per folder, like the PDF: its own style, so the contents can list it
            current = md.resolve().parent.name
            merged["blocks"] += [brk, {"t": "Div", "c": [["", [], [["custom-style", "Section Title"]]],
                                                        [{"t": "Para", "c": [{"t": "Str", "c": current}]}]]}]
            toc.append((1, current, ""))
        if i or mode == "book":   # a book: the first recipe starts after the contents page too
            merged["blocks"].append(brk)
        h = first_header(d["blocks"])
        if h is not None and mode == "book":
            h["c"][1][0] = f"recipe-{i + 1}"          # bookmark for the contents
            toc.append((2 if sections else 1, pandoc_inline_text(h["c"][2]), f"recipe-{i + 1}"))
        merged["blocks"] += d["blocks"]
    src = work / "merged.json"
    src.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
    region = {"es": "es-ES", "en": "en-GB"}.get(book_lang, book_lang)
    cmd = ["pandoc", str(src), "-f", "json", "-t", "docx", "-o", str(out), "-M", f"lang={region}"]
    ref = templates / "reference.docx"
    if ref.is_file():
        cmd += ["--reference-doc", str(ref)]
    if mode == "book":
        cmd += ["--toc", "--toc-depth=1",
                "-M", "toc-title=" + {"es": "Índice"}.get(book_lang, "Contents")]
        if title:
            cmd += ["-M", f"title={title}"]
        if subtitle:
            cmd += ["-M", f"subtitle={subtitle}"]
    else:
        # a single recipe: its H1 is the visible title; the file's properties get it too
        t = docs[0].get("meta", {}).get("recipe-title")
        if t:
            cmd += ["-M", "title-meta=" + pandoc_inline_text(t)]
    p = run(cmd)
    if p.returncode != 0:
        fail("pandoc_failed", p.stderr)
    warnings = [l for l in p.stderr.splitlines() if l.strip()]
    fix_content_types(out)
    if mode == "book" and not fill_toc(out, toc, sections):
        warnings.append("contents field not found: it stays empty until Word updates fields")
    return {"path": str(out), "format": "docx", "lang": book_lang, "recipe_langs": langs,
            "toc": "update-on-open" if mode == "book" else None, "sections": sections,
            "warnings": warnings}


def pandoc_inline_text(meta_value) -> str:
    parts = []

    def walk(x):
        if isinstance(x, dict):
            t = x.get("t")
            if t == "Str":
                parts.append(x["c"])
            elif t in ("Space", "SoftBreak"):
                parts.append(" ")
            else:
                walk(x.get("c"))
        elif isinstance(x, list):
            for y in x:
                walk(y)
    walk(meta_value)
    return "".join(parts)


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("mode", choices=["single", "book", "check"])
    ap.add_argument("inputs", nargs="*", type=Path)
    ap.add_argument("--to", choices=["pdf", "docx", "both"], default=None)
    ap.add_argument("-o", "--output", type=Path)
    ap.add_argument("--title", default="")
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--sections", choices=["none", "from-folders"], default="none")
    ap.add_argument("--lang", default="")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--keep-work", type=Path)
    ap.add_argument("--templates", type=Path, default=DEFAULT_TEMPLATES)
    a = ap.parse_args()

    if a.mode == "check":
        st = tools_status()
        ok = st["pandoc"]["ok"] and st["typst"]["ok"]
        result(ok, {"tools": st, "templates": str(a.templates)}, 0 if ok else 5)

    if not a.inputs:
        fail("bad_arguments", "no recipe given", code=2)
    if a.mode == "single" and len(a.inputs) != 1:
        fail("bad_arguments", "single takes one recipe; use book for several", code=2)
    for md in a.inputs:
        if not md.is_file():
            fail("bad_arguments", f"not found: {md}", code=2)
    if a.mode == "book" and not a.output:
        fail("bad_arguments", "book needs -o OUT", code=2)

    to = a.to or (a.output.suffix.lstrip(".").lower() if a.output and a.output.suffix else "pdf")
    if to not in ("pdf", "docx", "both"):
        fail("bad_arguments", f"unknown format {to}", code=2)
    formats = {"pdf", "docx"} if to == "both" else {to}
    tools = need_tools(formats)

    base = a.output if a.output else a.inputs[0].with_suffix("")
    if base.suffix.lower() in (".pdf", ".docx"):
        base = base.with_suffix("")
    if a.output and a.output.is_dir():
        name = a.title if a.mode == "book" else a.inputs[0].stem
        base = a.output / (re.sub(r'[\\/:*?"<>|]+', "-", name).strip() or "Recetario")
    outs = {f: Path(str(base) + "." + f) for f in sorted(formats)}
    exists = [str(p) for p in outs.values() if p.exists()]
    if exists and not a.force:
        fail("output_exists", "use --force to overwrite", code=2, existing=exists)

    templates = a.templates.resolve()
    sections = a.mode == "book" and a.sections == "from-folders" and \
        len({md.resolve().parent for md in a.inputs}) > 1
    if a.keep_work:
        work = a.keep_work.resolve()
        work.mkdir(parents=True, exist_ok=True)
    else:
        work = Path(tempfile.mkdtemp(prefix="recipe-export-"))
    try:
        done = []
        for f, out in outs.items():
            out.parent.mkdir(parents=True, exist_ok=True)
            if f == "pdf":
                done.append(build_pdf(a.inputs, out, a.mode, templates, a.lang, a.title,
                                      a.subtitle, sections, work))
            else:
                done.append(build_docx(a.inputs, out, a.mode, templates, a.lang, a.title,
                                       a.subtitle, sections, work))
    finally:
        if not a.keep_work:
            shutil.rmtree(work, ignore_errors=True)
    result(True, {"mode": a.mode, "recipes": len(a.inputs), "outputs": done,
                  "sections": sections, "tools": {k: v["version"] for k, v in tools.items()}})


if __name__ == "__main__":
    main()
