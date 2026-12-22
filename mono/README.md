# Inter Mono

A monospace variant of Inter, built from the Inter Glyphs sources in this
repo (`src/Inter-Roman.glyphspackage`, `src/Inter-Italic.glyphspackage`).
Inter letterforms and design language throughout — the relationship is
"mono sibling of Inter", nothing else.

Start-over build, 2026-12-21. Earlier transform attempts were discarded.

## Build

```
.venv-mono/bin/python mono/build_mono.py   # fonts -> mono/dist/
.venv-mono/bin/python mono/specimen.py     # mono/specimen.png
```

Outputs Regular / Bold / Italic / Bold Italic, TTF + WOFF2, for both
**Inter Mono** and **Inter** (proportional, with the new alternates below).
Proportional Bold is wght 670, Inter's own Bold location; Inter Mono
Regular/Bold are interpolated heavier (wght ~480 / ~730) for terminal
presence.

## Mono design

- Cell 1229 units at 2048 UPM (0.6em).
- Narrow/medium letters expand horizontally toward a common outline
  width (~1000 lower, ~1040 upper, capped) so they fill the cell with
  even sidebearings instead of floating in it.
- Wide glyphs: horizontal remap with stem columns preserved exactly and
  counters compressed (column-ink profile). No blanket condensing.
- W/w redrawn as four diagonal strokes at Inter height/stem weight,
  flat bottom vertices and middle peak (diagonals cannot be remapped
  without thinning; two-V version gave spiky crowns).
- t/f/j redrawn with mono mechanics (off-centre stem, balanced
  crossbar, curved t tail, f top terminal, j dot over stem with
  hooked descender); W/w middle peak lowered so counters stay open;
  @ is a compact ring with readable inner single-story a and tail
  sweep, modelled on Berkeley Mono's approach in Inter stem weight
  (not Berkeley outlines). r shoulder widened, i dot enlarged.
  I/l use Inter's own disambiguation forms by default
  (serifed `I.1`, tailed `l.ss02` — Inter's ss02/cv05/cv08), so
  I/l/1 are distinct in Inter's design language.
- Box arcs are proper filleted corners tangent to both arms.
  Braille dots enlarged to standard cell proportions. Segmented
  digits (1FBF0–1FBF9) are gapped seven-segment polygons.
  Kerning/cpsp/dlig/calt removed; fixed-pitch + PANOSE mono set.
- Every glyph advance is 1229 except combining marks (0).

## Seven / zero stylings (both Inter and Inter Mono)

| Feature | Glyph |
|---|---|
| `cv17` | slashed seven |
| `zero` | visible ink-slash zero (Inter's existing feature; **default in Inter Mono**) |
| `cv18` | invisible-slash zero: exact boolean inverse of the visible slash (same angle/position/width, negative space instead of ink) |
| `cv19` | plain zero (Inter Mono only) |

## Unicode coverage (Inter Mono)

Inter itself has **no** Box Drawing, Block Elements, or Braille. Those are
drawn fresh here, tiling at the cell (x 0–1280, y −494–1984, the font's
line height), line weights from Inter's stem. Italic styles keep them
upright. Audited against the glyph-set checklist at
<https://cte.pcp.ovh/glyphs.toml.txt> (data only):

| Set | Coverage |
|---|---|
| ascii | 95/96 (DEL unmapped, as in Inter) |
| box 2500–257F | 128/128 |
| blocks 2580–259F | 32/32 |
| braille 2800–28FF | 256/256 |
| sextants 1FB00–1FB3B | 60/60 |
| poly diagonals 1FB3C–1FB6F | 52/52 |
| legacy 1FB00–1FBFF | 185/256 (through 1FBAF + segmented digits; pictorial 1FBB0+ not drawn) |
| default / smooth / dither sets | full |
| balanced | 139/337 (octants missing, see below) |
| detailed | 304/1090 |
| arrows 2190–21FF | 28/112 (Inter's own) |
| geo 25A0–25FF | 23/96 (Inter's own) |
| misc 2600–26FF | 9/256 (Inter's own) |
| math 2980–29FF | 0/128 |
| octants 1CD20–1CDE5 | 0/198 (newer Unicode than local data) |
| legacy2 1CC00–1CEBF, large 1CE1A–1CE50 | 0 (same) |
| geo2 1F780–1F7FF, misc2 1FA00–1FA6F, yijing 4DC0–4DFF | 0 |

All of Inter's own coverage is preserved (2852 codepoints proportional,
3453 in Mono Regular). No CJK (Inter has none; falls back). Combining
marks keep zero advance.

Powerline: not added — Inter's PUA E0A0+ is already occupied by its own
case/numerator alternates, so Powerline separators would hijack them.

## Emoji

No emoji garbage: no CBDT/sbix/COLR/CPAL/SVG tables, no emoji codepoints
added, no VS15/VS16/ZWJ in cmap, `.notdef` untouched. Emoji fall back to
the system emoji font. Monochrome symbols Inter already has (★ ♥ ✓ etc.)
stay. Emoji is a future separate consideration, if ever.
