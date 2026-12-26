# Roboto

The source is [Roboto from Google Fonts](https://github.com/google/fonts/tree/main/ofl/roboto),
originally supplied as `Roboto[wdth,wght].ttf` on 2026-09-26. Copyright 2011
The Roboto Project Authors. Both local WOFF2 files are distributed under the
[SIL Open Font License 1.1](OFL-Roboto.txt). The release includes the same
notice at `/font-licenses/Roboto-OFL.txt`.

## Files and coverage

- `Roboto-variable.woff2` is the unchanged local source and fallback for
  additional characters. Its SHA-256 is
  `fcc0a40fd74463539ac8162930eac3c9fc76395c8c1f2a98cdaf1a21dab23270`.
- `Roboto-latin-variable.woff2` contains 235 mapped code points and 370 glyphs
  in 44,256 bytes. Its SHA-256 is
  `e9b640ab65084acafa0dcc6bdd09975c6a67bef8585e6ac2f6c3eb0fddd4e8ba`.

The Latin file uses Roboto's normal width and keeps the continuous 100–900
weight axis, TrueType hinting, kerning, ligatures and tabular figures. Coverage
includes printable ASCII, Latin-1, combining accents, punctuation and the
minus sign. The range covers the Roboto characters in the HTML, scripts,
styles, catalogue and gallery. Chinese text, arrows and ㎡ continue to use
system fonts. Keep the two CSS ranges disjoint when extending the UI.

## Reproduction

Use Python 3.12, fontTools 4.63.0 and brotlicffi 1.1.0.0 with this directory
as the working directory. Subset before pinning the width to its default.
The original metadata and timestamp are retained.

```python
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

font = TTFont("Roboto-variable.woff2", recalcTimestamp=False)
options = subset.Options()
options.name_IDs = ["*"]
options.name_languages = ["*"]
options.glyph_names = True
options.notdef_outline = True
options.hinting = True
options.layout_features = [
    "ccmp", "liga", "clig", "calt", "kern", "mark", "mkmk",
    "tnum", "pnum", "lnum", "locl", "cpsp",
]
ranges = [(0x20, 0x7E), (0xA0, 0xFF), (0x300, 0x323), (0x2000, 0x203F), (0x2212, 0x2212)]
points = {code for first, last in ranges for code in range(first, last + 1)}
subsetter = subset.Subsetter(options=options)
subsetter.populate(unicodes=points.intersection(font.getBestCmap()))
subsetter.subset(font)
instantiateVariableFont(font, {"wdth": 100}, inplace=True)
font.flavor = "woff2"
font.save("Roboto-latin-variable.woff2")
```

To verify a rebuild, compare the file hash and inspect the mapped characters
against the current UI text. Check the small labels at weights 400–700,
including `Plaza Café`, `49L`, `²`, `×`, `›` and `−`.
