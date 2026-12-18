# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Agent Orange
"""Where the roots of the hair curves go when anchors are moved by hand (ours, Hair from Shapes 1.2.154; 1.2.132 began
it: ops_draw.RootKeep). A root is the first anchor of an open hair curve (core/rooted.rootAnchors); it slides over the
ground the Draw puts roots on (the hair cap, else the head: ops_draw.draw_rules), each at the height it had over it
when the move began, no more than a drawn root's (ops_draw.root_most).

A free move (the drag in Select, G and the gizmo's view handle with no axis and no typed value) aims each root through
where the move shows it on screen: the root stays under the cursor (with the offset it was grabbed at) and only its
depth changes; aimed past the cap's edge it stops on the edge, off the head on the outline. Any other move (an axis, a
typed value, the gizmo's arrows) puts it over the ground's point nearest to where the move took it."""
from ..core import rooted


class RootHold:
    """the roots among the anchors a move takes (made at its start); apply() after every step of it"""

    def __init__(self, context, root, P, anchors):
        from .ops_draw import draw_rules, root_most
        self.ground = draw_rules(context, root, P).ground
        self.roots = rooted.rootAnchors(P, anchors) if self.ground is not None else []
        self.heights = rooted.rootHeights(self.roots, self.ground, root_most(context, P)) if self.roots else []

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
