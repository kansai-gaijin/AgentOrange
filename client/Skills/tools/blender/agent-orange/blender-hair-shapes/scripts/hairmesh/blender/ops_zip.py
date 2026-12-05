# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""Lot 1.3b, F6: Zip the curves inside Blender (the original's anchor pie item and its two pies, zipPieItem,
openZipSidePie and openZipTargetPie, hair-modeler.clean.html:11586-11615 of 1.0.3; the data part is core/zip.py).

  hairmesh.zip_curves (anchor, side, target)   the curves through the anchor on one side of it become one trunk of
                                        shared anchors, onto the averaged position (target -1) or onto one of the curves

The item sits where the original's anchor pie puts it, in place of "Detect Fill Outline Here" (`zipPieItem(a) ||
fillPieItem`, 11717): the anchor pie's Weld / Split / Curves submenu and the anchor sheet's block of the same name
(ops_weld._anchor_more). The two pies are two submenus here: the side (Above / Below the Anchor, with how many curves;
a side with fewer than 2 dimmed), then the target (The Averaged Position, then the curves, a name shared by two
curves told apart by its group as the original does). The coloured preview the original shows while the pointer is on
an item (zipShow) is not drawn: a Blender menu tells nobody which item the pointer is on (features-adicionadas)."""
import bpy
from bpy.props import EnumProperty, IntProperty

from ..core import zip as Z
from . import select
from .ops_weld import _ItemsMenu, _anchor, _finish, _poll

SIDES = [('UP', 'Above', 'The parts of the curves above the anchor'), ('DOWN', 'Below', 'The parts of the curves below the anchor')]


def offered(P, a):
    """whether the anchor pie offers the zip (zipPieItem 11586: 2+ parts on a side)"""
    if P is None or a is None:
        return False
    Zp = Z.zipParts(P, a)
    return len(Zp['up']) >= 2 or len(Zp['down']) >= 2


def zip_item(P, a, short=False):
    """the anchor menus' item, or None (the anchor joins fewer than 2 curves on either side)"""
    if not offered(P, a):
        return None
    return ('menu', HAIRMESH_MT_zip.bl_idname, 'Zip' if short else 'Zip the Curves', 'LINKED')


def _last(context):
    root, P, sel = select.current(context)
    a = P.anchors.get(sel.last_anchor) if P is not None and sel.anchors else None
    return P, a


def side_items(context):
    """openZipSidePie (11592): Above / Below the Anchor (n curves), or dimmed — fewer than 2 curves"""
    P, a = _last(context)
    if not offered(P, a):
        return []
    Zp = Z.zipParts(P, a); out = []
    for side, menu, lab, icon in (('up', HAIRMESH_MT_zip_up, 'Above the Anchor', 'TRIA_UP'), ('down', HAIRMESH_MT_zip_down, 'Below the Anchor', 'TRIA_DOWN')):
        n = len(Zp[side])
        out.append(('menu', menu.bl_idname, f'{lab} ({n} curves)', icon) if n >= 2 else ('label', f'{lab}: fewer than 2 curves', icon))
    return out


def target_items(context, side):
    """openZipTargetPie (11598): The Averaged Position, then each curve of the side (a name two curves share: with its
    group's name, `group · curve`)"""
    P, a = _last(context)
    if P is None or a is None:
        return []
    ps = Z.zipParts(P, a)[side]
    if len(ps) < 2:
        return []
    S = 'UP' if side == 'up' else 'DOWN'
    names = [p.c.name for p in ps]
    dup = {n for n in names if names.count(n) > 1}

    def name(c):
        g = P.parentOf(c)
        return f'{g.name} · {c.name}' if c.name in dup and g is not None else c.name
    out = [('op', 'hairmesh.zip_curves', 'The Averaged Position', 'PIVOT_MEDIAN', {'anchor': a.id, 'side': S, 'target': -1}), ('sep',)]
    out += [('op', 'hairmesh.zip_curves', name(p.c), 'CURVE_DATA', {'anchor': a.id, 'side': S, 'target': p.c.id}) for p in ps]
    return out


class HAIRMESH_OT_zip_curves(bpy.types.Operator):
    """Zip the curves through the anchor on one side of it into one trunk of shared anchors, onto their averaged position or onto one of them"""
    bl_idname = 'hairmesh.zip_curves'
    bl_label = 'Zip the Curves'
    bl_options = {'REGISTER', 'UNDO'}

    anchor: IntProperty(name='Anchor', description='The shared anchor (default: the last selected one)', default=-1)
    side: EnumProperty(name='Side', items=SIDES, default='UP')
    target: IntProperty(name='Onto', description='The curve whose part becomes the trunk (-1: the averaged position)', default=-1)

    @classmethod
    def poll(cls, context):
        return _poll(context)

    def execute(self, context):
        root, P, sel = select.current(context)
        a = _anchor(P, sel, self.anchor)
        if a is None:
            self.report({'INFO'}, 'Select an anchor shared by two or more curves')
            return {'CANCELLED'}
        target = P.items.get(self.target) if self.target >= 0 else None
        if self.target >= 0 and (target is None or target.type != 'curve'):
            self.report({'INFO'}, f'No curve {self.target}')
            return {'CANCELLED'}
        msg = Z.zipApply(P, a, 'up' if self.side == 'UP' else 'down', target)
        if msg is None:
            self.report({'INFO'}, f"Fewer than 2 curves {'above' if self.side == 'UP' else 'below'} the anchor")
            return {'CANCELLED'}
        return _finish(context, root, P, sel.prune(P), self.report, msg)


class HAIRMESH_MT_zip(_ItemsMenu):
    """Zip the curves through the last selected anchor on one side of it into one trunk of shared anchors"""
    bl_idname = 'HAIRMESH_MT_zip'
    bl_label = 'Zip the Curves at the Anchor'
    items = staticmethod(side_items)


class HAIRMESH_MT_zip_up(_ItemsMenu):
    """Zip the curves above the anchor onto their averaged position or onto one of them"""
    bl_idname = 'HAIRMESH_MT_zip_up'
    bl_label = 'Zip the Curves Above the Anchor Onto'
    items = staticmethod(lambda context: target_items(context, 'up'))


class HAIRMESH_MT_zip_down(_ItemsMenu):
    """Zip the curves below the anchor onto their averaged position or onto one of them"""
    bl_idname = 'HAIRMESH_MT_zip_down'
    bl_label = 'Zip the Curves Below the Anchor Onto'
    items = staticmethod(lambda context: target_items(context, 'down'))


CLASSES = (HAIRMESH_OT_zip_curves, HAIRMESH_MT_zip, HAIRMESH_MT_zip_up, HAIRMESH_MT_zip_down)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)

