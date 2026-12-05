# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""Lot 4.4 (docs/fase-4-plano.md, step 4.4): the D's Modifiers tab (key 6) and its Topology page — Cap, Fill holes and
Density, items of a group that shape the mesh of its locks (the original's modifierPanel 10259: capPanel 10594,
fillPanel 13610, tipPanel 10648) — and the sheets of a selected Cap (capProps 7341), Fill holes (skinProps 13595) and
Density (tipProps 10682). The core is core/topology.py; the previews (D4.5: the cap's fill and bevel rings, the
Fill's walls to be) go into their group's live object (live.topo_previews).

The settings for new items (the original's S.capDefaults, S.skinDefaults, S.tipDefaults) live on the Scene; the
sheets' controls on the WindowManager are views on the selected item, its rebuild and undo step when the slider stops
(deferred.py), like the crown's. The Density brush is step 4.8: nothing here paints."""
from typing import TYPE_CHECKING

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty
from bpy.types import PropertyGroup

from ..core import curves as CM, effects as EF, groups as G, topology as TP
from ..core.density import TIP_DEFAULTS
from ..core.model import CAP_DEFAULTS, EVEN_DEFAULTS, SHELL_DEFAULTS
from . import deferred, live, owner, select, session
from .coords import f32, field_same
from .props import add_unit_twins, measure

CAP_MODES = (('QUAD', 'Quads', 'A grid of quads (+1 triangle on an odd loop)', 0),
             ('POINT', 'Collapse to a Point', 'A fan of triangles to the center', 1),
             ('TRIS', 'Fewest Triangles', 'n − 2 triangles, no new vertices', 2))
TOPO_TABS = (('CAP', 'Cap', 'Close the open ends of the locks of a group. Blue is the preview itself, selected or not: selecting it only makes it stronger', 'MESH_CAPSULE', 0),
             ('FILL', 'Fill', 'Fill holes: walls over the gaps between the curves of a group. Teal is the preview itself, selected or not: selecting it only makes it stronger', 'MOD_SKIN', 1),
             ('DENSITY', 'Density', 'Density: more or fewer loops where it is painted, on the locks of a group', 'MOD_DECIM', 2),
             ('EVEN', 'Even', 'Even loops: where it is painted, the loops are spaced evenly and run parallel to each other', 'ALIGN_JUSTIFY', 3),
             ('SHELL', 'Shell', 'Proxy shell: paint a stretch of a lock, convert it — the lock takes its loops from a simple tube pulled over it', 'MESH_CYLINDER', 4))   # (GROUP_TABS 10268 of 1.0.3)
CAP_TEXT = '\n'.join(('Close the holes at the ends of the closed locks (a ring of walls: Volume Lock, or two curves with a second surface) in a group and its sub-groups.',
                      'Seen on the walls now, built into the mesh on conversion.',
                      'The eye switches it off.'))                                                     # (7246)
FILL_TEXT = '\n'.join(('Fill Holes: walls over the gaps between the curves of a group that no wall covers.',
                       'Closed outlines of welded curves, and (option) between open edge curves. Not inside closed locks, not the lock ends.',
                       'Preview first, then Convert to Walls on its sheet.',
                       'The eye switches it off.'))                                                    # (9507)
DENSITY_TEXT = '\n'.join(('Density: more (or fewer) loops only where it is painted, on the locks of a group and its sub-groups.',
                          'Add it to a group, set the density, paint with the Density Brush.',
                          'The eye switches it off.'))                                                 # (7300)
NOT_PAINTED = 'Nothing painted yet — it does nothing. Paint with the Density Brush.'   # (7337)
TIP_VIZ = 'The painted mask is shown on the curves: dark — weak, yellow — full.'   # (7304)
EVEN_TEXT = '\n'.join(('Even loops: where it is painted with its brush, the loops of the locks (of a group and its sub-groups) are spaced evenly along every curve and run parallel to each other — for tidying a crooked stretch of the mesh.',
                       'Add it to a group, set the strength, paint with the Even Loops Brush.',
                       'Painted over a proxy shell it takes the shell\'s place there. The eye switches it off.'))   # (evenPanel 10721, evenProps 10748 of 1.0.3)
EVEN_NOT_PAINTED = 'Nothing painted yet — it does nothing. Paint with the Even Loops Brush.'   # (evenProps 10750)
EVEN_VIZ = 'The painted mask is shown on the curves: dark teal — weak, light green — full.'   # (evenPanel 10727)
EVEN_STR = 'How strongly the loops are evened out where the mask is painted (and by the painted strength)'   # (evenControls 10692)
SHELL_TEXT = '\n'.join(('Proxy shell: for a stretch of a lock whose loops come out crooked over dents, grooves or forks — a simple tube pulled over it like a stocking, the lock takes straight rings from it there.',
                        'Add it to a group, paint the stretch with the Shell Brush, then Convert to Shell.',
                        'The eye switches it off.'))                                                  # (shellPanel 10757 of 1.0.3)
SHELL_EQ = "How evenly the shell's rings are spread along it: 0% closer on its bends (by Deviation, as a lock's own loops), 100% strictly even. Guide loops and welded trunks made before stay. Takes effect once the shell is converted"   # (10796)
SHELL_FALL = 'How softly the shell lets go at the ends of the painted stretch: 0% a sharp border, 100% the shell fades in over half of the stretch from each end. Takes effect once the shell is converted'   # (10797)
SHELL_STATE = {'baked': 'Converted — the locks take their loops from the shell (shown as a cyan stocking).',
               'painted': 'Painting — convert it to make the shell (until then it does nothing).',
               'weak': 'Painted too weakly — the shell covers where the mask is 50% or more: paint over it again.',
               'none': 'Nothing painted yet — paint the stretch with the Shell Brush.'}             # (shellControls 10786)
SHELL_PICK = 'Several proxy shells here: select one in the Hair Shapes Outliner (O) — its settings open here and the brush paints it.'   # (shellPanel 10765: the list of shells is the Outliner's)


def _poll(context):
    return owner.visible(context) and session.find_root(context) is not None


def _last(P, sel, type_):
    """the last selected item of this type (the sheet shows the last selected item, renderProps 12548)"""
    for iid in reversed(sel.items):
        it = P.items.get(iid)
        if it is not None and it.type == type_:
            return it
    return None


def selected_topo(context, type_):
    root, P, sel = select.current(context)
    return root, P, (_last(P, sel, type_) if P is not None else None)


# ---------------- the settings for new items (S.capDefaults, S.skinDefaults, S.tipDefaults) ----------------

def _get_def_size(self):
    return float(self.get('cap_def_size', 0.0))                     # (the Size's own value: its default until it is first set; its display twin's get)


def _set_def_size(self, v):
    self['cap_def_size'] = f32(v)


class HairMeshTopoDefaults(PropertyGroup):
    """The Topology tab's settings for the items Add makes (the original keeps them for the session: S.capDefaults,
    7219; S.skinDefaults, 9508; S.tipDefaults, 7269), on the Scene; and the tab shown (S.modGroupTab)."""
    topo_tab: EnumProperty(name='Topology', items=TOPO_TABS, default='CAP')
    cap_def_mode: EnumProperty(name='Fill', description='How the cap fills the hole: quads, a point or the fewest triangles', items=CAP_MODES, default='QUAD')
    cap_def_start: BoolProperty(name='Start (Root)', description="Close the start of every lock (the curves' first anchors)", default=True)
    cap_def_end: BoolProperty(name='End (If Open)', description='Close the end too when it is open (a pointed tip needs no cap)', default=True)
    cap_def_size: FloatProperty(name='Size', description="How far the cap is pushed out of the lock's end and in towards its middle — new rings, the lock's own last row stays (0: a flat cap)", default=0.0, min=0.0, soft_max=10000.0, precision=2)   # (a field: the soft_max only bounds a drag — 100 stopped it short on a big head)
    cap_def_segs: IntProperty(name='Segments', description='Rings across the bevel', default=2, min=1, max=8)
    cap_def_round: FloatProperty(name='Roundness', description='0%: a straight chamfer, 100%: a round arc', default=1.0, min=0.0, max=1.0, subtype='FACTOR')
    skin_def_open: BoolProperty(name='Also Between Open Curves', description='Edge curves of the group (used by at most one wall) get a wall to their nearest neighbor — as when two curves are picked to create a wall', default=False)
    even_def_str: FloatProperty(name='Strength', description=EVEN_STR, default=1.0, min=0.0, max=1.0, subtype='FACTOR')   # (S.evenDefaults, evenControls 10690)
    tip_def_dens: FloatProperty(name='Density', description='Loop density where the mask is painted: ×2 twice as many loops, ×0.5 half as many (in between: by the painted strength)', default=1.5, min=0.25, max=4.0)


def cap_defaults(context):
    d = context.scene.hairmesh_topo
    return {'mode': d.cap_def_mode.lower(), 'start': bool(d.cap_def_start), 'end': bool(d.cap_def_end), 'size': f32(d.cap_def_size),
            'segs': int(d.cap_def_segs), 'round': f32(d.cap_def_round)}


def skin_defaults(context):
    return {'open': bool(context.scene.hairmesh_topo.skin_def_open)}


def tip_defaults(context):
    return {**TIP_DEFAULTS, 'dens': f32(context.scene.hairmesh_topo.tip_def_dens)}


def even_defaults(context):
    return {**EVEN_DEFAULTS, 'str': f32(context.scene.hairmesh_topo.even_def_str)}


# ---------------- the sheets' controls: views on the selected item ----------------

def _cap():
    return selected_topo(bpy.context, 'cap')


def _skin():
    return selected_topo(bpy.context, 'skin')


def _tip():
    return selected_topo(bpy.context, 'tip')


def _even():
    return selected_topo(bpy.context, 'even')


def shell_target(context):
    """(root, P, the Proxy shell the Shell page and its buttons work on): the last selected shell; none selected, the one
    shell of the targeted groups (of all, with no group targeted) when there is one (shellPanel 10763-10776)"""
    root, P, sel = select.current(context)
    if P is None:
        return root, P, None
    sl = [P.items[i] for i in sel.items if i in P.items and P.items[i].type == 'shell']
    if sl:
        return root, P, sl[-1]
    lst = shell_list(P, sel)
    return root, P, (lst[0] if len(lst) == 1 else None)


def shell_list(P, sel):
    """the shells of the targeted groups, else all (shellPanel 10763)"""
    gs = TP.capTargets(P, sel.items)
    ids = {g.id for g in gs}
    return [k for k in P.of_type('shell') if k.parent in ids] if gs else list(P.of_type('shell'))


def _shell():
    return shell_target(bpy.context)




def _setter(get_item, key, conv=lambda v: v, rebuild=True, touch: bool | str = False):
    def setter(self, v):
        root, P, k = get_item()
        if k is None:
            return
        v = conv(v)
        if field_same(k.p.get(key, {'cap': CAP_DEFAULTS, 'tip': TIP_DEFAULTS, 'even': EVEN_DEFAULTS, 'shell': SHELL_DEFAULTS}.get(k.type, {}).get(key)), v):
            return                                                  # (the same value: nothing)
        k.p = {**k.p, key: v}
        if touch == 'all':                                          # (a converted Proxy shell: its rings go to every lock inside it, of any group — S.surfDirty)
            if getattr(k, 'baked', False):
                live.touch(root, [c.id for c in P.curves()])
        elif touch:                                                 # (a Density, an Even loops: the locks of its group read it, lockTip, shellSetsBuild)
            g = P.items.get(k.parent)
            if g is not None and g.type == 'group':
                live.touch(root, [c.id for c in G.curvesIn(P, g)])
        deferred.changed(bpy.context, root, rebuild)
    return setter


def _getter(get_item, key, default, conv=lambda v: v):
    def getter(self):
        _r, _P, k = get_item()
        return conv(k.p.get(key, default)) if k is not None else conv(default)
    return getter


_MODE_IDX = {'quad': 0, 'point': 1, 'tris': 2}
_IDX_MODE = {0: 'quad', 1: 'point', 2: 'tris'}


class HairMeshTopoItem(PropertyGroup):
    """The sheet of a selected Cap, Fill holes or Density (capProps 7341, skinProps 13595, tipProps 10682): on the
    WindowManager, views on the model; the rebuild and the undo step when the slider stops or is let go."""
    cap_mode: EnumProperty(name='Fill', description='How the cap fills the hole: quads, a point or the fewest triangles', items=CAP_MODES,
                           get=_getter(_cap, 'mode', 'quad', lambda v: _MODE_IDX.get(v, 0)), set=_setter(_cap, 'mode', lambda v: _IDX_MODE[v]))
    cap_start: BoolProperty(name='Start (Root)', description="Close the start of every lock (the curves' first anchors)",
                            get=_getter(_cap, 'start', True, lambda v: v is not False), set=_setter(_cap, 'start', bool))
    cap_end: BoolProperty(name='End (If Open)', description='Close the end too when it is open (a pointed tip needs no cap)',
                          get=_getter(_cap, 'end', True, lambda v: v is not False), set=_setter(_cap, 'end', bool))
    cap_size: FloatProperty(name='Size', description="How far the cap is pushed out of the lock's end and in towards its middle (0: a flat cap)", min=0.0, soft_max=10000.0, precision=2,
                            get=_getter(_cap, 'size', 0, float), set=_setter(_cap, 'size', f32))
    cap_segs: IntProperty(name='Segments', description='Rings across the bevel', min=1, max=8,
                          get=_getter(_cap, 'segs', 2, int), set=_setter(_cap, 'segs', int))
    cap_round: FloatProperty(name='Roundness', description='0%: a straight chamfer, 100%: a round arc', min=0.0, max=1.0, subtype='FACTOR',
                             get=_getter(_cap, 'round', 1, float), set=_setter(_cap, 'round', f32))
    skin_open: BoolProperty(name='Also Between Open Curves', description='Edge curves of the group (used by at most one wall) get a wall to their nearest neighbor',
                            get=_getter(_skin, 'open', False, bool), set=_setter(_skin, 'open', bool))
    skin_bulge: FloatProperty(name='Bulge', description='Bulge of the walls Convert makes', min=-1.0, max=1.0, subtype='FACTOR',   # (a fraction: a slider, as the wall's Bulge)
                              get=_getter(_skin, 'bulge', 0, float), set=_setter(_skin, 'bulge', f32, rebuild=False))
    tip_dens: FloatProperty(name='Density', description='Loop density where the mask is painted: ×2 twice as many loops, ×0.5 half as many', min=0.25, max=4.0,
                            get=_getter(_tip, 'dens', 1.5, float), set=_setter(_tip, 'dens', f32, touch=True))
    even_str: FloatProperty(name='Strength', description=EVEN_STR, default=1.0, min=0.0, max=1.0, subtype='FACTOR',
                            get=_getter(_even, 'str', 1, float), set=_setter(_even, 'str', f32, touch=True))   # (evenControls 10690: S.surfDirty)
    shell_eq: FloatProperty(name='Equal Spacing', description=SHELL_EQ, default=SHELL_DEFAULTS['eq'], min=0.0, max=1.0, subtype='FACTOR',
                            get=_getter(_shell, 'eq', SHELL_DEFAULTS['eq'], float), set=_setter(_shell, 'eq', f32, touch='all'))   # (shellControls 10789: upd only when converted)
    shell_fall: FloatProperty(name='Edge Falloff', description=SHELL_FALL, default=SHELL_DEFAULTS['fall'], min=0.0, max=1.0, subtype='FACTOR',
                              get=_getter(_shell, 'fall', SHELL_DEFAULTS['fall'], float), set=_setter(_shell, 'fall', f32, touch='all'))


add_unit_twins(HairMeshTopoItem, 'cap_size')
add_unit_twins(HairMeshTopoDefaults, 'cap_def_size', accessors={'cap_def_size': (_get_def_size, _set_def_size)})
TOPO_ITEM_ATTRS = frozenset(HairMeshTopoItem.__annotations__)
TOPO_DEF_ATTRS = frozenset(HairMeshTopoDefaults.__annotations__)


# ---------------- operators ----------------

def _targets_poll(cls, context, kind=None):
    if not _poll(context):
        return False
    _r, P, sel = select.current(context)
    gs = TP.capTargets(P, sel.items) if P is not None else []
    if not gs:
        cls.poll_message_set(TP.NO_TARGET)
        return False
    if kind == 'skin' and all(any(getattr(P.items.get(i), 'type', None) == 'skin' for i in g.children) for g in gs):
        cls.poll_message_set(TP.FILL_EXISTS)
        return False
    return True


class HAIRMESH_OT_add_caps(bpy.types.Operator):
    """Add a Cap to the groups of the selection (a group, or anything in it) with the settings above: it closes the open ends of their closed locks (a group that has one gets these settings). Blue is the preview itself, selected or not: selecting it only makes it stronger"""
    bl_idname = 'hairmesh.add_caps'
    bl_label = 'Add Cap'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _targets_poll(cls, context)

    def execute(self, context):
        root, P, sel = select.current(context)
        made, msg = TP.addCaps(P, sel.items, cap_defaults(context))
        if made is None:
            self.report({'INFO'}, msg)
            return {'CANCELLED'}
        sel.items = [k.id for k in made]; sel.anchors = []
        return select.finish(context, root, P, sel, self.report, msg)


class HAIRMESH_OT_add_skin(bpy.types.Operator):
    """Add Fill holes to the groups of the selection (a group, or anything in it): the gaps between their curves that no wall covers show as walls to be; Convert on its sheet makes them walls. Teal is the preview itself, selected or not: selecting it only makes it stronger"""
    bl_idname = 'hairmesh.add_skin'
    bl_label = 'Add Fill Holes'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _targets_poll(cls, context, 'skin')

    def execute(self, context):
        root, P, sel = select.current(context)
        made, msg = TP.addSkin(P, sel.items, skin_defaults(context))
        if made is None:
            self.report({'INFO'}, msg)
            return {'CANCELLED'}
        sel.items = [k.id for k in made]; sel.anchors = []
        return select.finish(context, root, P, sel, self.report, msg)


class HAIRMESH_OT_add_tips(bpy.types.Operator):
    """Add a Density to the groups of the selection (a group, or anything in it) with the density above (a group that has one gets it, its mask stays): more or fewer loops where its mask is painted"""
    bl_idname = 'hairmesh.add_tips'
    bl_label = 'Add Density'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _targets_poll(cls, context)

    def execute(self, context):
        root, P, sel = select.current(context)
        gs = TP.capTargets(P, sel.items)
        made, msg = TP.addTips(P, sel.items, tip_defaults(context))
        if made is None:
            self.report({'INFO'}, msg)
            return {'CANCELLED'}
        touch = [c.id for g in gs for c in G.curvesIn(P, g)]        # (S.surfDirty: the locks of the groups read it, lockTip)
        sel.items = [k.id for k in made]; sel.anchors = []
        res = select.finish(context, root, P, sel, self.report, msg, touch=touch)
        start_tip_brush(context)                                    # (7324: S.tipBrush.on = true — 4.8)
        return res


def start_tip_brush(context, kind='TIP'):
    """the Density brush on (tipBrushFor 7316), the Even loops brush (evenBrushFor 10731); outside a 3D View (or with it
    on already) nothing — its button stays"""
    from . import brush as BRU
    if BRU.running(kind) is not None or context.area is None or context.area.type != 'VIEW_3D' or bpy.app.background:
        return
    try:
        bpy.ops.hairmesh.brush('INVOKE_DEFAULT', kind=kind)
    except RuntimeError:
        pass


def _tip_targets(context):
    return _mask_targets(context, 'tip')


class HAIRMESH_OT_add_evens(bpy.types.Operator):
    """Tidy a crooked stretch of the mesh: add Even loops to the groups of the selection (a group, or anything in it) with the strength above (a group that has one gets it, its mask stays); where its mask is painted the loops are spaced evenly and run parallel"""
    bl_idname = 'hairmesh.add_evens'
    bl_label = 'Add Even Loops'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _targets_poll(cls, context)

    def execute(self, context):
        root, P, sel = select.current(context)
        gs = TP.capTargets(P, sel.items)
        made, msg = TP.addEvens(P, sel.items, even_defaults(context))   # (addEvens 10732 of 1.0.3)
        if made is None:
            self.report({'INFO'}, msg)
            return {'CANCELLED'}
        touch = [c.id for g in gs for c in G.curvesIn(P, g)]        # (S.surfDirty)
        sel.items = [k.id for k in made]; sel.anchors = []
        res = select.finish(context, root, P, sel, self.report, msg, touch=touch)
        start_tip_brush(context, 'EVEN')                            # (evenBrushFor 10731)
        return res


def _mask_targets(context, type_):
    """the Density / Even loops items the brush and Clear work on (tipPanel 7304, tipProps 7337, evenPanel 10727): the
    selected ones, else all"""
    _r, P, sel = select.current(context)
    if P is None:
        return []
    ks = [P.items[i] for i in sel.items if i in P.items and P.items[i].type == type_]
    return ks or [it for it in P.items.values() if it.type == type_]


class _ClearMask(bpy.types.Operator if TYPE_CHECKING else object):
    """Clear Mask of a Density / an Even loops (clearTipMask 10660 of 1.0.3): the class of each sets type_. A plain base
    for both, never one registered operator subclassing the other: with Clear Even Mask a subclass of Clear Tip Mask, the
    Density's poll failed with a Density painted (tests/test_blender_c47.test_clear_mask_and_the_rows)"""
    type_ = 'tip'

    @classmethod
    def poll(cls, context):
        if not _poll(context):
            return False
        if not [k for k in _mask_targets(context, cls.type_) if k.mask]:
            cls.poll_message_set('No mask to clear')                # (7310)
            return False
        return True

    def execute(self, context):
        root, P, sel = select.current(context)
        ks = [k for k in _mask_targets(context, self.type_) if k.mask]   # (clearTipMask 10660: the Density's and the Even loops')
        touch = []
        for k in ks:
            k.mask = None
            g = P.items.get(k.parent)
            if g is not None:
                touch += [c.id for c in G.curvesIn(P, g)]
        return select.finish(context, root, P, sel, self.report, f'{len(ks)} masks cleared' if len(ks) > 1 else 'Mask cleared', touch=touch)


class HAIRMESH_OT_clear_tip_mask(_ClearMask, bpy.types.Operator):
    """Remove the painted mask: the Density does nothing until painted again"""
    bl_idname = 'hairmesh.clear_tip_mask'
    bl_label = 'Clear Mask'
    bl_options = {'REGISTER', 'UNDO'}
    type_ = 'tip'


class HAIRMESH_OT_add_shells(bpy.types.Operator):
    """Give straight, even rings to a stretch of a lock whose loops come out crooked over dents, grooves or forks: add a proxy shell to the groups of the selection (a group, or anything in it), paint the stretch, then Convert to Shell (a group can hold several, one per stretch)"""
    bl_idname = 'hairmesh.add_shells'
    bl_label = 'Add Proxy Shell'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _targets_poll(cls, context)

    def execute(self, context):
        root, P, sel = select.current(context)
        made, msg = TP.addShells(P, sel.items)                      # (addShells 10870 of 1.0.3: nothing painted, it shapes nothing yet)
        if made is None:
            self.report({'INFO'}, msg)
            return {'CANCELLED'}
        sel.items = [k.id for k in made]; sel.anchors = []
        res = select.finish(context, root, P, sel, self.report, msg)
        start_tip_brush(context, 'SHELL')
        return res


def _shell_poll(cls, context, want):
    """the Shell page's buttons: a shell shown (shell_target), converted or not as the button wants, and why not"""
    if not _poll(context):
        return False
    _r, P, k = shell_target(context)
    if k is None:
        cls.poll_message_set('Select a proxy shell (Hair Shapes Outliner, O)' if P is not None and P.of_type('shell') else 'Add a proxy shell first')
        return False
    baked = bool(getattr(k, 'baked', False))
    if want == 'baked' and not baked:
        cls.poll_message_set('Not converted yet: paint the stretch, then Convert to Shell')
        return False
    if want in ('painting', 'painted', 'mask') and baked:
        cls.poll_message_set('Converted: Back to Painting first')
        return False
    if want == 'painted' and EF.shellPaintState(k) != 'painted':
        cls.poll_message_set('Paint the stretch first: the shell covers where the mask is 50% or more')   # (10822: disabled until painted)
        return False
    if want == 'mask' and not k.mask:
        cls.poll_message_set('No mask to clear')
        return False
    return True


class HAIRMESH_OT_convert_shell(bpy.types.Operator):
    """Make the shell over the painted stretch (mask 50% or more): the locks take their loops from it"""
    bl_idname = 'hairmesh.convert_shell'
    bl_label = 'Convert to Shell'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _shell_poll(cls, context, 'painted')

    def execute(self, context):
        from . import brush as BRU
        root, P, k = shell_target(context)
        assert P is not None and k is not None                      # (the poll: a shell shown)
        _r, _P, sel = select.current(context)
        k.baked = True                                              # (10823: the brush off, S.surfDirty)
        if BRU.running('SHELL') is not None:
            BRU.stop(context)
        return select.finish(context, root, P, sel, self.report, 'Converted — the locks take their loops from the shell', touch=[c.id for c in P.curves()])


class HAIRMESH_OT_shell_back(bpy.types.Operator):
    """Turn the shell back into its painted mask to change the stretch (the shell does nothing until converted again)"""
    bl_idname = 'hairmesh.shell_back'
    bl_label = 'Back to Painting'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _shell_poll(cls, context, 'baked')

    def execute(self, context):
        root, P, k = shell_target(context)
        assert P is not None and k is not None                      # (the poll: a shell shown)
        _r, _P, sel = select.current(context)
        k.baked = False                                             # (10813)
        res = select.finish(context, root, P, sel, self.report, 'Back to painting — change the stretch, then Convert to Shell', touch=[c.id for c in P.curves()])
        start_tip_brush(context, 'SHELL')
        return res


class HAIRMESH_OT_clear_shell_mask(bpy.types.Operator):
    """Remove the painted stretch: nothing painted, nothing to convert"""
    bl_idname = 'hairmesh.clear_shell_mask'
    bl_label = 'Clear Mask'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _shell_poll(cls, context, 'mask')

    def execute(self, context):
        root, P, k = shell_target(context)
        assert P is not None and k is not None                      # (the poll: a shell shown)
        _r, _P, sel = select.current(context)
        k.mask = None                                               # (10825: no S.surfDirty — a shell being painted shapes nothing)
        return select.finish(context, root, P, sel, self.report, 'Mask cleared')


def shell_controls(context, P, k):
    """shellControls (10784 of 1.0.3) without the sculpting: the state, Equal Spacing and Edge Falloff, then Back to
    Painting (converted) or the Shell Brush, Convert to Shell and Clear Mask; with the brush on, its Strength, Radius,
    Hardness (ours, as the Density's) and Paint Through"""
    from . import brush as BRU
    from .tool import GAP, buttons, field, text
    state = EF.shellPaintState(k)
    baked = state == 'baked'
    rows = [[text(SHELL_STATE[state], 'BLANK1' if baked else 'ERROR')]]
    if EF.esState(P, k) == 'hidden':
        rows.append([text(ES_WHY['hidden'], 'ERROR')])
    rows += [[field('Equal Spacing', ('prop', 'shell_eq', '', {'active': baked}))], [field('Edge Falloff', ('prop', 'shell_fall', '', {'active': baked}))], [GAP]]   # (dimmed until converted: upd 10788 acts only then)
    if baked:
        rows.append([buttons(context, ('op', 'hairmesh.shell_back', 'Back to Painting', 'LOOP_BACK', {}))])
        return rows
    on = BRU.running('SHELL') is not None
    rows.append([buttons(context, [('op', 'hairmesh.brush', 'Shell Brush', 'BRUSH_DATA', {'kind': 'SHELL'}, {'depress': on}),
                                   ('op', 'hairmesh.clear_shell_mask', 'Clear Mask', 'X', {})])])
    rows += [[GAP], [buttons(context, ('op', 'hairmesh.convert_shell', 'Convert to Shell', 'MESH_CYLINDER', {}))]]
    if on:
        rows += [[GAP], [field('Strength', ('prop', 'brush_shell_strength', ''))], [field('Radius', ('prop', 'brush_radius', ''))],
                 [field('Hardness', ('prop', 'brush_hardness', ''))], [('prop', 'brush_shell_through', 'Paint Through (Hidden Walls Too)')]]
    return rows


class HAIRMESH_OT_clear_even_mask(_ClearMask, bpy.types.Operator):
    """Remove the painted mask: the Even loops does nothing until painted again"""
    bl_idname = 'hairmesh.clear_even_mask'
    bl_label = 'Clear Mask'
    bl_options = {'REGISTER', 'UNDO'}
    type_ = 'even'


def even_brush_rows(context, ks):
    """evenBrushControls (10701 of 1.0.3): the Even loops brush on / off and Clear mask(s); with it on, its Strength,
    Radius, Hardness (as the Density's)"""
    from . import brush as BRU
    from .tool import GAP, buttons, field
    on = BRU.running('EVEN') is not None
    rows = [[buttons(context, [('op', 'hairmesh.brush', 'Even Loops Brush', 'BRUSH_DATA', {'kind': 'EVEN'}, {'depress': on}),
                               ('op', 'hairmesh.clear_even_mask', 'Clear Mask' if len(ks) == 1 else 'Clear All Masks', 'X', {})])]]
    if on:
        rows += [[GAP], [field('Strength', ('prop', 'brush_even_strength', ''))], [field('Radius', ('prop', 'brush_radius', ''))], [field('Hardness', ('prop', 'brush_hardness', ''))],
                 [('prop', 'brush_even_through', 'Paint Through (Hidden Locks Too)')]]   # (ours, lot 1.3d)
    return rows


def tip_brush_rows(context, ks):
    """tipBrushControls (10630): the Density brush on / off and Clear mask(s); with it on, its Strength, Radius,
    Hardness (ours: the original's hardness is the anchor brush's slider)"""
    from . import brush as BRU
    from .tool import GAP, buttons, field
    on = BRU.running('TIP') is not None
    rows = [[buttons(context, [('op', 'hairmesh.brush', 'Density Brush', 'BRUSH_DATA', {'kind': 'TIP'}, {'depress': on}),   # (a brush and its Clear: a family, joined)
                               ('op', 'hairmesh.clear_tip_mask', 'Clear Mask' if len(ks) == 1 else 'Clear All Masks', 'X', {})])]]
    if on:
        rows += [[GAP], [field('Strength', ('prop', 'brush_tip_strength', ''))], [field('Radius', ('prop', 'brush_radius', ''))], [field('Hardness', ('prop', 'brush_hardness', ''))],
                 [('prop', 'brush_tip_through', 'Paint Through (Hidden Locks Too)')]]   # (ours, lot 1.3d)
    return rows


class HAIRMESH_OT_convert_skin(bpy.types.Operator):
    """Turn the previewed walls of this Fill holes into walls: a gap between two open curves, a wall between them; a hole, two junction curves along its outline and a wall between them"""
    bl_idname = 'hairmesh.convert_skin'
    bl_label = 'Convert to Walls'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not _poll(context):
            return False
        root, P, k = selected_topo(context, 'skin')
        if k is None:
            cls.poll_message_set('Select a Fill holes (in the Outliner, O, or a click on its walls to be in the viewport)')
            return False
        n = live.topo_found(root, k)
        if n is not None and not n:
            cls.poll_message_set(TP.NOTHING_TO_FILL)
            return False
        return True                                                 # (no preview yet: it acts — and says so when there is nothing)

    def execute(self, context):
        root, P, k = selected_topo(context, 'skin')
        CM.rebuild_dirty(P)
        before = set(P.items)
        made, msg = TP.convertSkin(P, k, live.row_tables(root, P).T)   # (the live tables: the same as a full build)
        if made is None:
            self.report({'INFO'}, msg or TP.NOTHING_TO_FILL)
            return {'CANCELLED'}
        new_curves = [i for i in P.items if i not in before and P.items[i].type == 'curve']
        touch = list(dict.fromkeys([*new_curves, *(c for s in made for c in (s.a, s.b))]))
        _r, _P, sel = select.current(context)
        sel.items = [s.id for s in made]; sel.anchors = []
        return select.finish(context, root, P, sel, self.report, msg, touch=touch)


class HAIRMESH_OT_set_topo_tab(bpy.types.Operator):
    """Show this part of the Topology tab"""
    bl_idname = 'hairmesh.set_topo_tab'
    bl_label = 'Topology Tab'
    bl_options = {'INTERNAL'}

    tab: EnumProperty(items=[(k, lab, tip, icon, n) for k, lab, tip, icon, n in TOPO_TABS], options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return next((t[2] for t in TOPO_TABS if t[0] == properties.tab), cls.__doc__)

    @classmethod
    def poll(cls, context):
        return owner.visible(context)

    def execute(self, context):
        context.scene.hairmesh_topo.topo_tab = self.tab
        select.redraw(context)
        return {'FINISHED'}


# ---------------- the D and the N: rows ----------------

def _add_label(what, gs, room=None):
    """the Add button's text (capPanel 10594): the target groups — the group's name only while it fits the row whole"""
    from . import fit
    from .tool import ROOM
    label = f'Add {what} to {len(gs)} Groups' if len(gs) > 1 else f'Add {what} to {gs[0].name}' if gs else f'Add {what}'
    return label if fit.button_need(label, True) <= (room or ROOM) else f'Add {what}'


def modifier_tool_rows(context, room, sheet=False, label=True):
    """The Topology page of the Modifiers tab (modifierPanel 10259: Cap, Fill, Density), each part with its settings for
    new items and its Add button — in a closed block while the selected item's sheet follows (the D within 18 rows); its
    text (CAP_TEXT, FILL_TEXT, DENSITY_TEXT) is the "?" of the D's tab column (item 9 of the lot after 4.8:
    tool.how_to). `label`: the tab's title row (4.6 draws the tabs above instead)."""
    from .props import measure
    from .tool import GAP, align_fields, block, buttons, field, text, why_or_slot
    d = context.scene.hairmesh_topo
    _r, P, sel = select.current(context)
    gs = TP.capTargets(P, sel.items) if P is not None else []
    from .ops_profile import pages_rows
    # (the parts: a family, joined, in the same three columns as Profile / Extra / Topology above them, a gap from that
    # row and a gap before their own settings: two rows of pages, not one block of six buttons with a field stuck under it)
    rows = [[('label', 'Topology', 'MESH_GRID')]] if label else []
    rows += [[GAP], *pages_rows(context, [('op', 'hairmesh.set_topo_tab', lab, icon, {'tab': k}, {'depress': d.topo_tab == k}) for k, lab, _t, icon, _n in TOPO_TABS]), [GAP]]
    if d.topo_tab == 'CAP':
        what = 'Cap'
        bevel = {'active': d.cap_def_size > 0}
        new = [[field('Fill', ('prop', 'cap_def_mode', ''))], [('prop', 'cap_def_start', 'Start (Root)'), ('prop', 'cap_def_end', 'End (If Open)')],
               [field('Size', ('prop', measure(P, 'cap_def_size'), ''), (1.0, [why_or_slot(FLAT_CAP if d.cap_def_size <= 0 else None)]))],
               [field('Segments', ('prop', 'cap_def_segs', '', bevel))], [field('Roundness', ('prop', 'cap_def_round', '', bevel))],
               [GAP], [buttons(context, ('op', 'hairmesh.add_caps', _add_label('Cap', gs), 'ADD', {}))]]
    elif d.topo_tab == 'FILL':
        what = 'Fill Holes'
        new = [[('prop', 'skin_def_open', 'Also Between Open Curves')], [GAP], [buttons(context, ('op', 'hairmesh.add_skin', _add_label('Fill Holes', gs), 'ADD', {}))]]
    elif d.topo_tab == 'SHELL':
        what = 'Proxy Shell'
        new = [[buttons(context, ('op', 'hairmesh.add_shells', _add_label('Proxy Shell', gs), 'ADD', {}))]]
        if P is not None and P.of_type('shell') and not sheet:      # (shellPanel 10761-10776: the shell shown and its controls)
            nsel = sum(1 for i in sel.items if getattr(P.items.get(i), 'type', None) == 'shell')
            _r, _P, k = shell_target(context)
            if nsel > 1:
                new += [[GAP], [text(f'{nsel} proxy shells selected — select one for its settings.', 'INFO')]]
            elif k is not None:
                new += [[GAP], [('label', k.name, 'MESH_CYLINDER')], *shell_controls(context, P, k)]
            elif shell_list(P, sel):
                new += [[GAP], [text(SHELL_PICK, 'INFO')]]
    elif d.topo_tab == 'EVEN':
        what = 'Even Loops'
        new = [[field('Strength', ('prop', 'even_def_str', ''))], [GAP], [buttons(context, ('op', 'hairmesh.add_evens', _add_label('Even Loops', gs), 'ADD', {}))]]
        if P is not None and P.of_type('even') and not sheet:       # (evenPanel 10726-10728: the mask's colours, the brush)
            new += [[GAP], [text(EVEN_VIZ, 'BLANK1')], *even_brush_rows(context, _mask_targets(context, 'even'))]
    else:
        what = 'Density'
        new = [[field('Density', ('prop', 'tip_def_dens', ''))], [GAP], [buttons(context, ('op', 'hairmesh.add_tips', _add_label('Density', gs), 'ADD', {}))]]
        if P is not None and P.of_type('tip') and not sheet:        # (tipPanel 7302-7305: the mask's colours, the brush)
            new += [[GAP], [text(TIP_VIZ, 'BLANK1')], *tip_brush_rows(context, _tip_targets(context))]
    if sheet:
        rows.append(block(f'topo_new_{d.topo_tab.lower()}', f'New {what}', 'ADD', new, False))
    else:
        rows += new
    return align_fields(rows)


FLAT_CAP = 'Size 0: a flat cap. Segments and Roundness shape the bevel only.'


def cap_rows(context, P, k, room):
    """the sheet of a Cap (capProps 7341): what it closes, its controls (dimmed when it closes nothing, or without a
    bevel for Segments / Roundness), the rule"""
    from .props import measure
    from .tool import buttons, align_fields, field, group_label, text, why_or_slot
    from ..core import effects as EF
    root = session.find_root(context)
    state = EF.capState(k, live.topo_found(root, k) if root is not None else None)
    acts = state == 'ok'; ends = state in ('ok', 'no_ends')
    bevel = acts and EF.capBevelActs(k.p)
    rows = [[('label', k.name, 'MESH_CAPSULE')], [buttons(context, group_label(P, k), ('op', 'hairmesh.delete_selected', 'Delete Cap', 'X', {'keep_shape': False}))]]
    why = {'hidden': 'Hidden (its eye in the Outliner, O): it closes nothing until shown.',
           'no_ends': 'Start and End both off: it closes nothing — tick one.',
           'no_lock': 'It closes nothing now: no closed lock in its group (a ring of walls — Volume Lock, or two curves with a second surface).'}.get(state)
    if why:
        rows.append([text(why, 'ERROR')])
    on = {'active': acts}
    rows += [[field('Fill', ('prop', 'cap_mode', '', on))], [('prop', 'cap_start', 'Start (Root)', {'active': ends}), ('prop', 'cap_end', 'End (If Open)', {'active': ends})],
             [field('Size', ('prop', measure(P, 'cap_size'), '', on), (1.0, [why_or_slot(FLAT_CAP if acts and not bevel else None)]))],
             [field('Segments', ('prop', 'cap_segs', '', {'active': bevel}))], [field('Roundness', ('prop', 'cap_round', '', {'active': bevel}))]]
    return align_fields(rows)


def skin_rows(context, P, k, room):
    """the sheet of a Fill holes (skinProps 13595): Also Between Open Curves, Bulge, what it found, Convert"""
    from .tool import GAP, align_fields, buttons, field, group_label, text
    root = session.find_root(context)
    holes, pairs = live.topo_counts(root, k) if root is not None else (None, None)
    found = 'not computed yet' if holes is None else f'{holes} hole(s), {pairs} gap(s) between open curves'
    return align_fields([[('label', k.name, 'MOD_SKIN')], [buttons(context, group_label(P, k), ('op', 'hairmesh.delete_selected', 'Delete Fill Holes', 'X', {'keep_shape': False}))],
                         [('prop', 'skin_open', 'Also Between Open Curves')], [field('Bulge', ('prop', 'skin_bulge', ''))],
                         [text(f'Found: {found}.', 'BLANK1')],
                         [GAP], [buttons(context, ('op', 'hairmesh.convert_skin', 'Convert to Walls', 'OUTLINER_OB_SURFACE', {}))]])


def tip_rows(context, P, k, room):
    """the sheet of a Density (tipProps 10682): what it shapes, the density (dimmed while nothing is painted)"""
    from .tool import GAP, align_fields, buttons, field, group_label, text
    from ..core import effects as EF
    painted = EF.tipActs(k)
    rows = [[('label', k.name, 'MOD_DECIM')], [buttons(context, group_label(P, k), ('op', 'hairmesh.delete_selected', 'Delete Density', 'X', {'keep_shape': False}))],
            [field('Density', ('prop', 'tip_dens', '', {'active': painted}))]]
    if not painted:
        rows.append([text(NOT_PAINTED if k.visible else 'Hidden (its eye in the Outliner, O): it shapes no loop until shown.', 'ERROR')])
    rows += [[GAP], *tip_brush_rows(context, [k])]                  # (tipProps 7338)
    return align_fields(rows)


def even_rows(context, P, k, room):
    """the sheet of an Even loops (evenProps 10746 of 1.0.3): its group and Delete, why it works on nothing (no group),
    the Strength (dimmed while nothing is painted, as the Density's), Nothing painted, its brush and Clear"""
    from .tool import GAP, align_fields, buttons, field, group_label, text
    from ..core import effects as EF
    g = P.items.get(k.parent)
    rows = [[('label', k.name, 'ALIGN_JUSTIFY')], [buttons(context, group_label(P, k), ('op', 'hairmesh.delete_selected', 'Delete Even Loops', 'X', {'keep_shape': False}))]]
    if g is None or g.type != 'group':
        rows.append([text(ES_WHY['no_group'] + ' Move it into a group in the Outliner (O): it works on that group and its sub-groups.', 'ERROR')])   # (10748)
    painted = EF.tipActs(k)
    rows.append([field('Strength', ('prop', 'even_str', '', {'active': painted}))])
    if not painted:
        rows.append([text(EVEN_NOT_PAINTED if k.visible else ES_WHY['hidden'], 'ERROR')])
    rows += [[GAP], *even_brush_rows(context, [k])]                # (evenProps 10751)
    return align_fields(rows)


ES_NAMES = {'shell': 'Proxy Shell', 'even': 'Even Loops'}
ES_WHY = {'no_group': 'Not in a group — it works on nothing.',
          'hidden': 'Hidden (its eye in the Outliner, O): it shapes no loop until shown.'}


def shell_rows(context, P, k, room):
    """the sheet of a Proxy shell (shellProps 10779 of 1.0.3): its name, group and Delete, why it works on nothing (no
    group), its controls (shell_controls)"""
    from .tool import align_fields, buttons, group_label, text
    g = P.items.get(k.parent)
    rows = [[('label', k.name, 'MESH_CYLINDER')], [buttons(context, group_label(P, k), ('op', 'hairmesh.delete_selected', 'Delete Proxy Shell', 'X', {'keep_shape': False}))]]
    if g is None or g.type != 'group':
        rows.append([text(ES_WHY['no_group'] + ' Move it into a group in the Outliner (O): it works on that group and its sub-groups.', 'ERROR')])
    return align_fields(rows + shell_controls(context, P, k))


def topo_pie_items(context, P, k):
    """the Shift+RMB pie with a Cap, a Fill holes or a Density the last selected item: Delete, its sliders in the N box,
    the Fill's Convert, the Density's brush and Clear Mask, the Hair Shapes Menu; an Even loops / Proxy shell: Delete alone
    (no controls in this version)"""
    from .tool import MENU_OP, gizmo_slot, pie_box
    E = ('empty',)
    from ..core import effects as EF
    east = west = E
    if k.type == 'even':
        box = pie_box(('prop', 'even_str', 'Strength', {'active': EF.tipActs(k)}))
        east = ('op', 'hairmesh.brush', 'Even Loops Brush', 'BRUSH_DATA', {'kind': 'EVEN'})
        west = ('op', 'hairmesh.clear_even_mask', 'Clear Mask', 'X', {}) if EF.tipActs(k) else E
        return [E, east, ('op', 'hairmesh.delete_selected', 'Delete Even Loops', 'X', {'keep_shape': False}), box, E, MENU_OP, west, gizmo_slot(context, P)]
    if k.type == 'shell':
        baked = bool(getattr(k, 'baked', False))
        box = pie_box(('prop', 'shell_eq', 'Equal Spacing', {'active': baked}), ('prop', 'shell_fall', 'Edge Falloff', {'active': baked}))
        east = ('op', 'hairmesh.shell_back', 'Back to Painting', 'LOOP_BACK', {}) if baked else ('op', 'hairmesh.brush', 'Shell Brush', 'BRUSH_DATA', {'kind': 'SHELL'})
        nw = ('op', 'hairmesh.convert_shell', 'Convert to Shell', 'MESH_CYLINDER', {}) if EF.shellPaintState(k) == 'painted' else E
        west = ('op', 'hairmesh.clear_shell_mask', 'Clear Mask', 'X', {}) if not baked and k.mask else E
        return [E, east, ('op', 'hairmesh.delete_selected', 'Delete Proxy Shell', 'X', {'keep_shape': False}), box, nw, MENU_OP, west, gizmo_slot(context, P)]
    if k.type == 'cap':
        root = session.find_root(context)
        acts = EF.capState(k, live.topo_found(root, k) if root is not None else None) == 'ok'
        bevel = acts and EF.capBevelActs(k.p)
        box = pie_box(('prop', measure(P, 'cap_size'), 'Size', {'active': acts}), ('prop', 'cap_segs', 'Segments', {'active': bevel}), ('prop', 'cap_round', 'Roundness', {'active': bevel}))
        what = 'Delete Cap'
    elif k.type == 'skin':
        box = pie_box(('prop', 'skin_bulge', 'Bulge'))
        east = ('op', 'hairmesh.convert_skin', 'Convert to Walls', 'OUTLINER_OB_SURFACE', {})
        what = 'Delete Fill Holes'
    else:
        box = pie_box(('prop', 'tip_dens', 'Density', {'active': EF.tipActs(k)}))
        east = ('op', 'hairmesh.brush', 'Density Brush', 'BRUSH_DATA', {'kind': 'TIP'})
        west = ('op', 'hairmesh.clear_tip_mask', 'Clear Mask', 'X', {}) if EF.tipActs(k) else E
        what = 'Delete Density'
    return [E, east, ('op', 'hairmesh.delete_selected', what, 'X', {'keep_shape': False}), box, E, MENU_OP, west, gizmo_slot(context, P)]


def topo_sheet(context, P, it, room):
    """the sheet of a Cap / Fill holes / Density / Even loops / Proxy shell, or None for another item"""
    return {'cap': cap_rows, 'skin': skin_rows, 'tip': tip_rows, 'shell': shell_rows, 'even': even_rows}.get(getattr(it, 'type', None), lambda *_a: None)(context, P, it, room)


CLASSES = (HairMeshTopoDefaults, HairMeshTopoItem, HAIRMESH_OT_add_caps, HAIRMESH_OT_add_skin, HAIRMESH_OT_add_tips, HAIRMESH_OT_clear_tip_mask, HAIRMESH_OT_convert_skin,
           HAIRMESH_OT_set_topo_tab, HAIRMESH_OT_add_evens, HAIRMESH_OT_clear_even_mask, HAIRMESH_OT_add_shells, HAIRMESH_OT_convert_shell,
           HAIRMESH_OT_shell_back, HAIRMESH_OT_clear_shell_mask)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.hairmesh_topo = PointerProperty(type=HairMeshTopoDefaults)
    bpy.types.WindowManager.hairmesh_topo = PointerProperty(type=HairMeshTopoItem)


def unregister():
    del bpy.types.WindowManager.hairmesh_topo
    del bpy.types.Scene.hairmesh_topo
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
