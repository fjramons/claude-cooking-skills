# Writing style

`${CLAUDE_SKILL_DIR}` in these files means the skill folder shown in SKILL.md.

## Voice

Use the usual voice of a cookbook in the recipe language, unless the folder's recipes or
`RECIPE_STYLE_EXAMPLE` show another one consistently:

- Spanish: first person plural, present tense («Pochamos la cebolla…», «Añadimos…»).
- English: imperative («Soften the onion…», «Add…»).
- Other languages: the imperative or the form their cookbooks use; keep it the same throughout.

## Rules

- One main action per numbered step; sub-bullets only for details that prevent a mistake.
- Times, heat and doneness cues in **bold**.
- Same name for the same ingredient everywhere; uniform units. With `RECIPE_UNITS=metric`: g, ml,
  °C, tablespoon, teaspoon. With `us`: cups, oz, °F. When you convert, list **every** converted
  quantity with its original measure in one Notes line (e.g. «Medidas originales: 2 lb de pollo
  = 900 g; ¾ cup de agua = 180 ml; 350 °F = 175 °C»), so the reader can check the conversion.
- Never invent quantities, times or temperatures. A vague source stays vague, plus the observable
  doneness cue («hasta que la cebolla esté transparente» / «until the onion is translucent»).
  Assumptions go to Notes, marked as a suggestion.
- No video jargon (subscribe, links, discount codes, «como veis» / "as you can see"), no trivia
  that does not help cook, not a single filler sentence.

## File names

- Recipe: `<Descriptive title> - <Author> - <YYYYMMDD>.md`, with the publication date of the video
  (`date` in `video.json`). The title names the dish, not the video's clickbait. Use the author's
  display name; drop characters not allowed in file names (`/ \ : * ? " < > |`).
- No publication date (`date_source: none`): `<Descriptive title> - <Author>.md`, and say in the
  report that the site gives no date.
- If a file with that name exists, do not overwrite it: ask whether to replace it or add a suffix.

## Images

- 1-3 per recipe, only where a picture prevents a mistake the text cannot (cut, doneness, final
  look). Never decorative, never the author's face, never captions with advertising.
- In `assets/` inside the recipes folder, names without spaces, lower case, no accents:
  `<dish-slug>-<author-slug>-<YYYYMMDD>-NN-<what-it-shows>.jpg`
  (e.g. `chickpeas-eggs-maydenfit-20261012-01-onion-julienne.jpg`; without a date, leave it out).
- Under the step they illustrate, indented inside it, with a blank line before and after:
  `   ![What to look for](assets/<file>.jpg)`. The alt text says what to notice.
