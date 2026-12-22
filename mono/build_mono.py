#!/usr/bin/env python3
"""Build Inter Mono from the Inter Glyphs sources in this repo.

Design intent: Inter Mono is to Inter what a monospace sibling should be --
Inter letterforms, Inter terminals, Inter weight, on a fixed advance.
It is not styled after any other monospace font.

Method (fresh start, 2026-12-21):
  * Masters are the opsz=14 Roman/Italic Glyphs packages. Proportional
    Inter keeps its own Regular/Bold (wght 670) locations; Inter Mono
    Regular/Bold are interpolated heavier (wght ~480 / ~730) because
    mono text at terminal sizes needs more presence than Inter Regular.
  * Every glyph is fitted to a 1229-unit cell (0.6em at 2048 UPM).
  * Narrow/medium letters are expanded horizontally toward a common
    outline width (~1020 lower, ~1060 upper) so they fill the cell
    with even sidebearings instead of floating in it; expansion is
    capped so stems/counters stay Inter-like.
  * Wide glyphs are remapped horizontally with a column-ink profile:
    stem columns keep their width, counter/empty columns compress.
    No blanket horizontal condensing.
  * W/w are redrawn as four diagonal strokes at Inter cap/x height
    and stem weight, flat bottom vertices and middle peak, because
    diagonal strokes cannot be remapped without thinning.
  * Narrow glyphs get small Inter-language adjustments: t and f
    crossbars widened to fill the cell, r shoulder widened, i/j dots
    enlarged. I/l use Inter's own disambiguation forms by default
    (serifed I.1, tailed l.ss02 -- ss02/cv05/cv08 in Inter).
  * Invisible-slash zero is the exact boolean inverse of Inter's
    visible slash zero: same slash angle/position/width, negative
    space instead of ink.
  * Box/block glyphs fill the cell edge to edge.
  * Seven/zero stylings in BOTH Inter and Inter Mono:
      cv17  slashed seven
      zero  visible ink-slash zero (default glyph in Inter Mono)
      cv18  invisible-slash zero (slash as negative space)
      cv19  plain zero (Inter Mono only, since its default is slashed)
"""
import copy
import math
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".venv-mono",
                                "lib", "python3.12", "site-packages"))

from glyphsLib import GSFont, to_designspace          # noqa: E402
from ufo2ft import compileTTF                          # noqa: E402
from ufo2ft.filters import DecomposeComponentsFilter   # noqa: E402
from booleanOperations import BooleanOperationManager  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "mono", "dist")
CELL = 1229          # advance for every glyph, 0.6em
MAXW = 1120          # max outline width inside the cell
BOLD_T = (670 - 400) / (900 - 400)


# ---------------------------------------------------------------- sources
def load_masters(italic=False):
    """Return (regular_ufo, black_ufo) from the Glyphs package."""
    name = "Italic" if italic else "Roman"
    f = GSFont(os.path.join(ROOT, "src", f"Inter-{name}.glyphspackage"))
    keep = [m for m in f.masters if m.axes[0] == 14]
    ids = {m.id for m in keep}
    f.masters = keep
    for g in f.glyphs:
        g.layers = [l for l in g.layers if l.layerId in ids]
    f.instances = [i for i in f.instances if i.axes[0] == 14]
    ds = to_designspace(f, family_name="Inter")
    by_weight = {}
    for s in ds.sources:
        by_weight[s.location["Weight"]] = s.font
    return by_weight[400], by_weight[900]


def interpolate(regular, black, t=BOLD_T):
    """Point-wise interpolation Regular->Black (compatible masters)."""
    ufo = copy.deepcopy(regular)
    for g in ufo:
        if g.name not in black:
            continue
        bg = black[g.name]
        g.width = g.width + (bg.width - g.width) * t
        if len(g.contours) == len(bg.contours):
            for c, bc in zip(g.contours, bg.contours):
                if len(c.points) == len(bc.points):
                    for p, bp in zip(c.points, bc.points):
                        p.x += (bp.x - p.x) * t
                        p.y += (bp.y - p.y) * t
        if len(g.components) == len(bg.components):
            for c, bc in zip(g.components, bg.components):
                c.transformation = tuple(
                    a + (b - a) * t
                    for a, b in zip(c.transformation, bc.transformation))
        for a in g.anchors:
            for ba in bg.anchors:
                if ba.name == a.name:
                    a.x += (ba.x - a.x) * t
                    a.y += (ba.y - a.y) * t
    # kerning
    for pair, v in list(ufo.kerning.items()):
        if pair in black.kerning:
            ufo.kerning[pair] = v + (black.kerning[pair] - v) * t
    return ufo


def decompose(ufo):
    DecomposeComponentsFilter()(ufo)


