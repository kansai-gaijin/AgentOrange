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
from .pick import mesh_faces, nearest_on, ray_on, reference_matrix

NO_CURVES = 'Select one or more curve objects (Object > Convert > Curve turns mesh edges into one)'
NO_PROJECT = ('No Hair Shapes project to add to: make one (New Project), or with several in the scene, '
              'select its root with the curves')


def curve_objects(context):
    return [o for o in context.selected_objects if o.type == 'CURVE' and o.data.splines]


def _surface(ob, p):
    """the point of mesh object ob's surface nearest world point p, and its normal there (world). ob may be hidden:
    an object that was hidden when the file opened has no evaluated mesh to ask and an identity matrix_world
    (pick.nearest_on(), pick.reference_matrix()), and a hair cap, a tie or a collision proxy is often hidden (1.2.100:
    a pigtail could not be rooted through its tie in a reopened file, 'HairCap has no evaluated mesh data')"""
    m = reference_matrix(ob)
    inv = m.inverted()
    ok, q, n, _i = nearest_on(ob, inv @ p)
    if not ok:
        return None, None
    return m @ q, (inv.transposed().to_3x3() @ n).normalized()


def _hit(ob, origin, d):
    """where the line through world point origin along d meets ob's surface nearest to origin (either way), or None"""
    m = reference_matrix(ob)
    inv = m.inverted()
    o, dl = inv @ origin, (inv.to_3x3() @ d).normalized()
    best = None
    for s in (dl, -dl):
        ok, q, _n, _i = ray_on(ob, o, s)
        if ok and (best is None or (q - o).length < (best - o).length):
            best = q
    return None if best is None else m @ best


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
        mw = reference_matrix(src)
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


def dedupe_ahead(pts, tail):
    """dedupe() for a curve that ends in a traced line kept whole (1.2.168, through_tie(keep_points=True)): the last
    `tail` points stay exactly as they are, and only the points ahead of them (the root and the way from the tie)
    are merged, with each other and with the line's first point. Plain dedupe() keeps the earlier of two points
    and would swap a traced point for a point of the way beside it. The line itself is to have no doubled point
    (dedupe() it before routing)."""
    tail = min(tail, len(pts))
    line = list(pts[len(pts) - tail:])
    ahead = dedupe(pts[:len(pts) - tail]) if len(pts) > tail else []
    while ahead and line and (ahead[-1] - line[0]).length <= DUP:
        ahead.pop()
    return ahead + line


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


