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
# the short rule under a divider's name ("Section Rule" in reference.docx)
SECTION_RULE_DOCX = '<w:p><w:pPr><w:pStyle w:val="SectionRule" /></w:pPr></w:p>'
PAGE_BREAK_DOCX = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
# where a book's body starts: book_sections turns it into a section break (cover and contents have
# no folio; the body is numbered from 1, as in the PDF)
BOOK_BODY_DOCX = '<w:p><w:r><w:t>@@recipe-export-book-body@@</w:t></w:r></w:p>'
# between the units of a book's body (a divider page, a recipe): each unit is its own Word section,
# so a divider prints no folio and a recipe's later pages carry its title as running head
SECTION_DOCX = '<w:p><w:r><w:t>@@recipe-export-section:{kind}@@</w:t></w:r></w:p>'
_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
# extra parts of a book: (part name, relationship id, relationship type, XML)
BOOK_PARTS = {
    "empty-footer": ("word/footer-recipe-export-empty.xml", "rIdRecipeExportEmptyFooter", "footer",
                     f'{_XML}<w:ftr {_W}><w:p /></w:ftr>'),
    "empty-header": ("word/header-recipe-export-empty.xml", "rIdRecipeExportEmptyHeader", "header",
                     f'{_XML}<w:hdr {_W}><w:p /></w:hdr>'),
    # the running head: the current recipe's title (STYLEREF), in the reference's "Header" style
    "running-header": ("word/header-recipe-export-title.xml", "rIdRecipeExportTitleHeader", "header",
                       f'{_XML}<w:hdr {_W}><w:p><w:pPr><w:pStyle w:val="Header" /></w:pPr>'
                       '<w:r><w:fldChar w:fldCharType="begin" /></w:r>'
                       '<w:r><w:instrText xml:space="preserve"> STYLEREF "Heading 1" </w:instrText></w:r>'
                       '<w:r><w:fldChar w:fldCharType="separate" /></w:r><w:r><w:t></w:t></w:r>'
                       '<w:r><w:fldChar w:fldCharType="end" /></w:r></w:p></w:hdr>'),
}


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
RECIPE_WARNING = "recipe-export warning: "   # recipe.lua's prefix on stderr


def pandoc_recipe(md: Path, target: str, templates: Path, lang: str, warnings: list) -> str:
    """One recipe through the filter; the filter's warnings (a missing ingredients or steps
    section) are added to warnings, with the recipe's file name in front."""
    cmd = ["pandoc", str(md), "-f", "markdown", "--lua-filter", str(templates / "recipe.lua"),
           "-M", f"export-target={target}", "-M", f"recipe-dir={md.parent.resolve()}",
           "-M", f"fallback-title={md.stem.split(' - ')[0]}",
           "-t", "typst" if target == "typst" else "json"]
    if lang:
        cmd += ["-M", f"recipe-lang={lang}"]
    p = run(cmd)
    if p.returncode != 0:
        fail("pandoc_failed", p.stderr, recipe=str(md))
    warnings += [f"{md.name}: {l[len(RECIPE_WARNING):]}" for l in p.stderr.splitlines()
                 if l.startswith(RECIPE_WARNING)]
    return p.stdout


def fragment_lang(fragment: str) -> str:
    m = re.search(r'^\s*lang: "([a-z]{2})"', fragment, re.M)
    return m.group(1) if m else ""


def typst_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)   # "..." with \" and \\ : valid Typst strings


# ------------------------------------------------------------------ PDF
def build_pdf(recipes: list[Path], out: Path, mode: str, templates: Path, lang: str,
              title: str, subtitle: str, sections: bool, work: Path) -> dict:
    frags, langs, recipe_warnings = [], [], []
    for md in recipes:
        f = pandoc_recipe(md, "typst", templates, lang, recipe_warnings)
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
    warnings = recipe_warnings + [l for l in p.stderr.splitlines() if l.startswith("warning")]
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


