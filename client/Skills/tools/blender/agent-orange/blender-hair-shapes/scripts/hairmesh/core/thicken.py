# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""E on a wall (ours, lot 1.4c, phase 2b, the owner's request): a flat lock — two curves and the wall between them —
gets its thickness in one gesture. Before, the user duplicated the two curves, moved the copies and made the walls one
by one.

- The two curves A and B are copied (A', B'); every anchor A and B share (a pointed tip, a shared root) is shared by
  the copies too, and only the anchors they do not share get a copy, which the drag moves. A lock with a pointed tip
  thus gets its thickness at the root and thins to the tip, with no second tip beside it.
- The walls that close the volume: the ring A, B, B', A' (walls.createSurfaces, exactly these curves, closed): the wall
  A-B is the one there already, B-B' and A'-A the sides, B'-A' the face between the copies. The new walls take the
  wall's width segments and bulge. The result is a closed lock of four curves, as a Volume Lock of four curves.
- The drag goes along the wall's normal (normal(); X, Y, Z lock an axis, Alt follows the head: the G modal's).
- Only a lock of two curves with one wall, in this version: a curve with another wall, a closed curve, a service curve
  or a flat lock (a ribbon) is refused, with the reason (why)."""

from . import model as M
from .edit import _serviceOwner, curvesWith, deleteItem, makeCurve, newAnchor
from .geom import pointOnCurve
from .groups import moveItems
from .js import truthy
from .vec3 import V3
from .walls import createSurfaces

NEED = 'E on a wall: select one wall, or the two curves of a wall'
NEED_ANCHOR = 'E with a wall selected thickens its lock (HairMesh Extrude Wall); select an end anchor to extrude a curve'
OTHER_WALLS = 'E thickens a lock of two curves and one wall: {curve} has other walls'
CLOSED = 'E thickens a lock of two curves and one wall: {curve} is closed'
SERVICE = 'E thickens a lock of two curves and one wall: {curve} is made by its {owner}'
RIBBON = 'E thickens a lock of two curves and one wall: {curve} is a flat lock drawn in Lock mode'
NONE_OWN = "E thickens a lock of two curves and one wall: {curve} has no anchor of its own (they are all {other}'s too)"
FACE_ON = 0.25                                                      # (the sine under which the normal points at the view: the drag goes by up and down)
SAMPLES = (0.2, 0.35, 0.5, 0.65, 0.8)                               # (the arc fractions the wall's normal is averaged over)


def target(P, items, anchors):
    """the wall E thickens with this selection (S.sel item ids, S.asel anchor ids): no anchor selected, and the items
    one wall (its two curves may be selected with it), or the two curves of one wall; else None (E is the extrude of
    anchors then)"""
    if anchors:
        return None
    its = [P.items.get(i) for i in items]
    if not its or any(x is None for x in its):
        return None
    walls = [x for x in its if x.type == 'surface']
    curves = {x.id for x in its if x.type == 'curve'}
    if len(walls) + len(curves) != len(its):
        return None
    if len(walls) == 1:
        w = walls[0]
        return w if curves <= {w.a, w.b} else None
    if walls or len(curves) != 2:
        return None
    a, b = curves
    ws = [s for s in P.surfaces() if {s.a, s.b} == {a, b}]
    return ws[0] if len(ws) == 1 else None


def why(P, w):
    """why E does not thicken the lock of wall w (OTHER_WALLS, CLOSED, SERVICE, RIBBON), or None"""
    for cid in (w.a, w.b):
        c = P.items.get(cid)
        if c is None or c.type != 'curve':
            return NEED
        owner = _serviceOwner(c)
        if owner is not None or c.ring or c.junc or c.path:
            return SERVICE.format(curve=c.name, owner=owner or 'owner')
        if c.closed:
            return CLOSED.format(curve=c.name)
        if truthy(c.rib):
            return RIBBON.format(curve=c.name)
        if any(s.id != w.id and (s.a == cid or s.b == cid) for s in P.surfaces()):
            return OTHER_WALLS.format(curve=c.name)
    A, B = P.items[w.a], P.items[w.b]
    for c, o in ((A, B), (B, A)):
        if all(a in o.anchors for a in c.anchors):                  # (its copy would be itself: a flat wall between them)
            return NONE_OWN.format(curve=c.name, other=o.name)
    return None


def dragAlong(m0, m, s0, s1, unit, ps, toward):
    """the distance the drag of E moves along the wall's normal (model units): the mouse from m0 to m (screen px), the
    normal's line on the screen from s0 (the pivot) to s1 (the pivot `unit` model units along the normal) — the mouse's
    move along that line, as G along an axis. When the normal points at the view (its line shorter on the screen than a
    quarter of what `unit` across the view gives: `ps` model units a pixel, FACE_ON), up and down move along it, up away
    from the viewer when `toward` (the normal points away from the camera), as G's axis pointing at the view"""
    vx, vy = s1[0] - s0[0], s1[1] - s0[1]
    L2 = vx * vx + vy * vy
    if L2 ** 0.5 * ps < FACE_ON * unit:
        return (m[1] - m0[1]) * ps * (1 if toward else -1)
    return ((m[0] - m0[0]) * vx + (m[1] - m0[1]) * vy) / L2 * unit


