# SPDX-License-Identifier: GPL-3.0-or-later
"""Curves to Shapes (1.2.39): ordinary Blender curve objects become Hair Shapes curves. Each selected curve object
becomes a group named after it; each spline becomes one curve, root first (the higher end, or the end on the head where the other hangs free); with walls, the
curves are put in order across the lock and walls join neighbours. The way in from a hair reference mesh: pick edge
loops along its locks, separate them, Object > Convert > Curve, then this. A loop broken at a triangle, a pole or a
hole comes as several splines: Join Gaps puts pieces that meet and run on the same way back together.

Anchors are the spline's own points (Bezier: its control points); Anchors > 0 resamples each curve to that many,
evenly along it. The order across is the Fiedler vector of how near the curves lie to each other, so a row of
curves that bends around the head (a fringe, a back) keeps its order where a straight axis would fold it."""
import math

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from mathutils import Vector

from ..core import curves as CU, edit, groups as G, walls as W
from ..core.selection import Selection
from ..core.vec3 import V3
from . import coords, select, session

NO_CURVES = 'Select one or more curve objects (Object > Convert > Curve turns mesh edges into one)'
NO_PROJECT = ('No Hair Shapes project to add to: make one (New Project), or with several in the scene, '
              'select its root with the curves')


def curve_objects(context):
    return [o for o in context.selected_objects if o.type == 'CURVE' and o.data.splines]


def _surface(ob, p):
    """the point of mesh object ob's surface nearest world point p, and its normal there (world)"""
    ok, q, n, _i = ob.closest_point_on_mesh(ob.matrix_world.inverted() @ p)
    if not ok:
        return None, None
    return ob.matrix_world @ q, (ob.matrix_world.inverted().transposed().to_3x3() @ n).normalized()


def _hit(ob, origin, d):
    """where the line through world point origin along d meets ob's surface nearest to origin (either way), or None"""
    inv = ob.matrix_world.inverted()
    o, dl = inv @ origin, (inv.to_3x3() @ d).normalized()
    best = None
    for s in (dl, -dl):
        ok, q, _n, _i = ob.ray_cast(o, s)
        if ok and (best is None or (q - o).length < (best - o).length):
            best = q
    return None if best is None else ob.matrix_world @ best


FIT_JUMP = 0.02                                                     # a line hit this far from the nearest point is the far side


FIT_RADIUS = 0.02                                                   # how far round a point the head's moves blend
FIT_SAMPLES = 6000                                                  # head vertices that carry them, at most
FIT_FLOOR = 0.0003                                                  # the least a fitted point stands over the skin


def _height(ob, p):
    """how far world point p stands over mesh object ob's skin: the distance to its nearest point, negative inside
    (on a low-poly bust the nearest point is often an edge, where the face's normal alone would make p sit lower)"""
    c, n = _surface(ob, p)
    if c is None:
        return None, None, None
    d = p - c
    return (d.length if d.dot(n) >= 0 else -d.length), c, n


class HeadFit:
    """head src moved onto head dst as one smooth move: each of src's vertices (its own smoothed normal) goes to
    where that normal meets dst (or dst's nearest point, where it meets the far side), and a point anywhere takes
    the blend of the moves of the vertices near it (Gaussian, FIT_RADIUS). A hair mesh modelled on another head (a
    generated bust, a base mesh) keeps how far each of its points stands off the scalp, so its roots neither float
    over a smaller head nor sink into a larger one; and neighbouring curves move alike, so they stay in order.
    Moving each point on its own along the normal under it (1.2.43) multiplied the facets of a low-poly bust by how
    far the hair hangs off it: the hime back hair, 1-4 cm off the nape, came out as columns crossing each other and
    grew bald strips (2026-12-11). The blend alone let points sink up to 7 mm into the scalp where the heads' moves
    differ within FIT_RADIUS (the nape, behind the ears) and the hair grown there hid inside it; so each point then
    goes back along dst's normal to the height it had over src (at least FIT_FLOOR). Neighbours have like heights, so
    this small step keeps their order."""

    def __init__(self, src, dst):
        self.src, self.dst = src, dst
        me = src.data
        mw = src.matrix_world
        nm = mw.inverted().transposed().to_3x3()
        idx = range(len(me.vertices))
        if len(me.vertices) > FIT_SAMPLES:
            idx = np.random.default_rng(0).choice(len(me.vertices), FIT_SAMPLES, replace=False)
        V, D = [], []
        for i in idx:
            v = me.vertices[int(i)]
            q, n = mw @ v.co, (nm @ v.normal).normalized()
            c, _nc = _surface(dst, q)
            t = _hit(dst, q, n)
            if t is None or c is None or (t - c).length > FIT_JUMP:  # the line met the head's far side: the nearest point
                t = c
            if t is None:
                continue
            V.append(tuple(q))
            D.append(tuple(t - q))
        self.V, self.D = np.array(V), np.array(D)

    def __call__(self, pts):
        if not len(self.V):
            return pts
        P = np.array([tuple(p) for p in pts])
        d2 = ((P[:, None, :] - self.V[None]) ** 2).sum(2)
        w = np.exp(-(d2 - d2.min(1, keepdims=True)) / FIT_RADIUS ** 2)
        move = (w @ self.D) / w.sum(1, keepdims=True)
        out = []
        for p, q in zip(pts, P + move):
            q = Vector(tuple(q))
            h0 = _height(self.src, Vector(p))[0]
            h1, _c, n = _height(self.dst, q)
            if h0 is not None and h1 is not None:
                q = q + n * (max(h0, FIT_FLOOR) - h1)
            out.append(q)
        return out


