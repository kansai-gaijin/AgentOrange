# SPDX-License-Identifier: GPL-3.0-or-later
"""Old buns and braids made editable (1.2.149), as hair_shapes.py's hs.make_editable().

A bun or a hanging braid made by the Braided Bun or Braid buttons (or hs.bun() / hs.braid()) before buns became shapes
is a section of fixed strand locks (`<section>_strand0` ...): its curve was hidden, its ball never kept.
make_editable() turns one into today's shapes, its hair kept:
  - The path is rebuilt from the strands: each strand's offset from it lies in the plane square to the path there, and
    the offsets of the strands (three, or a rope's 2-6) add up to nothing (sin over three phases a third of a turn
    apart sums to 0, and so does sin 2x), so where the plane through a point of the path cuts the strands, their mean
    is that point. rebuild_path() pairs the strands by length from where they meet, then settles each point with its
    own plane (lock() resampled each strand by its own length, so a strand's n-th point is not the others' n-th: the
    plain mean of the n-th points is off by a few mm; the planes' is not). The ends: braid() eases the strands in
    over the first 4 % (out over the last 5 % before a tail), their spread growing in step with the distance, so a
    line through it meets zero at the end.
  - The widths come from the strands' radii (braid() set them per point, lock() kept them); a braid's weave cycles
    from the strands' phase round the path; its tail from how far its first strand hangs past the elastic.
  - A braid: its path becomes a curve with the AO Braid Weave on it (braid_live()).
  - A bun: bun() itself fitted to the path (_bun_model(): bun_path(), its coils pressed onto the scalp and off the
    head as bun() pressed them; first guess from an ellipsoid and a spiral through the middle of the coil). It becomes
    a Ball bun shape with its covering (Braid, or a Rope of as many strands) at Set in 0, which winds bun_path() round
    the same ball. Turns within 1.5 % of the Bun button's own (0: as many as fit) are taken as that; a bun standing
    straight out of the scalp (the button's) and round numbers are tried, and kept when the strands fit them as well
    (within a tenth). Where bun() pressed a coil onto the scalp it is a few tenths of a millimetre off at worst: a coil
    point over the edge between two faces is equally near both, and which face's normal pressed it went by the last
    bits of the numbers (a ball moved a ten-thousandth of a millimetre moved a pressed coil 0.36 mm). A bun no Ball
    covering winds (wound with another Underside than 160 degrees, or its strands moved by hand) is left as it is,
    with a message saying why.
The section's hair is kept and reads the new strands. The gathered locks of an old bun stay as they were (fixed)."""
import math
import re

import bpy
import numpy as np
from mathutils import Vector

try:
    from . import bun_braid as bb
except ImportError:  # imported as a plain script beside hair_shapes.py
    import bun_braid as bb

STRAND = re.compile(r"^(?P<name>.*)_strand(?P<k>\d+)$")
STEP = 0.002


def _hs():
    return bb._hs()


def old_parts(coll):
    """(strands in order, tail locks, gathered locks) of an old bun or braid section, or None when it is not one (a
    section of today's shapes, or no strands)."""
    if coll is None or coll.get(bb.KIND):
        return None
    strands, tails, gathered = {}, [], []
    for o in coll.objects:
        if o.type != "CURVE" or o.get(bb.MADE_FOR) is not None:
            continue
        m = STRAND.match(o.name)
        if m:
            strands[int(m["k"])] = o
        elif "_tail" in o.name:
            tails.append(o)
        elif "_gather" in o.name:
            gathered.append(o)
    if len(strands) < 2 or sorted(strands) != list(range(len(strands))):
        return None
    return [strands[k] for k in sorted(strands)], sorted(tails, key=lambda o: o.name), gathered


def section_of(ob):
    """the old bun or braid section `ob` (a strand, a lock or its hair) belongs to, or None"""
    if ob is None:
        return None
    colls = list(ob.users_collection)
    if ob.type == "CURVES":
        colls = list(_hs()._shape_collections(ob)) + colls
    return next((c for c in colls if old_parts(c) is not None), None)


def _world(o):
    mw = o.matrix_world
    return [mw @ Vector(p.co[:3]) for p in o.data.splines[0].points]


def _dense(o):
    """a strand's points in the world, four times as many along the Catmull-Rom curve through them (as lock() drew)"""
    pts = _world(o)
    return np.array([tuple(p) for p in _hs()._smooth(pts, 4 * len(pts))])


PASSES = 1  # the ramp's line: once through all of it (a second pass without the ends' 3 mm moved them further off)
CLEAR = 0.003  # the path's ends are drawn from the points past this much of it (see _ends)
AHEAD = 40  # a plane's cut is looked for this many points (of a strand's dense polyline: about 2 cm) past the last


def _cut(d, p, t, near, lo, reach, ahead=AHEAD):
    """where the polyline d crosses the plane through p square to t: the crossing at index lo .. lo + ahead nearest
    `near` and within `reach` of it, as (point, index), or None. (Only a little ahead: a bun's next coil crosses the
    same plane a turn later.)"""
    hi = min(len(d), lo + ahead)
    s = (d[lo:hi] - p) @ t
    sign = np.sign(s)
    idx = np.nonzero(sign[:-1] * sign[1:] <= 0)[0]
    s = np.concatenate([np.zeros(lo), s])
    idx = idx + lo
    best = None
    for j in idx:
        a, b = s[j], s[j + 1]
        f = a / (a - b) if a != b else 0.0
        q = d[j] + (d[j + 1] - d[j]) * f
        dist = float(np.linalg.norm(q - near))
        if dist < reach and (best is None or dist < best[0]):
            best = (dist, q, int(j))
        elif best is not None and j > best[2] + 40:
            break
    return None if best is None else (best[1], best[2])


def _catch_up(ds, cur, q, window=4 * AHEAD):
    """the cursors moved on to each strand's nearest point to q a little way ahead (after a plane missed a strand: the
    next looks from there, not from where the miss left them)"""
    out = []
    for d, c in zip(ds, cur):
        seg = d[c:c + window]
        j = c + int(np.argmin(np.linalg.norm(seg - q, axis=1))) if len(seg) else c
        out.append(max(c, j - 8))
    return out


