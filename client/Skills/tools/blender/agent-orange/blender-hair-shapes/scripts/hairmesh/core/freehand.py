# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""The Freehand mode of the Draw page (ours, docs/features-adicionadas.md; the original has no such thing): a stroke of
screen points -> one polyline on the surface -> one curve through fitPolyline, and only that finished curve goes off the
surface. Pure Python; the viewport only supplies the rays and the hit functions.

The search for a point follows the steps of surfacePoint (hair-modeler.clean.html:9493) without its pickCurve: the nearest
of the `hits` (Project On: the head and the meshes, or the head alone), then the plane. A point that hits nothing keeps the
depth of the last point that hit, as lifted (the plane facing the view through it); before the first hit, the plane
through the pivot, as planeHit(m, pivot, camDir()). A stroke pressed off the surface that comes onto it starts where it
meets it instead (ours, 1.2.36: enterSurface), unless Alt holds it in the air. A surface far behind that plane is no hit (an edge the stroke went
past), and once in the air one far in front of it neither (JUMP: a side lock drawn from the side hangs past the jaw and
the shoulder instead of falling onto them).

The lift: a point moved along its own normal carries the surface's noise out with it, more the farther it goes (at 8 % the
stroke runs from side to side), so the fit works on the points ON the surface and each anchor it keeps moves along the
normals averaged over the stroke around it, in a window that grows with the lift. Root Rise eases the lift in from the
stroke's first point, so the root of the drawn hair sits on the head and the hair rises off it.

Project On Reference (ours, Hair from Shapes 1.2.17): the stroke lands on a reference mesh of the hairstyle (a sculpt, a
generated model) and goes the Distance UNDER its surface (the hits give the normal turned into the hair); a negative
Distance (1.2.35) puts it that far OVER the surface, where the pictures show more hair than the mesh has. Each point
also knows how far the head lies under it (`gap_of`, Stroke.gaps): Root Rise then starts the curve on the head and eases it
up to that depth, and no point goes deeper than the head's surface where the reference's hair is thinner than the
Distance (a hairline, a part).

