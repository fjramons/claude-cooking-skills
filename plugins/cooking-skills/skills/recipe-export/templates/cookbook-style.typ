// cookbook-style.typ - the look of every exported recipe (PDF), single or in a book.
//
// export_recipe.py writes a small main file:
//
//   #import "<this file>": *
//   #show: cookbook.with(mode: "single" | "book", title: [..], subtitle: [..], sections: false)
//   #recipe(...)            // one call per recipe, produced by recipe.lua
//   #section-page[Name]     // only in books with sections, before the recipes of a section
//
// recipe.lua hands over each section already cut into pieces, so this file can lay them out:
//   ingredients -> (kind: "ingredients", items: N, title: [..] | none, units: (unit, ...))
//                  unit = (head: [..])               a group title (### or "Verduras:")
//                       | (item: [..], subs: (..))   an ingredient and its sub-bullets
//                       | (text: [..])               any loose paragraph ("4 personas.")
//   steps       -> (kind: "steps", title: [..], body: [..]) where every numbered step is a
//                  #step(n, image: bool)[..] call
//   notes/other -> (kind: .., title: [..] | none, body: [..])
//
// Everything visual lives here. Measures are named variables at the top; change them there.

// ------------------------------------------------------------------ design tokens
// Page. The text block is ~138 mm wide: about 75 characters a line at the body size, the
// comfortable measure for reading a step at arm's length. The foot margin is the largest
// (classic proportion), the head margin the smallest.
#let paper-size = "a4"
#let margin-top = 25mm
#let margin-bottom = 30mm
#let margin-inside = 36mm
#let margin-outside = 36mm

// Type. One family, embedded in Typst (same result on every computer); it has real italics,
// a semibold and real small caps (smcp + c2sc: smallcaps(all: true) keeps the text's own case,
// so copied or extracted text still reads "Ingredientes", not "ingredientes"). Three sizes in the body of a recipe: section-size,
// body-size and small-size. Title, cover and folios sit outside the body.
#let body-font = ("Libertinus Serif",)
#let body-size = 11.5pt
#let small-size = 9.5pt         // source, metadata labels, notes, captions, sub-bullets
#let section-size = 13pt        // Ingredientes / Pasos / Notas
#let title-size = 26pt          // recipe title
#let cover-title-size = 34pt
#let cover-subtitle-size = 14pt
#let divider-size = 24pt        // section divider pages of a book
#let folio-size = 9pt           // page numbers and running heads
#let leading = 0.62em
#let par-spacing = 0.85em
#let hyphenation-cost = 400%    // Typst default 100%: ragged text needs few hyphens
#let runt-cost = 400%           // a last line of one short word ("nos.") is avoided harder
#let strong-weight = 600        // semibold: quantities and **cues** stand out without shouting

// Colour: one warm accent; everything passes WCAG AA on white and survives greyscale.
#let ink = rgb("#1f1a17")       // text: warm near-black
#let muted = rgb("#6b625b")     // source, captions, running heads (5.9:1 on white)
#let accent = rgb("#9a3412")    // terracotta: numbers, rules, section titles (7.2:1 on white)
#let tint = rgb("#f6efe7")      // background of the ingredients panel

// Ingredients panel
#let panel-inset = (x: 12pt, y: 10pt)
#let panel-gutter = 22pt                 // between the two columns
#let ingredient-spacing = 0.75em         // between ingredients: more than the leading inside one
#let ingredient-leading = 0.45em         // lines of one wrapped ingredient sit closer than two ingredients
#let group-spacing = 0.8em               // above a group title (### Para el caldo)
#let ingredients-two-columns-from = 9    // ingredients; below this the list stays in one column
#let group-split-penalty = 6             // lines: imbalance accepted to keep a ### group in one column

// Steps
#let step-number-width = 1.5em   // hanging column for the step number
#let step-number-gap = 0.6em     // between the number and the text
#let step-spacing = 0.95em       // between steps
#let step-keep-lines = 5         // a step shorter than this (up to 4 lines) never splits

// Notes: smaller type, so a narrower measure keeps them near 75 characters a line
#let note-width = 85%

// Images: full width of the step's text column (never wider), caption under it
#let image-width = 100%

// Characters the embedded font lacks (emoji in titles copied from video sites): dropped,
// with the space before them, instead of printing as tofu boxes. The Word export keeps them.
#let missing-glyphs = regex(" ?[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}]+[\u{FE0F}\u{200D}]?")

