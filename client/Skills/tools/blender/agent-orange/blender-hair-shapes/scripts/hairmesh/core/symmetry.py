# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
# Ported from Stylized HairMesh Creator 1.0.3 by catarackta (https://catarackta.netlify.app/), used with the author's permission.
"""Symmetry applied once (4.10): port of applySymmetry (hair-modeler.clean.html:14074), the group panel's
"Apply symmetry" button (8687-8689). The live mirrored display (syncMirrors, 14044) is the Blender side's (draw.py, the
curves and guides; live.py, the walls and the Profile modifiers); the mirror of the converted meshes at conversion
time (mirrorData) lives in convert.py. Snap to Mirror Plane (snapToMirrorPlane, lot 1.2e) is ours.

Pure Python, no bpy. Ids come from Project.uid and names from nextNumber: the scripts of
tests/test_symmetry_parity.py count on both. The toast, the undo step (commit) and the display
objects (setItemObj, renderOutliner) are the caller's."""
from . import attach as AT
from . import model as M
from .conversion import new_token
from .convert import curveOnPlane, mirrorPt, symOf, wallOnPlane
from .curves import markAnchorsDirty
from .duplicate import makeGuide
from .edit import addItem, curvesWith, makeCurve, newAnchor
from .js import index_of
from .tube import extrasOf


def symmetryMessage(mg):
    # the toast of applySymmetry (9900)
    return f'Symmetry applied — the mirrored half is in "{mg.name}"'


def _names(gs):
    """"A"; "A" and "B"; "A", "B" and "C\""""
    ns = [f'"{g.name}"' for g in gs]
    return ns[0] if len(ns) == 1 else ', '.join(ns[:-1]) + ' and ' + ns[-1]


def symmetriesMessage(mgs):
    """ours: the toast of an Apply of several groups at once (applyTogether)"""
    return symmetryMessage(mgs[0]) if len(mgs) == 1 else f'Symmetry applied — the mirrored halves are in {_names(mgs)}'


# ---- Apply Symmetry together (ours, the owner's rule of 03/12: no end is ever held on a live mirror image) ----
# An end held on a curve whose group still mirrors live would have its mirrored copy held on that curve's live image,
# a state the user never made (it stays in the air when the Symmetry goes off). So the Apply of a group whose ends hang
# on curves of groups that mirror live applies those groups too, in the same step, after a confirmation (the operator's
# invoke): only the groups that hold climb; a group that holds is applied alone, its live preview falling on the copies.

def symGroup(P, it):
    """the group whose Symmetry mirrors `it` live: itself (a group) or the nearest group above with it on (symOf,
    9153), or None"""
    p = it if it.type == 'group' else P.parentOf(it)
    while p:
        if getattr(p, 'sym', None) and p.sym.get('on'):
            return p
        p = P.parentOf(p)
    return None


def _subtree(P, g):
    """the ids of g and of every group inside it"""
    out = set(); stack = [g.id]
    while stack:
        i = stack.pop()
        out.add(i)
        it = P.items.get(i)
        if it is not None and it.type == 'group':
            stack.extend(x for x in it.children if P.items.get(x) is not None and P.items[x].type == 'group')
    return out