The filter: a screen sample counts when it lies MIN_PX pixels or more from the last one that counted. The press counts,
the release is one more sample. Fingers shake by a pixel or two and fitPolyline keeps every turn over 50 degrees as a
corner, so samples a pixel apart would turn the shake into corners; six pixels apart it takes a real turn."""
import math
from math import hypot
from dataclasses import dataclass, field

from . import edit
from .fit import FIT_TOL, fitPolyline
from .js import js_pow
from .vec3 import Vec3

MIN_PX = 6.0                                                        # the filter, in region pixels at UI scale 1
LIFT = 1.2                                                          # Distance from Head's default, % of the model size: placePoint's 0.012 (4647)
SIMPLIFY_SPAN = 6.0                                                 # Simplify 1 is 2^6 times the original's tolerance
NORMAL_SPAN = 2.5                                                   # the window the lift averages the normals over, in lifts on each side
# ours (Hair from Shapes 1.2.14): hair that leaves the head hangs in the air. A hit more than this (% of the model size)
# behind the plane facing the view through the stroke's last hit is no hit: the stroke went past an edge (the jaw, an
# ear, the head's outline) and goes on in the air. In the air it lands again only on a surface within this of that plane,
# behind or in front: a side lock drawn from the side fell onto the neck behind the jaw and then onto the shoulder that
# sticks out toward the view under its ends. A stroke that only slips off the edge of the head for a sample or two comes
# back onto it, nearer than this.
JUMP = 3.0
# ours (Hair from Shapes 1.2.32): where the surface runs away from the view (the top of the head seen from behind or from
# the side, near the reference's outline), MIN_PX of screen covers centimetres of it, and the stroke's samples lay that
# far apart: the fit had no point in between, and Root Rise's anchor fell on the second sample, so the Back drawn from
# behind climbed from the scalp over 3 cm, under the Sides' rear edge (a crease along the crown from behind). Samples go
# in between (fillIn), halving the screen step, until the hits lie no farther apart than FILL_RATIO times the step seen
# face on (as on a surface facing the view), FILL_DEPTH halvings at most: a surface up to 48 degrees off the view gets
# none, one 80 degrees off it three more per step.
FILL_RATIO = 1.5
FILL_DEPTH = 6
# ours (Hair from Shapes 1.2.36): a stroke pressed just past an outline (the top of the head seen from behind) had its
# first points in the air, on the plane facing the view through the pivot, which has nothing to do with the hair: the
# Back drawn from the dome's top edge put a root 5 cm forward of the hair, over the head, and its wall tore. Such a stroke
# now starts where it comes onto the surface (enterSurface): the screen step is halved toward the edge this many times
EDGE_BISECT = 12
# ours (Hair from Shapes 1.2.132): a stroke drawn the other way, from its tip in the air onto the head, was cut to the part
# on the head by enterSurface. With a ground (rooted.Rules) only a stroke pressed this close to the surface (the path in
# the air before it, in pixels at UI scale 1) starts where it meets it; a longer one keeps its part in the air, and its
# root is the end on the head (settle)
ENTER_PX = 4 * MIN_PX
ON_GROUND = 1e-6                                                    # (model units) a root this near the ground is on it: settle leaves it


@dataclass(eq=False)
class Stroke:
    """a stroke in course: the points kept, on the surface or in the air; the normal each one is lifted by, None in the
    air; the last one that hit something, its normal and how far along the stroke it is; the last screen sample that
    counted; whether the last point kept is in the air. `lift` and `rise` (Distance from Head and Root Rise, model
    units): a point in the air goes on the plane through the last hit as lifted, so the hair leaves the surface where it
    stands and hangs on at that height, under the cursor"""
    pts: list = field(default_factory=list)
    normals: list = field(default_factory=list)
    last: Vec3 | None = None
    screen: tuple | None = None
    air: bool = False
    lift: float = 0.0
    rise: float = 0.0
    lastN: Vec3 | None = None
    lastS: float = 0.0
    length: float = 0.0
    gaps: list = field(default_factory=list)                        # (Project On Reference) how far the head lies under each point, None off it
    directions: list = field(default_factory=list)                  # each reference sample's own view ray, including fillIn
    rays: list = field(default_factory=list)                        # (ours, 1.2.132) each point's ray, for settle
    held: list = field(default_factory=list)                        # (ours, 1.2.132) each point: placed in the air with Alt held
    drawn: float = 0.0                                              # (ours, 1.2.132) the screen path so far, in pixels
    runFrom: int = -1                                               # (ours, 1.2.142) the first point of the run in the air the last point belongs to, -1: none (rooted.hangRun)
    runLeave: Vec3 | None = None                                    # where that run left the head
    runWraps: bool = True                                           # it hangs round the head so far (else it is on the plane facing the view)


def farEnough(stroke, x, y, min_px=MIN_PX):
    """the filter: True when (x, y) counts, and then it is the new reference"""
    s = stroke.screen
    if s is not None and hypot(x - s[0], y - s[1]) < min_px:
        return False
    if s is not None:
        stroke.drawn += hypot(x - s[0], y - s[1])
    stroke.screen = (x, y)
    return True


def lifted(p, n, lift):
    return p.clone().addScaledVector(n, lift)


def landing(ray, hits):
    """the answer of `hits` (each hit(ray) -> (point, unit normal or None) or None) nearest along the ray, or None: hair over
    the head wins, as pickObjects over pickables() (surfacePoint, 9493)"""
    best = None; near = math.inf
    for hit in hits:
        h = hit(ray)
        if h is not None:
            d = h[0].distanceTo(ray.origin)
            if d < near:
                best = h; near = d
    return best


CEILING_STEP = 0.25                                                 # Max Height's march along the ray, in ceilings
CEILING_BISECT = 12                                                 # then halvings: 0.25 / 4096 of a ceiling


def underCeiling(ray, t0, ceiling, height, reach):
    """Project On Reference with Max Height (ours, Hair from Shapes 1.2.21): where the reference stands more than `ceiling`
    over the head (a bun, a bow, a ponytail), the stroke's point goes on along the ray, through it, to the first point
    that is `ceiling` or less over the head. The stroke then passes under the bun at that height, down the side of the
    head to its foot, where hair drawn into a bun belongs, instead of climbing onto it. The point stays under the cursor.
    `t0`: the reference's surface along the ray; height(p) -> how far the head lies under p (negative inside it), None
    off the head; `reach`: how far past t0 to look. The point, or None when the ray comes no that close to the head
    within `reach` (the stroke goes on in the air)."""
    step = ceiling * CEILING_STEP
    if step <= 0 or reach <= 0:
        return None
    from .raycast import Ray
    from .vec3 import V3
    r = Ray(ray.origin.clone(), ray.direction.clone().normalize())
    at = lambda t: r.at(t, V3())                                    # noqa: E731

    def low(t):
        h = height(at(t))
        return h is not None and h <= ceiling
    prev = t = t0
    while t - t0 < reach:
        t = min(t + step, t0 + reach)
        if low(t):
            lo, hi = prev, t
            for _ in range(CEILING_BISECT):
                mid = (lo + hi) / 2
                if low(mid):
                    hi = mid
                else:
                    lo = mid
            return at(hi)
        prev = t
    return None


def strokeHit(stroke, ray, cam_dir, hits, jump=0.0, hang=False):
    """what the ray lands on for the stroke (strokePoint): the nearest of `hits`, (point, normal), or None: no hit with
    `hang`, and with `jump` none past an edge (see strokePoint)"""
    h = None if hang else landing(ray, hits)
    if h is not None and jump > 0 and stroke.last is not None:
        q = edit.planeHit(ray, stroke.last, cam_dir)
        if q is not None:
            gap = h[0].distanceTo(ray.origin) - q.distanceTo(ray.origin)
            if gap > jump or (stroke.air and gap < -jump):
                h = None
    return h


def enterSurface(stroke, a, b, ray_at, cam_dir, pivot, hits, jump=0.0, hang=False, gap_of=None, rules=None, edge_px=None):
    """a stroke that started off the surface and comes onto it with the sample at screen point `b` (the last one that
    counted was `a`) starts where it meets the surface (ours, Hair from Shapes 1.2.36: see EDGE_BISECT): while it has hit
    nothing, without `hang` (Alt: in the air on purpose), the step from `a` to `b` is halved toward the edge, the points
    in the air are dropped, and the first hit is the stroke's first point. Returns the edge's screen point (the stroke
    goes on from there), or None when nothing changed. Before b's own sample (fillIn, strokePoint).
    `edge_px` (ours, 1.2.132, with a ground): only when the path in the air before this step is that short (pixels); a
    longer one was drawn from its tip (ENTER_PX). `rules`: strokePoint's"""
    if hang or a is None or not stroke.pts or stroke.last is not None:
        return None
    if edge_px is not None and stroke.drawn - hypot(b[0] - a[0], b[1] - a[1]) > edge_px:
        return None
    if strokeHit(stroke, ray_at(*b), cam_dir, hits, jump) is None:
        return None
    lo, hi = a, b
    for _ in range(EDGE_BISECT):
        m = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2)
        if strokeHit(stroke, ray_at(*m), cam_dir, hits, jump) is None:
            lo = m
        else:
            hi = m
    stroke.pts.clear(); stroke.normals.clear(); stroke.gaps.clear(); stroke.directions.clear()
    stroke.rays.clear(); stroke.held.clear()
    stroke.length = 0.0; stroke.air = False
    strokePoint(stroke, ray_at(*hi), cam_dir, pivot, hits, jump, False, gap_of, rules)   # (hi always hits: it only moves to hits)
    return hi