# ---------------------------------------------------------------- geometry
def glyph_bounds(g):
    xs, ys = [], []
    for c in g.contours:
        for p in c.points:
            xs.append(p.x); ys.append(p.y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def flatten(g, steps=12):
    """Contours -> polygons (list of point lists), curves subdivided."""
    polys = []
    for c in g.contours:
        pts = list(c.points)
        poly = []
        n = len(pts)
        # walk segments: on-curve points with preceding off-curves
        on = [i for i, p in enumerate(pts) if p.type is not None]
        if not on:
            continue
        for k, i in enumerate(on):
            p0 = pts[on[k - 1]]
            p1 = pts[i]
            offs = []
            j = (on[k - 1] + 1) % n
            while j != i:
                offs.append(pts[j]); j = (j + 1) % n
            if len(offs) == 2:
                for s in range(steps):
                    t = s / steps; mt = 1 - t
                    x = (mt**3 * p0.x + 3 * mt**2 * t * offs[0].x +
                         3 * mt * t**2 * offs[1].x + t**3 * p1.x)
                    y = (mt**3 * p0.y + 3 * mt**2 * t * offs[0].y +
                         3 * mt * t**2 * offs[1].y + t**3 * p1.y)
                    poly.append((x, y))
            elif len(offs) == 1:
                for s in range(steps):
                    t = s / steps; mt = 1 - t
                    poly.append((mt**2 * p0.x + 2 * mt * t * offs[0].x + t**2 * p1.x,
                                 mt**2 * p0.y + 2 * mt * t * offs[0].y + t**2 * p1.y))
            else:
                poly.append((p0.x, p0.y))
        polys.append(poly)
    return polys


def ink_profile(g, xmin, xmax, binw=4):
    """Fraction of ink per x column, scanline even-odd fill."""
    polys = flatten(g)
    nb = max(1, int((xmax - xmin) / binw) + 1)
    ink = [0.0] * nb
    rows = 0
    y = -200.0
    while y < 1700:
        xs = []
        for poly in polys:
            m = len(poly)
            for i in range(m):
                x0, y0 = poly[i]; x1, y1 = poly[(i + 1) % m]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            a, b = xs[i], xs[i + 1]
            ia = max(0, int((a - xmin) / binw)); ib = min(nb - 1, int((b - xmin) / binw))
            for k in range(ia, ib + 1):
                ink[k] += 1
        rows += 1
        y += 25.0
    return [v / rows for v in ink], binw


def remap_wide(g, xmin, xmax, target=MAXW):
    """Compress counters, preserve stems exactly, via column-ink profile.

    Mapping derivative is 1.0 in stem columns and c<1 in counter columns,
    with c solved so the total mapped width equals the target. If even
    c=0.12 cannot reach the target (very wide glyphs), everything scales
    down uniformly on top of that.
    """
    profile, binw = ink_profile(g, xmin, xmax)
    norm = [min(1.0, v / 0.72) for v in profile]
    W = xmax - xmin
    S = sum(norm) * binw
    if W > S:
        c = (target - S) / (W - S)
    else:
        c = 1.0
    c = max(0.12, min(1.0, c))
    deriv = [c + (1 - c) * v for v in norm]
    total = sum(deriv) * binw
    extra = target / total if total > target else 1.0
    mapped_w = total * extra
    pad = (CELL - mapped_w) / 2
    cum = [0.0]
    for d in deriv:
        cum.append(cum[-1] + d * binw * extra)

    def mapx(x):
        pos = (x - xmin) / binw
        i = int(pos)
        if i < 0:
            return pad + pos * binw * deriv[0] * extra
        if i >= len(deriv):
            return pad + cum[-1] + (pos - len(deriv)) * binw * deriv[-1] * extra
        frac = pos - i
        return pad + cum[i] + frac * deriv[i] * binw * extra

    for c_ in g.contours:
        for p in c_.points:
            p.x = mapx(p.x)
    for a in g.anchors:
        a.x = mapx(a.x)


def shift_glyph(g, dx, dy=0):
    for c in g.contours:
        for p in c.points:
            p.x += dx; p.y += dy
    for a in g.anchors:
        a.x += dx; a.y += dy


def scale_glyph(g, sx, sy, cx, cy=0):
    for c in g.contours:
        for p in c.points:
            p.x = cx + (p.x - cx) * sx
            p.y = cy + (p.y - cy) * sy
    for a in g.anchors:
        a.x = cx + (a.x - cx) * sx
        a.y = cy + (a.y - cy) * sy


# ---------------------------------------------------------------- redraws
def _clip_y(poly, lo, hi):
    def clip(poly, inside, inter):
        out = []
        for a, b in zip(poly, poly[1:] + poly[:1]):
            if inside(b):
                if not inside(a):
                    out.append(inter(a, b))
                out.append(b)
            elif inside(a):
                out.append(inter(a, b))
        return out
    poly = clip(poly, lambda q: q[1] >= lo,
                lambda a, b: (a[0] + (b[0]-a[0])*(lo-a[1])/(b[1]-a[1]), lo))
    poly = clip(poly, lambda q: q[1] <= hi,
                lambda a, b: (a[0] + (b[0]-a[0])*(hi-a[1])/(b[1]-a[1]), hi))
    return poly


def redraw_W(g, stem, height, shear=0.0):
    """Inter W fitted to the cell: four diagonal strokes meeting at
    flat bottom vertices and a flat middle peak, as in Inter's own W
    (middle peak at full height). Stroke thickness is Inter's stem
    weight measured perpendicular to the diagonal. Not two V's --
    that gave spiky crowns."""
    inset = 110 if shear else 20
    tl, tr = inset + 95, CELL - inset - 95
    bl, br = CELL * 0.3125, CELL * 0.6875
    mid = CELL / 2
    t = stem * 0.82
    path = [(tl, height), (bl, 0), (mid, height*0.74), (br, 0), (tr, height)]
    g.clearContours()
    for (x0, y0), (x1, y1) in zip(path, path[1:]):
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        nx, ny = -dy / length * t / 2, dx / length * t / 2
        poly = [(x0+nx, y0+ny), (x1+nx, y1+ny),
                (x1-nx, y1-ny), (x0-nx, y0-ny)]
        poly = _clip_y(poly, 0, height)
        # consistent winding for every stroke, else overlapping
        # contours cancel under nonzero fill
        area = sum(x0*y1 - x1*y0 for (x0, y0), (x1, y1)
                   in zip(poly, poly[1:] + poly[:1]))
        if area > 0:
            poly.reverse()
        if shear:
            poly = [(x + shear * (y - height/2), y) for x, y in poly]
        pen = g.getPen()
        pen.moveTo(poly[0])
        for pt in poly[1:]:
            pen.lineTo(pt)
        pen.closePath()


def widen_crossbar(g, ylo, yhi, left_ext, right_ext):
    """Extend crossbar extreme points of t/f within a y band."""
    pts = [p for c in g.contours for p in c.points if ylo <= p.y <= yhi]
    if not pts:
        return
    xmin = min(p.x for p in pts); xmax = max(p.x for p in pts)
    for p in pts:
        if p.x <= xmin + 30:
            p.x -= left_ext
        if p.x >= xmax - 30:
            p.x += right_ext


def widen_shoulder(g):
    """r: push the arch's right side out a little."""
    b = glyph_bounds(g)
    if not b:
        return
    xmax = b[2]
    for c in g.contours:
        for p in c.points:
            if p.y > 780 and p.x > xmax - 260:
                p.x += 130 * max(0.0, (p.x - (xmax - 260)) / 260)


def widen_bar(g, target=780):
    """hyphen/underscore/equals/plus: stretch outline to target width."""
    b = glyph_bounds(g)
    if not b:
        return
    w = b[2] - b[0]
    if w < target:
        scale_glyph(g, target / w, 1.0, (b[0] + b[2]) / 2)



def clone_glyph(src, name):
    from ufoLib2.objects import Glyph as UFO2Glyph
    g = UFO2Glyph(name)
    g.width = src.width
    for c in src.contours:
        g.appendContour(copy.deepcopy(c))
    for a in src.anchors:
        g.appendAnchor(copy.deepcopy(a))
    return g

# ---------------------------------------------------------------- slashes
def rotated_rect(cx, cy, length, thick, angle_deg, shear=0.0):
    a = math.radians(angle_deg)
    ux, uy = math.cos(a), math.sin(a)
    vx, vy = -math.sin(a), math.cos(a)
    pts = []
    for su, sv in [(-1, -1), (1, -1), (1, 1), (-1, 1)]:
        x = cx + su * length / 2 * ux + sv * thick / 2 * vx
        y = cy + su * length / 2 * uy + sv * thick / 2 * vy
        x += shear * (y - cy)
        pts.append((x, y))
    return pts


def add_polygon(g, pts):
    pen = g.getPen()
    pen.moveTo(pts[0])
    for p in pts[1:]:
        pen.lineTo(p)
    pen.closePath()


def stem_width(ufo):
    """Vertical stem thickness, measured by scanline through H.
    (BBox of I/l is inflated by italic slant and by serifed I.1.)"""
    polys = flatten(ufo["H"])
    y = 300.0
    xs = []
    for poly in polys:
        for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
    xs.sort()
    return (xs[1] - xs[0]) if len(xs) >= 2 else 190


def make_slashed_seven(ufo, shear):
    g = clone_glyph(ufo["seven"], "seven.slashed")
    b = glyph_bounds(g)
    cx = (b[0] + b[2]) / 2
    thick = stem_width(ufo) * 0.62
    add_polygon(g, rotated_rect(cx, 640, 780, thick, 26, shear))
    return g


def make_invisible_zero(ufo, shear, base_name="zero"):
    """Invisible-slash zero modelled directly on Inter's visible
    slash zero: extract the slash shape as (zero.slash - zero),
    fit its axis/width/centre, extend that exact band through the
    ring, and subtract it from the plain zero. Same angle, position
    and width as the ink slash -- just negative space."""
    from ufoLib2.objects import Glyph as UFO2Glyph
    mgr = BooleanOperationManager()
    slash_only = UFO2Glyph("slashonly")
    mgr.difference(list(ufo["zero.slash"].contours),
                   list(ufo[base_name].contours), slash_only.getPointPen())
    pts = [pt for poly in flatten(slash_only) for pt in poly]
    cx = sum(q[0] for q in pts) / len(pts)
    cy = sum(q[1] for q in pts) / len(pts)
    sxx = sum((q[0]-cx)**2 for q in pts)
    syy = sum((q[1]-cy)**2 for q in pts)
    sxy = sum((q[0]-cx)*(q[1]-cy) for q in pts)
    theta = 0.5 * math.atan2(2*sxy, sxx-syy)
    # principal axis: choose the eigenvector with larger variance
    ux, uy = math.cos(theta), math.sin(theta)
    if sxx*ux*ux + 2*sxy*ux*uy + syy*uy*uy < \
            sxx*uy*uy - 2*sxy*ux*uy + syy*ux*ux:
        ux, uy = -uy, ux
    vx, vy = -uy, ux
    proj_u = [(q[0]-cx)*ux + (q[1]-cy)*uy for q in pts]
    proj_v = [(q[0]-cx)*vx + (q[1]-cy)*vy for q in pts]
    width = max(proj_v) - min(proj_v)
    mid_v = (max(proj_v) + min(proj_v)) / 2
    bcx, bcy = cx + vx*mid_v, cy + vy*mid_v
    length = 2600
    band = [(bcx + su*length/2*ux + sv*width/2*vx,
             bcy + su*length/2*uy + sv*width/2*vy)
            for su, sv in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
    g = clone_glyph(ufo[base_name], "zero.invisibleslash")
    tmp = UFO2Glyph("band")
    add_polygon(tmp, band)
    contours = list(g.contours)
    g.clearContours()
    mgr.difference(contours, list(tmp.contours), g.getPointPen())
    return g


def add_alternates(ufo, shear):
    for maker in (make_slashed_seven, make_invisible_zero):
        g = maker(ufo, shear)
        if g.name in ufo:
            del ufo[g.name]
        ufo.addGlyph(g)
        order = ufo.lib.get("public.glyphOrder", [])
        if order and g.name not in order:
            order.append(g.name)
            ufo.lib["public.glyphOrder"] = order


# ---------------------------------------------------------------- mono fit
BOX_RANGES = [(0x2500, 0x259F)]


# Inter's own disambiguation forms (ss02/cv05/cv08), made default in
# Mono so I/l/1 are distinct in Inter's design language: tailed l,
# serifed I. Accented variants included.
DISAMBIGUATE = (
    [(b, b + ".ss02") for b in
     ["l", "lslash", "lbar", "lmidtilde", "lbelt", "ldot", "lacute",
      "lcommaaccent", "lcaron", "ldotbelow", "ldotbelowmacron",
      "llinebelow", "lcircumflexbelow"]] +
    [(b, b + ".1") for b in
     ["I", "Idieresis", "Idieresisacute", "Istroke", "Itildebelow",
      "Igrave", "Iacute", "Icircumflex", "Itilde", "Imacron", "Ibreve",
      "Iogonek", "Idotaccent", "Icaron", "Idblgrave", "Iinvertedbreve",
      "Ihookabove", "Idotbelow", "Yi-cy"]]
)


def apply_disambiguation(ufo):
    for base, alt in DISAMBIGUATE:
        if base in ufo and alt in ufo:
            g = ufo[base]
            g.clearContours()
            for c in ufo[alt].contours:
                g.appendContour(copy.deepcopy(c))


def enlarge_dot(g, factor=1.22):
    """i/j: slightly larger dot so it reads at mono sizes."""
    for c in g.contours:
        ys = [p.y for p in c.points]
        if min(ys) > 1200:
            xs = [p.x for p in c.points]
            cx, cy = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2
            for p in c.points:
                p.x = cx + (p.x-cx)*factor
                p.y = cy + (p.y-cy)*factor


def expand_to(g, target, max_sx):
    """Horizontally expand outline toward target width (capped)."""
    b = glyph_bounds(g)
    if not b:
        return
    w = b[2] - b[0]
    if w <= 0 or w >= target:
        return
    sx = min(max_sx, target / w)
    if sx > 1.001:
        scale_glyph(g, sx, 1.0, (b[0] + b[2]) / 2)


def scale_contours_x(g, sx, ylo=-10000, yhi=10000):
    """Scale only contours whose centre y is in [ylo, yhi] (i/j stems)."""
    b = glyph_bounds(g)
    if not b:
        return
    cx = (b[0] + b[2]) / 2
    for c in g.contours:
        ys = [p.y for p in c.points]
        if ylo <= (min(ys) + max(ys)) / 2 <= yhi:
            xs = [p.x for p in c.points]
            ccx = (min(xs) + max(xs)) / 2
            for p in c.points:
                p.x = ccx + (p.x - ccx) * sx


def _shear_pts(pts, shear):
    return [(x + shear * (y - 550), y) for x, y in pts]


def redraw_t(g, stem, shear=0.0):
    """Mono t mechanics: stem left of centre, crossbar balanced
    around it, bottom tail curving right (a flat-cut proportional
    t reads as a broken cross in a cell). Inter stem weight/height."""
    s = stem
    cx = 545
    g.clearContours()
    # stem + tail as one contour
    pen = g.getPen()
    pts = [(cx - s/2, 0), (cx - s/2, 1260), (cx + s/2, 1260),
           (cx + s/2, 300)]
    pen.moveTo(_shear_pts([pts[0]], shear)[0])
    for pt in _shear_pts(pts[1:], shear):
        pen.lineTo(pt)
    # outer tail curve to the tip, back along the bottom
    c = _shear_pts([(cx + s/2, 120), (760, 0), (930, 150),
                    (800, 0), (cx + s/2, 0)], shear)
    pen.curveTo(c[0], c[1], c[2])
    pen.curveTo(c[3], (c[4][0], 0), c[4])
    pen.closePath()
    # crossbar
    # winding must match stem contour or overlap cancels (nonzero fill)
    add_polygon(g, _shear_pts(
        [(215, 905), (215, 905 + s*0.8), (925, 905 + s*0.8),
         (925, 905)], shear))


def redraw_f(g, stem, shear=0.0):
    """Mono f: stem left of centre, top terminal curving right,
    crossbar projecting right from the stem."""
    s = stem
    cx = 500
    g.clearContours()
    pen = g.getPen()
    # stem with hooked top
    start = (cx - s/2, 0)
    pen.moveTo(_shear_pts([start], shear)[0])
    for pt in _shear_pts([(cx - s/2, 1280)], shear):
        pen.lineTo(pt)
    c = _shear_pts([(cx - s/2, 1420), (cx + 120, 1490),
                    (cx + 430, 1490)], shear)
    pen.curveTo(c[0], c[1], c[2])
    for pt in _shear_pts([(cx + 430, 1490 - s*0.85),
                          (cx + s/2, 1490 - s*0.85),
                          (cx + s/2, 0)], shear):
        pen.lineTo(pt)
    pen.closePath()
    add_polygon(g, _shear_pts(
        [(cx - s/2, 905), (cx - s/2, 905 + s*0.8),
         (925, 905 + s*0.8), (925, 905)], shear))


def redraw_j(g, stem, shear=0.0):
    """Mono j: dot centred over the stem, stem right of centre,
    descender hooking left with a terminal."""
    s = stem
    cx = 700
    g.clearContours()
    pen = g.getPen()
    pen.moveTo(_shear_pts([(cx - s/2, 1118)], shear)[0])
    for pt in _shear_pts([(cx + s/2, 1118), (cx + s/2, -260)], shear):
        pen.lineTo(pt)
    c = _shear_pts([(cx + s/2, -430), (540, -540), (330, -460),
                    (290, -260), (290 + s*0.85, -260),
                    (440, -380), (cx - s/2, -300),
                    (cx - s/2, 1118)], shear)
    pen.curveTo(c[0], c[1], c[2])
    pen.lineTo(c[3]); pen.lineTo(c[4])
    pen.curveTo(c[5], c[6], c[7])
    pen.closePath()
    # dot: rounded square, Inter i-dot proportions
    r = s * 0.62
    cy = 1385
    pen = g.getPen()
    k = 0.5523 * r
    dot = [(cx + r, cy), (cx + r, cy + k), (cx + k, cy + r),
           (cx, cy + r), (cx - k, cy + r), (cx - r, cy + k),
           (cx - r, cy), (cx - r, cy - k), (cx - k, cy - r),
           (cx, cy - r), (cx + k, cy - r), (cx + r, cy - k),
           (cx + r, cy)]
    dot = _shear_pts(dot, shear)
    pen.moveTo(dot[0])
    pen.curveTo(dot[1], dot[2], dot[3])
    pen.curveTo(dot[4], dot[5], dot[6])
    pen.curveTo(dot[7], dot[8], dot[9])
    pen.curveTo(dot[10], dot[11], dot[12])
    pen.closePath()


def _ellipse_contour(g, cx, cy, rx, ry, shear=0.0):
    pen = g.getPen()
    k = 0.5523
    pts = [(cx + rx, cy), (cx + rx, cy + k*ry), (cx + k*rx, cy + ry),
           (cx, cy + ry), (cx - k*rx, cy + ry), (cx - rx, cy + k*ry),
           (cx - rx, cy), (cx - rx, cy - k*ry), (cx - k*rx, cy - ry),
           (cx, cy - ry), (cx + k*rx, cy - ry), (cx + rx, cy - k*ry),
           (cx + rx, cy)]
    pts = _shear_pts(pts, shear)
    pen.moveTo(pts[0])
    for i in (1, 4, 7, 10):
        pen.curveTo(pts[i], pts[i+1], pts[i+2])
    pen.closePath()


def _ellipse_contour_rev(g, cx, cy, rx, ry, shear=0.0):
    """Ellipse with opposite winding (hole)."""
    pen = g.getPen()
    k = 0.5523
    pts = [(cx + rx, cy), (cx + rx, cy - k*ry), (cx + k*rx, cy - ry),
           (cx, cy - ry), (cx - k*rx, cy - ry), (cx - rx, cy - k*ry),
           (cx - rx, cy), (cx - rx, cy + k*ry), (cx - k*rx, cy + ry),
           (cx, cy + ry), (cx + k*rx, cy + ry), (cx + rx, cy + k*ry),
           (cx + rx, cy)]
    pts = _shear_pts(pts, shear)
    pen.moveTo(pts[0])
    for i in (1, 4, 7, 10):
        pen.curveTo(pts[i], pts[i+1], pts[i+2])
    pen.closePath()


def redraw_at(ufo, g, stem, shear=0.0):
    """Compact mono @ modelled on Berkeley Mono's approach (not its
    outlines): outer ring nearly filling the cell, readable inner
    single-story a, tail sweep at lower right. Inter stem weight.
    Consistent-winding contours; compile-time overlap removal unions
    ring/a/tail (boolean union cancelled overlaps here)."""
    g.clearContours()
    cx, cy, rx, ry = 600, 640, 540, 640
    _ellipse_contour(g, cx, cy, rx, ry, shear)
    _ellipse_contour_rev(g, cx, cy, rx - min(stem*0.78, 155), ry - min(stem*0.78, 155), shear)
    # inner a bowl
    _ellipse_contour(g, 500, 600, 310, 350, shear)
    _ellipse_contour_rev(g, 500, 600, 310 - min(stem*0.8, 145), 350 - min(stem*0.8, 145), shear)
    # inner a stem (CCW winding to match outer contours)
    add_polygon(g, _shear_pts(
        [(735, 250), (735 + min(stem*0.85, 165), 250), (735 + min(stem*0.85, 165), 950),
         (735, 950)], shear))
    # tail sweep overlapping ring at lower right
    add_polygon(g, _shear_pts(
        [(900, -40), (1070, -20), (1140, 520), (960, 560),
         (940, 140), (830, 60)], shear))


def fit_mono(ufo, shear=0.0):
    stem = stem_width(ufo)  # plain I stem; measure before serifed I.1
    apply_disambiguation(ufo)
    for g in list(ufo):
        name = g.name
        if g.width == 0 and g.contours:
            continue  # combining marks: keep advance 0, keep position
        if name == "W":
            redraw_W(g, stem, 1490, shear); g.width = CELL; continue
        if name == "w":
            redraw_W(g, stem, 1118, shear); g.width = CELL; continue
        if name == "t":
            redraw_t(g, stem, shear); g.width = CELL; continue
        if name == "f":
            redraw_f(g, stem, shear); g.width = CELL; continue
        if name == "j":
            redraw_j(g, stem, shear); g.width = CELL; continue
        if name == "at":
            redraw_at(ufo, g, stem, shear); g.width = CELL; continue
        if name in ("i",):
            enlarge_dot(g, 1.15)
            scale_contours_x(g, 1.2, yhi=1200)  # stem, not dot
        elif name in ("l", "I"):
            expand_to(g, 640, 1.35)
        if False:
            pass
        elif name in ("r",):
            widen_shoulder(g)
            expand_to(g, 860, 1.35)
        elif name in ("hyphen", "underscore", "equal", "plus",
                      "endash", "emdash", "minus"):
            widen_bar(g, 760 if name != "emdash" else MAXW)
        elif name in ("parenleft", "parenright", "bracketleft",
                      "bracketright", "braceleft", "braceright",
                      "bar", "brokenbar"):
            expand_to(g, 620, 1.45)
        elif name in ("period", "comma", "colon", "semicolon",
                      "exclam", "question", "quotesingle", "quotedbl",
                      "quoteleft", "quoteright", "quotedblleft",
                      "quotedblright", "grave", "acute", "dieresis",
                      "circumflex", "tilde", "macron", "breve",
                      "dotaccent", "ring", "cedilla", "ogonek",
                      "asterisk", "dagger", "daggerdbl"):
            expand_to(g, 560, 1.4)
        elif name in ("slash", "backslash"):
            expand_to(g, 760, 1.3)
        elif name in ("dollar", "cent", "sterling", "yen", "euro",
                      "currency", "numbersign", "ampersand"):
            expand_to(g, 980, 1.2)
        b = glyph_bounds(g)
        if b is None:
            g.width = CELL
            continue
        xmin, ymin, xmax, ymax = b
        w = xmax - xmin
        uni = g.unicodes[0] if g.unicodes else None
        if uni is not None and (0x2500 <= uni <= 0x259F or 0x2800 <= uni <= 0x28FF or 0x1FB00 <= uni <= 0x1FBFF):
            g.width = CELL
            continue
        # Letters/digits: expand toward a common outline width so the
        # cell rhythm is even. Category from unicode where present;
        # alternates (a.ss01, seven.slashed, zero.invisibleslash...)
        # inherit their base glyph's class by name.
        import unicodedata as _ud
        cat = _ud.category(chr(uni)) if uni is not None else ""
        base = name.split(".")[0]
        if w <= MAXW and name not in ("i", "j", "l", "I", "t", "f", "r"):
            if cat.startswith("L") or (len(base) == 1 and base.isalpha()):
                if cat in ("Lu", "Lt") or base.isupper():
                    expand_to(g, 1040, 1.12)
                else:
                    expand_to(g, 1000, 1.14)
            elif cat == "Nd" or base in (
                    "zero", "one", "two", "three", "four", "five",
                    "six", "seven", "eight", "nine"):
                expand_to(g, 980, 1.15)
            b = glyph_bounds(g)
            xmin, ymin, xmax, ymax = b
            w = xmax - xmin
        if w > MAXW:
            if g.width > 1850 and name not in ("m", "M", "at", "percent",
                                              "ampersand", "AE", "ae", "OE", "oe"):
                # circled/squared/ligature forms: uniform scale, stay round
                s = MAXW / w
                scale_glyph(g, s, s, (xmin + xmax) / 2, 0)
                b = glyph_bounds(g)
                shift_glyph(g, CELL / 2 - (b[0] + b[2]) / 2)
            else:
                remap_wide(g, xmin, xmax)
        else:
            shift_glyph(g, CELL / 2 - (xmin + xmax) / 2)
        g.width = CELL
    # default zero = visible slash; keep plain as zero.plain
    plain = clone_glyph(ufo["zero"], "zero.plain")
    slashed = copy.deepcopy(ufo["zero.slash"])
    zero = ufo["zero"]
    zero.clearContours()
    for c in slashed.contours:
        zero.appendContour(copy.deepcopy(c))
    if "zero.plain" in ufo:
        del ufo["zero.plain"]
    ufo.addGlyph(plain)
    order = ufo.lib.get("public.glyphOrder", [])
    if order and "zero.plain" not in order:
        order.append("zero.plain"); ufo.lib["public.glyphOrder"] = order



# ------------------------------------------------- box / block / braille
# Inter has no Box Drawing, Block Elements, or Braille coverage at all.
# These are drawn fresh for Inter Mono, tiling at the mono cell:
# x in [0, CELL], y in [DESC, ASC] (the font's line height), so strokes
# meet neighbouring cells edge to edge horizontally and vertically.
# Line weights derive from Inter's stem: light ~0.8 stem, heavy ~1.7 stem.
# Italic styles keep box/block/braille upright, as terminals expect.
# No emoji: no CBDT/sbix/COLR/CPAL/SVG tables, no emoji codepoints in
# cmap, no VS15/VS16/ZWJ -- emoji fall back to the system emoji font.
ASC, DESC = 1984, -494
CY = (ASC + DESC) / 2
CX = CELL / 2


def _rect(g, x0, y0, x1, y1):
    pen = g.getPen()
    pen.moveTo((x0, y0)); pen.lineTo((x1, y0))
    pen.lineTo((x1, y1)); pen.lineTo((x0, y1)); pen.closePath()


def _arm(g, direction, style, light, heavy):
    """One box arm from cell centre to the named edge."""
    if style in ("LIGHT", "SINGLE"):
        t = light
        if direction == "LEFT":  _rect(g, 0, CY - t/2, CX, CY + t/2)
        if direction == "RIGHT": _rect(g, CX, CY - t/2, CELL, CY + t/2)
        if direction == "UP":    _rect(g, CX - t/2, CY, CX + t/2, ASC)
        if direction == "DOWN":  _rect(g, CX - t/2, DESC, CX + t/2, CY)
    elif style == "HEAVY":
        t = heavy
        if direction == "LEFT":  _rect(g, 0, CY - t/2, CX, CY + t/2)
        if direction == "RIGHT": _rect(g, CX, CY - t/2, CELL, CY + t/2)
        if direction == "UP":    _rect(g, CX - t/2, CY, CX + t/2, ASC)
        if direction == "DOWN":  _rect(g, CX - t/2, DESC, CX + t/2, CY)
    elif style == "DOUBLE":
        t, off = light, light * 1.05
        for s in (-1, 1):
            if direction == "LEFT":
                _rect(g, 0, CY + s*off - t/2, CX + off + t/2, CY + s*off + t/2)
            if direction == "RIGHT":
                _rect(g, CX - off - t/2, CY + s*off - t/2, CELL, CY + s*off + t/2)
            if direction == "UP":
                _rect(g, CX + s*off - t/2, CY - off - t/2, CX + s*off + t/2, ASC)
            if direction == "DOWN":
                _rect(g, CX + s*off - t/2, DESC, CX + s*off + t/2, CY + off + t/2)


def _parse_box_name(name):
    """'BOX DRAWINGS UP HEAVY AND RIGHT DOWN LIGHT' -> {UP:HEAVY,...}"""
    body = name.replace("BOX DRAWINGS ", "")
    styles = {"LIGHT", "HEAVY", "DOUBLE", "SINGLE"}
    dirs = {"LEFT", "RIGHT", "UP", "DOWN", "VERTICAL", "HORIZONTAL"}
    parts = body.split(" AND ")
    parsed = []
    for part in parts:
        toks = part.split()
        st = [t for t in toks if t in styles]
        dr = [t for t in toks if t in dirs]
        parsed.append((st[0] if st else None, dr))
    fallback = next((s for s, _ in parsed if s), "LIGHT")
    arms = {}
    for st, dr in parsed:
        for d in dr:
            targets = {"VERTICAL": ["UP", "DOWN"],
                       "HORIZONTAL": ["LEFT", "RIGHT"]}.get(d, [d])
            for t in targets:
                arms[t] = st or fallback
    return arms


def _dash(g, horizontal, count, t):
    total = CELL if horizontal else ASC - DESC
    seg = total / (count * 2 - 1) * 1.35
    gap = (total - seg * count) / (count - 1) if count > 1 else 0
    pos = 0
    for _ in range(count):
        if horizontal:
            _rect(g, pos, CY - t/2, pos + seg, CY + t/2)
        else:
            _rect(g, CX - t/2, DESC + pos, CX + t/2, DESC + pos + seg)
        pos += seg + gap


def _arc(g, vertical, horizontal, light):
    """Rounded corner as a bent tube: fillet centre offset from the
    arm intersection, arc tangent to both arms, stubs overlapping
    the tube ends so joints never detach."""
    R = 340
    sx = 1 if horizontal == "RIGHT" else -1
    sy = 1 if vertical == "UP" else -1
    # stubs
    if horizontal == "RIGHT":
        _rect(g, CX + R, CY - light/2, CELL, CY + light/2)
    else:
        _rect(g, 0, CY - light/2, CX - R, CY + light/2)
    if vertical == "DOWN":
        _rect(g, CX - light/2, DESC, CX + light/2, CY - R)
    else:
        _rect(g, CX - light/2, CY + R, CX + light/2, ASC)
    # tube: annulus sector centred at (CX+sx*R, CY+sy*R), from the
    # horizontal tangent point to the vertical tangent point
    ccx, ccy = CX + sx * R, CY + sy * R
    a0 = math.atan2(-sy, 0)          # horizontal tangent
    a1 = math.atan2(0, -sx)          # vertical tangent
    # walk the short way (quarter turn) from a0 to a1
    while a1 - a0 > math.pi:
        a1 -= 2 * math.pi
    while a1 - a0 < -math.pi:
        a1 += 2 * math.pi
    pts = []
    for i in range(17):
        a = a0 + (a1 - a0) * i / 16
        pts.append((ccx + (R + light/2) * math.cos(a),
                    ccy + (R + light/2) * math.sin(a)))
    for i in range(16, -1, -1):
        a = a0 + (a1 - a0) * i / 16
        pts.append((ccx + (R - light/2) * math.cos(a),
                    ccy + (R - light/2) * math.sin(a)))
    pen = g.getPen(); pen.moveTo(pts[0])
    for p in pts[1:]:
        pen.lineTo(p)
    pen.closePath()


def _diagonal(g, rising, light):
    # corner-to-corner band, clipped to the cell by construction:
    # polygon with ends on the top/bottom edges
    if rising:   # lower left -> upper right
        p0, p1 = (0, DESC), (CELL, ASC)
    else:        # upper left -> lower right
        p0, p1 = (0, ASC), (CELL, DESC)
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    nx, ny = -dy / length * light / 2, dx / length * light / 2
    pts = [(p0[0] + nx, p0[1] + ny), (p1[0] + nx, p1[1] + ny),
           (p1[0] - nx, p1[1] - ny), (p0[0] - nx, p0[1] - ny)]
    # clip x to [0, CELL] by intersecting band with cell rect (boolean)
    from ufoLib2.objects import Glyph as UFO2Glyph
    band = UFO2Glyph("band"); add_polygon(band, pts)
    cell = UFO2Glyph("cell"); _rect(cell, 0, DESC, CELL, ASC)
    mgr = BooleanOperationManager()
    mgr.intersection(list(band.contours), list(cell.contours), g.getPointPen())


def _new_glyph(ufo, cp):
    from ufoLib2.objects import Glyph as UFO2Glyph
    name = "uni%04X" % cp
    if name in ufo:
        del ufo[name]
    g = UFO2Glyph(name)
    g.width = CELL
    g.unicodes = [cp]
    ufo.addGlyph(g)
    order = ufo.lib.get("public.glyphOrder", [])
    if order and name not in order:
        order.append(name); ufo.lib["public.glyphOrder"] = order
    return g


def add_box_block_braille(ufo, bold):
    import unicodedata
    light = 230 if bold else 165
    heavy = 400 if bold else 320
    # --- Box Drawing U+2500-257F
    for cp in range(0x2500, 0x2580):
        g = _new_glyph(ufo, cp)
        name = unicodedata.name(chr(cp))
        if "DASH" in name:
            count = 3 if "TRIPLE" in name else 4 if "QUADRUPLE" in name else 2
            t = heavy if "HEAVY" in name else light
            _dash(g, "HORIZONTAL" in name, count, t)
        elif "ARC" in name:
            vert = "DOWN" if "DOWN" in name else "UP"
            horiz = "RIGHT" if "RIGHT" in name else "LEFT"
            _arc(g, vert, horiz, light)
        elif "DIAGONAL" in name:
            if "CROSS" in name:
                _diagonal(g, True, light); _diagonal(g, False, light)
            else:
                _diagonal(g, "UPPER RIGHT" in name, light)
        else:
            for direction, style in _parse_box_name(name).items():
                _arm(g, direction, style, light, heavy)
    # --- Block Elements U+2580-259F
    H = ASC - DESC
    for cp in range(0x2580, 0x25A0):
        g = _new_glyph(ufo, cp)
        n = cp - 0x2580
        if cp == 0x2580:    _rect(g, 0, CY, CELL, ASC)
        elif 0x2581 <= cp <= 0x2588:
            _rect(g, 0, DESC, CELL, DESC + H * (cp - 0x2580) / 8)
        elif 0x2589 <= cp <= 0x258F:
            _rect(g, 0, DESC, CELL * (0x2590 - cp) / 8, ASC)
        elif cp == 0x2590:  _rect(g, CX, DESC, CELL, ASC)
        elif cp in (0x2591, 0x2592, 0x2593):
            _shade(g, cp)
        elif cp == 0x2594:  _rect(g, 0, ASC - H / 8, CELL, ASC)
        elif cp == 0x2595:  _rect(g, CELL * 7 / 8, DESC, CELL, ASC)
        else:
            quads = {0x2596: "LL", 0x2597: "LR", 0x2598: "UL", 0x2599: "UL LL LR",
                     0x259A: "UL LR", 0x259B: "UL UR LL", 0x259C: "UL UR LR",
                     0x259D: "UR", 0x259E: "UR LL", 0x259F: "UR LL LR"}
            for q in quads[cp].split():
                x0 = 0 if q[1] == "L" else CX
                y0 = CY if q[0] == "U" else DESC
                _rect(g, x0, y0, x0 + CX, y0 + H / 2)
    # --- Braille U+2800-28FF
    rows_y = [1500, 1060, 620, 180]
    cols_x = [CX - 305, CX + 305]
    bits = [(0, 0, 0x01), (0, 1, 0x02), (0, 2, 0x04), (1, 0, 0x08),
            (1, 1, 0x10), (1, 2, 0x20), (0, 3, 0x40), (1, 3, 0x80)]
    r = 205 if bold else 190
    for cp in range(0x2800, 0x2900):
        g = _new_glyph(ufo, cp)
        for col, row, bit in bits:
            if cp - 0x2800 & bit:
                cx, cy = cols_x[col], rows_y[row]
                pen = g.getPen()
                k = 0.5523 * r
                pen.moveTo((cx + r, cy))
                pen.curveTo((cx + r, cy + k), (cx + k, cy + r), (cx, cy + r))
                pen.curveTo((cx - k, cy + r), (cx - r, cy + k), (cx - r, cy))
                pen.curveTo((cx - r, cy - k), (cx - k, cy - r), (cx, cy - r))
                pen.curveTo((cx + k, cy - r), (cx + r, cy - k), (cx + r, cy))
                pen.closePath()


def _shade(g, cp):
    """Shade patterns with periods dividing the cell, so they tile."""
    H = ASC - DESC
    if cp == 0x2592:  # medium: checkerboard 5 x 10
        cw, ch = CELL / 5, H / 10
        for i in range(5):
            for j in range(10):
                if (i + j) % 2 == 0:
                    _rect(g, i * cw, DESC + j * ch, (i + 1) * cw, DESC + (j + 1) * ch)
        return
    # light (dots) / dark (field with dot holes)
    dots = []
    for i in range(5):
        for j in range(10):
            cx = (i + 0.5) * CELL / 5
            cy = DESC + (j + 0.5) * H / 10
            if (i + j) % 2 == 0:
                dots.append((cx, cy))
    s = 110
    if cp == 0x2591:
        for cx, cy in dots:
            _rect(g, cx - s/2, cy - s/2, cx + s/2, cy + s/2)
    else:
        from ufoLib2.objects import Glyph as UFO2Glyph
        field = UFO2Glyph("field"); _rect(field, 0, DESC, CELL, ASC)
        holes = UFO2Glyph("holes")
        for cx, cy in dots:
            _rect(holes, cx - s/2, cy - s/2, cx + s/2, cy + s/2)
        mgr = BooleanOperationManager()
        mgr.difference(list(field.contours), list(holes.contours), g.getPointPen())


# ------------------------------------------- legacy computing (1FBxx)
def _pt(name):
    H = ASC - DESC
    return {
        "UPPER LEFT": (0, ASC), "UPPER CENTRE": (CX, ASC),
        "UPPER RIGHT": (CELL, ASC),
        "UPPER MIDDLE LEFT": (0, DESC + 2 * H / 3),
        "UPPER MIDDLE RIGHT": (CELL, DESC + 2 * H / 3),
        "MIDDLE LEFT": (0, CY), "MIDDLE RIGHT": (CELL, CY),
        "LOWER MIDDLE LEFT": (0, DESC + H / 3),
        "LOWER MIDDLE RIGHT": (CELL, DESC + H / 3),
        "LOWER LEFT": (0, DESC), "LOWER CENTRE": (CX, DESC),
        "LOWER RIGHT": (CELL, DESC), "CENTRE": (CX, CY),
    }[name]


def _perimeter_pos(p):
    """Position along cell perimeter, clockwise from upper-left."""
    x, y = p
    if y == ASC: return x
    if x == CELL: return CELL + (ASC - y)
    if y == DESC: return CELL + (ASC - DESC) + (CELL - x)
    return 2 * CELL + (ASC - DESC) + (y - DESC)


def _poly_diagonal(g, corner_name, a_name, b_name):
    corner, a, b = _pt(corner_name), _pt(a_name), _pt(b_name)
    # perimeter chain from a to b passing through corner
    corners = [(0, ASC), (CELL, ASC), (CELL, DESC), (0, DESC)]
    total = 2 * CELL + 2 * (ASC - DESC)
    pa, pb, pc = (_perimeter_pos(a), _perimeter_pos(b),
                  _perimeter_pos(corner))
    # walk clockwise a->b and counterclockwise; pick chain containing corner
    def chain(start, end, step):
        pts = [a]
        # collect perimeter corners strictly between, in walk order
        cands = []
        for c in corners:
            d = (step * (_perimeter_pos(c) - start)) % total
            if 0 < d < (step * (end - start)) % total:
                cands.append((d, c))
        pts += [c for _, c in sorted(cands)]
        pts.append(b)
        return pts
    cw = chain(pa, pb, 1)
    ccw = chain(pa, pb, -1)
    def contains(pts):
        return any(abs(p[0] - corner[0]) < 1 and abs(p[1] - corner[1]) < 1
                   for p in pts) or corner in (a, b)
    pts = cw if contains(cw) else ccw
    pen = g.getPen(); pen.moveTo(pts[0])
    for p in pts[1:]:
        pen.lineTo(p)
    pen.closePath()


def _checker(g, cols, rows, phase=0, clip=None):
    H = ASC - DESC
    cw, ch = CELL / cols, H / rows
    rects = []
    for i in range(cols):
        for j in range(rows):
            if (i + j) % 2 == phase:
                x0, y0, x1, y1 = i * cw, DESC + j * ch, (i + 1) * cw, DESC + (j + 1) * ch
                if clip:
                    x0, y0 = max(x0, clip[0]), max(y0, clip[1])
                    x1, y1 = min(x1, clip[2]), min(y1, clip[3])
                    if x1 <= x0 or y1 <= y0:
                        continue
                rects.append((x0, y0, x1, y1))
    for r in rects:
        _rect(g, *r)
    return rects


def _clip_to_polygon(g, pts):
    from ufoLib2.objects import Glyph as UFO2Glyph
    src = UFO2Glyph("src")
    for c in g.contours:
        src.appendContour(copy.deepcopy(c))
    tri = UFO2Glyph("tri"); add_polygon(tri, pts)
    g.clearContours()
    mgr = BooleanOperationManager()
    mgr.intersection(list(src.contours), list(tri.contours), g.getPointPen())


def add_legacy_computing(ufo, bold):
    import unicodedata
    light = 230 if bold else 165
    H = ASC - DESC
    # sextants 1FB00-1FB3B: 1 UL, 2 UR, 3 ML, 4 MR, 5 LL, 6 LR
    cells = {"1": (0, 2), "2": (1, 2), "3": (0, 1),
             "4": (1, 1), "5": (0, 0), "6": (1, 0)}
    for cp in range(0x1FB00, 0x1FB3C):
        g = _new_glyph(ufo, cp)
        digits = unicodedata.name(chr(cp)).rsplit("-", 1)[1]
        for d in digits:
            col, row = cells[d]
            _rect(g, col * CX, DESC + row * H / 3,
                  (col + 1) * CX, DESC + (row + 1) * H / 3)
    # polygon diagonals 1FB3C-1FB67 + triangular quarters 1FB68-1FB6F
    for cp in range(0x1FB3C, 0x1FB68):
        g = _new_glyph(ufo, cp)
        name = unicodedata.name(chr(cp))
        corner, rest = name.split(" BLOCK DIAGONAL ")
        a_name, b_name = rest.split(" TO ")
        _poly_diagonal(g, corner, a_name, b_name)
    tris = {"UPPER": [(0, ASC), (CELL, ASC), (CX, CY)],
            "LOWER": [(0, DESC), (CELL, DESC), (CX, CY)],
            "LEFT": [(0, ASC), (0, DESC), (CX, CY)],
            "RIGHT": [(CELL, ASC), (CELL, DESC), (CX, CY)]}
    for cp in range(0x1FB68, 0x1FB70):
        g = _new_glyph(ufo, cp)
        name = unicodedata.name(chr(cp))
        if "THREE QUARTERS" in name:
            missing = [k for k in tris if k not in name.split(" TRIANGULAR")[0]][0]
            _rect(g, 0, DESC, CELL, ASC)
            _clip_to_polygon(g, [(0, DESC), (CELL, DESC), (CELL, ASC), (0, ASC)])
            # subtract the missing quarter triangle
            from ufoLib2.objects import Glyph as UFO2Glyph
            src = UFO2Glyph("src")
            for c in g.contours:
                src.appendContour(copy.deepcopy(c))
            tri = UFO2Glyph("tri"); add_polygon(tri, tris[missing])
            g.clearContours()
            BooleanOperationManager().difference(
                list(src.contours), list(tri.contours), g.getPointPen())
        else:
            key = name.split(" TRIANGULAR")[0]
            add_polygon(g, tris[key])
    # eighth blocks / fractions / shades / fills 1FB70-1FB9F
    frac = {"ONE QUARTER": 2, "THREE EIGHTHS": 3, "FIVE EIGHTHS": 5,
            "THREE QUARTERS": 6, "SEVEN EIGHTHS": 7}
    for cp in range(0x1FB70, 0x1FBA0):
        if cp == 0x1FB93:
            continue  # unassigned
        g = _new_glyph(ufo, cp)
        name = unicodedata.name(chr(cp))
        if name.startswith("VERTICAL ONE EIGHTH BLOCK-"):
            n = int(name.rsplit("-", 1)[1])
            _rect(g, CELL * (n - 1) / 8, DESC, CELL * n / 8, ASC)
        elif name.startswith("HORIZONTAL ONE EIGHTH BLOCK-"):
            tail = name.rsplit("-", 1)[1]
            if len(tail) == 1:
                n = int(tail)
                _rect(g, 0, DESC + H * (n - 1) / 8, CELL, DESC + H * n / 8)
            else:  # 1358
                for ch in tail:
                    n = int(ch)
                    _rect(g, 0, DESC + H * (n - 1) / 8, CELL, DESC + H * n / 8)
        elif "AND" in name and "ONE EIGHTH BLOCK" in name and "SHADE" not in name:
            for part in name.replace(" ONE EIGHTH BLOCK", "").split(" AND "):
                if part == "LEFT":  _rect(g, 0, DESC, CELL / 8, ASC)
                if part == "RIGHT": _rect(g, CELL * 7 / 8, DESC, CELL, ASC)
                if part == "UPPER": _rect(g, 0, ASC - H / 8, CELL, ASC)
                if part == "LOWER": _rect(g, 0, DESC, CELL, DESC + H / 8)
        elif name.startswith("UPPER ") and name.endswith(" BLOCK") and name[6:-6] in frac:
            n = frac[name[6:-6]]
            _rect(g, 0, ASC - H * n / 8, CELL, ASC)
        elif name.startswith("RIGHT ") and name.endswith(" BLOCK") and name[6:-6] in frac:
            n = frac[name[6:-6]]
            _rect(g, CELL * (8 - n) / 8, DESC, CELL, ASC)
        elif "MEDIUM SHADE" in name and "TRIANGULAR" not in name:
            if name == "INVERSE MEDIUM SHADE":
                _checker(g, 5, 10, phase=1)
            elif name.endswith("HALF MEDIUM SHADE"):
                clip = {"LEFT": (0, DESC, CX, ASC), "RIGHT": (CX, DESC, CELL, ASC),
                        "UPPER": (0, CY, CELL, ASC), "LOWER": (0, DESC, CELL, CY)}
                _checker(g, 5, 10, phase=0, clip=clip[name.split()[0]])
            elif "UPPER HALF BLOCK" in name:
                _rect(g, 0, CY, CELL, ASC); _checker(g, 5, 10, 1, (0, DESC, CELL, CY))
            elif "LOWER HALF BLOCK" in name and "INVERSE" in name.split("AND")[0]:
                _checker(g, 5, 10, 1, (0, CY, CELL, ASC)); _rect(g, 0, DESC, CELL, CY)
            elif "LEFT HALF INVERSE" in name:
                _checker(g, 5, 10, 1, (0, DESC, CX, ASC)); _rect(g, CX, DESC, CELL, ASC)
        elif name == "CHECKER BOARD FILL":
            _checker(g, 4, 8, phase=0)
        elif name == "INVERSE CHECKER BOARD FILL":
            _checker(g, 4, 8, phase=1)
        elif name == "HEAVY HORIZONTAL FILL":
            for j in range(6):
                y0 = DESC + j * H / 6
                _rect(g, 0, y0, CELL, y0 + H / 12)
        elif "FILL" in name and "DIAGONAL" in name:
            rising = "UPPER LEFT" in name
            for k in range(-4, 9):
                cx = k * 320
                pts = [(cx, DESC), (cx + 160, DESC),
                       (cx + 160 + (CELL if rising else -CELL), ASC),
                       (cx + (CELL if rising else -CELL), ASC)]
                from ufoLib2.objects import Glyph as UFO2Glyph
                band = UFO2Glyph("band"); add_polygon(band, pts)
                cell = UFO2Glyph("cell"); _rect(cell, 0, DESC, CELL, ASC)
                tmp = UFO2Glyph("tmp")
                BooleanOperationManager().intersection(
                    list(band.contours), list(cell.contours), tmp.getPointPen())
                for c in tmp.contours:
                    g.appendContour(c)
        elif "TRIANGULAR HALF BLOCK" in name:
            if name.startswith("UPPER AND LOWER"):
                add_polygon(g, tris["UPPER"]); add_polygon(g, tris["LOWER"])
            else:
                add_polygon(g, tris["LEFT"]); add_polygon(g, tris["RIGHT"])
        elif "TRIANGULAR MEDIUM SHADE" in name:
            _checker(g, 5, 10, phase=0)
            corner = name.split(" TRIANGULAR")[0]  # e.g. UPPER LEFT
            tri = [_pt(corner),
                   _pt(corner.split()[0] + " " +
                       ("RIGHT" if corner.endswith("LEFT") else "LEFT")),
                   _pt(("LOWER" if corner.startswith("UPPER") else "UPPER") +
                       " " + corner.split()[1])]
            _clip_to_polygon(g, tri)
    # box diagonals 1FBA0-1FBAF
    for cp in range(0x1FBA0, 0x1FBB0):
        g = _new_glyph(ufo, cp)
        name = unicodedata.name(chr(cp))
        if name.endswith("DIAMOND"):
            seq = ["UPPER CENTRE", "MIDDLE RIGHT", "LOWER CENTRE",
                   "MIDDLE LEFT", "UPPER CENTRE"]
            _stroke_polyline(g, seq, light)
        elif "HORIZONTAL WITH VERTICAL STROKE" in name:
            _arm(g, "LEFT", "LIGHT", light, light)
            _arm(g, "RIGHT", "LIGHT", light, light)
            _rect(g, CX - light/2, CY - 420, CX + light/2, CY + 420)
        else:
            body = name.replace("BOX DRAWINGS LIGHT DIAGONAL ", "")
            for chain in body.split(" AND "):
                _stroke_polyline(g, chain.split(" TO "), light)
    # segmented digits 1FBF0-1FBF9: seven-segment polygons with
    # pointed ends and gaps between segments, Inter stem weight
    segs = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd",
            "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc",
            "8": "abcdefg", "9": "abfgcd"}
    t = light * 1.05
    gap = 34
    x0, x1, y0, y1 = 230, CELL - 230, 30, 1460
    ym = (y0 + y1) / 2
    def hseg(y):
        return [(x0+gap, y), (x0+gap+t/2, y+t/2), (x1-gap-t/2, y+t/2),
                (x1-gap, y), (x1-gap-t/2, y-t/2), (x0+gap+t/2, y-t/2)]
    def vseg(x, ya, yb):
        return [(x, ya+gap), (x+t/2, ya+gap+t/2), (x+t/2, yb-gap-t/2),
                (x, yb-gap), (x-t/2, yb-gap-t/2), (x-t/2, ya+gap+t/2)]
    seg_polys = {
        "a": hseg(y1 - t/2), "g": hseg(ym), "d": hseg(y0 + t/2),
        "f": vseg(x0 + t/2, ym, y1), "b": vseg(x1 - t/2, ym, y1),
        "e": vseg(x0 + t/2, y0, ym), "c": vseg(x1 - t/2, y0, ym),
    }
    for i in range(10):
        g = _new_glyph(ufo, 0x1FBF0 + i)
        for sg in segs[str(i)]:
            add_polygon(g, seg_polys[sg])


def _stroke_polyline(g, names, light):
    pts = [_pt(n) for n in names]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy) or 1
        nx, ny = -dy / length * light / 2, dx / length * light / 2
        add_polygon(g, [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                        (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)])