DUP = 0.0001                                                        # anchors closer than this along a curve are one


def dedupe(pts):
    """a curve without anchors on top of each other: a zero-length step makes the curve's smoothing divide by zero,
    and one curve of NaN cut every wall of its lock down to a single row (doubled vertices in a mesh, or two points
    a fit put in the same place)"""
    out = [pts[0]]
    for p in pts[1:]:
        if (p - out[-1]).length > DUP:
            out.append(p)
    return out


def spline_points(ob, sp):
    """the spline's points in world space, in its own order"""
    M = ob.matrix_world
    if sp.type == 'BEZIER':
        return [M @ p.co for p in sp.bezier_points]
    return [M @ Vector(p.co[:3]) for p in sp.points]


def resample(pts, n):
    """n points evenly along the polyline"""
    P = np.array([tuple(p) for p in pts], float)
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    s = np.concatenate(([0.0], np.cumsum(seg)))
    if s[-1] <= 0:
        return P[:1].repeat(n, 0)
    t = np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, P[:, k]) for k in range(3)], 1)


def _end_dir(l, tail, k=3):
    """the way the polyline leaves at its end (tail) or its start, over its last k points"""
    a, b = (l[-1], l[max(len(l) - 1 - k, 0)]) if tail else (l[0], l[min(k, len(l) - 1)])
    d = a - b
    return d / d.length if d.length > 1e-9 else d


def join_pieces(lines, gap, cosmin=0.7):
    """edge loops of a real retopo stop at every triangle, pole and hole, so one lock comes as several pieces: two
    pieces whose ends lie within `gap` of each other and run on the same way become one, the nearest and straightest
    pair first, until no pair is left. Two pieces that end on the same vertex join unless they turn back (a V of two
    locks); where three ends or more meet at one point it is a fan (a whorl, a pole's roots), and nothing joins there.
    Nor do two pieces whose far ends lie on the same side of the joint (each run from its far end to the joint, then on
    to the other's far end, goes back the way it came): the two sides of a lock pinched shut at its tip meet there
    almost sideways, so their last edges alone did not show the turn, and a root-tip-root curve folded its walls into a
    ladder (oni Hime side bang, 2026-12-11)."""
    lines = [list(l) for l in lines]
    touch = min(gap, 0.001) * 0.5

    def doubles_back(i, ti, j, tj):
        joint = lines[i][-1 if ti else 0]
        u = joint - lines[i][0 if ti else -1]                        # piece i, its far end to the joint
        v = lines[j][0 if tj else -1] - lines[j][-1 if tj else 0]    # piece j, the joint to its far end
        return u.length > 1e-9 and v.length > 1e-9 and u.normalized().dot(v.normalized()) < 0

    while True:
        ends = [l[k] for l in lines for k in (0, -1)]
        best = None
        for i in range(len(lines)):
            for j in range(i + 1, len(lines)):
                for ti in (True, False):
                    for tj in (True, False):
                        a, b = lines[i][-1 if ti else 0], lines[j][-1 if tj else 0]
                        d = (a - b).length
                        if d > gap or doubles_back(i, ti, j, tj):
                            continue
                        if d <= touch:                              # the same vertex: a loop that stopped at a pole
                            if sum((e - a).length <= touch for e in ends) > 2:
                                continue                            # three ends or more: a fan (a whorl, a pole's roots)
                            c = -_end_dir(lines[i], ti, 1).dot(_end_dir(lines[j], tj, 1))   # the last edges
                            if c < 0:
                                continue                            # turning back: a V of two locks, not one
                            score = 1 - c
                            if best is None or score < best[0]:
                                best = (score, i, j, ti, tj)
                            continue
                        di, dj = _end_dir(lines[i], ti), _end_dir(lines[j], tj)
                        c = -di.dot(dj)                             # both leaving outward: opposite
                        if c < cosmin:
                            continue
                        if d > touch:                               # a gap goes on straight from both ends, never sideways
                            g = (b - a) / d                         # to the next lock's end
                            if g.dot(di) < cosmin or -g.dot(dj) < cosmin:
                                continue
                        score = 1 + d / max(gap, 1e-9) + (1 - c)    # (after every shared vertex)
                        if best is None or score < best[0]:
                            best = (score, i, j, ti, tj)
        if best is None:
            return lines
        _s, i, j, ti, tj = best
        A = lines[i] if ti else lines[i][::-1]                      # A ends at the joint
        B = lines[j][::-1] if tj else lines[j]                      # B starts at it
        if (A[-1] - B[0]).length < 1e-6:
            B = B[1:]
        lines[i] = A + B
        del lines[j]