def appliedWith(P, g):
    """the groups an Apply of g applies too (the owner's rule, 03/12): the groups that mirror live (symGroup), across
    g's own axis, the curves holding ends of the curves under g, then the ones that mirror live the curves holding
    theirs, and so on. Returns (those groups in the order they were found — the nearest first —, {group id: [the ids
    of the groups of the list holding its ends]}: who holds whom, g's own holders by g, none back to g).
    Left out, the end's copy then going where the mirrored point says (attach.mirroredAtt, or loose with the notice):
    a group mirroring across another axis (its image is not where the copy goes), a group above one of the list (its
    Apply would copy that one too) — both kept as they are by the owner, 04/12 —; a curve under one of the list (that
    Apply copies it); a curve lying in the mirror plane (the owner, 04/12: it is its own mirror and has no live image —
    the end's copy goes on it, at the same fraction —, so a crown's centre curve does not take its group along)."""
    sym = g.sym or {}
    if not sym.get('on'):
        return [], {}
    ax = sym.get('axis') or 'x'
    order = [g]; holds = {}; subs = {g.id: _subtree(P, g)}; above = set(_groupsAbove(P, g))
    k = 0
    while k < len(order):
        x = order[k]; k += 1
        for c in P.curves():
            if c.parent not in subs[x.id]:
                continue
            for a in c.anchors:
                h = P.items.get(a.att.c) if a.att is not None else None
                if h is None or h.type != 'curve' or any(h.parent in s for s in subs.values()):
                    continue
                if curveOnPlane(P, h, ax):                          # (its own mirror, no live image: the end's copy goes on it; the owner, 04/12)
                    continue
                hg = symGroup(P, h)
                if hg is None or (hg.sym.get('axis') or 'x') != ax or hg.id in above:
                    continue
                if hg.id not in subs:
                    order.append(hg); subs[hg.id] = _subtree(P, hg); above |= set(_groupsAbove(P, hg))
                if hg is not g and hg.id not in holds.setdefault(x.id, []):
                    holds[x.id].append(hg.id)
    return order[1:], {i: v for i, v in holds.items() if v}


def togetherText(P, g):
    """(title, message, confirm button) of the confirmation an Apply of g asks for when it applies other groups too
    (appliedWith), or None when it applies g alone"""
    others, holds = appliedWith(P, g)
    if not others:
        return None
    parts = []
    for x in [g, *others]:
        hs = [P.items[i] for i in holds.get(x.id, ())]
        if hs:
            parts.append(f'Ends of "{x.name}" are attached to curves of {_names(hs)}' if not parts else f'ends of "{x.name}" to curves of {_names(hs)}')
    one = len(others) == 1
    message = ', '.join(parts) + (', which still mirrors live: its Symmetry is applied too, in one undo step' if one
                                  else ', which still mirror live: their Symmetry is applied too, in one undo step')
    return (f'Apply Symmetry of "{g.name}" with {_names(others)}?', message, 'Apply Both' if one else f'Apply All {len(others) + 1}')


REPEAT_TOGETHER = 'Not applied: Apply Symmetry of "{g}" applies {others} too, whose curves hold its ends: use the Apply Symmetry button, which asks first'


def repeatRefusal(P, g):
    """(ours, finding 57 of the review, the owner, 04/12) the status bar's words when Repeat Last (Shift + R) would apply
    g and, with no confirmation, the groups holding its ends (appliedWith); None when g is applied alone"""
    others, _holds = appliedWith(P, g)
    if not others:
        return None
    return REPEAT_TOGETHER.format(g=g.name, others=_names(others))


def applyTogether(P, g):
    """Apply Symmetry of g and of the groups it needs (appliedWith), in one step: the farthest of them first, g last,
    the frame settled between two (a disc's hits, as between two clicks). An end whose curve a later Apply of the step
    copies waits for that copy (two groups may hold each other's ends); one whose curve an earlier Apply of the step
    copied goes on that copy. Returns (the mirror groups, the toast), or
    ([], '') when g's Symmetry is not on."""
    from .scene import settle
    others, _holds = appliedWith(P, g)
    order = [*reversed(others), g]
    later = {x.id for x in order}; pending = []; made = {}
    mgs = []; no_side = 0; tails = []
    for k, x in enumerate(order):
        if k:
            settle(P)
        later.discard(x.id)
        mg, n, tail = _applyOne(P, x, later, pending, made)
        if mg is not None:
            mgs.append(mg); no_side += n
            if tail:
                tails.append(tail)
    no_side += len(pending)                                         # (none should wait past the step: left loose)
    if not mgs:
        return [], ''
    return mgs, '. '.join([symmetriesMessage(mgs), *([AT.noOtherSide(no_side)] if no_side else []), *tails])


