# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
# Ported from Stylized HairMesh Creator 1.0.3 by catarackta (https://catarackta.netlify.app/), used with the author's permission.
"""Zip the curves, a port of zipParts, zipResample, zipAverage and zipApply (hair-modeler.clean.html:11513-11578 of
1.0.3): the curves through a shared anchor become one trunk on one side of it (Shift+RMB on the anchor, the anchor
pie's "Zip the curves"). Each curve through the anchor has up to two parts (towards its start, towards its end); a
part is above or below by the mean height of its anchors against the anchor's (one curve's two parts on the same
side: the higher one is above). Zipping a side: all its parts become one run of shared anchors out to one shared end
— the averaged line (the anchor count of the part with most anchors, at its spacing) or a chosen curve's own part — so
every curve there gets the same anchors and length.

The pies, the coloured preview (zipShow, zipVizA / zipVizB) and what the original does after zipApply's data part
(regenConversion, onSelChange, renderProps, commit, toast) are the Blender side's (blender/ops_zip.py); zipApply
returns the toast's text."""
from dataclasses import dataclass

from . import model as M
from .curves import markAnchorsDirty, sampleCurve
from .edit import curvesWith, newAnchor
from .js import clamp, index_of, truthy
from .vec3 import Vec3
from .weld import weldInto

ZIP_PER = 24                                                        # 11513


@dataclass(eq=False)
class ZipPart:
    """a part of a curve from the anchor out: `anchors[0]` is the anchor, anchor k sits at pts[k * ZIP_PER]"""
    c: object
    fwd: bool
    anchors: list
    pts: list


def zipParts(P, J):
    # port of zipParts (11514)
    out = {'up': [], 'down': []}
    for c in curvesWith(P, J):
        if truthy(c.ring) or c.closed or c.junc or truthy(c.rib) or truthy(c.path):
            continue
        A = c.anchors; i = index_of(A, J); n = len(A); ps = []; pts = [s.p for s in sampleCurve(P, c, ZIP_PER)]
        # (anchor k of a part sits at its pts[k * ZIP_PER])
        if i > 0:
            ps.append(ZipPart(c, False, A[0:i + 1][::-1], pts[0:i * ZIP_PER + 1][::-1]))
        if i < n - 1:
            ps.append(ZipPart(c, True, A[i:], pts[i * ZIP_PER:]))

        def h(p):
            s = 0
            for a in p.anchors[1:]:
                s = s + a.pos.y
            return s / (len(p.anchors) - 1) - J.pos.y
        if len(ps) == 2 and (h(ps[0]) > 0) == (h(ps[1]) > 0):
            ps.sort(key=lambda p: -h(p))                            # (ps.sort((p, q) => h(q) - h(p)): the higher first, a tie keeps the order)
            out['up'].append(ps[0]); out['down'].append(ps[1])
        else:
            for p in ps:
                (out['up'] if h(p) > 0 else out['down']).append(p)
    return out


def zipResample(pts, m):
    # port of zipResample (11528)
    L = [0]
    for k in range(1, len(pts)):
        L.append(L[k - 1] + pts[k].distanceTo(pts[k - 1]))
    T = L[len(L) - 1] or 1; out = []; j = 0
    for k in range(m):
        s = T * k / (m - 1)
        while j < len(pts) - 2 and L[j + 1] < s:
            j += 1
        out.append(pts[j].clone().lerp(pts[j + 1], clamp((s - L[j]) / (L[j + 1] - L[j]), 0, 1) if L[j + 1] > L[j] else 0))
    return out


def zipAverage(parts):
    # port of zipAverage (11538): the parts averaged point by point at the same fraction of their length
    R = [zipResample(p.pts, 200) for p in parts]
    out = []
    for k in range(len(R[0])):
        s = Vec3()
        for r in R:
            s = s.add(r[k])
        out.append(s.divideScalar(len(R)))
    return out


def zipApply(P, J, side, target):
    """port of zipApply (11542). target: a curve of that side, or None — the averaged line. Returns the toast's text,
    or None when the side has fewer than 2 parts (nothing done)."""
    parts = zipParts(P, J)[side]
    if len(parts) < 2:
        return None
    tp = next((p for p in parts if p.c is target), None) if target is not None else None
    if tp is not None:
        trunk = tp.anchors[:]
    else:
        rich = parts[0]
        for p in parts[1:]:
            rich = p if len(p.anchors) > len(rich.anchors) else rich
        avg = zipAverage(parts); m = len(avg) - 1
        L = [0]
        for k in range(1, len(rich.pts)):
            L.append(L[k - 1] + rich.pts[k].distanceTo(rich.pts[k - 1]))
        T = L[len(L) - 1] or 1
        trunk = [J]
        for k in range(len(rich.anchors) - 1):
            x = L[(k + 1) * ZIP_PER] / T * m; j = min(int(x // 1), m - 1)
            trunk.append(newAnchor(P, avg[j].clone().lerp(avg[j + 1], x - j)))
    keep = set(trunk); dropped = {}                                 # (a dict: the Set's insertion order)
    for p in parts:
        for a in p.anchors[1:]:
            if a not in keep:
                dropped[a] = True; p.c.ovr.pop(a.id, None)
        A = p.c.anchors; i = index_of(A, J)
        p.c.anchors = [*A[0:i], *trunk] if p.fwd else [*trunk[::-1], *A[i + 1:]]
        if p is tp:
            continue
        # handles along the run: the target's frozen ones (turned when the curve runs the other way), else automatic
        for a in trunk[1:]:
            p.c.ovr.pop(a.id, None)
            o = tp.c.ovr.get(a.id) if tp is not None else None
            if not o:
                continue

            def cl(v):
                return v.clone() if v else None
            p.c.ovr[a.id] = M.HandleOverride(in_=cl(o.in_), out=cl(o.out)) if p.fwd == tp.fwd else M.HandleOverride(in_=cl(o.out), out=cl(o.in_))
    # an anchor that went but is still used by another curve (a branch off a zipped part) moves onto the nearest of the run
    for a in dropped:
        if any(a in c.anchors for c in P.curves()):
            near = trunk[0]
            for y in trunk[1:]:
                near = y if y.pos.distanceTo(a.pos) < near.pos.distanceTo(a.pos) else near
            weldInto(P, a, near)
        else:
            P.anchors.pop(a.id, None)                               # (the file only holds the anchors curves use)
    for g in P.guides():
        g.dirty = True
    for p in parts:
        p.c.dirty = True
    P.gen += 1                                                      # (the curves' anchors changed: memos key on gen)
    markAnchorsDirty(P, trunk)
    return f"Zipped {len(parts)} curves {'above' if side == 'up' else 'below'} the anchor — {len(trunk)} shared anchors"