FREE = 0.008                                                        # an end this far off the head hangs free: a tip


def head_gap(head, p):
    """how far world point p lies from the head's surface"""
    ok, q, _n, _i = head.closest_point_on_mesh(head.matrix_world.inverted() @ p)
    return (head.matrix_world @ q - p).length if ok else 0.0


def _surface_gap(ob, p):
    """distance from world point p to the nearest point on mesh object ob's surface"""
    mw = ob.matrix_world
    ok, q, _n, _i = ob.closest_point_on_mesh(mw.inverted() @ Vector(p))
    return (mw @ q - Vector(p)).length if ok else (mw.translation - Vector(p)).length


def root_score(l, head, end='AUTO', tips_at=None):
    """> 0: the curve runs root first as it is. Hair falls from its roots, so the higher end is the root (by how much
    of the curve's length it drops); and where one end stands clearly off the head while the other lies on it (a
    lock swept up into a bun), that end is the tip. The nearer end alone says nothing: a fringe rests its hem on the
    forehead while its top stands a few millimetres off the scalp. `end` HIGHER or LOWER: only the heights count,
    the higher or the lower end the root. TIPS_AT: the end nearer `tips_at` (a mesh: the bun or ponytail the hair
    is gathered into) is the tip. Hair combed from the hairline into a bun lies on the head at both ends, and its
    roots run along the hairline above the bun at the parting and below it at the ear, so neither height says.
    """
    n = sum((q - p).length for p, q in zip(l, l[1:])) or 1e-9
    if end == 'TIPS_AT' and tips_at is not None:
        return (_surface_gap(tips_at, l[0]) - _surface_gap(tips_at, l[-1])) / n
    s = (l[0].z - l[-1].z) / n
    if end in ('HIGHER', 'LOWER'):
        return s if end == 'HIGHER' else -s
    if head is not None:
        d0, d1 = head_gap(head, l[0]), head_gap(head, l[-1])
        if max(d0, d1) > FREE:
            s += max(-1.0, min(1.0, (d1 - d0) / FREE))
    return s


def roots_first(lines, head, end='AUTO', tips_at=None):
    """each curve with its root first, all of one object the same way (a lock or a sheet runs one way): the object's
    way is the vote of root_score() weighted by length, set on its clearest curve, and every other curve takes the
    way of the nearest curve already set, its root on that one's root side"""
    lines = [[Vector(p) for p in l] for l in lines]
    n = len(lines)
    sc = [root_score(l, head, end, tips_at) for l in lines]
    ln = [sum((q - p).length for p, q in zip(l, l[1:])) for l in lines]
    vote = sum(s * x for s, x in zip(sc, ln))
    agree = [i for i in range(n) if sc[i] * vote > 0] or list(range(n))
    ref = max(agree, key=lambda i: abs(sc[i]) * ln[i])
    R = np.stack([resample(l, 12) for l in lines])
    flip = {ref: vote < 0 if vote else sc[ref] < 0}
    D = lambda i, j: min(np.linalg.norm(R[i] - R[j], axis=1).mean(), np.linalg.norm(R[i][::-1] - R[j], axis=1).mean())
    while len(flip) < n:
        i, j = min(((i, j) for i in range(n) if i not in flip for j in flip), key=lambda ij: D(*ij))
        r, t = (R[j][-1], R[j][0]) if flip[j] else (R[j][0], R[j][-1])     # j's root, tip
        as_is = np.linalg.norm(R[i][0] - r) + np.linalg.norm(R[i][-1] - t)
        flip[i] = np.linalg.norm(R[i][-1] - r) + np.linalg.norm(R[i][0] - t) < as_is
    return [l[::-1] if flip[i] else l for i, l in enumerate(lines)]


