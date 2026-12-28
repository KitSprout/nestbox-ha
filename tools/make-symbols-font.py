"""Make nestbox/rootfs/opt/nestbox/web/nestbox-symbols.woff2, the panel's symbols for devices that lack them.

    uv run --no-project --with fonttools --with brotli python tools/make-symbols-font.py NotoSansSymbols2-Regular.ttf OUT

The source is Noto Sans Symbols 2 (https://github.com/notofonts/symbols, SIL Open Font License 1.1, beside the font).
The logo and the sign of the panel's menu, U+2261, are drawn here: many fonts have the sign small or low in the line. Each symbol is fitted to one cell of a terminal, so that it does not run into the next one.
"""

import math
import sys

from fontTools import subset
from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

# What Claude Code draws with, and its neighbours. The font lacks some of them, which are left out.
WANTED = [
    *range(0x23E9, 0x23FB),
    *map(ord, "●○◯◉◎◌☐☑☒✓✔✕✖✗✘⚠✢✣✤✥✦✧✱✲✳✴✵✶✷✸✹✺✻✼✽✾❋⬤⭘⏎⌘⚡★☆"),
]
SPARE = [
    ord(c) for c in "✿❀❁❂❃❄❅❆"
]  # in the source, and not wanted: their places go to what is drawn here
CELL = 0.55  # the width of a cell in em; that of a narrow font, so that a symbol fits in every one

source, target = sys.argv[1:]
font = TTFont(source)
options = subset.Options()
options.hinting = False
options.layout_features = []
options.name_IDs = ["*"]
options.drop_tables += ["GSUB", "GPOS", "GDEF"]
subsetter = subset.Subsetter(options)
subsetter.populate(
    unicodes=[code for code in [*WANTED, *SPARE] if code in font.getBestCmap()]
)
subsetter.subset(font)

em = font["head"].unitsPerEm
cell = round(em * CELL)
drawn = font.getGlyphSet()
fitted = {}
for name in font.getGlyphOrder():
    bounds = BoundsPen(drawn)
    drawn[name].draw(bounds)
    if name == ".notdef" or not bounds.bounds:
        continue
    left, bottom, right, top = bounds.bounds
    scale = min(1, cell * 0.96 / (right - left))
    pen = TTGlyphPen(None)
    x = cell / 2 - scale * (left + right) / 2
    y = em * 0.35 - scale * (bottom + top) / 2
    drawn[name].draw(TransformPen(pen, (scale, 0, 0, scale, x, y)))
    fitted[name] = pen.glyph()
for name, glyph in fitted.items():
    font["glyf"][name] = glyph
    glyph.recalcBounds(font["glyf"])
    font["hmtx"][name] = (cell, glyph.xMin)


def place(pen, code=None):
    """Put a drawn glyph in the place of a spare symbol, under a code of its own if it has one; return its name."""
    spare = SPARE.pop()
    name = font.getBestCmap()[spare]
    font["glyf"][name] = pen.glyph()
    font["glyf"][name].recalcBounds(font["glyf"])
    font["hmtx"][name] = (cell, font["glyf"][name].xMin)
    for table in font["cmap"].tables:
        if spare in table.cmap:
            del table.cmap[spare]
            if code is not None:
                table.cmap[code] = name
    return name


# The menu's sign: three bars around the middle of the line.
pen = TTGlyphPen(None)
for middle in (0.15, 0.35, 0.55):
    low, high = (round(em * (middle + side * 0.035)) for side in (-1, 1))
    pen.moveTo((round(em * 0.055), low))
    pen.lineTo((round(em * 0.055), high))
    pen.lineTo((round(em * 0.495), high))
    pen.lineTo((round(em * 0.495), low))
    pen.closePath()
place(pen, 0x2261)

# The logo, over two cells: U+E0F0 and U+E0F1, of the range for private use. A cell shows one glyph, so the symbol of
# brand/nestbox-logo-dark.svg is cut in the middle; the left part goes on a little, for fonts with wider cells.
MIDDLE = 128  # of the symbol, 24 to 232 both ways
size = em * 0.82 / 208