def _meet(ds, frac=0.25):
    """where the strands meet at the start of the path: braid() gathers them there (and once before, half-way along the
    lead up from the scalp): the last point of near-nothing spread among the first `frac` of the first strand's
    points, the others' nearest to it; (point, index on each strand, spread)"""
    d0 = ds[0]
    rows = []
    for j in range(max(int(frac * len(d0)), 2)):
        p = d0[j]
        others = [int(np.argmin(np.linalg.norm(d - p, axis=1))) for d in ds[1:]]
        pts = [p] + [d[i] for d, i in zip(ds[1:], others)]
        m = np.mean(pts, axis=0)
        rows.append((max(float(np.linalg.norm(q - m)) for q in pts), m, [j] + others))
    least = min(r[0] for r in rows)
    pick = [r for r in rows if r[0] <= max(0.0003, 1.5 * least)][-1]
    return pick[1], pick[2], pick[0]


def _resample(pts, step):
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + (b - a).length)
    n = max(2, int(cum[-1] / step) + 1)
    out, j = [], 0
    for k in range(n):
        t = cum[-1] * k / (n - 1)
        while j < len(cum) - 2 and cum[j + 1] < t:
            j += 1
        f = (t - cum[j]) / ((cum[j + 1] - cum[j]) or 1.0)
        out.append(pts[j].lerp(pts[j + 1], f))
    return out


def _synced(ds, start, step=0.001):
    """a first, rough middle of the strands: their points as far along each from where they meet, averaged (over a
    weave cycle the strands are equally long, so this drifts back and forth a little and no further). Ends where they
    meet again (the elastic, a tail after it: True) or where a strand ends (no tail: their last points lie square to
    the path's end and their mean is it: False). Returns (points, the largest spread, whether they met)."""
    curves = []
    for d, i in zip(ds, start):
        seg = d[i:]
        cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(seg, axis=0), axis=1))])
        curves.append((seg, cum))
    length = min(c[-1] for _s, c in curves)
    out, widest, low = [], 0.0, None
    for a in np.arange(step, length, step):
        pts = [np.array([np.interp(a, cum, seg[:, j]) for j in range(3)]) for seg, cum in curves]
        m = np.mean(pts, axis=0)
        spread = max(float(np.linalg.norm(q - m)) for q in pts)
        out.append(Vector(m))
        if widest > 0.004 and len(out) > 20 and spread < 0.25 * widest:  # gathered again: the elastic, at the least
            if low is None or spread < low[0]:
                low = (spread, len(out))
            continue
        if low is not None:  # past it, the tail fans out
            return out[:low[1]], widest, True
        widest = max(widest, spread)
    if low is not None:
        return out[:low[1]], widest, True
    while len(out) > 2 and min(float(np.linalg.norm(np.array(tuple(out[-1])) - d[-1])) for d in ds) < 0.004:
        out.pop()
    return out + [Vector(np.mean([d[-1] for d in ds], axis=0))], widest, False


def _tangents(path, k=6):
    """the path's way at each point: a cubic through the points within k of it (fewer at the ends), its slope there"""
    pts = np.array([tuple(p) for p in path])
    cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    out = []
    for i in range(len(pts)):
        a, b = max(0, i - k), min(len(pts), i + k + 1)
        s = cum[a:b] - cum[i]
        deg = min(3, b - a - 1)
        t = Vector([np.polyval(np.polyder(np.polyfit(s, pts[a:b, j], deg)), 0.0) for j in range(3)])
        out.append(t.normalized())
    return out


def rebuild_path(strands, step=STEP, settle=6):
    """The path a braid (or a rope) was woven along, rebuilt from its strand objects (world space): a rough middle from
    where they meet at the start (_rough), smoothed and a point every `step`, then each point settled with its own
    plane (`settle` rounds): the mean of where the plane through it, square to the path there (_tangents), cuts the
    strands. Ends where the strands meet again (the elastic, before a tail) or, with no tail, at the mean of their
    ends. Returns (points, the largest spread of the strands round it)."""
    ds = [_dense(o) for o in strands]
    p, start, _s = _meet(ds)
    rough, widest, met = _synced(ds, start)
    rough = [Vector(p)] + rough
    k = 6  # smoothed over about a centimetre, the ends kept
    sm = [rough[0]] + [sum(rough[max(0, i - k):i + k + 1], Vector()) / len(rough[max(0, i - k):i + k + 1])
                       for i in range(1, len(rough) - 1)] + [rough[-1]]
    path = _resample(sm, step)[1:]  # (where the strands met is only roughly on the path: _ends puts the start)
    # how far a strand strays from the path: at most 0.7 of the braid's width (side 0.5, depth 0.45), its width at
    # most 1 / 0.40 of a strand's thickness: twice the thickest strand's radius, and a little
    reach = 2.0 * max(p.radius for o in strands for p in o.data.splines[0].points) + 0.001
    path = _settle(ds, start, path, settle, reach, fixed=(False, not met))
    path = _ends(ds, start, path, met, reach)
    # again with the ends in place: the points next to them get a way read from both sides
    path = _settle(ds, start, path, 3, reach, fixed=(True, True))
    return _ends(ds, start, path, met, reach), widest


def _settle(ds, start, path, rounds, reach, fixed=(False, False)):
    """each point moved to the mean of where the plane through it, square to the path there, cuts the strands;
    `rounds` times. fixed: keep the first / last point where it is."""
    for _r in range(rounds):
        tans = _tangents(path)
        cur = [max(i - 4, 0) for i in start]
        new = []
        for i, (q, t) in enumerate(zip(path, tans)):
            if (i == 0 and fixed[0]) or (i == len(path) - 1 and fixed[1]):
                new.append(q)
                continue
            cuts = []
            for j, d in enumerate(ds):
                c = _cut(d, np.array(tuple(q)), np.array(tuple(t)), np.array(tuple(q)), cur[j], reach)
                if c is None:
                    break
                cuts.append(c)
            if len(cuts) < len(ds):
                new.append(q)
                cur = _catch_up(ds, cur, np.array(tuple(q)))
                continue
            cur = [max(c[1] - 2, 0) for c in cuts]
            new.append(Vector(np.mean([c[0] for c in cuts], axis=0)))
        path = new
    return path


def _spreads(ds, start, path, reach):
    """each point's strands' root-mean-square distance from it in its plane (None where a plane misses a strand)"""
    tans = _tangents(path)
    p0 = np.array(tuple(path[0]))  # each strand looked at from its point nearest the first (a part of the path)
    cur = [max(i + int(np.argmin(np.linalg.norm(d[i:] - p0, axis=1))) - 8, i) for d, i in zip(ds, start)]
    out = []
    for q, t in zip(path, tans):
        cuts = [_cut(d, np.array(tuple(q)), np.array(tuple(t)), np.array(tuple(q)), c, reach) for d, c in zip(ds, cur)]
        if any(c is None for c in cuts):
            out.append(None)
            cur = _catch_up(ds, cur, np.array(tuple(q)))
            continue
        cur = [max(c[1] - 2, 0) for c in cuts]
        out.append(math.sqrt(sum(float(np.sum((c[0] - np.array(tuple(q))) ** 2)) for c in cuts) / len(cuts)))
    return out