def order_across(lines):
    """the order of the curves across the lock: the Fiedler vector of their nearness (mean distance between them,
    each resampled root to tip), so a row that bends around the head keeps its order; then 2-opt makes the sum of
    the distances between neighbours as small as it gets, which settles curves the Fiedler vector puts side by side
    (roots shared at a whorl). Two curves: as they are."""
    n = len(lines)
    if n < 3:
        return list(range(n))
    R = np.stack([resample(l, 24) for l in lines])                 # (n, 24, 3)
    D = np.linalg.norm(R[:, None] - R[None], axis=3).mean(2)
    nn = np.sort(D, 1)[:, 1]
    sig = 1.5 * max(np.median(nn), 1e-6)
    Wt = np.exp(-(D / sig) ** 2)
    np.fill_diagonal(Wt, 0)
    L = np.diag(Wt.sum(1)) - Wt
    _w, v = np.linalg.eigh(L)
    o = list(np.argsort(v[:, 1]))
    better = True
    while better:                                                   # 2-opt on an open path
        better = False
        for i in range(n - 1):
            for j in range(i + 2, n + 1):
                a, b = o[i - 1] if i else None, o[i]
                c, d = o[j - 1], o[j] if j < n else None
                old = (D[a, b] if a is not None else 0) + (D[c, d] if d is not None else 0)
                new = (D[a, c] if a is not None else 0) + (D[b, d] if d is not None else 0)
                if new < old - 1e-9:
                    o[i:j] = o[i:j][::-1]
                    better = True
    return o


TIE_FILL = 0.7                                                      # the share of a tie's opening its hair fills
TIE_PASS = 0.5                                                      # nearer the tie than this share of both ends: two locks


def tie_frame(tie, surface):
    """a tie in world space: its centre, the way its hole points away from the head, the radius of its opening and
    the point of `surface` (the hair cap, or the head) under it. The hole runs along the object's local Z, as
    hair_shapes.tie() makes it. A mesh's opening reaches to its vertex nearest that axis (a torus: its major radius
    less the cord's); a mesh with no hole there (a bow, a bead) counts as half its width, and anything else (an Empty
    marking the spot) as its display size."""
    M = tie.matrix_world
    c = M.translation.copy()
    a = M.to_3x3() @ Vector((0.0, 0.0, 1.0))
    if a.length < 1e-12:
        raise ValueError(f'{tie.name} has no size')
    a.normalize()
    foot, _n = _surface(surface, c)
    if foot is None:
        raise ValueError(f'{surface.name} has no surface under {tie.name}')
    if (c - foot).dot(a) < 0:                                       # either face of an elastic can be its front
        a = -a
    r = 0.0
    if tie.type == 'MESH' and len(tie.data.vertices):
        co = np.empty(len(tie.data.vertices) * 3)
        tie.data.vertices.foreach_get('co', co)
        off = co.reshape(-1, 3) @ np.array(M.to_3x3()).T
        rad = np.linalg.norm(off - np.outer(off @ np.array(a), np.array(a)), axis=1)
        r = float(rad.min())
        if r < 0.2 * float(rad.max()):
            r = 0.5 * float(rad.max())
    elif tie.type == 'EMPTY':
        r = tie.empty_display_size * max(abs(s) for s in M.to_scale())
    else:
        r = 0.5 * max(tie.dimensions)
    if r <= 0:
        raise ValueError(f'{tie.name} has no size')
    return c, a, r, foot