// ------------------------------------------------------------------ small pieces
// The leading quantity of an ingredient ("200 g"), marked by recipe.lua.
// Bold, a step above the semibold of the cues: a bare "½" must stand out as much as "200 g".
#let qty-weight = 700
// A fraction glyph is drawn with small figures, so even in bold "¼ de gallina" read lighter than
// "1 punta": inside a quantity it is set a little larger, to the visual weight of a full figure.
#let qty-fraction-scale = 1.2
#let qty(body) = {
  show regex("[½¼¾⅓⅔⅛⅜⅝⅞]"): f => text(size: qty-fraction-scale * 1em, f)
  text(weight: qty-weight, body)
}

// Notes: smaller text behind a thin accent rule, so they never compete with the method.
// Used for the Notes section and for loose **NOTA:** paragraphs of old recipes.
#let note-block(body) = block(
  width: note-width, above: 1em, below: 1em, inset: (left: 10pt, y: 3pt),
  stroke: (left: 0.8pt + accent), {
    set text(size: small-size)
    set par(justify: false, leading: 0.55em, spacing: 0.6em)   // ragged: no gaps at this measure
    set list(marker: text(fill: muted, [•]), indent: 0pt, body-indent: 0.5em, spacing: 0.5em)
    body
  },
)

// old-style figures sit at small-caps height ("Ingredientes: 4 personas")
#let section-title(body) = block(above: 1.5em, below: 0.7em, sticky: true,
  text(size: section-size, fill: accent, tracking: 0.06em, number-type: "old-style",
    smallcaps(all: true, body)))

// One ingredient: accent bullet hanging in the margin of the panel; sub-bullets in a smaller
// muted size behind a dash, so they read as remarks and never as another ingredient.
#let ingredient-unit(u, first: false) = {
  if "head" in u {
    block(above: if first { 0pt } else { group-spacing }, below: ingredient-spacing, sticky: true,
      text(weight: strong-weight, u.head))
  } else if "item" in u {
    block(above: ingredient-spacing, below: ingredient-spacing, breakable: false, {
      grid(columns: (0.9em, 1fr),
        text(fill: accent, [•]), u.item)
      for s in u.at("subs", default: ()) {
        block(above: 0.3em, below: 0pt, inset: (left: 0.9em),
          grid(columns: (0.9em, 1fr),
            text(size: small-size, fill: muted, [–]),
            text(size: small-size, fill: muted, s)))
      }
    })
  } else {
    block(above: ingredient-spacing, below: ingredient-spacing, u.text)
  }
}

// A column of units: a group title is glued to the ingredient that follows it.
#let ingredient-column(units) = {
  for (i, u) in units.enumerate() { ingredient-unit(u, first: i == 0) }
}

// The panel. With many ingredients, two columns balanced by measured height (Typst columns
// would fill the first one to the bottom of the page). The split never falls between a group
// title and its first ingredient, nor between an ingredient and its sub-bullets, and it falls
// between groups unless that costs more than group-split-penalty lines of imbalance.
#let ingredient-panel(units, items) = block(
  width: 100%, fill: tint, inset: panel-inset, radius: 2pt, breakable: false, {
    // ragged right and no hyphenation: an ingredient is read as a whole, at a glance
    set par(justify: false, leading: ingredient-leading)
    set text(hyphenate: false)
    if items < ingredients-two-columns-from {
      ingredient-column(units)
    } else {
      layout(size => {
        let col = (size.width - panel-gutter) / 2
        let h = units.map(u => measure(block(width: col, ingredient-unit(u))).height
          + measure(block(width: col, [x])).height * (ingredient-spacing / 1em))
        let line = measure(block(width: col, [x])).height
        // group of each unit: index of the last group title at or before it (none: -1)
        let group = ()
        let g = -1
        for (i, u) in units.enumerate() { if "head" in u { g = i }; group.push(g) }
        let total = h.sum()
        let best = 1
        let best-cost = total
        for k in range(1, units.len()) {
          if "head" in units.at(k - 1) { continue }   // never leave a group title at a column foot
          let left = h.slice(0, k).sum()
          let cost = calc.max(left, total - left)
          // cutting inside a group (not at its title) costs some lines of imbalance
          if not ("head" in units.at(k)) and group.at(k) >= 0 { cost += group-split-penalty * line }
          if cost <= best-cost { best = k; best-cost = cost }   // ties: the left column longer
        }
        grid(columns: (1fr, 1fr), column-gutter: panel-gutter,
          ingredient-column(units.slice(0, best)), ingredient-column(units.slice(best)))
      })
    }
  },
)

