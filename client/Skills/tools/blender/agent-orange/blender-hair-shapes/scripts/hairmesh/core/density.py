# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
# Ported from Stylized HairMesh Creator 1.0.3 by catarackta (https://catarackta.netlify.app/), used with the author's permission.
"""Density modifier (item type 'tip', hair-modeler.clean.html:1438-1491 in 1.0; 1505-1586 in 1.0.1): where its mask is painted along the
curves of a lock, the loop spacing is divided by 1 + (dens - 1) x weight. The weights are kept in Float32Arrays by
the original, so every stored value is rounded to float32 here too."""
import math
from math import hypot

from .geom import pointOnCurve
from .headobj import float32
from .js import clamp, js_max, js_or, nullish
from .trace import br as _br

MASK_N = 96                                                         # mask weights per curve (hair-modeler.clean.html:12489, `const MASK_N = 96`: the one constant of the Density masks and of the Extras' painted weights; core/tube.py imports it)
TIP_DEFAULTS = {'dens': 1.5, 'v': 2}


def tipOf(P, L):
    # port of tipOf (hair-modeler.clean.html:1441): the nearest Density item up the hierarchy
    k = None
    g = P.parentOf(L.cs[0])
    while g and not k:
        if g.type == 'group':
            k = next((x for x in (P.items.get(i) for i in g.children) if x and x.type == 'tip'), None)
        g = P.parentOf(g)
    return k


def evenOf(P, L):
    # port of evenOf (hair-modeler.clean.html:1690, 1.0.3): the nearest Even loops item up the hierarchy (as tipOf)
    k = None
    g = P.parentOf(L.cs[0])
    while g and not k:
        if g.type == 'group':
            k = next((x for x in (P.items.get(i) for i in g.children) if x and x.type == 'even'), None)
        g = P.parentOf(g)
    return k


def shellsOf(P, L):
    # port of shellsOf (hair-modeler.clean.html:2974, 1.0.3): every Proxy shell AND Even loops item over lock L — those
    # of its group and of the groups above it, nearest group first, each group's in its children's order (no `visible`
    # nor `off` here: shellSetsBuild filters, 3058-3060)
    out = []
    g = P.parentOf(L.cs[0])
    while g:
        if g.type == 'group':
            for i in g.children:
                x = P.items.get(i)
                if x and x.type in ('shell', 'even'):
                    out.append(x)
        g = P.parentOf(g)
    return out


# does the zone sit at the spine's end (the curves' last anchors are nearer to it)
def tipAtEnd(L):
    # port of tipAtEnd (1447)
    s0 = L.sp[0]; s1 = L.sp[len(L.sp) - 1]
    vote = 0
    for c in L.cs:
        e = c.anchors[len(c.anchors) - 1] if c.anchors else None
        if e:
            vote += 1 if e.pos.distanceTo(s1) < e.pos.distanceTo(s0) else -1
    return vote >= 0


# the mask weight of every curve of the lock at each spine point (L.Ps[ci][i] <-> the nearest point of curve ci)
def tipCurveMask(W, c, P):
    # port of tipCurveMask (1454); returns float32-rounded weights
    out = [0.0] * len(P); sm = c.samples; tot = js_or(c.arc[len(c.arc) - 1], 1)
    for i in range(len(P)):
        bj = 0; bd = math.inf; q = P[i]; qx = q.x; qy = q.y; qz = q.z
        for j in range(len(sm)):                                    # sm[j].p.distanceToSquared(P[i]), on scalars
            s = sm[j].p; dx = s.x - qx; dy = s.y - qy; dz = s.z - qz
            d = dx * dx + dy * dy + dz * dz
            if d < bd:
                bd = d; bj = j
        f = c.arc[bj] / tot * (MASK_N - 1); a = math.floor(f); b = min(a + 1, MASK_N - 1)
        out[i] = float32(W[a] + (W[b] - W[a]) * (f - a))
    return out


def tipMaskW(k, L):
    # port of tipMaskW (1463): the strongest curve's weight at every spine point
    if not k.mask:
        return None
    out = None
    for ci, c in enumerate(L.cs):
        W = k.mask.get(c.id)
        if not W or not c.arc or len(c.samples) < 2 or not any(v > 0 for v in W):
            continue
        m = tipCurveMask(W, c, L.Ps[ci])
        if out is None:
            out = [0.0] * len(m)
        for i in range(len(m)):
            out[i] = max(out[i], m[i])                              # both float32 values: the max is one of them
    return out