def full_length(lengths):
    """the length Leave Out Stubs measures a lock's lines against, and how it reads where a lock ends off the lines
    beside a line's end (judge_ends()): the median of the longer half of them (of two
    middle lengths the shorter). The lines that run the whole lock come out within a few per cent of each other, and
    a stub (a trace that ends at the region's edge, a loop a triangle ends, a piece a cut at the tie left) can be any
    length under them, so the full length is read off the longer lines. Half the lines can be stubs and it is still
    a full-length line's. The median of all the lines (before 1.2.102) is a stub's own length there, and a share of
    it leaves stubs in: of a test lock's 17 lines, eight of 33 cm, two of 20 and 23 cm and seven shorter, 80 % of
    the median of the 17 took out the seven and kept the two. Nor is it ever the one longest line, which
    can be a trace that rounded the lock's tip and came back up its other side (tie_lines() cuts it only where it
    comes back more than half the way). Of three lines or more at least two are as long as it, so two always stay."""
    x = sorted(lengths)
    n = len(x)
    return x[n // 2 + (n - n // 2 - 1) // 2]


STUB_BESIDE = 0.2                                                   # beside a line's end: the lines that pass within this share of the length there,
STUB_NEAR = 2                                                       # and the lines nearest it however far off: this many
STUB_ALONE = 3.0                                                    # an end this many times further from every line than ends usually lie from their nearest line is off the lock
STUB_BACK = 0.2                                                     # a line that runs back along its lock by more than this share of the length there has turned back (less at a share over 0.8)


def _beside_ends(lines):
    """for root-first lines, what lies beside each line's end: gap[i, j] how far the end of line i is from line j
    (from itself: inf), on[i, j] how far line j runs on from its point nearest that end (0 where that is j's own
    end), same[i, j] whether j runs there the way i does at its end"""
    P = [np.array([tuple(p) for p in l], float).reshape(-1, 3) for l in lines]
    P = [p if len(p) > 1 else p.repeat(2, 0) for p in P]
    n = len(P)
    tips = np.stack([p[-1] for p in P])
    way = np.stack([p[-1] - p[max(len(p) - 4, 0)] for p in P])
    gap, on, same = np.full((n, n), np.inf), np.zeros((n, n)), np.ones((n, n), bool)
    rows = np.arange(n)
    for j, p in enumerate(P):
        a, d = p[:-1], np.diff(p, axis=0)
        dd = (d * d).sum(1)
        seg = np.sqrt(dd)
        left = seg.sum() - np.concatenate(([0.0], np.cumsum(seg)[:-1]))     # of line j, from each segment's start
        t = np.clip(((tips[:, None] - a[None]) * d[None]).sum(2) / np.maximum(dd, 1e-18), 0.0, 1.0)
        off = np.linalg.norm(a[None] + t[..., None] * d[None] - tips[:, None], axis=2)
        k = off.argmin(1)
        gap[:, j] = off[rows, k]
        on[:, j] = np.maximum(left[k] - t[rows, k] * seg[k], 0.0)
        same[:, j] = (d[k] * way).sum(1) >= 0
    np.fill_diagonal(gap, np.inf)
    return gap, on, same


def _lengths(lines):
    """the length of each polyline"""
    return np.array([sum((Vector(b) - Vector(a)).length for a, b in zip(l, l[1:])) for l in lines], float)


def _beside(i, share, gap, ln, nearest):
    """which lines are beside the end of line i, itself among them (judge_ends()): those that pass within STUB_BESIDE
    of the length there (within 1 - share of it where that is more), and its STUB_NEAR nearest lines"""
    near = gap[i] <= nearest[i, -1]
    near[i] = True
    there = full_length(ln[near | (gap[i] <= ln[i])])
    return near | (gap[i] <= max(1 - share, STUB_BESIDE) * there)


def _turned_back(share, gap, on, same, ln):
    """the lines that round their lock's tip and run back along it (1.2.112), with how much of each lies past the
    turn: {line: length}. gap, on, same: _beside_ends() of the root-first lines, ln their lengths.
    Line i runs back along line j when each runs on past the other's end and i runs against j at its own end: j
    runs on from its point nearest the end of i, i runs on from its point nearest the end of j, both by more than
    1 - share of the full length of the lines beside the end of i (STUB_BACK of it at most: nothing but a turn
    puts a line there, so a low share does not keep it). Lines that run the same way side by side never do both:
    where one ends before the other, the other's end is beside nothing of it but its end.
    The line has turned back when it runs back along more than half the lines beside its end, and most of those
    don't turn back themselves. So this is one line out of step with its lock. Lines that all bend or hook
    together (a curl, a flick) end beside each other's ends and run the same way there, whatever the shape; and
    where two halves of the lines run against each other, neither half is the lock.
    The turn is the line's point nearest the ends of the lines it runs back along (the median over them of how
    far it runs on from there)."""
    n = len(ln)
    nearest = np.sort(gap, axis=1)[:, :STUB_NEAR]
    back, along = {}, {}
    for i in range(n):
        beside = _beside(i, share, gap, ln, nearest)
        way = min(1 - share, STUB_BACK) * full_length(ln[beside])
        beside[i] = False
        against = beside & ~same[i] & (np.minimum(on[i], on[:, i]) > way)
        if 2 * int(against.sum()) > int(beside.sum()):
            back[i], along[i] = float(np.median(on[against, i])), np.flatnonzero(against)
    return {i: r for i, r in back.items() if 2 * sum(int(j) in back for j in along[i]) < len(along[i])}


def cut_turned_back(lines, share):
    """root-first lines with those that round their lock's tip and run back along it cut where they turn, the part
    up to the turn kept; and how many were cut (1.2.112). A share of 0 is off, and two lines are left as they are.
    A trace can climb a pointed lock to its tip, turn there and run back down the lock's other side, against the
    lines that lie there. Its end is then beside those lines' roots, and as a curve of the lock its walls stretch
    from the tip down the flank. judge_ends() alone kept it before 1.2.112: each line beside its end ran on
    past that end to the tip, and it ran on as far past theirs, so by the difference it ended where they do.
    Why cut and not left out: the part up to the turn begins at its own root and ends where the lock ends, a line
    like the others, and the part past it lies along lines that are already there (that is how it is told,
    _turned_back()), so cutting loses no hair and leaving the line out would lose its root's place in the row.
    Which lines, and where they are cut: _turned_back(). Lines that all hook together are not cut. Hair that hangs
    from a tie is cut by tie_lines(), which knows where its root is. Run before judge_ends(): the part kept is
    judged like any line, and a line given to judge_ends() uncut is 'off'."""
    if share <= 0 or len(lines) < 3:
        return lines, 0
    gap, on, same = _beside_ends(lines)
    ln = _lengths(lines)
    out, cut = list(lines), 0
    for i, past in _turned_back(share, gap, on, same, ln).items():
        keep, part = ln[i] - past, [Vector(lines[i][0])]
        for p, q in zip(lines[i], lines[i][1:]):
            p, q = Vector(p), Vector(q)
            d = (q - p).length
            if keep <= d:
                if keep > DUP:
                    part.append(p.lerp(q, keep / d))
                break
            part.append(q)
            keep -= d
        if 2 <= len(part) and sum((b - a).length for a, b in zip(part, part[1:])) > DUP:
            out[i] = part
            cut += 1
    return (out, cut) if cut else (lines, 0)


def _open_rim(ob):
    """the open rim of mesh object ob, as nearest_on() sees its surface: the two ends of every edge that has one
    face, in ob's space, (edges, 2, 3)"""
    try:
        ob.closest_point_on_mesh((0.0, 0.0, 0.0))
        me = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    except RuntimeError:                                            # not evaluated: its own mesh answers (nearest_on())
        me = ob.data
    used = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get('edge_index', used)
    ends = np.empty(len(me.edges) * 2, np.int32)
    me.edges.foreach_get('vertices', ends)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', co)
    open_ = np.bincount(used, minlength=len(me.edges)) == 1
    return co.reshape(-1, 3).astype(float)[ends.reshape(-1, 2)[open_]]


def begins_in_air(lines, surface):
    """for each root-first line, whether it begins in the air: further than FREE from `surface`, the mesh hair
    grows from (the hair cap, else the head), with the surface's nearest point on its open rim. So the line begins
    past the edge of the scalp, where no hair roots: it is a piece of hair that began somewhere else. A line that
    begins over the surface, however high over it, can be hair that roots there, and one that begins on the rim or
    within FREE of it lies on the hairline. A surface without an open rim (a closed head) has no line in the air.
    judge_ends() takes the answer as `free`."""
    rim = _open_rim(surface)
    if not len(rim):
        return [False] * len(lines)
    mw = reference_matrix(surface)
    inv = mw.inverted()
    M = np.array(mw)
    rim = rim @ M[:3, :3].T + M[:3, 3]
    a, d = rim[:, 0], rim[:, 1] - rim[:, 0]
    dd = np.maximum((d * d).sum(1), 1e-18)
    out = []
    for l in lines:
        p = Vector(l[0])
        ok, q, _n, _i = nearest_on(surface, inv @ p)
        if not ok:
            out.append(False)
            continue
        far = (mw @ q - p).length
        x = np.array(p, float)
        t = np.clip(((x - a) * d).sum(1) / dd, 0.0, 1.0)
        to_rim = float(np.linalg.norm(a + t[:, None] * d - x, axis=1).min())
        out.append(far > FREE and to_rim <= far + 1e-5)
    return out


def judge_ends(lines, share, lengths=None, free=None):
    """Leave Out Stubs' verdict on each root-first line: '' it stays, 'short' the lock runs on past its end (a
    stub), 'off' it ends where the lines beside it don't (it left the lock, ran on past its end, or rounded its tip
    and came back up the other side), 'late' it begins in the air part-way down its lock (1.2.111, with `free`). A
    share of 0 is off, and two lines are left as they are.
    A line that rounds its lock's tip and runs back along the lock is 'off' (1.2.112, _turned_back()), wherever it
    ends: by the ways below it ends where the lines beside it end, as each of them runs on past its end and it runs
    on as far past theirs. Where the lines can be changed, cut_turned_back() first cuts it at the turn, and the
    part up to the turn is judged here like any line.
    A line is judged by where it ends, not by how long it is (1.2.109). Beside a line's end are the lines that pass
    within STUB_BESIDE of the length there (within 1 - share of it where that is more), and the STUB_NEAR lines
    nearest it however far off. The length there is the full length of the lines that pass within the line's own
    length of its end, those STUB_NEAR among them, so a stub among stubs is still measured by the lock around it.
    A closed lock is thinner than that, so all its lines are beside each other; across a wide sheet only the lines
    near each other are. Each of them ends some way past the line's end: as far as it runs on from its point
    nearest that end, or, where it ends before, minus as far as the line runs on from its point nearest that one's
    end. Where the lock ends there is read off those ways as full_length() reads a lock's length off its lines: the
    median of the longer half, the line's own 0 among them, so half the lines there can be stubs and one overlong
    line does not count. The line
    goes when that is more than (1 - share) of the full length of the lines beside it, either way: 'short' when the
    lock runs on that far past its end, 'off' when the line runs on that far past the lock's. So lines that all
    meet in a lock's tip stay, whatever their lengths (a wedge on a slanted hairline: 2.5 to 7.6 cm on hair15), and
    so does a sheet whose hem slants, while the lines beside each other end less than that apart. Lines that hang
    side by side from one height are judged as before 1.2.109: there a line ends short by the length it lacks.
    'off' as well: a line that runs against the lines beside its end, where they run on past it; and a line whose
    end is further from every other line than (1 - share) of that length and than STUB_ALONE times the usual way
    from an end to its nearest line (the median over the lines), so the ends of a sparse or fanned sheet are not
    alone.
    `lengths` gives each line's length from a root the lines share (tie_lengths() for hair that hangs from a tie,
    measured as the curves it becomes). Then every line is beside every other, a line ends past another by the
    difference of their lengths, and the share is of those lengths: a line that begins low on the lock and reaches
    its end stays, and a piece near the tie goes, as in 1.2.106. A line that ends alone is 'off' there too.
    Two lines that end beside each other and away from every other line (1.2.111) vouch only for each other: each
    is the other's nearest line, so neither ends alone, and of the STUB_NEAR lines nearest its end one is its
    partner, so it is not measured against the lock either. A line with one line only beside its end (within the
    way that makes an end alone) is therefore judged by length, as every line was before 1.2.109, when that one
    line is left out or has only this line beside its own end: it goes as 'off' when it is shorter than `share` of
    the full length of all the lines, and in a pair when both are (on hair15: two lines of 1.6 and 1.3 cm that
    left a lock of eleven lines of 4.3 to 5.1 cm at its root row and ended 14 mm from every one of them). A pair
    as long as the lock stays: a ribbon of its own.
    `free` (begins_in_air(): for each line, whether it begins in the air, past the rim of the surface hair grows
    from) lets the beginnings be judged too (1.2.111). A line that ends where its lock ends can still begin
    part-way down it: a trace that started on the lock's widest part, beside lines that began where the lock comes
    out from under the hair above. Rooted on the scalp it would cross open air to get there. Hair begins on the
    scalp only, so such a line is 'late' when it begins in the air and the lock is well under way there: read off
    the lines beside its beginning as the end is read off the lines beside its end, each of them having run some
    way before its point nearest that beginning (or, where it begins after, minus as far as the line has run at
    its point nearest that one's beginning), the median of the longer half, the line's own 0 among them, more than
    (1 - share) of the full length of those lines. So lines that begin late together don't vouch for each other,
    and a lock whose lines all begin in the air at about the same place stays whole. A line that does not begin
    in the air is never late: the short lines of a wedge on a slanted hairline begin on the scalp right beside
    long lines that are most of their way along. Without `free`, and with `lengths` (through a tie every line
    gets its way up to the tie), no beginning is judged.
    If fewer than two lines would stay, the lines agree on no end and all stay."""
    n = len(lines)
    if share <= 0 or n < 3:
        return [''] * n
    gap, on, same = _beside_ends(lines)
    own = lengths is None
    ln = _lengths(lines) if own else np.array(list(lengths), float)
    past = on - on.T if own else ln[None, :] - ln[:, None]         # past[i, j]: how far line j ends past the end of line i
    nearest = np.sort(gap, axis=1)[:, :STUB_NEAR]
    alone = STUB_ALONE * float(np.median(nearest[:, 0]))
    turned = _turned_back(share, gap, on, same, ln) if own else {}
    verdict = []
    for i in range(n):
        if own:
            near = gap[i] <= nearest[i, -1]
            near[i] = True
            there = full_length(ln[near | (gap[i] <= ln[i])])
            beside = near | (gap[i] <= max(1 - share, STUB_BESIDE) * there)
        else:
            there = full_length(ln)
            beside = np.ones(n, bool)
        if nearest[i, 0] > max((1 - share) * there, alone) or i in turned:
            verdict.append('off')
            continue
        slack = (1 - share) * full_length(ln[beside])
        end = full_length(past[i][beside])                          # where the lock ends beside it, past its own end
        others = beside.copy()
        others[i] = False
        if end > slack:
            verdict.append('short' if same[i][others].mean() >= 0.5 else 'off')
        else:
            verdict.append('off' if end < -slack else '')
    if own:
        whole = share * full_length(ln)
        only = {}                                                   # the one line beside a line's end, where there is just one
        for i in range(n):
            near = gap[i] <= nearest[i, -1]
            near[i] = True
            reach = max((1 - share) * full_length(ln[near | (gap[i] <= ln[i])]), alone)
            if nearest[i, 0] <= reach < nearest[i, 1]:
                only[i] = int(gap[i].argmin())
        ends = list(verdict)
        for i, j in only.items():
            if not ends[i] and ln[i] < whole and (ends[j] or (only.get(j) == i and ln[j] < whole)):
                verdict[i] = 'off'
    if own and free is not None and any(free):
        gap, ran, _same = _beside_ends([l[::-1] for l in lines])   # the same from the beginnings: each line turned round
        before = ran - ran.T                                        # before[i, j]: how far line j has run before the beginning of line i
        nearest = np.sort(gap, axis=1)[:, :STUB_NEAR]
        for i in range(n):
            if verdict[i] or not free[i]:
                continue
            near = gap[i] <= nearest[i, -1]
            near[i] = True
            there = full_length(ln[near | (gap[i] <= ln[i])])
            beside = near | (gap[i] <= max(1 - share, STUB_BESIDE) * there)
            if full_length(before[i][beside]) > (1 - share) * full_length(ln[beside]):
                verdict[i] = 'late'
    return verdict if verdict.count('') >= 2 else [''] * n


def leave_out_stubs(lines, share, lengths=None, free=None):
    """Leave Out Stubs: the root-first lines without those that don't end where their lock does (judge_ends(): the
    lock runs on past a line's end by more than 1 - `share` of the length of the lines beside it, or the line ends
    off the lock), and how many went. A share of 0 is off, and two lines are left as they are.
    `free` (begins_in_air(lines, the hair cap or the head)) also leaves out a line that begins in the air part-way
    down its lock; without it no beginning is judged.
    `lengths` gives each line's length from a root the lines share; without it a line is judged by where its end
    lies among the other lines. Hair that hangs from a tie gives tie_lengths(): a line's way from the tie to where
    its trace begins is part of its curve, so a line that begins low on the lock and reaches its end is full
    length, and a piece near the tie is as short as it ends up.
    Why such a line goes and is not walled in: every curve of a lock gets the lock's loops (core/rows.py,
    buildRowTables), a short one's packed into its own length, so a loop of the wall beside it joins it to a point
    much further down its long neighbour. The wall stretches along the lock by the length the line lacks and bulges
    by a share of that (surfaceData). Measured for 1.2.103 on nine curves round a ring 2 cm across, eight of 33 cm,
    two segments a wall: the ninth at 28, 23 and 16 cm gave mesh edges up to 26, 52 and 89 mm (5 mm at 33 cm) and
    walls 1.7, 2.4 and 3.5 cm from the lock's middle (1.0 cm). The strands follow those walls' columns, none leaves
    its own, and Even Roots fills the stretch with more: strands across the lock, their ends a step apart like rungs.
    Nothing later mends that, so on a closed lock the share is best 0.8. A line that ends off the lock does the
    same to the walls beside it, however long it is."""
    verdict = judge_ends(lines, share, lengths, free)
    kept = [l for l, v in zip(lines, verdict) if not v]
    return (kept, len(lines) - len(kept)) if len(kept) < len(lines) else (lines, 0)


ENDS_SHORT = 0.1                                                    # a line that stays is named as ending short when its lock runs on past its end by more than this share of the lines beside it: half of what the 0.8 a closed lock is best built with lets through. Under it lie a hem that slants and a trace that stops a little before its lock's tip


def ends_short(lines, lengths=None):
    """how far each root-first line's lock runs on past its end, as a share of the full length of the lines beside
    that end (1.2.125): the figure judge_ends() holds against 1 - share to tell a stub, here for every line and
    whatever the share, so the lines that stay can be named with it. Negative where the line runs on past where
    its lock ends. `lengths` as for judge_ends(): with it (hair from a tie, tie_lengths()) every line is beside
    every other, and the figure is 1 - the line's curve length / the full length of them all (full_length()).
    Without, beside a line's end are the lines judge_ends() takes at a share of 0.8 and over: those that pass
    within STUB_BESIDE of the length there, and its STUB_NEAR nearest lines.
    A line whose figure is s goes at any share over 1 - s (as a stub, or as a stray where it runs against the
    lines beside its end), unless fewer than two lines would then stay. That is exact with `lengths`, and without
    for a share of 0.8 and over, and for any share where the lock is narrower than STUB_BESIDE of its length (a
    closed lock mostly is). Across a wider sheet a share under 0.8 reads where the lock ends off more lines to
    either side (within 1 - share of the length), and can judge a line otherwise than this figure says.
    Fewer than three lines: 0.0 each, as judge_ends() leaves them be.
    Why name them: Leave Out Stubs at 0.4 keeps a line that ends up to 60 % short, and beside such a curve the
    walls stretch along the lock and the strands on them run across it (leave_out_stubs()). On hair15 three
    closed locks of a pigtail built at 0.4 each kept one such curve, 24 to 56 % short, and the report said only
    that no stub went."""
    n = len(lines)
    if n < 3:
        return [0.0] * n
    own = lengths is None
    ln = _lengths(lines) if own else np.array(list(lengths), float)
    if own:
        gap, on, _same = _beside_ends(lines)
        past = on - on.T                                            # past[i, j]: how far line j ends past the end of line i
        nearest = np.sort(gap, axis=1)[:, :STUB_NEAR]
    else:
        past = ln[None, :] - ln[:, None]
    out = []
    for i in range(n):
        beside = _beside(i, 1 - STUB_BESIDE, gap, ln, nearest) if own else np.ones(n, bool)
        full = full_length(ln[beside])
        out.append(float(full_length(past[i][beside]) / full) if full > DUP else 0.0)
    return out


FREE = 0.008                                                        # an end this far off the head hangs free: a tip


def head_gap(head, p):
    """how far world point p lies from the head's surface"""
    mw = reference_matrix(head)
    ok, q, _n, _i = nearest_on(head, mw.inverted() @ p)
    return (mw @ q - p).length if ok else 0.0


def _surface_gap(ob, p):
    """distance from world point p to the nearest point on mesh object ob's surface (an empty, a bun's gather point:
    to the empty)"""
    if ob.type == 'EMPTY':
        return (ob.matrix_world.translation - Vector(p)).length
    mw = reference_matrix(ob)
    ok, q, _n, _i = nearest_on(ob, mw.inverted() @ Vector(p))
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
    (roots shared at a whorl). Two curves: as they are.
    The points compared lie at the same share of each curve's length, so a curve much shorter than the rest is far
    from all of them and comes out at an end of the order, not between the curves beside it. In a closed lock that
    joins it to curves that are not its neighbours, and still leaves fewer stretched walls (leave_out_stubs()) than
    the true order round the lock would. Measured for 1.2.103 through a tie, the short lines kept: with two of ten
    lines short, 3 walls between a short and a long line against 4, reaching 3.8 cm from the lock's middle against
    4.5; with nine of seventeen, 5 against 17, and 3.7 cm against 5.1. So the order stays as it is.
    For the same reason Leave Out Stubs does not read a line's neighbours off this order: it takes the lines that
    pass beside the line's end (judge_ends())."""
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


ROOT_NEED = 4.0                                                     # the root row's direction is read where it spans this many gaps
ROOT_EASE = 6.0                                                     # a line follows its moved root over this many times the move,
ROOT_EASE_MIN = 8.0                                                 # and over this many gaps at least
ROOT_ROUNDS = 4                                                     # rounds of spreading, while a pair is still nearer than the gap
ROOT_SLACK = 0.05                                                   # placed roots this share short of the gap still have their room,
ROOT_PLACED_ROUNDS = 8                                              # and this many rounds set the others apart on the surface
ROOT_HELD = 0.5                                                     # an end root the surface gave under this share of its move stays there


def _isotonic(y):
    """the nondecreasing values nearest y in least squares (pool adjacent violators). A value no neighbour presses
    on comes back exactly as it is"""
    blocks = []
    for v in y:
        blocks.append([v, 1])
        while len(blocks) > 1 and blocks[-2][0] * blocks[-1][1] > blocks[-1][0] * blocks[-2][1]:
            total, count = blocks.pop()
            blocks[-1][0] += total
            blocks[-1][1] += count
    return [total / count if count > 1 else total for total, count in blocks for _ in range(count)]


def _point_along(l, a):
    """the point `a` along polyline l from its start (its end where l is shorter)"""
    for p, q in zip(l, l[1:]):
        d = (q - p).length
        if a <= d and d > 0:
            return p.lerp(q, a / d)
        a -= d
    return l[-1]


def _shift_root(l, shift, gap):
    """line l (in place) with its root moved by `shift`: its points go along, in full at the root and by a share that
    falls smoothly to nothing ROOT_EASE times the move along it (ROOT_EASE_MIN gaps at least, the whole line at
    most), so the line bends and does not kink, and its tip stays"""
    at = [0.0]
    for p, q in zip(l, l[1:]):
        at.append(at[-1] + (q - p).length)
    ease = min(at[-1], max(ROOT_EASE * shift.length, ROOT_EASE_MIN * gap))
    if ease <= 0:
        return
    for i, x in enumerate(at):
        t = min(1.0, x / ease)
        l[i] = l[i] + shift * (1 - t * t * (3 - 2 * t))


def spread_roots(lines, gap, closed=False, least=None, hold=(False, False)):
    """root-first lines in order across (one sheet, or with `closed` the ring of a lock) with neighbouring roots
    that coincide, or lie nearer each other than `gap`, spread apart along the root row; and how many roots moved.
    Hair grows from a sheet's root row, between the roots of neighbouring curves: where two neighbours share a root
    nothing grows between them, however wide their wall is further along. Lines traced off a sculpt often do: each
    sculpted clump tapers to a point where it starts, and a trace that steps off the region ends on its nearest
    point, so several lines stop on the same corner.
    The roots move as little as will do (least squares), in the order they are given. Each has a place along the
    row; neighbours nearer than `gap` are set `gap` apart about the middle of their places, taking along only the
    roots they run into, so a cluster spreads into the room beside it and a root that already has its room on both
    sides stays exactly where it is (its line comes back as it was given).
    The row's direction at a root is the chord between the roots to either side of it, as many of them apart as it
    takes to span ROOT_NEED gaps, so a cluster moves along the row through the roots beside it and straight on past
    the row's end. A row that is one point all along (a fan from an apex) has no such chord: there the direction is
    the chord between the lines next to it further along, where they have come that far apart (lines that never
    do: their widest chord). A closed lock's row is a ring: the
    chords wrap round it, and the gap is no more than the ring has room for (roots all in one point stay there).
    A moved line keeps its tip and most of its length: its points shift with the root, in full at the root and by
    a share that falls smoothly to nothing ROOT_EASE times the move along it (ROOT_EASE_MIN gaps at least, the
    whole line at most), so the line bends and does not kink.
    A row can also double back (1.2.113): the roots to either side of one root coincide, or lie nearer each other
    than `gap`, while that root has its room beside both (two lines that stop on one corner, with a line between
    them in the order across that stops beside it). The walls to either side of the middle line then have the same
    root row, and the mesh has it once. Such a root is set on past the middle one, `gap` from the root before it,
    by the same least squares.
    least (default the gap): neighbours at least this far apart have their room and are not set further apart;
    nearer ones are set `gap` apart (spread_placed). hold: the first / the last root of an open row stays where it
    is, and roots that share its place are set apart back along the row from it (spread_placed: the row ends on a
    corner of the surface)."""
    lines = list(lines)
    n = len(lines)
    ring = closed and n >= 3
    if gap <= 0 or n < 2:
        return lines, 0
    least = gap if least is None else min(least, gap)
    given = [l[0] for l in lines]

    def steps(roots):
        return [roots[(k + 1) % n] - roots[k] for k in range(n if ring else n - 1)]

    first = 0
    if ring:
        between = [v.length for v in steps([Vector(p) for p in given])]
        gap = min(gap, sum(between) / n)
        least = min(least, gap)
        if gap <= 1e-9:
            return lines, 0
        first = (max(range(n), key=between.__getitem__) + 1) % n    # the row is laid out from its widest gap
    turn = [(first + k) % n for k in range(n)]
    work = [[Vector(p) for p in lines[i]] for i in turn]
    reach = max(sum((q - p).length for p, q in zip(l, l[1:])) for l in work)
    need = ROOT_NEED * gap

    def across(k, rows):
        """the way across the lines at line k: the chord between the nearest roots to either side that span the
        row; where the row is one point, between the nearest lines to either side where they have come apart;
        else the longest chord there is (a narrow fan of two or three lines)"""
        best = None
        for low in (True, False):
            for w in range(1, n // 2 + 1 if ring else n):
                i, j = ((k - w) % n, (k + w) % n) if ring else (max(k - w, 0), min(k + w, n - 1))
                a = 0.0 if low else gap
                while True:
                    if a not in rows:
                        rows[a] = [_point_along(l, a) for l in work]
                    chord = rows[a][j] - rows[a][i]
                    if chord.length >= need:
                        return chord.normalized()
                    if chord.length > max(1e-6, best.length if best else 0.0):
                        best = chord
                    if low or a >= reach:
                        break
                    a = min(reach, 2 * a)
        return best.normalized() if best else None

    for _ in range(ROOT_ROUNDS):
        roots = [l[0] for l in work]
        # where the row doubles back: the root after root k lies on the root before it (1.2.113)
        back = [0 < k and (roots[k + 1] - roots[k - 1]).length < least * (1 - 1e-6) for k in range(n - 1)]
        if min(v.length for v in steps(roots)) >= least * (1 - 1e-6) and not any(back):
            break
        rows = {}
        way = [across(k, rows) for k in range(n)]
        known = [k for k in range(n) if way[k] is not None]
        if not known:
            break                                                   # the lines never come apart: no way to spread them
        way = [way[min(known, key=lambda j: abs(j - k))] if w is None else w for k, w in enumerate(way)]
        place, room = [0.0], [0.0]                                  # each root's place along the row, and the room before it
        for k in range(n - 1):
            v = roots[k + 1] - roots[k]
            e = way[k] + way[k + 1]
            e = e.normalized() if e.length > 1e-9 else way[k]
            along = v.dot(e)
            g = math.sqrt(max(0.0, gap * gap - (v - e * along).length_squared))
            if back[k]:                                             # on past both: its room after the root before the last
                u = roots[k + 1] - roots[k - 1]
                past = math.sqrt(max(0.0, gap * gap - (u - e * u.dot(e)).length_squared))
                g = max(g, past - (room[-1] - room[-2]))
            elif v.length >= least:                                 # apart already: asked for no more than it has
                g = min(g, along)
            place.append(place[-1] + along)
            room.append(room[-1] + g)
        y = [a - b for a, b in zip(place, room)]
        fit = _isotonic(y)
        if not ring and (hold[0] or hold[1]):                       # (the least squares within bounds: the fit, clipped)
            low, high = y[0] if hold[0] else -math.inf, y[-1] if hold[1] else math.inf
            fit = [min(max(u, low), high) for u in fit]
        for k, (u, v) in enumerate(zip(fit, y)):
            if u == v:
                continue
            _shift_root(work[k], way[k] * (u - v), gap)
    moved = 0
    for i, l in zip(turn, work):
        if (l[0] - given[i]).length > 0:
            lines[i] = l
            moved += 1
    return lines, moved


def spread_placed(lines, gap, under, closed=False):
    """spread_roots() for lines that placement has put on a surface: neighbouring roots it brought together are set
    `gap` apart again along the placed root row, each at the height over the surface it had; and how many roots
    moved. Placement takes every root to the surface's closest point. Roots that lie past the rim of a hair cap land
    on the rim, and those nearest one corner of it land on that corner, however far apart they were.
    under(p) -> (the unit direction from world point p to the surface, how far it is; negative inside, with the
    direction on into it), or None: shape_tools' place_flow() measures with the same.
    Neighbours no more than ROOT_SLACK short of the gap have kept their room and stay where they are (roots a little
    over a round scalp come a few per cent nearer on it). A spread root leaves the surface where the row runs on
    past it: it goes back to its height. Where that undoes the move of the row's end root (the row runs off a
    corner of the cap: its last roots all lie on the corner), that root is held there from then on and the others
    are set apart back along the rim from it. No tip moves."""
    lines = list(lines)
    n = len(lines)
    if gap <= 0 or n < 2:
        return lines, 0
    given = [l[0] for l in lines]
    hold = [False, False]
    for _ in range(ROOT_PLACED_ROUNDS):
        new, moved = spread_roots(lines, gap, closed, gap * (1 - ROOT_SLACK), tuple(hold))
        if not moved:
            break
        for k, (old, l) in enumerate(zip(lines, new)):
            if l is old:
                continue
            asked = (l[0] - old[0]).length
            was, now = under(old[0]), under(l[0])
            if was is not None and now is not None:
                _shift_root(l, now[0] * (now[1] - was[1]), gap)
            if k in (0, n - 1) and (l[0] - old[0]).length < ROOT_HELD * asked:
                hold[0 if k == 0 else 1] = True
        lines = new
    return lines, sum((l[0] - p).length > 0 for l, p in zip(lines, given))


TIE_FILL = 0.7                                                      # the share of a tie's opening its hair fills
TIE_PASS = 0.5                                                      # nearer the tie than this share of both ends: two locks


def tie_frame(tie, surface):
    """a tie in world space: its centre, the way its hole points away from the head, the radius of its opening and
    the point of `surface` (the hair cap, or the head) under it. The hole runs along the object's local Z, as
    hair_shapes.tie() makes it. A mesh's opening reaches to its vertex nearest that axis (a torus: its major radius
    less the cord's); a mesh with no hole there (a bow, a bead) counts as half its width, and anything else (an Empty
    marking the spot) as its display size."""
    M = reference_matrix(tie)                                       # (a hidden tie's matrix_world: _surface())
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


TIE_LEVEL = 0.25                                                    # ends whose distances from the tie differ by less than this share of the way between them are level
TIE_ALONG = 0.5                                                     # a line runs along another when its ends lie further apart along that one than this share of the way between them


def _tie_ways(lines, c):
    """which of `lines` run tip-first, and which only by a guess (1.2.115): two lists of indices. The lines hang
    from a tie at `c` and come with their end nearer the tie first, as tie_lines() turns them.
    The nearer end is a line's root while hair runs away from the tie. Where a lock flicks or curls back towards
    the tie its tip is the nearer end, and a short piece traced along the flick alone comes out tip-first: rooted
    through the tie, it runs from the opening straight to the lock's tip and back up the flick.
    So only a line that begins by the tie is sure of its way: its near end nearer the tie than TIE_PASS of its far
    end. Every other line asks the lines that are settled and lie alongside it: both its ends nearer such a line
    than they are to each other, and further apart along that line than TIE_ALONG of the way between them (a line
    that lies across another is told nothing by it). Of those the nearest speak, the ones no further off than twice
    the nearest, each with one vote: the line runs the way most of them do. A line they turn or confirm is settled
    and speaks in the next round.
    Where nobody speaks, the line left whose ends differ most in distance from the tie, as a share of the way
    between them, goes by that distance, and the rest ask again. So the clearer line tells the less clear, and
    pieces that lie along each other come out running the same way. A line whose ends are level (they differ by
    less than TIE_LEVEL of the way between them) and that goes by its distance all the same is a guess, and so is
    a line that only guesses spoke to. Lines that are sure are never asked."""
    n = len(lines)
    P = [np.array([tuple(p) for p in l], float).reshape(-1, 3) for l in lines]
    P = [p if len(p) > 1 else p.repeat(2, 0) for p in P]
    ends = np.stack([np.stack((p[0], p[-1])) for p in P])
    d = np.linalg.norm(ends - np.array(tuple(c), float), axis=2)
    settled = d[:, 0] < TIE_PASS * d[:, 1]
    ask = np.flatnonzero(~settled)
    if not len(ask):
        return [], []
    chord = np.linalg.norm(ends[ask, 1] - ends[ask, 0], axis=1)
    clear = np.abs(d[ask, 1] - d[ask, 0]) / np.maximum(chord, 1e-12)
    pts = ends[ask].reshape(-1, 3)
    rows = np.arange(len(pts))
    run, off = np.zeros((len(ask), n)), np.full((len(ask), n), np.inf)
    for j, p in enumerate(P):                                       # where each asking line's two ends lie along line j
        a, s = p[:-1], np.diff(p, axis=0)
        ss = (s * s).sum(1)
        seg = np.sqrt(ss)
        at = np.concatenate(([0.0], np.cumsum(seg)[:-1]))
        t = np.clip(((pts[:, None] - a[None]) * s[None]).sum(2) / np.maximum(ss, 1e-18), 0.0, 1.0)
        gap = np.linalg.norm(a[None] + t[..., None] * s[None] - pts[:, None], axis=2)
        k = gap.argmin(1)
        along = (at[k] + t[rows, k] * seg[k]).reshape(-1, 2)
        run[:, j] = along[:, 1] - along[:, 0]
        off[:, j] = gap[rows, k].reshape(-1, 2).max(1)
    speaks = (off <= chord[:, None]) & (np.abs(run) >= TIE_ALONG * chord[:, None]) & (np.abs(run) > DUP)
    speaks[np.arange(len(ask)), ask] = False
    says = np.sign(run)
    flip, guess, left = np.ones(n), np.zeros(n, bool), np.ones(len(ask), bool)

    def votes(who):
        """for each asking line, the votes of the lines `who`: over 0 it runs their way, under 0 against them"""
        m = speaks & who[None, :]
        nearest = np.where(m, off, np.inf).min(1)
        m &= off <= 2 * nearest[:, None] + DUP
        return (says * flip[None, :] * m).sum(1)

    while left.any():
        firm = votes(settled & ~guess)
        vote = np.where(firm != 0, firm, votes(settled & guess))
        told = left & (vote != 0)
        if told.any():
            flip[ask[told & (vote < 0)]] = -1.0
            guess[ask[told & (firm == 0)]] = True
        else:                                                       # nobody speaks: the clearest line left goes by its distance
            i = int(np.where(left, clear, -1.0).argmax())
            told = np.zeros(len(ask), bool)
            told[i] = True
            guess[ask[i]] = clear[i] < TIE_LEVEL
        settled[ask[told]] = True
        left &= ~told
    return [int(i) for i in np.flatnonzero(flip < 0)], [int(i) for i in np.flatnonzero(guess)]


def tie_lines(lines, tie, report=None):
    """lines of hair that hangs from a tie (a ponytail, a pigtail, the plume above one), each with its end at the tie
    first. A trace over a whole plume can run up one lock, past the tie and on down the next: a line that comes
    nearer the tie between its ends than TIE_PASS of either end's distance is cut there into two locks. And a trace
    can round a lock's blunt tip and come back up its other side: a line whose two ends both lie nearer the tie than
    TIE_PASS of its farthest point is cut at that point into two lines to the tip (left whole it is a curve from the
    root to the root, and the walls to its neighbours fold into a fin).
    A line's end at the tie is its nearer end, unless the lines beside it say otherwise (1.2.115, _tie_ways()): a
    piece along a flick that turns back towards the tie has its tip nearer, and is turned to end where the lines
    that run past it end. `report`, a dict, gets 'turned': the lines (indices into the result) that begin at their
    further end for that reason, and 'unsure': the lines whose ends are about as far from the tie as each other
    and that no line with a clear direction lies alongside. Those go by the distance as before, the same way as
    each other where they lie together; which end is the root is then a guess."""
    c = reference_matrix(tie).translation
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
    turned, unsure = _tie_ways(out, c)
    for i in turned:
        out[i] = out[i][::-1]
    if report is not None:
        report.update(turned=turned, unsure=unsure)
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
TIE_SINK = 0.5                                                      # a way comes down to a line that begins nearer the skin than that by this much of its run at most
TIE_TWIN = 0.25                                                     # two points of a way nearer each other than this share of its step are one point twice
TIE_KINK = 60.0                                                     # a way that turns more than this many degrees within a step either side of a point has a kink there
TIE_SAME = 15.0                                                     # a way that turns no more than this many degrees more than its guide turns as its guide does
TIE_EASED = 5.0                                                     # a way turns out of its tie and into a lock that begins beside it within this many radii of the opening (_way())
TIE_RUN = 2.0                                                       # the way a line runs on from a point is read over this many radii of the opening (the length a way takes to turn, _way()), and a way that is led up to a line along its run comes that far along it
TIE_HOOK = (TIE_KINK - TIE_SAME) / 2                                # first points that lie further off the way their line runs on than this many degrees are a hook. A curve turns into a first step that is left in and back out of it, twice its angle as an S whatever way leads up to it: with what a way may turn beside it and still run the same way (TIE_SAME), that stays under a kink
TIE_HOOK_POINTS = 2                                                 # a hook is this many points at most: a line still off its run after them curves, and stays whole
TIE_HOOK_SHARE = 0.3                                                # and this share of its line's length at most (and no longer than a run is read over): what is left is over two thirds of the trace
TIE_SHRUNK = 0.5                                                    # a cross-section narrower than this share of the lock's widest is where it tapers (measured back where it is this wide), or where its lines have yet to fan out (measured on where they have, 1.2.159)
TIE_SECTIONS = 24                                                   # the lock's width is read at this many steps between its first beginning and its last (and over a stretch past the last),
TIE_HALVINGS = 12                                                   # and where it falls to TIE_SHRUNK found to 1/2**this of a step
TIE_TRAIL = 16                                                      # places in the opening that crowd are set apart the way the lines lie apart over this many sections back towards the tie
TIE_NEAR = 3.5                                                      # a line that begins within this many radii of the opening (leaves, _way()) gets one curve from there to it (1.2.164)
TIE_BAND_ROOM = 0.25                                                # and that curve keeps this share of the cord's radius clear of the band as well
TIE_STEP_TURN = 20.0                                                # and is sampled finer, to 1/TIE_FINE of its step at most, until no step turns more than this many degrees
TIE_FINE = 3.0                                                      # (a third: steps twice TIE_TWIN of it and more)
HERMITE_SIZES = (0.3, 0.5, 0.75, 1.0, 1.3, 1.7, 2.2, 3.0)           # its handles, in chords, tried at either end (_hermite()),
HERMITE_LEADS = (0.0, 0.25, 0.5)                                    # and straight leads out of the opening before it, in chords
TIE_RELAY = 6                                                       # a line read away from the base section takes its place from this many lines nearest it there (1.2.164, _tie_relay()),
TIE_RELAY_SCALE = 2.0                                               # scaled no more than this many times more or less than the section as a whole
TIE_PACK = 0.5                                                      # lines that share an opening with other locks are set no further apart than this share of the room each has (1.2.164),
TIE_APART_ROUNDS = 60                                               # and places of different rows nearer than that set apart in the plane in this many rounds at most (_tie_apart()),
TIE_APART_SHARE = 0.8                                               # this share of the shortfall a round


def _in_the_way(head, clearance=TIE_CLEAR):
    """lift(x, came=None) -> (point, normal) for a way that keeps `clearance` off mesh object `head`: x itself and
    None where the head does not stand in the way of x, else the point `clearance` over its skin and the skin's
    normal there. `came`: a point the way has been at, or goes by, from which x is one move on.
    The head stands in the way where x lies nearer its skin than `clearance`, on either side of it, or where the
    straight move from `came` to x goes in through the skin from its front (then the point is set over the skin
    where it went in). Nothing else counts (1.2.120). The side of the nearest face x lies on says nothing by
    itself: every point under the open edge of a bust is behind the face at that edge, however far below it, and
    so is a point far inside the head behind a mouth bag or an eye socket. Lifted for that, the points of a way
    that ran down past a bust's cut were all set on its rim, in about one spot, 2 to 5 cm from where they belonged
    (hair15, 1.2.116: a hairpin in the curve). And a point that stands clear of a rim or a ridge of the skin is
    not within `clearance` of it because it is nearly level with the face there.
    Past an open edge there is no skin: a point whose nearest skin is the edge itself is left, and within
    `clearance` of the edge the lift falls off to nothing, so a way that passes the edge has no step in it."""
    if head is None:
        return lambda x, came=None: (x, None)
    m = reference_matrix(head)
    inv = m.inverted()
    turn = inv.transposed().to_3x3()
    back = inv.to_3x3()
    rim = _open_rim(head)
    if len(rim):
        M = np.array(m)
        rim = rim @ M[:3, :3].T + M[:3, 3]
        ra, rd = rim[:, 0], rim[:, 1] - rim[:, 0]
        rdd = np.maximum((rd * rd).sum(1), 1e-18)

    def to_rim(x):
        """how far world point x lies from the open edge"""
        x = np.array(x, float)
        t = np.clip(((x - ra) * rd).sum(1) / rdd, 0.0, 1.0)
        return float(np.sqrt((((ra + t[:, None] * rd) - x) ** 2).sum(1).min()))

    def enters(a, b):
        """where the straight move from a to b goes in through the skin from its front, and the normal there"""
        d = b - a
        size = d.length
        if size < 1e-9:
            return None, None
        way, done = d / size, 0.0
        local = (back @ way).normalized()
        for _ in range(4):                                          # (out through a fold first: look on)
            ok, c, n, _i = ray_on(head, inv @ (a + way * done), local)
            if not ok:
                break
            c = m @ c
            done = (c - a).dot(way)
            if done > size:
                break
            n = (turn @ n).normalized()
            if n.dot(way) < 0:
                return c, n
            done += max(1e-6, size * 1e-6)
        return None, None

    def lift(x, came=None):
        ok, s, n, _i = nearest_on(head, inv @ x)
        if not ok:
            return x, None
        s, n = m @ s, (turn @ n).normalized()
        v = x - s
        if v.dot(n) >= clearance:
            return x, None
        if v.length >= clearance:                                   # clear of the nearest skin: is it under skin all the same?
            if v.dot(n) >= 0 or came is None:
                return x, None
            s, n = enters(came, x)
            if s is None:
                return x, None
        share = 1.0
        if len(rim):
            edge = to_rim(s)
            if edge <= 1e-5 + 1e-6 * v.length:                      # (the nearest skin is the open edge: x lies past it)
                return x, None
            share = min(1.0, edge / max(clearance, 1e-12))
        return x.lerp(s + n * clearance, share), n

    return lift


def _tie_band(tie, c, a, r):
    """the band of a tie as a ring (1.2.164): its centre `c`, hole `a`, the radius of the circle its cord runs round
    and the cord's radius, read off a mesh (a torus: its major and minor radius); None for anything else (an Empty
    marking the spot), which has no band to keep out of"""
    if tie.type != 'MESH' or not len(tie.data.vertices):
        return None
    M = reference_matrix(tie)
    co = np.empty(len(tie.data.vertices) * 3)
    tie.data.vertices.foreach_get('co', co)
    off = co.reshape(-1, 3) @ np.array(M.to_3x3()).T + np.array(M.translation) - np.array(tuple(c))
    A = np.array(tuple(a))
    rad = np.linalg.norm(off - np.outer(off @ A, A), axis=1)
    outer = float(rad.max())
    if outer <= r * (1 + 1e-6):
        return None
    return c.copy(), a.copy(), 0.5 * (r + outer), 0.5 * (outer - r)


def _clear_of(band):
    """keep(points) -> whether none of the points lies in the band of a tie (_tie_band(); a little room round the
    cord as well), or None without a band. points: (n, 3), or (curves, n, 3) for one answer a curve"""
    if band is None:
        return None
    c, a, major, minor = band
    C, A = np.array(tuple(c)), np.array(tuple(a))
    room = minor * (1 + TIE_BAND_ROOM)

    def keep(X):
        v = X - C
        h = v @ A
        rho = np.linalg.norm(v - h[..., None] * A, axis=-1)
        clear = (np.hypot(rho - major, h) > room).all(-1)
        return clear if np.ndim(clear) else bool(clear)
    return keep


def _hermite(p, q, start, end, count, keep=None):
    """`count` points (p and q among them) evenly along a curve from p, leaving along `start`, to q, arriving
    along `end` (1.2.164), bent as evenly as can be: a straight lead out of p along `start` (HERMITE_LEADS of the
    chord, none at first) and then a cubic, its handles HERMITE_SIZES times the chord left at either end; of these
    the one whose sharpest bend (the turn between neighbouring steps over their length) is least. A turn one way
    (an arc) wants handles near the chord; a way that leaves to one side of the chord and comes in from the other
    (an S) wants them shorter or longer at one end, and one that has to come back past where it began (out of an
    elastic and back beside it) a lead: the even one is found, not guessed. keep: keep(points) says whether a
    curve is free to take (_clear_of(): out of a tie's band); None when no curve is"""
    P0, P1 = np.array(tuple(p)), np.array(tuple(q))
    full = float(np.linalg.norm(P1 - P0))
    u, v = np.array(tuple(start.normalized())), np.array(tuple(end.normalized()))
    L, K0, K1 = (g.ravel() for g in np.meshgrid(HERMITE_LEADS, HERMITE_SIZES, HERMITE_SIZES, indexing='ij'))

    def curves(lead, k0, k1, m):
        """the candidates, each `m` points of its cubic after 8 of its lead (all of them on p where it has none)"""
        A = P0 + np.outer(lead * full, u)                           # (c, 3): where each cubic begins
        chord = np.linalg.norm(P1 - A, axis=1)
        t = np.linspace(0.0, 1.0, m)
        h = np.stack((2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, 3 * t ** 2 - 2 * t ** 3, t ** 3 - t ** 2), 1)
        X = (h[None, :, 0:1] * A[:, None] + h[None, :, 1:2] * ((k0 * chord)[:, None] * u)[:, None]
             + h[None, :, 2:3] * P1 + h[None, :, 3:4] * ((k1 * chord)[:, None] * v)[:, None])
        s_ = np.linspace(0.0, 1.0, 9)[:-1]
        lead_pts = P0 + s_[None, :, None] * (A - P0)[:, None]
        return np.concatenate((lead_pts, X), 1)

    X = curves(L, K0, K1, 48)
    d = np.diff(X, axis=1)
    n = np.linalg.norm(d, axis=2)
    ok = n > 1e-12                                                  # (steps of no length: a lead of none)
    cos = (d[:, 1:] * d[:, :-1]).sum(2) / np.maximum(n[:, 1:] * n[:, :-1], 1e-24)
    bend = np.arccos(np.clip(cos, -1.0, 1.0)) / np.maximum(0.5 * (n[:, 1:] + n[:, :-1]), 1e-12)
    bend[~(ok[:, 1:] & ok[:, :-1])] = 0.0
    worst = bend.max(1)
    if keep is not None:
        worst[~keep(X[:, 1:-1])] = np.inf
    best = int(np.argmin(worst))                                    # (the first of equals: no lead, short handles)
    if not np.isfinite(worst[best]):
        return None
    Y = curves(L[best:best + 1], K0[best:best + 1], K1[best:best + 1], count)[0]
    path = [Vector(x) for x in Y]
    path = [x for k, x in enumerate(path) if k == 0 or (x - path[k - 1]).length > 1e-12]
    return _resample(path, count)


def _bends(path, tangent):
    """the sharpest turn, in degrees, between neighbouring steps of `path` and from its last step into `tangent`"""
    ways = [y - x for x, y in zip(path, path[1:]) if (y - x).length > DUP] + [tangent]
    return max((math.degrees(u.angle(v)) for u, v in zip(ways, ways[1:])), default=0.0)


def _resample(path, count):
    """`count` points evenly along polyline `path`, its ends among them"""
    at = [0.0]
    for x, y in zip(path, path[1:]):
        at.append(at[-1] + (y - x).length)
    out, k = [], 0
    for i in range(count):
        s = at[-1] * i / (count - 1)
        while k < len(path) - 2 and at[k + 1] < s:
            k += 1
        out.append(path[k].lerp(path[k + 1], min(1.0, max(0.0, (s - at[k]) / max(at[k + 1] - at[k], 1e-12)))))
    return out


def _ease_in(path, p, q, a, leave, step, tangent, lift, band, held, touched):
    """a way from a tie's opening `p` to a line's first point `q` (_way()'s `path`) that meets the line running
    the way it runs, `tangent` (1.2.164).
    - A span too short for both the turn out of the tie and the ease into the trace (`q` within TIE_NEAR leaves of
      the opening): one curve from the hole's way `a` to the line's (_hermite()), clear of the band. Before, the turn
      out of the tie took the whole span and the way met a plume's trace at its first point at 90-136 degrees,
      which nothing reported. Between TIE_NEAR and one leave less the curve fades into the way as before, so
      neighbours that begin either side of there have no step between them.
    - Where the head is in the way of that curve, or the way was drawn taut over the head (it met its line at
      whatever angle the skin left it, up to 60 degrees by a head's side), the curve, or the last stretch of the
      taut way (at most half of it and twice `leave`), is lifted `clearance` off the skin point by point as the
      taut way is, and taken where it turns less than the way did.
    Returns the path, as it came where nothing turns less."""
    near = min(1., max(0., TIE_NEAR - (q - p).length / leave)) if leave > DUP else 0.

    def bends(pts):
        n = max(2, int(math.ceil(sum((y - x).length for x, y in zip(pts, pts[1:])) / step)) + 1)
        return _bends(_resample(pts, n), tangent)

    def over_head(start, came, arc):
        out = []
        for x in arc[1:-1]:
            out.append(lift(x, out[-1] if out else came)[0])
        return [start] + out + [arc[-1]]

    keep = _clear_of(band)
    if near > 0.:
        arc = _hermite(p, q, a, tangent, 4 * max(16, len(path)), keep)
        if arc is None:
            return path
        came, free = p, not touched
        for x in arc[1:-1]:
            if lift(x, came)[1] is not None:
                free = False
                break
            came = x
        if free:
            if near < 1.:                                           # (fading into the way as before)
                arc = [u.lerp(v, near) for u, v in zip(_resample(path, len(arc)), arc)]
            return arc if bends(arc) < bends(path) else path
        arc = over_head(p, p, arc)
        return arc if bends(arc) < bends(path) else path
    if not touched or len(path) < 4:
        return path
    ran = [0.0]
    for x, y in zip(path[::-1], path[-2::-1]):
        ran.append(ran[-1] + (y - x).length)
    ease = min(0.5 * ran[-1], 2 * leave)
    first = max(held, 1, len(path) - 1 - next(k for k, s in enumerate(ran) if s >= ease - 1e-12))
    if first >= len(path) - 2:
        return path
    start = path[first]
    arc = _hermite(start, q, start - path[first - 1], tangent, 3 * (len(path) - first) + 4, keep)
    if arc is None:
        return path
    trial = path[:first] + over_head(start, start, arc)
    return trial if bends(trial[first - 1:]) < bends(path[first - 1:]) else path


def _way(p, q, a, leave, step, head=None, clearance=TIE_CLEAR, tangent=None, lift=None, band=None):
    """the points after p on the way to q, q among them, at most `step` apart: out of p along `a` at first, turning
    for q within twice `leave` (hair comes out of an elastic along its hole, not through its band). A free span
    turns into `tangent` as it arrives: the way the traced lock runs at its first point (through_tie() gives its
    first segment, or its run where that segment lies off it).
    Where `head` is in the way the points slide over it `clearance` off the skin, and the way is drawn taut, as hair
    lies from a pigtail's elastic down the side of the head to where its lock shows. Each step is lifted from just
    under the skin, never from deep inside, so a mouth bag or a body below the neck can't catch it, and not from
    under an open edge, where there is no skin (_in_the_way(), which `lift` can pass ready made). None when no way
    round is found (a hollow that holds the steps): the caller goes straight. A way that _ease_in() curved is
    sampled finer where it bends, to a third of `step` at most (TIE_STEP_TURN, 1.2.164): at the line's own step a
    curve near the tie turned 63 degrees between two points."""
    if lift is None:
        lift = _in_the_way(head, clearance)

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
        nxt, n = lift(cur + way * step, cur)
        if n is not None:                                           # the head is in the way: along its skin instead
            touched = True
            along = way - n * way.dot(n)
            if along.length > 1e-6:
                nxt = lift(cur + along.normalized() * step, cur)[0]
        moved = (nxt - cur).length
        slow = slow + 1 if moved < 0.3 * step else 0
        if slow > 8 or moved < 1e-9:
            return None
        run += moved
        if run <= 2 * leave + step * 1e-4:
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
                pts[k] = lift(pts[k] * 0.5 + (pts[k - 1] + pts[k + 1]) * 0.25, pts[k])[0]
    path = [p] + pts
    if not touched and tangent is not None and tangent.length > DUP and leave > DUP:
        # Keep the turn at the cord. Ease only the last few radii of the free approach.
        # A cubic with its first handle on the chord and its last along the trace preserves
        # both endpoints. Leave a taut route, a reversal or a bend into the skin alone.
        first = max(held, len(path) - 1 - math.ceil(5 * leave / step))
        start = path[first]
        chord = q - start
        direction = tangent.normalized()
        cosine = chord.normalized().dot(direction)
        # Neighbouring lines can start at different distances. Fade the correction out
        # as the free span shortens or the trace doubles back, to avoid a step in the wall.
        strength = min(1., (q - p).length / leave - 2.5, chord.length / step - 3., 1. + 3. * cosine)
        if strength > 0. and cosine < .9999:
            handle = direction * (chord.length * (1. + .35 * (1. - cosine)))
            samples = 3 * (len(path) - 1 - first)
            arc = []
            for i in range(1, samples):
                t = i / samples
                x = start + chord * t + (chord - handle) * (strength * t * t * (1. - t))
                if lift(x, arc[-1] if arc else start)[1] is not None:
                    break
                arc.append(x)
            else:
                path[first + 1:-1] = arc
    eased = False
    if tangent is not None and tangent.length > DUP:
        came = path
        path = _ease_in(path, p, q, a, leave, step, tangent, lift, band, held, touched)
        eased = path is not came
    at = [0.0]
    for x, y in zip(path, path[1:]):
        at.append(at[-1] + (y - x).length)
    n = max(1, int(math.ceil(at[-1] / step - 1e-6)))
    if eased:                                                       # a curve sampled at its line's step turns in corners
        most = max(n, int(math.ceil(TIE_FINE * at[-1] / step)))
        while n < most and _bends(_resample(path, n + 1), tangent) > TIE_STEP_TURN:
            n = min(most, n + max(1, n // 4))
    out, k = [], 0
    for i in range(1, n):
        s = at[-1] * i / n
        while at[k + 1] < s:
            k += 1
        out.append(path[k].lerp(path[k + 1], (s - at[k]) / max(at[k + 1] - at[k], 1e-12)))
    return out + [q]


def _tie_at(line, c, rad):
    """where root-first `line` is `rad` from the tie's centre `c`, as an offset from `c`: where it leaves that sphere,
    between its samples, so neighbours sampled apart are read at one radius; its first point where it begins further
    out, its last where it never gets that far"""
    v = line[0] - c
    if v.length >= rad:
        return v
    for point in line[1:]:
        w = point - c
        if w.length >= rad:
            d = w - v
            if d.length_squared < 1e-18:
                return w
            # Exit of the segment v + t*d from the sphere centred on the tie.
            dot = v.dot(d)
            disc = dot * dot + d.length_squared * (rad * rad - v.length_squared)
            t = (math.sqrt(max(0., disc)) - dot) / d.length_squared
            return v.lerp(w, min(1., max(0., t)))
        v = w
    return v


def _tie_section(lines, c, a, rad, frame=None, among=None):
    """the cross-section of a lock hanging from a tie (centre `c`, hole `a`) `rad` from the tie, of the root-first
    lines that have begun by then: {line: offset}, each across the way the lock runs there (the mean way from the
    tie to those points), centred, turned onto the tie's plane; and that frame (the way, the turn). With `frame`
    the offsets are read in it, centred all the same (a section further back in the frame of another). `among`:
    only these lines (default every line)"""
    on = [i for i in (range(len(lines)) if among is None else among) if (lines[i][0] - c).length <= rad]
    X = [_tie_at(lines[i], c, rad) for i in on]
    if not X:
        return {}, frame
    if frame is None:
        u = sum(X, Vector())
        u = u.normalized() if u.length > 1e-9 else a.copy()
        frame = (u, u.rotation_difference(a))
    u, turn = frame
    E = [x - u * x.dot(u) for x in X]
    mid = sum(E, Vector()) / len(E)
    E = [turn @ (e - mid) for e in E]
    return {i: e - a * e.dot(a) for i, e in zip(on, E)}, frame


def _tie_fill(got, rows, closed):
    """places for the lines of `rows` (lists of indices in order across; with `closed` a ring) that have none in
    `got` ({line: offset}): a trace that begins where the lock has no width (on its point) tells no place of its
    own. Each takes one between the nearest placed lines before and after it in its row, evenly along the straight
    way between them and at their mean distance from the middle; past an open row's last placed line, on along the
    step between the last two (at it, when it is the only one). Fills `got` in place."""
    known = set(got)
    for row in rows:
        m = len(row)
        ring = closed and m >= 3
        at = [k for k in range(m) if row[k] in known]
        if not at:
            continue
        for k in range(m):
            if row[k] in known:
                continue
            before = [j for j in at if j < k] or ([j - m for j in at] if ring else [])
            after = [j for j in at if j > k] or ([j + m for j in at] if ring else [])
            if before and after:
                j0, j1 = max(before), min(after)
                p, q = got[row[j0 % m]], got[row[j1 % m]]
                t = (k - j0) / (j1 - j0)
                e = p.lerp(q, t)
                size = p.length + (q.length - p.length) * t
                got[row[k]] = e.normalized() * size if e.length > 1e-9 else e
            else:
                side = sorted(before, reverse=True) if before else sorted(after)
                p = got[row[side[0]]]
                if len(side) < 2:
                    got[row[k]] = p.copy()
                    continue
                q = got[row[side[1]]]
                got[row[k]] = p + (p - q) * ((k - side[0]) / (side[0] - side[1]))


def _tie_relay(lines, c, a, r, first, ends):
    """places for root-first `lines` hanging from a tie (centre `c`, hole `a`, opening `r`) where some line ends
    before another begins (1.2.164): a tail cut into several locks, each traced from where its hair shows on the
    sculpt to its own tip. `first`, `ends`: how far from the tie each line begins and how far it reaches.
    No one cross-section holds every line there. Read where the last line begins, a line that has ended gave its
    tip as its place, and the lines of a lock, which end in one tip, all had one place and one root. Instead:
    - The base is the section where the most lines are under way at once (of those radii, the nearest the tie),
      over the lines that are: each has its place there.
    - Every other line is read where it is nearest the base: where it begins, past the base, or where it ends,
      before it. There it takes its place from the TIE_RELAY lines nearest it that are under way there too and
      have a place already: the turn, scale and shift that best take their offsets there onto their places
      (least squares, never mirrored) take its own offset to its place. The scale is kept within TIE_RELAY_SCALE
      times of the one that takes the whole section there onto its places: a few lines close together tell the
      turn, not the size. Lines nearer the base go first, so a lock's lines are carried along from section to
      section, each beside the lines it lies beside there.
    Measured on a sculpted tail (12 locks, 367 lines from 5 to 32 cm below the tie): read where the last line
    began, 312 of the roots lay within 0.3 mm of another root of their lock; relayed, the locks keep their rings
    and none do once set apart (_tie_places()).
    Returns ({line: offset}, the base's frame, the base radius, the lines read away from the base)."""
    n = len(lines)

    def under_way(rad):
        return [i for i in range(n) if first[i] <= rad + 1e-9 and ends[i] >= rad - 1e-9]

    radii = sorted(set(first))
    count = [len(under_way(x)) for x in radii]
    base = radii[count.index(max(count))]                           # (of equals, the nearest the tie)
    got, frame = _tie_section(lines, c, a, base, among=under_way(base))
    x = a.orthogonal().normalized()                                 # complex numbers in the tie's plane
    y = a.cross(x)
    z = lambda e: complex(e.dot(x), e.dot(y))
    places = {i: z(e) for i, e in got.items()}
    step = max(0.5 * r, (max(first) - min(first)) / (2 * TIE_SECTIONS))   # lines read together, a step of the lock apart
    at = {}
    for i in range(n):
        if i in places:
            continue
        if first[i] > base:                                         # begins past the base: where it begins, or a little on
            at[i] = min(ends[i], base + math.ceil((first[i] - base) / step - 1e-9) * step)
        else:                                                       # ends before it: where it ends, or a little back
            at[i] = max(first[i], base - math.ceil((base - ends[i]) / step - 1e-9) * step)
    relayed = sorted(at, key=lambda i: (abs(at[i] - base), i))
    k = 0
    while k < len(relayed):
        rad = at[relayed[k]]
        new = [i for i in relayed[k:] if at[i] == rad]
        k += len(new)
        on = under_way(rad)
        sec = {i: z(e) for i, e in _tie_section(lines, c, a, rad, among=on)[0].items()}
        known = [j for j in on if j in places and j in sec]

        def fit(near):
            """the turn and scale (a complex number) and the two means that take these lines' offsets in this
            section onto their places, in least squares"""
            zm = sum(sec[j] for j in near) / len(near)
            wm = sum(places[j] for j in near) / len(near)
            size = sum(abs(sec[j] - zm) ** 2 for j in near)
            s = sum((sec[j] - zm).conjugate() * (places[j] - wm) for j in near) / size if size > 1e-18 else None
            return s, zm, wm

        whole = fit(known)[0] if len(known) >= 2 else None          # the section as a whole
        for i in new:
            if i not in sec:
                continue
            if not known:                                           # (nothing to go by: as read)
                places[i] = sec[i]
                continue
            near = sorted(known, key=lambda j: (abs(sec[j] - sec[i]), j))[:TIE_RELAY]
            s, zm, wm = fit(near)
            if whole is not None and abs(whole) > 1e-12:            # a few lines close together tell their turn, not a size
                if s is None or abs(s) < 1e-12:
                    s = whole
                elif abs(s) > TIE_RELAY_SCALE * abs(whole) or abs(s) * TIE_RELAY_SCALE < abs(whole):
                    s = s / abs(s) * min(max(abs(s), abs(whole) / TIE_RELAY_SCALE), abs(whole) * TIE_RELAY_SCALE)
            places[i] = wm + (s if s is not None else 1.0) * (sec[i] - zm)
    for i in range(n):                                              # (a line no section read: the middle)
        places.setdefault(i, 0j)
    out = {i: x * w.real + y * w.imag for i, w in places.items()}
    return out, frame, base, sorted(at)


def _tie_apart(places, a, gap, room):
    """places in a tie's opening (offsets in its plane, `a` its hole) with every two that still lie nearer each
    other than `gap` set apart, in the plane, within `room` of the middle (1.2.164): places of different locks
    that one opening holds, or of one lock whose ring folds, that no row's spreading sees. Each such pair moves
    apart along the line between them, half the shortfall each, a share of it a round, for TIE_APART_ROUNDS rounds
    at most; places that have their room stay where they are. Two in one point go apart the way the line from
    the first to the second of them lies in the order given, turned a golden angle on for each later pair.
    Returns the places, those that did not move as given."""
    n = len(places)
    if gap <= 0 or n < 2:
        return places
    x = a.orthogonal().normalized()
    y = a.cross(x)
    P = np.array([(p.dot(x), p.dot(y)) for p in places])
    want = gap * (1 - 1e-6)
    moved = np.zeros(n, bool)
    for _ in range(TIE_APART_ROUNDS):
        d = P[:, None, :] - P[None, :, :]
        dist = np.sqrt((d * d).sum(2))
        i, j = np.nonzero(np.triu(dist < want, 1))
        if not len(i):
            break
        u = d[i, j] / np.maximum(dist[i, j], 1e-12)[:, None]
        same = dist[i, j] < 1e-9
        if same.any():
            angle = (i[same] * n + j[same]) * 2.399963229728653
            u[same] = np.stack((np.cos(angle), np.sin(angle)), 1)
        push = (0.5 * TIE_APART_SHARE * (gap - dist[i, j]))[:, None] * u
        shift = np.zeros_like(P)
        np.add.at(shift, i, push)
        np.add.at(shift, j, -push)
        P += shift
        moved[i] = moved[j] = True
        far = np.sqrt((P * P).sum(1))
        over = far > room
        P[over] *= (room / far[over])[:, None]
    return [x * p[0] + y * p[1] if m else q for p, m, q in zip(P, moved, places)]


def _tie_places(lines, c, a, r, fill, gap=0.0, rows=None, closed=False, on_lock=False):
    """where root-first `lines` (every point at least the opening's radius `r` from the tie's centre `c`) pass the
    tie's plane, as offsets from `c` in it, and what was measured: a dict with 'section' (how far from the tie the
    cross-section was taken), 'last' (how far the last line begins), 'apart' (the lines whose places moved after
    the section gave them: set apart, or drawn in with the rest; indices) and 'drawn_in' (the share every place was
    drawn in by to stay within `fill` of the opening; 1.0 when none was).
    The lock's cross-section is taken where the last line begins, so every line has a place in it, scaled down to
    fill `fill` of the opening (never enlarged). Where a line ends before that (lines that each end at their own
    lock's tip, a tail cut into several locks) it has no place there, and the places come from _tie_relay()
    instead: each line read where it is under way, from the section where most are ('section'), and 'relayed'
    lists the lines read elsewhere (1.2.164). Such lines share the opening with other locks: their gap is then
    no more than TIE_PACK of the room each line has in it, and after each row is set apart, places of different
    rows (or of a row that folds) still nearer than the gap are set apart in the plane (_tie_apart()). The same
    is done for any `rows` given more than one. Otherwise two places give the section no shape (1.2.159):
    - Where the lock tapers before that (a trace that begins beside its point), that section is the point's.
      Before 1.2.159 every line passed the tie within the point's width, and lines that met there got one root.
      Where the section there is narrower than TIE_SHRUNK of the widest the lock has between its first beginning
      and its last (each read across the lines begun by then), it is taken back where the lock is still that wide,
      the furthest such place. A line that begins past there keeps the place it has in the section where it
      begins, as a share of that section's width, at this one's width; one that begins where the lock has no width
      at all takes a place between its neighbours in its row (_tie_fill()).
    - Where the lines begin together, in one point or nearly, and fan out after (traces that stop on one corner),
      the section where they begin has no width: every place was the opening's middle, and every root one spot.
      Where it is narrower than TIE_SHRUNK of the widest the lock gets within one opening's radius past there (or
      further, doubling, until the lines come apart), it is taken on down the lock, at the nearest place where it
      is that wide.
    With `gap` over 0, places that still crowd (traces that run together there) are set `gap` apart in each row of
    `rows` (lists of indices in order across; default all the lines in order; with `closed` a ring), the way the
    lines lie apart over TIE_TRAIL sections in this frame: back towards the first beginning, or, where the section
    was taken near it or past the last beginning, on down the lock (spread_roots()). With `on_lock` the gap is
    measured on the lock and shrinks with the cross-section into the opening (flow_group's default, a quarter of the
    spacing the lines were traced at). Places that have their room stay where they are. An open row's gap is no
    more than its share of the opening's width. A ring whose round is shorter than its lines times the gap (a thin
    lock, or lines that have only begun to fan out) is first opened out about its middle, as far as `fill` of the
    opening allows, and its gap is then no more than the ring has room for. When the places set apart reach past
    `fill` of the opening, every place is drawn in by the same share ('drawn_in') and listed. 'relayed': the
    lines read away from the base (_tie_relay(); [] when every line is under way where the section is taken)."""
    n = len(lines)
    first = [(l[0] - c).length for l in lines]
    last, low = max(first), min(first)
    order = [list(range(n))] if rows is None else [list(w) for w in rows]

    def width(rad):
        got = _tie_section(lines, c, a, rad)[0]
        return max(e.length for e in got.values()) if len(got) >= 2 else 0.0

    def edge(wide, narrow, need):
        """between radius `wide` (the lock at least `need` wide) and `narrow` (under it), the place where its width
        reaches `need`, on the wide side"""
        for _ in range(TIE_HALVINGS):
            mid = 0.5 * (wide + narrow)
            if width(mid) >= need:
                wide = mid
            else:
                narrow = mid
        return wide

    at = last
    got, frame = _tie_section(lines, c, a, last)
    widest = max(e.length for e in got.values()) if len(got) >= 2 else 0.0
    if n >= 3 and last - low > 1e-6:                                # tapered before the last beginning: back up the lock
        radii = [low + (last - low) * k / TIE_SECTIONS for k in range(TIE_SECTIONS)]
        widths = [width(x) for x in radii]
        need = TIE_SHRUNK * max(widths + [widest])
        if widest < need:
            k = max(k for k, w in enumerate(widths) if w >= need)
            at = edge(radii[k], radii[k + 1] if k + 1 < len(radii) else last, need)
            got, frame = _tie_section(lines, c, a, at)
            span = max(e.length for e in got.values()) if len(got) >= 2 else 0.0
            for i in range(n):
                if i in got:
                    continue
                own = _tie_section(lines, c, a, first[i])[0]
                size = max(e.length for e in own.values()) if len(own) >= 2 else 0.0
                if size > 1e-9:
                    got[i] = own[i] * (span / size)
            _tie_fill(got, order, closed)
            for i in range(n):                                      # (in no row, or a row with no place: the middle)
                got.setdefault(i, Vector())
    if at == last and n >= 2:                                       # not fanned out yet: on down the lock
        reach = min(max((p - c).length for p in l) for l in lines)  # (as far as every line goes)
        stretch, widths = r, []
        while reach - last > 1e-6:
            end = min(last + stretch, reach)
            radii = [last + (end - last) * k / TIE_SECTIONS for k in range(1, TIE_SECTIONS + 1)]
            widths = [width(x) for x in radii]
            if max(widths) > 1e-9 or end >= reach:
                break
            stretch *= 2
        if widths and widest < TIE_SHRUNK * max(widths):
            need = TIE_SHRUNK * max(widths)
            k = next(k for k, w in enumerate(widths) if w >= need)
            at = edge(radii[k], radii[k - 1] if k else last, need)
            got, frame = _tie_section(lines, c, a, at)
    ends = [max((p - c).length for p in l) for l in lines]          # how far from the tie each line reaches
    present = None
    relayed = []
    if n >= 3 and min(ends) < at - 1e-6:                            # a line ends before the section: it is not there (1.2.164)
        got, frame, at, relayed = _tie_relay(lines, c, a, r, first, ends)
        present = lambda rad: [i for i in range(n) if first[i] <= rad + 1e-9 and ends[i] >= rad - 1e-9]
    widest = max(e.length for e in got.values()) if got else 0.0
    scale = min(1.0, fill * r / widest) if widest > 1e-9 else 1.0
    given = [got[i] * scale for i in range(n)]
    places = list(given)
    drawn = 1.0
    if on_lock:
        gap *= scale
    room = fill * r
    if relayed:                                     # several locks share the opening: as much room as they have
        gap = min(gap, TIE_PACK * math.sqrt(math.pi * room * room / n))
    if gap > 0 and n >= 2:
        # each line's places along the lock, in this frame: lines that meet here come apart there
        if at <= last and at - low > r:
            trail = [at - (at - low) * k / TIE_TRAIL for k in range(1, TIE_TRAIL + 1)]
        else:                                                       # (they begin together: on down the lock)
            trail = [at + 10 * r * k / TIE_TRAIL for k in range(1, TIE_TRAIL + 1)]
        trails = [[p] for p in places]
        for rad in trail:
            there = _tie_section(lines, c, a, rad, frame, None if present is None else present(rad))[0]
            for i, t in enumerate(trails):
                t.append(there[i] * scale if i in there else t[-1])
        moved = False
        for row in order:
            if len(row) < 2:
                continue
            ring = closed and len(row) >= 3
            g = gap if ring else min(gap, 2 * room / (len(row) - 1))
            if ring:                                                # a ring too small for the gap: opened out about its middle first
                mid = sum((places[i] for i in row), Vector()) / len(row)
                perimeter = sum((places[i] - places[j]).length for i, j in zip(row, row[1:] + row[:1]))
                far = max((places[i] - mid).length for i in row)
                if 1e-9 < perimeter < len(row) * g and far > 1e-9:
                    grow = min(len(row) * g / perimeter, max(1.0, (room - mid.length) / far))
                    for i in row:
                        trails[i] = [mid + (p - mid) * grow for p in trails[i]]
            new = [trails[i] for i in row]
            for _ in range(ROOT_ROUNDS):                            # (a crowded ring can take more rounds than one call has)
                new, did = spread_roots(new, g, ring)
                steps = zip(new, new[1:] + new[:1]) if ring else zip(new, new[1:])
                if not did or min((p[0] - q[0]).length for p, q in steps) >= g * (1 - 1e-6):
                    break
            for i, l in zip(row, new):
                if (l[0] - places[i]).length > 0:
                    places[i] = l[0] - a * l[0].dot(a)
                    moved = True
        out = max(p.length for p in places)
        if moved and out > room * (1 + 1e-6):                      # (mathutils keeps single precision)
            drawn = room / out
            places = [p * drawn for p in places]
        if relayed or len(order) > 1:              # rows that share the opening: apart from each other too
            places = _tie_apart(places, a, gap * drawn, room)
    apart = [i for i in range(n) if (places[i] - given[i]).length > 0]
    return places, dict(section=at, last=last, apart=apart, drawn_in=drawn, relayed=relayed)


def _tie_guides(lines, c, turn):
    """for hair that hangs from a tie at `c`, the lines that begin part-way down their lock, beside a line that
    began before them (1.2.116): {line: (guide, segment, share)}, the guide's point nearest the line's beginning
    lying that share along that segment of the guide; and the lines in the order they begin, nearest the tie
    first, so a guide comes before the lines that follow it. `lines` are root first.
    A line follows a guide when the guide begins nearer the tie and has run further by its point nearest the
    line's beginning than that point lies from the beginning, and further than `turn` (the length a line takes
    to turn out of the tie, where there is no lock to follow yet): the lock is under way there and the line
    begins inside it. Of such lines the guide is the one that passes nearest. Lines that begin together (each
    less far along the next than they lie apart) follow nobody, so a lock whose lines all begin at the tie is as
    it was, and a guide can itself follow a line that began before it."""
    n = len(lines)
    P = [np.array([tuple(p) for p in l], float).reshape(-1, 3) for l in lines]
    first = np.stack([p[0] for p in P])
    order = np.argsort(np.linalg.norm(first - np.array(tuple(c), float), axis=1), kind='stable')
    rank = np.empty(n, int)
    rank[order] = np.arange(n)
    rows = np.arange(n)
    gap, seg_k, seg_t = np.full((n, n), np.inf), np.zeros((n, n), int), np.zeros((n, n))
    for j, p in enumerate(P):
        if len(p) < 2:
            continue
        a, d = p[:-1], np.diff(p, axis=0)
        dd = (d * d).sum(1)
        seg = np.sqrt(dd)
        at = np.concatenate(([0.0], np.cumsum(seg)[:-1]))
        t = np.clip(((first[:, None] - a[None]) * d[None]).sum(2) / np.maximum(dd, 1e-18), 0.0, 1.0)
        off = np.linalg.norm(a[None] + t[..., None] * d[None] - first[:, None], axis=2)
        k = off.argmin(1)
        ran = at[k] + t[rows, k] * seg[k]
        ok = (rank[j] < rank) & (ran > np.maximum(off[rows, k], turn))
        gap[ok, j], seg_k[:, j], seg_t[:, j] = off[rows, k][ok], k, t[rows, k]
    guides = {}
    for i in range(n):
        j = int(gap[i].argmin())
        if gap[i, j] < np.inf:
            guides[i] = (j, int(seg_k[i, j]), float(seg_t[i, j]))
    return guides, [int(i) for i in order]


def through_tie(lines, tie, surface, fill=TIE_FILL, head=None, clearance=TIE_CLEAR, report=None, gap=0.0, rows=None,
                closed=False, gap_on_lock=False, keep_points=False):
    """hair that hangs from a tie rooted on the scalp: each root-first line gets a root on `surface` (the hair cap,
    or the head) under the tie and a point inside the tie's opening, ahead of its own points. A lock traced off a
    reference starts where its hair comes out of the elastic, in mid-air, and hair grows only from the cap; a root
    dropped straight under each line would take the hair through the elastic's band instead of its hole.
    The lines keep their places round the lock: its cross-section where the last of them has left the tie (across the
    way the lock runs there), turned onto the tie's plane, centred and scaled to fill `fill` of the opening (never
    enlarged), is where they pass the tie, and the same offsets laid on the surface under it are their roots. So walls
    between neighbours don't cross on the way down and no two roots coincide. Points inside the opening go: the new
    ones replace them. Long spans follow the line's spacing, with shorter steps through the turn at the tie.
    From the opening a line leaves along the hole and turns for its first point. With `head` (the head mesh itself, not
    its cap) that way goes round the head, `clearance` off its skin (1.2.94): a pigtail's lock that shows only below
    the ear starts a hand's width down the side of the head, and the straight way there ran through the skull.
    A line that begins part-way down its lock, beside a line that began before it (_tie_guides()), goes down the
    lock with that line (1.2.116): its way is the guide's course from the opening to the guide's point nearest the
    line's beginning, shifted. The shift eases from the line's own place in the opening to its own beginning, so
    it leaves the opening as the guide does and arrives running the way the guide runs there. Before, its way was
    one span from the opening to its beginning, through whatever lay between: across the inside of a curved tail,
    or the air between a tail and its flick. It keeps `clearance` off `head` where the head stands in its way
    (_in_the_way(): skin it comes nearer than that, or goes in through on its way from the guide; 1.2.120), and
    is otherwise exactly the guide's course and the shift. Towards the line's own beginning a lift falls off, by
    TIE_SINK of the run left at most: a line that begins nearer the skin than `clearance`, or under it, is come
    down to over the last of the way, not stepped down to. Points that land nearer each other than TIE_TWIN of
    the way's step are one point. A way that all the same has a kink its guide has not is not made:
    the line goes from the opening straight to its beginning, as every line did before 1.2.116, and Leave Out
    Stubs measures that curve. (A kink: a doubled point, _doubled(), or a turn of more than TIE_KINK degrees that
    is more than TIE_SAME sharper than the guide's sharpest, _sharpest().)
    A way arrives running the way its line runs on, and a line's first points that lie off its run are left
    out (1.2.124). A trace often begins with a step across its lock: on hair15 a line's first segment, 9 mm long,
    lay 51 degrees off its next. The way eased into that segment and the line turned back at its second point: an
    S of over 100 degrees, 9 cm from the tie, and the six lines that followed that curve copied it. No single
    turn was over TIE_KINK, so nothing was reported. Three things mend it, for lines that begin further from the
    tie than TIE_EASED radii of its opening (nearer, a line is in the turn out of the tie and stays as traced):
    - _hook(): up to TIE_HOOK_POINTS first points that lie more than TIE_HOOK degrees off the way the line runs
      on, where the line does run on after them, are left out of the curve, and the way goes to the point after
      them. A line that goes on turning (a curl) has no hook and stays whole; nothing is taken from a tip.
    - A free way (_way()) arrives along the line's first segment as before. Where that segment lies more than
      TIE_SAME degrees off the way the line runs on after it, and the line does run on (a first step off the
      line, not a curl), it arrives along the line's run over TIE_RUN radii from its first point (_run()):
      between the two, so the curve turns half as far into the step and back.
    - A way down the lock arrives as its guide runs. Where the line begins running more than TIE_SAME degrees
      another way than its guide runs there, the line's run is continued backwards by TIE_RUN radii and the way
      goes down the lock to there, then along the run, the turn between rounded (led(); only where that point
      is past the turn out of the tie too). Before, such a way turned into the line at its first point, and
      where the guide's own line had a corner just before, it copied the corner and turned back. If the way so
      led has a kink, the way as before is taken, and failing that the straight one.
    `report`, a dict, gets 'kinks': the lines (indices) whose curve has a doubled point or a sharp turn on its
    way from the tie to the line's own first point, that point included, or that swings there: turns one way
    and back by more than TIE_KINK degrees in all within twice TIE_RUN radii (_swing(); for a line that
    follows a guide, more than TIE_SAME over what the guide's own curve swings up to there, which is the
    lock's shape). 'straight': the lines that have a guide and went straight for that reason. 'hooks': the
    lines whose first points were left out as a hook; the curves returned for them end in the rest of the line.
    Its root and its place in the opening are its own, measured as for every line, and no other line's way
    changes.
    The places in the opening come from _tie_places() (1.2.159). The cross-section is measured where the last
    line of all begins, unless the lock has tapered there to under TIE_SHRUNK of its widest: then it is measured
    back where it is still that wide, and a line that begins past there keeps its share of the section where it
    begins (one that begins where the lock has no width takes a place between its neighbours in order). Where the
    lines begin together and fan out after, it is measured on down the lock where they have come apart. Before, a
    piece near a lock's tip put every line through the tie within the tip's width, and lines that began in one
    point all passed through the opening's middle: their roots were one spot, and a closed lock converted to
    nothing. (Measured where the last of the lines that follow nobody begins, a lock traced off a sculpt had more
    roots in one point, not fewer: its lines begin in a few points beside the tie.) With `gap` over 0, places
    that still crowd are set `gap` apart along each row of `rows` (lists of indices in order across; default all
    the lines in the order given; with `closed` a ring): lines that run together there, set apart the way they
    lie apart along the lock (with `gap_on_lock` the gap is measured on the lock and shrinks into the opening
    with the cross-section). Places with room stay where they are, unless the places set apart reach past `fill`
    of the opening: then every place is drawn in by one share. `report` also gets 'section' (how far from the
    tie the cross-section was measured), 'last' (how far the last line begins), 'apart' (the lines whose places
    moved after the section gave them: set apart, or drawn in with the rest) and 'drawn_in' (that share; 1.0
    when nothing was drawn in).
    Where lines end before the last one begins (a tail cut into several locks, each traced to its own tip), the
    places are relayed along the tail instead (1.2.164, _tie_relay()): 'section' is then where most lines are
    under way and 'relayed' lists the lines read elsewhere. With `gap`, such places, and those of different rows,
    are also set apart from each other in the plane (_tie_apart()).
    Near the tie (1.2.164): a line whose first point lies within TIE_NEAR radii of its place in the opening gets
    one curve from there (_way(), _ease_in(), _hermite()): out along the hole and into the line's own way, bent
    as evenly as a cubic with a straight lead can be, clear of the band of a mesh tie (_tie_band()), and over the
    head `clearance` off where the head is in its way. It does not follow a guide down the lock: within that
    distance there is no lock to follow yet. A way drawn taut over the head eases into its line over its last
    stretch the same way. Each is taken only where it turns less than the way as before. Before, a plume traced
    from right beside its elastic met its trace at 90 to 136 degrees, and 'kinks' did not list it: sharp turns
    were looked for only past TIE_EASED radii. The join itself, the way as it arrives against the line's first
    step, is now read however near the tie, and a line that turns there more than TIE_KINK degrees is listed.
    Two things above take traced points out of a curve: the points inside the opening, and a hook. `report` says
    which lines lost points and how many (1.2.168): 'opening', the lines with traced points inside the opening's
    radius, and 'dropped', [(line, points left out), ...] for every line that lost any.
    keep_points (1.2.168, off by default): every traced point stays in its curve, in order, and the curve ends in
    the whole line as given. The places in the opening and the roots are the ones the default gives (measured on
    the lines without their points inside the opening), so only the way from the opening to each line changes:
    it goes to the line's own first point, inside the opening or not, and a hook stays. Nothing that was left out
    goes unsaid: 'hooks' is then empty and 'hooks_kept' lists the lines whose first points are a hook (the lines
    the default would have cut), 'opening' the lines whose points inside the opening were kept, and 'dropped' is
    empty. 'band' lists the lines with a traced point in the band of a mesh tie (with a quarter of the cord's
    radius round it), as given: a trace that starts on the band. 'kinks' reads every join as before; a join
    into a kept hook or into a point beside the band can turn sharply there, and is listed when it turns more
    than TIE_KINK degrees. From 1.2.178 a sharp approach gets another try with keep_points. Only generated
    points past the turn out of the opening may move. 'eased' lists the approaches that passed the same checks
    after rounding; without keep_points it is empty. Look at the lines still in 'kinks' before growing them."""
    c, a, r, foot = tie_frame(tie, surface)
    band = _tie_band(tie, c, a, r)
    kept, whole, opened = [], [], []
    for n, l in enumerate(lines):
        l = [Vector(p) for p in l]
        k = 0
        while k < len(l) - 1 and (l[k] - c).length < r:
            k += 1
        kept.append(l[k:])
        whole.append(l)
        if k:
            opened.append(n)
    if not kept:
        return []
    places, measured = _tie_places(kept, c, a, r, fill, gap, rows, closed, gap_on_lock)

    def span(p, q, step):
        """the points after p on the straight way to q, q among them, at most `step` apart"""
        n = max(1, int(math.ceil((q - p).length / step - 1e-6)))
        return [p.lerp(q, i / n) for i in range(1, n + 1)]

    lift = _in_the_way(head, clearance)

    reach = TIE_RUN * r
    routed = whole if keep_points else kept                         # (1.2.168: the places as above, the ways to every point)
    beyond = [(l[0] - c).length > TIE_EASED * r for l in routed]   # past the turn out of the tie: nearer, a line is as traced
    clear = [(l[0] - c).length > TIE_EASED * r + reach for l in routed]    # and a run continued back from it is past it too
    hooks, hooked = [], []
    for i, l in enumerate(kept):                                    # (after the cross-section: every line keeps its place in it)
        hook = _hook(l, reach) if (l[0] - c).length > TIE_EASED * r else 0
        if hook:
            hooked.append(i)
            if not keep_points:
                kept[i] = l[hook:]
                hooks.append(i)
    if keep_points:
        kept = whole
    dropped = [(i, len(w) - len(l)) for i, (w, l) in enumerate(zip(whole, kept)) if len(w) > len(l)]
    in_band = []
    keep_out = _clear_of(band)
    if keep_out is not None:
        in_band = [i for i, l in enumerate(kept) if not keep_out(np.array([tuple(p) for p in l], float))]

    def heading(i):
        """the way line i runs at its first point, for its way to arrive along: its first segment. Past the turn
        out of the tie, where that segment lies more than TIE_SAME off the way the line runs on after it and the
        line does run on (its second segment within TIE_SAME of the run after that: a first step off the line
        that is no hook, or too long to leave out), its run over `reach` from the first point: the way then
        comes in between the two, and the curve turns half as far into the first step and back. A line that
        goes on turning curves from its first point, and its first segment is the way it runs there"""
        l = kept[i]
        if len(l) < 2:
            return None
        first = l[1] - l[0]
        if (not beyond[i] or len(l) < 3 or _off_run(l, 1, reach) <= TIE_SAME
                or _off_run(l, 2, reach) > TIE_SAME):
            return first
        run = _run(l, 0, reach)
        return run if run.length > DUP else first

    def direct(i, inside, step):
        """the points from the opening straight to line i's own first point, that point among them, and the
        smallest step meant on that way"""
        l = kept[i]
        if (l[0] - inside).length <= DUP:
            return [], step
        leave = min(r, 0.5 * (l[0] - inside).length)
        # A sparse stroke can step past the whole turn or go straight through the band.
        # Resolve the turn at the scale of the opening. Keep the traced points beyond it.
        step = min(step, max(0.0005, leave / 3), 0.005)
        return (_way(inside, l[0], a, leave, step, head, clearance, heading(i), lift, band)
                or span(inside, l[0], step)), step

    def led(i, course, inside, twin, step):
        """a way down the lock for line i that arrives along the line's own run (1.2.124): the points between
        `inside`, its place in the opening, and its first point; None where there is none. `course` is the
        guide's, from the opening to its point nearest the line's beginning.
        The line's run is continued backwards from its first point by `reach`, and the way goes down the lock to
        there as it would to a line that began there: the guide's course up to its point nearest that, shifted.
        The turn onto the line's run is rounded over half of `reach` either side."""
        l, way = kept[i], heading(i)
        if way is None or way.length <= DUP:
            return None
        way = way.normalized()
        knee = l[0] - way * reach
        best = None
        for m, (p, q) in enumerate(zip(course, course[1:])):
            d = q - p
            t = max(0.0, min(1.0, (knee - p).dot(d) / max(d.length_squared, 1e-18)))
            off = (p + d * t - knee).length
            if best is None or off < best[0]:
                best = (off, m, p + d * t)
        if best is None:
            return None
        _off, m, beside = best
        cut = course[:m + 1]
        if (beside - cut[-1]).length > DUP:
            cut = cut + [beside]
        if len(cut) < 2:
            return None
        ran = [0.0]
        for p, q in zip(cut, cut[1:]):
            ran.append(ran[-1] + (q - p).length)
        first, last = inside - cut[0], knee - beside
        pts, came = [inside], [cut[0]]                              # the way so far, and for each point where it came from
        for g, at in zip(cut[1:-1], ran[1:-1]):
            f = at / max(ran[-1], 1e-12)
            pts.append(g + first.lerp(last, f * f * (3 - 2 * f)))
            came.append(g)
        pts.append(knee)
        came.append(beside)
        # round the turn at the knee: from half a reach before it to half a reach past it, one arc
        back = [0.0]
        for p, q in zip(pts[::-1], pts[-2::-1]):
            back.append(back[-1] + (q - p).length)
        half = min(0.5 * reach, 0.5 * back[-1])
        n = len(pts) - 1                                            # (the knee)
        k = n
        while k > 0 and back[n - k + 1] < half:
            k -= 1                                                  # pts[k - 1] is the last point further back than `half`
        if k < 1:
            return None
        span_ = back[n - k + 1] - back[n - k]
        start = pts[k].lerp(pts[k - 1], (half - back[n - k]) / max(span_, 1e-12))
        stop = knee + way * half
        del pts[k:], came[k:]
        steps = max(2, int(math.ceil(2 * half / step - 1e-6)))
        for s in range(steps + 1):
            u = s / steps
            pts.append(start.lerp(knee, u).lerp(knee.lerp(stop, u), u))
            came.append(pts[-2])
        steps = max(1, int(math.ceil((reach - half) / step - 1e-6)))
        for s in range(1, steps):
            pts.append(stop.lerp(l[0], s / steps))
            came.append(pts[-2])
        left = [0.0]                                                # how far each point has to go to the line's beginning
        for p, q in zip((pts + [l[0]])[::-1], pts[::-1]):
            left.append(left[-1] + (q - p).length)
        left = left[:0:-1]
        out_ = []
        for x, g, far_ in zip(pts[1:], came[1:], left[1:]):
            up = lift(x, g)[0] - x
            far_ *= TIE_SINK                                        # (the line's own beginning is not lifted: down to it)
            if up.length > far_:
                up *= far_ / up.length
            x = x + up
            if (x - (out_[-1] if out_ else inside)).length >= twin:
                out_.append(x)
        while out_ and (out_[-1] - l[0]).length < twin:
            out_.pop()
        return out_

    guides, order = _tie_guides(kept, c, 2 * r)                     # (a way turns for its line within twice the opening's radius)
    out, opening = [None] * len(kept), [0] * len(kept)             # opening[i]: which point of out[i] lies in the opening
    least, kinks, straight = [0.0] * len(kept), [], []             # least[i]: the smallest step meant on line i's way
    like = [0.0] * len(kept)                                        # like[i]: how far the course line i follows swings itself
    for i in order:
        l, e = kept[i], places[i]
        root, _n = _surface(surface, foot + e)
        inside = c + e
        seg = [(q - p).length for p, q in zip(l, l[1:])]
        step = max(float(np.median(seg)) if seg else 0.0, 0.002)
        new = [root] + span(root, inside, step)
        opening[i] = len(new) - 1
        if i in guides and (l[0] - inside).length >= TIE_NEAR * r:     # (nearer, in the turn out of the tie: one curve, _way())
            j, k, t = guides[i]
            mine = len(out[j]) - len(kept[j]) + k + 1               # the guide's points up to where the line begins beside it
            course = out[j][opening[j]:mine]
            beside = kept[j][k].lerp(kept[j][k + 1], t)
            if (beside - course[-1]).length > DUP:
                course = course + [beside]
            ran = [0.0]
            for p, q in zip(course, course[1:]):
                ran.append(ran[-1] + (q - p).length)
            first, last = inside - course[0], l[0] - beside
            least[i] = min(step, least[j])
            twin = TIE_TWIN * least[i]
            way = []
            for g, at in zip(course[1:-1], ran[1:-1]):
                f = at / max(ran[-1], 1e-12)
                x = g + first.lerp(last, f * f * (3 - 2 * f))
                up = lift(x, g)[0] - x
                far = TIE_SINK * (ran[-1] - at)                     # (the line's own beginning is not lifted: down to it)
                if up.length > far:
                    up *= far / up.length
                x = x + up
                if (x - (way[-1] if way else inside)).length >= twin:
                    way.append(x)
            while way and (way[-1] - l[0]).length < twin:
                way.pop()
            ways = [way]
            runs = heading(i)
            if clear[i] and runs is not None and runs.length > DUP:
                # where the line begins running another way than its guide runs there, that way would turn into
                # it at its first point: first the way led up to it along its run
                there = kept[j][k + 1] - kept[j][k]
                if there.length > DUP and math.degrees(there.angle(runs)) > TIE_SAME:
                    other = led(i, course, inside, twin, min(step, least[j]))
                    if other is not None:
                        ways.insert(0, other)
            limit = _sharpest(out[j], opening[j], mine - 1, TIE_EASED * r, step) + TIE_SAME
            like[i] = _swing(out[j], opening[j], mine - 1, TIE_EASED * r, reach)
            for way in ways:
                made = new + way + l
                end = len(new) + len(way)
                sharp = _sharpest(made, opening[i], end, TIE_EASED * r, step)
                if not _doubled(made, opening[i], end, twin) and (sharp <= TIE_KINK or sharp <= limit):
                    out[i] = made
                    break
            if out[i] is not None:
                continue
            straight.append(i)                                      # no sound way down the lock: as before 1.2.116
            like[i] = 0.0
        way, least[i] = direct(i, inside, step)
        if keep_points and not way:                                 # (its first point is its place in the opening: that point)
            out[i] = new[:-1] + l
        else:
            out[i] = new + way + l[1:]
    # Only after every line has followed its guide. Rounding one approach must not move a sound neighbour.
    eased = []
    for i, l in enumerate(out):
        end = len(l) - len(kept[i])
        twin = TIE_TWIN * least[i]
        limit = max(TIE_KINK, like[i] + TIE_SAME)
        if not _tie_kink(l, opening[i], end, r, twin, limit):
            continue
        if keep_points:
            trial = _round_tie_way(l, opening[i], end, r, twin, limit, lift, keep_out)
            if trial is not None:
                out[i] = trial
                eased.append(i)
                continue
        kinks.append(i)
    if report is not None:
        report.update(kinks=kinks, eased=eased, straight=sorted(straight), hooks=hooks, **measured)
        report.update(hooks_kept=hooked if keep_points else [], opening=opened, dropped=dropped, band=in_band)
    return out


def _tie_kink(line, start, end, r, twin, limit):
    """The same checks before and after easing. A guide's own swing sets the limit for a follower."""
    return (_doubled(line, start, end, twin) or _sharpest(line, start, end, TIE_EASED * r) > TIE_KINK
            or _sharpest(line, max(start, end - 1), end, 0.0, None, True) > TIE_KINK
            or _swing(line, start, end, TIE_EASED * r, TIE_RUN * r) > limit)


def _round_tie_way(line, start, end, r, twin, limit, lift, keep_out):
    """Round only the generated part of a flagged way (1.2.178). A follower can copy a guide's sharp
    join or even its hook well before reaching its own trace. On the follower those points are free.
    Hold the first two radii out of the hole and every traced sample, including the first. Try the
    smallest neighbourhood first, by distance along the way so a sparse step has the same weight as
    several fine ones. Keep the same number of points and move none further than half a radius. A point
    that would come nearer the head than the clearance is set back off it, to the clearance or to where it
    lay (a way comes down to a line that begins under the skin). None when no width passes every check."""
    if end <= start + 1 or end + 1 >= len(line):
        return None
    trace = line[end + 1] - line[end]
    if trace.length <= DUP:
        return None
    P = np.array([tuple(p) for p in line[start:end + 1]], float)
    at = np.r_[0., np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    free = np.maximum(0., at - 2 * r)
    if free[-2] <= DUP:
        return None
    left = at[-1] - at
    sharp_join = _sharpest(line, end - 1, end, 0., None, True) > TIE_KINK
    first = int(np.searchsorted(free, 0., side='right'))
    short = {}                                                      # how far each point lay short of the clearance
    for width in (.25 * r, .5 * r, r, 2 * r):
        Q = P.copy()
        for radius in (.25 * width, .5 * width, width):
            # Symmetric averages. Reflect through the join so the end stays fixed and its tangent can turn.
            h = np.minimum(free, radius)
            past = h > left
            for k in range(3):
                before = np.interp(at - h, at, Q[:, k])
                after = np.interp(at[-1] - np.abs(left - h), at, Q[:, k])
                after[past] = 2 * P[-1, k] - after[past]
                Q[:, k] = .5 * Q[:, k] + .25 * (before + after)
        if sharp_join:
            # Aim partway along the first step. Following a hook all the way can make a new S.
            u = np.maximum(0., 1. - left / min(width, free[-1]))
            along = P[-1] - np.outer(left, tuple(trace.normalized()))
            Q += (along - Q) * (.5 * u * u * (3 - 2 * u))[:, None]
        move = Q - P
        size = np.linalg.norm(move, axis=1)
        Q = P + move * np.minimum(1., .5 * r / np.maximum(size, 1e-12))[:, None]
        trial = line.copy()
        changed = [k for k in range(first, len(Q) - 1) if size[k] > 1e-6]
        if not changed:
            continue
        for k in changed:
            x, was = Vector(Q[k]), line[start + k]
            up = lift(x, was)[0] - x
            if up.length > 1e-9:                                    # (nearer the head than it lay: back off by as much)
                if k not in short:
                    short[k] = (lift(was)[0] - was).length
                if up.length > short[k]:
                    x = x + up * (1 - short[k] / up.length)
            trial[start + k] = x
        if (_bends(trial[start + first - 1:end + 1], trace) > TIE_KINK
                or _tie_kink(trial, start, end, r, max(twin, DUP), limit)):
            continue
        X = np.array([tuple(trial[start + k]) for k in changed], float)
        if np.linalg.norm(X - P[changed], axis=1).max() > .5 * r + 1e-6:
            continue
        if keep_out is not None and not keep_out(X):
            continue
        # A way may already lie nearer the head than the clearance, where its line begins under the skin.
        if any((lift(trial[start + k], line[start + k])[0] - trial[start + k]).length > short.get(k, 0.) + 2e-5
               for k in changed):
            continue
        return trial
    return None


def _run(l, k, reach):
    """the way root-first line l runs on from its point k (1.2.124): the vector from that point to the line's
    point `reach` further along it, or to its end where the line is shorter. Read over a stretch, the trace's
    first step does not speak for the line: a trace often begins with a step across its lock."""
    left = reach
    for p, q in zip(l[k:], l[k + 1:]):
        d = (q - p).length
        if left <= d and d > 1e-12:
            return p.lerp(q, left / d) - l[k]
        left -= d
    return l[-1] - l[k]


def _off_run(l, k, reach):
    """how far, in degrees, the segment that ends at point k of root-first line l lies off the way the line runs
    on from that point (1.2.124), read over half of `reach` (_run(); the stretch _swing() reads a direction
    over). 0.0 where the line does not run on from there."""
    step, run = l[k] - l[k - 1], _run(l, k, reach / 2)
    return math.degrees(step.angle(run)) if step.length > DUP and run.length > DUP else 0.0


def _hook(l, reach):
    """how many of root-first line l's first points are a hook (1.2.124): 0, or up to TIE_HOOK_POINTS. A trace
    often begins with a step across its lock before it turns to run down it. A curve through those points
    swings out to them and back.
    Point k - 1 lies off the line's run when the segment from it to point k lies more than TIE_HOOK degrees off
    the way the line runs on from point k (_off_run()). The hook is the first points that do, when the line runs on
    from the point after them: that point's own segment lies within TIE_HOOK of the run after it. A line that
    is still off its run after TIE_HOOK_POINTS points curves there (a curl, a flick): it has no hook and stays
    whole. Nor is it a hook when those points take up more than TIE_HOOK_SHARE of the line's length, or more
    than `reach`. Nothing is ever taken from a line's tip."""
    length = sum((q - p).length for p, q in zip(l, l[1:]))
    gone = 0.0
    for k in range(1, TIE_HOOK_POINTS + 2):
        if k >= len(l) - 1 or _off_run(l, k, reach) <= TIE_HOOK:
            return k - 1 if k < len(l) - 1 and gone <= min(reach, TIE_HOOK_SHARE * length) else 0
        gone += (l[k] - l[k - 1]).length
    return 0


def _swing(line, start, end, turn, reach):
    """the most the way of a curve through a tie turns one way and back (1.2.124), in degrees: an S, which no
    single turn shows. `line` is the curve, its point `start` the one in the tie's opening and its point `end`
    the traced line's own first point.
    The way the curve runs is read over half of `reach` ahead of a place, every eighth of `reach` along it. For
    three places one after the other, no further apart than twice `reach`, the turn from the first to the
    second and the turn from the second to the third are added and the turn from the first to the third is
    taken off: an arc gives 0, and a curve that swings 30 degrees out and 30 back gives 60. The worst of them
    counts. Read over a stretch, the fine steps of a way that slides over a faceted head are not a swing, and
    nothing adds up along the curve.
    The first place lies further along than `turn` from the opening (hair turns out of an elastic and into a
    lock that begins beside it within that, by design: _way()), the second no further than the line's own first
    point, and the third within `reach` past that point. So a way that turns into a line's first step and the
    line then turns back is seen, and turns of the traced line alone, past its first step, are its own. 0.0
    where the way is too short for three such places."""
    end = min(end, len(line) - 1)
    if end <= start or reach <= DUP:
        return 0.0
    P = np.array([tuple(p) for p in line[start:]], float)
    at = np.concatenate(([0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))))
    over, step = reach / 2, reach / 8
    join = at[end - start]
    last = min(join + reach, at[-1]) - over                         # the last place a direction is read from
    if last - turn < 2 * step:
        return 0.0
    s = np.arange(turn, last + 1e-9, step)
    here = np.stack([np.interp(s, at, P[:, k]) for k in range(3)], 1)
    there = np.stack([np.interp(s + over, at, P[:, k]) for k in range(3)], 1)
    d = there - here
    d /= np.maximum(np.linalg.norm(d, axis=1)[:, None], 1e-12)
    angle = np.arccos(np.clip(d @ d.T, -1.0, 1.0))
    n, wide = len(s), 16                                            # (twice `reach`, in steps)
    middle = int(np.searchsorted(s, join + 1e-9)) - 1               # the last place at or before the line's first point
    worst = 0.0
    for i in range(n - 2):
        far = min(i + wide, n - 1)
        for m in range(i + 1, min(far - 1, middle) + 1):
            worst = max(worst, float((angle[i, m] + angle[m, m + 1:far + 1] - angle[i, m + 1:far + 1]).max()))
    return math.degrees(worst)


def _doubled(line, start, end, twin):
    """whether the way of a curve through a tie has a doubled point (1.2.120): a step shorter than `twin` between
    its point `start`, the one in the tie's opening, and its point `end`, the traced line's own first point"""
    return any((q - p).length < twin for p, q in zip(line[start:end], line[start + 1:end + 1]))


def _sharpest(line, start, end, turn, window=None, join=False):
    """the sharpest turn, in degrees, on the way of a curve through a tie (1.2.120): `line` is the curve, its point
    `start` the one in the tie's opening and its point `end` the traced line's own first point. A point's turn is
    the angle between the way the line runs over `window` before it and over `window` after it: measured over a
    stretch, a turn spread over a few short steps counts as the one turn it is. `window`: default the middle step
    of the traced line (2 mm at least). The points looked at lie further along than `turn` and a window from the
    opening (hair turns out of an elastic and into a lock that begins beside it within that, by design: _way()),
    up to `end`. The traced line's own turns past its first point are its own and are not looked at. 0.0 when
    there is no such point. With `join` only the turn at `end` itself is read, however near the opening, between
    the way as it arrives there (over the line's first step, or `window` where that is longer) and the line's first
    step (1.2.164: where a way near the tie meets its line; the line's own turns after are its own)."""
    end = min(end, len(line) - 1)
    if end <= start:
        return 0.0
    at = [0.0]
    for p, q in zip(line, line[1:]):
        at.append(at[-1] + (q - p).length)
    if window is None:
        own = sorted(at[k + 1] - at[k] for k in range(end, len(line) - 1))
        window = max(own[len(own) // 2] if own else 0.0, 0.002)

    def point(s, k):
        """the line's point `s` along it, looking from point k"""
        while k > 0 and at[k] > s:
            k -= 1
        while k < len(line) - 2 and at[k + 1] < s:
            k += 1
        return line[k].lerp(line[k + 1], min(1.0, max(0.0, (s - at[k]) / max(at[k + 1] - at[k], 1e-12))))

    worst = 0.0
    if join:                                                        # the way as it arrives, against the line's first step
        if end + 1 >= len(line):
            return 0.0
        goes = line[end + 1] - line[end]
        came = line[end] - point(max(at[end] - min(window, goes.length), at[start]), end)
        return math.degrees(came.angle(goes)) if came.length > 1e-9 and goes.length > 1e-9 else 0.0
    for k in range(start + 1, end + 1):
        if at[k] - at[start] < turn + window or at[k] + 1e-9 >= at[-1]:
            continue
        came = line[k] - point(at[k] - window, k)
        goes = point(min(at[k] + window, at[-1]), k) - line[k]
        if came.length > 1e-9 and goes.length > 1e-9:
            worst = max(worst, math.degrees(came.angle(goes)))
    return worst


def tie_lengths(lines, tie, surface, head=None, clearance=TIE_CLEAR, fill=TIE_FILL, keep_points=False):
    """what Leave Out Stubs measures for hair that hangs from a tie (1.2.106): the length of the curve through_tie()
    makes of each root-first line, from its root on `surface` under the tie, through the opening and along the way
    to where the trace begins, to the line's tip. A lock that shows on a sculpt in pieces between the locks lying
    over it gives lines that begin at different heights. Their own lengths say nothing about where they end: a short
    line low on the lock reaches its tip, and a piece near the tie ends far above it and stretches the walls beside
    it (leave_out_stubs()), though it can be as long as the lines that run to the tip.
    The lines are taken through the tie as they are, all of them, before any is left out, ordered or placed, so the
    curves made afterwards pass the opening in other spots: their lengths differ from these by less than the
    opening's width. fill and keep_points as through_tie() takes them (1.2.168: the curves flow_group() will make)."""
    return [sum((b - a).length for a, b in zip(l, l[1:])) for l in through_tie(lines, tie, surface, fill, head=head,
                                                                              clearance=clearance,
                                                                              keep_points=keep_points)]


REST_CLEAR = 0.005                                                  # how far off the skin a line that rests on the body lies
REST_TOUCH = 0.9                                                    # nearer the skin than this share of that, a point touches it
REST_STACK = 0.6                                                    # the share of its thickness a lock keeps where it lies on the skin
REST_LANE = 0.01                                                    # a line lands on the lines that pass under it within this far to either side
REST_SAG = 2.0                                                      # hair lying on skin that faces up stays on it while it is no further off than this many steps
REST_EASE = 0.02                                                    # a turn onto the skin or off it is eased over this much of the line, either side
REST_ROUNDS = 10                                                    # rounds of that easing
REST_HEADING = 0.002                                                # an end this far to one side of where the line lands says which way it lies
REST_STUCK = 3                                                      # steps in a row that get nowhere: the line ends there
REST_PILE = 0.5                                                     # lines pile where they come down on the body: this much of their way is down
REST_REACH = 0.03                                                   # Keep Out Of Head's Reach (hair_shapes.keep_out_group): behind the skin within it,
REST_WELD = 1e-5                                                    # that modifier lifts strands to the front. Vertices this near each other are one
REST_STEP = 0.01                                                    # a curve gets an anchor this often from where it meets the body
REST_DIP = 3                                                        # a span the sampled curve dips into the body within, between its two anchors, gets this many anchors at least
REST_DIP_SPAN = 0.001                                               # (a span shorter than this gets none)
REST_PUSH = 0.04                                                    # hair that has to go no further than this is pushed out of the body, its shape kept
REST_SLOPE = 0.3                                                    # to either side of a pushed point the push falls off by this much of how far the hair runs across it
REST_OUT = 1.15                                                     # pushed hair stands this share of the clearance off the skin: laid afterwards, it touches nothing
REST_SETTLE = 24                                                    # rounds of pushing a line out
REST_SAME = 3.0                                                     # a point goes the way the hair next to it is pushed while that is no more than this many times its nearest way out
REST_WALL = 0.2                                                     # a wall brought out of the body stands this share of the clearance off the skin
REST_WALL_ROUNDS = 4                                                # rounds of lifting curves for the walls between them
REST_WALL_MOVED = 0.0001                                            # a round that would move no anchor this far is not made
REST_OVER_ROUNDS = 8                                                # more rounds once a curve has been brought over a thin part: its next wall may want the next curve over
REST_GAIN = 0.3                                                     # pushed hair that comes less than this share of the way it was pushed meets the skin end-on: that push is taken back


def _body(head):
    """mesh object `head` as a body for hair to rest on, in world space: at(x) -> (height, distance, point, normal)
    of x against the nearest skin (the height along that face's normal, negative behind it), and enters(a, d) -> the
    point where the step d from a goes in through the skin from its front and the normal there, else None.
    A bust is cut off under the shoulders and a head at the neck, and through such an opening a line could turn in
    under the skin without crossing it: into the hollow of the bust, and near its edge to where Keep Out Of Head
    lifts the strands through the shell to its front. So each opening is plugged. From its edge a wall goes in
    behind the skin, REST_REACH deep, straight in where that leads out of the opening and along the opening where
    it would lead into the hollow; the wall's far edge is closed to its middle. Hair that hangs past the end of a
    shoulder goes on down beside the bust, and what turns in under it stays out of the hollow and of that
    modifier's reach. Vertices that coincide count as one, so an unwelded seam is no opening.
    The plug is no skin (1.2.127). at.came_in(points) tells, for each point of a line from its root, whether the
    line got there through the mesh's own faces or is under them from its root on (pick.came_in(), the rule of
    Check Through Head and report()). A point its line did not reach so is asked of the mesh's own faces, with no
    plug (at(x, True), enters(a, d, True); _at(), _enters()): behind them it got round an open edge and stands
    clear. So the plug keeps out of the hollow only hair that went in through the skin. Up to 1.2.126 a line that
    passed a bust's cut and turned in under it met the plug and was laid back out, and hair that hung under the
    cut near the plug was moved off it."""
    from mathutils.bvhtree import BVHTree
    try:
        ev = head.evaluated_get(bpy.context.evaluated_depsgraph_get())
        me = ev.to_mesh()
    except (AttributeError, RuntimeError):                          # (no scene to evaluate it in: the mesh as it is)
        ev, me = None, head.data
    try:
        me.calc_loop_triangles()
        count = len(me.vertices)
        co = np.empty(count * 3)
        me.vertices.foreach_get('co', co)
        tris = np.empty(len(me.loop_triangles) * 3, np.int32)
        me.loop_triangles.foreach_get('vertices', tris)
        polys = mesh_faces(me)
    finally:
        if ev is not None:
            ev.to_mesh_clear()
    m = np.array(reference_matrix(head))                            # (a proxy is kept hidden: _surface())
    co = co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
    tris = tris.reshape(-1, 3).astype(np.int64)
    flip = np.linalg.det(m[:3, :3]) < 0
    if flip:                                                        # (a mirrored head: its faces still face outwards)
        tris = tris[:, ::-1]
    verts = co
    one = np.unique(np.round(co / REST_WELD).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1)
    ends = np.stack((tris, np.roll(tris, -1, axis=1)), axis=-1).reshape(-1, 2)      # each triangle's edges, the way it runs
    a, b = one[ends[:, 0]], one[ends[:, 1]]
    _keys, where, uses = np.unique(np.minimum(a, b) * (int(one.max()) + 1) + np.maximum(a, b), return_inverse=True,
                                   return_counts=True)
    once = np.nonzero((uses[where.reshape(-1)] == 1) & (a != b))[0]
    if len(once):
        a, b, pa, pb = a[once], b[once], co[ends[once, 0]], co[ends[once, 1]]
        t = tris[once // 3]
        n = np.cross(co[t[:, 1]] - co[t[:, 0]], co[t[:, 2]] - co[t[:, 0]])
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-18)[:, None]
        back = np.zeros((int(one.max()) + 1, 3))                    # the way in behind the skin at each vertex of an edge:
        np.add.at(back, a, -n)                                      # the same for both edges that meet there, so the wall has no gaps
        np.add.at(back, b, -n)
        size = np.linalg.norm(back, axis=1)
        ia = np.where(size[a, None] > 1e-6, back[a] / np.maximum(size[a, None], 1e-18), -n) * REST_REACH
        ib = np.where(size[b, None] > 1e-6, back[b] / np.maximum(size[b, None], 1e-18), -n) * REST_REACH
        k = np.arange(len(once))
        a2, b2 = count + k, count + len(once) + k
        near, loop = {}, {}
        for u, v in zip(a.tolist(), b.tolist()):
            near.setdefault(u, []).append(v)
            near.setdefault(v, []).append(u)
        for u in near:                                              # each opening: the edges that hang together
            if u in loop:
                continue
            loop[u], todo = u, [u]
            while todo:
                for v in near[todo.pop()]:
                    if v not in loop:
                        loop[v] = u
                        todo.append(v)
        of = np.array([loop[u] for u in a.tolist()])
        long = np.linalg.norm(pb - pa, axis=1)
        for u in set(loop.values()):                                # a wall that would lead in through its opening
            mine = of == u                                          # runs along it instead
            middle = ((pa[mine] + pb[mine]) * 0.5 * long[mine, None]).sum(axis=0) / max(float(long[mine].sum()), 1e-18)
            out = np.cross(pa[mine] - pb[mine], middle - pb[mine]).sum(axis=0)      # the way out of the opening
            if np.linalg.norm(out) > 1e-12:
                out /= np.linalg.norm(out)
                for wall in (ia, ib):
                    wall[mine] -= np.minimum(wall[mine] @ out, 0.0)[:, None] * out
        qa, qb = pa + ia, pb + ib
        long = np.linalg.norm(qb - qa, axis=1)
        middles, caps = [], []
        for u in set(loop.values()):
            mine = of == u
            middles.append(((qa[mine] + qb[mine]) * 0.5 * long[mine, None]).sum(axis=0)
                           / max(float(long[mine].sum()), 1e-18))
            mid = np.full(int(mine.sum()), count + 2 * len(once) + len(middles) - 1)
            caps.append(np.stack((b2[mine], a2[mine], mid), axis=1))
        verts = np.concatenate((co, qa, qb, np.array(middles)))
        plug = np.concatenate([np.stack((ends[once, 1], ends[once, 0], a2), axis=1),               # (against the edge:
                               np.stack((ends[once, 1], a2, b2), axis=1)] + caps)                 # facing out)
        area = np.linalg.norm(np.cross(verts[plug[:, 1]] - verts[plug[:, 0]], verts[plug[:, 2]] - verts[plug[:, 0]]), axis=1)
        faces = plug[area > 1e-12]                                  # (a wall of no width has no side to be on)
    else:
        faces = np.empty((0, 3), np.int64)
    # the skin answers with each face's own normal, not its triangles' (pick.face_tree(), 1.2.133)
    if flip:
        polys = polys[:, ::-1] if isinstance(polys, np.ndarray) else [f[::-1] for f in polys]
    rows = polys.tolist() if isinstance(polys, np.ndarray) else [f.tolist() for f in polys]
    tree = BVHTree.FromPolygons(verts.tolist(), rows + faces.tolist())
    from .pick import came_in, rim_test
    rim = rim_test(tris, co)                                        # (its own open edges, not the plug's)
    skin = tree if rim is None else BVHTree.FromPolygons(co.tolist(), rows)

    def at(x, own=False):
        t = skin if own else tree
        c, n, _i, far = t.find_nearest(x)
        if c is None:
            return None
        h = (x - c).dot(n)
        if h < 0.0:                                                 # (at an edge one face can't say which side x is on:
            for c2, n2, _i2, _far2 in t.find_nearest_range(x, far + 1e-6):                   # behind them all, or not behind)
                h2 = (x - c2).dot(n2)
                if h2 > h:
                    h, c, n = h2, c2, n2
        return h, far, c, n

    def enters(a, d, own=False):
        t = skin if own else tree
        size = d.length
        if size < 1e-12:
            return None
        way, done = d / size, 0.0
        for _ in range(4):                                          # (out through a fold first: look on)
            if done >= size:
                break
            c, n, _i, far = t.ray_cast(a + way * done, way, size - done)
            if c is None:
                break
            if n.dot(way) < 0:
                return c, n
            done += far + 1e-6
        return None

    def line_in(points):
        """at each of the world `points` of a line from its root: did the line get there through the skin, or is it
        under the skin from its root on (pick.came_in(), the rule of Check Through Head and hair_shapes.report(),
        on the mesh's own faces: the plug is no skin)? Always, on a mesh with no open edge"""
        if rim is None or not points:
            return [True] * len(points)
        near = [skin.find_nearest(p) for p in points]
        if any(c is None for c, _n, _i, _far in near):
            return [True] * len(points)
        return came_in(skin, points, near, THROUGH_ON, THROUGH_OVER, lambda c: rim(c, THROUGH_RIM))[0]
    at.came_in = line_in
    return at, enters


def _free(at, line):
    """the numbers of the points of root-first world `line` that the line did not reach through the skin, and is
    not under it from its root on (_body()'s line test, pick.came_in(), 1.2.127). None of them on a body with no
    open edge"""
    test = getattr(at, 'came_in', None)
    if test is None:
        return frozenset()
    return frozenset(i for i, got in enumerate(test(line)) if not got)


def _at(at, x, free):
    """_body()'s at(x) for a point of a line, as Rest On Body takes it. For a point its line did not reach through
    the skin (`free`, _free()) the body is its own faces, with no plug in its openings: what lies behind them
    there got round an open edge and stands clear, neither under the skin nor touching it (1.2.127)"""
    if not free:
        return at(x)
    s = at(x, True)
    return (math.inf, math.inf, s[2], s[3]) if s is not None and s[0] < 0.0 else s


def _enters(enters, a, d, free):
    """_body()'s enters(a, d) for the step to a point of a line: for a point its line did not reach through the
    skin (`free`), through the body's own faces only, not through the plug in an opening"""
    return enters(a, d, True) if free else enters(a, d)


def _under(s):
    """at()'s answer for a point behind the skin as Keep Out Of Head takes it: within reach of its nearest face and
    mostly behind it"""
    return s[1] < REST_REACH and s[0] < 0.0 and 0.5 * s[1] + s[0] <= 0.0


def _off(s, x):
    """the way off the skin at x, s being _body()'s at(x): its normal from under it, else straight away from its
    nearest point"""
    return s[3] if _under(s) or s[1] < 1e-9 else (x - s[2]) / s[1]


def _pushed(l, body, clearance=REST_CLEAR, push=REST_PUSH, free=frozenset()):
    """root-first line l with what dips into the body pushed out of it and its shape kept, as long as it was; None
    when it hangs clear, or when no push of it holds (it meets the skin end-on, or all of it would have to go
    further than `push`). Hair deeper in the body than `push` reaches comes back pushed as far as that goes. What
    still touches the body afterwards is for rest_on() to lay. `body`: _body()'s answer; `free`: the numbers of
    the points of l that got behind the skin round an open edge (_free()): they stand clear, and are not pushed
    for that."""
    at, enters = body
    touch = REST_TOUCH * clearance
    under, off = _under, _off
    count, first = len(l), None
    for i in range(1, count):                                   # (its root and its way along the head stay: lay())
        s = _at(at, l[i], i in free)
        if s is None:
            return None
        if not (under(s) or s[1] < touch) or under(s) and s[0] < -clearance:
            first = i
            break
    if first is None:
        return None
    sizes = [(b - a).length for a, b in zip(l, l[1:])]
    out = REST_OUT * clearance

    def across(way):
        """how far along the line each point is, counting only what runs across `way`"""
        run = [0.0]
        for a, b in zip(l, l[1:]):
            step = b - a
            run.append(run[-1] + (step - way * step.dot(way)).length)
        return run

    def behind(s):
        return s[0] < 0.0 and 0.5 * s[1] + s[0] <= 0.0          # (under the skin, however deep)

    def bad(s):
        return behind(s) or s[1] < touch

    def need(x, way, came=0.0, free=False):
        """how far along `way` from x the skin is cleared, 0.0 where x stands clear; None: further than `push`, or
        that way is no way out. `came`: how far that way x has been pushed already. A push takes hair out of the
        skin it is in, or off the skin it touches, and never on into skin (1.2.101): hair that passed behind an
        ear, a tenth of a millimetre nearer the skull than it may be, was pushed off the skull, through the ear and
        out of its far side, 4.5 cm. Where the way leads towards skin the point has come to touch, it stops there
        if it has come out of the skin it was in (hair out of a shoulder, beside the neck: lay() takes it off the
        neck); a point that was only touching has gained nothing (the gap is too narrow to stand clear in) and
        stays where it was drawn. And the straight way there, from where the point was before this way moved it,
        goes in through no skin. `free`: x is a point the line did not reach through the skin (_at())."""
        t, was_in = 0.0, False
        for _ in range(REST_SETTLE):
            y = x + way * t
            s = _at(at, y, free)
            if behind(s):
                was_in = True
                t += s[1] + out                                 # (the skin is no nearer than that, whichever way)
            elif s[1] < touch:
                lead = way.dot(off(s, y))
                if lead <= 0.0:
                    if not was_in:
                        return None
                    break
                t += (out - s[1]) / max(lead, 0.25)
            else:
                break
            if t > push:
                return None
        else:
            return None
        return t if t == 0.0 or _enters(enters, x - way * came, way * (came + t), free) is None else None

    p = list(l)
    ways, runs, fars, dead = [], [], [], []                     # each way hair is pushed, the line's run across it,
    of, held = [None] * count, [0.0] * count                    # how far it has moved each point, whether it led
                                                                # nowhere; of[i]: point i's way
    for _ in range(REST_SETTLE):
        more = False
        for i in range(first, count):
            g = of[i]
            if g is not None and dead[g]:
                continue
            s = _at(at, p[i], i in free)
            if not bad(s):
                continue
            t = None
            if g is None:                                       # the way the hair next to it is pushed, unless that
                near = REST_SAME * ((s[1] if behind(s) else 0.0) + out)     # is much the longer way out for it (a
                for k in (i - 1, i + 1):                        # line that brushes a neck and then meets a shoulder)
                    g = of[k] if first <= k < count else None
                    if g is not None and not dead[g]:
                        t = need(p[i], ways[g], fars[g][i], i in free)
                        if t is not None and t <= near:
                            break
                    g = t = None
                if g is None:
                    hit = _enters(enters, p[i - 1], p[i] - p[i - 1], i in free)
                    if hit is not None:
                        w = hit[1]                              # else out of the skin where the line goes in through it,
                    elif not behind(s):
                        w = off(s, p[i])                        # or off it where it only touches
                    elif i == first or not behind(_at(at, p[i - 1], i - 1 in free)):
                        w = s[3]                                # (it slipped in under an edge)
                    else:
                        w = None                                # reached through the body: hair is not pushed through
                    if w is not None and w.length > 1e-9:       # one and out of its far side. It goes the way the
                        g = len(ways)                           # line came in, or the line is not pushed there
                        ways.append(w.normalized())
                        runs.append(across(ways[g]))
                        fars.append([0.0] * count)
                        dead.append(False)
                    elif of[i - 1] is not None and not dead[of[i - 1]]:
                        g = of[i - 1]
                    else:
                        continue
                of[i] = g
            if t is None:
                t = need(p[i], ways[g], fars[g][i], i in free)
            if t is None or (p[i] - l[i]).dot(ways[g]) + t > push:      # (deeper: it moves with the hair round
                continue                                        # it, and is laid from there)
            if held[i] > 0.0 and (p[i] - l[i]).dot(ways[g]) < REST_GAIN * fars[g][i]:
                dead[g] = True                                  # pushed, it is still in the skin and came less than
            else:                                               # that share of the way: the hair meets the skin
                held[i] = fars[g][i] + t                        # end-on (drawn to its length it is back where it
            more = True                                         # was), and is laid instead
        if not more:                                            # (hair still in the skin, deeper than the push
            break                                               # reaches, stays pushed as far as it went)
        d = [Vector() for _ in range(count)]
        for g, way in enumerate(ways):
            run = runs[g]
            mine = [(run[i], held[i], min(REST_SLOPE, held[i] / REST_EASE)) for i in range(first, count)
                    if of[i] == g and held[i] > 0.0]
            fars[g] = far = [0.0] * count
            if dead[g] or not mine:
                continue
            for j in range(first, count):                       # no point moves much less than the hair next to it:
                far[j] = min(max(0.0, max(h - slope * abs(run[j] - r) for r, h, slope in mine)),    # the hair bends
                             REST_SLOPE * (run[j] - run[first - 1]))    # towards a push and away from it, and a curl
                d[j] += way * far[j]                            # is not flattened. The push falls off across the
        # hair only: what runs the way it is pushed moves whole (less to one side of it would only shorten the hair,
        # and drawn to its length again it was half way back). From where the line is held the push grows as slowly.
        q = l[:first] + [l[i] + d[i] for i in range(first, count)]
        p = q[:first]
        for i in range(first, count):                           # as long as it was, each step the way it runs now
            step = q[i] - q[i - 1]
            p.append(p[-1] + step * (sizes[i - 1] / step.length) if step.length > 1e-12 else Vector(p[-1]))
    else:
        return None                                             # (it never came to rest)
    return p if any(h > 0.0 and not dead[g] for h, g in zip(held, of) if g is not None) else None


def rest_on(lines, head, clearance=REST_CLEAR, stack=REST_STACK, push=REST_PUSH):
    """root-first lines that run into `head` brought to rest on it, each as long as before (1.2.95). A lock traced
    off a reference with lower shoulders ends inside this head's, and long hair drawn straight down goes through
    them; hair rests on the body and goes on. Keep Out Of Head can only press the strands of such hair against the
    skin where they went in, and it crumples them.
    Hair that only dips into the body is pushed out of it first and keeps its shape (1.2.100, _pushed()): a styled
    lock is not a rope, and laid along the skin from where they first touched, a pigtail's curled ends that met a
    shoulder up to 3.7 cm deep came out straight, up to 8.6 cm from where they were drawn. A point under the skin,
    or nearer it than the clearance, goes out to REST_OUT of the clearance the way the skin faces where the line
    went in through it, and the points after it in the skin go that same way (each going its own nearest way out
    turns a curl that dips in beside a corner of the body into a zigzag), unless that is more than REST_SAME times
    a point's nearest way out: a line that brushes a neck and then meets a shoulder is pushed out of each its own
    way. Hair is not pushed through the body and out of its far side. The hair to either side moves along, less by
    REST_SLOPE of how far it runs across the push (a small push bends the hair over REST_EASE). What runs the way
    it is pushed moves whole, so a curled end goes out as it was drawn: less to one side of it would only shorten
    the hair, and drawn to its length again it was half way back. From where the line is held (its root, the
    scalp) the push grows as slowly. Then the line is drawn to its length again, each step the way it runs once
    pushed, and what that brings back into the skin is pushed further. Hair that meets the skin end-on gains
    nothing by it (less than REST_GAIN of the push is left): its push is taken back. A point that would have to go
    further than `push` is not pushed, and moves with the hair next to it: a lock that ends deeper in the body
    goes out as far as `push` (pushed 6 cm, one lock of that pigtail stood off the rest). What still touches the
    body is laid, as below, from where it does (`push` 0: every line is).
    A push never takes hair on into skin (1.2.101, need()): two curves of a pigtail that passed behind an ear, 4.4
    mm from the skull and 5 from the ear, were pushed off the skull, through the ear and out of its far side, 4.4
    and 5.3 cm, for a tenth of a millimetre of clearance. Hair that only touches skin, with other skin facing it
    too near to stand clear of both, is not pushed.
    Each line is laid from its root like a strand let down: a step that would go in through the skin, or end nearer
    it than `clearance`, goes along the skin instead. Its own way as far as that runs along the skin, and for the
    part of it that meets the skin end-on the way it was sliding, else toward where the line's own end lies seen
    from above (the tips' curl turns hair that lands on a shoulder; the slope under it must not, or a pigtail's ends
    curled in towards the neck would all turn out down the shoulder), else the way the lock's ends lean, else
    downhill. Once it lies on the skin a line stays on it, as hair sags onto what is under it, until the skin falls
    away further than REST_SAG steps (less the steeper it is, and not at all where it faces down: hair hangs off the
    end of a shoulder, it doesn't cling round it); from there the rest of it is carried along as it was drawn, so
    it keeps its shape past the body. The turn onto the skin and the one off it are eased over REST_EASE either
    side, as hair bends before it lies, and the line moves up along itself by what the eased turns cut off, so it
    stays as long as it was. In a gap between two skins narrower than twice the clearance (behind an ear) it lies
    half way between them (1.2.101, lift()).
    The lines are one lock, and a lock that lies down keeps `stack` of its thickness (0: every line on the skin, a
    sheet), turning the way a rope does that is let down on a table: the side it turns towards ends up on top. A
    line lands on the lines that pass under where it comes down (within REST_LANE to either side, on their way from
    where they landed), higher than they lie by `stack` of how far apart the two came down. It is laid as if the
    body stood that much higher, back the way the lock came, so the side of a neck it passes doesn't push it out.
    Where nothing passes under a line it lies on the skin. Lines pile only where they come down on the body
    (REST_PILE of their way is down): lines that met its side were piled on a copy of it moved out sideways, and
    the top of that copy held hair in the air beside the body (1.2.100).
    A root on the scalp, and hair that lies on the head from there, stays as it is: a line is followed from where
    it first stands `clearance` clear of the skin, or first dives deeper than that under it. The opening of a cut
    bust counts as plugged (_body()) for hair that went in through the skin: it is kept out of the hollow. Hair is
    in the body only where it got there through the skin, or is under it from its root on, as Check Through Head
    and report() judge it (1.2.127, _free()): on a mesh with an open edge, hair that only hangs past the edge,
    behind the faces there, is neither pushed nor laid, and a laid line comes to rest beside it as in the open.
    Hair that went in through the skin and runs on down past a cut has not come out, and is pushed or laid out of
    the skin it went in through. For hair past the end of a shoulder to hang on down beside a body, rest it on a
    collision proxy (collision_proxy()). A line that gets nowhere for REST_STUCK steps (the crease where shoulder
    meets neck) ends there."""
    at, enters = head if isinstance(head, tuple) else _body(head)   # (a body read already: _body()'s answer)
    down = Vector((0.0, 0.0, -1.0))
    touch = REST_TOUCH * clearance
    under, off = _under, _off

    def level(v):
        return Vector((v.x, v.y, 0.0))

    lines = [[Vector(p) for p in l] for l in lines]
    if push > 0.0:
        lines = [_pushed(l, (at, enters), clearance, push, _free(at, l)) or l for l in lines]
    frees = [_free(at, l) for l in lines]
    lean = sum((level(l[-1] - l[(3 * (len(l) - 1)) // 4]) for l in lines), Vector())    # the way the lock's ends lean

    def lay(l, free, raised=None, since=0):
        """line l laid on the body, from point `since` on as if the body stood `raised` higher (the hair it lies
        on): its points, and where it first landed on the skin (the point before, the way it went on from there,
        the way it came, that point's number), or None. Hair that only brushes past the side of a head or a neck
        has not landed. `free`: the numbers of its points that the line did not reach through the skin (_free()):
        for them the body is its own faces, and what lies behind those there stands clear (_at())."""
        up = [None]                                                 # the first point laid on the raised body

        def skin(x, i):
            s = at(x) if i not in free else _at(at, x, True)
            if up[0] is None or i < up[0]:
                return s
            r = at(x - raised) if i not in free else _at(at, x - raised, True)                      # the body and the hair on it: under either is
            if r is None:                                           # under, else the nearer one (under a chin the
                return s                                            # raised body alone would leave the real one bare)
            r = r[0], r[1], r[2] + raised, r[3]
            return r if s is None or under(r) or not under(s) and r[1] <= s[1] else s

        def into(a, d, i):
            hit = enters(a, d) if i not in free else enters(a, d, True)
            if up[0] is None or i < up[0]:
                return hit
            r = _enters(enters, a - raised, d, i in free)
            if r is None:
                return hit
            r = r[0] + raised, r[1]
            return r if hit is None or (r[0] - a).length <= (hit[0] - a).length else hit

        def near(s, sag):
            """under the skin, or touching it; lying on it, also within `sag` over skin that faces up (hair sags
            down onto a shoulder, never up against the underside of a chin)"""
            return s is not None and (under(s) or s[1] < touch + sag * max(0.0, -s[3].dot(down)))

        def lift(x, i, sag=0.0):
            """x off the skin it is under or touches by the clearance; half way to skin that faces that skin from
            nearer than twice the clearance (1.2.101: in the gap behind an ear, 4 mm wide, a line lifted off the
            skull by 5 was in the ear, lifted off that it was in the skull, and came out on the far side of the
            ear or ended there)"""
            s = skin(x, i)
            if not near(s, sag):
                return x
            n = off(s, x)
            hit = into(s[2] + n * 1e-6, n * (2.0 * clearance), i)
            return s[2] + n * (clearance if hit is None else min(clearance, 0.5 * (hit[0] - s[2]).length))

        sizes = [(q - p).length for p, q in zip(l, l[1:])]
        new, clear, first, slide, turns, stuck, met = [l[0]], False, 0, None, [], 0, None
        for i in range(1, len(l)):
            d, size = l[i] - l[i - 1], sizes[i - 1]
            x = new[-1] + d
            if size < 1e-9:
                new.append(x)
                continue
            if raised is not None and up[0] is None and clear and i >= since:
                up[0] = i                                           # (its root, and its way along the head, on the head as it is)
            s = skin(x, i)
            touches = near(s, 0.0 if slide is None else REST_SAG * size)    # (lying on the skin it sags onto it)
            if not clear:
                if touches and not (under(s) and s[0] < -clearance):
                    new.append(x)                                   # on the head from its root: as it is
                    continue
                clear, first = True, len(new)
            hit = into(new[-1], d, i)
            if hit is not None:
                c, n = hit
            elif touches:
                c, n = s[2], off(s, x)
            else:
                if slide is not None:
                    turns.append(len(new))
                    slide = None
                new.append(x)
                continue
            along = d - n * d.dot(n)
            lack = size - along.length                              # the part of the step that met the skin end-on
            if lack > 1e-9:
                for to in (slide, level(l[-1] - l[i - 1]), lean, down):
                    if to is None or to.length < REST_HEADING:
                        continue
                    to = to - n * to.dot(n)
                    if to.length > 1e-6:
                        to.normalize()
                        along = along - to * min(along.dot(to), 0.0) + to * lack     # (the slant of a step that came
                        break                                                       # down on the skin can't turn it back)
            y = c + n * clearance
            if along.length > 1e-9:
                y = new[-1] + along.normalized() * size
                for _ in range(3):                                  # onto the skin, and still a step long
                    y = lift(y, i, REST_SAG * size)
                    step = y - new[-1]
                    if step.length < 1e-9:
                        break
                    y = new[-1] + step * (size / step.length)
                y = lift(y, i, REST_SAG * size)
            hit = into(new[-1], y - new[-1], i)                     # (over a ridge into the fold behind it: as far as the fold)
            if hit is not None:
                y = lift(hit[0] + hit[1] * clearance, i)
            step = y - new[-1]
            stuck = stuck + 1 if step.length < 0.3 * size else 0
            if stuck >= REST_STUCK:
                del new[len(new) - (stuck - 1):]
                break
            if slide is None:
                turns.append(len(new))
                if met is None and step.length > 1e-9 and -d.dot(n) >= 0.5 * size:
                    met = new[-1].copy(), step.normalized(), d / size, i
            slide = step.normalized() if step.length > 1e-9 else slide
            new.append(y)
        for k in turns:                                             # ease each turn onto the skin and off it
            if k >= len(new):
                continue
            lo = hi = k
            run = 0.0
            while lo > first and run < REST_EASE:
                run += (new[lo] - new[lo - 1]).length
                lo -= 1
            run = 0.0
            while hi < len(new) - 1 and run < REST_EASE:
                run += (new[hi + 1] - new[hi]).length
                hi += 1
            for _ in range(REST_ROUNDS):
                for j in range(lo + 1, hi):
                    new[j] = lift(new[j] * 0.5 + (new[j - 1] + new[j + 1]) * 0.25, j)
        if turns:                                                   # an eased turn cuts its corner: the line moves up
            path, far = new[first:], [0.0]                          # along itself, and its end goes on straight
            for p, q in zip(path, path[1:]):
                far.append(far[-1] + (q - p).length)
            new, k, run = new[:first + 1], 0, 0.0
            for size in sizes[first:first + len(path) - 1]:
                run += size
                while k < len(path) - 2 and far[k + 1] < run:
                    k += 1
                span = far[k + 1] - far[k]
                new.append(lift(path[k].lerp(path[k + 1], (run - far[k]) / span), len(new)) if span > 1e-9
                           else path[k + 1])
        return new, met

    laid = [lay(l, free) for l, free in zip(lines, frees)]
    met = [(j, m) for j, (_new, m) in enumerate(laid) if m is not None]
    fall = sum((m[2] for _j, m in met), Vector())
    if stack > 0.0 and len(met) > 1 and fall.length > 0.5 * len(met) and fall.normalized().dot(down) > REST_PILE:
        fall.normalize()                                            # (lines that come down every which way make no pile)
        across = fall.orthogonal().normalized()
        flat = np.array((across, fall.cross(across), -fall)).T      # a point @ flat: where it is seen along the fall, and how high
        foot = np.array([m[0] for _j, m in met]) @ flat             # where each line came down
        way = np.array([m[1] for _j, m in met]) @ flat[:, :2]       # and the way it went on from there
        a, b, of = [], [], []
        for t, (j, m) in enumerate(met):                            # the part of each that lies, piece by piece
            path = np.array(laid[j][0][max(m[3] - 1, 0):]) @ flat
            a.append(path[:-1])
            b.append(path[1:])
            of.append(np.full(len(path) - 1, t))
        a, b, of = np.concatenate(a), np.concatenate(b), np.concatenate(of)
        run = b - a
        long = np.maximum((run[:, :2] ** 2).sum(axis=1), 1e-18)
        count = len(met)
        below = np.zeros((count, count))                            # below[t, k]: how squarely line k passes under where t came down
        for t in range(count):
            share = np.clip(((foot[t, :2] - a[:, :2]) * run[:, :2]).sum(axis=1) / long, 0.0, 1.0)
            near = a + run * share[:, None]
            far = np.linalg.norm(near[:, :2] - foot[t, :2], axis=1)
            ok = (far < 2.0 * REST_LANE) & (np.abs(near[:, 2] - foot[t, 2]) < REST_REACH) & (of != t)
            np.maximum.at(below[t], of[ok], np.clip(2.0 - far[ok] / REST_LANE, 0.0, 1.0))
        apart = foot[:, None, :2] - foot[None, :, :2]               # apart[t, k]: from where k came down to where t did
        below[(apart * way[None, :, :]).sum(axis=2) <= 0.0] = 0.0   # (k went on the other way: it is not under t)
        both = (below > 0.0) & (below.T > 0.0)                      # (two lines that cross each other's landing: neither is the lower)
        below[both] = 0.0
        apart = np.linalg.norm(apart, axis=2) * stack
        rise, most = np.zeros(count), float(apart.max())
        for _ in range(count):                                      # each on the highest of what is under it
            new = np.minimum((below * (rise[None, :] + apart)).max(axis=1), most)
            if (new <= rise + 1e-6).all():
                break
            rise = np.maximum(rise, new)
        for t, (j, m) in enumerate(met):
            if rise[t] > 1e-4:                                      # (it lands that much sooner)
                l, i, back = lines[j], m[3], 2.0 * float(rise[t])
                while i > 1 and back > 0.0:
                    i -= 1
                    back -= (l[i] - l[i - 1]).length
                laid[j] = lay(l, frees[j], fall * -float(rise[t]), i - 1)
    return [new for new, _met in laid]


def _meets(points, body, clearance, every=False):
    """the number of the first of world `points` (a curve from its root, finely) at which the curve runs into the
    body, as rest_on() takes it: past its root and the hair that lies on the head from there. None: it hangs clear.
    every: the numbers of all the points at which it does, a list. A point behind the skin that the curve got to
    round an open edge does not (_free())"""
    at, enters = body
    free = _free(at, points)
    clear, touch, found = False, REST_TOUCH * clearance, []
    for k in range(1, len(points)):
        s = at(points[k]) if k not in free else _at(at, points[k], True)
        low = s is not None and _under(s)
        touches = low or s is not None and s[1] < touch
        if not clear:
            if touches and not (low and s[0] < -clearance):
                continue
            clear = True
        if touches or (enters(points[k - 1], points[k] - points[k - 1]) if k not in free
                       else enters(points[k - 1], points[k] - points[k - 1], True)) is not None:
            if not every:
                return k
            found.append(k)
    return found if every else None


def rest_curves(root, P, curves, body, clearance=REST_CLEAR, stack=REST_STACK, step=REST_STEP, push=REST_PUSH):
    """Rest On Body: Hair Shapes `curves` of project P brought to rest on mesh object `body` where they run into it
    (rest_on(): what only dips into it, no further than `push`, pushed out and its shape kept; the rest laid along
    the skin, together, as one lock that piles where it lies). A curve drawn with few anchors can't follow the skin between
    them, so from the span before the one where it first meets the body it gets an anchor every `step` along its own
    path (0: none added; a traced curve has them already). A span of any length gets REST_DIP anchors at least when
    the curve dips into the body within it (1.2.118), and so do the spans next to it: where the sampled curve runs
    into the body there, before the line through its anchors does, and lies nearer the skin, or deeper under it,
    than both of the span's anchors by more than a pushed curve has to spare (REST_OUT less REST_TOUCH, of the
    clearance: sagging further than that between two anchors that stand as far off the skin as a push puts them,
    the curve touches it). rest_on() works on the line through the anchors and saw none of such a dip, and spans
    of 9 to 10 mm, shorter than a step and a half, got no anchor: a curve that ran 1.4 mm under an ear's edge
    between two anchors that lay 0.3 and 0.5 mm over the skin stayed. Past where the anchors' line meets the body
    nothing is added for a dip: the hair is in the body there, and deep inside it no span says how its curve lies.
    Service curves (a disc's ring, a crown's, a junction's)
    and closed curves are left alone, and so is an anchor attached to something or shared with a curve not given.
    A curve that gets nowhere on the skin loses the anchors past where it stopped. Distances in world units.
    Then the walls between the curves taken are brought out of the body (1.2.117, _walls_out()): two curves that
    each stand clear can have the wall between them run through it.
    On a body with an open edge, hair is in it only where it got there through the skin, or is under it from its
    root on (1.2.127, the rule of Check Through Head and report()): hair that only hangs past the edge is not
    moved, and no wall is lifted for it.
    Returns a report: curves (taken), moved (changed), added (anchors), cut (curves that lost their end), and for
    the walls between two curves taken: walls (looked at), walls_mended (brought out of the body), walls_left
    (still under the skin past the root) with walls_deepest (how deep), walls_lift (how far the furthest anchor
    was moved for a wall), walls_root (walls that go into the body on their way up from the root: Root Rise's)
    and walls_over (the curves brought over a thin part to their neighbour's side, 1.2.121: ids)."""
    cs = [c for c in dict.fromkeys(curves)
          if edit._serviceOwner(c) is None and not c.closed and len(c.anchors) >= 2]
    info = {'curves': len(cs), 'moved': 0, 'added': 0, 'cut': 0, 'changed': [], 'walls': 0, 'walls_mended': 0,
            'walls_left': 0, 'walls_deepest': 0.0, 'walls_lift': 0.0, 'walls_root': 0, 'walls_over': []}
    if not cs:
        return info
    m = root.matrix_world
    inv = m.inverted()
    world = lambda v: m @ Vector(coords.to_blender(v))
    shape = _body(body)
    CU.rebuild_dirty(P)
    refined = set()
    slack = (REST_OUT - REST_TOUCH) * clearance

    def gap(x):
        """how far x stands off the skin, negative under it"""
        s = shape[0](x)
        return math.inf if s is None else -s[1] if _under(s) else s[1]

    if step > 0.0:
        for c in cs:
            if c.dirty:                                             # (anchors put into a curve welded along it)
                CU.rebuildCurve(P, c)
            pts = [world(x.p) for x in c.samples]
            k = _meets(pts, shape, clearance)
            if k is None:
                continue
            line = [world(a.pos) for a in c.anchors]
            seen = _meets(line, shape, clearance)                   # where the line through its anchors runs into it
            last = len(line) - 1 if seen is None else seen - 1      # (from there on rest_on() has it)
            off = [gap(x) for x in line[:last + 1]]
            dips = set()                                            # the spans the curve dips into the body within
            for j in _meets(pts, shape, clearance, True):
                seg = c.samples[j].seg
                if seg not in dips and seg < last and gap(pts[j]) < min(off[seg], off[seg + 1]) - slack:
                    dips.add(seg)
            dips |= {seg + way for seg in dips for way in (-1, 1)}     # (and the hair either side, which bends for it)
            for seg in range(len(c.anchors) - 2, max(c.samples[k].seg - 1, 0) - 1, -1):
                span = [world(x.p) for x in c.samples if x.seg == seg] + [world(c.anchors[seg + 1].pos)]
                far = [0.0]
                for a, b in zip(span, span[1:]):
                    far.append(far[-1] + (b - a).length)
                count = int(math.ceil(far[-1] / step - 1e-6)) - 1
                if far[-1] <= 1.5 * step or count < 1:
                    count = 0
                if seg in dips and far[-1] > REST_DIP_SPAN:
                    count = max(count, REST_DIP)
                if count < 1:
                    continue
                for j in range(count, 0, -1):                       # from the far end: the span keeps its number
                    run, i = far[-1] * j / (count + 1), 0
                    while i < len(far) - 2 and far[i + 1] < run:
                        i += 1
                    x = span[i].lerp(span[i + 1], (run - far[i]) / max(far[i + 1] - far[i], 1e-12))
                    edit.insertAnchorAt(P, c, seg, V3(*coords.from_blender(*(inv @ x))))
                    info['added'] += 1
                    refined.add(c.id)
        CU.rebuild_dirty(P)
    mine = {c.id for c in cs}
    users = P.anchor_curves()
    new = rest_on([[world(a.pos) for a in c.anchors] for c in cs], shape, clearance, stack, push)
    moved, gone, done, shifted = [], [], set(), set()
    for c, line in zip(cs, new):
        own = lambda a: a.att is None and all(h.id in mine for h in users.get(a.id, ()))
        changed = False
        for a, x in zip(c.anchors, line):
            if a.id in done or not own(a):
                continue
            done.add(a.id)
            if (world(a.pos) - x).length > 1e-7:
                a.pos.copy(V3(*coords.from_blender(*(inv @ x))))
                moved.append(a)
                changed = True
        extra = [a for a in c.anchors[len(line):] if own(a) and len(users.get(a.id, ())) == 1]
        if extra and len(line) >= 2:
            gone += extra
            info['cut'] += 1
            changed = True
        if changed:
            info['moved'] += 1
            shifted.add(c.id)
        if changed or c.id in refined:
            info['changed'].append(c.id)
    if gone:
        edit.deleteAnchors(P, gone, False)
    if moved:
        CU.markAnchorsDirty(P, moved)
        P.rev += 1
    CU.rebuild_dirty(P)
    info['changed'] = [i for i in info['changed'] if i in P.items]
    _walls_out(root, P, [c for c in cs if c.id in P.items], body, shape, clearance, push, info, shifted)
    return info


def _lift_at(x, rows, lifts):
    """the lift at world point x of a curve: that of the wall's rows it lies between (`rows`: their points along
    this curve, an array; `lifts`: a vector each)"""
    k = int(np.argmin(((rows - np.array(x)) ** 2).sum(axis=1)))
    best, out = None, lifts[k]
    for i in (k - 1, k):
        if 0 <= i < len(rows) - 1:
            a, d = Vector(rows[i]), Vector(rows[i + 1] - rows[i])
            t = min(1.0, max(0.0, (x - a).dot(d) / max(d.length_squared, 1e-18)))
            far = (a + d * t - x).length_squared
            if best is None or far < best:
                best, out = far, lifts[i].lerp(lifts[i + 1], t)
    return out


def _walls_out(root, P, cs, body, shape, clearance, reach, info, shifted=()):
    """Rest On Body's last step (1.2.117): the walls between the curves it took, brought out of the body. Curves
    that each stand clear of the skin can have the wall between them run through it: a wall is drawn straight from
    one curve to the other (bowed by its bulge, on the body's side of a lock towards the body), and curves that lie
    apart on skin that curves between them, or either side of a corner of the body, have a chord through it between
    them. Grown, the strands between the two are under the skin there.
    A wall is judged as Check Through Head judges it (_wall_lines(), _stretches(): against `body`, a stretch more
    than THROUGH_DEEP deep, past the root). Where it hangs and then runs under the skin, its two curves are lifted
    off the skin together, the way the skin faces at the stretch's deepest point, by how deep that is and REST_WALL
    of the clearance more, so the wall between them comes out by as much. The hair to either side along the curves
    moves along, less by REST_SLOPE of how far it runs from the stretch (as a push bends hair), and each curve is
    drawn to its length again from the first anchor that moved. That is done again while a wall is under the skin,
    REST_WALL_ROUNDS times at most (a lifted curve is sampled anew, and a curve that hangs the way it is lifted
    comes back when drawn to its length: the other one then carries the wall). No anchor is lifted further than
    `reach` in all, the bound on how far hair stands off the skin for a wall: what would take more is left and
    reported. A lift never takes a curve under the skin, through it, or nearer it than it stood where that is
    nearer than it may lie; a curve it would is not lifted. An anchor attached to something or used by another
    curve stays, and so does a curve from such an anchor on. A wall that goes into the body on its way up from its
    root is Root Rise's (shape_tools.place_sheet): counted, not moved.
    A wall no lift brings out has its two curves either side of something thin: an ear's flap, a collar, a strap
    (1.2.121). One curve runs behind it and the other outside, each clear of the skin, and the wall between them
    crosses it; a lift off the skin takes the curve behind it into it. One of the two is then brought over to
    the side the other is on. Row by row of the wall, where the straight line between the two curves goes
    through skin, the curve's point is set REST_OUT of the clearance off the skin that line goes in through on
    the other curve's side: the nearest place from which the other curve is seen. Hair either side along the
    curve moves along, less by REST_SLOPE of how far it runs from there, the curve is drawn to its length, and
    no anchor goes further than `reach` in all. The move is made only when it is sound: every moved anchor
    clear of the skin by as much as hair may lie to it, and no step of the curve in through skin (the stretch
    behind the thin part comes out whole, or not at all). Of the two curves the one that can is brought over,
    and of two that can the one that has less far to go. A curve brought over stays over: the wall on its
    other side then crosses the thin part, and its next curve follows in the next round (REST_OVER_ROUNDS more
    rounds), until the lock passes the thin part on one side.
    Adds to the report `info`: walls (between two curves taken), walls_mended (out of the body now), walls_left
    (still under the skin past the root) with walls_deepest (how deep, world units), walls_lift (how far the
    furthest anchor was moved for a wall), walls_root (those that go in on their way up from the root) and
    walls_over (the ids of the curves brought over a thin part).
    On a body with an open edge the walls are found by Check Through Head's rule (1.2.126), and a lift or a move
    over is sound by the same rule (1.2.127, _free(), _at(), _enters()): a point of a curve that got behind the
    faces round an open edge stands clear, before and after; only skin the curve reached through the skin, or is
    under from its root on, refuses a move."""
    from . import pick
    mine = {c.id for c in cs}
    if not any(sf.a in mine and sf.b in mine for sf in P.surfaces()):
        return
    at, enters = shape
    m = root.matrix_world
    inv, unit = m.inverted(), m.to_scale().x
    depth = pick.head_depth(P, root, None if body is session.head_object(root) else body, THROUGH_RIM / unit)
    if depth is None:
        return
    world = lambda v: m @ Vector(coords.to_blender(v))             # noqa: E731
    touch, margin = REST_TOUCH * clearance, REST_WALL * clearance
    users = P.anchor_curves()
    alone = lambda a: a.att is None and len(users.get(a.id, ())) == 1   # noqa: E731
    came, was, seen, changed, dead = {}, {}, set(), set(), set()    # how far each anchor was lifted, where it was; the walls found under the skin, and those given up
    over, lost = [], set()                                          # the curves brought over a thin part; the walls no curve of which can be
    by_id = {c.id: c for c in cs}

    def bring(sf, taken):
        """the plan that brings one curve of wall `sf` over to the side its other curve is on: (curve, first
        anchor moved, old points, new points), or None when neither can be brought soundly. `taken`: curves
        that are moved this round already"""
        out, best = REST_OUT * clearance, None
        sides = [np.array([world(x) for x in side]) for side in rows[sf.id]]
        for mine_rows, their_rows, cid in ((sides[0], sides[1], sf.a), (sides[1], sides[0], sf.b)):
            c = by_id[cid]
            if cid in taken or cid in over or len(mine_rows) != len(their_rows):
                continue
            run = np.concatenate(([0.0], np.cumsum(np.linalg.norm(np.diff(mine_rows, axis=0), axis=1))))
            cross = []                                              # the rows the other curve is not seen from, and the way to where it is
            for k in range(1, len(mine_rows)):
                x, y = Vector(mine_rows[k]), Vector(their_rows[k])
                hit = enters(y, x - y)
                if hit is not None:
                    cross.append((run[k], hit[0] + hit[1] * out - x))
            if not cross:
                continue
            old = [world(a.pos) for a in c.anchors]
            along = [float(run[int(np.argmin(((mine_rows - np.array(x)) ** 2).sum(axis=1)))]) for x in old]
            sound, first, new = False, None, None
            for _ in range(REST_SETTLE):
                lift = []
                for r in run:                                       # (the hair either side moves along, less the further it runs from there)
                    size, v = max(((v.length - REST_SLOPE * abs(r - at_), v) for at_, v in cross), key=lambda e: e[0])
                    lift.append(v.normalized() * size if size > 0.0 and v.length > 1e-9 else Vector())
                if any(v.length > REST_SLOPE * r + 1e-9 for r, v in zip(run, lift)):
                    break                                           # (so near its root the curve would be torn from it)
                vec = [Vector()] + [_lift_at(x, mine_rows, lift) for x in old[1:]]
                first = next((i for i, v in enumerate(vec) if v.length > 1e-7), None)
                if first is None or not all(alone(a) for a in c.anchors[first:]) \
                        or any(v.length > reach - came.get(a.id, 0.0) for a, v in zip(c.anchors, vec)):
                    break
                new = old[:first]
                for i in range(first, len(old)):                    # as long as it was, each step the way it runs now
                    step = old[i] + vec[i] - old[i - 1] - vec[i - 1]
                    new.append(new[-1] + step * ((old[i] - old[i - 1]).length / step.length) if step.length > 1e-12
                               else Vector(new[-1]))
                bad, was_free, now_free = [], _free(at, old), _free(at, new)
                for i in range(first, len(old)):
                    s0, s1 = _at(at, old[i], i in was_free), _at(at, new[i], i in now_free)
                    if s1 is not None and (_under(s1) or s1[1] < touch and (s0 is None or s1[1] < s0[1] - 1e-6)) \
                            or _enters(enters, new[i - 1], new[i] - new[i - 1], i in now_free) is not None \
                            and _enters(enters, old[i - 1], old[i] - old[i - 1], i in was_free) is None:
                        bad.append(i)
                if not bad:
                    sound = True
                    break
                more = False
                for i in bad:
                    s1 = _at(at, new[i], i in now_free)
                    if s1 is not None and not _under(s1) and s1[1] < touch:     # it has come to touch skin (the thin
                        cross.append((along[i], new[i] + _off(s1, new[i]) * (out - s1[1]) - old[i]))   # part's edge,
                        more = True                                 # at an end of the stretch): off that too
                        continue
                    _far, v = min(((abs(along[i] - at_), v) for at_, v in cross), key=lambda e: e[0])
                    if vec[i].length < v.length - 1e-6:             # half way over, it is in the thin part: the stretch
                        cross.append((along[i], v))                 # that comes over whole is longer
                        more = True
                if not more:
                    break
            if not sound:
                continue
            far = max((b - a).length for a, b in zip(old, new))
            if sound and (best is None or far < best[0]):
                best = far, (c, first, old, new)
        return None if best is None else best[1]

    for turn in range(REST_WALL_ROUNDS + REST_OVER_ROUNDS + 1):
        rows, tally, want, left, rooted = {}, {'walls': 0}, {}, {}, set()
        for sf, _j, line in _wall_lines(root, P, mine, tally, rows):
            found = _stretches(line, depth, unit)
            if not found:
                continue
            pts = [world(x) for x in line]
            run = [0.0]
            for a, b in zip(pts, pts[1:]):
                run.append(run[-1] + (b - a).length)
            size, lift = [0.0] * len(pts), [Vector() for _ in pts]
            for kind, a, b, d, x in found:
                if kind != 'rest':
                    rooted.add(sf.id)
                    continue
                left[sf.id] = max(left.get(sf.id, 0.0), d * unit)
                s = at(world(x))
                if s is None:
                    continue
                need = d * unit + margin
                for k, r in enumerate(run):                         # (the hair either side of the stretch moves along)
                    t = need - REST_SLOPE * max(a * unit - r, r - b * unit, 0.0)
                    if t > size[k]:
                        size[k], lift[k] = t, s[3] * t
            if any(size):
                for cid, mine_rows in zip((sf.a, sf.b), rows[sf.id]):
                    want.setdefault(cid, []).append((sf.id, np.array([world(x) for x in mine_rows]), lift))
        seen |= set(left)
        info.update(walls=tally['walls'], walls_left=len(left), walls_deepest=max(left.values(), default=0.0),
                    walls_root=len(rooted), walls_mended=len(seen - set(left)))
        if not want or turn >= REST_WALL_ROUNDS + (REST_OVER_ROUNDS if over else 0):
            break
        while True:                                                 # a wall's two curves are lifted together, or neither
            plans, blocked = [], None
            for c in cs:
                asks = [ask for ask in want.get(c.id, ()) if ask[0] not in dead]
                if not asks:
                    continue
                old = [world(a.pos) for a in c.anchors]
                vec, by = [Vector() for _ in old], [None] * len(old)
                for i in range(1, len(old)):
                    for wall, mine_rows, lift in asks:              # (a curve between two such walls: the larger lift)
                        v = _lift_at(old[i], mine_rows, lift)
                        if v.length > vec[i].length:
                            vec[i], by[i] = v, wall
                    room = max(reach - came.get(c.anchors[i].id, 0.0), 0.0)
                    if vec[i].length > room:
                        vec[i] = vec[i] * (room / vec[i].length)
                first = next((i for i, v in enumerate(vec) if v.length > 1e-7), None)
                if first is None:
                    continue
                if not all(alone(a) for a in c.anchors[first:]):
                    blocked = {wall for wall, _rows, _lift in asks}
                    break
                new = old[:first]
                for i in range(first, len(old)):                    # as long as it was, each step the way it runs now
                    step = old[i] + vec[i] - old[i - 1] - vec[i - 1]
                    new.append(new[-1] + step * ((old[i] - old[i - 1]).length / step.length) if step.length > 1e-12
                               else Vector(new[-1]))
                was_free, now_free = _free(at, old), _free(at, new)
                for i in range(first, len(old)):
                    s0, s1 = _at(at, old[i], i in was_free), _at(at, new[i], i in now_free)
                    if s1 is not None and (_under(s1) or s1[1] < touch and (s0 is None or s1[1] < s0[1] - 1e-6)) \
                            or _enters(enters, old[i], new[i] - old[i], i in now_free) is not None:
                        blocked = {by[i]} if by[i] is not None else {wall for wall, _rows, _lift in asks}
                        break
                if blocked:
                    break
                plans.append((c, first, old, new))
            if blocked is None:
                break
            dead |= blocked
        taken = {c.id for c, _first, _old, _new in plans}
        for sf in P.surfaces():                                     # a wall no lift brings out: one of its curves over to the other's side
            if sf.id in dead and sf.id in left and sf.id not in lost and sf.id in rows:
                plan = bring(sf, taken)
                if plan is None:
                    if sf.a not in taken and sf.b not in taken:
                        lost.add(sf.id)
                    continue
                plans.append(plan)
                taken.add(plan[0].id)
                over.append(plan[0].id)
                dead.discard(sf.id)                                 # (both on one side now: what is left of it a lift can take)
        if max(((b - a).length for _c, _first, old, new in plans for a, b in zip(old, new)), default=0.0) < REST_WALL_MOVED:
            break                                                   # (nothing a wall would show: what was found stands)
        moved = []
        for c, first, old, new in plans:
            for i in range(first, len(old)):
                a, far = c.anchors[i], (new[i] - old[i]).length
                if far > 1e-7:
                    was.setdefault(a.id, (a, old[i]))
                    came[a.id] = came.get(a.id, 0.0) + far
                    a.pos.copy(V3(*coords.from_blender(*(inv @ new[i]))))
                    moved.append(a)
                    changed.add(c.id)
        CU.markAnchorsDirty(P, moved)
        P.rev += 1
        CU.rebuild_dirty(P)
    info['walls_lift'] = max(((world(a.pos) - x).length for a, x in was.values()), default=0.0)
    info['walls_over'] = list(dict.fromkeys(over))
    info['moved'] += len(changed - set(shifted))                    # (a curve the rest left and a wall moved)
    info['changed'] += [i for i in changed if i not in info['changed']]


def rest_targets(P, sel):
    """what Rest On Body acts on: the selected curves, and the curves inside the selected groups"""
    out = []
    for i in sel.items:
        it = P.items.get(i)
        if it is not None and it.type == 'curve':
            out.append(it)
        elif it is not None and it.type == 'group':
            out += G.curvesIn(P, it)
    return list(dict.fromkeys(out))


REST_NEED = 'Select the curves to lay on the body, or the groups they are in (the Hair Shapes selection)'


class HAIRMESH_OT_rest_on_body(bpy.types.Operator):
    """Bring the selected curves, and the curves of the selected groups, to rest on the body where they run into it. Hair that only dips into it (a curled end that meets a shoulder) is pushed out and keeps its shape; hair that goes through a shoulder is laid on it and runs on along the skin, as long as it was. The curves are taken together as one lock, which piles up where it lies. A wall between two of them that still runs through the body has its two curves lifted off the skin until it is out. Where its curves lie either side of something thin (an ear, a collar), one of them is brought over to the side the other is on. The walls that can't be brought out are reported. A cut bust has no body under it: Make Collision Proxy gives it one to name in Body. Build Meshes again afterwards"""
    bl_idname = 'hairmesh.rest_on_body'
    bl_label = 'Rest On Body'
    bl_options = {'REGISTER', 'UNDO'}

    body: StringProperty(name='Body', default='',
                         description="The mesh the hair rests on: a body with its shoulders, or the collision proxy made for a cut bust. Empty: the project's head, or the one in Hair from Shapes > Head")
    clearance: FloatProperty(name='Clearance', default=REST_CLEAR, min=0.0005, max=0.05, subtype='DISTANCE', unit='LENGTH',
                             description='How far off the skin a curve lies where it rests on it')
    stack: FloatProperty(name='Keep Thickness', default=REST_STACK, min=0.0, max=1.0, subtype='FACTOR',
                         description='The share of its thickness the lock keeps where it lies down: a curve lands on the curves that pass under it (0: every curve on the skin, a sheet)')
    step: FloatProperty(name='Anchor Step', default=REST_STEP, min=0.0, max=0.05, subtype='DISTANCE', unit='LENGTH',
                        description='From where a curve first meets the body it gets an anchor this often along its path, so it can follow the skin. A span the curve dips into the body within, between two anchors, gets three however short it is (0: only its own anchors move)')
    push: FloatProperty(name='Push Out', default=REST_PUSH, min=0.0, max=0.3, subtype='DISTANCE', unit='LENGTH',
                        description='Hair that has to move no further than this to clear the body is pushed out of it and keeps its shape, the hair next to it bending along. Deeper hair is pushed this far and its end laid along the skin. Hair that meets the skin end-on is laid, not pushed (0: all of it is laid). Curves are lifted no further than this for a wall between them')

    @classmethod
    def poll(cls, context):
        if session.find_root(context) is None:
            cls.poll_message_set(NO_PROJECT)
            return False
        return True

    def draw(self, context):
        lay = self.layout
        lay.use_property_split = True
        lay.prop_search(self, 'body', bpy.data, 'objects')
        lay.prop(self, 'clearance')
        lay.prop(self, 'stack')
        lay.prop(self, 'step')
        lay.prop(self, 'push')

    def execute(self, context):
        root, P, sel = select.current(context)
        if P is None:
            self.report({'WARNING'}, NO_PROJECT)
            return {'CANCELLED'}
        cs = rest_targets(P, sel)
        if not cs:
            self.report({'INFO'}, REST_NEED)
            return {'CANCELLED'}
        body = bpy.data.objects.get(self.body) if self.body else hair_head(context, root)
        if body is None or body.type != 'MESH':
            self.report({'WARNING'}, "Rest On Body needs a mesh to rest the hair on: name it in Body, or set the project's head")
            return {'CANCELLED'}
        info = rest_curves(root, P, cs, body, self.clearance, self.stack, self.step, self.push)
        walls = ''
        if info['walls_mended']:
            walls += (f". {info['walls_mended']} wall{'s' if info['walls_mended'] != 1 else ''} between them brought out of it"
                      f" (curves lifted up to {info['walls_lift'] * 1000:.1f} mm)")
        if info['walls_over']:
            walls += (f". {len(info['walls_over'])} curve{'s' if len(info['walls_over']) != 1 else ''} brought over a thin part"
                      f" of it to the side the curve beside {'it' if len(info['walls_over']) == 1 else 'them'} is on")
        if info['walls_left']:
            walls += (f". {info['walls_left']} wall{'s' if info['walls_left'] != 1 else ''} between them still run{'s' if info['walls_left'] == 1 else ''}"
                      f" through it, up to {info['walls_deepest'] * 1000:.1f} mm deep: see Check Through Head")
        if not info['moved'] and not info['added']:
            self.report({'WARNING' if info['walls_left'] else 'INFO'}, f'No selected curve runs into {body.name}' + walls)
            return {'CANCELLED'}
        msg = f"{info['moved']} of {info['curves']} curve{'s' if info['curves'] != 1 else ''} brought to rest on {body.name}"
        if not info['moved']:
            msg = f"Refined the curves near {body.name} without moving them"
        if info['added']:
            msg += f" ({info['added']} anchor{'s' if info['added'] != 1 else ''} added)"
        if info['cut']:
            msg += f" ({info['cut']} ended where the skin held {'them' if info['cut'] != 1 else 'it'})"
        msg += walls
        sel = sel.prune(P)
        return select.commit(context, root, P, sel=sel, report=self.report, msg=msg, touch=info['changed'])


THROUGH_DEEP = 0.0003                                               # hair no deeper under the skin than this lies on it (a hair cap stands this far off the scalp)
THROUGH_ROOT = 0.002                                                # this much of a line from its root lies at the cap: not judged
THROUGH_STEP = 0.0005                                               # a line is walked in steps of this
THROUGH_RIM = 0.002                                                 # skin this near the head's open edge has no inside (hair_shapes.RIM_DISTANCE)
THROUGH_ON = 1e-6                                                   # a point no further behind a face than this lies on it: the line has not gone in yet (pick.came_in())
THROUGH_OVER = 0.0001                                               # and is taken to stand this far over it when the line goes under next (hair_shapes.OVER_SKIN)
THROUGH_REACH = 0.03                                                # a line that has been this far from the skin has left the head: it hangs (ops_draw.RISE_REACH)
THROUGH_SHARE = 0.5                                                 # and past this share of its length it is not on its way up from the root (freehand.RISE_LIMIT)


def _stretches(line, depth, unit, deep=THROUGH_DEEP, skip=THROUGH_ROOT):
    """the stretches of model-space `line` (a curve as sampled, a line along a wall; root first) that run through
    the head, as Check Through Head counts them: (kind, from, to, deepest, where) each, in model units. depth:
    pick.head_depth()'s answer; unit: world units to a model unit. kind 'through': the line goes in on its way up
    from its root; 'rest': it hangs and then runs into the body (through_head()).
    A point under the skin counts when the line got there through the skin, or is under it from its root on: the
    rule report() counts strands by (pick.came_in(), 1.2.126). On a mesh with an open edge (a bust's cut, an arm
    hole) a line that passes the edge and hangs behind the faces there went through no skin, however deep behind
    them it lies and wherever its nearest point of the mesh is. Up to 1.2.125 each point was judged by itself, and
    one whose nearest point of the mesh lay further in from the edge than THROUGH_RIM counted. A mesh with no open
    edge is judged as before. The line is walked in THROUGH_STEP steps, root first, the root's own stretch
    (`skip`) among them, so a skin it goes in through there is counted."""
    from ..core import freehand
    walk = freehand.walkLine(line, THROUGH_STEP / unit)
    start = skip / unit
    depths = [depth(p) if start <= at else 0.0 for p, at in walk]
    if not any(d * unit > deep for d in depths):
        return []
    got = depth.came_in([p for p, _at in walk], THROUGH_ON / unit, THROUGH_OVER / unit)
    depths = [d if g else 0.0 for d, g in zip(depths, got)]
    found = [s for s in freehand.stretchesOf(walk, depths, start) if s[2] * unit > deep]
    if not found:
        return []
    at = {id(p): g for (p, _at), g in zip(walk, got)}               # (each corner of the line is a point of the walk)
    run, hangs = 0.0, None                                          # how far along the line has left the head
    for k in range(1, len(line)):
        run += line[k].distanceTo(line[k - 1])
        if hangs is None and depth.gap(line[k]) > THROUGH_REACH / unit and (depth(line[k]) <= 0.0 or not at[id(line[k])]):
            hangs = run
    up = min(THROUGH_SHARE * run, run if hangs is None else hangs)
    return [('through' if a <= up else 'rest', a, b, d, x) for a, b, d, x in found]


def _wall_lines(root, P, mine, info=None, rows=None):
    """the lines Check Through Head judges of every wall between two of the curves whose ids are `mine`: (wall,
    which column, its points from the root row, model space) each. The wall's inner columns as the conversion makes
    them (rows.buildRowTables, surfaces.surfaceData), or with one segment the line half way between its two
    curves. info['walls'] counts the walls; rows[wall id]: the row tables' points along its two curves."""
    from ..core import surfaces as SF
    from .meshes import tables
    walls = [sf for sf in P.surfaces() if sf.a in mine and sf.b in mine]
    if not walls:
        return
    T = tables(root, P)
    for sf in walls:
        d = SF.surfaceData(P, sf, T)
        if d is None or not d.pos:
            continue
        if info is not None:
            info['walls'] += 1
        if rows is not None:
            rows[sf.id] = T.get(sf.a).rows, T.get(sf.b).rows
        across = max(1, int(sf.p.get('segs') or 0)) + 1
        count = len(d.pos) // across
        col = lambda j: [d.pos[k * across + j] for k in range(count)]   # noqa: E731 (its first row is the root row: roots.root_rows)
        if across == 2:
            yield sf, 0, [a.clone().lerp(b, 0.5) for a, b in zip(col(0), col(1))]
        for j in range(1, across - 1):
            yield sf, j, col(j)


def through_head(root, P, curves, head=None, deep=THROUGH_DEEP, skip=THROUGH_ROOT):
    """Check Through Head (1.2.114): which of the Hair Shapes `curves` of project P, and which walls between them,
    run through the head, where the shapes still show it. A stroke rooted in the crease behind an ear rose out
    through the ear; grown, Keep Out Of Head set its strands' points back on the ear's skin, and hair_shapes.report()
    then counted no strand inside the head: the check that sees it is this one, on the curves.
    A line is a curve as it is sampled, or a line of a wall along its lock: each of the wall's inner columns as the
    conversion makes them (rows.buildRowTables, surfaces.surfaceData), or with one segment the line half way
    between its two curves. A stretch of it counts when it lies under the head's skin (pick.head_depth, as Keep Out
    Of Head takes it) and at its deepest more than `deep` under it: hair that lies on the skin is not through it.
    And the line must have got under the skin through the skin, or be under it from its root on (_stretches(),
    1.2.126): on a mesh with an open edge (a bust's cut, an arm hole) a line that passes the edge and hangs behind
    the faces there is beside the model, not in it, as report() counts strands.
    The first `skip` of a line from its root is not judged, the root lies at the cap. Distances in world units.
    `head`: a mesh object to check against in place of the project's own head (a body, a collision proxy).
    Returns {'curves': checked, 'walls': checked, 'through': [...], 'rest': [...]}, each entry a stretch:
    {'curve': id} or {'wall': id, 'between': (curve id, curve id), 'line': which column}, with 'from' and 'to'
    (along the line from its root), 'length', 'deepest' and 'where' (its deepest point, world). 'through' holds
    the stretches a line goes into on its way up from its root: they begin within THROUGH_SHARE of the line's
    length, before the line has been further than THROUGH_REACH from the skin. That is as far as a longer Root
    Rise is looked for (ops_draw.RiseStroke), and such a stretch wants one (shape_tools.place_flow, place_sheet).
    'rest' holds the others, hair that hangs and then runs into the body (a tail drawn through a shoulder): no
    rise mends those, they are for Rest On Body, which takes the curves out of the body and then the walls between
    them (1.2.117, _walls_out(); 1.2.121: a wall across something thin, by bringing one of its curves over), and
    reports the walls it could not. What 'rest' still holds once Rest On Body has run on that body, Rest On Body
    does not mend when run again."""
    from . import pick
    cs = [c for c in dict.fromkeys(curves) if edit._serviceOwner(c) is None and len(c.anchors) >= 2]
    info = {'curves': len(cs), 'walls': 0, 'through': [], 'rest': []}
    if not cs:
        return info
    m = root.matrix_world
    unit = m.to_scale().x
    depth = pick.head_depth(P, root, head, THROUGH_RIM / unit)
    if depth is None:
        raise ValueError("Set the project's head, or pass the head to check against")
    world = lambda v: m @ Vector(coords.to_blender(v))             # noqa: E731
    CU.rebuild_dirty(P)

    def judge(line, entry):
        for kind, a, b, d, x in _stretches(line, depth, unit, deep, skip):
            info[kind].append({**entry, 'from': a * unit, 'to': b * unit, 'length': (b - a) * unit, 'deepest': d * unit,
                               'where': tuple(world(x))})

    mine = {c.id for c in cs}
    for c in cs:
        if c.dirty:
            CU.rebuildCurve(P, c)
        judge([x.p for x in c.samples], {'curve': c.id})
    for sf, j, line in _wall_lines(root, P, mine, info):
        judge(line, {'wall': sf.id, 'between': (sf.a, sf.b), 'line': j})
    return info


class HAIRMESH_OT_through_head(bpy.types.Operator):
    """Check whether the selected curves, the curves of the selected groups, or with nothing selected every curve, and the walls between them, run through the head: a stroke rooted behind an ear can rise out through the ear, and the strands grown from it then lie on the ear. The curves found are selected. Give a stroke that lies on the head from its root a longer Root Rise; hair that hangs into a shoulder is for Rest On Body. A wall that Rest On Body reports as still through the body is not mended by running it again: neither of its two curves can be brought soundly to the other's side of what lies between them, or they lie too far apart"""
    bl_idname = 'hairmesh.through_head'
    bl_label = 'Check Through Head'
    bl_options = {'REGISTER', 'UNDO'}

    head: StringProperty(name='Head', default='',
                         description="The mesh to check against. Empty: the project's head")
    deep: FloatProperty(name='Deeper Than', default=THROUGH_DEEP, min=0.0, max=0.01, subtype='DISTANCE', unit='LENGTH',
                        description='Hair no deeper under the skin than this lies on it and is not counted')

    @classmethod
    def poll(cls, context):
        if session.find_root(context) is None:
            cls.poll_message_set(NO_PROJECT)
            return False
        return True

    def draw(self, context):
        lay = self.layout
        lay.use_property_split = True
        lay.prop_search(self, 'head', bpy.data, 'objects')
        lay.prop(self, 'deep')

    def execute(self, context):
        root, P, sel = select.current(context)
        if P is None:
            self.report({'WARNING'}, NO_PROJECT)
            return {'CANCELLED'}
        cs = rest_targets(P, sel) or [c for c in P.curves()]
        head = bpy.data.objects.get(self.head) if self.head else None
        if self.head and (head is None or head.type != 'MESH'):
            self.report({'WARNING'}, 'Check Through Head needs a mesh in Head, or none for the project\'s head')
            return {'CANCELLED'}
        try:
            info = through_head(root, P, cs, head, self.deep)
        except ValueError as e:
            self.report({'WARNING'}, str(e))
            return {'CANCELLED'}
        found = info['through'] + info['rest']
        some = lambda n, what: f"{n} {what}{'' if n == 1 else 's'}"       # noqa: E731
        if not found:
            self.report({'INFO'}, f"No curve or wall runs through the head ({some(info['curves'], 'curve')}, {some(info['walls'], 'wall')} checked)")
            return {'FINISHED'}
        ids = list(dict.fromkeys(i for s in found for i in ((s['curve'],) if 'curve' in s else s['between'])))
        count = lambda group, key: len({s[key] for s in group if key in s})   # noqa: E731
        msg = (f"Through the head: {some(count(found, 'curve'), 'curve')} and {some(count(found, 'wall'), 'wall')}, up to "
               f"{max(s['deepest'] for s in found) * 1000:.1f} mm deep, {sum(s['length'] for s in found) * 1000:.0f} mm in all. Selected")
        if info['rest']:
            msg += (f". Further down, {some(count(info['rest'], 'curve'), 'curve')} and {some(count(info['rest'], 'wall'), 'wall')} of them hang into it: "
                    "Rest On Body brings them out, and reports the walls it can't")
        sel = Selection(items=ids)
        select.store(context.scene.hairmesh, sel)
        select.redraw(context)
        self.report({'WARNING'}, msg)
        return {'FINISHED'}


PROXY_ANGLE = math.radians(5.0)                                     # faces this near to flat become one in a collision proxy


def collision_proxy(context, head, angle=PROXY_ANGLE, floor=0.0):
    """Make Collision Proxy (1.2.95): a stand-in for the whole body, for Rest On Body to rest hair on. A bust ends
    under the shoulders, and hair that hangs past the end of one can turn in under it, where the upper arm and the
    chest would be; the plug of _body() only keeps it out of the hollow. The proxy is a copy of mesh object `head`
    as it shows, a mesh object of its own (the head is not changed): vertices that coincide welded (an unwelded seam
    would open into a crack), faces within `angle` of each other made one (Decimate's Planar: fewer faces, the same
    silhouette; 0 keeps every face), and its open bottom edge continued straight down to the floor, world height
    `floor`. Of several openings that is the one that reaches lowest, where the body was cut off; a closed mesh, or
    one that reaches the floor, gets no more than the copy. Shown as wire and left out of renders. Give it to Rest
    On Body as the body: the hair then rests on it in place of the head. Returns the object."""
    import bmesh
    try:
        me = bpy.data.meshes.new_from_object(head.evaluated_get(context.evaluated_depsgraph_get()))
    except (AttributeError, RuntimeError):                          # (no scene to evaluate it in: the mesh as it is)
        me = head.data.copy()
    m = reference_matrix(head)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=REST_WELD)
    if angle > 0.0:
        bmesh.ops.dissolve_limit(bm, angle_limit=angle, verts=bm.verts, edges=bm.edges)
    low, seen = None, set()
    for e in bm.edges:                                              # each opening: the open edges that hang together
        if not e.is_boundary or e in seen:
            continue
        ring, todo = [], [e]
        seen.add(e)
        while todo:
            x = todo.pop()
            ring.append(x)
            for v in x.verts:
                for y in v.link_edges:
                    if y.is_boundary and y not in seen:
                        seen.add(y)
                        todo.append(y)
        z = min((m @ v.co).z for x in ring for v in x.verts)
        if low is None or z < low[0]:
            low = z, ring
    if low is not None and low[0] > floor + 1e-6:
        inv = m.inverted()
        for v in bmesh.ops.extrude_edge_only(bm, edges=low[1])['geom']:
            if isinstance(v, bmesh.types.BMVert):                   # the new edge: straight under the old one, on the floor
                x = m @ v.co
                x.z = floor
                v.co = inv @ x
    bm.to_mesh(me)
    bm.free()
    me.name = f'{head.name} Collision Proxy'
    ob = bpy.data.objects.new(me.name, me)
    context.scene.collection.objects.link(ob)
    ob.matrix_world = m.copy()
    ob.display_type = 'WIRE'
    ob.hide_render = True
    ob['hs_made'] = 'proxy'                                         # (1.2.141: never guessed as a head, heads.made)
    return ob


class HAIRMESH_OT_collision_proxy(bpy.types.Operator):
    """Make a collision proxy of the head for Rest On Body: a lighter copy of it, a mesh of its own, with its open bottom edge continued straight down to the floor. A cut bust then stands for a whole body, and hair past the end of a shoulder hangs beside it instead of turning in under the bust. The head is not changed. Name the proxy in Rest On Body's Body field"""
    bl_idname = 'hairmesh.collision_proxy'
    bl_label = 'Make Collision Proxy'
    bl_options = {'REGISTER', 'UNDO'}

    head: StringProperty(name='Head', default='',
                         description="The mesh to copy: a bust cut off under the shoulders, a head cut off at the neck. Empty: the project's head, or the one in Hair from Shapes > Head")
    angle: FloatProperty(name='Simplify', default=PROXY_ANGLE, min=0.0, max=math.radians(30.0), subtype='ANGLE',
                         description="Faces within this angle of each other become one, as Decimate's Planar does: fewer faces, the same silhouette (0 keeps every face)")
    floor: FloatProperty(name='Floor', default=0.0, subtype='DISTANCE', unit='LENGTH',
                         description='The height the proxy goes down to (world Z)')

    def draw(self, context):
        lay = self.layout
        lay.use_property_split = True
        lay.prop_search(self, 'head', bpy.data, 'objects')
        lay.prop(self, 'angle')
        lay.prop(self, 'floor')

    def execute(self, context):
        if self.head:
            head = bpy.data.objects.get(self.head)
        else:
            root = session.find_root(context)
            head = hair_head(context, root) if root is not None else getattr(context.scene, 'hs_surface', None)
        if head is None or head.type != 'MESH':
            self.report({'WARNING'}, "Make Collision Proxy needs the head to copy: name it in Head, or set the project's head")
            return {'CANCELLED'}
        ob = collision_proxy(context, head, self.angle, self.floor)
        self.report({'INFO'}, f"{ob.name}: {len(ob.data.polygons)} faces. Name it in Rest On Body's Body field")
        return {'FINISHED'}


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
                         description="After the joins, a curve that does not end where the curves beside it end is left out. A stub: the lock runs on past its end by more than the rest of this share (at 0.8, 20 %) of the length of the curves beside it, as a loop does that ends where a triangle merges its column into the next one. A stray: its end is that far past theirs, or away from every other curve. Either would fold the walls beside it. A curve that rounds the lock's tip and runs back along the other curves, against them, is cut where it turns, and the part up to the turn is kept. A curve that ends where its lock ends stays however short it is: the curves of a pointed lock that meet in its tip, or of a sheet with a slanted hem. Where the lock ends is read off the curves that run on furthest beside the curve's end, so half of them can be stubs (0: keep every curve). With Closed walls use 0.8: a curve that ends well before the curves beside it stretches the walls between them, and strands run across the lock. A curve that begins in the air, past the rim of the hair cap (or of the head, without a cap), where the curves beside its beginning are already that far along, is left out too: hair begins on the scalp, and such a curve is a piece of a lock that began higher up. With Root End Hangs From Tie a curve is measured from its root under the tie, its way from the tie to where it begins included, against all the object's curves: a piece that begins low on the lock and reaches its end stays, and one that ends well above the others goes")
    merge_roots: FloatProperty(name='Merge Roots', default=0.0, min=0.0, max=0.01, subtype='DISTANCE', unit='LENGTH',
                               description="Leave out interior curves whose roots are closer than this to a neighbour. Use for duplicate roots in imported loops. Zero keeps every root")
    spread_roots: FloatProperty(name='Spread Roots', default=0.0, min=0.0, max=0.01, subtype='DISTANCE', unit='LENGTH',
                                description="Move neighbouring roots that are closer than this apart along the root row, as little as it takes; roots with room stay, and so do the tips. Hair grows between neighbouring roots, so none grows where curves share a root (a fan from one point, a whorl). The roots to either side of one curve that are closer than this are set apart too. With Root End Hangs From Tie, curves whose places in the tie's opening (and so their roots) are closer than this are set apart there, in their order round the lock. Zero keeps every root")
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
                            description='Root End Tips At: the mesh the hair is gathered into (a bun, a ponytail), or a bun\'s gather point; each curve ends at its end nearer it')
    tie: StringProperty(name='Tie', default='',
                        description='Root End Hangs From Tie: the elastic the hair hangs from, its hole along its local Z (a torus as added, or an Empty at the spot). A curve that passes the tie between its ends is cut there into two')
    fill: FloatProperty(name='Opening Fill', default=TIE_FILL, min=0.05, max=1.0, subtype='FACTOR',
                        description="Root End Hangs From Tie: how much of the tie's opening the lock fills where it passes through. The curves keep their places round the lock, scaled to this share of the hole (never enlarged), and their roots lie the same way under the tie. Lower draws the lock in, away from the band; higher spreads its roots wider")
    keep_points: BoolProperty(name='Keep Every Traced Point', default=False,
                              description="Root End Hangs From Tie: each curve ends in its whole spline, point for point. Off, the points inside the tie's opening and a hook (a first point or two that step off the way the line runs on) are left out, and the report counts them. The roots and the places in the opening are the same either way: only the way from the opening to each line's first point changes. A kept hook or a traced point on the tie's band can make a sharp join: the report names them, so check those curves before growing. Anchors is not used. Points within 0.1 mm of the point before are still merged (no step between them), and Leave Out Stubs still leaves out the curves it finds: 0 keeps every curve")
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
        lay.prop(self, 'spread_roots')
        keeping = self.root_end == 'TIE' and self.keep_points
        row = lay.row()
        row.active = not keeping                                    # (Keep Every Traced Point keeps the splines' points)
        row.prop(self, 'anchors')
        lay.prop(self, 'root_end')
        if self.root_end == 'TIPS_AT':
            lay.prop_search(self, 'tips_at', bpy.data, 'objects')
        if self.root_end == 'TIE':
            lay.prop_search(self, 'tie', bpy.data, 'objects')
            lay.prop(self, 'fill')
            lay.prop(self, 'keep_points')
            if keeping and self.stubs > 0:
                lay.label(text='Leave Out Stubs still applies: 0 keeps every curve', icon='INFO')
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
        cap = getattr(context.scene, 'hs_cap', None)                # Hair from Shapes' hair cap, where the scene has one
        surface = cap if cap is not None and cap.type == 'MESH' else skull   # (where hair from a tie is rooted)
        target = bpy.data.objects.get(self.tips_at) if self.root_end == 'TIPS_AT' else None
        if self.root_end == 'TIPS_AT' and (target is None or target.type not in ('MESH', 'EMPTY')):
            self.report({'WARNING'}, 'Root End Tips At needs a mesh (or a bun\'s gather point) in Tips At')
            return {'CANCELLED'}
        made, nwalls, short, stubs, astray, late, merged, spread, turned = [], 0, 0, 0, 0, 0, 0, 0, 0
        unsure, kinks, eased, ending, lacking = 0, 0, 0, 0, 0.0
        keeping = tie is not None and self.keep_points              # (1.2.174: through_tie(keep_points=True))
        fill = TIE_FILL if abs(self.fill - TIE_FILL) < 1e-6 else self.fill     # (the property's float32 0.7: TIE_FILL)
        doubled, tiny, cut_pts, cut_lines, hooked, on_band = 0, 0, 0, 0, 0, 0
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
                ways = {}
                lines = tie_lines(lines, tie, ways)
                unsure += len(ways['unsure'])
            if fit is not None:                                     # after the joins: a fit can bring apart ends together
                lines = [fit(l) for l in lines]
            if keeping:                                             # (no step: merged before anything measures the lines)
                deduped = [dedupe(l) for l in lines]
                doubled += sum(len(a) - len(b) for a, b in zip(lines, deduped) if len(b) >= 2)
                tiny += sum(len(l) < 2 for l in deduped)
                lines = [l for l in deduped if len(l) >= 2]
            if tie is None:                                         # (tie_lines set each curve's root at the tie)
                lines = roots_first(lines, head, self.root_end, target)     # before the stubs: they are judged by their ends
            if self.stubs > 0 and len(lines) > 2:
                lengths = None
                if tie is not None:                                 # judged by the curves they will be (tie_lengths())
                    try:
                        lengths = tie_lengths(lines, tie, surface, skull, fill=fill, keep_points=keeping)
                    except ValueError as e:
                        self.report({'WARNING'}, str(e))
                        return {'CANCELLED'}
                if tie is None:                                     # (tie_lines cut those of hair from a tie)
                    lines, cut = cut_turned_back(lines, self.stubs)
                    turned += cut
                free = begins_in_air(lines, surface) if tie is None and surface is not None else None
                verdict = judge_ends(lines, self.stubs, lengths, free)
                lacks = [s for s, v in zip(ends_short(lines, lengths), verdict) if not v and s > ENDS_SHORT]
                ending += len(lacks)
                lacking = max([lacking] + lacks)
                lines = [l for l, v in zip(lines, verdict) if not v]
                stubs += verdict.count('short')
                astray += verdict.count('off')
                late += verdict.count('late')
            if self.anchors >= 2 and not keeping:
                lines = [[Vector(p) for p in resample(l, self.anchors)] for l in lines]
            deduped = [dedupe(l) for l in lines]
            tiny += sum(len(l) < 2 for l in deduped)                # (said in the report: a piece with no step)
            lines = [l for l in deduped if len(l) >= 2]
            if not lines:
                continue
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
            if self.spread_roots > 0 and tie is None:
                lines, moved = spread_roots(lines, self.spread_roots, self.walls == 'CLOSED')
                spread += moved
            if tie is not None:
                try:
                    ways = {}
                    traced = [len(l) for l in lines]
                    lines = through_tie(lines, tie, surface, fill, head=skull, report=ways, gap=self.spread_roots,
                                        closed=self.walls == 'CLOSED', keep_points=keeping)
                    kinks += len(ways['kinks'])
                    eased += len(ways['eased'])
                    spread += len(ways['apart'])                    # (with a tie, set apart in the opening, 1.2.159)
                    cut_pts += sum(k for _i, k in ways['dropped'])  # (1.2.168: what the routing left out, none kept)
                    cut_lines += len(ways['dropped'])
                    hooked += len(ways['hooks_kept'])
                    on_band += len(ways['band'])
                except ValueError as e:
                    self.report({'WARNING'}, str(e))
                    return {'CANCELLED'}
                if keeping:                                         # (the way merged into the line, never the line)
                    lines = [dedupe_ahead(l, n) for l, n in zip(lines, traced)]
                else:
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
            msg += f' ({stubs} stub{"s" if stubs != 1 else ""} left out: the lock runs on past their ends)'
        if astray:
            msg += f' ({astray} left out that end{"s" if astray == 1 else ""} off the lock)'
        if late:
            msg += f' ({late} left out that begin{"s" if late == 1 else ""} in the air part-way down the lock)'
        if ending:
            msg += (f' ({ending} kept that end{"s" if ending == 1 else ""} short of the lines beside '
                    f'{"it" if ending == 1 else "them"}, by up to {lacking:.0%}: Leave Out Stubs over '
                    f'{1 - lacking:.2f} leaves the shortest out)')
        if turned:
            msg += f' ({turned} cut where {"it turns" if turned == 1 else "they turn"} back along the lock)'
        if unsure:
            msg += (f' ({unsure} with both ends about as far from the tie and no line beside '
                    f'{"it" if unsure == 1 else "them"} to tell the root end: check {"it" if unsure == 1 else "them"})')
        if kinks:
            msg += (f' ({kinks} with a doubled point, a sharp turn or an S-bend on the way from the tie: '
                    f'check {"it" if kinks == 1 else "them"})')
        if eased:
            msg += f' ({eased} with the way from the tie rounded where it bent sharply)'
        msg += tie_points_message(cut_pts, cut_lines, hooked, on_band, doubled, tiny,
                                  keeping and self.anchors >= 2)
        if merged:
            msg += f' ({merged} merged into a neighbour at a shared root)'
        if spread:
            msg += f' ({spread} root{"s" if spread != 1 else ""} spread apart)'
        G.panelsRendered(P, made[-1].id)
        return select.commit(context, root, P, sel=Selection([c.id for c in made], []), report=self.report, msg=msg,
                             full=True, after_save=lambda: ops_groups.sync_collections(context, root, P))


def tie_points_message(cut_pts, cut_lines, hooked, on_band, doubled, tiny, anchors_unused=False):
    """what Curves to Hair Shapes says of the traced points round a tie (1.2.174): each part only when it is not 0.
    cut_pts traced points left out on cut_lines curves (Keep Every Traced Point off), hooked curves that keep a hook,
    on_band curves with a traced point on a mesh tie's band, doubled points merged as no step, tiny pieces left out
    with no step at all, and anchors_unused when Anchors was set but every traced point was kept."""
    def n(k, one, many):
        return f'{k} {one if k == 1 else many}'
    msg = ''
    if cut_pts:
        msg += (f' ({n(cut_pts, "traced point", "traced points")} on {n(cut_lines, "curve", "curves")} left out at the '
                f'tie, inside its opening or as a hook: Keep Every Traced Point keeps them)')
    if hooked:
        msg += (f' ({n(hooked, "keeps a hook", "keep a hook")}, a first step off the line: if one grows as a spike, '
                f'turn Keep Every Traced Point off)')
    if on_band:
        msg += (f' ({n(on_band, "has a traced point", "have traced points")} on the tie\'s band: check '
                f'{"its join" if on_band == 1 else "their joins"} or move {"it" if on_band == 1 else "them"} off the cord)')
    if doubled:
        msg += f' ({n(doubled, "doubled point", "doubled points")} merged: within 0.1 mm of the point before, no step)'
    if tiny:
        msg += f' ({n(tiny, "piece", "pieces")} left out: every point within 0.1 mm of the first, no step to make a curve)'
    if anchors_unused:
        msg += ' (Anchors not used: every traced point kept)'
    return msg


def menu_func_convert(self, context):
    """Object > Convert > Hair Shapes Curves"""
    self.layout.operator(HAIRMESH_OT_curves_to_shapes.bl_idname, text='Hair Shapes Curves', icon='CURVE_DATA')


def register():
    bpy.utils.register_class(HAIRMESH_OT_curves_to_shapes)
    bpy.utils.register_class(HAIRMESH_OT_rest_on_body)
    bpy.utils.register_class(HAIRMESH_OT_through_head)
    bpy.utils.register_class(HAIRMESH_OT_collision_proxy)
    bpy.types.VIEW3D_MT_object_convert.append(menu_func_convert)


def unregister():
    bpy.types.VIEW3D_MT_object_convert.remove(menu_func_convert)
    bpy.utils.unregister_class(HAIRMESH_OT_collision_proxy)
    bpy.utils.unregister_class(HAIRMESH_OT_through_head)
    bpy.utils.unregister_class(HAIRMESH_OT_rest_on_body)
    bpy.utils.unregister_class(HAIRMESH_OT_curves_to_shapes)
