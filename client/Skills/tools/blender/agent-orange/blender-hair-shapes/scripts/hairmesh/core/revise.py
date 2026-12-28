# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Agent Orange
"""Curves that take a new path in place (ours, Hair from Shapes 1.2.181; shape_tools.revise). The curve stays the item
it is: its id, name, group, settings, walls and painted weights (kept by the share of the length) stay, only its
anchors change. Every point of the new path becomes an anchor, none is left out or moved. An anchor whose place is
in the new path too stays the very anchor it was (its id, handles and smoothness with it); the others are new.

Two steps, so that nothing changes when anything is wrong: problems() looks at every curve, reviseCurves() edits.
Pure Python, no bpy."""
import math

from .curves import rebuild_dirty
from .js import truthy


def _near(p, q, tol):
    return abs(p.x - q.x) <= tol and abs(p.y - q.y) <= tol and abs(p.z - q.z) <= tol


def keptAnchors(old, pts, tol):
    """{index in pts: anchor of `old` standing there}, in order along both: the start they share, the end they share,
    then what they share between"""
    n, m = len(old), len(pts)
    out = {}
    i = 0
    while i < min(n, m) and _near(old[i].pos, pts[i], tol):
        out[i] = old[i]; i += 1
    e = 0
    while e < min(n, m) - i and _near(old[n - 1 - e].pos, pts[m - 1 - e], tol):
        out[m - 1 - e] = old[n - 1 - e]; e += 1
    at = i
    for j in range(i, m - e):
        k = next((k for k in range(at, n - e) if _near(old[k].pos, pts[j], tol)), None)
        if k is not None:
            out[j] = old[k]; at = k + 1
    return out


def dropped(c, kept):
    """the anchors of c that the new path leaves out"""
    stay = {id(a) for a in kept.values()}
    return [a for a in c.anchors if id(a) not in stay]


def differs(c, pts, tol):
    """'' when the anchors of c stand at `pts`, else what differs"""
    if len(c.anchors) != len(pts):
        return f'it has {len(c.anchors)} points, {len(pts)} were expected'
    k = next((k for k, (a, p) in enumerate(zip(c.anchors, pts)) if not _near(a.pos, p, tol)), None)
    return '' if k is None else f'its point {k} is not where it was expected'


def _madeBy(P, c):
    """what places the points of c, when it is not the curve's own path"""
    if c.ring:
        return 'a NURBS disc'
    if c.conn or any(c.id in (k.part, k.low) for k in P.crowns()):
        return 'a crown'
    if truthy(c.path):
        return 'an X junction'
    if c.junc:
        return 'the walls it joins'
    if c.para:
        return 'a converted modifier'
    if truthy(c.rib):
        return 'a lock drawn with widths'
    return None


def problems(P, c, pts, tol):
    """why curve c cannot take the path `pts` without losing something or moving another curve: a list of sentences,
    empty when it can"""
    if not all(math.isfinite(v) for p in pts for v in (p.x, p.y, p.z)):
        return ['a point of the new path is not a number']
    if len(c.anchors) < 2:
        return ['it is still being drawn']
    least = 3 if c.closed else 2
    if len(pts) < least:
        return [f'the new path needs {least} points or more']
    if all(_near(p, pts[0], tol) for p in pts):
        return ['the points of the new path are all in one place']
    by = _madeBy(P, c)
    if by is not None:
        return [f'its points are placed by {by}']
    gone = dropped(c, keptAnchors(c.anchors, pts, tol))
    if not gone and len(pts) == len(c.anchors):
        return []                                                   # (the path it has)
    out = []
    mine = {id(a) for a in c.anchors}
    if len(mine) < len(c.anchors):
        out.append('it is welded to itself')
    for k in P.curves():
        if k is c:
            continue
        if any(id(a) in mine for a in k.anchors):
            out.append(f'it is welded to {k.name} ({k.id})')
        if any(a.att is not None and a.att.c == c.id for a in k.anchors):
            out.append(f'an end of {k.name} ({k.id}) is attached to it')
        if truthy(k.path) and any(s[0] == c.id for s in k.path):
            out.append(f'{k.name} ({k.id}) runs along it')
    if any(a.att is not None for a in gone):
        out.append('an attached end of it is not in the new path')
    if any(a.id in c.ovr for a in gone):
        out.append('a point whose handles were set (Delete, Keep Shape) is not in the new path')
    if any(a.pass_ or a.sec is not None for a in gone):
        out.append('a point with a junction or cross-section of its own is not in the new path')
    if len({a.smooth for a in gone}) > 1:
        out.append('its points have different Smoothness and are not all in the new path')
    return out


def _smooth(c, gone):
    """the Smoothness of the new anchors: that of the ones they stand in for, else the curve's when it has only one"""
    vals = {a.smooth for a in gone or c.anchors}
    return vals.pop() if len(vals) == 1 else 1


def reviseCurves(P, paths, tol):
    """The curves take their new paths: [(curve, points of the model)], each without problems(). Returns the ids of
    the curves that changed. When the curves cannot be computed they are put back as they were and the error is
    raised"""
    from .attach import unmark
    from .edit import newAnchor
    was, marks, ids = [], {}, []
    try:
        for c, pts in paths:
            kept = keptAnchors(c.anchors, pts, tol)
            gone = dropped(c, kept)
            if not gone and len(pts) == len(c.anchors):
                continue
            was.append((c, c.anchors, c.samples, c.arc, c.fair_cache, c.sample_key))
            smooth, ends = _smooth(c, gone), (c.anchors[0], c.anchors[-1])
            new = []
            for j, p in enumerate(pts):
                a = kept.get(j)
                if a is None:
                    a = newAnchor(P, p); a.smooth = smooth
                new.append(a)
            c.anchors = new                                         # (a new list: `was` holds the old one)
            c.fair_cache = None; c.dirty = True
            if new[0] is not ends[0] or new[-1] is not ends[1]:
                marks.update(unmark(P, [c.id]))                     # (as when an end is cut or extended: attach.unmark)
            ids.append(c.id)
        if not ids:
            return ids
        P.gen += 1                                                  # (the curves' anchors changed: anchor_curves)
        rebuild_dirty(P)
    except BaseException:
        for c, anchors, samples, arc, fair, key in was:
            c.anchors, c.samples, c.arc, c.fair_cache, c.sample_key, c.dirty = anchors, samples, arc, fair, key, True
        for i, m in marks.items():
            P.items[i].mirOf = m
        P.gen += 1
        raise
    done = set(ids)
    for it in P.items.values():                                     # what is made from the curves, as reverseCurves does
        if (it.type == 'tube' and it.src in done) or (it.type == 'guide' and (it.kind == 'disc' or any(h.get('c') in done for h in it.hits))):
            it.dirty = True
    P.rev += 1
    return ids