# an old Tip item's weights along the spine: its tip zone, minus its mask
def tipLegacyW(k, L):
    # port of tipLegacyW (1474)
    sp = L.sp; n = len(sp); r = clamp(js_or(k.p.get('radius'), 0.3), 0.01, 1); atEnd = tipAtEnd(L); old = tipMaskW(k, L)
    D = [0]
    for i in range(1, n):
        D.append(D[i - 1] + sp[i].distanceTo(sp[i - 1]))
    tot = js_or(D[n - 1], 1); out = [0.0] * n
    for i in range(n):
        x = D[i] / tot if atEnd else 1 - D[i] / tot; t = clamp((x - (1 - r)) / r, 0, 1)
        out[i] = float32(t * t * (3 - 2 * t) * (1 - (old[i] if old else 0)))
    return out


def lockTip(P, L):
    # port of lockTip (hair-modeler.clean.html:1484): { mw, dens } of the lock, or None
    k = tipOf(P, L)
    if not k or k.visible is False or k.p.get('dens') == 1:
        return None
    mw = tipMaskW(k, L) if k.p.get('v') == 2 else tipLegacyW(k, L)
    if mw:
        _br('lockTip.zone')
        return {'mw': mw, 'dens': clamp(js_or(k.p.get('dens'), 1.5), 0.2, 5)}
    return None


# an old Tip item → a Density item: its zone (minus its old mask) painted into the curves' masks — at every mask point
# the weight of the nearest spine point of each lock (the largest where a curve is in several locks)
def tipConvert(P, ctx, k):
    """port of tipConvert (hair-modeler.clean.html:1741), called by buildRowTables for every Tip item without p.v (2728).

    The locks are the ones the build just left in ctx.LOCK_CACHE (the original's LOCK_CACHE.values()). Changes the item
    in place — the mask, p = { dens, v: 2 } (its radius goes), the name "Tip density…" → "Density…" — and returns the
    ids of the curves of its locks (their tables were built with the old zone: a caller that keeps the tables
    rebuilds them, live.row_tables); an empty list when none of its locks is built (yet): the item stays as it is. The mask's keys go in ascending id order, the
    order a JS object with integer keys keeps whatever the insertion order (the file written after has them so).
    (k.maskV, the key of the zone preview, is not ported: no preview reads it.) In Blender the change reaches the
    project text through the next operator (live.update), never through the draw handler or a timer that built it."""
    mask = {}; n = 0; ids = []
    for e in ctx.LOCK_CACHE.values():
        L = e['L']
        if tipOf(P, L) is not k or not all(c.id in P.items for c in L.cs):
            continue
        w = tipLegacyW(k, L); n += 1; ids.extend(c.id for c in L.cs)
        for ci, c in enumerate(L.cs):
            if not c.arc or len(c.samples) < 2:
                continue
            Pp = L.Ps[ci]
            W = mask.get(c.id)
            if W is None:
                W = mask[c.id] = [0] * MASK_N                       # new Array(MASK_N).fill(0)
            for i in range(MASK_N):
                q = pointOnCurve(c, i / (MASK_N - 1)); qx = q.x; qy = q.y; qz = q.z
                bj = 0; bd = math.inf
                for j in range(len(Pp)):                            # P[j].distanceToSquared(q), on scalars
                    s = Pp[j]; dx = s.x - qx; dy = s.y - qy; dz = s.z - qz
                    d = dx * dx + dy * dy + dz * dz
                    if d < bd:
                        bd = d; bj = j
                W[i] = js_max(W[i], w[bj])
    if not n:
        return []                                                   # its locks aren't built (yet) — stays as it is
    _br('tipConvert.converted')
    for cid in [cid for cid, W in mask.items() if not any(v > 0.001 for v in W)]:
        del mask[cid]
    k.mask = {cid: mask[cid] for cid in sorted(mask)} if mask else None
    k.p = {'dens': nullish(k.p.get('dens'), 1.5), 'v': 2}
    if k.name.startswith('Tip density'):
        k.name = 'Density' + k.name[len('Tip density'):]           # k.name.replace(/^Tip density/, 'Density')
    P.gen += 1                                                      # (an item changed: the memos keyed on gen go)
    return ids


def paintTipMask(P, locks, sel_ids, m, op, amt, strength, R, hard, screen, seen, pts_of=None):
    """port of paintTipMask (hair-modeler.clean.html:9817): one dab of the Density brush at m = (x, y) pixels on the
    masks of the Density items (k.mask[curve id], MASK_N weights 0...1) along the curves of the locks under them —
    the selected Density items, else all of them. op: 'paint' | 'erase' (Ctrl) | 'smooth' (Shift); amt: how much the
    dab adds (core/brush: FIRST_DAB on the press, dabAmount on a move); strength: S.tipBrush.strength; R, hard:
    S.brushR, S.brushHard in the pixels of `screen(p)` (toScreen: (x, y, z), or None behind the camera). locks: the
    LOCK_CACHE's locks in its order (a curve in two locks of one Density is painted twice, as there). seen(L, c, i, p):
    1.0.1's occlusion (6591-6599), asked only for a point within R — the point is seen: nothing in front of it on the
    way from the camera, or this lock itself (its walls, caps, converted mesh), never another lock or the head.
    Returns whether a weight changed. (k.maskV, the preview's key, is not ported: brush.draw_tips keys on the masks.)
    pts_of(c): the MASK_N points pointOnCurve(c, i / (MASK_N - 1)) of a curve, when the caller keeps them (the same
    points: the Blender side keeps them while the curve keeps its samples)."""
    tips = [it for it in P.items.values() if it.type == 'tip']      # tipItems() (6976): items' order
    sel = [P.items[i] for i in sel_ids if i in P.items and P.items[i].type == 'tip']
    return paintLockMask(P, locks, m, op, amt, sel if sel else tips, tipOf, strength, R, hard, screen, seen, pts_of)