def fillIn(stroke, a, b, ray_at, cam_dir, pivot, hits, jump=0.0, hang=False, gap_of=None, depth=FILL_DEPTH, room=None, rules=None):
    """samples between the last one that counted (screen point `a`) and the next one (`b`), appended in order by
    strokePoint, where the surface runs away from the view (FILL_RATIO): the hit under `b` lies farther from the stroke's
    last point than `room`, FILL_RATIO times the step from `a` to `b` seen face on (on the plane facing the view through
    the last point). The screen step is halved, `depth` times at most. Nothing in the air: the last point and the hit
    under `b` are both on the surface. `ray_at(x, y)`: the ray through a screen point. Before b's own sample. `rules`:
    strokePoint's"""
    if depth <= 0 or hang or stroke.air or stroke.last is None or not stroke.pts or a is None:
        return
    rb = ray_at(*b)
    h = strokeHit(stroke, rb, cam_dir, hits, jump)
    if h is None:
        return
    last = stroke.pts[len(stroke.pts) - 1]
    if room is None:
        q = edit.planeHit(rb, last, cam_dir)
        if q is None:
            return
        room = FILL_RATIO * q.distanceTo(last)
    if h[0].distanceTo(last) <= room:
        return
    m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    fillIn(stroke, a, m, ray_at, cam_dir, pivot, hits, jump, hang, gap_of, depth - 1, room, rules)
    strokePoint(stroke, ray_at(*m), cam_dir, pivot, hits, jump, hang, gap_of, rules)
    fillIn(stroke, m, b, ray_at, cam_dir, pivot, hits, jump, hang, gap_of, depth - 1, room, rules)


def strokePoint(stroke, ray, cam_dir, pivot, hits, jump=0.0, hang=False, gap_of=None, rules=None):
    """where the ray lands: the nearest of `hits`, and that is the last hit, with its normal, or back along the ray where
    the surface gives none (the meshes); else in the air, with no normal: the plane facing the view through the last hit
    as the lift will lift it (Stroke), or through the pivot before any hit. Appended to the stroke and returned; None
    (nothing appended) when the plane is behind the ray.
    `jump` (> 0, model units; ours): a hit more than that behind the plane through the last hit is no hit (an edge the
    stroke went past), and once in the air one more than that in front of it neither (see JUMP).
    `hang` (ours: Alt held while drawing): no hit at all, the point is in the air — a lock hanging past the jaw, which the
    surface behind it (the neck, a shoulder) would otherwise catch.
    `gap_of` (ours, Project On Reference): gap_of(point, normal) -> how far the head lies under a point that landed, or None;
    kept in stroke.gaps (None in the air).
    `rules` (ours, Hair from Shapes 1.2.132, rooted.Rules): with a ground, a stroke's first point in the air stands on it,
    where a root aimed there would (rooted.rootAt: a mark for now, settle makes it the root), and the points in the air
    after it go on from it, not from the pivot. And (1.2.142) the points in the air (not with Alt, `hang`, which keeps the
    plane facing the view) go by runs (rooted.hangRun, hang_on): from the last hit as the lift will lift it, or from the
    point before them, a run hangs round the head while it can, else lies on the plane facing the view; the point that
    turns a run from the one to the other moves the run's earlier points onto the plane too."""
    h = strokeHit(stroke, ray, cam_dir, hits, jump, hang)
    ground = rules.ground if rules is not None else None
    in_run = False
    if h is not None:
        p = h[0].clone()
        n = h[1] if h[1] is not None else ray.direction.clone().multiplyScalar(-1)
    elif ground is not None and not stroke.pts:
        from .rooted import rootAt
        got = rootAt(ground, ray)
        p = got[0] if got is not None else edit.planeHit(ray, pivot, cam_dir)
        n = None
    else:
        falls = rules is not None and rules.centre is not None and not hang and bool(stroke.pts)
        if stroke.last is None and stroke.pts and (ground is not None or falls):
            base = stroke.pts[len(stroke.pts) - 1]
        elif stroke.last is None:
            base = pivot
        elif falls and stroke.air:
            base = stroke.pts[len(stroke.pts) - 1]
        elif stroke.lift != 0 and stroke.lastN is not None:
            base = lifted(stroke.last, stroke.lastN, stroke.lift * riseShare(stroke.lastS, stroke.rise))
        else:
            base = stroke.last
        if falls:
            p = hang_on(stroke, ray, base, rules.centre, cam_dir)
            in_run = True
        else:
            p = edit.planeHit(ray, base, cam_dir)
        n = None
    if p is not None:
        if not in_run:
            stroke.runFrom = -1                                     # (a point on a surface, the root, or one held with Alt ends the run)
        if stroke.pts:
            stroke.length += p.distanceTo(stroke.pts[len(stroke.pts) - 1])
        if n is not None:
            stroke.last = p.clone(); stroke.lastN = n.clone(); stroke.lastS = stroke.length
        stroke.pts.append(p); stroke.normals.append(n)
        stroke.rays.append(ray); stroke.held.append(n is None and bool(hang))
        if gap_of is not None:
            stroke.gaps.append(gap_of(p, n) if n is not None else None)
            stroke.directions.append(ray.direction.clone().normalize())
        stroke.air = n is None
    return p


def hang_on(stroke, ray, base, centre, cam_dir):
    """the point in the air for `ray` in a run (1.2.142, rooted.hangRun): the stroke's last point is in the run, or this
    one begins it from `base` (the run leaves the head there). While the run can hang round the head this point does
    (rooted.wrapPoint); the first point that cannot puts the run, its earlier points too (from their rays), on the plane
    facing the view through where it left, and the points after it go there. Returns the point (None: nothing to add)"""
    from .rooted import facing, planeRun, wrapPoint
    k = len(stroke.pts)
    if stroke.runFrom < 0 or stroke.runFrom > k or stroke.runLeave is None:
        stroke.runFrom, stroke.runLeave, stroke.runWraps = k, base.clone(), True
    leave = stroke.runLeave
    if stroke.runWraps:
        q = wrapPoint(ray, leave, stroke.pts[k - 1] if k > stroke.runFrom else leave, centre)
        if q is not None:
            return q
        stroke.runWraps = False
        if k > stroke.runFrom:
            again = planeRun(stroke.rays[stroke.runFrom:k], leave, cam_dir)
            for i, q in enumerate(again):
                if q is not None:
                    stroke.pts[stroke.runFrom + i] = q
            stroke.length = sum(stroke.pts[i].distanceTo(stroke.pts[i - 1]) for i in range(1, k))
    return facing(ray, stroke.pts[k - 1] if k > stroke.runFrom else leave, cam_dir)