def fill_toc(xml: str, entries: list, sections: bool):
    """Write the book's table of contents into the TOC field pandoc leaves empty.

    pandoc writes the field with no result and w:dirty="true", so only Word fills it (on open). We
    put one line per entry (section or recipe, linked to its bookmark, without page numbers) as
    the field's result, so LibreOffice, ONLYOFFICE, previews and phones show a real contents page;
    the field stays dirty, so Word still rebuilds it with page numbers. The field takes its
    entries from the TC fields build_docx puts in each divider (level 1) and recipe title
    (level 2): a style list (TOC \\t "Heading 1,2") is read with the reader's list separator,
    ";" in a Spanish Word, which would rebuild an empty contents.
    Returns (xml, found).
    """
    m = re.search(r'<w:p><w:r><w:fldChar w:fldCharType="begin"([^>]*)/>'
                  r'<w:instrText xml:space="preserve">(TOC [^<]*)</w:instrText>'
                  r'<w:fldChar w:fldCharType="separate" /><w:fldChar w:fldCharType="end" /></w:r></w:p>', xml)
    if not m:
        return xml, False
    # \\n "1-1": sections (level 1) without page number, as in the PDF (a divider prints no folio)
    instr = 'TOC \\f \\l &quot;1-2&quot; \\n &quot;1-1&quot; \\h \\z'
    start = (f'<w:r><w:fldChar w:fldCharType="begin"{m.group(1)}/>'
             f'<w:instrText xml:space="preserve">{instr}</w:instrText>'
             f'<w:fldChar w:fldCharType="separate" /></w:r>')
    lines = []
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
        # the field starts in the first entry's paragraph: no blank line above the contents
        lines.append(f'<w:p><w:pPr><w:pStyle w:val="TOC{level}" /></w:pPr>{"" if lines else start}{run}</w:p>')
    if not lines:
        lines.append(f'<w:p>{start}</w:p>')
    lines.append('<w:p><w:r><w:fldChar w:fldCharType="end" /></w:r></w:p>')
    return xml[:m.start()] + "".join(lines) + xml[m.end():], True


def _sect_insert(sect: str, element: str, before: str) -> str:
    """Put element into a w:sectPr before the first child named in before (schema order)."""
    m = re.search(r'<w:(%s)\b' % before, sect)
    return sect[:m.start()] + element + sect[m.start():] if m else sect.replace('</w:sectPr>', element + '</w:sectPr>')


def book_sections(xml: str, sections: bool):
    """Turn the book's markers into section breaks, so page numbers and running heads follow the PDF.

    BOOK_BODY_DOCX ends a first section (cover and contents) with no header or footer. Every
    SECTION_DOCX marker ends one unit of the body, a divider page or a recipe, as its own section:
    a divider prints neither head nor folio; a recipe prints its folio on every page and, from its
    second page on, its title as running head (titlePg: the first page has its own empty header).
    The first recipe is page 1 (with sections the first divider, which prints no folio, is page 0).
    Returns (xml, used): the BOOK_PARTS the sections refer to.
    """
    final = re.search(r'<w:sectPr\b[^>]*>(?:(?!<w:sectPr\b).)*?</w:sectPr>(?=\s*</w:body>)', xml, re.S)
    if not final or BOOK_BODY_DOCX not in xml:
        return xml, []
    folio = re.search(r'<w:footerReference\b[^>]*w:type="default"[^>]*r:id="([^"]+)"', final.group(0))
    folio = folio.group(1) if folio else BOOK_PARTS["empty-footer"][1]
    base = re.sub(r'<w:((header|footer)Reference|pgNumType|titlePg)\b[^>]*/>', '', final.group(0))
    rid = {k: v[1] for k, v in BOOK_PARTS.items()}

    def sect(kind: str, restart: bool) -> str:
        if kind == "divider":
            refs = (("header", "first", rid["empty-header"]), ("header", "default", rid["empty-header"]),
                    ("footer", "first", rid["empty-footer"]), ("footer", "default", folio))
        else:
            refs = (("header", "first", rid["empty-header"]), ("header", "default", rid["running-header"]),
                    ("footer", "first", folio), ("footer", "default", folio))
        el = "".join(f'<w:{t}Reference w:type="{ty}" r:id="{r}" />' for t, ty, r in refs)
        s = re.sub(r'(<w:sectPr\b[^>]*>)', lambda m: m.group(1) + el, base, count=1)
        if restart:
            s = _sect_insert(s, f'<w:pgNumType w:start="{0 if sections else 1}" />',
                             'cols|formProt|vAlign|noEndnote|titlePg|textDirection|bidi|rtlGutter|docGrid')
        return _sect_insert(s, '<w:titlePg />', 'textDirection|bidi|rtlGutter|docGrid')

    marker = re.compile(re.escape(SECTION_DOCX).replace(re.escape("{kind}"), "(divider|recipe)"))
    n = [0]

    def unit(m):
        n[0] += 1
        return f'<w:p><w:pPr>{sect(m.group(1), restart=n[0] == 1)}</w:pPr></w:p>'
    xml = marker.sub(unit, xml)
    final = re.search(r'<w:sectPr\b[^>]*>(?:(?!<w:sectPr\b).)*?</w:sectPr>(?=\s*</w:body>)', xml, re.S)
    xml = xml[:final.start()] + sect("recipe", restart=n[0] == 0) + xml[final.end():]
    cover = re.sub(r'<w:titlePg\b[^>]*/>', '', base)
    xml = xml.replace(BOOK_BODY_DOCX, f'<w:p><w:pPr>{cover}</w:pPr></w:p>')
    return xml, list(BOOK_PARTS)