def arc(cx, cy, radius, start, end, steps=48):
    angles = [math.radians(start + (end - start) * i / steps) for i in range(steps + 1)]
    return [(cx + radius * math.cos(a), cy + radius * math.sin(a)) for a in angles]


def angle(x, y):
    return math.degrees(math.atan2(y - MIDDLE, x - MIDDLE))


def corners(*hundredths):
    """Return points given as x and y in turn, in hundredths."""
    values = [value / 100 for value in hundredths]
    return list(zip(values[::2], values[1::2], strict=True))


def edge_of_circle(start, end, turn=0):
    return arc(MIDDLE, MIDDLE, 104, angle(*start) + turn, angle(*end) % 360)


bird = corners(23200, 2400, 23200, 11332, 15142, 17553, 2480, 11511)
bird += edge_of_circle(bird[-1], (MIDDLE, 24), 360 if angle(*bird[-1]) < 0 else 0)
hole = arc(180, 76, 26, 360, 0)
left = corners(2422, 13478, 14354, 19171, 14354, 23083)
left += edge_of_circle(left[-1], left[0])
right = corners(16154, 22644, 16154, 19045, 23167, 13631)
right += edge_of_circle(right[-1], right[0])


def beside(points, edge, keep):
    """Return the part of a polygon on one side of a vertical line."""
    inside = (lambda x: x <= edge) if keep == "left" else (lambda x: x >= edge)
    out = []
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1], strict=True):
        if inside(x0):
            out.append((x0, y0))
        if inside(x0) != inside(x1):
            out.append((edge, y0 + (y1 - y0) * (edge - x0) / (x1 - x0)))
    return out


def draw(shapes, keep, edge, origin):
    """Draw what of the shapes is in one cell; nothing when none is."""
    pen, drawn_any = TTGlyphPen(None), False
    for shape in shapes:
        points = beside(shape, edge, keep)
        if not points:
            continue
        points = [
            (
                round(origin + (x - MIDDLE) * size),
                round(em * 0.335 - (y - MIDDLE) * size),
            )
            for x, y in points
        ]
        pen.moveTo(points[0])
        for point in points[1:]:
            pen.lineTo(point)
        pen.closePath()
        drawn_any = True
    return pen if drawn_any else None


# Each part has its colour of brand/nestbox-logo-dark.svg, as an emoji has its own; a browser that cannot show these draws
# the whole in the colour of the text.
parts = [([bird, hole], "EDE7E0"), ([left], "D9703A"), ([right], "B9582B")]
layers = {}
for code, keep, edge, origin in (
    (0xE0F0, "left", MIDDLE + em * 0.05 / size, cell),
    (0xE0F1, "right", MIDDLE, 0),
):
    whole = place(
        draw([shape for shapes, _ in parts for shape in shapes], keep, edge, origin),
        code,
    )
    pens = [draw(shapes, keep, edge, origin) for shapes, _ in parts]
    layers[whole] = [(place(pen), index) for index, pen in enumerate(pens) if pen]
font["COLR"] = buildCOLR(layers, version=0)
palette = [(*(value / 255 for value in bytes.fromhex(colour)), 1) for _, colour in parts]
font["CPAL"] = buildCPAL([palette])

# The first font of the panel's list sets the height of its lines: that of Consolas, which comes next in it.
font["hhea"].ascent, font["hhea"].descent, font["hhea"].lineGap = (
    round(em * 0.92),
    -round(em * 0.25),
    0,
)
os2 = font["OS/2"]
os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap = (
    font["hhea"].ascent,
    font["hhea"].descent,
    0,
)
os2.usWinAscent, os2.usWinDescent = font["hhea"].ascent, -font["hhea"].descent

for record in font["name"].names:
    if record.nameID in (1, 3, 4, 16):
        record.string = "Nestbox Symbols"
    elif record.nameID == 6:
        record.string = "NestboxSymbols"
font.flavor = "woff2"
font.save(target)
print(len(fitted), "symbols")