def crownLooseText(n, master=None, symmetric=False, both=False):
    """ours (lot 1.4c): the toast's second sentence when `n` mirrored anchors of the copy came off a crown — anchors
    welded on a crown's connector whose mirrored point holds no anchor of it (a crown that is not symmetric, or a
    symmetric one whose connector got the roots after: a curve end welded on it adds an anchor on that side only, as in
    the original). The way to keep them on: crownMakeSymmetric from the lock's side (`master`, the side of the roots: 1
    +X, -1 -X; None when the group mirrors across another axis than the crown's X) copies that side's connector
    anchors, the roots among them, onto the other, and Apply then welds the mirrored roots there (outsideMirror; from
    the other side a root that is not near a mirrored anchor stays loose). `symmetric`: the crowns are symmetric
    already — their Symmetric box is on, the way is Mirror Again alone. `both`: the roots that came off are on both
    sides — crownMakeSymmetric leaves the other side's own anchors where they are, so no side keeps them all on: they
    are welded by hand, each dragged onto the lower connector (the Attach pie, or Weld over one of its anchors)"""
    from .crowntool import SIDE_PIE
    them = 'them' if n != 1 else 'it'
    head = f'{n} mirrored root{"s" if n != 1 else ""} came off the crown (no anchor of it at the mirrored spot)'
    if both:
        return f"{head}. The group's roots are on both sides of the crown: weld {them} by hand, dragging each one onto the lower connector"
    if symmetric:
        pick = f', pick "{SIDE_PIE[master]}"' if master is not None else ''
        return f'{head}. To keep {them} on: undo, Mirror Again in the crown sheet{pick}, then Apply again'
    if master is None:
        return f'{head}. To keep {them} on: undo, make the crown symmetric (Symmetric or Mirror Again in the crown sheet), then Apply again'
    return f'{head}. To keep {them} on: undo, Symmetric (or Mirror Again) in the crown sheet, pick "{SIDE_PIE[master]}", then Apply again'


def applySymmetry(P, g):
    """port of applySymmetry (hair-modeler.clean.html:14074): g alone (the operator applies the groups g needs with it,
    applyTogether). Returns (the mirror group, the toast), or (None, None) when the group's symmetry is not on."""
    mg, no_side, tail = _applyOne(P, g, (), None)
    if mg is None:
        return None, None
    return mg, '. '.join([symmetryMessage(mg), *([AT.noOtherSide(no_side)] if no_side else []), *([tail] if tail else [])])