def tie_lines(lines, tie):
    """lines of hair that hangs from a tie (a ponytail, a pigtail, the plume above one), each with its end at the tie
    first. A trace over a whole plume can run up one lock, past the tie and on down the next: a line that comes
    nearer the tie between its ends than TIE_PASS of either end's distance is cut there into two locks. And a trace
    can round a lock's blunt tip and come back up its other side: a line whose two ends both lie nearer the tie than
    TIE_PASS of its farthest point is cut at that point into two lines to the tip (left whole it is a curve from the
    root to the root, and the walls to its neighbours fold into a fin)."""
    c = tie.matrix_world.translation
    out = []
    for l in lines:
        l = [Vector(p) for p in l]
        d = [(p - c).length for p in l]
        near = min(range(len(l)), key=d.__getitem__)
        far = max(range(len(l)), key=d.__getitem__)
        if 0 < near < len(l) - 1 and d[near] < TIE_PASS * min(d[0], d[-1]):
            out += [l[near::-1], l[near:]]
        elif 0 < far < len(l) - 1 and max(d[0], d[-1]) < TIE_PASS * d[far]:
            out += [l[:far + 1], l[:far - 1:-1]]
        else:
            out.append(l if d[0] <= d[-1] else l[::-1])
    return out


def hair_head(context, root):
    """the head that hair from a tie is rooted on and kept out of: the project's own, else the one in Hair from
    Shapes' Head field (a project made without attaching its head keeps only a copy of the surface)"""
    head = session.head_object(root)
    if head is None:
        head = getattr(context.scene, 'hs_surface', None)
    return head if head is not None and head.type == 'MESH' else None


TIE_CLEAR = 0.005                                                   # how far off the head the way from a tie to its lock stays
TIE_TAUT = 12                                                       # rounds that draw that way taut over the head


def _way(p, q, a, leave, step, head=None, clearance=TIE_CLEAR):
    """the points after p on the way to q, q among them, at most `step` apart: out of p along `a` at first, turning
    for q within twice `leave` (hair comes out of an elastic along its hole, not through its band), then straight.
    Where `head` is in the way the points slide over it `clearance` off the skin, and the way is drawn taut, as hair
    lies from a pigtail's elastic down the side of the head to where its lock shows. Each step is lifted from just
    under the skin, never from deep inside, so a mouth bag or a body below the neck can't catch it. None when no way
    round is found (a hollow that holds the steps): the caller goes straight."""
    def lift(x):
        """x, or the point `clearance` over the skin when x lies nearer it (or under it), and the skin's normal there"""
        if head is None:
            return x, None
        s, n = _surface(head, x)
        if s is None or (x - s).dot(n) >= clearance:
            return x, None
        return s + n * clearance, n

    cur, run, pts, held, touched, slow = p, 0.0, [], 0, False, 0
    best, kept, since = (q - p).length, 0, 0
    for _ in range(int(6 * ((q - p).length + leave) / step) + 32):
        d = q - cur
        if d.length <= step:
            kept = len(pts)
            break
        if run > 2 * leave:                                         # (the turn out of the tie may lead away at first)
            if d.length < best - 0.25 * step:
                best, kept, since = d.length, len(pts), 0
            else:
                since += 1
                if since > 6:                                       # as near as the head lets it: q lies under the skin
                    break                                           # (a lock end resting on the reference's lower shoulder)
        else:
            best, kept = d.length, len(pts)
        t = min(1.0, run / (2 * leave)) if leave > 1e-9 else 1.0
        way = a.lerp(d.normalized(), t * t * (3 - 2 * t))
        way = way.normalized() if way.length > 1e-9 else d.normalized()
        nxt, n = lift(cur + way * step)
        if n is not None:                                           # the head is in the way: along its skin instead
            touched = True
            along = way - n * way.dot(n)
            if along.length > 1e-6:
                nxt = lift(cur + along.normalized() * step)[0]
        moved = (nxt - cur).length
        slow = slow + 1 if moved < 0.3 * step else 0
        if slow > 8 or moved < 1e-9:
            return None
        run += moved
        if run <= 2 * leave:
            held = len(pts) + 1                                     # the turn out of the tie stays as it is
        pts.append(nxt)
        cur = nxt
    else:
        return None
    pts = pts[:max(kept, held)]
    pts.append(q)
    if touched:
        for _ in range(TIE_TAUT):
            for k in range(max(held, 1), len(pts) - 1):
                pts[k] = lift(pts[k] * 0.5 + (pts[k - 1] + pts[k + 1]) * 0.25)[0]
    path = [p] + pts
    at = [0.0]
    for x, y in zip(path, path[1:]):
        at.append(at[-1] + (y - x).length)
    n = max(1, int(math.ceil(at[-1] / step - 1e-6)))
    out, k = [], 0
    for i in range(1, n):
        s = at[-1] * i / n
        while at[k + 1] < s:
            k += 1
        out.append(path[k].lerp(path[k + 1], (s - at[k]) / max(at[k + 1] - at[k], 1e-12)))
    return out + [q]


