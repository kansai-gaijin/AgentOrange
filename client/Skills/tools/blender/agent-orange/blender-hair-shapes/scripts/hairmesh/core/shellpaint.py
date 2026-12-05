# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
# Ported from Stylized HairMesh Creator 1.0.3 by catarackta (https://catarackta.netlify.app/), used with the author's permission.
"""The Proxy shell brush and its lasso: a port of shellWallPts, shellWalls, shellLasso and paintShellMask
(hair-modeler.clean.html:9826-9902 of 1.0.3). The brush paints the WALLS of the locks under the shells being painted
(not converted): each wall is sampled across, between its curve A's point and the nearest point of its curve B, and
where the brush covers the wall there both curves' masks get it (the mask is kept per curve, MASK_N weights, as the
Density's); then along the curves themselves.

The original keeps the walls' A / B points in a module Map (SHELL_WALL); here the caller keeps that dict (`walls`:
wall id -> its entry), so nothing outlives a project or a test. The occlusion is the caller's too: seen(L, q) — the
original's seen() of paintShellMask (a ray from the camera; the lock's own walls hide a point only when nearer than a
quarter of its radius) — asked only where the original asks it: never while painting through or erasing."""
from math import hypot

from .density import MASK_N, dabMask, shellsOf
from .geom import pointOnCurve
from .headobj import float32
from .js import js_max, truthy


def shellWallPts(sf, A, B, walls):
    # port of shellWallPts (9827): the wall's A / B mask points and the A -> B pairing (the nearest B point), kept while
    # the two curves keep their samples
    e = walls.get(sf.id)
    if e is not None and e['sa'] is A.samples and e['sb'] is B.samples:
        return e
    pa = [pointOnCurve(A, i / (MASK_N - 1)) for i in range(MASK_N)]
    pb = [pointOnCurve(B, i / (MASK_N - 1)) for i in range(MASK_N)]
    jb = []
    for p in pa:
        bj = 0; bd = float('inf')
        for j, q in enumerate(pb):
            d = q.distanceToSquared(p)
            if d < bd:
                bd = d; bj = j
        jb.append(bj)
    e = {'sa': A.samples, 'sb': B.samples, 'pa': pa, 'pb': pb, 'jb': jb}
    walls[sf.id] = e
    return e


def shellWalls(P, L):
    # port of shellWalls (9834): the walls between two curves of the lock, in items' order
    ids = {c.id for c in L.cs}
    return [s for s in P.surfaces() if s.a in ids and s.b in ids]


