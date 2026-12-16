"""Build the animated logo of the docs home page (source/_hero_logo.html) from the logo PNG.

The letters and branches are traced into one SVG path. The grey code becomes three morse lines (DENDRIFY,
SODIUM, CALCIUM), each a row of dashes above a row of dots, that flow from the first d into the second.
Each line moves as one piece, so the messages stay readable, and repeats after a word gap. The first frame
is the logo as drawn.

Two details keep the logo sharp on 1x screens (external monitors):

* The code and the letters are two SVGs. Browsers redraw an animated SVG as a layer with smoothing, which
  would blur the letters if they were part of it.
* The letters are hinted for the desktop width (TARGET_W CSS px, set in custom.css): the straight edges of
  the stems, the baseline, the x-height and the crossbars sit on whole pixels, and every stem is 9 px wide.
  Each edge moves by less than half a pixel. Points near an edge move with it, and the control points of a
  curve move with its end points, so the curves stay smooth where they meet the hinted edges.

The constants below (the stems that frame the code, the viewBox) belong to the current logo. Check them if
the logo is redrawn.

Usage (needs ``pip install potracer pillow numpy scipy``; not needed to build the docs)::

    git show 740e86d:docs_sphinx/source/_static/dendrify_logo_light.png > logo.png   # the original logo
    python docs_sphinx/make_hero_logo.py logo.png
"""
import argparse
from pathlib import Path

import numpy as np
import potrace
from PIL import Image
from scipy import ndimage

OUT = Path(__file__).parent / 'source' / '_hero_logo.html'
TARGET_W = 558                # CSS px: the desktop width of the logo (.logo-anim in custom.css)
VB = (-8, 20, 2974, 1035)     # viewBox: the drawing plus a margin of 8
X0, X1 = 341, 1756            # the code runs between the two d stems
WORD_GAP = 160                # gap before a message repeats (the letter gaps are about 60)
SPEED = [54, 47, 50]          # logo units per second, a little different per line
S = TARGET_W / VB[2]          # CSS px per logo unit at the desktop width


def straight_edges(mask, axis, minrun=80):
    """Positions of the straight edges (longer than minrun) across the given axis."""
    d = np.diff(mask.astype(int), axis=axis)
    return sorted(int(i) + 1 for sign in (1, -1)
                  for i in np.nonzero((d == sign).sum(axis=1 - axis) > minrun)[0])


def snap_edges(edges, origin):
    """(edge, shift) pairs that put each edge on a whole pixel."""
    return [(e, round((e - origin) * S) / S + origin - e) for e in edges]


def snap_stems(edges, origin):
    """Like snap_edges for (left, right) stem pairs, keeping every stem a whole number of pixels wide."""
    assert len(edges) % 2 == 0, edges
    out = []
    for left, right in zip(edges[::2], edges[1::2]):
        L = round((left - origin) * S)
        R = L + round((right - left) * S)
        out += [(left, L / S + origin - left), (right, R / S + origin - right)]
    return out


def snap(v, table, along, reach=4, on_edge=1):
    """The shift of an outline point at v (one axis). A point within reach of a straight edge moves with
    that edge. A point on the edge (within on_edge, where the outline runs along it) goes exactly onto the
    edge's pixel line, because potrace leaves straight edges slightly wavy, which a 1x screen shows as grey
    fringes."""
    e, dv = min(table, key=lambda t: abs(t[0] - v))
    if abs(e - v) > reach:
        return 0.0
    return e + dv - v if along and abs(e - v) <= on_edge else dv


def hint(p, xsnap, ysnap, *directions):
    """The shift of an outline point p, given the directions of the outline at p (two at a corner)."""
    def along(axis):   # the outline runs within 15 degrees of the edges of this axis
        return any(abs(d[1 - axis]) > np.cos(np.radians(15)) * np.hypot(*d) > 0 for d in directions)
    return np.array([snap(p[0], xsnap, along(0)), snap(p[1], ysnap, along(1))])