def _applyOne(P, g, later, pending, made=None):
    """port of applySymmetry (hair-modeler.clean.html:14074): bake the mirrored copy into real, editable curves and
    surfaces (anchors lying on the plane stay shared). The copy goes into its own group "<name> mirror" right after
    the original (sub-groups are recreated inside it), with the same colour and conversion settings.

    What the original does, step by step (and so this port):
    - every sub-group gets a group "<name> mirror" inside the mirror of its parent (at the end of its list); the mirror
      group of `g` goes right after `g`. Colour, Curves & anchors (guides), conv, expanded, visible and labels are
      copied, not the symmetry, the Guides / Meshes flags nor guidesOff; a ticked group's mirror is ticked too;
    - every curve of the group (its sub-groups too, rings included; ours, lot 1.4c: but one lying in the plane,
      convert.curveOnPlane, which the mirrored side uses as it is) gets a mirrored curve "<name> mirror" with
      Roundness, Smoothing and `para` (1.0.1), its anchors mirrored about S.center[axis] — an anchor within
      S.scale * 1e-4 of the plane is the same anchor (shared, a weld across the plane) —, each new anchor with the
      smoothness and the cross-section `sec` (1.0.1) of its source; the handle overrides mirrored (the axis component
      negated). Not copied: closed, ring, junc, conn, Even out (asm / asrc), the anchors' pass / att. Ours (lot 1.4c,
      the owner's rules of 02/12): every copy is marked as the mirror of its curve (mirOf); an end attached to a curve
      (a.att) is never shared across the plane nor taken for another curve's anchor — its copy gets an anchor of its
      own, attached by attach.mirroredAtt (on the curve's copy, the curve itself lying in the plane, the copy marked as
      its mirror, or the curve through the mirrored point), else left loose with the notice attach.noOtherSide. Never
      on the curve's live image (the owner's rule, 03/12): an end whose curve a later Apply of the same step copies
      (`later`, the ids of the groups still to apply; applyTogether) waits in `pending` and is attached to the copy
      when that Apply makes it; one whose curve an earlier Apply of the step copied (`made`, {curve id: its copy's id},
      which this Apply adds to) goes on that copy, whatever the marks say (the curve may be a copy itself, whose mark
      names the curve it was made from);
    - every wall: "<name> mirror" between the mirrored curves (a curve outside the group stays as it is), its p copied
      (ours, lot 1.4c: a wall whose two curves lie in the plane is not copied, convert.wallOnPlane);
    - every guide in the group (makeGuide, 14106: in the Guides group, whatever its parent — makeGuide ignores it):
      a guide LINE "<name> mirror" through the same arc fractions of the mirrored curves, its p copied. A disc in the
      group is no exception: its hits (where the hair pierces it, found by rebuildDisc every frame) become the hits of
      a guide line "Disc N mirror" — the disc itself (its rings) is not mirrored;
    - every converted mesh not mirrored yet (symBaked false): "<name> mirror", the points mirrored and every face
      reversed, confirmed (pending false), with no source walls;
    - every Profile modifier of a mirrored curve (12526): "<name> mirror" on the mirrored curve, the profile mirrored
      across the lock (x negated, the order reversed so it keeps its winding; the three profiles of `profs` too), rot0 /
      rot1 / rot2 negated, its extras (xmod) copied with the twist's `deg` negated, the masks copied;
    - crowns, caps, fill holes, density items: not copied.
    Then the group's symmetry is switched off (g.sym = {...sym, on: false}) and every curve is dirty.

    Returns (the mirror group, how many mirrored ends found no curve on the other side, the crown's sentence of the
    toast or None), or (None, 0, None) when the group's symmetry is not on (the original returns without a word; its
    button is disabled then, 8688). The selection is not changed (the group stays selected)."""
    sym = g.sym
    if not sym or not sym.get('on'):
        return None, 0, None
    ax = sym.get('axis'); eps = P.S.scale * 1e-4
    cc = P.settings.convChecked

    def cloneGroup(src, parent, after):
        n = addItem(P, 'group', parent); n.name = src.name + ' mirror'
        n.color = src.color; n.guides = src.guides or 'auto'; n.conv = dict(src.conv) if src.conv else None
        n.expanded = src.expanded; n.visible = src.visible; n.labels = dict(src.labels) if src.labels else None
        if after is not None:
            arr = P.childrenOf(parent)
            arr.pop(index_of(arr, n.id))                            # splice(indexOf(n.id), 1)
            arr.insert(index_of(arr, after) + 1, n.id)              # splice(indexOf(after) + 1, 0, n.id)
        if src.id in cc and n.id not in cc:                         # S.convChecked.add (a Set)
            cc.append(n.id)
        return n
    mg = cloneGroup(g, g.parent, g.id)
    gmap = {g.id: mg.id}
    lst = []

    def walk(ids):
        for iid in ids:
            it = P.items[iid]
            if it.type == 'group':
                gmap[it.id] = cloneGroup(it, gmap.get(it.parent), None).id
                walk(it.children)
            else:
                lst.append(it)
    walk(list(g.children))

    def par(it):
        p = gmap.get(it.parent)
        return mg.id if p is None else p                            # gmap.get(it.parent) ?? mg.id
    amap = {}; imap = {}
    copied = {id(i) for i in lst}
    outside = [c for c in P.curves() if id(c) not in copied]        # (ours, lot 1.1.2, item 12: a crown, another group's curve)
    welded_out = {x.id for c in outside for x in c.anchors}
    on_crown = {x.id: k for k in P.crowns() for c in (P.items.get(k.low), P.items.get(k.part))
                if c is not None and id(c) not in copied for x in c.anchors}   # (a connector copied with the group — Apply on the crown's own group — is a plain curve of the copy: its anchors no roots on a crown)
    loose = {}                                                      # (ours, lot 1.4c: welded on a crown, no anchor of it at the mirrored point: its side in X)
    loose_sym = set()                                               # (whether each crown they came off is symmetric already)
    held = []                                                       # (ours, lot 1.4c: (the copy, the source) of every attached end, attached once every curve is copied)

    def outsideMirror(a):
        # an anchor welded on a curve outside the copy (a lock's root on a crown's connector): its mirror is the anchor
        # those curves have at the mirrored point, when they have one (a symmetric crown) — the original makes a new
        # anchor there, which the crown edited leaves behind
        if a.id not in welded_out:
            return None
        q = mirrorPt(P, a.pos, ax)
        return next((x for c in outside for x in c.anchors if x.pos.distanceTo(q) < eps * 10), None)

    def cpA(a):
        n = amap.get(a.id)
        if n is None:
            if a.att is not None:                                   # (ours, lot 1.4c: an attached end, its own anchor: attached below)
                n = newAnchor(P, mirrorPt(P, a.pos, ax)); n.smooth = a.smooth
                if a.sec is not None:
                    n.sec = a.sec
                held.append((n, a))
            elif abs(getattr(a.pos, ax) - getattr(P.S.center, ax)) < eps:
                n = a
            elif (o := outsideMirror(a)) is not None:
                n = o
            else:
                if a.id in on_crown:
                    loose[a.id] = a.pos.x - P.S.center.x
                    loose_sym.add(bool((on_crown[a.id].p.get('sym') or {}).get('on')))
                n = newAnchor(P, mirrorPt(P, a.pos, ax)); n.smooth = a.smooth
                if a.sec is not None:
                    n.sec = a.sec                                   # 1.0.1 (9877)
            amap[a.id] = n
        return n

    def flipV(v):
        q = v.clone(); setattr(q, ax, -getattr(q, ax)); return q
    flat = {i.id for i in lst if i.type == 'curve' and curveOnPlane(P, i, ax)}   # (ours, lot 1.4c: not copied; imap.get(x, x) keeps them)
    for cv in [i for i in lst if i.type == 'curve' and i.id not in flat]:
        n = makeCurve(P, par(cv)); n.name = cv.name + ' mirror'; n.visible = cv.visible
        if cv.round:
            n.round = cv.round
        if cv.fair:
            n.fair = cv.fair
        if cv.para:
            n.para = True                                           # 1.0.1 (9882)
        n.anchors = [cpA(a) for a in cv.anchors]
        n.mirOf = (cv.id, ax)                                       # (ours, lot 1.4c: "the mirror of curve X", read by attach.partner)
        for aid, o in cv.ovr.items():
            a = next((x for x in cv.anchors if x.id == aid), None)
            if a is not None:
                n.ovr[cpA(a).id] = M.HandleOverride(in_=flipV(o.in_) if o.in_ else None, out=flipV(o.out) if o.out else None)
        imap[cv.id] = n.id
    no_side = 0                                                     # (ours, lot 1.4c: the attached ends whose copy found no curve)
    waiting = [(n, a.att.copy(), a.pos.clone(), {c.id for c in curvesWith(P, n)}, ax) for n, a in held]
    if pending is not None:                                         # (the ends of an earlier Apply of the step whose curve this one copies)
        waiting += [e[:5] for e in pending if e[5] == g.id]
        pending[:] = [e for e in pending if e[5] != g.id]
    for n, att0, at, skip, ax0 in waiting:
        h = P.items.get(att0.c)
        w = next((x for x in _groupsAbove(P, h) if x in later), None) if pending is not None and h is not None else None
        if w is not None:                                           # (its curve is copied by a later Apply of the step: it waits for the copy)
            pending.append((n, att0, at, skip, ax0, w))
            continue
        att = AT.mirroredAtt(P, att0, ax0, at, {**made, **imap} if made else imap, skip=skip)
        if att is None:
            no_side += 1
        else:
            n.att = att; n.attPos = None                            # (attach.updateAttachments puts it on its curve)
    if made is not None:
        made.update(imap)
    for s in [i for i in lst if i.type == 'surface' and not wallOnPlane(P, i, ax)]:
        addItem(P, 'surface', par(s), {'name': s.name + ' mirror', 'visible': s.visible, 'a': imap.get(s.a, s.a), 'b': imap.get(s.b, s.b), 'p': dict(s.p), 'dirty': True})
    for gd in [i for i in lst if i.type == 'guide']:
        n = makeGuide(P, gd.parent, [{'c': imap.get(h.get('c'), h.get('c')), 't': h.get('t')} for h in gd.hits], dict(gd.p))
        n.name = gd.name + ' mirror'; n.visible = gd.visible
    # profile modifiers on the mirrored curves: the profile is mirrored across the lock (x -> -x, the order reversed so it
    # keeps its winding), the rotations and the twist turn the other way; the extras go with them (12526)
    def flipProf(Pr):
        return [[-q[0], q[1]] for q in Pr][::-1]
    for t in [i for i in lst if i.type == 'tube' and (i.src in imap or i.src in flat)]:
        p = dict(t.p)
        for k in ('rot0', 'rot1', 'rot2'):
            if p.get(k):
                p[k] = -p[k]
        n = addItem(P, 'tube', par(t), {'name': t.name + ' mirror', 'visible': t.visible, 'src': imap.get(t.src, t.src), 'profile': flipProf(t.profile), 'p': p, 'dirty': True})
        if t.profs:
            n.profs = [flipProf(Pr) for Pr in t.profs]; n.profile = n.profs[0]
        for x in extrasOf(P, t):
            xp = dict(x.p)
            if x.kind == 'twist' and xp.get('deg'):
                xp['deg'] = -xp['deg']
            addItem(P, 'xmod', par(x), {'name': x.name + ' mirror', 'visible': x.visible, 'tube': n.id, 'kind': x.kind, 'p': xp, 'mask': list(x.mask) if x.mask else None})
    for m in [i for i in lst if i.type == 'mesh' and not i.symBaked]:
        data = M.MeshData(pos=[mirrorPt(P, p, ax) for p in m.data.pos], faces=[list(reversed(f)) for f in m.data.faces])
        addItem(P, 'mesh', par(m), {'name': m.name + ' mirror', 'pending': False, 'srcSurfs': [], 'data': data, 'token': new_token()})
    g.sym = {**sym, 'on': False}
    for c in P.curves():
        c.dirty = True
    P.gen += 1; P.rev += 1
    if not loose:
        return mg, no_side, None
    sides = {1 if dx > 0 else -1 for dx in loose.values()}
    both = ax == 'x' and len(sides) == 2                            # (off on both sides: no Mirror Again keeps them all)
    master = sides.pop() if ax == 'x' and len(sides) == 1 else None    # (the crown mirrors across X only)
    return mg, no_side, crownLooseText(len(loose), master, symmetric=loose_sym == {True}, both=both)