def tc_field(text: str, level: int) -> dict:
    """A contents entry (TC field, hidden) for the book's TOC field, as a pandoc raw inline."""
    text = xml_escape(text.replace('"', "\u201d"))
    return {"t": "RawInline", "c": ["openxml", (
        '<w:r><w:fldChar w:fldCharType="begin" /></w:r>'
        f'<w:r><w:instrText xml:space="preserve"> TC &quot;{text}&quot; \\l {level} </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="end" /></w:r>')]}


def picture_descriptions(xml: str) -> str:
    """pandoc puts the picture's file path (absolute: recipe.lua makes it so) in pic:cNvPr/@descr;
    a shared .docx would carry a private folder name and screen readers would read it out. Use
    the picture's alt text there instead, which pandoc already puts in the drawing's wp:docPr."""
    def one(m):
        alt = re.search(r'<wp:docPr\b[^>]*\bdescr="([^"]*)"', m.group(0))
        return re.sub(r'(<pic:cNvPr\b[^>]*\bdescr=")[^"]*(")',
                      lambda c: c.group(1) + (alt.group(1) if alt else "") + c.group(2), m.group(0))
    return re.sub(r'<w:drawing>.*?</w:drawing>', one, xml, flags=re.S)


# width of the "– " that opens a step note (twips): its later lines hang after the dash
STEP_NOTE_HANG = 170


def step_note_hang(xml: str) -> str:
    """pandoc indents the paragraphs inside a list item with a direct w:ind (it overrides any
    style); a step note's later lines should hang after its dash, as in the PDF."""
    xml = re.sub(r'<w:pStyle w:val="(StepNote(?:WithPhoto)?)" /><w:ind w:left="(\d+)" w:firstLine="0" />',
                 lambda m: (f'<w:pStyle w:val="{m.group(1)}" /><w:ind w:left="{int(m.group(2)) + STEP_NOTE_HANG}" '
                            f'w:hanging="{STEP_NOTE_HANG}" />'), xml)
    # an ingredient note starts at the bullets (its tint reaches the margin), tabs to the
    # ingredient's text for its dash, and hangs its later lines after the dash
    return re.sub(r'<w:pStyle w:val="IngredientNote" /><w:ind w:left="(\d+)" w:firstLine="0" />',
                  lambda m: (f'<w:pStyle w:val="IngredientNote" /><w:ind w:left="{int(m.group(1)) + STEP_NOTE_HANG}" '
                             f'w:hanging="{STEP_NOTE_HANG + 360}" />'), xml)


def accent_list_markers(numbering: str, styles: str) -> str:
    """Bullets and step numbers in the accent, as in the PDF. pandoc writes its own numbering.xml
    (the reference's is not used for lists), so the colour is taken from the reference's
    Heading 2 (the section titles) and put on every list level."""
    m = re.search(r'w:styleId="Heading2"(?:(?!</w:style>).)*?<w:color w:val="([0-9A-Fa-f]{6})"', styles, re.S)
    if not m:
        return numbering
    color = f'<w:color w:val="{m.group(1)}" />'

    def level(lv):
        x = re.sub(r'<w:color\b[^>]*/>', '', lv.group(0))
        rpr = re.search(r'<w:rPr>(.*?)</w:rPr>', x, re.S)
        if not rpr:   # rPr is the last child of a level
            return x.replace('</w:lvl>', f'<w:rPr>{color}</w:rPr></w:lvl>')
        # keep what is there (bullets name the Symbol font); w:color goes before these, by schema
        inner = rpr.group(1)
        k = re.search(r'<w:(spacing|w|kern|position|sz|szCs|highlight|u|effect|bdr|shd|fitText|vertAlign'
                      r'|rtl|cs|em|lang|eastAsianLayout|specVanish|oMath)\b', inner)
        inner = inner[:k.start()] + color + inner[k.start():] if k else inner + color
        return x[:rpr.start(1)] + inner + x[rpr.end(1):]
    return re.sub(r'<w:lvl\b.*?</w:lvl>', level, numbering, flags=re.S)


