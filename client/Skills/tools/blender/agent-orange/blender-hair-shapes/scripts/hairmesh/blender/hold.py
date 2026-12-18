# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Agent Orange
"""Where the roots of the hair curves go when anchors are moved (ours, Hair from Shapes 1.2.154 and 1.2.155; 1.2.132
began it: ops_draw.RootKeep). A root is the first anchor of an open hair curve (core/rooted.rootAnchors); it stays on
the scalp: the scene's hair cap (Scene.hs_cap, one made for this head), else the project's head, shown or hidden
(scalp_ground), each root at the height it had over it before it moved, no more than a drawn root's
(ops_draw.root_most).

While a move goes on (RootHold): a free move (the drag in Select, G and the gizmo's view handle with no axis and no
typed value) aims each root through where the move shows it on screen: the root stays under the cursor (with the
offset it was grabbed at) and only its depth changes; aimed past the cap's edge it stops on the edge, off the head on
the outline. Any other move (an axis, a typed value, the gizmo's arrows, R, S, the gizmo's rings and boxes) puts it over
the ground's point nearest to where the move took it.

After any change (hold_moved, from session.save_project, 1.2.155): a root that moved since the project was last read or
saved and now stands off the scalp (under it, past its edge, or higher than a drawn root) goes back over the scalp's
nearest point. A root that did not move stays where it is, on the scalp or not (an older file opens unchanged)."""
from types import SimpleNamespace

from ..core import rooted


def scalp_ground(scene, root, P):
    """the ground roots are held on (core/rooted.Ground), whether the head shows or not: the scene's hair cap (one made
    for another head is not used, as in the Draw: ops_draw.draw_rules), else the head. None without a head"""
    from . import pick, session
    if P.head is None:
        return None
    cap = getattr(scene, 'hs_cap', None)
    head = session.head_object(root)
    if cap is not None and (cap.get('hs_cap_of') not in (None, getattr(head, 'name', None)) or cap == head):
        cap = None
    return pick.draw_ground(root, P, cap)


def root_most_of(scene, P):
    """ops_draw.root_most for a scene"""
    from .ops_draw import root_most
    return root_most(SimpleNamespace(scene=scene), P)


class RootHold:
    """the roots among the anchors a move takes (made at its start); apply() after every step of it"""

    def __init__(self, context, root, P, anchors):
        self.ground = scalp_ground(context.scene, root, P)
        self.roots = rooted.rootAnchors(P, anchors) if self.ground is not None else []
        self.heights = rooted.rootHeights(self.roots, self.ground, root_most_of(context.scene, P)) if self.roots else []

    def apply(self, P, aim=None):
        """the roots back on the ground (positions from where the step put them); `aim(anchor)` -> the ray through the
        root's place on screen for a free move, None: the nearest ground point"""
        if not self.roots:
            return []
        from ..core.curves import markAnchorsDirty
        moved = rooted.holdRoots(self.roots, self.heights, self.ground, aim)
        if moved:
            markAnchorsDirty(P, moved); P.rev += 1
        return moved


def aim_of(view):
    """aim(anchor) for RootHold.apply in `view` (ops_select.View): the ray through the anchor's place on screen, None
    behind the view"""
    def aim(a):
        s = view.project(a.pos)
        return view.ray_xy(s[0], s[1]) if s is not None else None
    return aim


# ---- after any change (1.2.155): session.save_project ----

_seen = {}                                                          # root object name -> (the Project, {anchor id: (x, y, z)} of its roots when last read or saved)


def note(root, P):
    """where the project's roots stand now: what hold_moved compares with at the next save (session: read, saved)"""
    try:
        _seen[root.name] = (P, {a.id: (a.pos.x, a.pos.y, a.pos.z) for a in rooted.rootAnchors(P, list(P.anchors.values()))})
    except Exception:                                               # (never in the way of a save or a read)
        from . import errorlog
        errorlog.record('hold: the roots noted')
        _seen.pop(root.name, None)


def forget(root_name=None):
    if root_name is None:
        _seen.clear()
    else:
        _seen.pop(root_name, None)


def hold_moved(root, P, scene=None):
    """the roots of P that moved since it was last read or saved (note) and stand off the scalp now put back over the
    scalp's nearest point, each at the height it had before it moved (at most a drawn root's). Returns the anchors
    moved (their curves marked dirty). A project not noted before, or another instance of it, is left as it is"""
    seen = _seen.get(root.name)
    if seen is None or seen[0] is not P:
        return []
    was = seen[1]
    tol = P.S.scale * rooted.ON_TOL
    roots = rooted.rootAnchors(P, [P.anchors[i] for i in was if i in P.anchors])
    moved = [a for a in roots if max(abs(a.pos.x - was[a.id][0]), abs(a.pos.y - was[a.id][1]), abs(a.pos.z - was[a.id][2])) > tol]
    if not moved:
        return []
    import bpy
    from ..core.vec3 import V3
    scene = scene if scene is not None else bpy.context.scene
    if scene is None or not hasattr(scene, 'hairmesh'):
        return []
    ground = scalp_ground(scene, root, P)
    if ground is None:
        return []
    most = root_most_of(scene, P)
    before = [SimpleNamespace(pos=V3(*was[a.id])) for a in moved]
    out = rooted.holdOff(moved, rooted.rootHeights(before, ground, most), ground, most, tol)
    if out:
        from ..core.curves import markAnchorsDirty
        markAnchorsDirty(P, out)
    return out


def hold_these(context, root, P, anchors):
    """the roots among `anchors` that stand off the scalp put over its nearest point, at the height they stand now (at
    most a drawn root's): the new roots of Reverse, the curves Apply Symmetry made. Returns the anchors moved"""
    ground = scalp_ground(context.scene, root, P)
    if ground is None:
        return []
    roots = rooted.rootAnchors(P, anchors)
    if not roots:
        return []
    most = root_most_of(context.scene, P)
    out = rooted.holdOff(roots, rooted.rootHeights(roots, ground, most), ground, most, P.S.scale * rooted.ON_TOL)
    if out:
        from ..core.curves import markAnchorsDirty
        markAnchorsDirty(P, out); P.rev += 1
    return out