def _groupsAbove(P, it):
    """the ids of the groups above item `it`, the nearest first"""
    out = []; p = P.parentOf(it)
    while p:
        out.append(p.id); p = P.parentOf(p)
    return out



# ---- Snap to Mirror Plane (ours, lot 1.2e: not in the original) ----
# applySymmetry keeps an anchor shared across both halves only when it lies within S.scale * 1e-4 of the plane (cpA,
# 14092); an anchor put on the plane by eye becomes two and the halves are not joined. The snap puts it there exactly.

def snapPlane(P, a):
    """(axis, plane coordinate) an anchor snaps to: the Symmetry its curves follow (symOf 14035) — the first of its
    curves, in scene order (curvesWith), whose group or a group above has Symmetry on —; none: the head center's X
    (the plane the group sheet shows with the Symmetry off, groups.symInfo)"""
    for c in curvesWith(P, a):
        sym = symOf(P, c)
        if sym is not None:
            ax = sym.get('axis') or 'x'
            return ax, getattr(P.S.center, ax)
    return 'x', P.S.center.x


def snapFree(anchors):
    """the anchors a snap may move: not the ones attached to a curve (a.att), which follow it
    (crowntool.updateAttachments, run by every save, would put them back, slid along the connector)"""
    return [a for a in anchors if a.att is None]


def snapToMirrorPlane(P, anchors):
    """Puts every free anchor (snapFree) exactly on its mirror plane (snapPlane): only the axis coordinate changes, to
    the plane's own value (the double, never the sheet's rounding); the curves through them are dirty, as after a move.
    Returns how many anchors it took (on the plane already: they stay)."""
    free = snapFree(anchors)
    for a in free:
        ax, plane = snapPlane(P, a)
        setattr(a.pos, ax, plane)
    if free:
        markAnchorsDirty(P, free); P.rev += 1
    return len(free)
