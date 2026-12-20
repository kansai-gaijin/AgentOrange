# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Agent Orange
"""Root On Cap (Hair from Shapes 1.2.163): a traced line placed with its root on the hair cap and its length off the
head's skin, in one placement.

Measured from the cap (placement cap=), Depth and Root Rise go towards the cap's closest point. Off the scalp (a lock
traced on the cheek, a sideburn, a fringe's hem) that point is on the cap's rim, so the first Root Rise of the line
flew sideways up to the rim (55-62 mm on the cheek blades of a fitted bust), and the rest of it stayed where the sculpt lay:
5-6 mm inside the head there, because the cap knows nothing of the face or of an ear. Measured from the head
(cap=None) the line lay on the skin, but its root was on the cheek, where no hair grows.

Here each part is measured from what it needs:
  - the length: Depth and Deeper at Tip from the project's head, and every point at least `off` off its skin
    (keep_out): a point under the skin, or nearer it than `off`, goes out to `off` along the skin's normal, and the
    points beside it ease out with it, so a stretch that lay inside the head comes out as a smooth bump, not a step.
    No traced point is dropped or added; points that stand clear stay where they are, except within the easing.
  - the root: on the cap. A line whose first point lies over the cap (its closest cap point is under it, within
    BRIDGE_SIDE of the cap's normal there, or no further than BRIDGE_NEAR) is drawn down onto it over its Root Rise,
    the start of the line moving towards the cap as Root Rise moves it, the rest staying. A line whose first point
    lies past the cap (beside it: on the face, below the hairline) keeps every point and gets a bridge: a path from
    its root on the cap to its first point, `off` off the skin and drawn taut over the head (ops_curves._way, the
    way hair from a tie goes round the head to its lock), turning in its last JOIN to arrive the way the line runs.
The head is the project's (its copy, the surface Check Through Head judges); the cap is any mesh hair grows from.
All lengths here are in the project's model units, points are mathutils Vectors in model space."""
import math

from mathutils import Vector

from ..core import freehand
from ..core.vec3 import V3
from . import coords, ops_curves, pick
from .ops_draw import RISE_ROOT

OFF_SKIN = 0.001                                                    # world metres: the length's least distance off the skin (shape_tools' default)
BRIDGE_STEP = 0.002                                                 # world metres: a bridge's points at most this far apart
BRIDGE_NEAR = 0.002                                                 # world metres: a first point this near the cap is drawn onto it, never bridged
BRIDGE_SIDE = 45.0                                                  # degrees: a first point further off the cap's normal at its closest point lies past the cap: bridged
JOIN = 0.012                                                        # world metres: a bridge turns into the line's own direction over this much of its end at most,
JOIN_SHARE = 0.4                                                    # and this share of its length at most
TANGENT_RUN = 0.004                                                 # world metres: the way a line runs at its first point is read over this much of it
EASE_SPAN = 4.0                                                     # a point pushed out takes its neighbours along over this many `off` either side (at least twice its push)
LEVELS = 4                                                          # near the root the least distance off the skin rises from off / LEVELS to off
SEGMENT_AT = (0.5, 0.25, 0.75)                                      # a step between two points is looked at here,
SETTLE_ROUNDS = 6                                                   # the exact pass is repeated this many times at most
SEGMENT_ROUNDS = 8                                                  # this many times at most
WALL_ROUNDS = 6                                                     # walls between neighbours are mended this many rounds at most
WALL_CLEAR = 0.5                                                    # a wall keeps this share of `off` off the skin
CUT_LIES = 0.25                                                     # a step no deeper under the skin than this many `off` lies on it
CUT_STEP = 0.25                                                     # a step is looked at this many `off` apart for where it goes under the skin
EXIT_NEAR = 3                                                       # a point under the skin may come out the way the points this near it do
EXIT_REACH = 16.0                                                   # `off`: a point under the skin is looked through this far for ways out
ROOT_EASE = 4.0                                                     # over Root Rise, at least this many `off`: a root on the cap does not step up to `off`
WAYS = ("AUTO", "ALWAYS", "NEVER")


def _smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def _along(pts):
    at = [0.0]
    for a, b in zip(pts, pts[1:]):
        at.append(at[-1] + (b - a).length)
    return at


def _v3(p):
    return V3(p.x, p.y, p.z)