def settle(pts, normals, ground, place=None, rays=None, held=None, lift=0.0, rise=0.0):
    """(points, normals, turned): a finished stroke with its root on the ground (ours, Hair from Shapes 1.2.132). A stroke
    that starts in the air and ends on a surface was drawn from its tip: it is turned round, its root the end on the
    surface. The root, its first point, goes on the ground (rooted.rootAt from its ray, or the ground's point nearest to
    it), with the ground's normal. Where the root came from the air or the stroke was turned, each point in the air
    (not one placed with Alt, `held`) is placed again from its ray (`rays`) by place(ray, base), base the point before it
    as the lift will put it (strokePoint): in this order the part in the air hangs from the root's end. A `place` with a
    `run` (1.2.142, ops_draw.hang_place) places each run of such points at once, run(rays, leave) -> points, leave the
    point before the run as the lift puts it (rooted.hangRun). `rays` None (a script's stroke): the points as given. The
    lists are new; `pts` and `normals` are not changed"""
    from .rooted import onto, rootAt
    pts, normals = list(pts), list(normals)
    if ground is None or not pts:
        return pts, normals, False
    rays = list(rays) if rays is not None else [None] * len(pts)
    held = list(held) if held is not None else [False] * len(pts)
    turned = normals[0] is None and normals[len(normals) - 1] is not None
    if turned:
        pts.reverse(); normals.reverse(); rays.reverse(); held.reverse()
    again = turned or normals[0] is None
    got = rootAt(ground, rays[0]) if normals[0] is None and rays[0] is not None else onto(ground, pts[0])
    if got is not None and (normals[0] is None or got[0].distanceTo(pts[0]) > ON_GROUND):
        pts[0], normals[0] = got
    if not again or place is None:
        return pts, normals, turned
    run = getattr(place, 'run', None)
    s = 0.0
    i = 1
    while i < len(pts):
        free = lambda k: normals[k] is None and not held[k] and rays[k] is not None   # noqa: E731
        if run is not None and free(i):
            j = i
            while j < len(pts) and free(j):
                j += 1
            leave = pts[i - 1] if normals[i - 1] is None else lifted(pts[i - 1], normals[i - 1], lift * riseShare(s, rise))
            for k, q in enumerate(run(rays[i:j], leave)):
                if q is not None:
                    pts[i + k] = q
            for k in range(i, j):
                s += pts[k].distanceTo(pts[k - 1])
            i = j
            continue
        if free(i):
            j = i - 1
            base = pts[j] if normals[j] is None else lifted(pts[j], normals[j], lift * riseShare(s, rise))
            q = place(rays[i], base)
            if q is not None:
                pts[i] = q
        s += pts[i].distanceTo(pts[i - 1])
        i += 1
    return pts, normals, turned


def limitDepthSlope(pts, directions, gaps, slope):
    """Keep a stroke on the near lock at an occlusion. Limit recession from each neighbour
    by the distance across the view. Two passes also cover a run of hits on a far surface."""
    if not slope:
        return pts
    out = list(pts)
    for step in (1, -1):
        for i in (range(1, len(out)) if step == 1 else range(len(out) - 2, -1, -1)):
            j = i - step
            if gaps[i] is None or gaps[j] is None:
                continue
            d = directions[i]
            if d.dot(directions[j]) < .98:
                continue
            delta = out[i].clone().sub(out[j])
            depth = delta.dot(d)
            limit = slope * delta.addScaledVector(d, -depth).length()
            if depth > limit:
                out[i] = out[i].clone().addScaledVector(d, limit - depth)
    return out


def smoothDepth(pts, directions, gaps, passes):
    """Fair the depth of a projected stroke while keeping every point on its own viewing ray.
    Endpoints, breaks in projection and turns to a different view stay fixed. Weight neighbours by
    their spacing across the view, so a straight slope stays straight even with uneven sampling."""
    if not passes or len(pts) < 3:
        return pts
    weights = []
    for i in range(1, len(pts) - 1):
        if any(g is None for g in gaps[i - 1:i + 2]):
            continue
        d = directions[i]
        if min(d.dot(directions[i - 1]), d.dot(directions[i + 1])) < .98:
            continue
        a = pts[i - 1].clone().sub(pts[i])
        b = pts[i + 1].clone().sub(pts[i])
        left = a.addScaledVector(d, -a.dot(d)).length()
        right = b.addScaledVector(d, -b.dot(d)).length()
        if min(left, right) > 1e-10:
            weights.append((i, d, left / (left + right)))
    for _ in range(passes):
        out = list(pts)
        for i, d, t in weights:
            offset = pts[i - 1].clone().lerp(pts[i + 1], t).sub(pts[i]).dot(d)
            out[i] = pts[i].clone().addScaledVector(d, .5 * offset)
        pts = out
    return pts


def headHit(P, ray):
    """the head as a hit function, by the three.js raycaster's port"""
    h = edit.pickHead(P, ray)
    return None if h is None else (h['point'].clone(), h['normal'].clone().normalize())


def simplifyTol(simplify):
    """Simplify (0..1) -> fitPolyline's share of the length: 0 is the original's tolerance, bit by bit; more, fewer anchors"""
    return FIT_TOL if simplify <= 0 else FIT_TOL * js_pow(2.0, simplify * SIMPLIFY_SPAN)


