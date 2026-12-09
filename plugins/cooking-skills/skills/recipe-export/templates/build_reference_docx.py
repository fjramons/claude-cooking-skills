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
SERIF = "Georgia"           # on Windows and macOS; LibreOffice/ONLYOFFICE substitute a close serif
# Word cannot list fallbacks in a style, but its font table can describe the font (a roman,
# variable-pitch serif, PANOSE of Georgia) and name an alternative: readers without Georgia get
# a book serif such as Times New Roman, never the sans-serif default.
SERIF_PANOSE = "02040502050405020303"
SERIF_ALT = "Times New Roman"
INK = "1F1A17"
MUTED = "6B625B"
ACCENT = "9A3412"           # same terracotta as the PDF
TINT = "F6EFE7"

# same page as the PDF (cookbook-style.typ): ~138 mm measure, about 75 characters a line
PAGE = {"width": Mm(210), "height": Mm(297), "top": Mm(25), "bottom": Mm(30),
        "left": Mm(36), "right": Mm(36)}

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
    "Subtitle":        ("Normal", 14, False, True, MUTED, 0, 24, {"align": "center"}),
    "Heading 1":       ("Normal", 26, False, False, INK, 0, 8, {"keep_next": True}),
    "Heading 2":       ("Normal", SECTION, False, False, ACCENT, 16, 6, {"keep_next": True,
                                                                         "small_caps": True,
                                                                         "spacing": 1.0}),
    "Heading 3":       ("Normal", BODY, True, False, INK, 10, 4, {"keep_next": True}),
    "Recipe Source":   ("Normal", SMALL, False, True, MUTED, 0, 8, {}),
    "Recipe Meta":     ("Normal", BODY, False, False, INK, 4, 14, {"border_tb": ACCENT}),
    "Recipe Intro":    ("Normal", BODY, False, False, INK, 0, 8, {}),
    # no space between ingredients (the air comes from the line spacing): Word leaves any space
    # after a paragraph unshaded where the indents differ, which cut the tint into strips
    "Ingredient":      ("Normal", BODY, False, False, INK, 0, 0, {"shade": TINT, "line": 1.35}),
    # a sub-bullet of an ingredient: a remark, smaller and greyer, on the same tint
    # Its text is indented to the ingredient's text, so the tint would start there too: an
    # invisible (tint-coloured) left border 18 pt away carries the tint out to the bullets.
    "Ingredient Note": ("Ingredient", SMALL, False, False, MUTED, 0, 0, {"shade": TINT, "line": 1.3,
                                                                         "border_left": TINT,
                                                                         "border_space": 17}),
    "Step":            ("Normal", BODY, False, False, INK, 0, 8, {}),
    # the text of a step that has a photo: kept on the page of its photo
    "Step With Photo": ("Step", BODY, False, False, INK, 0, 8, {"keep_next": True}),
    "Note":            ("Normal", SMALL, False, False, INK, 0, 4, {"border_left": ACCENT}),
    "Image Caption":   ("Normal", SMALL, False, True, MUTED, 2, 10, {}),
    "Captioned Figure": ("Normal", BODY, False, False, INK, 8, 0, {"keep_next": True}),
    # book divider page per folder (export_recipe.py --sections); the contents list it at level 1
    # as the PDF divider: tracked small caps in the accent, a third down the page
    "Section Title":   ("Normal", 24, False, False, ACCENT, 220, 0, {"align": "center",
                                                                     "small_caps": True,
                                                                     "spacing": 1.5}),
    # contents entries (export_recipe.py fills them in; Word rebuilds them with page numbers)
    # a long entry wraps under its own text (hanging indent), as in the PDF contents
    # TOC 1 holds the sections of a sectioned book but the recipes of a plain one, so it stays ink
    # (a small-caps accent here would turn every recipe of a plain book into a section)
    "TOC 1":           ("Normal", BODY, False, False, INK, 8, 2, {"hanging": 14}),
    "TOC 2":           ("Normal", BODY, False, False, INK, 0, 2, {"indent_left": 14, "hanging": 14}),
    "TOC Heading":     ("Normal", SECTION, False, False, ACCENT, 0, 12, {"small_caps": True,
                                                                         "page_break": True}),
}
CHARACTER_STYLES = {
    # name: (bold, italic, color, small caps, underline)
    "Quantity": (True, False, None, False, False),
    "Recipe Meta Label": (False, False, ACCENT, True, False),   # the "Raciones" of the data line
    "Hyperlink": (False, False, MUTED, False, True),            # discreet, still visibly a link
    "Strong": (True, False, None, False, False),                # **times, heat, doneness cues**
    "Emphasis": (False, True, None, False, False),              # *Sugerencia:*
}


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


def page_number_footer(section):
    p = section.footer.paragraphs[0] if section.footer.paragraphs else section.footer.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    for kind, text in (("begin", None), (None, " PAGE "), ("end", None)):
        if kind:
            fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), kind); run._r.append(fc)
        else:
            it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = text
            run._r.append(it)
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor.from_string(MUTED)


# ------------------------------------------------------------------ build
def build(out: Path):
    with tempfile.TemporaryDirectory() as tmp:
        doc = Document(str(pandoc_default(Path(tmp))))
    for sec in doc.sections:
        sec.page_width, sec.page_height = PAGE["width"], PAGE["height"]
        sec.top_margin, sec.bottom_margin = PAGE["top"], PAGE["bottom"]
        sec.left_margin, sec.right_margin = PAGE["left"], PAGE["right"]
        sec.header_distance, sec.footer_distance, sec.gutter = Mm(12), Mm(12), Mm(0)   # required by the schema
        page_number_footer(sec)
        # no folio on the first page (the book's cover; a recipe's opening page)
        sec.different_first_page_header_footer = True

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
        if "border_tb" in extra:
            border_top_bottom(st, extra["border_tb"])
        if "shade" in extra:
            shade(st, extra["shade"])
        if "border_left" in extra:
            border_left(st, extra["border_left"], extra.get("border_space", 8))
        if "indent_left" in extra or "hanging" in extra:
            pf.left_indent = Pt(extra.get("indent_left", 0) + extra.get("hanging", 0))
            pf.first_line_indent = Pt(-extra.get("hanging", 0))
        if extra.get("page_break"):
            pf.page_break_before = True
        if "spacing" in extra:
            sp = OxmlElement("w:spacing"); sp.set(qn("w:val"), str(int(extra["spacing"] * 20)))
            st.element.get_or_add_rPr().append(sp)

    for name, (bold, italic, color, small_caps, underline) in CHARACTER_STYLES.items():
        st = get_style(doc, name, WD_STYLE_TYPE.CHARACTER)
        st.font.bold, st.font.italic = bold, italic
        st.font.small_caps, st.font.underline = small_caps, underline
        if color:
            st.font.color.rgb = RGBColor.from_string(color)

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
    doc.save(str(out))
    print(f"wrote {out}")



if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--output", type=Path, default=HERE / "reference.docx")
    build(ap.parse_args().output)
