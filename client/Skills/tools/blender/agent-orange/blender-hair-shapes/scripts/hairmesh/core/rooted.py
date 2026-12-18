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
same stroke drawn from the front and from the side made two curves. 1.2.134 put every point off the head as far from the
head's upright middle line as the point before it (hangPoint, kept for scripts): a lock wrapping round the head came out
the same from every view, but one that stands up (a mohawk fin drawn from the side) curled round the head, and one that
sweeps out or forward came out further apart from view to view than on the plane.

Since 1.2.142 the points off the head go by runs (hangRun): the points in the air one after another, from the point
before them (where the lock left the head, `leave`). A run hangs round the head, on the upright cylinder about the
middle line through `leave` (wrapPoint), as long as every one of its points can: the cursor stays inside that cylinder's
outline and does not go up past `leave`. A run that goes up, or out past the outline, lies on the plane facing the view
through `leave`, every point of it, as before 1.2.133 (a lock that stands up or sweeps out is drawn as seen). A wrap and
a sweep out look the same on screen until the stroke passes the outline; a lock that wraps never does."""
import math
from dataclasses import dataclass
from typing import Any

from .vec3 import V3, Vec3

RISE = 0.1                                                          # a run still hangs with its points up to this share of the cylinder's radius above where it left the head (a hand's wobble)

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
    """where a point off the head went in 1.2.134 to 1.2.141 (the Draw now uses hangRun): on the surface `base` stands on, the points as far from the upright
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


def wrapPoint(ray, leave, prev, centre):
    """where a point of a run off the head goes while the run hangs round the head (1.2.142): on the upright cylinder
    about the line through `centre` (the head's middle; y is up) through `leave`, at most RISE of its radius above
    `leave`, the crossing of the ray nearest to `prev` (the run's point before, `leave` for its first). None when the
    ray passes outside the cylinder, meets it only higher, runs straight up or down, or has no length"""
    o, d = ray.origin, ray.direction.clone()
    if d.lengthSq() <= 0:
        return None
    d.normalize()
    cx, cz = centre.x, centre.z
    r = math.hypot(leave.x - cx, leave.z - cz)
    a = d.x * d.x + d.z * d.z
    if a <= 1e-12 or r <= 0:
        return None
    ox, oz = o.x - cx, o.z - cz
    b = ox * d.x + oz * d.z
    q = b * b - a * (ox * ox + oz * oz - r * r)
    if q < 0:
        return None
    top = leave.y + RISE * r
    best, bd = None, math.inf
    for t in ((-b - math.sqrt(q)) / a, (-b + math.sqrt(q)) / a):
        if t > 0 and o.y + t * d.y <= top:
            p = o.clone().addScaledVector(d, t)
            g = p.distanceTo(prev)
            if g < bd:
                best, bd = p, g
    return best


def facing(ray, base, cam_dir):
    """where the ray meets the plane facing the view (`cam_dir`, the camera's forward direction) through `base`, as the
    original placed a point in the air (edit.planeHit); None when it misses"""
    from .raycast import Plane
    return ray.intersectPlane(Plane().setFromNormalAndCoplanarPoint(cam_dir, base), V3())


def hangRun(rays, leave, centre, cam_dir=None):
    """(points, wraps): where a run of points off the head goes (1.2.142), one point a ray, the run having left the head
    at `leave`. wraps True: every ray has its point round the head (wrapPoint, each nearest the one before); False:
    every point on the plane facing the view through `leave` (facing; each through the one before, the same plane for
    one view; None where a ray misses it). `cam_dir` None: each ray's own direction (a script's stroke)"""
    pts, prev = [], leave
    for ray in rays:
        q = wrapPoint(ray, leave, prev, centre)
        if q is None:
            break
        pts.append(q); prev = q
    else:
        return pts, True
    return planeRun(rays, leave, cam_dir), False


def planeRun(rays, leave, cam_dir=None):
    """the points of a run on the plane facing the view through `leave` (facing), each through the one before: one plane
    for one view. `cam_dir` None: each ray's own direction"""
    pts, prev = [], leave
    for ray in rays:
        q = facing(ray, prev, cam_dir if cam_dir is not None else ray.direction.clone().normalize())
        pts.append(q)
        if q is not None:
            prev = q
    return pts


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


ALONG_HALVE = 40                                                    # rootAlong: halvings of the stretch of the ray searched


def rootAlong(ground, ray, h):
    """(ours, Hair from Shapes 1.2.154) where a root aimed along `ray` stands, `h` over the ground: on the ray itself where
    it passes h over the ground in front of the ground it hits (the root stays exactly under the cursor, its height
    taken toward the viewer); when the root goes elsewhere than under the ray (a cursor off the scalp: its edge, or off
    the head: the outline, rootAt) the ground's point lifted along its normal. None when nothing is found"""
    got = rootAt(ground, ray)
    if got is None:
        return None
    if h <= 0:
        return got[0].clone()
    o, d = ray.origin, ray.direction.clone().normalize()
    p, n = got
    t_hit = p.clone().sub(o).dot(d)
    if t_hit <= 0 or p.distanceTo(o.clone().addScaledVector(d, t_hit)) > 1e-7 * max(1.0, t_hit):
        return lifted(got, h)

    def gap(t):
        q = o.clone().addScaledVector(d, t)
        g = ground.nearest(q)
        return math.inf if g is None else q.distanceTo(g[0])
    lo, hi = max(t_hit - 4 * h / max(abs(d.dot(n)), 0.05), 0.0), t_hit
    if gap(lo) < h:
        return lifted(got, h)
    for _ in range(ALONG_HALVE):
        mid = (lo + hi) / 2
        if gap(mid) >= h:
            lo = mid
        else:
            hi = mid
    return o.clone().addScaledVector(d, lo)


def holdRoots(roots, heights, ground, aim=None):
    """(ours, Hair from Shapes 1.2.154) the roots back on the ground after a step of a move: `aim(anchor)` -> the ray
    through where the move shows the root on screen (a free move: it slides over the ground under it, rootAlong), or
    None (an axis, a typed value, a turn, a scale): over the ground's point nearest to where the move put it. Each at its
    own height (rootHeights). Returns the anchors moved"""
    out = []
    for a, h in zip(roots, heights):
        r = aim(a) if aim is not None else None
        if r is not None:
            p = rootAlong(ground, r, h)
        else:
            got = onto(ground, a.pos)
            p = lifted(got, h) if got is not None else None
        if p is None:
            continue
        a.pos.copy(p); out.append(a)
    return out


ON_TOL = 1e-6                                                       # offGround: of the model's size, the play of "on it"


def offGround(ground, p, most, tol=0.0):
    """whether the point p stands off the ground: under it, or farther from its nearest point than `most` (the most a
    root stands over it, rootHeights) by more than `tol`. A point past a scalp's edge is as far as its distance to
    the edge. None when the ground has no point near"""
    h = ground.nearest(p)
    if h is None:
        return None
    d = p.clone().sub(h[0])
    return d.dot(h[1]) < -tol or d.length() > most + tol


def holdOff(roots, heights, ground, most, tol=0.0):
    """(ours, Hair from Shapes 1.2.155) the roots that stand off the ground (offGround) put back over its nearest point,
    each at its height of `heights` (rootHeights: what it had before it was moved); the others stay where they are.
    Returns the anchors moved"""
    out = []
    for a, h in zip(roots, heights):
        if not offGround(ground, a.pos, most, tol):
            continue
        got = onto(ground, a.pos)
        if got is None:
            continue
        a.pos.copy(lifted(got, min(max(h, 0.0), most))); out.append(a)
    return out