class Skin:
    """the project's head as the length of a line stays off it: clear(x, level) -> (x moved to `level` off the skin
    and the skin's normal there) where x lies under the skin or nearer it than `level`, else (x, None). Under the skin
    as Check Through Head and Root Rise's clearing take it (pick.head_depth()). Model space."""

    def __init__(self, P, off):
        self.bvh = pick.head_bvh(P)
        self.depth = pick.head_depth(P)
        if self.bvh is None or self.depth is None:
            raise ValueError("Set the project's head before rooting on the cap")
        self.off = off

    def room(self, c, way, reach):
        """how far the open space reaches from the skin point c out along `way` before it meets skin again (the far
        wall of a crease, between an ear and the head), up to `reach`: math.inf when nothing is met"""
        start = c + way * (1e-2 * self.off)
        hit, hn, _i, far = self.bvh.ray_cast(start, way, reach)
        if hit is None or hn.dot(way) >= 0.0:                       # (nothing, or a face's back: not a wall in front)
            return math.inf
        return far + 1e-2 * self.off

    def clear(self, x, level=None):
        """(x moved to `level` off the skin, the skin's normal) where x lies under the skin or nearer it than
        `level`, else (x, None). In a crease narrower than twice `level` (1.2.169) there is no room for `level` off
        both its sides: a point pushed off one wall by `level` lands in or by the other, and the next pass pushes it
        back. There it goes half way across the crease, and a point that already lies half way stays."""
        level = self.off if level is None else level
        c, n, _i, far = self.bvh.find_nearest(x)
        if c is None:
            return x, None
        n = n.normalized()
        under = self.depth(x) > 0.0
        if under:                                                   # under the skin: out along the skin's normal
            way = n
        else:
            if far >= level:
                return x, None
            way = x - c
            if way.length <= 1e-12 or way.dot(n) < 0.0:             # (on the skin, or beside an open edge's back)
                way = n
            way = way.normalized()
        room = self.room(c, way, 2.0 * level)
        to = level if room >= 2.0 * level else 0.5 * room
        if not under and far >= to * (1.0 - 1e-6):
            return x, None
        return c + way * to, n

    def exits(self, x, way, level, most=6):
        """for x under the skin: where it comes out going along `way` (up to EXIT_REACH `off`), each place it comes
        out onto open space and on past what lies beyond (the far wall of a crease, an ear), cleared to `level`
        (clear()); at most `most`, nearest first"""
        out = []
        if way is None or way.length <= 1e-12:
            return out
        way = way.normalized()
        start, left = x, EXIT_REACH * self.off
        for _ in range(8 * most):
            hit, hn, _i, far = self.bvh.ray_cast(start, way, left)
            if hit is None:
                break
            if hn.dot(way) > 0.0:                                   # (out through a face's back)
                p = hit + way * (1e-3 * self.off)
                if self.depth(p) <= 0.0:
                    q, _n = self.clear(p, level)
                    if self.depth(q) <= 0.0:
                        out.append(q)
                        if len(out) >= most:
                            break
            step = far + 1e-2 * self.off                            # (past the face: float precision)
            start, left = start + way * step, left - step
            if left <= 0.0:
                break
        return out

    def cut(self, a, b):
        """how deep the straight step from a to b goes under the skin past CUT_LIES `off`, on average, looked at
        every CUT_STEP `off` along it (0.0: it stays out, or lies on the skin as Check Through Head lets hair lie)"""
        n = max(3, math.ceil((b - a).length / (CUT_STEP * self.off)))
        lies = CUT_LIES * self.off
        return sum(max(0.0, self.depth(a.lerp(b, k / (n + 1))) - lies) for k in range(1, n + 1)) / n

    def entry(self, came, x, level):
        """for x under the skin, reached from `came` outside it: the point `level` (or less, down to a sixteenth of
        it) in front of where the step from `came` to x goes in through the skin, outside every face; None when the
        step goes in through no face's front. A narrow crease (between an ear and the head) has no room for `level`
        off both its sides: a point pushed off one of them lands in the other, so it comes out where it went in"""
        d = x - came
        size = d.length
        if size <= 1e-12:
            return None
        c, n, _i, far = self.bvh.ray_cast(came, d / size, size)
        if c is None or n.dot(d) >= 0.0:
            return None
        n = n.normalized()
        for share in (1.0, 0.5, 0.25, 0.125, 0.0625):
            q = c + n * (level * share)
            if self.depth(q) <= 0.0:
                return q
        return None

    def lift(self, x, came=None):
        """ops_curves._way()'s lift at `off`: (point, normal or None)"""
        return self.clear(x)