def finish_docx(docx: Path, mode: str, entries: list, sections: bool) -> bool:
    """Everything pandoc cannot do, in one pass over the parts: coloured list markers; for a book
    the contents, the section breaks and the outline levels. Returns False if a book's contents
    field was not found."""
    import zipfile
    tmp = docx.with_name(docx.name + ".tmp")
    found = True
    with zipfile.ZipFile(docx) as zi:
        names = zi.namelist()
        parts = {"word/document.xml": picture_descriptions(
            step_note_hang(zi.read("word/document.xml").decode("utf-8")))}
        if "word/numbering.xml" in names:
            parts["word/numbering.xml"] = accent_list_markers(zi.read("word/numbering.xml").decode("utf-8"),
                                                              zi.read("word/styles.xml").decode("utf-8"))
        if mode == "book":
            xml, found = fill_toc(parts["word/document.xml"], entries, sections)
            xml, used = book_sections(xml, sections)
            if sections:
                # recipes and their own sections one level below the dividers, for Word's navigation pane
                xml = xml.replace('<w:pStyle w:val="Heading1" /></w:pPr>',
                                  '<w:pStyle w:val="Heading1" /><w:outlineLvl w:val="1" /></w:pPr>')
                xml = xml.replace('<w:pStyle w:val="Heading2" /></w:pPr>',
                                  '<w:pStyle w:val="Heading2" /><w:outlineLvl w:val="2" /></w:pPr>')
            parts["word/document.xml"] = xml
            if not sections:
                # no section above them: the recipes' contents entries start at the margin
                parts["word/styles.xml"] = re.sub(
                    r'(<w:style\b[^>]*w:styleId="TOC2".*?<w:ind\b[^>]*w:left=")\d+("[^>]*w:hanging=")\d+"',
                    r'\g<1>280\g<2>280"', zi.read("word/styles.xml").decode("utf-8"), count=1, flags=re.S)
            if used:
                rels = zi.read("word/_rels/document.xml.rels").decode("utf-8")
                ct = zi.read("[Content_Types].xml").decode("utf-8")
                for key in used:
                    part, rel_id, kind, data = BOOK_PARTS[key]
                    parts[part] = data
                    rels = rels.replace("</Relationships>", (
                        f'<Relationship Id="{rel_id}" Type="http://schemas.openxmlformats.org/'
                        f'officeDocument/2006/relationships/{kind}" Target="{part[5:]}" /></Relationships>'))
                    ct = ct.replace("</Types>", (
                        f'<Override PartName="/{part}" ContentType="application/'
                        f'vnd.openxmlformats-officedocument.wordprocessingml.{kind}+xml" /></Types>'))
                parts["word/_rels/document.xml.rels"] = rels
                parts["[Content_Types].xml"] = ct
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
            for it in zi.infolist():
                data = parts.pop(it.filename, None)
                zo.writestr(it, data.encode("utf-8") if data is not None else zi.read(it.filename))
            for name, data in parts.items():   # new parts
                zo.writestr(name, data.encode("utf-8"))
    os.replace(tmp, docx)
    return found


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
    recipe_warnings = []
    docs = [json.loads(pandoc_recipe(md, "docx", templates, lang, recipe_warnings)) for md in recipes]
    langs = []
    for d in docs:
        rl = d.get("meta", {}).get("recipe-lang", {})
        langs.append(rl.get("c", "") if isinstance(rl, dict) else "")
    langs = [l or lang or "es" for l in langs]
    book_lang = lang or max(set(langs), key=langs.count)
    merged = {"pandoc-api-version": docs[0]["pandoc-api-version"], "meta": {}, "blocks": []}
    brk = {"t": "RawBlock", "c": ["openxml", PAGE_BREAK_DOCX]}
    body = {"t": "RawBlock", "c": ["openxml", BOOK_BODY_DOCX]}
    toc, current = [], None
    if mode == "book":
        merged["blocks"].append(body)   # the body starts on a new page, in its own section
    units = []   # kinds of the book's body units so far: each ends with a section break

    def end_unit():
        if units:
            merged["blocks"].append({"t": "RawBlock", "c": ["openxml", SECTION_DOCX.format(kind=units[-1])]})
    for i, (md, d) in enumerate(zip(recipes, docs)):
        if sections and md.resolve().parent.name != current:
            # a divider page per folder, like the PDF: its own style, so the contents can list it
            end_unit()
            current = md.resolve().parent.name
            merged["blocks"].append({"t": "Div", "c": [["", [], [["custom-style", "Section Title"]]],
                                                       [{"t": "Para", "c": [{"t": "Str", "c": current}]}]]})
            toc.append((1, current, ""))
            merged["blocks"][-1]["c"][1][0]["c"].append(tc_field(current, 1))
            merged["blocks"].append({"t": "RawBlock", "c": ["openxml", SECTION_RULE_DOCX]})
            units.append("divider")
        if mode == "book":
            end_unit()   # a recipe starts a new page, in its own section
            units.append("recipe")
        elif i:
            merged["blocks"].append(brk)
        h = first_header(d["blocks"])
        if h is not None and mode == "book":
            h["c"][1][0] = f"recipe-{i + 1}"          # bookmark for the contents
            # recipes are always level 2: TOC 1 is kept for sections, also when Word rebuilds it
            toc.append((2, pandoc_inline_text(h["c"][2]), f"recipe-{i + 1}"))
            h["c"][2].append(tc_field(toc[-1][1], 2))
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
    warnings = recipe_warnings + [l for l in p.stderr.splitlines() if l.strip()]
    fix_content_types(out)
    if not finish_docx(out, mode, toc, sections) and mode == "book":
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