# ---------------------------------------------------------------- features
def strip_features(text, drop):
    for tag in drop:
        text = re.sub(r"feature %s \{.*?\} %s;" % (tag, tag), "",
                      text, flags=re.S)
    return text



def resolve_includes(text):
    def repl(m):
        path = os.path.join(ROOT, "src", m.group(1))
        with open(path) as fh:
            return resolve_includes(fh.read())
    return re.sub(r"include\((features/[^)]+)\);", repl, text)

ALT_FEATURES = """
feature cv17 {
    sub seven by seven.slashed;
} cv17;
feature cv18 {
    sub zero by zero.invisibleslash;
} cv18;
"""
MONO_FEATURES = ALT_FEATURES + """
feature cv19 {
    sub zero by zero.plain;
} cv19;
"""


def set_info(ufo, family, style, weight, italic, mono):
    info = ufo.info
    info.familyName = family
    info.styleName = style
    ps = (family + "-" + style).replace(" ", "")
    info.postscriptFontName = ps
    info.postscriptFullName = f"{family} {style}"
    info.styleMapFamilyName = family if style in ("Regular", "Bold",
                                                  "Italic", "Bold Italic") else family
    info.styleMapStyleName = {"Regular": "regular", "Bold": "bold",
                              "Italic": "italic",
                              "Bold Italic": "bold italic"}[style]
    info.openTypeOS2WeightClass = weight
    if mono:
        info.postscriptIsFixedPitch = True
        panose = list(info.openTypeOS2Panose or [2, 11, 5, 9, 2, 2, 4, 2, 2, 4])
        panose[3] = 9  # proportion: monospaced
        info.openTypeOS2Panose = panose
    else:
        info.postscriptIsFixedPitch = False


