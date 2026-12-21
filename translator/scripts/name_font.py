"""Build the small display font for Ren'Py 7.5 without runtime shaping support."""
import hashlib
import json
from pathlib import Path

import uharfbuzz as hb
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "vendor/noto"
EM = 1000


def name_glyph(code, text):
    path = SOURCES / (code + ".ttf")
    source = TTFont(path)
    font = hb.Font(hb.Face(path.read_bytes()))
    # Freeze joining, combining marks and visual order in a *single* vector
    # glyph. This is only for fixed language names, never arbitrary input.
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf)
    if not buf.glyph_infos or any(not g.codepoint for g in buf.glyph_infos):
        raise ValueError(f"Incomplete name font for {code}")
    pen = TTGlyphPen(None)
    glyphs = source.getGlyphSet()
    scale = EM / font.face.upem
    x = 0
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        glyph = glyphs[source.getGlyphName(info.codepoint)]
        glyph.draw(TransformPen(pen, (scale, 0, 0, scale,
                                     (x + pos.x_offset) * scale, pos.y_offset * scale)))
        x += pos.x_advance
    result = pen.glyph()
    result.recalcBounds(None)
    width = round(scale * x)
    if not result.numberOfContours or not 0 < width <= 12500:
        raise ValueError(f"Invalid metrics for {code}")
    return result, (width, result.xMin)


def build_font(path):
    import sys
    sys.path.insert(0, str(ROOT / "engine"))
    from live import NAME_GLYPHS
    catalog = json.loads((ROOT / "vendor/coc2/languages.json").read_text())
    names = {code: label for code, _, label in catalog}
    # A changed label requires rechecking DejaVu coverage and shaping.
    fingerprint = hashlib.sha256(json.dumps(sorted(names.items())).encode()).hexdigest()
    if len(names) != len(catalog) or fingerprint != "38120b2d6f9dc4d32260cd92ec38f291414746c37001b14d54a7f297414bea3e":
        raise ValueError("Review language name coverage before updating the catalog")
    empty = TTGlyphPen(None).glyph()
    outlines = {".notdef": empty, "space": empty}
    metrics = {".notdef": (500, 0), "space": (318, 0)}
    cmap = {32: "space"}
    for code, char in NAME_GLYPHS.items():
        glyph = "name." + code
        cmap[ord(char)] = glyph
        outlines[glyph], metrics[glyph] = name_glyph(code, names[code])
    builder = FontBuilder(EM, isTTF=True)
    builder.setupGlyphOrder(list(outlines))
    builder.setupCharacterMap(cmap)
    builder.setupGlyf(outlines)
    builder.setupHorizontalMetrics(metrics)
    builder.setupHorizontalHeader(ascent=960, descent=-300)
    builder.setupNameTable(dict(familyName="VN Ravager Names", styleName="Regular",
                                fullName="VN Ravager Names Regular", psName="VNRavagerNames-Regular",
                                licenseDescription="SIL Open Font License 1.1. See OFL.txt."))
    builder.setupOS2(sTypoAscender=960, sTypoDescender=-300, usWinAscent=960, usWinDescent=300)
    builder.setupPost()
    builder.font["head"].created = builder.font["head"].modified = 3800000000
    builder.font.recalcTimestamp = False
    builder.save(path)
    check = TTFont(path)
    if check.getBestCmap() != cmap or len(cmap) != len(NAME_GLYPHS) + 1:
        raise ValueError("Name font read-back failed")