// One numbered step: the number hangs in its own column, the text keeps a clean left edge.
// Short steps and steps with a photo are kept whole on one page.
#let step(n, image: false, body) = layout(size => {
  let text-width = size.width - step-number-width - step-number-gap
  let lines = range(step-keep-lines).map(_ => [x]).join(linebreak())
  let short = measure(block(width: text-width, body)).height < measure(block(width: text-width, lines)).height
  block(width: 100%, above: step-spacing, below: step-spacing, breakable: not (short or image),
    inset: (left: step-number-width + step-number-gap), {
      place(top + left, dx: -(step-number-width + step-number-gap),
        box(width: step-number-width, align(right,
          text(fill: accent, weight: strong-weight, str(n)))))
      body
    })
})

// ------------------------------------------------------------------ one recipe
#let recipe(
  lang: "es",
  title: [],
  source: none,
  meta: (),
  intro: none,
  sections: (),
) = {
  set text(lang: lang)
  pagebreak(weak: true)
  // the title is a real heading: the book's table of contents and the running head use it
  [#metadata("recipe-start") <recipe-start>]
  heading(level: 2, outlined: true, title)

  if source != none {
    block(above: 0pt, below: 1em, {
      set par(justify: false, leading: 0.5em, spacing: 0.4em)
      // the block is already italic: an italic date (_Marzo 3, 2019_) stays italic, not upright
      show emph: it => it.body
      text(size: small-size, fill: muted, style: "italic", source)
    })
  }
  // metadata as a data card: small-caps label over the value; tags (no label) show the value only
  if meta.len() > 0 {
    block(
      width: 100%, above: 1.2em, below: 1.4em, inset: (y: 7pt),
      stroke: (top: 0.5pt + accent, bottom: 0.5pt + accent),
      grid(
        columns: meta.len() * (auto,), column-gutter: 1.8em, row-gutter: 0.4em,
        ..meta.map(((k, v)) => {
          set par(justify: false, leading: 0.45em)
          set text(hyphenate: false)
          if k == none { align(bottom, v) } else {
            stack(spacing: 0.4em,
              text(size: small-size, fill: accent, tracking: 0.06em, smallcaps(all: true, k)), v)
          }
        }),
      ),
    )
  }
  if intro != none { block(above: 1.3em, below: 1em, intro) }

  for s in sections {
    if s.title != none { section-title(s.title) }
    if s.kind == "ingredients" {
      ingredient-panel(s.units, s.items)
    } else if s.kind == "steps" {
      set list(marker: text(fill: muted, [–]), indent: 0pt, body-indent: 0.5em, spacing: 0.5em)
      s.body
    } else if s.kind == "notes" {
      note-block(s.body)
    } else {
      s.body
    }
  }
}

// ------------------------------------------------------------------ book pieces
// A divider page: no running head, no folio, the section name in tracked small caps.
#let section-page(name) = {
  pagebreak(weak: true)
  [#metadata("section-start") <section-start>]
  v(1fr)
  align(center, heading(level: 1, name))
  v(2fr)
}

// ------------------------------------------------------------------ the document
// Fixed words of the book, by language of the book (lang: in cookbook()).
#let book-words = (
  es: (contents: "Índice"),
  en: (contents: "Contents"),
)