def save_font(ufo, filename):
    os.makedirs(DIST, exist_ok=True)
    ttf = compileTTF(ufo, removeOverlaps=True)
    path = os.path.join(DIST, filename + ".ttf")
    ttf.save(path)
    ttf.flavor = "woff2"
    ttf.save(os.path.join(DIST, filename + ".woff2"))
    print("built", filename)


def build():
    styles = [("Regular", 400, False, False), ("Bold", 700, True, False),
              ("Italic", 400, False, True), ("Bold Italic", 700, True, True)]
    masters = {False: load_masters(False), True: load_masters(True)}
    for style, weight, bold, italic in styles:
        regular, black = masters[italic]
        base = interpolate(regular, black) if bold else copy.deepcopy(regular)
        decompose(base)
        # Mono is interpolated heavier than proportional Inter:
        # Regular wght ~480, Bold wght ~730 (t along Regular->Black).
        mono_base = interpolate(regular, black,
                                t=0.66 if bold else 0.16)
        decompose(mono_base)
        shear = math.tan(math.radians(10)) if italic else 0.0

        # --- proportional Inter + seven/zero stylings
        prop = copy.deepcopy(base)
        add_alternates(prop, shear)
        prop.features.text = resolve_includes(prop.features.text or "") + ALT_FEATURES
        set_info(prop, "Inter", style, weight, italic, mono=False)
        save_font(prop, "Inter-" + style.replace(" ", ""))

        # --- Inter Mono
        mono = copy.deepcopy(mono_base)
        add_alternates(mono, shear)
        add_box_block_braille(mono, bold)
        add_legacy_computing(mono, bold)
        fit_mono(mono, shear)
        mono.kerning.clear()
        mono.groups.clear()
        mono.features.text = strip_features(
            resolve_includes(mono.features.text or ""), ["kern", "cpsp", "dlig", "calt"]) + MONO_FEATURES
        set_info(mono, "Inter Mono", style, weight, italic, mono=True)
        save_font(mono, "InterMono-" + style.replace(" ", ""))


if __name__ == "__main__":
    build()