def paintEvenMask(P, locks, sel_ids, m, op, amt, strength, R, hard, screen, seen, pts_of=None):
    """port of paintEvenMask (hair-modeler.clean.html:9811 of 1.0.3): the Even loops brush, the same as the Density's on
    the Even loops items (the selected ones, else all of them) — evenOf, S.evenBrush.strength; the arguments as
    paintTipMask's"""
    evens = [it for it in P.items.values() if it.type == 'even']    # evenItems() (1689): items' order
    sel = [P.items[i] for i in sel_ids if i in P.items and P.items[i].type == 'even']
    return paintLockMask(P, locks, m, op, amt, sel if sel else evens, evenOf, strength, R, hard, screen, seen, pts_of)


def dabMask(k, cid, D, op, amt, target):
    """One dab of a mask brush on the mask of curve `cid` of the modifier k (the end paintLockMask and paintShellMask
    share): D[i] = the brush's weight at mask point i, None where the dab does not reach it. 'smooth' takes each
    weight halfway to the mean of the 7 around it (as they were before the dab); 'erase' takes weight × amt off; any
    other op goes towards `target` by weight × amt, kept in 0 ... 1. A weight None (an old file) reads 0. A mask made
    by this dab is kept only if a weight changed, and the item's masks stay in ascending curve id (the order of the
    file). Returns whether a weight changed."""
    W = k.mask.get(cid) if k.mask else None
    new = W is None
    if new:
        W = [0] * MASK_N                                            # new Array(MASK_N).fill(0)
    short = not new and len(W) < MASK_N
    if short:                                                       # (ours: a mask of the file shorter than MASK_N, read as 0 past its end)
        W = list(W) + [0] * (MASK_N - len(W))
    src = list(W); ch = False
    for i in range(MASK_N):
        bw = D[i]
        if bw is None:
            continue
        old = W[i]; o = 0 if old is None else old
        if op == 'smooth':
            sm = 0; n = 0
            for j in range(i - 3, i + 4):
                if 0 <= j < MASK_N:
                    sm = sm + (0 if src[j] is None else src[j]); n += 1
            W[i] = o + (sm / n - o) * bw * 0.5
        elif op == 'erase':
            W[i] = js_max(0, o - bw * amt)
        else:
            W[i] = clamp(o + target * bw * amt, 0, 1)
        if W[i] != old:
            ch = True
    if ch:
        if k.mask is None:
            k.mask = {}
        if new or short:
            k.mask[cid] = W
            k.mask = {x: k.mask[x] for x in sorted(k.mask)}        # (a JS object keeps integer keys in ascending order)
    return ch


def paintLockMask(P, locks, m, op, amt, ks, ofL, strength, R, hard, screen, seen, pts_of=None):
    """port of paintLockMask (hair-modeler.clean.html:9905 of 1.0.3): a mask painted along the curves of the locks under
    the modifiers ks; ofL(P, L): the lock's modifier of that kind — or a list ([].concat(ofL(L) || [])). The rest as
    paintTipMask's."""
    from .brush import brushWeight
    from .edit import isVisible
    target = 0 if op == 'erase' else strength
    changed = False
    for L in locks:
        got = ofL(P, L)
        kl = [k for k in (got if isinstance(got, list) else [got] if got else []) if k in ks]
        if not kl:
            continue
        for k in kl:
            for c in L.cs:
                if c.arc is None or len(c.samples) < 2 or not isVisible(P, c):
                    continue
                pts = pts_of(c) if pts_of is not None else None
                D: list = [None] * MASK_N
                for i in range(MASK_N):
                    p = pts[i] if pts is not None else pointOnCurve(c, i / (MASK_N - 1))
                    s = screen(p)
                    if s is None or s[2] > 1:
                        continue
                    d = hypot(s[0] - m[0], s[1] - m[1])
                    if d >= R or not seen(L, c, i, p):
                        continue
                    D[i] = brushWeight(d, R, hard)
                if dabMask(k, c.id, D, op, amt, target):
                    changed = True
    return changed