def _ends(ds, start, path, met, reach):
    """The path's first point (and with a tail, its last) where it truly is: braid() eases the strands in over the
    first 4 % of the path (out over the last 5 % before a tail), their spread round it growing in step with the
    distance along it (the sum of the strands' squared offsets is the same at every phase), so a line through the
    spreads on that ramp meets zero at the end; the end goes there, on a quadratic through the path's next points."""
    rms = _spreads(ds, start, path, reach)
    top = max((r for r in rms if r is not None), default=0.0)
    if not top:
        return path

    def zero(seg, base, top, after):
        """where the spread along `seg` (points of the path, `base` its arc length at seg[0]) would reach zero: a line
        through the spreads between 0.1 and 0.85 of `top` (the full spread beside it), read every half millimetre;
        then again without those within CLEAR of that end (where the strands' samples round off their bend)"""
        fine = _resample(seg, 0.0005)
        r = _spreads(ds, start, fine, reach)
        c = _cum(fine)
        known = [i for i in range(len(fine)) if r[i] is not None]
        if not known:
            return None
        least = min(known, key=lambda i: r[i])  # the braid's side of it only (not the lead from the scalp, or the tail)
        side = [i for i in known if (i >= least if after else i <= least)]
        on = [(base + c[i], r[i]) for i in side if 0.1 * top < r[i] < 0.85 * top]
        end = None
        for _pass in range(PASSES):
            use = [(x, y) for x, y in on if end is None or abs(x - end) > CLEAR]
            if len(use) < 3:
                return end
            slope, icpt = np.polyfit([x for x, _y in use], [y for _x, y in use], 1)
            if abs(slope) < 1e-9:
                return end
            end = -icpt / slope
        return end

    cum = _cum(path)
    n = len(path)
    t0 = (path[1] - path[0]).normalized()
    s0 = zero([path[0] - t0 * 0.006] + path[:12], cum[0] - 0.006,
              max((x for x in rms[12:20] if x is not None), default=top), True)
    if s0 is not None:  # the strands' samples round off their bend in the first few mm: read from past it
        keep = [i for i in range(n) if cum[i] > s0 + CLEAR]
        fit = [i for i in keep if cum[i] < s0 + 0.020]
        if len(fit) >= 2 and len(keep) >= 2:
            path = [_at(path, cum, fit, s0)] + [path[i] for i in keep]
    if met:
        rms = _spreads(ds, start, path, reach)
        cum = _cum(path)
        n = len(path)
        t1 = (path[-1] - path[-2]).normalized()
        s1 = zero(path[n - 12:] + [path[-1] + t1 * 0.006], cum[n - 12],
                  max((x for x in rms[max(0, n - 20):n - 12] if x is not None), default=top), False)
        if s1 is not None:
            keep = [i for i in range(n) if cum[i] < s1 - CLEAR]
            fit = [i for i in keep if cum[i] > s1 - 0.020]
            if len(fit) >= 2 and len(keep) >= 2:
                path = [path[i] for i in keep] + [_at(path, cum, fit, s1)]
    return path


def _at(path, cum, idx, s):
    """the path at arc length s, by a quadratic through its points idx (s a little past them)"""
    xs = np.array([cum[i] for i in idx])
    pts = np.array([tuple(path[i]) for i in idx])
    deg = min(2, len(idx) - 1)
    return Vector([float(np.polyval(np.polyfit(xs, pts[:, j], deg), s)) for j in range(3)])


def _offsets(strands, path):
    """each path point's strands' offsets from it (in its plane square to the path), their radii there and the path's
    way: (offsets, radii, way) per point, None where a plane misses a strand (and at the ends)"""
    ds = [_dense(o) for o in strands]
    radii = []
    for o in strands:
        r = [p.radius for p in o.data.splines[0].points]
        radii.append(np.interp(np.linspace(0, len(r) - 1, 4 * len(r)), np.arange(len(r)), r))
    reach = 2.0 * max(p.radius for o in strands for p in o.data.splines[0].points) + 0.001
    p0 = np.array(tuple(path[0]))
    cur = [max(int(np.argmin(np.linalg.norm(d - p0, axis=1))) - 8, 0) for d in ds]
    tans = _tangents(path)
    out = []
    for i in range(1, len(path) - 1):
        q, t = np.array(tuple(path[i])), np.array(tuple(tans[i]))
        cuts = [_cut(d, q, t, q, c, reach) for d, c in zip(ds, cur)]
        if any(c is None for c in cuts):
            out.append(None)
            cur = _catch_up(ds, cur, q)
            continue
        cur = [max(c[1] - 2, 0) for c in cuts]
        out.append(([Vector(c[0]) - path[i] for c in cuts], [float(r[min(c[1], len(r) - 1)]) for r, c in zip(radii, cuts)],
                    tans[i]))
    return [None] + out + [None]


