# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""Where a drawn curve stands and where it hangs (ours, Hair from Shapes 1.2.132 and 1.2.134; the original has nothing of
it). Pure Python, no bpy: the viewport gives the surface as functions of a ray and of a point (Ground).

Every curve the Draw sub-tool makes has its root on the head. The original put a first click off the head on the plane
facing the camera through the orbit pivot: the root floated wherever the pivot's depth happened to be. Now a first click,
or the start of a stroke, that misses the head lands on the head's point nearest to the cursor's ray (the outline under
the cursor: rootAt). With a hair cap (the scalp) the roots go on the cap: a root aimed at the head outside it (the face,
the neck) or past it goes to the cap's point nearest to where it was aimed, its edge. A root moved later (the drag, G, the
gizmo's move) slides over that surface (keepRoots), at the height over it it had, no more than a drawn root's.

Off the head (1.2.134) the original put a point on the plane facing the camera through the curve's last anchor, so the
same stroke drawn from the front and from the side made two curves. Now a point off the head lies as far from the head's
upright middle line as the point before it: the hair hangs straight down round the head, on the upright cylinder about
that line through the point before it, and above that point on the dome that closes the cylinder (hangPoint). Where the
cursor's ray passes outside that surface, the point is the one of the ray nearest to it. The surface is the same from
every view, so a stroke that follows it makes the same curve from any of them."""
import math
from dataclasses import dataclass
from typing import Any

from .vec3 import Vec3

NEAR_STEPS = 64                                                     # rayNearest: samples along the ray across the head's sphere
NEAR_HALVE = 30                                                     # then golden-section steps around the best one
AIM_EPS = 1e-6                                                      # a scalp this much behind the head along the ray still counts as hit first


@dataclass(eq=False)
class Ground:
    """the surface drawn roots stand on: `hit(ray)` -> (point, unit normal) or None, its front under the cursor;
    `nearest(p)` -> (point, unit normal) or None, its closest point to p; `aim(ray)` (with a scalp of its own: the
    head under the cursor, where a root is aimed; None when the ground is the head itself); `centre` and `reach`: a
    sphere that holds the surface (the head's box), where a ray that misses is searched (rayNearest)"""
    hit: Any
    nearest: Any
    aim: Any = None
    centre: Vec3 | None = None
    reach: float = 1.0


@dataclass(eq=False)
class Rules:
    """what the Draw sub-tool follows beyond the original (ops_draw.draw_rules): `ground`, the Ground roots go on (None:
    no head shown, roots land as in the original); `centre`, the head's middle"""
    ground: Ground | None = None
    centre: Vec3 | None = None


def rayNearest(ground, ray):
    """the ground's point nearest to the ray (the outline under a cursor that misses it), with its normal, or None: the
    distance from a point of the ray to the surface is sampled across the head's sphere, then narrowed round the least.
    The least of those distances is the ray's own distance to the surface, so the closest point of the surface to that
    point of the ray is the surface's closest point to the ray"""
    o, d = ray.origin, ray.direction.clone().normalize()
    c = ground.centre if ground.centre is not None else o.clone().addScaledVector(d, 1.0)
    tc = c.clone().sub(o).dot(d)
    lo, hi = max(tc - ground.reach, 0.0), max(tc + ground.reach, 0.0)
    if hi <= lo:
        return None

    def gap(t):
        p = o.clone().addScaledVector(d, t)
        h = ground.nearest(p)
        return (math.inf, None) if h is None else (h[0].distanceTo(p), h)
    step = (hi - lo) / NEAR_STEPS
    best, bt = math.inf, lo
    for k in range(NEAR_STEPS + 1):
        g = gap(lo + step * k)[0]
        if g < best:
            best, bt = g, lo + step * k
    a, b = max(bt - step, lo), min(bt + step, hi)
    r = (math.sqrt(5) - 1) / 2
    x1, x2 = b - r * (b - a), a + r * (b - a)
    f1, f2 = gap(x1)[0], gap(x2)[0]
    for _ in range(NEAR_HALVE):
        if f1 <= f2:
            b, x2, f2 = x2, x1, f1
            x1 = b - r * (b - a); f1 = gap(x1)[0]
        else:
            a, x1, f1 = x1, x2, f2
            x2 = a + r * (b - a); f2 = gap(x2)[0]
    t = x1 if f1 <= f2 else x2
    h = gap(t)[1] if min(f1, f2) <= best else gap(bt)[1]
    return None if h is None else (h[0].clone(), h[1].clone())


def onto(ground, p):
    """the ground's point nearest to p (where a root was aimed at or moved to), with its normal, or None"""
    h = ground.nearest(p)
    return None if h is None else (h[0].clone(), h[1].clone())


def rootAt(ground, ray):
    """where a root aimed along `ray` stands, (point, unit normal) on the ground, or None: the ground under the cursor;
    with a scalp, a cursor on the head outside it (the head hit first) the scalp's point nearest to that; off the ground
    the point nearest to the ray (rayNearest)"""
    h = ground.hit(ray)
    if ground.aim is not None:
        a = ground.aim(ray)
        if a is not None and (h is None or a[0].distanceTo(ray.origin) < h[0].distanceTo(ray.origin) - AIM_EPS):
            return onto(ground, a[0])
    if h is not None:
        return h[0].clone(), h[1].clone().normalize()
    return rayNearest(ground, ray)


def hangPoint(ray, base, centre):
    """where a point off the head goes (1.2.134): on the surface `base` stands on, the points as far from the upright
    line through `centre` (the head's middle; y is up) as `base` — the cylinder below base's height, the half sphere
    about the line's point at that height above it. The first such point along the ray; for a ray that passes outside,
    its point nearest to the line below base's height (nearest to its top where the ray runs along it). None for a ray
    of no length"""
    o, d = ray.origin, ray.direction.clone()
    if d.lengthSq() <= 0:
        return None
    d.normalize()
    cx, cz, y0 = centre.x, centre.z, base.y
    r = math.hypot(base.x - cx, base.z - cz)
    best = math.inf
    ox, oz = o.x - cx, o.z - cz
    a = d.x * d.x + d.z * d.z
    if a > 1e-12:                                                   # (the cylinder, below y0)
        b = ox * d.x + oz * d.z
        q = b * b - a * (ox * ox + oz * oz - r * r)
        if q >= 0:
            for t in ((-b - math.sqrt(q)) / a, (-b + math.sqrt(q)) / a):
                if 0 < t < best and o.y + t * d.y <= y0:
                    best = t
    wy = o.y - y0                                                   # (the dome, above y0)
    b = ox * d.x + wy * d.y + oz * d.z
    q = b * b - (ox * ox + wy * wy + oz * oz - r * r)
    if q >= 0:
        for t in (-b - math.sqrt(q), -b + math.sqrt(q)):
            if 0 < t < best and o.y + t * d.y >= y0:
                best = t
    if best == math.inf:
        # outside: the point of the ray nearest to the half line (cx, y0 - s, cz), s >= 0
        bb = -d.y; dd = ox * d.x + wy * d.y + oz * d.z; e = -wy
        den = 1 - bb * bb
        t, s = ((bb * e - dd) / den, (e - bb * dd) / den) if den > 1e-9 else (-dd, 0.0)
        if s < 0:
            t = -dd
        best = max(t, 0.0)
    return o.clone().addScaledVector(d, best)


def lifted(got, lift):
    """a ground point (point, normal) lifted along its normal"""
    return got[0].clone().addScaledVector(got[1], lift)


# ---- roots moved later (the drag in Select, G, the gizmo's move) ----

def rootAnchors(P, anchors):
    """the anchors of `anchors` that are the root of a hair curve: the first anchor of an open hair curve (not a ring, a
    junction, a crown connector, a converted edge or an X's edge, nor a lock started from anchors, whose root follows
    them), attached to no curve, and no other curve's anchor but a first one. In the order given"""
    pool = set(anchors)
    first, other = set(), set()
    for c in P.curves():
        rib = c.rib if isinstance(c.rib, dict) else None
        plain = not (c.ring or c.junc or c.conn or c.para or c.path or c.closed or (rib is not None and rib.get('ends')))
        for k, a in enumerate(c.anchors):
            if a in pool:
                (first if k == 0 and plain else other).add(a)
    return [a for a in anchors if a in first and a not in other and a.att is None]


def rootHeights(roots, ground, most):
    """how high each root stands over the ground now (0 under it), `most` at most: the height it keeps as it moves"""
    out = []
    for a in roots:
        h = ground.nearest(a.pos)
        if h is None:
            out.append(0.0); continue
        q, n = h
        out.append(min(max(a.pos.clone().sub(q).dot(n), 0.0), most))
    return out


def keepRoots(roots, heights, ground, lead=None, ray=None):
    """the roots back on the ground after a move: each over the ground's point nearest to where the move put it, at its
    own height (rootHeights); `lead` (the anchor under the cursor in a drag) over where `ray` aims (rootAt). Returns the
    anchors moved"""
    out = []
    for a, h in zip(roots, heights):
        got = rootAt(ground, ray) if a is lead and ray is not None else onto(ground, a.pos)
        if got is None:
            continue
        a.pos.copy(lifted(got, h)); out.append(a)
    return out
