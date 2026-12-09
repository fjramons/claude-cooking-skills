# Recipe template

`${CLAUDE_SKILL_DIR}` in these files means the skill folder shown in SKILL.md.

Write the recipe in the recipe language. Use the headings and labels of that language from the
table below; for a language not listed, translate them naturally. If the folder's existing recipes
or `RECIPE_STYLE_EXAMPLE` use other wording for the same thing, these headings still win (the
reviewer checks them); copy everything else about their style.

| | es | en |
|---|---|---|
| Source line | `Vídeo original:` | `Original video:` |
| Published | `publicado DD/MM/AAAA` | `published Month D, YYYY` |
| Servings / time / difficulty | `**Raciones:**`, `**Tiempo:**`, `**Dificultad:**` | `**Serves:**`, `**Time:**`, `**Difficulty:**` |
| Ingredients | `## Ingredientes` | `## Ingredients` |
| Method | `## Pasos` | `## Method` |
| Notes | `## Notas` | `## Notes` |
| Optional | `(opcional)` | `(optional)` |
| Suggestion | `*Sugerencia:*` | `*Suggestion:*` |

## Skeleton (shown in Spanish)

```markdown
# Nombre del plato

Vídeo original: [Título del vídeo — Autor](URL) (mm:ss, publicado DD/MM/AAAA)
<!-- If the source is not YouTube, name it: [Título — Autor, TikTok](URL). Unknown date: omit "publicado …".
     If a recipe page was used, add a second line: Receta completa: [Título — Sitio](URL). -->

**Raciones:** … | **Tiempo:** … | **Dificultad:** …
<!-- Only what the video states or what can be deduced safely; omit the rest. Other useful facts
     (the pot or appliance used) may go on this line too. -->

## Ingredientes

- Cantidad + unidad + ingrediente, preparación (p. ej. «1 cebolla morada, en juliana»).
  - Sub-viñeta para alternativas, variedades o detalles (p. ej. «Se puede usar cebolla blanca»).
- (opcional) Ingrediente opcional.
- Sal y pimienta al gusto.

## Pasos

1. Un paso por acción principal, con la voz del recetario (ver style.md).
   - Sub-viñetas para detalles necesarios para no equivocarse.
2. Tiempos, fuego y señales de punto en **negrita**: **fuego medio**, **5 minutos**, **hasta que esté dorada**.

   ![Qué debe verse en este paso](assets/slug-plato-autor-AAAAMMDD-01-que-muestra.jpg)
   <!-- 1-3 images in the whole recipe, only if they prevent a mistake. -->
3. …

## Notas

- Información nutricional, variantes, consejos del autor que sí afecten al resultado.
- Discrepancias entre vídeo y descripción, y cómo se han resuelto.
- Equivalencias de unidades si se convirtieron (p. ej. «1 cup = 240 ml»).
```