def isLine(pts):
    """at least 2 distinct points: less than that is no stroke"""
    return any(p.x != pts[0].x or p.y != pts[0].y or p.z != pts[0].z for p in pts)


def filledNormals(normals):
    """a normal for every point: off the surface the one before it, before the first hit the first one; None with no hit
    at all (a stroke on the plane has nothing to rise from)"""
    cur = next((n for n in normals if n is not None), None)
    if cur is None:
        return None
    out = []
    for n in normals:
        if n is not None:
            cur = n
        out.append(cur)
    return out


def smoothNormal(pts, normals, along, i, reach):
    """the normals around point i, weighted by a triangle `reach` long on each side of it along the stroke, as a unit vector
    (the point's own where they cancel out)"""
    x = y = z = 0.0
    for step in (-1, 1):
        j = i if step > 0 else i - 1
        while 0 <= j < len(pts):
            w = 1.0 - abs(along[j] - along[i]) / reach
            if w <= 0.0:
                break
            n = normals[j]
            x += n.x * w; y += n.y * w; z += n.z * w
            j += step
    v = Vec3(x, y, z)
    return v.normalize() if v.lengthSq() > 0 else normals[i]


def riseShare(s, rise):
    """how much of the lift a point `s` along the stroke gets with Root Rise `rise` (ours, 1.2.14): none at the root, all of
    it from `rise` on, eased in (smoothstep) so the hair leaves the head without a kink; all of it with no rise"""
    if rise <= 0:
        return 1.0
    t = min(max(s / rise, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


RISE_NEAR = (0.75, 1.5)                                             # a kept point this far along (in Root Rises) already ends it


def riseAnchor(pts, fit, rise):
    """the fit (fitPolyline's: clones of points of `pts`, in order) with an anchor where Root Rise ends: the first point
    of the stroke `rise` or more along it, unless one the fit keeps lies about there already (RISE_NEAR) (ours, Hair from
    Shapes 1.2.19). The fit works on the points on the surface, where the root's climb does not show, so its second
    anchor could lie far past the rise: the curve then climbed from the head over that whole span (3 cm on a back drawn
    with a 1.4 cm Root Rise), and Root Rise did not set how fast the hair leaves the head. A stroke no longer than the
    rise keeps its fit"""
    if rise <= 0 or len(pts) < 3 or len(fit) < 2:
        return fit
    along = [0.0]
    for k in range(1, len(pts)):
        along.append(along[k - 1] + pts[k].distanceTo(pts[k - 1]))
    j = next((k for k in range(1, len(pts)) if along[k] >= rise), None)
    if j is None or j >= len(pts) - 1:
        return fit
    at = []; i = 0                                                  # each kept point's index in pts (they come in order)
    for p, _corner in fit:
        while pts[i].x != p.x or pts[i].y != p.y or pts[i].z != p.z:
            i += 1
        at.append(i)
    lo, hi = rise * RISE_NEAR[0], rise * RISE_NEAR[1]
    if j in at or any(lo <= along[i] <= hi for i in at[1:]):
        return fit                                                  # (kept already: a second one there is a doubled anchor)
    n = next(m for m, i in enumerate(at) if i > j)
    return fit[:n] + [(pts[j].clone(), False)] + fit[n:]


def liftedAnchors(pts, normals, fit, lift, rise=0.0, gaps=None, deeper=0.0):
    """the points of `fit` (clones of `pts`, in order), `lift` off the surface along the smoothed normals; as they are with
    no lift or no hit, and in the air (strokePoint put those at the lifted height already). `rise` (Root Rise, model
    units): the lift grows from nothing at the stroke's first point to all of it that far along the stroke, so its root
    sits on the head as a hair's does.
    `gaps` (Project On Reference: how far the head lies under each point, along its normal into the hair; None off the
    head): the move along the normal starts at the head with Root Rise (the gap at the first point) and eases to `lift`
    under the reference, and never passes the head (a point over thin hair stops on the skin).
    `deeper` (Deeper at Tip, ours 1.2.38, model units): the lift changes evenly along the stroke, from `lift` at its first
    point to `lift + deeper` at its last (hair full at the crown, close at the nape)"""
    ref = gaps is not None and len(gaps) == len(pts)
    ns = filledNormals(normals) if (lift != 0 or deeper != 0 or (ref and rise > 0)) and normals else None
    if ns is None:
        return [p for p, _corner in fit]
    along = [0.0]
    for k in range(1, len(pts)):
        along.append(along[k - 1] + pts[k].distanceTo(pts[k - 1]))
    total = along[-1]
    span = max(abs(lift), abs(lift + deeper), 1e-9) * NORMAL_SPAN
    out = []; i = 0
    for p, _corner in fit:
        while pts[i].x != p.x or pts[i].y != p.y or pts[i].z != p.z:
            i += 1
        if normals[i] is None:
            out.append(p)
            continue
        here = lift + deeper * (along[i] / total) if deeper != 0 and total > 0 else lift
        amount = here * riseShare(along[i], rise)
        g = gaps[i] if ref else None
        if g is not None:
            if rise > 0:
                amount = g + (here - g) * riseShare(along[i], rise)  # (from the head under the root up to the depth)
            amount = min(amount, g)                                 # (no deeper than the head's surface)
        out.append(lifted(p, smoothNormal(pts, ns, along, i, span), amount))
    return out


# ours (Hair from Shapes 1.2.171): Lead In, a root on the surface under a stroke that stays at its traced height. Root
# Rise draws the stroke's first points down onto the surface over its length (riseShare): hair traced 25 mm off the cap
# beside a part fell from that height to the root within one or two samples, 3-4 mm from the root. The two sides of
# the part then made a slot about 8 mm wide and 25 mm deep, its two banks standing over a dark groove. Lead In keeps the
# trace up and adds the root under it: the curve leaves the root along the surface's normal, the way hair at a part
# leaves the scalp, and bends round over LEAD radius into the trace, arriving along it. Only the samples within that
# radius of the stroke's start go down, onto the bend (the radius at most). From the radius on, every sample is as
# traced: Depth, Deeper at Tip, Max Height and Smooth Depth all apply as they do without it.
LEAD_HEIGHT = 0.5                                                   # the bend's radius is this share of the trace's height at its start at most
LEAD_LENGTH = 0.25                                                  # and this share of the trace's length
LEAD_ARC = 15.0                                                     # degrees between the points added on the bend
LEAD_NEAR = 0.3                                                     # a bend point this near a sample (share of the trace's step) gives way to it
LEAD_KEEP = 0.9                                                     # a sample inside the bend goes down this share of its height at most


def leadInAnchors(pts, normals, lift, gaps, deeper=0.0, radius=0.0, step=0.0):
    """(points, info): the stroke as liftedAnchors(pts, normals, every point, lift, 0, gaps, deeper) places it, with a
    root added on the surface under its first point and a bend from that root into it (Lead In, 1.2.171). pts,
    normals, gaps and the lengths in model units, as liftedAnchors takes them.
    - The root is the first traced point taken its whole gap along its own normal: the surface's closest point to
      it, whatever Depth is (Root Rise moves it along the normal smoothed over Depth's span).
    - From the root the curve runs straight up into the bend, which starts r under the first placed point along its
      smoothed normal (the normal the placed stroke is lifted along), and bends round over `radius` into it. The
      bend is a quarter round, set off the stroke by r(1 - sin a) along each point's normal, a from 0 to 90 degrees,
      r(1 - cos a) along the stroke: it arrives along the stroke, tangent to it, at `radius` from its first point.
    - The radius is `radius` at most, LEAD_HEIGHT of the first point's height over the surface and LEAD_LENGTH of the
      stroke's length.
    - Every traced point stays, in order. The ones within the radius go down onto the bend (LEAD_KEEP of their own
      height at most); the others are exactly as placed with no Root Rise.
    - Points are added: on the way up, about `step` apart (0: the stroke's median step), and on the bend, every
      LEAD_ARC degrees unless a traced point lies within LEAD_NEAR of a step of it.
    A stroke with no gap at its first point (off the surface), or whose first point lies on the surface, comes back
    as placed, with no point added. info: {"radius", "lead" (the straight way up), "added", "lowered" (traced points
    moved onto the bend), "lowered_max", "root_from" (from the first placed point to the root), "skipped": why none,
    "bend_end": the index in points of the first traced point past the bend}"""
    fit = [(p, False) for p in pts]
    placed = liftedAnchors(pts, normals, fit, lift, 0.0, gaps, deeper)
    info = {"radius": 0.0, "lead": 0.0, "added": 0, "lowered": 0, "lowered_max": 0.0, "root_from": 0.0, "skipped": None,
            "bend_end": 0}
    ns = filledNormals(normals) if normals else None
    if radius <= 0 or ns is None or gaps is None or len(gaps) != len(pts) or len(pts) < 2:
        info["skipped"] = "nothing to rise from"
        return placed, info
    along = [0.0]
    for k in range(1, len(pts)):
        along.append(along[k - 1] + pts[k].distanceTo(pts[k - 1]))
    total = along[-1]
    span = max(abs(lift), abs(lift + deeper), 1e-9) * NORMAL_SPAN
    nrm = [smoothNormal(pts, ns, along, i, span) for i in range(len(pts))]
    height = []                                                     # how far each placed point lies over the surface
    for i, p in enumerate(pts):
        g = gaps[i]
        if g is None or normals[i] is None:
            height.append(None)
            continue
        here = lift + deeper * (along[i] / total) if deeper != 0 and total > 0 else lift
        height.append(g - min(here, g))
    h0 = height[0]
    if h0 is None:
        info["skipped"] = "the first point is off the surface"
        return placed, info
    if h0 <= 1e-9:
        info["skipped"] = "the first point lies on the surface"
        return placed, info
    s = [0.0]
    for k in range(1, len(placed)):
        s.append(s[k - 1] + placed[k].distanceTo(placed[k - 1]))
    r = min(radius, LEAD_HEIGHT * h0, LEAD_LENGTH * s[-1])
    steps = sorted(b - a for a, b in zip(s, s[1:]) if b > a)
    med = steps[len(steps) // 2] if steps else r
    step = step if step > 0 else med
    root = lifted(pts[0], ns[0], gaps[0])

    def drop(at):
        """how far the bend lies under the stroke `at` along it"""
        c = min(max(1.0 - at / r, 0.0), 1.0)
        return r * (1.0 - math.sqrt(max(0.0, 1.0 - c * c)))

    def on_stroke(at):
        """the placed stroke and its normal `at` along it"""
        k = 1
        while k < len(s) - 1 and s[k] < at:
            k += 1
        a, b = s[k - 1], s[k]
        t = (at - a) / (b - a) if b > a else 0.0
        n = nrm[k - 1].clone().lerp(nrm[k], t)
        n = n.normalize() if n.lengthSq() > 0 else nrm[k - 1].clone()
        return placed[k - 1].clone().lerp(placed[k], t), n

    out = [root]
    up = h0 - r                                                     # the straight way up, to where the bend starts
    n_up = max(1, int(math.ceil(up / step - 1e-9))) if up > 0 else 0
    start = lifted(placed[0], nrm[0], r)                            # where the bend starts
    for j in range(1, n_up):
        out.append(root.clone().lerp(start, j / n_up))
    info["lead"] = up
    bend = []                                                       # (along, point, traced)
    for i, p in enumerate(placed):
        if s[i] >= r:
            break
        d = drop(s[i])
        if height[i] is not None:
            d = min(d, LEAD_KEEP * height[i])
        bend.append((s[i], lifted(p, nrm[i], d), True))
        if d > 0:
            info["lowered"] += 1
            info["lowered_max"] = max(info["lowered_max"], d)
    near = LEAD_NEAR * med
    after = next((x for x in s if x >= r), None)                    # the first traced point past the bend
    count = max(2, int(round(90.0 / LEAD_ARC)))
    for j in range(1, count):
        a = math.radians(90.0 * j / count)
        at = r * (1.0 - math.cos(a))
        p, n = on_stroke(at)
        q = lifted(p, n, r * (1.0 - math.sin(a)))
        if (any(b[2] and b[1].distanceTo(q) < near for b in bend)
                or (after is not None and placed[s.index(after)].distanceTo(q) < near)):
            continue
        bend.append((at, q, False))
    bend.sort(key=lambda b: b[0])
    out += [b[1] for b in bend]
    info["bend_end"] = len(out) if after is not None else len(out) - 1
    out += [p for i, p in enumerate(placed) if s[i] >= r]
    info["radius"] = r
    info["added"] = len(out) - len(placed)
    info["root_from"] = h0
    return out, info


# ours (Hair from Shapes 1.2.114): a stroke rooted beside something that stands out of the head (behind an ear, where
# the hairline runs in the crease) rose to its full height within Root Rise of its root, sideways, out through the ear:
# measured from the hair cap the ear does not exist. On hair15 strokes with a 4 mm Root Rise ran inside an ear for up
# to 15 mm, up to 2.3 mm deep; Keep Out Of Head then set their strands' points on the ear's skin, a dark brush on its
# rim. A stroke whose course goes under the head's skin on its way up stays down longer: its Root Rise is lengthened,
# RISE_GROW at a time, until the course is clear, then the least such rise is searched by RISE_HALVE halvings.
RISE_GROW = 1.25
RISE_HALVE = 5
RISE_SPARE = 1.1                                                    # and the rise used is this much longer than the least that clears: off the skin, not on it
RISE_LIMIT = 0.5                                                    # a rise is lengthened to this share of the stroke's length at most
RISE_FIRST = 1 / 64                                                 # with no Root Rise the search starts at this share of the limit
COURSE_PER = 6                                                      # samples per span of the course a stroke's points make


def course(P, pts, per=COURSE_PER, corners=None):
    """the course of the curve that anchors at `pts` make, with the look new curves get (edit.newCurveLook), as a list
    of points, `per` to a span and the last anchor: the curve is sampled as any curve of the project is, without
    being added to it. `corners`: which anchors are corners (smoothness 0, as strokeCurve makes them). A curve does
    not run straight between its anchors: 6 mm apart, a curve of hair15 lay up to 1.9 mm off the polyline through
    them, so whether a stroke clears the head is asked of its course. Fewer than three points, or points that
    coincide: the points themselves"""
    from . import curves as CU, model as M
    if len(pts) < 3 or any(p.distanceTo(q) <= 1e-9 for p, q in zip(pts, pts[1:])):
        return list(pts)
    c = M.Curve(id=-1, type='curve', name='', round=edit.NEW_CURVE['round'], fair=edit.NEW_CURVE['fair'],
                anchors=[M.Anchor(id=-2 - k, pos=p.clone(), smooth=0 if corners and corners[k] else 1) for k, p in enumerate(pts)])
    return [s.p for s in CU.sampleCurve(P, c, per)]


def underSkin(pts, depth, step, start=0.0, end=math.inf):
    """the stretches of the polyline `pts` that lie under the skin: [from, to, deepest, where] each, the first two
    along the polyline, `where` its deepest point. depth(p) -> how far p lies under the skin, 0 on it and outside.
    The polyline is walked in steps of `step` at most, between `start` and `end` along it; a stretch begins and ends
    half way to the step outside it"""
    walk = walkLine(pts, step)
    return stretchesOf(walk, [depth(p) if start <= at <= end else 0.0 for p, at in walk], start)


def walkLine(pts, step):
    """the points underSkin() looks at on the polyline `pts`: [(point, how far along it)], its first point and each
    of its corners among them, no two more than `step` apart"""
    if not pts:
        return []
    out = [(pts[0], 0.0)]; s = 0.0
    for a, b in zip(pts, pts[1:]):
        size = a.distanceTo(b)
        n = max(1, int(math.ceil(size / step - 1e-9))) if step > 0 else 1
        for k in range(1, n + 1):
            out.append((b if k == n else a.clone().lerp(b, k / n), s + size * k / n))
        s += size
    return out


def stretchesOf(walk, depths, start=0.0):
    """underSkin()'s stretches of a walk (walkLine()) from how deep each of its points lies (0 not under the skin)"""
    out = []; cur = None; last = 0.0
    for (p, at), d in zip(walk, depths):
        if d > 0:
            if cur is None:
                cur = [(last + at) / 2 if last >= start else at, at, d, p]; out.append(cur)
            else:
                cur[1] = at
                if d > cur[2]:
                    cur[2] = d; cur[3] = p
        elif cur is not None:
            cur[1] = (cur[1] + at) / 2; cur = None
        last = at
    return out


def riseLimit(pts, gaps, reach, share=RISE_LIMIT):
    """how long a stroke's Root Rise may be made to keep it out of the head (clearedRise): `share` of the stroke's
    length, and no further than the stroke stays within `reach` of the surface it rises from (`gaps`: how far that
    lies under each point, None off it). A longer rise lays the stroke on that surface: right for hair on the scalp
    that has an ear in its way, and no way to treat hair that hangs free, whose closest scalp is the hairline it left
    (a tail drawn through a shoulder is for Rest On Body)"""
    total = 0.0; far = None
    for k in range(1, len(pts)):
        if far is None and (gaps[k] is None or gaps[k] > reach):
            far = total
        total += pts[k].distanceTo(pts[k - 1])
    return min(share * total, far if far is not None else total)


def clearedRise(place, through, rise, limit, lies=0.0, clear=0.0):
    """(points, rise, depth left, depth found): the stroke lifted with the Root Rise that keeps it out of the head.
    place(rise) -> the stroke's points lifted with that Root Rise; through(points) -> how deep their course goes
    under the head's skin. A stroke that goes no deeper than `lies` with `rise` lies on the skin: it comes back
    exactly as place(rise) gives it. A deeper one gets a longer rise, `limit` at most: the least that leaves it no
    deeper than `clear` (to RISE_HALVE halvings of a RISE_GROW step), and RISE_SPARE of that where that is clear
    too. When no rise up to the limit does, the stroke is left as asked, with the depth it has: a longer rise that
    still goes through the head is no better, and the stroke may not be the rise's to mend"""
    pts = place(rise)
    found = max(through(pts), 0.0)
    if found <= lies or limit <= rise:
        return pts, rise, (found if found > lies else 0.0), found
    lo = rise; hi = None; best = pts
    while lo < limit:
        r = min(max(lo * RISE_GROW, limit * RISE_FIRST), limit)
        q = place(r)
        if through(q) <= clear:
            hi = r; best = q
            break
        lo = r
    if hi is None:
        return pts, rise, found, found
    for _ in range(RISE_HALVE):
        mid = (lo + hi) / 2
        q = place(mid)
        if through(q) <= clear:
            hi = mid; best = q
        else:
            lo = mid
    spare = min(hi * RISE_SPARE, limit)
    if spare > hi:
        q = place(spare)
        if through(q) <= clear:
            hi = spare; best = q
    return best, hi, 0.0, found


def evenStroke(pts, normals, n, gaps=None):
    """(points, normals, k, gaps): the stroke redrawn with (n - 1) * k + 1 points evenly spaced along its length, so that every
    k-th of them is one of n anchors spread evenly over it (Simplify By Count, lot 1.4b); k keeps at least the stroke's
    own density, for the lift's smoothing of the normals. The points lie on the stroke's segments; a normal is the
    blend of its segment's two (one of them alone when the other is missing: off the head); a gap (Project On Reference)
    the same way, None without `gaps`"""
    k = max(1, math.ceil((len(pts) - 1) / (n - 1)))
    m = (n - 1) * k + 1
    along = [0.0]
    for i in range(1, len(pts)):
        along.append(along[i - 1] + pts[i].distanceTo(pts[i - 1]))
    tot = along[-1]
    out, ns, gs = [], [], []
    j = 0
    for q in range(m):
        d = tot * q / (m - 1)
        while j < len(pts) - 2 and along[j + 1] < d:
            j += 1
        seg = along[j + 1] - along[j]
        t = 0.0 if seg <= 0 else min(max((d - along[j]) / seg, 0.0), 1.0)
        out.append(pts[j].clone().lerp(pts[j + 1], t))
        if normals:
            a, b = normals[j], normals[j + 1]
            ns.append(None if a is None and b is None else b.clone() if a is None else a.clone() if b is None or t == 0 else a.clone().lerp(b, t).normalize())
        if gaps:
            a, b = gaps[j], gaps[j + 1]
            gs.append(None if a is None and b is None else b if a is None else a if b is None else a + (b - a) * t)
    return out, (ns if normals else None), k, (gs if gaps else None)


def strokeFit(pts, normals, simplify: float = 0, count: int = 0, gaps=None, keep_all=False, lift: float = 0, deeper: float = 0):
    """(points, normals, gaps, fit_of): the stroke as strokeCurve fits it, and fit_of(rise) -> the fit [(point,
    corner)] its curve gets with that Root Rise (riseAnchor puts an anchor where the rise ends; Keep All and By
    Count keep their anchors whatever the rise)"""
    if keep_all:
        fit = [(p, False) for p in pts]                             # one editable anchor per surface sample
        return pts, normals, gaps, lambda rise: fit
    if count >= 2:
        pts, normals, k, gaps = evenStroke(pts, normals, count, gaps)
        fit = [(pts[i * k], False) for i in range(count)]
        return pts, normals, gaps, lambda rise: fit
    base = fitPolyline(pts, False, simplifyTol(simplify))

    def fit_of(rise):
        if rise > 0 and normals and (lift != 0 or deeper != 0 or gaps is not None):
            return riseAnchor(pts, base, rise)
        return base
    return pts, normals, gaps, fit_of


def strokeCurve(P, pts, parent=None, simplify: float = 0, sharp=False, normals=None, lift: float = 0, count: int = 0,
                rise: float = 0, gaps=None, deeper: float = 0, keep_all=False, clear=None):
    """the stroke as one open curve in `parent`, the way a drawing ends (addDrawPointAt, finishDrawing), or None with
    nothing touched: the fit over the points on the surface, then the lift; a corner of the fit is smoothness 0, and every
    anchor with `sharp` (New Anchors). `count` (Simplify By Count, ours): 2 or more, that many anchors spread evenly
    along the stroke, no corner kept apart; 0, By Tolerance (`simplify`). `rise` (Root Rise, ours), `gaps` (Project On
    Reference, ours) and `deeper` (Deeper at Tip, ours): see liftedAnchors. `clear` (ours, 1.2.114): clear(points,
    normals, gaps, fit_of) -> the Root Rise to use in place of `rise` (a longer one, where `rise` takes the stroke
    through the head: clearedRise)"""
    if not pts or not isLine(pts):
        return None
    pts, normals, gaps, fit_of = strokeFit(pts, normals, simplify, count, gaps, keep_all, lift, deeper)
    if clear is not None:
        rise = clear(pts, normals, gaps, fit_of)
    fit = fit_of(rise)
    state = edit.DrawState()
    for q, (_p, corner) in zip(liftedAnchors(pts, normals, fit, lift, rise, gaps, deeper), fit):
        a = edit.addDrawPointAt(P, state, q, parent)
        if corner or sharp:
            a.smooth = 0
    return edit.finishDrawing(P, state)