def shellLasso(P, locks, sel_ids, poly, sub, strength, through, R, hard, screen, seen, walls, pts_of=None):
    """port of shellLasso (9837): Shift + drag — the walls inside the outline `poly` ([(x, y)...] pixels) painted full
    (the brush's strength), sub (Shift + Ctrl) — erased. Returns whether a weight changed."""
    if len(poly) < 3:
        return False
    xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
    x0 = min(xs); x1 = max(xs); y0 = min(ys); y1 = max(ys)
    if x1 - x0 < 3 and y1 - y0 < 3:
        return False

    def inPoly(x, y):                                               # even-odd rule; the outline closes by itself
        if x < x0 or x > x1 or y < y0 or y > y1:
            return False
        c = False; j = len(poly) - 1
        for i in range(len(poly)):
            xi, yi = poly[i]; xj, yj = poly[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                c = not c
            j = i
        return c
    return paintShellMask(P, locks, sel_ids, None, 'erase' if sub else 'paint', 1, strength, through, R, hard, screen, seen, walls,
                          weightAt=lambda sc: 1 if inPoly(sc[0], sc[1]) else 0, pts_of=pts_of)


def paintShellMask(P, locks, sel_ids, m, op, amt, strength, through, R, hard, screen, seen, walls, weightAt=None, pts_of=None):
    """port of paintShellMask (9852 of 1.0.3): one dab of the Proxy shell brush at m = (x, y) pixels (or the lasso's
    weightAt(screen point) -> 0 ... 1). op: 'paint' | 'erase' (Ctrl) | 'smooth'; amt as the Density's; strength,
    through: S.shellBrush; R, hard: S.brushR, S.brushHard; screen(p): (x, y, z) or None; locks: the LOCK_CACHE's locks
    in its order; seen(L, q): the point q of lock L is seen (asked only when not painting through and not erasing);
    walls: the caller's SHELL_WALL. A lock under several shells being painted: the selected ones, else the newest.
    pts_of(c) (ours): the curve's MASK_N points pointOnCurve(c, i / (MASK_N - 1)) kept by the caller (blender's
    mask_points); the points across a wall (the five lerps of each pair) are kept with the wall's entry — the same values,
    made once, so a stroke projects each point once. Returns whether a weight changed."""
    from .brush import brushWeight
    from .edit import isVisible
    sel = set(sel_ids)

    def pick(L):
        al = [k for k in shellsOf(P, L) if k.type == 'shell' and not truthy(getattr(k, 'baked', None))]
        sl = [k for k in al if k.id in sel]
        if sl:
            return sl
        if al:
            best = al[0]
            for b in al[1:]:
                best = best if best.id > b.id else b                # (all.reduce((a, b) => a.id > b.id ? a : b))
            return [best]
        return []
    target = 0 if op == 'erase' else strength
    thru = bool(through) or op == 'erase'
    changed = False
    if weightAt is not None:
        wAt = weightAt
    else:
        def wAt(sc):
            dx = sc[0] - m[0]; dy = sc[1] - m[1]
            if dx >= R or dx <= -R or dy >= R or dy <= -R:          # (ours: outside the circle's square — hypot is never below |dx| nor |dy|)
                return 0
            d = hypot(dx, dy)
            return brushWeight(d, R, hard) if d < R else 0
    for L in locks:
        kl = pick(L)
        if not kl:
            continue

        def ok(q, L=L):
            return True if thru else seen(L, q)
        dab = {}                                                    # curve id -> [MASK_N] float32 brush weights along it (a Map: insertion order)

        def hit(c, i, w, dab=dab):
            a = dab.get(c.id)
            if a is None:
                a = dab[c.id] = [0.0] * MASK_N
            if w > a[i]:
                a[i] = float32(w)                                   # (a Float32Array)
        for sf in shellWalls(P, L):
            A = P.items.get(sf.a); B = P.items.get(sf.b)
            if (not A or not B or A.arc is None or B.arc is None or len(A.samples) < 2 or len(B.samples) < 2
                    or not isVisible(P, A) or not isVisible(P, B)):
                continue
            e = shellWallPts(sf, A, B, walls)
            qs = e.get('q')
            if qs is None:                                          # (ours: the points across the wall, made once with it)
                qs = e['q'] = [[e['pa'][i].clone().lerp(e['pb'][e['jb'][i]], s) for s in (0, 0.25, 0.5, 0.75, 1)] for i in range(MASK_N)]
            for i in range(MASK_N):
                bw = 0
                for q in qs[i]:
                    sc = screen(q)
                    if sc is None or sc[2] > 1:
                        continue
                    w = wAt(sc)
                    if w > bw and ok(q):
                        bw = w
                if bw > 0:
                    hit(A, i, bw); hit(B, e['jb'][i], bw)
        # and along the curves themselves (a stretch of a curve no wall pairs to an A point could not be reached)
        for c in L.cs:
            if c.arc is None or len(c.samples) < 2 or not isVisible(P, c):
                continue
            cp = pts_of(c) if pts_of is not None else None
            for i in range(MASK_N):
                p = cp[i] if cp is not None else pointOnCurve(c, i / (MASK_N - 1)); s = screen(p)
                if s is None or s[2] > 1:
                    continue
                w = wAt(s)
                if w > 0 and ok(p):
                    hit(c, i, w)
        for k in kl:
            for cid, D in dab.items():
                if dabMask(k, cid, [w or None for w in D], op, amt, target):   # (a weight 0: the dab does not reach the point)
                    changed = True
    return changed


def shell_seen(hit, dp, eps, rad, own):
    """the answer of paintShellMask's seen() (9864) from the first hit on the ray (None, or its distance) and dp — the
    camera's distance to the point: nothing in front of it but this lock (its own walls hide it only when nearer than a
    quarter of the lock's radius: its far side behind its own front walls)"""
    return hit is None or hit >= dp - js_max(eps, 0.02 * (rad or 0)) or (own and hit >= dp - 0.25 * (rad or 0))


__all__ = ['paintShellMask', 'shellLasso', 'shellWallPts', 'shellWalls', 'shell_seen']