def main(logo):
    im = np.asarray(Image.open(logo).convert('RGB')).astype(int)
    g = im.mean(2)
    H = g.shape[0]
    grey_all = (g > 100) & (g < 200) & (np.ptp(im, 2) < 20)

    # Letters and branches: the dark pixels. A grey dot of the logo sits on the left d's lower branch:
    # fill it into the branch, so the trace has no notch.
    black = g < 100
    lab, _ = ndimage.label(grey_all)
    for i, sl in enumerate(ndimage.find_objects(lab)):
        blob = lab == i + 1
        ring = ndimage.binary_dilation(blob, iterations=3) & ~blob
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if min(h, w) > 10 and black[ring].mean() > 0.3:   # a dot or dash, not an anti-aliased letter edge
            black |= ndimage.binary_dilation(blob, iterations=1)

    ys, xs = np.nonzero(black | grey_all)
    vb = (int(xs.min()) - 8, int(ys.min()) - 8, int(xs.max() - xs.min()) + 16, int(ys.max() - ys.min()) + 16)
    assert vb == VB, f'the logo changed: viewBox {vb}, expected {VB}; update the constants'

    xsnap = snap_stems(straight_edges(black, 1), VB[0])
    ysnap = snap_edges(straight_edges(black, 0), VB[1])
    paths = potrace.Bitmap(~black).trace(   # potracer traces the False pixels
        turdsize=20, turnpolicy=potrace.POTRACE_TURNPOLICY_MINORITY, alphamax=1.0,
        opticurve=True, opttolerance=0.2)
    xy = lambda q: np.array([q.x, q.y])
    pt = lambda p: f'{p[0]:.2f},{p[1]:.2f}'
    d = []
    for curve in paths:
        # Hint the points on the outline; the control points of a curve move with its end points, so the
        # outline stays smooth where curves join.
        ends = [xy(s.end_point) for s in curve.segments]   # the last end is the start point
        assert np.allclose(ends[-1], xy(curve.start_point))
        shifts = [hint(e, xsnap, ysnap, e - xy(s.c if s.is_corner else s.c2))
                  for e, s in zip(ends, curve.segments)]
        d.append('M' + pt(ends[-1] + shifts[-1]))
        for k, s in enumerate(curve.segments):
            prev, before = ends[k - 1], shifts[k - 1]
            if s.is_corner:
                c = xy(s.c)
                corner = c + hint(c, xsnap, ysnap, c - prev, ends[k] - c)
                d.append('L' + pt(corner) + 'L' + pt(ends[k] + shifts[k]))
            else:
                c1, c2 = xy(s.c1) + before, xy(s.c2) + shifts[k]
                d.append('C' + pt(c1) + ' ' + pt(c2) + ' ' + pt(ends[k] + shifts[k]))
        d.append('Z')
    letters = ''.join(d)

    # The code: grey dots and dashes (not the thin anti-aliased slivers along the letters), in six rows.
    grey = (g > 120) & (g < 200) & (np.ptp(im, 2) < 20)
    lab, _ = ndimage.label(grey)
    rows = {}
    for i, sl in enumerate(ndimage.find_objects(lab)):
        y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
        if (lab[sl] == i + 1).sum() < 300 or x1 - x0 < 15 or y1 - y0 < 10:
            continue
        rows.setdefault(round((y0 + y1) / 2 / 10), []).append((x0, x1, y0, y1))
    rows = [sorted(v) for _, v in sorted(rows.items())]
    assert len(rows) == 6, [len(r) for r in rows]

    P = X1 - X0
    lines, keyframes = [], []
    for k, line in enumerate([rows[0] + rows[1], rows[2] + rows[3], rows[4] + rows[5]]):
        first, last = min(e[0] for e in line), max(e[1] for e in line)
        L = max(P, last - first + WORD_GAP)   # repeat period; at least the window, so the first frame is the logo
        els = []
        for x0, x1, y0, y1 in line:
            w, h = x1 - x0, y1 - y0
            for shift in (0, -L):
                if w > h * 1.5:   # dash
                    els.append(f'<rect x="{x0 + shift}" y="{y0}" width="{w}" height="{h}"/>')
                else:            # dot
                    els.append(f'<circle cx="{(x0 + x1) / 2 + shift:.1f}" cy="{(y0 + y1) / 2:.1f}" '
                               f'r="{(w + h) / 4:.1f}"/>')
        keyframes.append(f'@keyframes logo-flow-{k}{{to{{transform:translateX({L}px)}}}}')
        lines.append(f'<g class="logo-line" style="animation-name:logo-flow-{k};'
                     f'animation-duration:{L / SPEED[k]:.1f}s">{"".join(els)}</g>')

    viewbox = ' '.join(map(str, VB))
    OUT.write_text(f'''<div class="logo-anim" role="img" aria-label="Dendrify">
<style>{''.join(keyframes)}</style>
<!-- Generated by docs_sphinx/make_hero_logo.py. Two layers: the moving code below, the still letters above.
     The letters are a separate SVG so the browser never redraws them as part of an animated layer, which
     blurs them on 1x screens. -->
<svg class="logo-code-layer" viewBox="{viewbox}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
<defs><clipPath id="logo-clip"><rect x="{X0}" y="0" width="{P}" height="{H}"/></clipPath></defs>
<g class="logo-code" clip-path="url(#logo-clip)">{''.join(lines)}</g>
</svg>
<svg class="logo-letters-layer" viewBox="{viewbox}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
<path class="logo-letters" d="{letters}"/>
</svg>
</div>
''')
    print(f'wrote {OUT}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('logo', help='the logo PNG (dark letters, grey code, light background)')
    main(parser.parse_args().logo)