#let cookbook(mode: "single", lang: "es", title: none, subtitle: none, sections: false, doc) = {
  let words = book-words.at(lang, default: book-words.en)
  set document(title: title)
  set text(lang: lang)
  set text(font: body-font, size: body-size, fill: ink, hyphenate: true)
  // ragged right everywhere: at this measure justification opened gaps in short steps, and a
  // straight right edge buys nothing to a cook; hyphenation keeps the rag even
  set par(justify: false, leading: leading, spacing: par-spacing, linebreaks: "optimized")
  // hyphenate only when the rag would otherwise be poor, and never leave a lone fragment
  // ("tier-⏎nos.") or a single short word as the last line of a step
  set text(costs: (hyphenation: hyphenation-cost, runt: runt-cost))
  set strong(delta: strong-weight - 400)
  set list(marker: text(fill: muted, [•]), indent: 0pt, body-indent: 0.5em)
  // links: clickable, shown as their text with a hairline underline; never a raw URL
  // (only links that leave the book; the contents' own links stay plain)
  show link: it => if type(it.dest) == str {
    underline(stroke: 0.4pt + muted, offset: 2pt, evade: false, it)   // one continuous hairline
  } else { it }
  // typesetting of the recipe text
  show missing-glyphs: none
  // ranges: 5-6 -> 5–6, kept on one line (a line never ends in "3–"); a chain like the ratio
  // "1-2-3" is not a range and keeps its hyphens (still on one line)
  show regex("\d+(-\d+)+"): it => box(if it.text.matches("-").len() > 1 { it.text } else { it.text.replace("-", "–") })
  // a number never ends a line apart from its unit: 220 g, 180 °C, 1 h 10 min
  show regex("\d (g|kg|mg|ml|cl|dl|l|cm|mm|min|minutos?|h|horas?|segundos?|minutes?|hours?|seconds?|kcal|°C|°F|ºC|lb|oz)\b"): it => it.text.replace(" ", "\u{a0}")

  // where recipes and section pages start: the running head and the folio use them
  let on-section-page(p) = query(<section-start>).any(m => m.location().page() == p)
  let running-head = context {
    if mode != "book" { return }
    let p = here().page()
    let starts = query(<recipe-start>).filter(m => m.location().page() <= p)
    if starts.len() == 0 { return }
    let start = starts.last().location().page()
    if start == p { return }                                        // first page of a recipe
    let secs = query(<section-start>).filter(m => m.location().page() <= p)
    if secs.len() > 0 and secs.last().location().page() > start { return }  // divider page
    let heads = query(heading.where(level: 2)).filter(h => h.location().page() == start)
    if heads.len() == 0 { return }
    set text(size: folio-size, fill: muted, style: "italic", hyphenate: false)
    set par(justify: false)
    align(if calc.even(p) { left } else { right }, heads.first().body)
  }

  set page(
    paper: paper-size,
    margin: (top: margin-top, bottom: margin-bottom, inside: margin-inside, outside: margin-outside),
    header: running-head,
    footer: context {
      if not on-section-page(here().page()) {
        align(center, text(size: folio-size, fill: muted, counter(page).display()))
      }
    },
  )

  // recipe title: no hyphenation, and the line breaker avoids leaving one word alone
  show heading.where(level: 2): it => block(below: 0.75em, sticky: true, {
    set par(justify: false, leading: 0.35em, linebreaks: "optimized")
    set text(size: title-size, weight: 400, fill: ink, hyphenate: false, costs: (runt: 10000%))
    // a one-letter word (y, e, o, a) never ends a line of the title: it goes with the next word
    show regex("\b\w \b"): w => w.text.replace(" ", "\u{a0}")
    // and a spaced hyphen used as a dash ("Crockpot - Dolce Gelucha") never ends a line,
    // where it would read as a word break
    show regex("\w+ [-–—] \w+"): w => box(w.text)
    it.body
  })
  show heading.where(level: 1): it => {
    text(size: divider-size, weight: 400, fill: accent, tracking: 0.08em, smallcaps(all: true, it.body))
    v(0.6em)
    line(length: 18%, stroke: 0.6pt + accent)
  }
  // ### inside a method (Preparación rápida / tradicional)
  show heading.where(level: 3): it => block(above: 1.2em, below: 0.6em, sticky: true,
    text(size: body-size, weight: strong-weight, it.body))

  // photos: width of the text column they sit in, never stretched, caption under them
  show figure.where(kind: image): it => block(width: 100%, above: 0.8em, below: 1em,
    breakable: false, {
      set image(width: image-width)
      it.body
      if it.caption != none {
        v(0.35em)
        align(left, text(size: small-size, fill: muted, style: "italic", it.caption.body))
      }
    })

  if mode == "book" {
    // cover
    page(header: none, footer: none, {
      v(1fr)
      align(center, {
        par(justify: false, leading: 0.4em, text(size: cover-title-size, fill: ink, hyphenate: false, title))
        if subtitle != none {
          v(0.8em)
          text(size: cover-subtitle-size, fill: muted, style: "italic", subtitle)
        }
        v(1.2em)
        line(length: 30%, stroke: 0.6pt + accent)
      })
      v(2fr)
    })
    // contents: section names in small caps, recipes under them with dotted leaders
    page(header: none, footer: none, {
      text(size: section-size, fill: accent, tracking: 0.06em, smallcaps(all: true, words.contents))
      v(1.2em)
      set par(justify: false)
      set text(hyphenate: false)
      show outline.entry.where(level: 1): it => block(above: 1.3em, below: 0.6em, sticky: true,
        text(fill: accent, tracking: 0.06em, smallcaps(all: true, it.element.body)))
      // recipes: title, dotted leader, page; built here so no invisible word joiner (U+2060)
      // sits before the page number in copied or extracted text, as Typst's default puts it
      show outline.entry.where(level: 2): it => block(above: 0.55em, below: 0.55em,
        link(it.element.location(), it.indented(none,
          [#it.body()#h(0.3em)#box(width: 1fr, it.fill)#h(0.3em)#it.page()])))
      // a long title wraps under its own first letter, not under the margin
      show outline.entry: set par(hanging-indent: 1.2em)
      outline(title: none, depth: 2, indent: if sections { 1.2em } else { 0em })
    })
    // the first recipe is page 1; with sections the first divider (which prints no folio) is 0
    counter(page).update(if sections { 0 } else { 1 })
  }
  doc
}