def normal(P, w):
    """the unit normal of wall w: the cross products of A's direction and the way across to B, summed over a few arc
    fractions (an arched lock), or None when the wall is flat to a line"""
    A, B = P.items[w.a], P.items[w.b]
    n = V3()
    for t in SAMPLES:
        p0, p1, q = pointOnCurve(A, t - 0.05), pointOnCurve(A, t + 0.05), pointOnCurve(B, t)
        pa = pointOnCurve(A, t)
        if p0 is None or p1 is None or q is None or pa is None:
            continue
        along = p1.clone().sub(p0); across = q.clone().sub(pa)
        n.add(along.cross(across))
    L = n.length()
    return n.multiplyScalar(1 / L) if L > 1e-12 else None


def thicken(P, w):
    """copies of the two curves of wall w, their unshared anchors copied (the shared ones shared), and the walls of
    the ring A, B, B', A'. Returns {'curves': [A', B'], 'walls': [...], 'anchors': [the new anchors, the ones the drag
    moves], 'wall': w.id}. Curves rebuilt first by the caller (pointOnCurve for the normal)."""
    A, B = P.items[w.a], P.items[w.b]
    counters = dict(P.counters)                                     # (the names' counters back with the undo: "Curve 56" again)
    shared = {a.id for a in A.anchors} & {b.id for b in B.anchors}
    made = {}

    def cp(a):
        if a.id in shared:
            return a
        n = made.get(a.id)
        if n is None:
            n = newAnchor(P, a.pos); n.smooth = a.smooth
            if a.sec is not None:
                n.sec = a.sec
            made[a.id] = n
        return n
    copies = []
    for c in (A, B):
        n = makeCurve(P, c.parent)
        n.anchors = [cp(a) for a in c.anchors]
        n.round = c.round; n.fair = c.fair
        for aid, o in c.ovr.items():
            a = next((x for x in c.anchors if x.id == aid), None)
            if a is not None:
                n.ovr[cp(a).id] = M.HandleOverride(in_=o.in_.clone() if o.in_ else None, out=o.out.clone() if o.out else None)
        copies.append(n)
    A2, B2 = copies
    walls, _msg = createSurfaces(P, [A, B, B2, A2], True, True)   # (A-B is there already: B-B', B'-A', A'-A)
    for s in walls:
        s.p = {**s.p, **{k: w.p[k] for k in ('segs', 'bulge') if k in w.p}}
    if w.parent is not None:
        moveItems(P, [s.id for s in walls if s.parent != w.parent], w.parent)
    P.gen += 1; P.rev += 1
    return {'curves': [A2.id, B2.id], 'walls': [s.id for s in walls], 'anchors': list(made.values()), 'wall': w.id, 'counters': counters}


def undo(P, made):
    """what thicken made taken away again (the drag's Esc): the walls, the two copies and their own anchors, the names'
    counters as they were. Ids are not handed out again (Project.uid never goes back)."""
    for iid in [*made['walls'], *made['curves']]:
        if iid in P.items:
            deleteItem(P, iid)
    for a in made['anchors']:
        if not curvesWith(P, a):
            P.anchors.pop(a.id, None)
    P.counters.clear(); P.counters.update(made['counters'])
    P.gen += 1; P.rev += 1