def through_tie(lines, tie, surface, fill=TIE_FILL, head=None, clearance=TIE_CLEAR):
    """hair that hangs from a tie rooted on the scalp: each root-first line gets a root on `surface` (the hair cap,
    or the head) under the tie and a point inside the tie's opening, ahead of its own points. A lock traced off a
    reference starts where its hair comes out of the elastic, in mid-air, and hair grows only from the cap; a root
    dropped straight under each line would take the hair through the elastic's band instead of its hole.
    The lines keep their places round the lock: its cross-section where the last of them has left the tie (across the
    way the lock runs there), turned onto the tie's plane, centred and scaled to fill `fill` of the opening (never
    enlarged), is where they pass the tie, and the same offsets laid on the surface under it are their roots. So walls
    between neighbours don't cross on the way down and no two roots coincide. Points inside the opening go: the new
    ones replace them. Long spans get points as far apart as the line's own.
    From the opening a line leaves along the hole and turns for its first point. With `head` (the head mesh itself, not
    its cap) that way goes round the head, `clearance` off its skin (1.2.94): a pigtail's lock that shows only below
    the ear starts a hand's width down the side of the head, and the straight way there ran through the skull."""
    c, a, r, foot = tie_frame(tie, surface)
    kept = []
    for l in lines:
        l = [Vector(p) for p in l]
        k = 0
        while k < len(l) - 1 and (l[k] - c).length < r:
            k += 1
        kept.append(l[k:])
    if not kept:
        return []
    far = max((l[0] - c).length for l in kept)
    X = [next((p for p in l if (p - c).length >= far - 1e-9), l[-1]) - c for l in kept]
    u = sum(X, Vector())
    u = u.normalized() if u.length > 1e-9 else a.copy()
    E = [x - u * x.dot(u) for x in X]
    mid = sum(E, Vector()) / len(E)
    turn = u.rotation_difference(a)
    E = [turn @ (e - mid) for e in E]
    E = [e - a * e.dot(a) for e in E]
    widest = max(e.length for e in E)
    scale = min(1.0, fill * r / widest) if widest > 1e-9 else 0.0

    def span(p, q, step):
        """the points after p on the straight way to q, q among them, at most `step` apart"""
        n = max(1, int(math.ceil((q - p).length / step - 1e-6)))
        return [p.lerp(q, i / n) for i in range(1, n + 1)]

    out = []
    for l, e in zip(kept, E):
        root, _n = _surface(surface, foot + e * scale)
        inside = c + e * scale
        seg = [(q - p).length for p, q in zip(l, l[1:])]
        step = max(float(np.median(seg)) if seg else 0.0, 0.002)
        new = [root] + span(root, inside, step)
        if (l[0] - inside).length > DUP:
            leave = min(r, 0.5 * (l[0] - inside).length)
            new += _way(inside, l[0], a, leave, step, head, clearance) or span(inside, l[0], step)
        out.append(new + l[1:])
    return out


