# /// script
# requires-python = ">=3.9"
# dependencies = ["python-docx>=1.1,<2"]
# ///
"""build_reference_docx.py - build templates/reference.docx (the Word look of recipe-export).

  uv run --script build_reference_docx.py [-o reference.docx]

Starts from pandoc's own reference.docx (so every style pandoc writes exists) and applies the
SPEC below. Edit the SPEC, run this script, and commit both files: reference.docx is generated,
never edited by hand, so its look can be reviewed as text.

Word does not embed fonts: pick fonts most readers have, with a fallback that keeps the look
(Word falls back silently to its default when a font is missing).
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

HERE = Path(__file__).resolve().parent

# ------------------------------------------------------------------ SPEC
# Cambria: Office's serif, so it is there wherever the .docx is opened in Word (Windows, macOS);
# Linux has its metric clone Caladea, which fontconfig (30-metric-aliases) and LibreOffice put in
# its place with nothing to install or configure, so lines and pages break the same everywhere.
# Its figures are lining: Georgia's old-style "1" and "200" sat low and took the weight off the
# quantities. (Palatino, closer to the PDF's Libertinus, needed a clone and a fontconfig alias on
# Linux, and ONLYOFFICE ignores aliases.)
SERIF = "Cambria"
# Word cannot list fallbacks in a style, but its font table can describe the font (a roman,
# variable-pitch serif, PANOSE of Cambria) and name an alternative: readers without it get
# Caladea or another book serif, never the sans-serif default.
SERIF_PANOSE = "02040503050406030204"
SERIF_ALT = "Caladea"
INK = "1F1A17"
MUTED = "6B625B"
ACCENT = "9A3412"           # same terracotta as the PDF
TINT = "F6EFE7"

# same page as the PDF (cookbook-style.typ): ~138 mm measure, about 75 characters a line
PAGE = {"width": Mm(210), "height": Mm(297), "top": Mm(25), "bottom": Mm(30),
        "left": Mm(36), "right": Mm(36)}

# inner margin of the ingredients panel left of the bullets (pt): pandoc hangs the bullets 18 pt
# in, so 18 starts the tint at the margin, aligned with "Ingredientes" and the data card
PANEL_PAD = 18

# Three sizes in the body, as in the PDF: BODY, SMALL and SECTION.
BODY, SMALL, SECTION = 11.5, 9.5, 13

# name: (base, size pt, bold, italic, color, space before pt, space after pt, extra)
PARAGRAPH_STYLES = {
    "Normal":          (None, BODY, False, False, INK, 0, 6, {}),
    "Body Text":       ("Normal", BODY, False, False, INK, 0, 6, {}),
    "First Paragraph": ("Body Text", BODY, False, False, INK, 8, 6, {}),   # air after a list
    "Compact":         ("Body Text", BODY, False, False, INK, 0, 2, {}),
    # book cover: the title sits a third down the first page; the contents start a new page
    "Title":           ("Normal", 34, False, False, INK, 220, 6, {"align": "center"}),
    # (no tracking: Word's default Subtitle spaces its italic out, which the PDF does not)
    "Subtitle":        ("Normal", 14, False, True, MUTED, 0, 24, {"align": "center", "spacing": 0}),
    "Heading 1":       ("Normal", 26, False, False, INK, 0, 8, {"keep_next": True}),
    "Heading 2":       ("Normal", SECTION, False, False, ACCENT, 16, 6, {"keep_next": True,
                                                                         "small_caps": True,
                                                                         "spacing": 1.0}),
    "Heading 3":       ("Normal", BODY, True, False, INK, 10, 4, {"keep_next": True}),
    "Recipe Source":   ("Normal", SMALL, False, True, MUTED, 0, 8, {}),
    # the data card: a borderless table (rules from the "Table" style), label over value
    "Recipe Meta":     ("Normal", BODY, False, False, INK, 0, 0, {"line": 1.1}),
    "Recipe Intro":    ("Normal", BODY, False, False, INK, 0, 8, {}),
    # no space between ingredients (the air comes from the line spacing): Word leaves any space
    # after a paragraph unshaded where the indents differ, which cut the tint into strips
    # an invisible (tint-coloured) left border carries the tint PANEL_PAD out beyond the bullets,
    # so the panel has an inner margin like the PDF's instead of starting at the bullet
    "Ingredient":      ("Normal", BODY, False, False, INK, 0, 0, {"shade": TINT, "line": 1.35,
                                                                  "border_left": TINT,
                                                                  "border_space": PANEL_PAD}),
    # a sub-bullet of an ingredient: "– remark", smaller and greyer, on the same tint. Its first
    # line starts at the bullets (so the tint-coloured border, at most 31 pt away in Word, reaches
    # the margin like the ingredients'); a tab stop takes the dash to the ingredient's text, and
    # export_recipe.py hangs the later lines after the dash.
    "Ingredient Note": ("Ingredient", SMALL, False, False, MUTED, 0, 0, {"shade": TINT, "line": 1.3,
                                                                         "border_left": TINT,
                                                                         "border_space": PANEL_PAD,
                                                                         "tab": 36}),
    # a group title inside the ingredients ("Para el caldo", "Verduras:"), on the same tint,
    # aligned with the bullets (pandoc's first list level hangs its bullet at 18 pt)
    "Ingredient Group": ("Ingredient", BODY, True, False, INK, 6, 0, {"shade": TINT, "line": 1.35,
                                                                       "keep_next": True,
                                                                       "indent_left": 18,
                                                                       "border_left": TINT,
                                                                       "border_space": PANEL_PAD}),
    "Step":            ("Normal", BODY, False, False, INK, 0, 8, {}),
    # a sub-bullet of a step ("– Si hace falta añadir agua…"): a remark under the step's text
    "Step Note":       ("Step", SMALL, False, False, MUTED, 0, 6, {"line": 1.2}),
    "Step Note With Photo": ("Step Note", SMALL, False, False, MUTED, 0, 6, {"line": 1.2,
                                                                           "keep_next": True}),
    # the text of a step that has a photo or notes: kept on the page of what follows it
    "Step With Photo": ("Step", BODY, False, False, INK, 0, 8, {"keep_next": True}),
    # a loose note (**NOTA:**) takes the indent pandoc gives a listed one, so their rules align
    "Note":            ("Normal", SMALL, False, False, INK, 0, 4, {"border_left": ACCENT,
                                                                   "indent_left": 18}),
    "Image Caption":   ("Normal", SMALL, False, True, MUTED, 2, 10, {}),
    # a book's running head (export_recipe.py): the current recipe's title, as in the PDF
    "Header":          ("Normal", 9, False, True, MUTED, 0, 0, {"align": "right", "line": 1.0}),
    # the folio (page_number_footer), as in the PDF: centred, small, grey
    "Footer":          ("Normal", 9, False, False, MUTED, 0, 0, {"align": "center", "line": 1.0}),
    "Captioned Figure": ("Normal", BODY, False, False, INK, 8, 0, {"keep_next": True}),
    # book divider page per folder (export_recipe.py --sections); the contents list it at level 1
    # as the PDF divider: tracked small caps in the accent, a third down the page
    # it starts its own page (pageBreakBefore keeps the space above it, a manual break would not)
    "Section Title":   ("Normal", 24, False, False, ACCENT, 220, 0, {"align": "center",
                                                                     "small_caps": True,
                                                                     "spacing": 1.5,
                                                                     "page_break": True,
                                                                     "outline": 0}),
    # the short accent rule under a divider's name, as in the PDF (18 % of the line): an empty
    # paragraph (export_recipe.py) whose bottom border the side indents shorten to ~70 pt
    "Section Rule":    ("Normal", 2, False, False, ACCENT, 6, 0, {"align": "center",
                                                                  "indent_left": 160,
                                                                  "indent_right": 160,
                                                                  "border_bottom": ACCENT}),
    # contents entries (export_recipe.py fills them in; Word rebuilds them with page numbers)
    # a long entry wraps under its own text (hanging indent), as in the PDF contents
    # TOC 1 is only for sections (recipes are always TOC 2, see export_recipe.py), so it takes
    # the look of the PDF contents' section lines: tracked small caps in the accent
    "TOC 1":           ("Normal", BODY, False, False, ACCENT, 14, 4, {"small_caps": True,
                                                                     "spacing": 1.0,
                                                                     "keep_next": True}),
    # recipes indented under their section, as in the PDF contents; a long title wraps under
    # its own text (hanging indent)
    "TOC 2":           ("Normal", BODY, False, False, INK, 0, 2, {"indent_left": 14, "hanging": 14}),
    "TOC Heading":     ("Normal", SECTION, False, False, ACCENT, 0, 12, {"small_caps": True,
                                                                         "page_break": True}),
}
CHARACTER_STYLES = {
    # name: (bold, italic, color, small caps, underline)
    "Quantity": (True, False, None, False, False),
    "Recipe Meta Label": (False, False, ACCENT, True, False),   # the "Raciones" over its value (size below)
    # discreet, still visibly a link; italic left to the paragraph (the source line is italic)
    "Hyperlink": (False, None, MUTED, False, True),
    "Strong": (True, False, None, False, False),                # **times, heat, doneness cues**
    "Emphasis": (False, True, None, False, False),              # *Sugerencia:*
}

# name: (size pt, tracking pt): the data card's labels are small tracked caps, as in the PDF
CHARACTER_SIZES = {"Recipe Meta Label": (SMALL, 0.6)}


# ------------------------------------------------------------------ helpers
def pandoc_default(tmp: Path) -> Path:
    out = tmp / "pandoc-reference.docx"
    with open(out, "wb") as fh:
        subprocess.run(["pandoc", "--print-default-data-file", "reference.docx"],
                       stdout=fh, check=True)
    return out


def get_style(doc, name, kind):
    try:
        return doc.styles[name]
    except KeyError:
        return doc.styles.add_style(name, kind)


def apply_font(style, name):
    style.font.name = name
    rpr = style.element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.insert(0, fonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        fonts.set(qn(attr), name)
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
        fonts.attrib.pop(qn(attr), None)


def ppr_child(style, tag):
    ppr = style.element.get_or_add_pPr()
    el = ppr.find(qn(tag))
    if el is None:
        el = OxmlElement(tag)
        ppr.append(el)
    return el


def border_top_bottom(style, color):
    bdr = ppr_child(style, "w:pBdr")
    for side in ("top", "bottom"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "single"); b.set(qn("w:sz"), "4"); b.set(qn("w:space"), "4")
        b.set(qn("w:color"), color)
        bdr.append(b)


def border_bottom(style, color):
    bdr = ppr_child(style, "w:pBdr")
    b = OxmlElement("w:bottom")
    b.set(qn("w:val"), "single"); b.set(qn("w:sz"), "5"); b.set(qn("w:space"), "1")
    b.set(qn("w:color"), color)
    bdr.append(b)


def border_left(style, color, space=8):
    bdr = ppr_child(style, "w:pBdr")
    b = OxmlElement("w:left")
    b.set(qn("w:val"), "single"); b.set(qn("w:sz"), "6"); b.set(qn("w:space"), str(space))
    b.set(qn("w:color"), color)
    bdr.append(b)


def serif_in_font_table(doc):
    """Describe SERIF in word/fontTable.xml so a reader without it gets a serif."""
    part = doc.part.font_table_part if hasattr(doc.part, "font_table_part") else None
    if part is None:
        from docx.opc.constants import RELATIONSHIP_TYPE as RT
        part = doc.part.part_related_by(RT.FONT_TABLE)
    from lxml import etree
    root = etree.fromstring(part.blob)
    for f in root.findall(qn("w:font")):
        if f.get(qn("w:name")) == SERIF:
            root.remove(f)
    f = etree.SubElement(root, qn("w:font")); f.set(qn("w:name"), SERIF)
    for tag, val in (("w:altName", SERIF_ALT), ("w:panose1", SERIF_PANOSE), ("w:charset", "00"),
                     ("w:family", "roman"), ("w:pitch", "variable")):
        e = etree.SubElement(f, qn(tag)); e.set(qn("w:val"), val)
    part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def serif_everywhere(doc):
    """The theme and the document defaults name SERIF too (pandoc's reference uses Aptos), so
    text that carries no style of ours (a table, a footnote, Word's own styles) stays in it."""
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from lxml import etree
    theme = doc.part.part_related_by(RT.THEME)
    root = etree.fromstring(theme.blob)
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    for font in ("majorFont", "minorFont"):
        for latin in root.iter(a + font):
            latin.find(a + "latin").set("typeface", SERIF)
    theme._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    rpr = doc.styles.element.find(qn("w:docDefaults")).find(qn("w:rPrDefault")).find(qn("w:rPr"))
    fonts = rpr.find(qn("w:rFonts"))
    for attr in list(fonts.attrib):
        del fonts.attrib[attr]
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        fonts.set(qn(attr), SERIF)


def shade(style, fill):
    shd = ppr_child(style, "w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill)


def meta_table_style(doc):
    """pandoc gives every table the "Table" style: here it is the recipe's data card, a thin
    accent rule above and below, no inner lines, no first-row formatting, cells close together."""
    st = doc.styles["Table"]
    el = st.element
    for tag in ("w:tblPr", "w:tblStylePr", "w:trPr", "w:tcPr"):
        for old in el.findall(qn(tag)):
            el.remove(old)
    tblpr = OxmlElement("w:tblPr")
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b = OxmlElement(f"w:{side}")
        if side in ("top", "bottom"):
            b.set(qn("w:val"), "single"); b.set(qn("w:sz"), "4"); b.set(qn("w:space"), "0")
            b.set(qn("w:color"), ACCENT)
        else:
            b.set(qn("w:val"), "nil")
        borders.append(b)
    tblpr.append(borders)
    mar = OxmlElement("w:tblCellMar")
    for side, w in (("top", 60), ("left", 0), ("bottom", 60), ("right", 200)):
        m = OxmlElement(f"w:{side}"); m.set(qn("w:w"), str(w)); m.set(qn("w:type"), "dxa")
        mar.append(m)
    tblpr.append(mar)
    # after pPr/rPr, as the schema orders a style's children
    rpr = el.find(qn("w:rPr")); ppr = el.find(qn("w:pPr"))
    anchor = rpr if rpr is not None else ppr
    if anchor is not None:
        anchor.addnext(tblpr)
    else:
        el.append(tblpr)


def page_number_footer(section):
    p = section.footer.paragraphs[0] if section.footer.paragraphs else section.footer.add_paragraph()
    p.style = "Footer"   # in reference.docx: centred, small, grey; no direct formatting here
    run = p.add_run()
    for kind, text in (("begin", None), (None, " PAGE "), ("end", None)):
        if kind:
            fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), kind); run._r.append(fc)
        else:
            it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = text
            run._r.append(it)


# ------------------------------------------------------------------ build
def build(out: Path):
    with tempfile.TemporaryDirectory() as tmp:
        doc = Document(str(pandoc_default(Path(tmp))))
    for sec in doc.sections:
        sec.page_width, sec.page_height = PAGE["width"], PAGE["height"]
        sec.top_margin, sec.bottom_margin = PAGE["top"], PAGE["bottom"]
        sec.left_margin, sec.right_margin = PAGE["left"], PAGE["right"]
        sec.header_distance, sec.footer_distance, sec.gutter = Mm(12), Mm(12), Mm(0)   # required by the schema

    for name, (base, size, bold, italic, color, before, after, extra) in PARAGRAPH_STYLES.items():
        st = get_style(doc, name, WD_STYLE_TYPE.PARAGRAPH)
        if base:
            st.base_style = doc.styles[base]
        apply_font(st, SERIF)
        st.font.size = Pt(size)
        st.font.bold = bold
        st.font.italic = italic
        st.font.color.rgb = RGBColor.from_string(color)
        st.font.small_caps = extra.get("small_caps", False)
        pf = st.paragraph_format
        pf.space_before, pf.space_after = Pt(before), Pt(after)
        pf.line_spacing = extra.get("line", 1.15)
        pf.keep_with_next = extra.get("keep_next", None)
        if extra.get("align") == "center":
            pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif extra.get("align") == "right":
            pf.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if "border_tb" in extra:
            border_top_bottom(st, extra["border_tb"])
        if "shade" in extra:
            shade(st, extra["shade"])
        if "border_bottom" in extra:
            border_bottom(st, extra["border_bottom"])
        if "border_left" in extra:
            border_left(st, extra["border_left"], extra.get("border_space", 8))
        if "indent_left" in extra or "hanging" in extra:
            pf.left_indent = Pt(extra.get("indent_left", 0) + extra.get("hanging", 0))
            pf.first_line_indent = Pt(-extra.get("hanging", 0))
        if "indent_right" in extra:
            pf.right_indent = Pt(extra["indent_right"])
        if "tab" in extra:
            pf.tab_stops.add_tab_stop(Pt(extra["tab"]))
        if extra.get("page_break"):
            pf.page_break_before = True
        if "outline" in extra:
            ppr_child(st, "w:outlineLvl").set(qn("w:val"), str(extra["outline"]))
        if "spacing" in extra:
            rpr = st.element.get_or_add_rPr()
            for old in rpr.findall(qn("w:spacing")):   # the default template's own tracking
                rpr.remove(old)
            sp = OxmlElement("w:spacing"); sp.set(qn("w:val"), str(int(extra["spacing"] * 20)))
            rpr.append(sp)

    for name, (bold, italic, color, small_caps, underline) in CHARACTER_STYLES.items():
        st = get_style(doc, name, WD_STYLE_TYPE.CHARACTER)
        st.font.bold, st.font.italic = bold, italic
        st.font.small_caps, st.font.underline = small_caps, underline
        if color:
            st.font.color.rgb = RGBColor.from_string(color)
        if name in CHARACTER_SIZES:
            size, tracking = CHARACTER_SIZES[name]
            st.font.size = Pt(size)
            sp = OxmlElement("w:spacing"); sp.set(qn("w:val"), str(int(tracking * 20)))
            st.element.get_or_add_rPr().append(sp)

    # Word's own contents styles are "toc 1" / "toc 2" (built in, lower case): under another name
    # Word would add its default ones beside ours when it rebuilds the contents
    for n in (1, 2):
        el = doc.styles[f"TOC {n}"].element
        el.find(qn("w:name")).set(qn("w:val"), f"toc {n}")
        el.attrib.pop(qn("w:customStyle"), None)
    # Word's own header and footer styles: built-in names "header" / "footer" with the ids
    # "Header" / "Footer" that the running head (export_recipe.py) and the folio refer to; as
    # custom styles with lower-case ids, Word would not find them
    for sid in ("Header", "Footer"):
        el = doc.styles[sid].element
        el.set(qn("w:styleId"), sid)
        el.attrib.pop(qn("w:customStyle"), None)
    # a folio on every page, as in the PDF (a book's cover and contents get their own section
    # without one: export_recipe.py), once the "Footer" style it uses exists
    for sec in doc.sections:
        page_number_footer(sec)
    meta_table_style(doc)
    serif_in_font_table(doc)
    serif_everywhere(doc)

    # python-docx appends pPr children; the schema wants them in a fixed order (Word is strict)
    order = ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl",
             "numPr", "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku",
             "wordWrap", "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi",
             "adjustRightInd", "snapToGrid", "spacing", "ind", "contextualSpacing", "mirrorIndents",
             "suppressOverlap", "jc", "textDirection", "textAlignment", "textboxTightWrap",
             "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange"]
    for ppr in doc.styles.element.iter(qn("w:pPr")):
        kids = list(ppr)
        kids.sort(key=lambda e: order.index(e.tag.split("}")[1]) if e.tag.split("}")[1] in order else len(order))
        for k in kids:
            ppr.remove(k)
            ppr.append(k)
    # and the same for rPr (w:spacing, the tracking, is appended after w:sz otherwise)
    rorder = ["rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike", "dstrike",
              "outline", "shadow", "emboss", "imprint", "noProof", "snapToGrid", "vanish",
              "webHidden", "color", "spacing", "w", "kern", "position", "sz", "szCs", "highlight",
              "u", "effect", "bdr", "shd", "fitText", "vertAlign", "rtl", "cs", "em", "lang",
              "eastAsianLayout", "specVanish", "oMath"]
    for rpr in doc.styles.element.iter(qn("w:rPr")):
        kids = list(rpr)
        kids.sort(key=lambda e: rorder.index(e.tag.split("}")[1]) if e.tag.split("}")[1] in rorder else len(rorder))
        for k in kids:
            rpr.remove(k)
            rpr.append(k)
    doc.save(str(out))
    print(f"wrote {out}")



if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--output", type=Path, default=HERE / "reference.docx")
    build(ap.parse_args().output)