def _outward(skin, x):
    """the way from the skin's closest point to x out to x (its normal there when x is on it), None without one"""
    c, n, _i, _far = skin.bvh.find_nearest(x)
    if c is None:
        return None
    d = x - c
    return d.normalized() if d.length > 1e-12 and d.dot(n) >= 0.0 else n.normalized()


def ways_out(skin, pts, level, first=1):
    """where each point of `pts` from `first` on goes to stand clear of the skin, chosen together along the line
    (1.2.169). Alone each point goes to its own closest place `level` off the skin (Skin.clear()). Where the line
    lies under the skin by an ear, or a crease that closes, neighbours can lie nearest to different walls: each
    pushed off its own, they land apart, one above the ear and one below it, and the step between them goes through
    it. A point under the skin can also come out the way its neighbours come out (out of their skin, and on past
    the far wall of a crease or over an ear: Skin.exits()); of every way, the line takes those whose steps stay
    out of the skin, then the fewest changed from each point's own, then the steps nearest the traced ones.
    Returns the points (None: as they are)."""
    n = len(pts)
    own = [None] * n
    for i in range(first, n):
        q, nn = skin.clear(pts[i], level(i))
        own[i] = q if nn is not None else None
    under = [i for i in range(first, n) if skin.depth(pts[i]) > 0.0]
    if not under:
        return own
    outs = [_outward(skin, p) for p in pts]
    opts = [[own[i] if own[i] is not None else pts[i].copy()] if i >= first else [pts[i]] for i in range(n)]
    gap = 0.1 * skin.off
    for i in under:
        ways = []
        for j in range(max(first, i - EXIT_NEAR), min(n, i + EXIT_NEAR + 1)):
            w = outs[j]
            if w is not None and all(w.dot(v) < 0.98 for v in ways):
                ways.append(w)
        for w in ways:
            for q in skin.exits(pts[i], w, level(i)):
                if all((q - o).length > gap for o in opts[i]):
                    opts[i].append(q)
    if all(len(o) == 1 for o in opts):
        return own
    # (cut, changed, bent): the least, from the start of the line on
    start = max(first - 1, 0)
    cost = [(0.0, int(k > 0), 0.0) for k in range(len(opts[start]))]
    back = [[None] * len(o) for o in opts]
    for i in range(start + 1, n):
        step = pts[i] - pts[i - 1]
        row = []
        for k, b in enumerate(opts[i]):
            got = None
            for m, a in enumerate(opts[i - 1]):
                c = cost[m]
                c = (c[0] + skin.cut(a, b), c[1] + (k > 0), c[2] + ((b - a) - step).length)
                if got is None or c < got[0]:
                    got = (c, m)
            row.append(got[0])
            back[i][k] = got[1]
        cost = row
    k = min(range(len(cost)), key=lambda m: cost[m])
    out = list(own)
    for i in range(n - 1, start, -1):
        if i >= first:
            out[i] = opts[i][k] if k > 0 or own[i] is not None else None
        k = back[i][k]
    if start >= first:
        out[start] = opts[start][k] if k > 0 or own[start] is not None else None
    return out


def settle(skin, out, level, first=1):
    """each point of `out` from `first` on moved to level(i) off the skin where it is under it or nearer (in place),
    again until it holds (in a crease a point pushed off one side comes nearer the other); a point still under the
    skin then comes out where the step to it from a clear neighbour went in (Skin.entry)"""
    for _ in range(SETTLE_ROUNDS):
        changed = False
        for i, q in enumerate(ways_out(skin, out, level, first)):
            if q is not None and i >= first and (q - out[i]).length > 1e-12:
                out[i] = q
                changed = True
        if not changed:
            break
    for _ in range(len(out)):                                       # (outwards from each clear point, until it holds)
        changed = False
        for i in list(range(first, len(out))) + list(range(len(out) - 1, first - 1, -1)):
            if skin.depth(out[i]) <= 0.0:
                continue
            for j in (i - 1, i + 1):
                if 0 <= j < len(out) and skin.depth(out[j]) <= 0.0:
                    q = skin.entry(out[j], out[i], level(i))
                    if q is not None:
                        out[i] = q
                        changed = True
                        break
        if not changed:
            break