class HAIRMESH_OT_curves_to_shapes(bpy.types.Operator):
    """Turn the selected curve objects into Hair Shapes curves: a group per object, a curve per spline, root first (the higher end, or the end on the head where the other hangs free; Root End can set it, or root hair that hangs from a tie on the scalp under it), with walls between neighbours if asked"""
    bl_idname = 'hairmesh.curves_to_shapes'
    bl_label = 'Curves to Hair Shapes'
    bl_options = {'REGISTER', 'UNDO'}

    walls: EnumProperty(name='Walls', default='OPEN',
                        items=(('NONE', 'None', 'Only the curves'),
                               ('OPEN', 'Open', 'Walls between neighbouring curves: a sheet'),
                               ('CLOSED', 'Closed', 'Also the last to the first: a lock with volume (3+ curves)')))
    segs: IntProperty(name='Segments', default=3, min=1, max=32, description='Quads across each wall')
    bulge: FloatProperty(name='Bulge', default=0.15, min=-1.0, max=1.0, subtype='FACTOR',
                         description='How far a wall bows out, as a share of its width (0 flat)')
    join: FloatProperty(name='Join Gaps', default=0.03, min=0.0, max=0.1, subtype='DISTANCE', unit='LENGTH',
                        description='Pieces of one lock whose ends lie this close and run on the same way become one curve (a loop broken at a triangle, a pole or a hole); 0: every spline is a curve')
    anchors: IntProperty(name='Anchors', default=0, min=0, max=200,
                         description="Anchors per curve, evenly along it (0: the spline's own points)")
    stubs: FloatProperty(name='Leave Out Stubs', default=0.4, min=0.0, max=1.0, subtype='FACTOR',
                         description="After the joins, a curve shorter than this share of its group's median length is left out: a loop that ends where a triangle merges its column into the next one, which would fold the walls between full-length neighbours (0: keep every curve)")
    merge_roots: FloatProperty(name='Merge Roots', default=0.0, min=0.0, max=0.01, subtype='DISTANCE', unit='LENGTH',
                               description="Leave out interior curves whose roots are closer than this to a neighbour. Use for duplicate roots in imported loops. Zero keeps every root")
    fit_from: StringProperty(name='Fit From Head', default='',
                             description="The head the curves were made on (a hair mesh's own bust): each point moves onto the project's head at the same height over the skin. Empty: the points stay where they are")
    root_end: EnumProperty(name='Root End', default='AUTO',
                           items=(('AUTO', 'Auto', 'The higher end, or the end on the head where the other hangs free'),
                                  ('HIGHER', 'Higher', 'The higher end: hair that falls from its roots'),
                                  ('LOWER', 'Lower', 'The lower end: hair combed up from the nape'),
                                  ('TIPS_AT', 'Tips At', 'The end farther from an object: hair gathered into a bun or ponytail, its tips at that object'),
                                  ('TIE', 'Hangs From Tie', 'The end at a tie: a ponytail, a pigtail or the plume above one. Each curve gets a root on the scalp under the tie and passes through its opening')),
                           description="Which end of each curve is the root; one way for all of an object's curves, by the vote of its curves")
    tips_at: StringProperty(name='Tips At', default='',
                            description='Root End Tips At: the mesh the hair is gathered into (a bun, a ponytail); each curve ends at its end nearer it')
    tie: StringProperty(name='Tie', default='',
                        description='Root End Hangs From Tie: the elastic the hair hangs from, its hole along its local Z (a torus as added, or an Empty at the spot). A curve that passes the tie between its ends is cut there into two')
    hide_source: BoolProperty(name='Hide the Curve Objects', default=True)

    @classmethod
    def poll(cls, context):
        if context.mode != 'OBJECT' or not curve_objects(context):
            cls.poll_message_set(NO_CURVES)
            return False
        if session.find_root(context) is None:
            cls.poll_message_set(NO_PROJECT)
            return False
        return True

    def draw(self, context):
        lay = self.layout
        lay.use_property_split = True
        lay.prop(self, 'join')
        lay.prop(self, 'stubs')
        lay.prop(self, 'merge_roots')
        lay.prop(self, 'anchors')
        lay.prop(self, 'root_end')
        if self.root_end == 'TIPS_AT':
            lay.prop_search(self, 'tips_at', bpy.data, 'objects')
        if self.root_end == 'TIE':
            lay.prop_search(self, 'tie', bpy.data, 'objects')
        lay.prop(self, 'walls')
        col = lay.column()
        col.active = self.walls != 'NONE'
        col.prop(self, 'segs')
        col.prop(self, 'bulge')
        lay.prop_search(self, 'fit_from', bpy.data, 'objects')
        lay.prop(self, 'hide_source')

    def execute(self, context):
        from . import ops_groups
        obs = curve_objects(context)
        root, P, _sel = select.current(context)
        if P is None:
            self.report({'WARNING'}, NO_PROJECT)
            return {'CANCELLED'}
        head = session.head_object(root)
        src = bpy.data.objects.get(self.fit_from) if self.fit_from else None
        if src is not None and (src.type != 'MESH' or head is None or src == head):
            src = None
        fit = HeadFit(src, head) if src is not None else None
        inv = root.matrix_world.inverted()
        tie = bpy.data.objects.get(self.tie) if self.root_end == 'TIE' else None
        skull = hair_head(context, root) if tie is not None else None
        if self.root_end == 'TIE' and (tie is None or skull is None or tie == skull):
            self.report({'WARNING'}, 'Root End Hangs From Tie needs the tie in Tie, and a head: the project\'s, '
                                     'or the one in Hair from Shapes > Head')
            return {'CANCELLED'}
        made, nwalls, short, stubs, merged = [], 0, 0, 0, 0
        for ob in sorted(obs, key=lambda o: o.name):
            lines = []
            for sp in ob.data.splines:
                pts = spline_points(ob, sp)
                if len(pts) < 2:
                    short += 1
                    continue
                lines.append(pts)
            if not lines:
                continue
            if self.join > 0:
                lines = join_pieces(lines, self.join)
            if tie is not None:                                     # before the stubs: a cut can leave one
                lines = tie_lines(lines, tie)
            if self.stubs > 0 and len(lines) > 2:
                ln = [sum((b - a).length for a, b in zip(l, l[1:])) for l in lines]
                cut = self.stubs * float(np.median(ln))
                stubs += sum(x < cut for x in ln)
                lines = [l for l, x in zip(lines, ln) if x >= cut]
            if fit is not None:                                     # after the joins: a fit can bring apart ends together
                lines = [fit(l) for l in lines]
            if self.anchors >= 2:
                lines = [[Vector(p) for p in resample(l, self.anchors)] for l in lines]
            lines = [l for l in (dedupe(l) for l in lines) if len(l) >= 2]
            if not lines:
                continue
            target = bpy.data.objects.get(self.tips_at) if self.root_end == 'TIPS_AT' else None
            if self.root_end == 'TIPS_AT' and (target is None or target.type != 'MESH'):
                self.report({'WARNING'}, 'Root End Tips At needs a mesh in Tips At')
                return {'CANCELLED'}
            if tie is None:                                         # (tie_lines set each curve's root at the tie)
                lines = roots_first(lines, head, self.root_end, target)
            g = G.createGroup(P, None, ob.name)
            cs = []
            order = order_across(lines)
            if self.merge_roots > 0:
                kept = [order[0]]
                for i in order[1:]:
                    if (lines[i][0] - lines[kept[-1]][0]).length < self.merge_roots and i != order[-1]:
                        merged += 1
                        continue
                    kept.append(i)
                order = kept
            lines = [lines[i] for i in order]
            if tie is not None:
                cap = getattr(context.scene, 'hs_cap', None)        # Hair from Shapes' hair cap, where the scene has one
                try:
                    lines = through_tie(lines, tie, cap if cap is not None and cap.type == 'MESH' else skull, head=skull)
                except ValueError as e:
                    self.report({'WARNING'}, str(e))
                    return {'CANCELLED'}
                lines = [dedupe(l) for l in lines]
            for line in lines:
                c = edit.newCurveLook(edit.makeCurve(P, g.id))
                for p in line:
                    q = inv @ Vector(p)
                    c.anchors.append(edit.newAnchor(P, V3(*coords.from_blender(*q))))
                cs.append(c)
            CU.rebuild_dirty(P)
            if self.walls != 'NONE' and len(cs) >= 2:
                ws, _msg = W.createSurfaces(P, cs, self.walls == 'CLOSED', exact=True)
                for s in ws:
                    s.p.update({'segs': self.segs, 'bulge': self.bulge})
                    s.dirty = True
                nwalls += len(ws)
            made += cs
            if self.hide_source:
                ob.hide_set(True)
        if not made:
            self.report({'WARNING'}, 'No spline with two points or more')
            return {'CANCELLED'}
        msg = f'{len(made)} curve{"s" if len(made) != 1 else ""}' + (f', {nwalls} walls' if nwalls else '')
        if short:
            msg += f' ({short} spline{"s" if short != 1 else ""} of one point left out)'
        if stubs:
            msg += f' ({stubs} stub{"s" if stubs != 1 else ""} left out)'
        if merged:
            msg += f' ({merged} merged into a neighbour at a shared root)'
        G.panelsRendered(P, made[-1].id)
        return select.commit(context, root, P, sel=Selection([c.id for c in made], []), report=self.report, msg=msg,
                             full=True, after_save=lambda: ops_groups.sync_collections(context, root, P))


def menu_func_convert(self, context):
    """Object > Convert > Hair Shapes Curves"""
    self.layout.operator(HAIRMESH_OT_curves_to_shapes.bl_idname, text='Hair Shapes Curves', icon='CURVE_DATA')


def register():
    bpy.utils.register_class(HAIRMESH_OT_curves_to_shapes)
    bpy.types.VIEW3D_MT_object_convert.append(menu_func_convert)


def unregister():
    bpy.types.VIEW3D_MT_object_convert.remove(menu_func_convert)
    bpy.utils.unregister_class(HAIRMESH_OT_curves_to_shapes)
