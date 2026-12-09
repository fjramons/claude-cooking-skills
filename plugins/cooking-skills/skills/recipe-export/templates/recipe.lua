--[[
recipe.lua - pandoc filter shared by the PDF (Typst) and Word exports of recipe-export.

It reads the *meaning* of a recipe written with the video-recipe conventions (or an older,
looser recipe) and hands the look entirely to the templates:

  # Title
  Vídeo original: [..](..) / Original video: ..      -> source
  _Marzo 3, 2019_ (a paragraph only in italics)       -> source too (a byline), in its place
  **Raciones:** 2 | **Tiempo:** 1 h                   -> meta (key/value pairs)
  Legumbres | Plato principal (short, "|"-separated)  -> meta tags (values without a key)
  any other paragraph before the first H2             -> intro
  no H2 at all (a bare list and a paragraph)          -> the first list becomes the ingredients
                                                         (no title), what follows a section
  ## Ingredientes / INGREDIENTES / Ingredientes: 4 personas -> section "ingredients"
  ## Pasos / ELABORACIÓN / Method                     -> section "steps"
  ## Notas / Notes                                    -> section "notes"
  any other H2                                        -> section "other"
  **NOTA:** paragraph (old recipes)                   -> note block, in place

Metadata it reads (set by export_recipe.py with -M):
  export-target  "typst" | "docx"
  recipe-dir     absolute folder of the recipe (relative images are made absolute)
  fallback-title title to use when the recipe has no H1
  recipe-lang    language to use when it cannot be guessed ("es", "en", ...)

Typst target: the whole document becomes ONE raw Typst block, a call to `recipe(...)` defined in
cookbook-style.typ. Ingredients go as a list of units (group titles, ingredients with their
sub-bullets) so the template can balance two columns; numbered steps go as #step(n)[..] calls
so the template can hang the numbers and keep short steps and photos whole. Word target: the blocks are kept and tagged with custom-style names that
reference.docx defines (Recipe Source, Recipe Meta, Recipe Intro, Ingredient, Step, Note,
Quantity).
]]

local stringify = pandoc.utils.stringify
local lower = pandoc.text.lower

-- ---------------------------------------------------------------- vocabulary
local SECTION_WORDS = {
  ingredients = { "ingredientes", "ingredients", "ingrédients", "ingredienti", "zutaten" },
  steps = { "pasos", "elaboración", "elaboracion", "preparación", "preparacion", "método",
            "metodo", "modo de preparación", "procedimiento", "method", "steps", "instructions",
            "directions", "preparation", "préparation" },
  notes = { "notas", "nota", "notes", "note", "consejos", "trucos", "observaciones", "tips" },
}
local SOURCE_PREFIXES = { "vídeo original", "video original", "original video", "receta completa",
  "full recipe", "receta original", "original recipe", "fuente", "source" }
local NOTE_LEADS = { "nota", "notas", "note", "notes", "consejo", "tip", "truco" }
-- words that tell the language of a recipe when no lang is given
local LANG_HINTS = {
  es = { "ingredientes", "pasos", "elaboración", "notas", "raciones", "vídeo original" },
  en = { "ingredients", "method", "notes", "serves", "original video", "steps" },
}
local UNITS = {}
for _, u in ipairs({ "g", "gr", "kg", "mg", "ml", "cl", "dl", "l", "litro", "litros", "cc",
  "cucharada", "cucharadas", "cucharadita", "cucharaditas", "cda", "cdas", "cdta", "cdtas",
  "taza", "tazas", "vaso", "vasos", "vasito", "pizca", "pizcas", "diente", "dientes", "lata",
  "latas", "bote", "botes", "sobre", "sobres", "rama", "ramas", "hoja", "hojas", "puñado",
  "loncha", "lonchas", "rodaja", "rodajas", "vasitos", "cuchara", "cucharas", "trozo", "trozos",
  "cabeza", "cabezas", "bandeja", "bandejas", "manojo", "ud", "uds",
  "cup", "cups", "tbsp", "tsp", "tablespoon", "tablespoons", "teaspoon", "teaspoons", "oz",
  "lb", "lbs", "pound", "pounds", "pinch", "clove", "cloves", "can", "cans", "stick", "sticks",
  "slice", "slices", "sprig", "sprigs", "handful" }) do
  UNITS[u] = true
