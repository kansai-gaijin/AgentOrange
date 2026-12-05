# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
# Ported from Stylized HairMesh Creator 1.0.3 by catarackta (https://catarackta.netlify.app/), used with the author's permission.
"""The isolation and Solo of the original (hair-modeler.clean.html:11994-12056 of 1.0.3): S.iso, a state of the view,
is P.iso here — {'keep': set of ids, 'head': bool, 'group': id or None, 'solo': bool} or None —, never in the file nor
in the project's text (the add-on keeps it outside the undo history and puts it back on every Project it parses).
isVisible reads it through isoKept (edit.py); the eyes stay as they are. S.solo, the ◎ Solo button's state, is the
caller's (`solo` in, the new value out); the toasts come back as the message to report."""
from .edit import curvesWith
from .groups import isDescendant


def new_iso(keep=(), head=False, group=None, solo=False):
    return {'keep': set(keep), 'head': bool(head), 'group': group, 'solo': bool(solo)}


def ownIso(P):
    # port of ownIso (11996): Solo's isolation doesn't count as one of yours
    return P.iso is not None and not P.iso.get('solo')


def workingGroup(P, sel_items, sel_anchors):
    # port of workingGroup (11999): the selected group, or the group holding the selection / the last selected anchor's
    # curve (a lock curve before a crown connector); a disc's ring counts as its disc; never the Guides or Meshes group
    it = P.items.get(sel_items[len(sel_items) - 1]) if sel_items else None
    if it is None and sel_anchors:
        a = P.anchors.get(sel_anchors[len(sel_anchors) - 1])
        cs = curvesWith(P, a) if a is not None else []
        it = next((c for c in cs if not c.conn and not c.ring), cs[0] if cs else None)
    if it is not None and it.type == 'curve' and it.ring:
        it = P.items.get(it.ring)
    p = (it if it.type == 'group' else P.parentOf(it)) if it is not None else None
    while p is not None:
        if not p.guidesGroup and not p.meshesGroup:
            return p
        p = P.parentOf(p)
    return None


def endIsolate(P, sel_items, sel_anchors, solo):
    # port of endIsolate (11995)
    P.iso = None
    soloFollow(P, sel_items, sel_anchors, solo)


def soloOff(P, solo):
    # port of soloOff (12029): Ctrl+H / Shift+H / Ctrl+Shift+H while Solo is on switch it off and do nothing else.
    # (handled, solo, message)
    if not solo:
        return False, solo, None
    solo, _msg = setSolo(P, False, (), ())
    return True, solo, 'Solo off — everything is shown'


def setSolo(P, on, sel_items, sel_anchors):
    # port of setSolo (12030): (solo, message)
    solo = bool(on); msg = None
    if solo:
        soloFollow(P, sel_items, sel_anchors, solo)
        if P.iso is None:
            msg = 'Solo: select something in a group — only that group will be shown'
    elif P.iso is not None and P.iso.get('solo'):
        P.iso = None
    return solo, msg


def soloFollow(P, sel_items, sel_anchors, solo):
    # port of soloFollow (12017): Solo shows the group you work in, and switches to another group when something in it
    # is selected; nothing selected — the last group stays; an isolation of your own wins while it is on
    if P.iso is not None and P.iso.get('solo') and P.iso.get('group') is not None and P.iso['group'] not in P.items:
        P.iso = None                                                # its group was deleted
    if not solo or (P.iso is not None and not P.iso.get('solo')):
        return
    if P.iso is not None and P.iso.get('group') is not None:        # what is selected also belongs to the shown group: stay
        g = P.iso['group']
        if any(isDescendant(P, i, g) for i in sel_items):
            return
        for aid in sel_anchors:
            a = P.anchors.get(aid)
            if a is not None and any(isDescendant(P, c.id, g) for c in curvesWith(P, a)):
                return
    w = workingGroup(P, sel_items, sel_anchors)
    if w is None or (P.iso is not None and P.iso.get('group') == w.id):
        return
    P.iso = new_iso(group=w.id, solo=True)


def toggleIsolateGroup(P, sel_items, sel_anchors, solo):
    # port of toggleIsolateGroup (12006), Ctrl+Shift+H: (solo, message)
    done, solo, msg = soloOff(P, solo)
    if done:
        return solo, msg
    if ownIso(P):
        endIsolate(P, sel_items, sel_anchors, solo)
        return solo, None
    g = workingGroup(P, sel_items, sel_anchors)
    if g is None:
        return solo, 'Select something inside a group (or the group itself)'
    P.iso = new_iso(group=g.id)
    return solo, f'Only "{g.name}" is shown — Ctrl+Shift+H again to show everything'


def toggleIsolate(P, sel_items, sel_anchors, withHead, solo):
    # port of toggleIsolate (12036), Ctrl+H (withHead false) and Shift+H of the original (true): (solo, message)
    from .duplicate import meshMods
    from .tube import extrasOf
    done, solo, msg = soloOff(P, solo)
    if done:
        return solo, msg
    if ownIso(P):
        endIsolate(P, sel_items, sel_anchors, solo)
        return solo, None
    keep = set()

    def add(iid):
        it = P.items.get(iid)
        if it is None or iid in keep:
            return
        keep.add(iid)
        if it.type == 'group':
            for c in list(it.children):
                add(c)
        if it.type == 'surface':
            add(it.a); add(it.b)
        if it.type == 'guide' and getattr(it, 'rings', None):
            for r in it.rings:
                add(r)
        if it.type == 'tube':
            add(it.src)
            for x in extrasOf(P, it):
                add(x.id)
        if it.type == 'xmod':
            add(it.tube if it.tube is not None else it.mesh)
        if it.type == 'imesh':
            for x in meshMods(P, it):
                add(x.id)
        if it.type == 'crown':
            add(it.part); add(it.low)
    for i in sel_items:
        add(i)
    if sel_anchors:
        aset = set(sel_anchors)
        for c in P.curves():
            if any(a.id in aset for a in c.anchors):
                add(c.id)
    if not keep:
        return solo, 'Select something to isolate'
    P.iso = new_iso(keep, head=withHead)
    return solo, None


def isoText(P):
    # the isolation's part of the viewport's label (updatePaneDeco, 16705)
    iso = P.iso
    if iso is None:
        return ''
    g = P.items.get(iso['group']) if iso.get('group') is not None else None
    if iso.get('solo'):
        return f' · Solo: {g.name if g is not None else ""}'
    if iso.get('group') is not None:
        return f' · Isolated group: {g.name if g is not None else ""}'
    return ' · Isolated (+ head)' if iso.get('head') else ' · Isolated'
