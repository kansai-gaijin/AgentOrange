# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""A curve end held on another curve (ours, lot 1.4c): the original's Attachment (a.att = {c, t}), which only its crown
used — the upper ends of the crown curves on the parting line —, on any curve of any group.

- The end keeps its own anchor; the curve that holds it gets no anchor and keeps its shape. `t` is the arc fraction
  (by length) of the point it sits on; when that curve changes, the end follows it at the same fraction
  (updateAttachments, run by every operator and every step of a drag).
- No end is ever held on the live mirror image of a curve (the owner's rule, 03/12): the release over one is refused
  (NOT_IMAGE), and Apply Symmetry of a group whose ends hang on curves of a group that still mirrors live applies that
  group too, in the same step (symmetry.applyTogether).
- Apply Symmetry marks every copy with the curve it mirrors (Curve.mirOf = (id, axis)): the mirrored copy of an end
  held on X is held, in this order, on X's copy made by the same Apply, on X itself when it lies in the plane, on the
  copy marked as X's mirror (the newest: a copy of X's own copy before the curve X was made from), else on the curve
  through the mirrored point (mirroredAtt). Applying the groups in any order ends with the same holds. A curve lying in
  the plane has no live image: it does not take its group along (symmetry.appliedWith).
- A chain is fine (A held on B, B held on C); a loop (A held on B, B held on A) is refused when the end is released, and
  one read from a file is broken (updateAttachments)."""

from . import curves as CM
from . import model as M
from .convert import curveOnPlane, mirrorPt, symOf
from .edit import _serviceOwner, curvesWith, isVisible
from .geom import pointOnCurve
from .weld import nearestT

TOL = 0.002                                                         # × S.scale: an end farther than this from the curve is off it (updateAttachments' distance in the original, 11003)
MAX_PASSES = 16                                                     # a chain's depth followed in one sync

CAME_OFF = 'Anchor came off the curve it was attached to (Ctrl + drag slides along it)'
CAME_OFF_CONNECTOR = 'Anchor came off the connector (Ctrl + drag slides along it)'   # (the original's, 11003: a crown's connector)
LOOP_BROKEN = 'An attached end was let go: the attachments went round in a loop'
NO_OTHER_SIDE = '{n} mirrored end{s} found no curve on the other side: left loose where the mirror put {them}'


NOT_END = 'Not attached: only the free end of a curve attaches (not a middle anchor, an anchor attached already, nor one of a service curve)'
NOT_OWN = 'Not attached: {name} goes through this end'
NOT_SERVICE = 'Not attached: {name} is {what}, which holds no end'
NOT_HIDDEN = 'Not attached: {name} is hidden by its eye'
NOT_LOOP = 'Not attached: {name} hangs on this end (the attachments would go round in a loop)'
NOT_IMAGE = 'Not attached: the live mirror of {name} holds no end (Apply Symmetry makes it a curve)'
NOT_WELDED = 'Not attached: this end is also an anchor of {name}, {what} (Unweld it first)'
SERVICE_WHAT = {'disc': "a disc's ring", 'X junction': 'an edge curve of an X junction', 'walls': 'a junction curve of walls',
                'crown': "a crown's connector"}


def tol(P):
    return P.S.scale * TOL


def imageAxis(P, c):
    """the axis of the live mirror image of curve c (its group's Symmetry, or the nearest group above with it on), or
    None"""
    sym = symOf(P, c)
    return (sym.get('axis') or 'x') if sym else None


def tipPoint(P, att):
    """where `att` puts its end: the point of the curve at fraction t; None when the curve is gone or not built yet (the
    end then stays where it is)"""
    h = P.items.get(att.c)
    if h is None or h.type != 'curve' or len(h.samples) < 2:
        return None
    return pointOnCurve(h, att.t)


def _onCurve(h, p):
    """(t, the point) of curve h nearest to p"""
    t = nearestT(h, p)
    return t, pointOnCurve(h, t)


# ---------------- what may hold an end ----------------

def canReceive(P, c):
    """a curve an end may be attached to: a curve with 2+ anchors, its eye open (shown, or hidden by its group's Auto
    mode); not a disc's ring nor a service curve (a junction curve of Fill Hole or Unite, an edge curve of a converted
    modifier, which follow other curves)"""
    return (c is not None and c.type == 'curve' and len(c.anchors) >= 2 and not c.ring and not c.junc and not c.path
            and isVisible(P, c))


def isEnd(P, a):
    """an anchor that may be attached: not attached already, and every curve through it an open hair curve with it at
    one of its ends (a Y of ends hangs whole on it). Not the middle of any curve (a lock's root inserted in a crown's
    connector, the end of a crown curve on the parting line), nor an anchor of a service curve (a connector, a junction
    curve, a disc's ring: its anchors are its owner's to place, edit._serviceOwner). Only the gesture asks: an end held
    already (a file, the crown) stays held."""
    if a.att is not None:
        return False
    cs = curvesWith(P, a)
    return bool(cs) and all(not c.closed and _serviceOwner(c) is None and (c.anchors[0] is a or c.anchors[len(c.anchors) - 1] is a)
                            for c in cs)


def dependsOn(P, c, ids):
    """whether curve c hangs, through attached ends (a chain), on a curve whose id is in `ids`"""
    seen = set(); stack = [c]
    while stack:
        x = stack.pop()
        if x.id in ids:
            return True
        if x.id in seen:
            continue
        seen.add(x.id)
        for b in x.anchors:
            if b.att is not None:
                h = P.items.get(b.att.c)
                if h is not None and h.type == 'curve':
                    stack.append(h)
    return False


def targets(P, a, curves=None):
    """the curves anchor `a` may be attached to (among `curves`, default every curve): canReceive, not a curve through
    `a`, and none that hangs on a curve through `a` (that would be a loop)"""
    if not isEnd(P, a):
        return []
    mine = {c.id for c in curvesWith(P, a)}
    pool = P.curves() if curves is None else curves
    return [c for c in pool if c.id not in mine and canReceive(P, c) and not dependsOn(P, c, mine)]


def serviceWeld(P, a):
    """the service curve an end of hair curves is also an anchor of (welded on the end of a crown's connector, where
    the junction curves of a Fill Hole meet...): an anchor not attached, every hair curve through it open with it at one
    of its ends, and a service curve through it too — the first such curve, or None. It does not attach (isEnd: its
    anchors are the service curve's owner's to place); the release says so (question 6 of the stop of phase 2, the
    owner's answer B, 03/12)"""
    if a.att is not None:
        return None
    cs = curvesWith(P, a)
    hair = [c for c in cs if _serviceOwner(c) is None]
    if not hair or len(hair) == len(cs):
        return None
    if not all(not c.closed and (c.anchors[0] is a or c.anchors[len(c.anchors) - 1] is a) for c in hair):
        return None
    return next(c for c in cs if _serviceOwner(c) is not None)


def refusal(P, a, c):
    """why the end `a` may not be attached to curve c (the gesture's release over it, hairmesh.attach_end), or None when
    it may: not an end (an end welded on a service curve: which one, NOT_WELDED); c goes through it; c a service curve
    (a ring, a junction curve, an X junction's edge: its anchors are its owner's to place; a crown's connector holds
    ends); c hidden by its eye; c hanging on a curve through the end (a loop)"""
    if not isEnd(P, a):
        s = serviceWeld(P, a)
        o = _serviceOwner(s) if s is not None else None
        return NOT_WELDED.format(name=s.name, what=SERVICE_WHAT[o]) if s is not None and o is not None else NOT_END
    if c is None or c.type != 'curve':
        return None
    mine = {x.id for x in curvesWith(P, a)}
    if c.id in mine:
        return NOT_OWN.format(name=c.name)
    own = _serviceOwner(c)
    if own is not None and own != 'crown':
        return NOT_SERVICE.format(name=c.name, what=SERVICE_WHAT[own])
    if not isVisible(P, c):
        return NOT_HIDDEN.format(name=c.name)
    if dependsOn(P, c, mine):
        return NOT_LOOP.format(name=c.name)
    return None


def attachTip(P, a, c, t=None):
    """attaches the end `a` to curve c at fraction t (default: the point of c nearest to it), where it moves. Returns
    the toast."""
    if len(c.samples) < 2:
        CM.rebuildCurve(P, c)
    a.att = M.Attachment(c=c.id, t=nearestT(c, a.pos) if t is None else t)
    q = pointOnCurve(c, a.att.t)
    if q is not None:
        a.pos.copy(q)
    a.attPos = a.pos.clone()
    CM.markAnchorsDirty(P, [a])
    P.gen += 1
    return f'Attached to {c.name}: the end follows it (Ctrl + drag slides it along, Ctrl + click detaches)'


WELDED = 'Anchors welded'
WELDED_Y = 'Anchors welded — {names} extended along the longer curve (Y)'


def bornEnds(P, c, first, last):
    """(ours, lot 1.4c, phase 2b, the owner's request) the ends of a curve just drawn that fell on something: `first` and
    `last` are ('weld', anchor id) — the end goes into that anchor, as the weld pie's Weld (weld.weld: a Y at a middle
    anchor) —, ('attach', curve id[, t]) — the end held on that curve (attachTip), at fraction t when given —, or None. What no longer holds (the anchor
    or the curve gone, the anchor one of the curve's own, both ends on one anchor, a curve the end may not go on) is
    left out. Returns the toasts."""
    from . import weld as W
    if c is None or len(c.anchors) < 2:
        return []
    ends = [(c.anchors[0], first), (c.anchors[len(c.anchors) - 1], last)]
    out = []; into = None
    for e, ch in ends:
        if not ch:
            continue
        kind, tid, *at = ch                                         # (('attach', curve, t): at that fraction — under the cursor —, else the nearest to the end)
        CM.rebuild_dirty(P)                                         # (the arcs a frame would have made: weld and nearestT read them)
        if kind == 'weld':
            b = P.anchors.get(tid)
            if b is None or b is e or tid == into or b in c.anchors:
                continue
            ext = W.weld(P, e, b); into = tid
            out.append(WELDED_Y.format(names=', '.join(ext)) if ext else WELDED)
        elif kind == 'attach':
            h = P.items.get(tid)
            if h is None or h.type != 'curve' or h not in targets(P, e):
                continue
            out.append(attachTip(P, e, h, at[0] if at and at[0] is not None else None))
    if out:
        CM.rebuild_dirty(P)
    return out


# ---------------- following the curves ----------------

def _oneLoop(P):
    """an attached anchor closing a loop of holds (A held on B and B on A, or longer): the highest id on it, or None"""
    edges = {}                                                      # curve id -> [(its attached anchor, the curve id it is held on)]
    for c in P.curves():
        for b in c.anchors:
            if b.att is not None and b.att.c in P.items:
                edges.setdefault(c.id, []).append((b, b.att.c))
    color = {}

    def dfs(u, stack):
        color[u] = 1; stack.append(u)
        for _b, v in sorted(edges.get(u, ()), key=lambda e: e[0].id):
            if color.get(v) == 1:
                ring = set(stack[stack.index(v):])
                return max((x for k in ring for x, w in edges.get(k, ()) if w in ring), key=lambda x: x.id)
            if color.get(v) is None:
                r = dfs(v, stack)
                if r is not None:
                    return r
        color[u] = 2; stack.pop()
        return None
    for u in sorted(edges):
        if color.get(u) is None:
            r = dfs(u, [])
            if r is not None:
                return r
    return None


def _loopAnchors(P):
    """lets go of one end of every loop of holds (a file may bring one); returns them"""
    out = []
    while (b := _oneLoop(P)) is not None:
        b.att = None; out.append(b)
    return out


def updateAttachments(P):
    """the original's updateAttachments (hair-modeler.clean.html:10993) for any curve: attached ends sit on their
    curve — the curve changed: they follow it at the same arc fraction; moved together with it they stay; moved away
    from it (a plain drag) they come off it. Ours: a chain is followed (a few passes, the curves between rebuilt), a
    loop read from a file is broken. Returns (the anchors moved, the toasts)."""
    moved = []; toasts = []
    broke = _loopAnchors(P)
    if broke:
        for b in broke:
            b.attPos = None
        toasts.append(LOOP_BROKEN)
    for _ in range(MAX_PASSES):
        m, t = _pass(P)
        moved.extend(m); toasts.extend(t)
        if not m:
            break
        CM.rebuild_dirty(P)
    return moved, toasts


def _pass(P):
    moved = []; seen = set(); toasts = []
    for c in P.curves():
        for a in c.anchors:
            if a.att is None or id(a) in seen:
                continue
            seen.add(id(a))
            h = P.items.get(a.att.c)
            if h is None or h.type != 'curve' or any(x is a for x in h.anchors):
                a.att = None                                        # (the curve is gone: the end stays where it is)
                continue
            if len(h.samples) < 2:
                continue
            sig = M.attSigOf(h)
            dragged = a.attPos is not None and a.pos.distanceToSquared(a.attPos) > 1e-14
            if dragged or (a.attSig is not None and a.attSig != sig):
                # moved away by itself (a drag), or the curve was rebuilt with other anchors (one put or taken, reversed,
                # cut, extended): the fraction is read again where the end is — on it, it slides or stays; off it, it
                # comes off
                t2, q2 = _onCurve(h, a.pos)
                if q2 is None:
                    continue
                if q2.distanceTo(a.pos) > tol(P):
                    a.att = None; a.attPos = None; a.attSig = None; moved.append(a); toasts.append(CAME_OFF_CONNECTOR if h.conn else CAME_OFF)
                    continue
                a.att.t = t2
            a.attSig = sig
            q = tipPoint(P, a.att)
            if q is not None and q.distanceToSquared(a.pos) > 1e-14:
                a.pos.copy(q); moved.append(a)
            a.attPos = a.pos.clone()
    if moved:
        CM.markAnchorsDirty(P, moved)
    return moved, toasts


def retarget(P, olds, news):
    """curves `olds` were split into (also) curves `news` (a cut): an end attached to one of `olds` goes, where it is, to
    the nearest of them all that is still there, within the tolerance; else it comes off. Returns the toasts."""
    olds = set(olds); pool = [c for c in (P.items.get(i) for i in olds | set(news)) if c is not None and c.type == 'curve']
    toasts = []
    for a in P.anchors.values():
        if a.att is None or a.att.c not in olds:
            continue
        best = None; bd = tol(P)
        for c in pool:
            if any(x is a for x in c.anchors):
                continue
            if c.dirty or len(c.samples) < 2:
                CM.rebuildCurve(P, c)                               # (the pieces as the cut left them)
            t, q = _onCurve(c, a.pos)
            if q is not None and q.distanceTo(a.pos) <= bd:
                best = (c, t); bd = q.distanceTo(a.pos)
        if best is None:
            a.att = None; a.attPos = None; toasts.append(CAME_OFF)
        else:
            a.att = M.Attachment(c=best[0].id, t=best[1]); a.attPos = a.pos.clone()
        a.attSig = None
    return toasts


def unmark(P, ids):
    """an operation changed where curves `ids` start or end (reversed, cut, joined, extended, an end taken off): the arc
    fractions of a curve and of its Apply Symmetry mirror no longer match, so their mark goes (partner finds none; the
    mirrored point decides, mirroredAtt). Returns the marks it took, {curve id: mark}, for an operation that can be
    taken back in memory (edit.extrudeUndo)"""
    ids = set(ids); took = {}
    for c in P.curves():
        if c.mirOf is not None and (c.id in ids or c.mirOf[0] in ids):
            took[c.id] = c.mirOf
            c.mirOf = None
    return took


# ---------------- Apply Symmetry ----------------

def partner(P, c, ax):
    """the curve Apply Symmetry made as c's mirror across `ax`, or the one c was made the mirror of: the newest copy wins
    (the owner, 04/12) — the one curve marked as c's mirror first, else the curve c's own mark names (c a copy itself);
    more than one marked as c's mirror, or none and no mark: None. So "X mirror", whose group was applied again, pairs
    with "X mirror mirror" and not with X, whether that Apply came in the same step or before (mirroredAtt)"""
    ms = [x for x in P.curves() if x.mirOf is not None and x.mirOf[0] == c.id and x.mirOf[1] == ax]
    if ms:
        return ms[0] if len(ms) == 1 else None
    if c.mirOf is not None and c.mirOf[1] == ax:
        h = P.items.get(c.mirOf[0])
        if h is not None and h.type == 'curve':
            return h
    return None


def mirroredAtt(P, att, ax, at, imap=None, skip=()):
    """the attachment of the mirrored copy (across `ax`, an Apply Symmetry) of an end held by `att` at point `at`, in the
    owner's order (02/12; the live image of the curve dropped by the owner's rule of 03/12: its group is applied
    first, symmetry.applyTogether):
    - its curve copied by this same Apply, or by an earlier Apply of the same step (imap): on the copy;
    - its curve lying in the plane: on the curve, at the same fraction — it is its own mirror;
    - the copy marked as its curve's mirror (partner): on it, at the same fraction;
    - a curve through the mirrored point, within the tolerance (not the copy's own curves, `skip`);
    - else None (the end is left loose)."""
    h = P.items.get(att.c)
    if h is not None and h.type == 'curve':
        if imap and h.id in imap:
            return M.Attachment(c=imap[h.id], t=att.t)
        if curveOnPlane(P, h, ax):
            return M.Attachment(c=h.id, t=att.t)
        p = partner(P, h, ax)
        if p is not None:
            return M.Attachment(c=p.id, t=att.t)
    q = mirrorPt(P, at, ax); best = None; bd = tol(P)
    for c in P.curves():
        if c.id in skip or not canReceive(P, c) or len(c.samples) < 2:
            continue
        t = nearestT(c, q); p = pointOnCurve(c, t)
        d = p.distanceTo(q) if p is not None else None
        if d is not None and d <= bd:
            best = (c, t); bd = d
    return M.Attachment(c=best[0].id, t=best[1]) if best else None


def noOtherSide(n):
    return NO_OTHER_SIDE.format(n=n, s='' if n == 1 else 's', them='it' if n == 1 else 'them')