end

local function norm(s)
  s = lower(s or "")
  s = s:gsub("^%s+", ""):gsub("[%s:%.]+$", "")
  return s
end

local function in_list(s, list)
  for _, w in ipairs(list) do if s == w then return true end end
  return false
end

local function starts_with_any(s, list)
  for _, w in ipairs(list) do
    if s:sub(1, #w) == w then return true end
  end
  return false
end

local function section_kind(text)
  local t = norm(text)
  -- "Ingredientes: 4 personas" is still the ingredients
  local before_colon = t:match("^([^:]+):")
  for kind, words in pairs(SECTION_WORDS) do
    if in_list(t, words) or (before_colon and in_list(norm(before_colon), words)) then return kind end
  end
  return "other"
end

-- "INGREDIENTES" -> "Ingredientes"; mixed case is kept as written
local function tidy_heading(inlines)
  local s = stringify(inlines)
  if s ~= "" and s == pandoc.text.upper(s) and lower(s) ~= s then
    local l = lower(s)
    return pandoc.Inlines(pandoc.text.upper(pandoc.text.sub(l, 1, 1)) .. pandoc.text.sub(l, 2))
  end
  return inlines
end

-- ---------------------------------------------------------------- quantities
local FRACTIONS = { "½", "¼", "¾", "⅓", "⅔", "⅛", "⅜", "⅝", "⅞", "–", "—" }
local function is_number(s)
  if s == nil or s == "" then return false end
  local t = s
  for _, f in ipairs(FRACTIONS) do t = t:gsub(f, "1") end
  return t:match("^[%d/.,%-]+$") ~= nil and t:match("%d") ~= nil
end

local RANGE_WORDS = { ["o"] = true, ["ó"] = true, ["a"] = true, ["or"] = true, ["to"] = true }

-- Typed fractions in a quantity are set as the real glyph: "1/2 vasito" -> "½ vasito",
-- "1 1/2 tazas" -> "1½ tazas" (both PDF and Word; only inside the marked quantity)
local ASCII_FRACTIONS = { ["1/2"] = "½", ["1/4"] = "¼", ["3/4"] = "¾", ["1/3"] = "⅓", ["2/3"] = "⅔" }
local function compose_fractions(inlines)
  if #inlines >= 3 and inlines[1].t == "Str" and inlines[1].text:match("^%d+$")
      and inlines[2].t == "Space" and inlines[3].t == "Str" and ASCII_FRACTIONS[inlines[3].text] then
    inlines[1] = pandoc.Str(inlines[1].text .. ASCII_FRACTIONS[inlines[3].text])
    inlines:remove(3); inlines:remove(2)
  end
  return inlines
end

-- Wrap the leading "1 kg" / "½" / "250-500 ml" of an ingredient line in a Quantity span.
local function mark_quantity(inlines)
  if #inlines == 0 or inlines[1].t ~= "Str" or not is_number(inlines[1].text) then
    return inlines
  end
  inlines = compose_fractions(pandoc.Inlines(inlines))
  local n = 1
  -- "2 ó 3 hojas", "1 o 2 bandejas": the alternative is part of the quantity
  if #inlines >= 5 and inlines[2].t == "Space" and inlines[3].t == "Str"
      and RANGE_WORDS[lower(inlines[3].text)] and inlines[4].t == "Space"
      and inlines[5].t == "Str" and is_number(inlines[5].text) then
    n = 5
  end
  if #inlines >= n + 2 and inlines[n + 1].t == "Space" and inlines[n + 2].t == "Str" then
    local w = lower(inlines[n + 2].text):gsub("[%.,]$", "")
    if UNITS[w] then n = n + 2 end
  end
  local q, rest = pandoc.Inlines({}), pandoc.Inlines({})
  for i, el in ipairs(inlines) do
    if i <= n then
      if el.t == "Str" and ASCII_FRACTIONS[el.text] then el = pandoc.Str(ASCII_FRACTIONS[el.text]) end
      q:insert(el)
    else
      rest:insert(el)
    end
  end
  local out = pandoc.Inlines({ pandoc.Span(q, { class = "qty" }) })
  out:extend(rest)
  return out
end

local function mark_list_quantities(blocks)
  return blocks:walk({
    BulletList = function(bl)
      for _, item in ipairs(bl.content) do
        local first = item[1]
        if first and (first.t == "Plain" or first.t == "Para") then
          first.content = mark_quantity(first.content)
        end
      end
      return bl
    end,
  })
end

-- ---------------------------------------------------------------- parsing
local function is_source_para(b)
  if b.t ~= "Para" and b.t ~= "Plain" then return false end
  local s = lower(stringify(b))
  if starts_with_any(s, SOURCE_PREFIXES) then return true end
  -- a paragraph that is only a link (old recipes)
  local links, other = 0, 0
  for _, el in ipairs(b.content) do
    if el.t == "Link" then links = links + 1
    elseif el.t ~= "Space" and el.t ~= "SoftBreak" then other = other + 1 end
  end
  return links == 1 and other == 0
end

-- **Raciones:** 2 | **Tiempo:** 1 h  ->  { {key=Inlines, value=Inlines}, ... }
local function parse_meta(b)
  if b.t ~= "Para" and b.t ~= "Plain" then return nil end
  local first = b.content[1]
  if not first or first.t ~= "Strong" or not stringify(first):match(":%s*$") then return nil end
  local pairs_, cur = {}, nil
  local function flush()
    if cur then
      while #cur.value > 0 and (cur.value[1].t == "Space" or cur.value[1].t == "SoftBreak") do cur.value:remove(1) end
      while #cur.value > 0 and (cur.value[#cur.value].t == "Space" or cur.value[#cur.value].t == "SoftBreak") do cur.value:remove(#cur.value) end
      table.insert(pairs_, cur)
    end
  end
  for _, el in ipairs(b.content) do
    if el.t == "Strong" and stringify(el):match(":%s*$") then
      flush()
      local key = stringify(el):gsub(":%s*$", "")
      cur = { key = pandoc.Inlines(key), value = pandoc.Inlines({}) }
    elseif el.t == "Str" and el.text == "|" then
      -- separator
    elseif cur then
      cur.value:insert(el)
    end
  end
  flush()
  if #pairs_ == 0 then return nil end
  return pairs_
end

-- _Marzo 3, 2019_ : a paragraph that is only emphasis (old recipes put the date there)
local function is_byline_para(b)
  if b.t ~= "Para" and b.t ~= "Plain" then return false end
  local emph = 0
  for _, el in ipairs(b.content) do
    if el.t == "Emph" then emph = emph + 1
    elseif el.t ~= "Space" and el.t ~= "SoftBreak" then return false end
  end
  return emph == 1
end

-- Legumbres | Ideal como plato principal  ->  tags: { {key=nil, value=Inlines}, ... }
local function parse_tags(b)
  if b.t ~= "Para" and b.t ~= "Plain" then return nil end
  local text = stringify(b)
  if not text:find("|", 1, true) or #text > 120 then return nil end
  local pairs_, cur = {}, pandoc.Inlines({})
  local function flush()
    while #cur > 0 and (cur[1].t == "Space" or cur[1].t == "SoftBreak") do cur:remove(1) end
    while #cur > 0 and (cur[#cur].t == "Space" or cur[#cur].t == "SoftBreak") do cur:remove(#cur) end
    if #cur > 0 then table.insert(pairs_, { key = nil, value = cur }) end
    cur = pandoc.Inlines({})
  end
  for _, el in ipairs(b.content) do
    if el.t == "Str" and el.text == "|" then flush() else cur:insert(el) end
  end
  flush()
  if #pairs_ < 2 then return nil end
  return pairs_
end

-- source lines stay lines: "Vídeo original: ..." and "Receta completa: ..." written one under
-- the other in the Markdown are two lines, not one run-on sentence
local function keep_lines(b)
  return pandoc.Blocks({ b }):walk({ SoftBreak = function() return pandoc.LineBreak() end })[1]
end

-- "20 minutos⏎Dificultad: Media": a short paragraph of 2-4 short lines where some line is
-- "Key: value" is a little data block, not prose: its line breaks are kept. Normal prose (long
-- lines, or no "Key:" line) is left to flow as Markdown says.
local SHORT_LINE = 40
local function keep_data_lines(blocks)
  return blocks:walk({
    Para = function(p)
      local lines, cur = {}, {}
      for _, el in ipairs(p.content) do
        if el.t == "SoftBreak" then table.insert(lines, cur); cur = {} else table.insert(cur, el) end
      end
      table.insert(lines, cur)
      if #lines < 2 or #lines > 4 then return nil end
      local keyed = false
      for _, l in ipairs(lines) do
        local txt = stringify(pandoc.Inlines(l))
        if utf8.len(txt) > SHORT_LINE then return nil end
        if txt:match("^[^:]+:%s+%S") then keyed = true end
      end
      if not keyed then return nil end
      return pandoc.Para(p.content:walk({ SoftBreak = function() return pandoc.LineBreak() end }))
    end,
  })
end

local function is_note_para(b)
  if b.t ~= "Para" then return false end
  local first = b.content[1]
  return first and first.t == "Strong" and in_list(norm(stringify(first)), NOTE_LEADS)
end

local function guess_lang(doc, text_sample)
  local given = doc.meta["lang"] and stringify(doc.meta["lang"]) or ""
  if given ~= "" then return given:sub(1, 2) end
  local s = lower(text_sample)
  local best, score = nil, 0
  for lang, words in pairs(LANG_HINTS) do
    local n = 0
    for _, w in ipairs(words) do if s:find(w, 1, true) then n = n + 1 end end
    if n > score then best, score = lang, n end
  end
  if best then return best end
  local fallback = doc.meta["recipe-lang"] and stringify(doc.meta["recipe-lang"]) or ""
  return fallback ~= "" and fallback or "es"
end

local function parse(doc)
  local r = { title = nil, source = pandoc.Blocks({}), meta = {}, intro = pandoc.Blocks({}), sections = {} }
  local cur = nil
  local sample = {}
  for _, b in ipairs(doc.blocks) do
    if b.t == "Header" and b.level == 1 and not r.title and #r.sections == 0 then
      r.title = tidy_heading(b.content)
    elseif b.t == "Header" and b.level == 2 then
      cur = { kind = section_kind(stringify(b.content)), title = tidy_heading(b.content), body = pandoc.Blocks({}) }
      table.insert(r.sections, cur)
      table.insert(sample, stringify(b.content))
    elseif cur then
      cur.body:insert(b)
    else
      local m = parse_meta(b)
      local tags = not m and parse_tags(b)
      if m then
        for _, p in ipairs(m) do table.insert(r.meta, p); table.insert(sample, stringify(p.key)) end
      elseif tags then
        for _, p in ipairs(tags) do table.insert(r.meta, p) end
      elseif is_source_para(b) or (#r.intro == 0 and is_byline_para(b)) then
        r.source:insert(keep_lines(b))
        table.insert(sample, stringify(b))
      elseif b.t ~= "HorizontalRule" then
        r.intro:insert(b)
      end
    end
  end
  -- no H2 at all (a bare list and a paragraph): the first list is the ingredients, what follows
  -- it a section without title; nothing is added or reordered
  if #r.sections == 0 then
    for i, b in ipairs(r.intro) do
      if b.t == "BulletList" then
        local before, after = pandoc.Blocks({}), pandoc.Blocks({})
        for j, x in ipairs(r.intro) do
          if j < i then before:insert(x) elseif j > i then after:insert(x) end
        end
        r.intro = before
        table.insert(r.sections, { kind = "ingredients", title = nil, body = pandoc.Blocks({ b }) })
        if #after > 0 then table.insert(r.sections, { kind = "other", title = nil, body = after }) end
        break
      end
    end
  end
  if not r.title then
    local fb = doc.meta["fallback-title"] and stringify(doc.meta["fallback-title"]) or "Receta"
    r.title = pandoc.Inlines(fb)
  end
  r.lang = guess_lang(doc, table.concat(sample, " "))
  return r
end

-- ---------------------------------------------------------------- images
local function absolute_images(blocks, dir)
  if dir == "" then return blocks end
  return blocks:walk({
    Image = function(img)
      local src = img.src
      if not src:match("^%a[%w+.-]*:") and not src:match("^/") then
        img.src = dir .. "/" .. src
      end
      return img
    end,
  })
end

-- ---------------------------------------------------------------- Typst output
-- Typst markup that is safe to put between [ and ]: a hard line break at the very end
-- ("text  " in Markdown) is written as "\", which would escape the closing bracket.
local function trimmed(s)
  s = s:gsub("%s+$", "")
  if s:sub(-1) == "\\" then s = s .. "\n" end
  return s
end

local function typst_inlines(inl)
  return trimmed(pandoc.write(pandoc.Pandoc({ pandoc.Plain(inl) }), "typst"))
end

local function typst_blocks(bl)
  return trimmed(pandoc.write(pandoc.Pandoc(bl), "typst"))
end

local function typst_tag_blocks(blocks)
  -- quantities -> #qty[..];  old "**NOTA:** ..." paragraphs -> #note-block[..]
  blocks = blocks:walk({
    Span = function(sp)
      if sp.classes:includes("qty") then
        local out = pandoc.Inlines({ pandoc.RawInline("typst", "#qty[") })
        out:extend(sp.content)
        out:insert(pandoc.RawInline("typst", "];"))
        return out
      end
    end,
  })
  local out = pandoc.Blocks({})
  for _, b in ipairs(blocks) do
    if is_note_para(b) then
      out:insert(pandoc.RawBlock("typst", "#note-block["))
      out:insert(b)
      out:insert(pandoc.RawBlock("typst", "]"))
    else
      out:insert(b)
    end
  end
  return out
end

local function count_items(blocks)
  local n = 0
  for _, b in ipairs(blocks) do
    if b.t == "BulletList" or b.t == "OrderedList" then n = n + #b.content end
  end
  return n
end

local function has_image(blocks)
  local found = false
  pandoc.Blocks(blocks):walk({ Image = function(img) found = true; return img end })
  return found
end

local function typst_content(blocks)
  return "[" .. typst_blocks(typst_tag_blocks(pandoc.Blocks(blocks))) .. "]"
end

-- ingredients -> units: (head: [..]) | (item: [..], subs: ([..], ..)) | (text: [..])
local function typst_ingredient_units(blocks)
  local units, items = {}, 0
  local function add_item(item)
    local first, subs, extra = item[1], {}, pandoc.Blocks({})
    for k = 2, #item do
      local b = item[k]
      if b.t == "BulletList" or b.t == "OrderedList" then
        for _, sub in ipairs(b.content) do table.insert(subs, typst_content(sub)) end
      else
        extra:insert(b)
      end
    end
    -- "Verduras:" with its own list under it is a group title, not an ingredient
    if first and (first.t == "Plain" or first.t == "Para") and stringify(first):match(":%s*$")
        and #subs > 0 and #extra == 0 then
      table.insert(units, "(head: " .. typst_content({ pandoc.Plain(first.content) }) .. ")")
      for k = 2, #item do
        if item[k].t == "BulletList" or item[k].t == "OrderedList" then
          for _, sub in ipairs(item[k].content) do
            items = items + 1
            table.insert(units, "(item: " .. typst_content(sub) .. ", subs: ())")
          end
        end
      end
      return
    end
    items = items + 1
    local main = pandoc.Blocks({ first }); main:extend(extra)
    table.insert(units, "(item: " .. typst_content(main) .. ", subs: (" ..
      table.concat(subs, ", ") .. (#subs > 0 and "," or "") .. "))")
  end
  for _, b in ipairs(blocks) do
    if b.t == "Header" then
      table.insert(units, "(head: " .. typst_content({ pandoc.Plain(b.content) }) .. ")")
    elseif b.t == "BulletList" or b.t == "OrderedList" then
      for _, item in ipairs(b.content) do add_item(item) end
    else
      table.insert(units, "(text: " .. typst_content({ b }) .. ")")
    end
  end
  return units, items
end

-- steps -> #step(n, image: bool)[..] for every numbered item; other blocks as they are
local function typst_steps(blocks)
  local out = {}
  for _, b in ipairs(blocks) do
    if b.t == "OrderedList" then
      local n = b.listAttributes and b.listAttributes.start or b.start or 1
      for _, item in ipairs(b.content) do
        table.insert(out, "#step(" .. n .. ", image: " .. tostring(has_image(item)) .. ")" ..
          typst_content(item))
        n = n + 1
      end
    else
      table.insert(out, typst_blocks(typst_tag_blocks(pandoc.Blocks({ b }))))
    end
  end
  return table.concat(out, "\n\n")
end

local function to_typst(r)
  local L = {}
  local function add(s) table.insert(L, s) end
  add("#recipe(")
  add('  lang: "' .. r.lang .. '",')
  add("  title: [" .. typst_inlines(r.title) .. "],")
  if #r.source > 0 then add("  source: [" .. typst_blocks(r.source) .. "],") end
  if #r.meta > 0 then
    add("  meta: (")
    for _, p in ipairs(r.meta) do
      local key = p.key and ("[" .. typst_inlines(p.key) .. "]") or "none"
      add("    (" .. key .. ", [" .. typst_inlines(p.value) .. "]),")
    end
    add("  ),")
  end
  if #r.intro > 0 then add("  intro: [" .. typst_blocks(typst_tag_blocks(r.intro)) .. "],") end
  add("  sections: (")
  for _, s in ipairs(r.sections) do
    local title = s.title and ("[" .. typst_inlines(s.title) .. "]") or "none"
    if s.kind == "ingredients" then
      local units, items = typst_ingredient_units(mark_list_quantities(s.body))
      add('    (kind: "ingredients", items: ' .. items .. ", title: " .. title .. ", units: (")
      for _, u in ipairs(units) do add("      " .. u .. ",") end
      add("    )),")
    elseif s.kind == "steps" then
      add('    (kind: "steps", title: ' .. title .. ", body: [")
      add(typst_steps(s.body))
      add("    ]),")
    else
      add('    (kind: "' .. s.kind .. '", items: ' .. count_items(s.body) .. ", title: " ..
        title .. ", body: [")
      add(typst_blocks(typst_tag_blocks(s.body)))
      add("    ]),")
    end
  end
  add("  ),")
  add(")")
  return table.concat(L, "\n")
end

-- ---------------------------------------------------------------- Word output
local function styled(style, blocks)
  return pandoc.Div(blocks, { ["custom-style"] = style })
end

local function docx_tag_blocks(blocks, style)
  blocks = blocks:walk({
    Span = function(sp)
      if sp.classes:includes("qty") then
        return pandoc.Span(sp.content, { ["custom-style"] = "Quantity" })
      end
    end,
  })
  local out = pandoc.Blocks({})
  for _, b in ipairs(blocks) do
    if is_note_para(b) then
      out:insert(styled("Note", { b }))
    elseif style and (b.t == "BulletList" or b.t == "OrderedList" or b.t == "Para" or b.t == "Plain") then
      out:insert(styled(style, { b }))
    else
      out:insert(b)
    end
  end
  return out
end

local SECTION_STYLE = { ingredients = "Ingredient", steps = "Step", notes = "Note" }

-- Word sizes a picture to the full text width and then indents it with its list item, so it
-- overflows the right margin; a share of the text width keeps it inside, the same for all.
local DOCX_IMAGE_WIDTH = "85%"

-- A step with a photo: its text (and sub-bullets) take "Step With Photo", which is "Step" kept
-- with the next paragraph, so Word never puts a page break between the step and its photo.
local function keep_steps_with_photos(blocks)
  return blocks:walk({
    OrderedList = function(ol)
      for i, item in ipairs(ol.content) do
        if has_image(item) then
          local out, before = pandoc.Blocks({}), pandoc.Blocks({})
          local seen = false
          for _, b in ipairs(item) do
            if not seen and has_image({ b }) then
              seen = true
              if #before > 0 then out:insert(styled("Step With Photo", before)) end
              out:insert(b)
            elseif seen then out:insert(b) else before:insert(b) end
          end
          ol.content[i] = out
        end
      end
      return ol
    end,
  })
end

-- Word gets the same small typesetting the PDF template does with show rules:
--   "8-10" -> "8–10"; "10 minutos", "180 °C" never split; "Crockpot - Dolce" never breaks at the dash
local NBSP = "\u{00A0}"
local NBSP_UNITS = {}
for _, u in ipairs({ "g", "kg", "mg", "ml", "cl", "dl", "l", "cm", "mm", "min", "minuto", "minutos",
  "h", "hora", "horas", "segundo", "segundos", "minute", "minutes", "hour", "hours", "second",
  "seconds", "kcal", "°c", "°f", "ºc", "lb", "oz" }) do NBSP_UNITS[u] = true end
local DASHES = { ["-"] = true, ["–"] = true, ["—"] = true }

-- Emoji ("😱" in a video title): Word fonts have no glyph for them and print a box; the PDF drops
-- them too (no font for them), so both formats agree.
local function is_emoji(c)
  return (c >= 0x1F000 and c <= 0x1FAFF) or (c >= 0x2600 and c <= 0x27BF) or c == 0xFE0F or c == 0x200D
end
local function strip_emoji(t)
  if not t:find("[\xE2\xEF\xF0]") then return t end
  local out = {}
  for _, c in utf8.codes(t) do
    if not is_emoji(c) then out[#out + 1] = utf8.char(c) end
  end
  return table.concat(out)
end

local function docx_typography(inl)
  local out = pandoc.Inlines({})
  for i, el in ipairs(inl) do
    if el.t == "Str" then
      local t = strip_emoji(el.text)
      for _ = 1, 3 do t = t:gsub("(%d)%-(%d)", "%1–%2") end
      el = pandoc.Str(t)
    elseif el.t == "Space" then
      local prev, nxt = inl[i - 1], inl[i + 1]
      local unit = nxt and nxt.t == "Str" and lower(nxt.text):gsub("[%.,;:%)]+$", "")
      if prev and prev.t == "Str" and prev.text:match("%d$") and unit and NBSP_UNITS[unit] then
        el = pandoc.Str(NBSP)
      elseif (nxt and nxt.t == "Str" and DASHES[nxt.text]) or (prev and prev.t == "Str" and DASHES[prev.text]) then
        el = pandoc.Str(NBSP)
      end
    end
    out:insert(el)
  end
  return out
end

-- Ingredient sub-bullets ("Mejor de variedad agria") become "Ingredient Note" paragraphs:
-- smaller and greyer, aligned with the ingredient text, on the same tint, so they never read as
-- another ingredient. A "Verduras:" item keeps its list: those are ingredients of a group.
local function ingredient_notes(blocks)
  for _, b in ipairs(blocks) do
    if b.t == "BulletList" or b.t == "OrderedList" then
      for i, item in ipairs(b.content) do
        local head = item[1] and stringify(item[1]) or ""
        if not head:match(":%s*$") then
          local out = pandoc.Blocks({})
          for _, x in ipairs(item) do
            if x.t == "BulletList" then
              local notes = pandoc.Blocks({})
              for _, sub in ipairs(x.content) do notes:extend(sub) end
              out:insert(styled("Ingredient Note", notes))
            else
              out:insert(x)
            end
          end
          b.content[i] = out
        end
      end
    end
  end
  return blocks
end

local function to_docx(r)
  local out = pandoc.Blocks({})
  out:insert(pandoc.Header(1, r.title))
  if #r.source > 0 then out:insert(styled("Recipe Source", r.source)) end
  if #r.meta > 0 then
    local inl = pandoc.Inlines({})
    for i, p in ipairs(r.meta) do
      if i > 1 then inl:extend({ pandoc.Space(), pandoc.Str("·"), pandoc.Space() }) end
      if p.key then
        -- a named character style, not direct bold: the look stays in reference.docx
        inl:insert(pandoc.Span(p.key, { ["custom-style"] = "Recipe Meta Label" }))
        inl:insert(pandoc.Space())
      end
      inl:extend(p.value)
    end
    out:insert(styled("Recipe Meta", { pandoc.Para(inl) }))
  end
  if #r.intro > 0 then out:insert(styled("Recipe Intro", docx_tag_blocks(r.intro))) end
  for _, s in ipairs(r.sections) do
    if s.title then out:insert(pandoc.Header(2, s.title)) end
    local body = s.body
    if s.kind == "ingredients" then body = mark_list_quantities(body) end
    if SECTION_STYLE[s.kind] then
      -- pandoc gives tight list items the "Compact" style whatever the enclosing custom-style;
      -- as paragraphs they take the section's style (spacing comes from that style)
      body = body:walk({ Plain = function(p) return pandoc.Para(p.content) end })
    end
    if s.kind == "steps" then body = keep_steps_with_photos(body) end
    if s.kind == "ingredients" then body = ingredient_notes(body) end
    out:extend(docx_tag_blocks(body, SECTION_STYLE[s.kind]))
  end
  return out:walk({
    Image = function(img)
      if not img.attributes.width then img.attributes.width = DOCX_IMAGE_WIDTH end
      return img
    end,
    -- **cues** and *Sugerencia:* as Word's own character styles, not direct bold/italic
    Strong = function(el) return pandoc.Span(el.content, { ["custom-style"] = "Strong" }) end,
    Emph = function(el) return pandoc.Span(el.content, { ["custom-style"] = "Emphasis" }) end,
  }):walk({ Inlines = docx_typography })
end

-- ---------------------------------------------------------------- entry point
-- A spaced hyphen used as a dash ("Goulash - Dolce Gelucha") is set as an en dash, in both formats.
local function spaced_dashes(blocks)
  return blocks:walk({
    Inlines = function(inl)
      for i = 2, #inl - 1 do
        local el = inl[i]
        if el.t == "Str" and el.text == "-" and inl[i - 1].t == "Space" and inl[i + 1].t == "Space" then
          inl[i] = pandoc.Str("–")
        end
      end
      return inl
    end,
  })
end

-- A hard line break at the end of a paragraph (two trailing spaces in Markdown) shows nothing in
-- the PDF but leaves an empty line in Word: drop it.
local function trailing_breaks(blocks)
  local function trim(el)
    while #el.content > 0 do
      local t = el.content[#el.content].t
      if t ~= "LineBreak" and t ~= "SoftBreak" and t ~= "Space" then break end
      el.content:remove(#el.content)
    end
    return el
  end
  return blocks:walk({ Para = trim, Plain = trim })
end

local DOCX_REGIONS = { es = "es-ES", en = "en-GB", fr = "fr-FR", it = "it-IT", pt = "pt-PT", de = "de-DE" }

function Pandoc(doc)
  local target = doc.meta["export-target"] and stringify(doc.meta["export-target"]) or "typst"
  local dir = doc.meta["recipe-dir"] and stringify(doc.meta["recipe-dir"]) or ""
  doc.blocks = trailing_breaks(spaced_dashes(keep_data_lines(absolute_images(doc.blocks, dir))))
  local r = parse(doc)
  local meta = doc.meta
  meta["recipe-title"] = pandoc.MetaInlines(r.title)
  meta["recipe-lang"] = pandoc.MetaString(r.lang)
  if target == "typst" then
    return pandoc.Pandoc({ pandoc.RawBlock("typst", to_typst(r)) }, meta)
  end
  -- the recipe's own language on every run (a book may mix languages): spelling and hyphenation
  local region = DOCX_REGIONS[r.lang] or r.lang
  return pandoc.Pandoc({ pandoc.Div(to_docx(r), { lang = region }) }, meta)
end