def keep_out(skin, pts, ease=0.0, first=1, P=None):
    """the points of `pts` from `first` on at least `off` off the skin (`ease` > 0: rising from off / LEVELS at the
    root to `off` over that length), each pushed point taking the points beside it out with it, eased (EASE_SPAN).
    Points never move inwards; the count stays. P (the project): the curve's course is kept clear too, not only
    its points. Returns (points, the furthest push)."""
    off = skin.off
    pts = [p.copy() for p in pts]
    at = _along(pts)

    def level(i):
        if ease <= 0.0:
            return off
        k = math.ceil(LEVELS * _smooth(at[i] / ease) - 1e-9)
        return off * max(1, k) / LEVELS

    moved = [Vector() for _ in pts]
    goes = ways_out(skin, pts, level, first)
    for i in range(first, len(pts)):
        q = goes[i]
        if q is None:
            continue
        push = q - pts[i]
        size = push.length
        if size <= 1e-12:
            continue
        span = max(EASE_SPAN * off, 2.0 * size)
        for j in range(first, len(pts)):
            t = abs(at[j] - at[i]) / span
            if t >= 1.0:
                continue
            v = push * (1.0 - _smooth(t))
            if v.length > moved[j].length:
                moved[j] = v
    out = [p + m for p, m in zip(pts, moved)]

    settle(skin, out, level, first)
    # Points that each stand clear can still have the curve through them cut a corner of the head (an ear's edge:
    # the points pushed out of two of its faces), or sag into a crease between them. Where the curve's course (as
    # the curve will be sampled, with P; else the straight steps) comes nearer the skin than half the distance at
    # its two points, both go out as far as it has to there.
    # Each round is kept only when it leaves the course less deep under the skin (then less short of its distance)
    # than the best so far (1.2.169): in a crease that has no room for the distance, a round could carry a point
    # across to the far wall and leave a step of centimetres through the ear, and the last round was kept whatever
    # it did.
    per = freehand.COURSE_PER
    best = None
    for r in range(SEGMENT_ROUNDS + 1):
        way = None
        if P is not None and len(out) >= 3:
            way = freehand.course(P, [_v3(p) for p in out], per)
            if len(way) != (len(out) - 1) * per + 1:
                way = None
        if way is not None:
            samples = [(min(j // per, len(out) - 2), Vector((q.x, q.y, q.z))) for j, q in enumerate(way)
                       if j % per or j == len(way) - 1]
        else:
            samples = [(i - 1, out[i - 1].lerp(out[i], t)) for i in range(1, len(out)) for t in SEGMENT_AT]
        push = [Vector() for _ in out]
        deepest = short = 0.0
        for i, x in samples:
            least = 0.5 * min(level(i) if i >= first else 0.0, level(i + 1))
            q, n = skin.clear(x, least)
            if n is None:
                continue
            v = q - x
            if i >= first:
                deepest = max(deepest, skin.depth(x))
                short += v.length
            for j in (i, i + 1):
                if j >= first and v.length > push[j].length:
                    push[j] = v
        score = (round(deepest, 9), short)
        if best is None or score < best[0]:
            best = (score, [p.copy() for p in out])
        elif score[0] > best[0][0]:                                 # (deeper than before: no further rounds)
            break
        if r == SEGMENT_ROUNDS or not any(v.length > 1e-12 for v in push):
            break
        out = [p + v for p, v in zip(out, push)]
        settle(skin, out, level, first)
    out = best[1]
    far = max(((a - b).length for a, b in zip(out, pts)), default=0.0)
    return out, far


def _course_depth(P, skin, pts, start):
    """how deep the course of the curve with anchors at `pts` goes under the skin past `start` along it"""
    way = freehand.course(P, [_v3(p) for p in pts])
    return max((s[2] for s in freehand.underSkin(way, skin.depth, 0.5 * skin.off, start)), default=0.0)


class Cap:
    """the hair cap in model space: nearest(p) -> (its closest point, its normal there turned out of the head)"""

    def __init__(self, root, cap, skin):
        self.tree = pick.cap_tree(root, cap)[0]
        self.skin = skin

    def nearest(self, p):
        co, n, _i, _d = self.tree.find_nearest(Vector(coords.to_blender(p)))
        if co is None:
            return None, None
        q = Vector(coords.from_blender(*co))
        m = Vector(coords.from_blender(*n)).normalized()
        c, hn, _i, _d = self.skin.bvh.find_nearest(q)
        if c is not None and m.dot(hn) < 0.0:                       # (a scalp made for another head may face in)
            m.negate()
        return q, m


def first_way(pts, at, run):
    """the unit direction a line runs at its first point, read over `run` of it (all of it when shorter)"""
    k = next((i for i in range(1, len(pts)) if at[i] >= run), len(pts) - 1)
    d = pts[k] - pts[0]
    return d.normalized() if d.length > 1e-12 else None


def bridge(skin, R, B, t0, step, join):
    """the points after R on the way to B, B the last: `off` off the skin, drawn taut over the head
    (ops_curves._way), turning in its last `join` (JOIN_SHARE of its length at most) to arrive along t0, the way the
    line runs from B. None when no way round is found: the caller goes straight, each point kept off the skin"""
    d = B - R
    if d.length <= 1e-12:
        return [B], False
    way = ops_curves._way(R, B, d.normalized(), 0.0, step, lift=skin.lift)
    straight = way is None
    if straight:
        n = max(1, math.ceil(d.length / step))
        way = [R.lerp(B, k / n) for k in range(1, n + 1)]
    path = [R] + way
    if t0 is not None and len(path) > 2:
        _c, nb, _i, _d = skin.bvh.find_nearest(B)
        t = t0 - nb.normalized() * t0.dot(nb.normalized()) if nb is not None else t0.copy()
        back = -t.normalized() if t.length > 1e-9 else None
        if back is not None:
            # how far the way into the line may turn: fully when the line runs on away from its root, not at all
            # when it runs back towards it (it would hook)
            strength = _smooth(back.dot((R - B).normalized()) / 0.5)
            at = _along(path)
            total = at[-1]
            span = min(join, JOIN_SHARE * total)
            if span > 1e-9 and strength > 0.0:
                for k in range(1, len(path) - 1):
                    a = total - at[k]
                    if a >= span:
                        continue
                    w = strength * _smooth(1.0 - a / span)
                    path[k] = path[k].lerp(B + back * a, w)
    return even(path, step)[1:], straight


def even(path, step):
    """`path` again with its ends, its points evenly apart along it and no further apart than `step`"""
    at = _along(path)
    n = max(1, math.ceil(at[-1] / step - 1e-6))
    out, k = [path[0]], 0
    for i in range(1, n):
        s = at[-1] * i / n
        while at[k + 1] < s:
            k += 1
        out.append(path[k].lerp(path[k + 1], (s - at[k]) / max(at[k + 1] - at[k], 1e-18)))
    return out + [path[-1]]


class Line:
    """one root-first line of model-space points `body` (already at its Depth from the head) read for Root On Cap:
    kept off the skin (keep_out), its first point B, the cap's closest point R to it (or to where it points back to,
    with `lean`), and whether it is drawn down onto the cap ("rise") or bridged up to it ("bridge")"""

    def __init__(self, root, body, cap, skin, bridge_way="AUTO", lean=0.0, P=None):
        unit = self.unit = root.matrix_world.to_scale().x
        self.body, self.pushed = keep_out(skin, body, first=0, P=P)
        self.at = _along(self.body)
        B = self.B = self.body[0]
        R, n = cap.nearest(B)
        if R is None:
            raise ValueError("The hair cap has no surface")
        self.t0 = first_way(self.body, self.at, TANGENT_RUN / unit)
        if lean > 0.0 and self.t0 is not None:
            R2, n2 = cap.nearest(B - self.t0 * (lean * (B - R).length))
            if R2 is not None:
                R, n = R2, n2
        d = B - R
        self.side = math.degrees(d.angle(n)) if d.length > 1e-12 else 0.0
        over = d.length <= BRIDGE_NEAR / unit or self.side <= BRIDGE_SIDE
        self.way = "bridge" if (bridge_way == "ALWAYS" or (bridge_way == "AUTO" and not over)) else "rise"
        self.R = self.nearest = R

    def place(self, P, skin, rise):
        """(points, report): every point of the body, in order, after the root and a bridge's points"""
        unit, off, body, at, B, R = self.unit, skin.off, self.body, self.at, self.B, self.R
        d = B - R
        info = {"root": self.way, "root_from": d.length * unit, "side": round(self.side, 1), "bridge": 0.0,
                "straight": False, "root_row": (R - self.nearest).length * unit}
        if self.way == "rise":
            span = rise if rise > 0.0 else max(2.0 * d.length, BRIDGE_STEP / unit)
            line = [p + (R - B) * (1.0 - freehand.riseShare(s, span)) for p, s in zip(body, at)]
            line[0] = R.copy()
            ease = max(span, ROOT_EASE * off)
            info["rise"] = span * unit
        else:
            made, straight = bridge(skin, R, B, self.t0, BRIDGE_STEP / unit, JOIN / unit)
            line = [R.copy()] + made[:-1] + body
            info["bridge"] = sum((b - a).length for a, b in zip([R] + made[:-1], made)) * unit
            info["bridge_points"] = len(made) - 1
            info["straight"] = straight
            ease = max(rise, ROOT_EASE * off)
            info["rise"] = rise * unit
        line, push2 = keep_out(skin, line, ease, P=P)
        info["pushed"] = max(self.pushed, push2) * unit
        info["left"] = _course_depth(P, skin, line, RISE_ROOT / unit) * unit
        return line, info


def place(root, P, body, cap, skin, rise, bridge_way="AUTO", lean=0.0):
    """one line placed by itself: Line(...).place(...)"""
    return Line(root, body, cap, skin, bridge_way, lean, P).place(P, skin, rise)


RIM_ON = 0.0001                                                     # world metres: a root this near the cap's open edge is on its rim


class Rim:
    """the open edges of the cap in model space, chained into runs (a loop round a scalp's hairline, or open runs):
    find(p) -> (run, how far along it, how far p is from it), at(run, s) -> the point that far along it"""

    def __init__(self, root, cap):
        import bpy
        import numpy as np
        to_model = root.matrix_world.inverted() @ pick.reference_matrix(cap)
        try:
            me = cap.evaluated_get(bpy.context.view_layer.depsgraph).data or cap.data
        except (AttributeError, RuntimeError):
            me = cap.data
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        tris = np.empty(len(me.loop_triangles) * 3, np.int64)
        me.loop_triangles.foreach_get("vertices", tris)
        a, b = pick._open_edges(tris.reshape(-1, 3), len(me.vertices))
        M = np.asarray(to_model)
        pts = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
        nxt = {}
        for i, j in zip(a.tolist(), b.tolist()):
            nxt.setdefault(i, []).append(j)
            nxt.setdefault(j, []).append(i)
        self.runs, self.closed, self.lengths = [], [], []
        seen = set()
        for v0 in sorted(nxt, key=lambda v: len(nxt[v])):           # (open runs from their ends first)
            if v0 in seen:
                continue
            run, prev, cur = [v0], None, v0
            seen.add(v0)
            while True:
                step = [w for w in nxt[cur] if w != prev and w not in seen]
                if not step:
                    break
                prev, cur = cur, step[0]
                seen.add(cur)
                run.append(cur)
            closed = len(run) > 2 and v0 in nxt[cur]
            p = [Vector(coords.from_blender(*pts[i])) for i in run]
            if closed:
                p.append(p[0].copy())
            if len(p) >= 2:
                self.runs.append(p)
                self.closed.append(closed)
                self.lengths.append(_along(p))

    def find(self, p):
        best = (None, 0.0, math.inf)
        for k, run in enumerate(self.runs):
            at = self.lengths[k]
            for i in range(len(run) - 1):
                a, e = run[i], run[i + 1] - run[i]
                size = e.length_squared
                t = 0.0 if size <= 1e-24 else min(max((p - a).dot(e) / size, 0.0), 1.0)
                far = (a + e * t - p).length
                if far < best[2]:
                    best = (k, at[i] + t * (at[i + 1] - at[i]), far)
        return best

    def at(self, k, s):
        run, at = self.runs[k], self.lengths[k]
        if self.closed[k]:
            s %= at[-1]
        s = min(max(s, 0.0), at[-1])
        i = 0
        while i < len(at) - 2 and at[i + 1] < s:
            i += 1
        return run[i].lerp(run[i + 1], (s - at[i]) / max(at[i + 1] - at[i], 1e-18))


def _apart(xs, gap):
    """xs (in order) set at least `gap` apart with the least moves (sum of squares), in the same order: the
    increasing fit (pool adjacent violators) of xs[i] - i gap, plus i gap"""
    ys = [x - i * gap for i, x in enumerate(xs)]
    blocks = []                                                     # [sum, count]
    for y in ys:
        blocks.append([y, 1])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            s, c = blocks.pop()
            blocks[-1][0] += s
            blocks[-1][1] += c
    out = []
    for s, c in blocks:
        out += [s / c] * c
    return [y + i * gap for i, y in enumerate(out)]


def root_row(rim, lines, rows, gap):
    """the bridged lines' roots set out along the cap's rim as one row (1.2.163): each sheet's in the order its lines
    lie across (`rows`: the lines' indices, sheet by sheet), and all of them at least `gap` apart along the rim.
    A bridged root is the cap's closest point to the line's first point; past the rim that is on the rim, and the
    lines of a lock that begins below a corner of it, or of two sheets of one lock side by side, all land about one
    spot: their bridges then ran up together, the roots of a sheet doubled back, and Convert sewed sheets that shared
    a bridge into one, losing root columns. Roots that stand in order and apart stay; the others move along the rim
    as little as will do. Sets each moved line's R; returns how many moved"""
    if rim is None or not rim.runs:
        return 0
    unit = lines[0].unit if lines else 1.0
    on = {}
    for sheet, row in enumerate(rows):
        for order, i in enumerate(row):
            L = lines[i]
            if L.way != "bridge":
                continue
            k, s, far = rim.find(L.R)
            if far <= RIM_ON / unit:
                on.setdefault(k, []).append([i, s, sheet, order])
    moved = 0
    for k, items in on.items():
        total = rim.lengths[k][-1]
        if rim.closed[k]:                                           # (unwrapped round the items' middle)
            mid = sorted(it[1] for it in items)[len(items) // 2]
            for it in items:
                it[1] = mid + (it[1] - mid + total / 2) % total - total / 2
        by_sheet = {}
        for it in items:
            by_sheet.setdefault(it[2], []).append(it)
        for sheet_items in by_sheet.values():                       # each sheet in its own order, either way along
            sheet_items.sort(key=lambda it: it[3])
            s_sorted = sorted(it[1] for it in sheet_items)
            up = sum(abs(a - it[1]) for a, it in zip(s_sorted, sheet_items))
            down = sum(abs(a - it[1]) for a, it in zip(reversed(s_sorted), sheet_items))
            for a, it in zip(s_sorted if up <= down else list(reversed(s_sorted)), sheet_items):
                it[1] = a
        items.sort(key=lambda it: (it[1], it[2], it[3]))
        spread = _apart([it[1] for it in items], gap) if gap > 0 else [it[1] for it in items]
        if not rim.closed[k]:                                       # (an open run: kept on it)
            spread = [min(max(x, 0.0), total) for x in spread]
        for it, x in zip(items, spread):
            L = lines[it[0]]
            R = rim.at(k, x)
            if (R - L.R).length > 1e-9:
                L.R = R
                moved += 1
    return moved


def _at_share(w, at, f):
    s = f * at[-1]
    k = 0
    while k < len(at) - 2 and at[k + 1] < s:
        k += 1
    return w[k].lerp(w[k + 1], (s - at[k]) / max(at[k + 1] - at[k], 1e-18))


def _cuts(skin, line, start, at, P=None):
    """how deep `line` goes under the skin past `start` along it (`at`): (its course's deepest, with P, as the
    curve will be sampled; its straight steps', all told (Skin.cut()))"""
    deep = _course_depth(P, skin, line, start) if P is not None and len(line) >= 2 else 0.0
    return round(deep, 9), sum(skin.cut(a, b) for a, b, s in zip(line, line[1:], at[1:]) if s >= start)


def mend_walls(skin, placed, pairs, lines=2, start=0.0, P=None):
    """the walls between neighbouring placed lines (model space; `pairs` of indices) kept WALL_CLEAR x `off` off the
    skin: a wall runs straight from one line to the other, and two lines that each stand clear either side of a
    crease (the ear's, the nose's) or round a ridge have it through the skin between them. Where it goes under (on
    `lines` lines across it, each at one share of the way, point for point at the same share of each line's length,
    as a wall's rows join its curves), both lines go out by as much as it has to there, the points beside easing out
    with them (EASE_SPAN). Nothing within `start` of the roots moves, points never move inwards and none is added.
    A line that would go deeper under the skin for it stays as it was (P: its course as the curve is sampled).
    Returns (lines, how many walls were mended)"""
    placed = [[p.copy() for p in l] for l in placed]
    off = skin.off
    least = WALL_CLEAR * off
    mended = set()
    for _ in range(WALL_ROUNDS):
        moved = False
        for a, b in pairs:
            A, Bl = placed[a], placed[b]
            ata, atb = _along(A), _along(Bl)
            if ata[-1] <= 0 or atb[-1] <= 0:
                continue
            n = max(2, int(max(ata[-1], atb[-1]) / (0.5 * off)) + 1)
            need = []
            for i in range(n):
                t = i / (n - 1)
                if t * ata[-1] < start or t * atb[-1] < start:
                    continue
                pa, pb = _at_share(A, ata, t), _at_share(Bl, atb, t)
                deep = 0.0
                for j in range(1, lines + 1):
                    m = pa.lerp(pb, j / (lines + 1))
                    under = skin.depth(m)
                    deep = max(deep, under + least if under > 0.0 else least - skin.bvh.find_nearest(m)[3])
                if deep > 1e-9:
                    # out the way the skin under the two lines faces (the nearest face to the wall's middle can be
                    # either side of a crease)
                    way = skin.bvh.find_nearest(pa)[1].normalized() + skin.bvh.find_nearest(pb)[1].normalized()
                    if way.length > 1e-9:
                        need.append((t, way.normalized() * deep))
            if not need:
                continue
            for line, at in ((A, ata), (Bl, atb)):
                was = [p.copy() for p in line]
                push = [Vector() for _ in line]
                for t, v in need:
                    span = max(EASE_SPAN * off, 2.0 * v.length)
                    s0 = t * at[-1]
                    for k in range(1, len(line)):
                        if at[k] < start:
                            continue
                        d = abs(at[k] - s0) / span
                        if d >= 1.0:
                            continue
                        w = v * (1.0 - _smooth(d))
                        if w.length > push[k].length:
                            push[k] = w
                for k in range(len(line)):
                    line[k] = line[k] + push[k]
                settle(skin, line, lambda k, at=at: off if at[k] >= start else 0.0, 1)
                # A line never goes through the skin for a wall's sake (1.2.169): two neighbours either side of an
                # ear, one over it and one under, have their wall through it, and pushing them out of it carried
                # points off over the ear and left steps of a centimetre through it.
                now, then = _cuts(skin, line, start, at, P), _cuts(skin, was, start, at, P)
                if now[0] > then[0] or now[1] > then[1] + 1e-9:
                    line[:] = was
                else:
                    moved = True
                    mended.add((a, b))
        if not moved:
            break
    return placed, len(mended)


def walls_depth(P, skin, a, b, start, lines=2):
    """how deep the wall between two placed lines (model space) goes under the skin past `start` from the root:
    `lines` lines blended between their courses at even shares of each one's length, as a wall's rows join its
    curves (ops_draw._wall_depth)"""
    wa = freehand.course(P, [_v3(p) for p in a])
    wb = freehand.course(P, [_v3(p) for p in b])
    if len(wa) < 2 or len(wb) < 2:
        return 0.0
    wa = [Vector((q.x, q.y, q.z)) for q in wa]
    wb = [Vector((q.x, q.y, q.z)) for q in wb]
    ata, atb = _along(wa), _along(wb)
    if ata[-1] <= 0 or atb[-1] <= 0:
        return 0.0
    step = 0.5 * skin.off
    n = max(2, int(max(ata[-1], atb[-1]) / step) + 1)

    def at_share(w, at, f):
        s = f * at[-1]
        k = 0
        while k < len(at) - 2 and at[k + 1] < s:
            k += 1
        return w[k].lerp(w[k + 1], (s - at[k]) / max(at[k + 1] - at[k], 1e-18))
    pa = [at_share(wa, ata, i / (n - 1)) for i in range(n)]
    pb = [at_share(wb, atb, i / (n - 1)) for i in range(n)]
    deep = 0.0
    for j in range(1, lines + 1):
        t = j / (lines + 1)
        mid = [_v3(p.lerp(q, t)) for p, q in zip(pa, pb)]
        deep = max(deep, max((s[2] for s in freehand.underSkin(mid, skin.depth, step, start)), default=0.0))
    return deep