def strand_widths(strands, sr):
    """(width at the top, width at the end, whether it has a tail) read from the strands' radii, which braid() set per
    point and lock() kept as they were: sr x width x (0.75 + 0.25 x ease), the ease 0 where the strands are gathered
    (at the tie; at the elastic before a tail). With roots on the cap the first two points are the lead from the scalp
    (0.6 and 0.75 x sr x the top width), and the tail begins at the elastic, the thinnest point of the second half."""
    w0s, w1s, tails = [], [], []
    for o in strands:
        r = [p.radius for p in o.data.splines[0].points]
        rooted = len(r) > 3 and abs(r[1] / max(r[0], 1e-12) - 1.25) < 1e-3
        w0s.append(r[0] / ((0.6 if rooted else 0.75) * sr))
        # the elastic: the first dip in the second half (the tail swells past it, then thins to its tip)
        j = next((j for j in range(len(r) // 2, len(r) - 1) if r[j] < r[j - 1] and r[j] <= r[j + 1]), len(r) - 1)
        tail = j < len(r) - 1
        w1s.append(r[j] / ((0.75 if tail else 1.0) * sr))
        tails.append(tail)
    return float(np.median(w0s)), float(np.median(w1s)), any(tails)


def _cum(path):
    c = [0.0]
    for a, b in zip(path, path[1:]):
        c.append(c[-1] + (b - a).length)
    return c


def _cycles(offs, cum, path, w0, w1, ups, rope=False):
    """weave cycles along the path: the strands' phase round it (braid(): strand k at side 0.5 w sin(th + 2 pi k/3),
    th growing by 1/width along it), read with the first of `ups` (functions of the point) that fits their depth.
    A rope's: its first strand's angle round the path (side 0.5 w cos th, depth 0.5 w sin th)."""
    wid = [w0 + (w1 - w0) * (c / cum[-1]) ** 0.85 for c in cum]
    inv = _cum_inv(cum, wid)
    best = None
    for up in ups:
        th, x, bad = [], [], 0.0
        for o, c, p, s in zip(offs, cum, path, inv):
            t = c / cum[-1]
            if o is None or not 0.06 < t < 0.94:
                continue
            vec, _r, tan = o
            side = tan.cross(up(p))
            if side.length < 1e-6:
                continue
            side.normalize()
            dvec = side.cross(tan).normalized()
            n = len(vec)
            if rope:
                th.append(math.atan2(vec[0].dot(dvec), vec[0].dot(side)))
                x.append(s)
                continue
            z = sum(complex(v.dot(side), 0) * complex(math.cos(2 * math.pi * k / n), -math.sin(2 * math.pi * k / n))
                    for k, v in enumerate(vec))
            a = math.atan2((1j * z).imag, (1j * z).real)
            th.append(a)
            x.append(s)
            depth = sum(v.dot(dvec) * math.sin(2 * (a + 2 * math.pi * k / n)) for k, v in enumerate(vec))
            bad += -depth  # the depth term follows sin 2 th with a positive Depth
        if len(th) < 8:
            continue
        th = np.unwrap(np.array(th))
        slope = np.polyfit(np.array(x), th, 1)[0]
        cyc = abs(slope) * inv[-1] / (2 * math.pi)
        if best is None or bad < best[0]:
            best = (bad, cyc)
    return best[1] if best else None


def _cum_inv(cum, wid):
    inv = [0.0]
    for i in range(1, len(cum)):
        inv.append(inv[-1] + (cum[i] - cum[i - 1]) * (1 / wid[i] + 1 / wid[i - 1]) / 2)
    return inv


def _simplify(path, tol):
    """Douglas-Peucker: the points the polyline needs to stay within tol of itself"""
    pts = np.array([tuple(p) for p in path])
    keep = np.zeros(len(pts), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        seg = pts[b] - pts[a]
        ln = np.linalg.norm(seg)
        rel = pts[a + 1:b] - pts[a]
        if ln < 1e-12:
            dist = np.linalg.norm(rel, axis=1)
        else:
            u = seg / ln
            proj = np.clip(rel @ u, 0, ln)
            dist = np.linalg.norm(rel - np.outer(proj, u), axis=1)
        j = int(np.argmax(dist))
        if dist[j] > tol:
            m = a + 1 + j
            keep[m] = True
            stack += [(a, m), (m, b)]
    return [path[i] for i in np.nonzero(keep)[0]]


def _head_centre():
    head = getattr(bpy.context.scene, "hs_surface", None)
    if head is None:
        return None
    return head.matrix_world @ (sum((Vector(b) for b in head.bound_box), Vector()) / 8)


def _turning(path):
    tot = 0.0
    for i in range(1, len(path) - 1):
        a, b = path[i] - path[i - 1], path[i + 1] - path[i]
        if a.length > 1e-9 and b.length > 1e-9:
            tot += a.angle(b)
    return tot


def kind(coll, parts=None, path=None):
    """'bun' or 'braid' for an old section (a bun has gathered locks, a rope's strands, or a coil that turns round
    more than one and a half times)"""
    strands, _tails, gathered = parts or old_parts(coll)
    if gathered or len(strands) != 3:
        return "bun"
    if path is None:
        path, _w = rebuild_path(strands)
    return "bun" if _turning(path) > 3 * math.pi else "braid"


# ---------------------------------------------------------------- the ball of an old bun


def _fit_ellipsoid(pts):
    """an ellipsoid of revolution through points: (centre, axis, radius across, depth along the axis). A quadric's
    ten numbers by least squares, its centre and axis read off it, then refined on the points' distances."""
    x = np.asarray(pts)
    X, Y, Z = x[:, 0], x[:, 1], x[:, 2]
    D = np.stack([X * X, Y * Y, Z * Z, 2 * X * Y, 2 * X * Z, 2 * Y * Z, 2 * X, 2 * Y, 2 * Z, np.ones_like(X)], 1)
    _u, _s, vt = np.linalg.svd(D, full_matrices=False)
    q = vt[-1]
    A = np.array([[q[0], q[3], q[4]], [q[3], q[1], q[5]], [q[4], q[5], q[2]]])
    b = q[6:9]
    c = -np.linalg.solve(A, b)
    k = c @ A @ c - q[9]
    w, v = np.linalg.eigh(A / k)
    # the odd one out of the three is the axis (the other two match: round across)
    pairs = [(abs(w[1] - w[2]), 0), (abs(w[0] - w[2]), 1), (abs(w[0] - w[1]), 2)]
    i = min(pairs)[1]
    rest = [j for j in range(3) if j != i]
    axis = v[:, i]
    r = 1 / math.sqrt(abs(np.mean(w[rest])))
    depth = 1 / math.sqrt(abs(w[i]))
    return _refine(x, c, axis, r, depth)


def _ell_res(x, c, axis, r, depth):
    rel = x - c
    h = rel @ axis
    rho = np.linalg.norm(rel - np.outer(h, axis), axis=1)
    return np.sqrt((rho / r) ** 2 + (h / depth) ** 2) - 1.0


def _refine(x, c, axis, r, depth, rounds=30):
    def pack(c, axis, r, depth):
        th, ph = math.acos(max(-1.0, min(1.0, axis[2]))), math.atan2(axis[1], axis[0])
        return np.array([*c, th, ph, r, depth])

    def unpack(p):
        th, ph = p[3], p[4]
        return p[:3], np.array([math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th)]), p[5], p[6]

    p = pack(c, axis, r, depth)
    for _ in range(rounds):
        f = _ell_res(x, *unpack(p)) * r
        J = np.empty((len(x), 7))
        for j in range(7):
            e = np.zeros(7)
            e[j] = 1e-7
            J[:, j] = (_ell_res(x, *unpack(p + e)) * r - f) / 1e-7
        dp, *_ = np.linalg.lstsq(J, -f, rcond=None)
        p = p + dp
        if np.abs(dp).max() < 1e-10:
            break
    c, axis, r, depth = unpack(p)
    return c, axis, float(r), float(depth)


def default_turns(radius, squash, width, rope):
    """bun()'s Turns when none was given: as many as fit over the ball (160 to 15 degrees along a meridian), the coils
    pressed together (press x the braid's thickness apart)"""
    sr, press = (0.5, 0.6) if rope else (0.40, 0.75)
    mer = [(radius * math.sin(math.radians(160.0 - 145.0 * i / 200)),
            radius * squash * math.cos(math.radians(160.0 - 145.0 * i / 200))) for i in range(201)]
    climb = sum(math.dist(p, q) for p, q in zip(mer, mer[1:]))
    return max(1.0, climb / (press * (1 + 2 * sr) * (width[0] + width[1]) / 2))


def fit_ball(path, tie, scalp=None, turns_if=None, need=None, head=None, tuck=None):
    """bun()'s ball and spiral fitted to a bun's path: dict of base, axis, radius, squash, lift, turns, start
    (degrees), clockwise, and whether the turns were the default (turns_if(radius, squash): the Turns bun() takes when
    none is given; a fit within 1.5 % of it is taken as that, and the rest fitted again with it); and the worst
    distance of the path from the bun found.
    First an ellipsoid and a spiral through the middle of the coil (the coils against the head were pressed onto it,
    the end tucked in); then, with the scalp, bun() itself (_bun_model(): bun_path(), the coils pressed onto the
    scalp `need` off it and off `head`, the end tucked `tuck` in) fitted to the whole path: its settings are then the
    ones it was made with, to the fit's precision."""
    pts = np.array([tuple(p) for p in path])
    n = len(pts)
    keep = np.zeros(n, bool)
    keep[int(0.4 * n):int(0.85 * n)] = True
    for _r in range(5):
        c, axis, r, depth = _fit_ellipsoid(pts[keep])
        res = np.abs(_ell_res(pts, c, axis, r, depth) * r)
        keep2 = res < max(0.0001, 4 * float(np.median(res[keep])))
        keep2[:4] = keep2[-6:] = False
        if (keep2 == keep).all():
            break
        keep = keep2
    a = Vector(axis).normalized()
    if (Vector(tie) - Vector(c)).dot(a) > 0:  # the axis stands out of the head: the tie is on its other side
        a = -a
    c = Vector(c)
    u = Vector((0.0, 0.0, -1.0)) - a * -a.z
    u = u.normalized() if u.length > 1e-4 else a.orthogonal().normalized()
    v = a.cross(u).normalized()
    th, ph = [], []
    for p, k in zip(path, keep):
        if not k:
            continue
        rel = p - c
        h = rel.dot(a)
        rho = (rel - a * h).length
        th.append(math.atan2(rel.dot(v), rel.dot(u)))
        ph.append(math.atan2(rho / r, h / depth))
    th = np.unwrap(np.array(th))
    clockwise = bool(th[-1] < th[0])
    if clockwise:
        th = -th
    ph = np.array(ph)
    beta, alpha = np.polyfit(th, ph, 1)  # ph = alpha + beta th: from low (160) to high (15) over the turns
    low, high = math.radians(160.0), math.radians(15.0)
    turns = (high - low) / (2 * math.pi * beta)
    th0 = (low - alpha) / beta
    # bun_path() turns v round for a clockwise bun: its angles are counted the other way from the same zero, so the
    # unwrapped angles here, flipped, are its own
    sp = _spiral_fit(pts[keep], np.array(tuple(c)), np.array(tuple(a)), r, depth / r, th0, turns, clockwise)
    c, a, r, sq, th0, turns = sp
    p0 = np.array([*c, math.acos(max(-1.0, min(1.0, a[2]))), math.atan2(a[1], a[0]), r, sq, th0, turns])
    worst = float(np.linalg.norm(_spiral_res(pts[keep], p0, clockwise).reshape(-1, 3), axis=1).max())
    default = False
    if scalp is not None and need is not None:
        hs = _hs()
        srf = hs._surface(scalp)
        hsrf = hs._surface(head) if head is not None else None
        model = lambda q: _bun_model(q, clockwise, srf, hsrf, need, tuck or 0.0)
        try:
            p0, worst, share, use = _model_fit(pts, model, p0)
        except _Bad:  # (the first guess is no bun's)
            return None, float("inf")
        if turns_if is not None:
            d = turns_if(p0[5], p0[6])
            if abs(p0[8] - d) < 0.015 * d:  # the button's own: fitted again round it
                q, w, sh, u = _model_fit(pts, model, np.array([*p0[:8], d]), fixed=(8,))
                if w < worst + 0.00005:
                    p0, worst, share, use, default = q, w, sh, u, True
        # the Bun button stood a bun straight out of the scalp (its axis the scalp's normal at the base): tried so,
        # the rest fitted again round it, and kept when the strands cannot tell. bun() pressed the coils against the
        # head along the normal of the scalp's nearest face, which turns 6 degrees from one face to the next on a
        # 64-sided head, so the fit's cost jumps where a coil point changes faces: left free it stopped with the axis
        # a tenth of a degree off and the start a degree off, the pressed coils 0.45 mm off (1.2.149 to 1.2.153).
        q = p0
        for _again in range(2):  # (once more if the fit moved the base onto another face)
            try:
                q, w, sh, u = _model_fit(pts, model, _upright(q, srf), fixed=(3, 4, 8) if default else (3, 4))
            except _Bad:
                break
            if _upright(q, srf, 0.01) is None:
                continue
            f0, f1 = _both(pts[use], pts, model(p0)), _both(pts[use], pts, model(q))
            if f1 @ f1 <= 1.1 * (f0 @ f0) and w < worst + 0.00005 and sh >= share - 0.02:
                p0, worst, share, use = q, w, sh, u
            break
        # the Bun button's settings were mostly round numbers: tried rounded, kept when the strands cannot tell (the
        # lift rounded as it reads, or from the ball's centre; the start to the whole degree below and above: the
        # nearest of them)
        f0, best = _both(pts[use], pts, model(p0)), None
        deg = math.degrees(p0[7])
        for centre in (False, True):
            for start in sorted({math.floor(deg), math.ceil(deg)}):
                q = _rounded(p0, srf, turns_if if default else None, centre, start)
                try:
                    f1 = _both(pts[use], pts, model(q))
                except _Bad:
                    continue
                if f1 @ f1 <= 1.1 * (f0 @ f0) and (best is None or f1 @ f1 < best[0]):  # (as near as the fit, give
                    best = (f1 @ f1, q)                                                  # or take a tenth)
        if best is not None:
            p0 = best[1]
            worst = max(worst, float(np.linalg.norm(_gaps(pts[use], model(p0)).reshape(-1, 3), axis=1).max()))
        worst = max(worst, float(np.linalg.norm(_gaps(_middle(model(p0)), pts).reshape(-1, 3), axis=1).max()))
        if share < 0.7:  # (most of it should be bun()'s, all but its ends)
            worst = max(worst, 1.0)
        c, a, r, sq, th0, turns = p0[:3], _axis(p0[3], p0[4]), p0[5], p0[6], p0[7], p0[8]
        base, lift = _base_of(c, a, r, sq, srf)
    else:
        c, a = Vector(c), Vector(a).normalized()
        lift = 2 * ((c - Vector(tie)).dot(a) - r * sq)
        base = Vector(tie) - a * (lift / 2)
    start = (math.degrees(th0) + 180.0) % 360.0 - 180.0
    return {"base": Vector(base), "axis": Vector(a).normalized(), "radius": float(r), "squash": float(sq),
            "lift": float(lift), "turns": float(turns), "start": start, "clockwise": clockwise,
            "default_turns": default}, worst


def _rounded(q, srf, turns_if=None, centre=False, start=None):
    """settings q with the radius and lift to a tenth of a millimetre, the depth to 0.01 of the radius, the start to a
    degree and the turns to a hundredth (or the button's own count for that ball): the base stays where it is.
    centre: the lift rounded from the ball's centre's distance off the base less the rounded radius x depth (the
    strands tell that distance well, how it splits into lift and depth less so: a fit 0.05 mm off in the lift, its
    depth 0.002 off, rounded the lift to the wrong tenth). start: that many degrees, not the nearest whole one."""
    c, a = Vector(tuple(q[:3])), Vector(tuple(_axis(q[3], q[4])))
    base, lift = _base_of(c, a, q[5], q[6], srf)
    r, sq = round(float(q[5]), 4), round(float(q[6]), 2)
    lift = round(lift + float(q[5] * q[6]) - r * sq if centre else lift, 4)
    c = base + a * (lift + r * sq)
    turns = turns_if(r, sq) if turns_if is not None else round(float(q[8]), 2)
    return np.array([*c, q[3], q[4], r, sq, math.radians(round(math.degrees(q[7])) if start is None else start), turns])


def _upright(q, srf, within=None):
    """settings q with the bun standing straight out of the scalp: its axis the scalp's normal at its base (where the
    axis from the ball's centre meets the scalp), the ball as far out along it as before. within (degrees): only
    whether q already stands so, that near (q, or None)."""
    c, a = Vector(tuple(q[:3])), Vector(tuple(_axis(q[3], q[4])))
    base, lift = _base_of(c, a, q[5], q[6], srf)
    n = _hs()._onto(srf, base)[1]
    if within is not None:
        return q if n.dot(a) >= math.cos(math.radians(within)) else None
    if n.dot(a) < math.cos(math.radians(10.0)):  # (no bun standing upright: the fit's own)
        raise _Bad()
    c = base + n * (lift + q[5] * q[6])
    return np.array([*c, math.acos(max(-1.0, min(1.0, n.z))), math.atan2(n.y, n.x), *q[5:]])


def _axis(th_a, ph_a):
    return np.array([math.sin(th_a) * math.cos(ph_a), math.sin(th_a) * math.sin(ph_a), math.cos(th_a)])


def _base_of(c, a, r, sq, srf):
    """the bun's base: where its axis from the ball's centre meets the scalp (the Bun button stood buns on it); and
    the lift, from there to the ball"""
    bvh, mw, mi, _nm = srf
    c, a = Vector(tuple(c)), Vector(tuple(a)).normalized()
    hit = bvh.ray_cast(mi @ c, (mi.to_3x3() @ -a).normalized())
    if hit[0] is None:
        return c - a * (r * sq + 0.0085), 0.0085
    on = mw @ hit[0]
    return on, (c - on).dot(a) - r * sq


def _bun_model(q, clockwise, srf, hsrf, need, tuck):
    """bun()'s path for settings q (centre, axis angles, radius, squash, start angle (radians), turns): bun_path() from
    the base under the centre, its coils pressed onto the scalp and off the head as _wind() presses them, smoothed as
    braid() smooths it. A list of points."""
    hs = _hs()
    c, a = Vector(tuple(q[:3])), Vector(tuple(_axis(q[3], q[4])))
    r, sq, th0, turns = float(q[5]), float(q[6]), float(q[7]), float(q[8])
    base, lift = _base_of(c, a, r, sq, srf)
    if not (-0.01 < lift < 0.1 and 0.003 < r < 0.3 and 0.1 < sq < 3.0 and 0.3 < turns < 20.0):
        raise _Bad()
    path, cc = hs.bun_path(base, a, r, turns, lift, math.degrees(th0), 160.0, 15.0, squash=sq, clockwise=clockwise,
                           tuck=tuck)
    for i in range(3, len(path)):
        p = path[i]
        g, nrm = hs._onto(srf, p)
        gap = (p - g).dot(nrm) - need
        facing = max(0.0, -(p - cc).normalized().dot(nrm))
        if gap < 0:
            path[i] = p - nrm * gap
        elif facing > 0:
            path[i] = p - nrm * (gap * facing * facing)
    if hsrf is not None:
        for _k in range(3):
            for i in range(3, len(path)):
                g, nrm = hs._onto(hsrf, path[i])
                gap = (path[i] - g).dot(nrm) - need
                if gap < 0:
                    path[i] = path[i] - nrm * gap
    cum = np.concatenate([[0.0], np.cumsum([(y - x).length for x, y in zip(path, path[1:])])])
    line = _Line(hs._smooth(path, max(96, int(cum[-1] / 0.002))))
    line.lo, line.hi = cum[3] / cum[-1], (cum[-5] / cum[-1] if tuck > 0 else 1.0)
    return line


def _gaps(pts, line):
    """each point's offset from its nearest point on the polyline `line` (an n x 3 array)"""
    B = np.array([tuple(p) for p in line])
    seg = B[1:] - B[:-1]
    ln2 = np.maximum((seg * seg).sum(1), 1e-18)
    rel = pts[:, None, :] - B[None, :-1, :]
    f = np.clip((rel * seg[None]).sum(2) / ln2[None], 0.0, 1.0)
    near = B[None, :-1, :] + seg[None] * f[..., None]
    d = np.linalg.norm(pts[:, None, :] - near, axis=2)
    j = np.argmin(d, axis=1)
    return (pts - near[np.arange(len(pts)), j]).ravel()


class _Bad(Exception):
    """settings no bun could have (the fit wandered off): the step is refused"""


class _Line(list):
    """a model's path, with the share of its length its lead from the tie takes (lo) and where its tuck begins (hi)"""
    lo, hi = 0.15, 0.9


def _middle(line, count=60):
    """`count` points along the middle of a model's path: from a little past its lead to a little before its tuck (the
    rebuilt path is a few mm off at both, where the strands bunch up)"""
    B = np.array([tuple(p) for p in line])
    lo, hi = getattr(line, "lo", 0.15) + 0.04, getattr(line, "hi", 0.9) - 0.06
    x = np.linspace(lo * (len(B) - 1), max(hi, lo + 0.1) * (len(B) - 1), count)
    i = np.minimum(x.astype(int), len(B) - 2)
    f = (x - i)[:, None]
    return B[i] * (1 - f) + B[i + 1] * f


def _both(use, every, line):
    """the points' offsets from the model's path, then the middle of the model's path's from the rebuilt path `every`
    (a spiral slid along itself misses at its ends)"""
    return np.concatenate([_gaps(use, line), _gaps(_middle(line), every)])


def _model_fit(pts, model, q, fixed=(), rounds=30):
    """Levenberg-Marquardt on the settings q (_bun_model()'s) so that its path runs through pts (the path rebuilt from
    the strands), then again without the points it misses by far (where the strands bunch up, at the tie and at the
    tucked end, the rebuilt path is a few mm off). Returns (q, the worst distance of a point it kept from the model's
    path, the share of the points kept)."""
    use = np.ones(len(pts), bool)
    use[:2] = use[-2:] = False
    for _trim in range(4):
        q = _lm(pts[use], pts, model, q, fixed, rounds)
        d = np.linalg.norm(_gaps(pts, model(q)).reshape(-1, 3), axis=1)
        keep = d < max(0.0003, 5 * float(np.median(d[use])))
        keep[:2] = keep[-2:] = False
        if (keep == use).all():
            break
        use = keep
    return q, float(d[use].max()), float(use.mean()), use


def _lm(use, every, model, q, fixed, rounds):
    steps = np.array([1e-6, 1e-6, 1e-6, 1e-5, 1e-5, 1e-6, 1e-4, 1e-4, 1e-4])
    free = [j for j in range(len(q)) if j not in fixed]
    q = np.array(q, float)
    f = _both(use, every, model(q))
    cost, lam = float(f @ f), 1e-3
    for _ in range(rounds):
        J = np.empty((len(f), len(free)))
        try:
            for col, j in enumerate(free):
                e = np.zeros(len(q))
                e[j] = steps[j]
                J[:, col] = (_both(use, every, model(q + e)) - f) / steps[j]
        except _Bad:
            break
        A, g = J.T @ J, J.T @ f
        moved = False
        while lam < 1e8:
            dq = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
            q2 = q.copy()
            q2[free] += dq
            try:
                f2 = _both(use, every, model(q2)) if np.linalg.norm(q2[:3] - q[:3]) < 0.01 else None
            except _Bad:
                f2 = None
            if f2 is not None:
                c2 = float(f2 @ f2)
                if c2 < cost:
                    moved, small = True, cost - c2 < 1e-6 * cost
                    q, f, cost, lam = q2, f2, c2, max(lam / 10.0, 1e-7)
                    break
            lam *= 10.0
        if not moved or small:
            break
    return q


def _frame(a):
    """bun_path()'s frame round an axis: u towards the ball's lowest side, v a quarter turn on"""
    a = a / np.linalg.norm(a)
    u = np.array([0.0, 0.0, -1.0]) - a * -a[2]
    u = u / np.linalg.norm(u) if np.linalg.norm(u) > 1e-4 else np.array(tuple(Vector(tuple(a)).orthogonal().normalized()))
    return a, u, np.cross(a, u)


def _spiral_res(x, p, clockwise, low=math.radians(160.0), high=math.radians(15.0)):
    """each point's distance from bun_path()'s spiral at its own angle round the axis (p: centre, axis angles, radius,
    squash, start angle, turns)"""
    c, (th_a, ph_a), r, sq, th0, turns = p[:3], p[3:5], p[5], p[6], p[7], p[8]
    a = np.array([math.sin(th_a) * math.cos(ph_a), math.sin(th_a) * math.sin(ph_a), math.cos(th_a)])
    a, u, v = _frame(a)
    if clockwise:
        v = -v
    rel = x - c
    th = np.unwrap(np.arctan2(rel @ v, rel @ u))  # (as fit_ball() unwrapped them: th0 is on the same count)
    t = (th - th0) / (2 * math.pi * turns)
    ph = low + (high - low) * t
    m = c + (np.outer(np.cos(th), u) + np.outer(np.sin(th), v)) * (r * np.sin(ph))[:, None] + \
        np.outer(r * sq * np.cos(ph), a)
    return (x - m).ravel()


def _spiral_fit(x, c, a, r, sq, th0, turns, clockwise, rounds=25, fixed_turns=False):
    """bun_path()'s spiral through points x (in path order), from a first guess: Gauss-Newton on _spiral_res (the
    turns kept as given with fixed_turns). Returns (centre, axis, radius, squash, start angle (radians), turns)."""
    th_a, ph_a = math.acos(max(-1.0, min(1.0, a[2]))), math.atan2(a[1], a[0])
    p = np.array([*c, th_a, ph_a, r, sq, th0, turns], float)
    for _ in range(rounds):
        f = _spiral_res(x, p, clockwise)
        J = np.empty((len(f), len(p)))
        for j in range(len(p)):
            e = np.zeros(len(p))
            e[j] = 1e-7
            J[:, j] = (_spiral_res(x, p + e, clockwise) - f) / 1e-7
        if fixed_turns:
            J[:, 8] = 0.0
        dp, *_ = np.linalg.lstsq(J, -f, rcond=None)
        p = p + dp
        if np.abs(dp).max() < 1e-11:
            break
    a = np.array([math.sin(p[3]) * math.cos(p[4]), math.sin(p[3]) * math.sin(p[4]), math.cos(p[3])])
    return p[:3], a, float(p[5]), float(p[6]), float(p[7]), float(p[8])


# ---------------------------------------------------------------- make editable


def path_gap(a, b):
    """the largest distance from a point of polyline `a` to polyline `b` (both lists of Vectors)"""
    B = np.array([tuple(p) for p in b])
    seg = B[1:] - B[:-1]
    ln2 = np.maximum((seg * seg).sum(1), 1e-18)
    worst = 0.0
    for p in a:
        q = np.array(tuple(p))
        f = np.clip(((q - B[:-1]) * seg).sum(1) / ln2, 0, 1)
        d = np.linalg.norm(B[:-1] + seg * f[:, None] - q, axis=1).min()
        worst = max(worst, float(d))
    return worst


def make_editable(section):
    """Turn an old bun or braid section (a collection, or its name) into today's shapes: a braid into a live braid on a
    curve of its path, a bun into a Ball bun shape with a Braid or Rope covering (see the module's notes). The
    section's hair is kept and reads the new strands; the old strands and tail locks are removed. Returns (the new
    curve or shape, a dict of what was read: kind, path (the rebuilt points), and the settings found)."""
    hs = _hs()
    coll = bpy.data.collections[section] if isinstance(section, str) else section
    parts = old_parts(coll)
    if parts is None:
        raise ValueError(f"{coll.name} is not an old bun or braid (no strands, or already a shape)")
    strands, tails, gathered = parts
    path, widest = rebuild_path(strands)
    what = kind(coll, parts, path)
    cum = _cum(path)
    offs = _offsets(strands, path)
    sc = bpy.context.scene
    cap, head = getattr(sc, "hs_cap", None), getattr(sc, "hs_surface", None)
    hair = hs.grown_from(coll)
    rope = len(strands) if (what == "bun" and (len(strands) != 3 or _is_rope(offs))) else 0
    sr = 0.5 if rope else 0.40  # (the Bun and Braid buttons' and bun() / braid()'s own)
    w0, w1, has_tail = strand_widths(strands, sr)
    info = {"kind": what, "path": path, "width": (w0, w1), "strands": len(strands)}
    if what == "braid":
        centre = _head_centre()
        ups = [(lambda p: (p - centre).normalized())] if centre is not None else []
        ups.append(lambda p: Vector((0.0, 0.0, 1.0)))
        cyc = _cycles(offs, cum, path, w0, w1, ups) or 0.0
        tail, locks = _tail_of(strands, tails, path) if has_tail else (0.0, 0)
        cu = bpy.data.curves.new(f"{coll.name} path", "CURVE")
        cu.dimensions = "3D"
        sp = cu.splines.new("POLY")
        keep = _simplify(path, 0.00005)
        sp.points.add(len(keep) - 1)
        for p, co in zip(sp.points, keep):
            p.co = (*co, 1.0)
        ob = bpy.data.objects.new(f"{coll.name} path", cu)
        coll.objects.link(ob)
        _remove(strands + tails)
        hs.braid_live(coll.name, ob, width=(w0, w1), weave=round(cyc, 4), tail=round(tail, 4), tail_locks=locks,
                      scalp=cap, head=head, collection=coll.name, tubes=False)
        info.update(weave=cyc, tail=tail, tail_locks=locks, points=len(keep))
    else:
        depth = 0.5 if rope else 0.40  # (bun()'s own)
        ball, worst = fit_ball(path, path[0], cap, lambda r, sq: default_turns(r, sq, (w0, w1), rope),
                               need=w0 * (sr + max(0.5, depth)), head=head, tuck=(depth + sr) * w1 * 1.2)
        if ball is None:
            raise ValueError(f"{coll.name}: its coil is not one a Ball bun winds, so it was left as it is")
        wm = (w0 + w1) / 2
        length = cum[-1]
        dc = _cycles(offs, cum, path, w0, w1, [lambda p, c=ball["base"] + ball["axis"] * (
            ball["lift"] + ball["radius"] * ball["squash"]): (p - c).normalized()], rope=bool(rope))
        plait = round(length / (dc * wm), 4) if dc else 0.0
        sane = 0.3 < ball["turns"] < 20 and 0.003 < ball["radius"] < 0.3 and 0.1 < ball["squash"] < 3 and \
            -0.01 < ball["lift"] < 0.1
        if not sane or not worst < 0.001:  # (nothing changed yet)
            raise ValueError(f"{coll.name}: its coil is not one a Ball bun winds ({1000 * worst:.1f} mm off the "
                             "nearest: wound with another Underside, or moved by hand), so it was left as it is")
        _remove(strands + tails)
        ob = bb.bun_shape(coll.name, "BALL", ball["base"], ball["axis"], radius=ball["radius"], squash=ball["squash"],
                          lift=ball["lift"], scalp=cap, collection=coll.name)
        hs.cover(ob, "ROPE" if rope else "BRAID", cap=cap, head=head, width_top=round(w0, 6), width_end=round(w1, 6),
                 turns=0.0 if ball["default_turns"] else round(ball["turns"], 5), start=round(ball["start"], 4),
                 set_in=0.0,
                 clockwise=ball["clockwise"], plait=plait, **({"strands": rope} if rope else {}))
        sub = bb.covering_collection(ob, make=False)
        for g in gathered:  # the hair gathered into the bun stays as it was, beside the covering's strands
            if sub is not None and g.name not in sub.objects:
                sub.objects.link(g)
                coll.objects.unlink(g)
        for h in hair:
            if sub is not None:
                bb._point_hair(h, sub)
        info.update(ball, fit=worst, plait=plait, rope=rope, style="ROPE" if rope else "BRAID")
    return ob, info


def _is_rope(offs):
    """a rope's strands keep their distance from the path (it circles it); a braid's swing in and out"""
    d = [np.std([v.length for v in o[0]]) / (np.mean([v.length for v in o[0]]) + 1e-9) for o in offs[len(offs) // 4:
                                                                                               3 * len(offs) // 4]
         if o is not None]
    return bool(d) and float(np.median(d)) < 0.12


def _tail_of(strands, tails, path):
    """(Tail, Tail locks) of an old braid with a tail: its length as braid() was given it (the tail's points ran from
    the elastic `tail` on along the braid's last way and drooped 0.15 x that: the first strand reaches the end, its
    tip a little off to the side), and its extra locks"""
    end, d = path[-1], (path[-1] - path[-4]).normalized()
    v = d + Vector((0.0, 0.0, -0.15))
    tip = _world(strands[0])[-1]
    return max(0.0, (tip - end).dot(v) / v.dot(v)), len(tails)


def _remove(obs):
    for o in obs:
        data = o.data
        bpy.data.objects.remove(o)
        if data is not None and data.users == 0:
            bpy.data.curves.remove(data)
