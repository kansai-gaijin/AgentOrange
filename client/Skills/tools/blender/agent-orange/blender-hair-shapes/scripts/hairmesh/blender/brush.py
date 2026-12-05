# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""Lot 4.7b (D4.4, approved): the brush — a session over the 3D View that paints instead of selecting, shared by the
weight brush of the Extras (4.7b: Mask, Thickness, Twist, paintMask 9937), the Density brush (4.8: paintTipMask 9817)
and the anchor brush (4.9). The rules are core/brush.py (brushWeight, the dab amount, the radius keys and drag, the
press's operation) and the painting functions of the core; here: the circle (gpu), the keys, one undo step per stroke.

  LMB drags a stroke (the press's op: Shift smooths; Mask / Density: Ctrl erases; Thickness / Twist: Ctrl inverts,
      Ctrl+Alt erases; Alt alone is Blender's, as the original's navigation): a dab on the press (amount 0.2), one per
      move (more for a longer move); the live object follows when the cursor pauses, the project text and the undo
      step when the stroke ends (the original's commit on pointerup). The Density's loops are rebuilt there too, before
      that undo step, so it carries them and a Ctrl+Z takes both back (lot 4.8c, the owner's request)
  [ / ]  the radius x0.85 / x1.15 (8018-8019)
  F / Shift+F  the radius / the hardness by dragging (Blender's paint modes: the circle stays, LMB or Enter keeps it,
      RMB or Esc puts it back)
  Ctrl + RMB drag  right = bigger, up = harder (5774, 5932-5933)
  Esc  ends the brush (as its toggle button); Shift+RMB is the pie; navigation and every other key pass through

The keys exist only while the session runs (D4.4: outside it `[` `]` are Blender's / MACHIN3tools', F the
contextual frame). The session ends by itself when its sub-tool or tab is left, or what it paints is gone.

The weight brush's colors (rebuildTube 6689-6703) are on the live mesh itself, only while it runs (lot 4.8b, item 5:
live.PAINT_ATTR); Solid shows a color attribute only with the view's Color on Attribute, so the session sets that on its
own view and gives it back on every way out (hide_colors). An object without a color attribute keeps its look there
(Blender 5.1 falls back to the Material color). Material Preview and Rendered show no color: the mesh has no material, and
one made during a session would be a datablock outside the undo steps."""
import gc
import math
import time
import traceback
from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from bpy.types import PropertyGroup

from ..core import anchorbrush as AB, brush as BR, curves as CM, edit, effects as E, groups as G, lockdraw as LD, rib as RB, tube as TB
from . import errorlog, live, modal_keys, owner, pick, pointer, prefs, select, session, slow
from .coords import f32

STATE: dict[str, Any] = {'op': None, 'shade': None}                 # the running session (the draw handlers read it); 4.8b: the view's Color it replaced (its space's pointer, the old value)
FORESEE = 0.008                                                     # seconds of a mouse move spent on what the next dab will ask: _foresee
FORESEE_AROUND = 1.15                                               # (a little past the circle: the press lands near where the cursor was)
TIMES = {'dab': [], 'stroke': []}                                   # the last dabs' / strokes' cost, seconds (tools/sim_c47_shots.py, sim_c49_brush_perf.py read it)
WEIGHT_KINDS = (('MASK', 'mask'), ('THICK', 'thick'), ('TWIST', 'twist'))
WEIGHT_OF = dict(WEIGHT_KINDS)
KIND_OF = {v: k for k, v in WEIGHT_KINDS}
NAMES = {'MASK': 'Mask', 'THICK': 'Thickness', 'TWIST': 'Twist'}
HINTS = {
    'MASK': 'LMB paints the mask (black), Ctrl erases, Shift smooths',
    'THICK': 'LMB paints the intensity (orange fatter, blue thinner), Ctrl inverted, Ctrl+Alt erases, Shift smooths',
    'TWIST': 'LMB paints the twist (green clockwise, pink counterclockwise), Ctrl the other way, Ctrl+Alt erases, Shift smooths',
    'TIP': 'LMB paints where the density works, Ctrl erases, Shift smooths',
    'EVEN': 'LMB paints where the loops are evened out, Ctrl erases, Shift smooths',
    'SHELL': 'LMB paints the walls of the stretch the shell covers, Ctrl erases, Shift + drag paints inside a lasso, Shift + Ctrl + drag erases inside it',
    'ANCHOR': 'LMB drags the anchors under the circle, Shift smooths, Ctrl inflates the lock, Ctrl+Alt shrinks it; with curves or a NURBS disc selected, only their anchors'}
UNDO = {'ANCHOR': 'Hair Shapes Brush'}
MASK_KINDS = ('TIP', 'EVEN', 'SHELL')                               # the brushes of a lock mask (paintLockMask 9905, paintShellMask 9852 of 1.0.3): Density, Even loops, Proxy shell
MASK_TAB = {'TIP': 'DENSITY', 'EVEN': 'EVEN', 'SHELL': 'SHELL'}     # (their page of Modifiers > Topology)
KEYS_HINT = '[ ] or F radius · Shift+F hardness · Ctrl + right drag both · Esc ends'
PAINT_KEYS = {'MASK': ((('LMB',), 'Paint the Mask'), (('Ctrl',), 'Erase'), (('Shift',), 'Smooth')),
              'THICK': ((('LMB',), 'Paint the Intensity'), (('Ctrl',), 'Inverted'), (('Ctrl', 'Alt'), 'Erase'), (('Shift',), 'Smooth')),
              'TWIST': ((('LMB',), 'Paint the Twist'), (('Ctrl',), 'The Other Way'), (('Ctrl', 'Alt'), 'Erase'), (('Shift',), 'Smooth')),
              'TIP': ((('LMB',), 'Paint the Density'), (('Ctrl',), 'Erase'), (('Shift',), 'Smooth')),
              'EVEN': ((('LMB',), 'Paint Even Loops'), (('Ctrl',), 'Erase'), (('Shift',), 'Smooth')),
              'SHELL': ((('LMB',), 'Paint the Stretch'), (('Ctrl',), 'Erase'), (('Shift', 'LMB Drag'), 'Lasso'), (('Shift', 'Ctrl', 'LMB Drag'), 'Lasso Erase')),
              'ANCHOR': ((('LMB',), 'Drag the Anchors'), (('Shift',), 'Smooth'), (('Ctrl',), 'Inflate'), (('Ctrl', 'Alt'), 'Shrink'))}
BRUSH_KEYS = ((('[', ']'), 'Radius'), (('F',), 'Radius'), (('Shift', 'F'), 'Hardness'), (('Ctrl', 'RMB Drag'), 'Both'), (('Esc',), 'Exit'))
RADIAL_KEYS = ((('Ctrl',), 'Snap'), (('Shift',), 'Precision'), (('LMB', 'Enter'), 'Keep It'), (('RMB', 'Esc'), 'Put It Back'))
ADJUST_KEYS = {'radius': ((('Move',), 'Set the Radius'), *RADIAL_KEYS),
               'hardness': ((('Move',), 'Set the Hardness'), *RADIAL_KEYS),
               'drag': ((('Move',), 'Set Radius and Hardness'), (('RMB',), 'Release: Keep Them'), (('Esc',), 'Put Them Back'))}
# 1.1f: the ribbons' brushes (paintRib 6951) and the Draw's Lock width (S.ribR)
RIB_KIND_OF = {'EXT': 'ext', 'OFF': 'off', 'GLUE': 'glue'}
RIB_NAMES = {'EXT': 'Extrude', 'OFF': 'Offset', 'GLUE': 'Glue'}
RIB_HINTS = {'EXT': 'LMB extrudes (orange), Ctrl erases, Shift smooths',
             'OFF': 'LMB moves the extruded edge nearest the brush in (orange), Ctrl out (blue), Ctrl+Alt erases, Shift smooths',
             'GLUE': 'LMB closes the top face of the extrusion (green), Ctrl erases, Shift smooths'}
PAINT_KEYS.update({'RIB_EXT': ((('LMB',), 'Extrude'), (('Ctrl',), 'Erase'), (('Shift',), 'Smooth')),
                   'RIB_OFF': ((('LMB',), 'Move the Edge In'), (('Ctrl',), 'Out'), (('Ctrl', 'Alt'), 'Erase'), (('Shift',), 'Smooth')),
                   'RIB_GLUE': ((('LMB',), 'Glue the Top'), (('Ctrl',), 'Erase'), (('Shift',), 'Smooth'))})
UNDO.update({'RIB': 'Hair Shapes Flat Lock Brush'})
LOCK_KEYS = ((('[', ']'), 'Width'), (('F',), 'Width'), (('Ctrl', 'RMB Drag'), 'Width'))
LOCK_IDLE_KEYS = ((('LMB',), 'Start a Lock'), *LOCK_KEYS, (('Esc',), 'Back to Select'))
ADJUST_KEYS.update({'lock_radial': ((('Move',), 'Set the Width'), *RADIAL_KEYS),
                    'lock_drag': ((('Move',), 'Set the Width'), (('RMB',), 'Release: Keep It'), (('Esc',), 'Put It Back'))})


class HairMeshBrushProps(PropertyGroup):
    """The brush's settings (S.brushR, S.brushHard, S.maskBrush, S.tipBrush): on the WindowManager — no undo step
    for a radius, kept for the session (the original keeps them in S, not in the file)"""
    brush_radius: IntProperty(name='Radius', description='The brush circle in pixels ([ / ] or F in the viewport)', min=BR.R_MIN, max=BR.R_MAX, soft_max=400, default=BR.BRUSH_R)
    brush_hardness: FloatProperty(name='Hardness', description='The share of the radius painting at full strength (Shift+F in the viewport); softer outside', min=0.0, max=1.0, default=BR.BRUSH_HARD, subtype='FACTOR')
    brush_weight_kind: EnumProperty(name='Paints', items=[(k, NAMES[k], f'The {NAMES[k]} weights of the modifiers', i) for i, (k, _w) in enumerate(WEIGHT_KINDS)], default='MASK')
    brush_weight_mode: EnumProperty(name='Mode', items=(('ADD', 'Add', 'Every stroke adds up', 0), ('ABS', 'Absolute', 'The weight is set to the brush value', 1)), default='ADD')
    brush_mask_strength: FloatProperty(name='Strength', description='How much a stroke paints the mask (100%: masked)', min=0.0, max=1.0, default=1.0, subtype='FACTOR')
    brush_thick_intensity: FloatProperty(name='Intensity', description='-100% thinner (to a point) … +100% twice as thick; 0 paints nothing', min=-1.0, max=1.0, default=0.0, subtype='FACTOR')
    brush_twist_strength: FloatProperty(name='Strength', description='-100% counterclockwise … +100% clockwise (by the twist angle at 100%)', min=-1.0, max=1.0, default=0.5, subtype='FACTOR')
    brush_tip_strength: FloatProperty(name='Strength', description='How much a stroke paints where the density works', min=0.0, max=1.0, default=1.0, subtype='FACTOR')
    brush_even_strength: FloatProperty(name='Strength', description='How much a stroke paints where the loops are evened out', min=0.0, max=1.0, default=1.0, subtype='FACTOR')   # (S.evenBrush.strength, 9809)
    brush_shell_strength: FloatProperty(name='Strength', description='How much a stroke paints the stretch the proxy shell covers', min=0.0, max=1.0, default=1.0, subtype='FACTOR')   # (S.shellBrush.strength, 9814)
    brush_shell_through: BoolProperty(name='Paint Through (Hidden Walls Too)', description='Paint also the walls hidden from the view: the far side of the lock, locks behind others. Off: only what is seen', default=False)   # (S.shellBrush.through, 10834)
    # (ours, lot 1.3d, the owner's request: the Density's and the Even's own Paint Through, as the Shell's; one per brush,
    # like their Strengths — the two brushes paint different modifiers, and one switch would change the other unseen)
    brush_tip_through: BoolProperty(name='Paint Through (Hidden Locks Too)', description='Paint also the locks hidden from the view: the far side of the lock, locks behind others. Off: only what is seen', default=False)
    brush_even_through: BoolProperty(name='Paint Through (Hidden Locks Too)', description='Paint also the locks hidden from the view: the far side of the lock, locks behind others. Off: only what is seen', default=False)
    brush_anchor_mode: EnumProperty(name='Mode', update=lambda self, context: _mode_changed(context), items=(('SCREEN', 'Screen', 'Move everything inside the circle on screen, whatever its depth', 0),
                                                        ('SURFACE', 'Surface', 'Move only what is near the touched point in 3D (the front-most hair under the cursor)', 1)), default='SCREEN')
    # 1.1f: the flat locks — the width of the Draw's Lock mode (S.ribR, its half: core/lockdraw.py) and the ribbons'
    # brushes (S.ribBrush, 5935: the section painted, Strength for Extrude and Glue, Intensity for Offset)
    lock_width: IntProperty(name='Width', description='Set the width of the lock at the next point, on the screen: the circle at the cursor ([ / ], F or Ctrl + right drag in the viewport)', min=LD.W_MIN, max=LD.W_MAX, default=LD.W_DEFAULT, subtype='PIXEL', update=lambda self, context: _width_changed(context))
    brush_rib_kind: EnumProperty(name='Paints', items=(('EXT', 'Extrude', 'Push the ribbon out (orange)', 0), ('OFF', 'Offset', 'Move the extruded edges in or out (orange / blue)', 1), ('GLUE', 'Glue', 'Close the top face of the extrusion (green)', 2)), default='EXT')
    brush_rib_strength: FloatProperty(name='Strength', description='Set how much one stroke paints', min=0.05, max=1.0, default=1.0, subtype='FACTOR')
    brush_rib_intensity: FloatProperty(name='Intensity', description='Set how much one stroke paints', min=0.05, max=1.0, default=0.5, subtype='FACTOR')
    # Scissors > Split Ends (1.0.2): S.splitR, session state of the original too (never in its file)
    split_spread: IntProperty(name='Spread', description='How far each end moves from where the tip was, in screen pixels: the circle at the cursor', min=2, max=300, default=30,
                              update=lambda self, context: _spread_changed(context))


BRUSH_ATTRS = frozenset(HairMeshBrushProps.__annotations__)


def props(context=None):
    return (context or bpy.context).window_manager.hairmesh_brush


def _mode_changed(context):
    op = STATE.get('op')
    if op is not None and op.kind == 'ANCHOR':
        op.header(context)


def _width_changed(context):
    """the Lock width changed (its field, a key): the circle and the header say it at once"""
    op = STATE.get('op')
    if op is not None and op.kind == 'LOCK' and op.area is not None:
        try:
            op.header(context)
            op.area.tag_redraw()
        except Exception:                                           # (its area may be gone: the session ends at its next event)
            pass


def _spread_changed(context):
    """the Spread field of the Scissors' page: the Split Ends session's header and circle follow"""
    try:
        from . import ops_split
        ops_split.spread_changed(context)
    except Exception:                                               # (a field's update never raises)
        errorlog.record('split ends: spread changed')


def running(kind=None, weight=None):
    """the session running (of this kind / weight), or None"""
    op = STATE.get('op')
    if op is None or (kind is not None and op.kind != kind):
        return None
    if weight is not None and props().brush_weight_kind != weight:
        return None
    return op


def mask_brush(bp):
    """S.maskBrush as core/tube.paintMask reads it"""
    return {'kind': WEIGHT_OF[bp.brush_weight_kind], 'mode': 'abs' if bp.brush_weight_mode == 'ABS' else 'add',
            'strength': f32(bp.brush_mask_strength), 'intensity': f32(bp.brush_thick_intensity), 'twist': f32(bp.brush_twist_strength)}


def paint_ids(P, sel, kind):
    """the Extras a dab of this kind paints: the selected ones of the kind — the active one alone after a click in the
    list; several after a Shift + click, or after adding to several modifiers at once"""
    w = WEIGHT_OF[kind]
    return [i for i in sel.items if (x := P.items.get(i)) is not None and x.type == 'xmod' and x.kind == w]


def follow_active(context):
    """the running weight brush paints the active Extra: its kind follows it (a click in the list or the Outliner), and
    on one it cannot paint it ends here, not at its next event: the D redrawn with the change has to show it off"""
    op = STATE.get('op')
    if op is None or op.kind != 'WEIGHT' or op.stroke is not None:
        return
    _r, P, sel = select.current(context)
    x = E.activeExtra(P, sel.items) if P is not None else None
    if E.extraPaintState(x) != 'ok':
        stop(context)
        return
    bp = props(context)
    if bp.brush_weight_kind != KIND_OF[x.kind]:
        bp.brush_weight_kind = KIND_OF[x.kind]
        op.header(context)


def why_off(context, kind, weight=None):
    """why the brush can't run now (None: it can) — nothing to paint; the weight brush paints the active Extra (`weight`:
    of this kind); the ribbons' brush, `weight` its section ('EXT', 'OFF', 'GLUE'): Offset and Glue need Extrude painted"""
    root, P, sel = select.current(context)
    if P is None:
        return 'No Hair Shapes project'
    if kind == 'WEIGHT':
        if not context.scene.hairmesh.live_preview:
            return 'Turn on Live Preview to paint: the brush paints the surface on screen (Viewport tab)'
        x = E.activeExtra(P, sel.items)
        state = E.extraPaintState(x)
        if state == 'none':
            if not any(y.kind in TB.PAINTED for y in P.of_type('xmod')):
                return 'Add a Mask, Thickness or Twist first (Modifiers tab > Extra)'
            return 'Select a Mask, Thickness or Twist in the list (Modifiers tab > Extra)'
        if state == 'no_weights':
            return f'Select a Mask, Thickness or Twist in the list: {x.name} has no weights to paint'
        if state == 'hidden':
            return f'Show {x.name} with its eye in the list: a hidden Extra is not painted'
        if weight is not None and WEIGHT_OF[weight] != x.kind:
            return f'Select a {NAMES[weight]} in the list: the brush paints the active Extra'
        return None
    if kind == 'TIP':
        if not P.of_type('tip'):
            return 'Add a Density first (Modifiers tab > Topology > Density)'
        return None
    if kind == 'EVEN':
        if not P.of_type('even'):
            return 'Add Even Loops first (Modifiers tab > Topology > Even)'
        return None
    if kind == 'SHELL':                                             # (shellBrushOn 10327: a shell not converted)
        if not P.of_type('shell'):
            return 'Add a proxy shell first (Modifiers tab > Topology > Shell)'
        if all(getattr(k, 'baked', False) for k in P.of_type('shell')):
            return 'Every proxy shell is converted: Back to Painting on its sheet paints one again'
        return None
    if kind in ('ANCHOR', 'LOCK'):
        return None
    if kind == 'RIB':                                               # (ribBrushOn 6916: not in the Draw, a flat lock selected)
        if context.scene.hairmesh.subtool == 'DRAW':
            return 'Leave the Draw sub-tool first: a ribbon is painted from the other sub-tools'
        if not RB.ribCurvesSel(P, sel.items, sel.anchors):
            if any(truthy_rib(c) for c in P.curves()):
                return 'Select a flat lock (or one of its anchors): the brush paints the selected ones; a volume branch has no brushes'
            return 'Draw a flat lock first: Draw sub-tool, Mode: Lock'
        if weight is not None and not any(E.ribBrushActs(c, RIB_KIND_OF[weight]) for c in RB.ribCurvesSel(P, sel.items, sel.anchors)):
            return f'{RIB_NAMES[weight]} moves the extruded edges: paint Extrude first'   # (6139: the button dimmed, a click says so and starts nothing)
        return None
    return 'Unknown brush'


def truthy_rib(c):
    from ..core.js import truthy
    return truthy(c.rib)


def _still_on(op, context):
    from . import tool
    if STATE.get('op') is not op or context.scene.hairmesh.subtool != op.subtool_start:
        return False                                                # (ours: the brushes work from the D's Modifiers tab with any sub-tool; picking another sub-tool ends them)
    p = prefs.get(bpy.context)
    if op.kind in ('WEIGHT', *MASK_KINDS) and p is not None and p.menu_tab != 'MODIFIERS':
        return False                                                # (the tab stays in the preferences with the D closed: only moving to another tab ends the brush; the anchor brush is its sub-tool, whatever the tab)
    if op.kind == 'RIB' and p is not None and p.menu_tab != 'SELECTION':
        return False                                                # (1.1f: the ribbons' brushes are on the curve's sheet, the Selection tab)
    if op.kind == 'LOCK' and context.scene.hairmesh.draw_mode != 'LOCK':
        return False                                                # (1.1f: the width circle lives with the Lock mode)
    if context.mode != 'OBJECT' or not tool.is_active(context) or not owner.visible(context):
        return False                                                # (Tab, another tool, the add-on filtered out: the clicks are Blender's again)
    if context.area is None or context.area.type != 'VIEW_3D':
        return False                                                # (its area is not on this screen — another workspace, the tool on there too —, or another editor now)
    pp = context.scene.hairmesh_profile
    if op.kind == 'WEIGHT' and (pp.mod_tab != 'EXTRA' or not context.scene.hairmesh.live_preview):
        return False                                                # (the preview off: no surface on screen to paint, paintMask's t.obj.visible)
    if op.kind in MASK_KINDS and (pp.mod_tab != 'TOPOLOGY' or getattr(context.scene.hairmesh_topo, 'topo_tab', 'DENSITY') != MASK_TAB[op.kind]):
        return False
    if bpy.data.objects.get(op.root_name) is None:
        return False
    if op.kind == 'ANCHOR':
        root = session.find_root(context)
        if root is None or root.name != op.root_name:
            return False                                            # (another project selected: _arm starts one on it)
    return why_off(context, op.kind) is None


def _release_area(area):
    """Blender's header back on the session's area. A closed area is freed and the modal only sees context.area None
    (as on another workspace, where it lives on): the reference is compared (that reads the pointer alone), never
    touched, unless the area is still on a screen"""
    if any(a == area for s in bpy.data.screens for a in s.areas):
        live.header(area, None); area.tag_redraw()
    else:
        modal_keys.clear(bpy.context)


RADIAL_WIDTH = 165                                                  # px at 100 %: the pointer's way from hardness 0 to 1 (Blender's scale of a strength)
SNAP_RADIUS = 5                                                     # Ctrl: Blender's radial control snaps a size to 10 px of diameter
SNAP_HARDNESS = 0.1
SLOW = 0.1                                                          # Shift: precision


def radial_radius(r0, dx, snap=False):
    """pure: the radius `dx` pixels of the pointer (at 100 %) after the press, as Blender's radial control sets a size: the
    horizontal way alone, right grows it, one pixel of radius a pixel"""
    r = r0 + dx
    if snap:
        r = round(r / SNAP_RADIUS) * SNAP_RADIUS
    return int(round(min(BR.R_MAX, max(BR.R_MIN, r))))


def radial_hardness(h0, dx, snap=False):
    """pure: the hardness `dx` pixels of the pointer after the press, as Blender's radial control sets a strength"""
    h = h0 + dx / RADIAL_WIDTH
    if snap:
        h = round(h / SNAP_HARDNESS) * SNAP_HARDNESS
    return min(1.0, max(0.0, h))


def over_ui(context, event):
    """the cursor is not over the viewport's own region (outside it, or over a region overlapping it: the toolbar, the
    N panel, the headers with Region Overlap) — the event is the interface's"""
    return over_ui_at(context.area, context.region, event.mouse_x, event.mouse_y)


def over_ui_at(area, r, mx, my):
    """over_ui for a given area and its WINDOW region (a modal that looks its area up again at every event)"""
    if r is None:
        return True
    if not (r.x <= mx < r.x + r.width and r.y <= my < r.y + r.height):
        return True
    for o in area.regions if area is not None else ():
        if o.type in ('TOOLS', 'UI', 'HEADER', 'TOOL_HEADER', 'ASSET_SHELF', 'ASSET_SHELF_HEADER') and o.width > 1 and o.height > 1 \
                and o.x <= mx < o.x + o.width and o.y <= my < o.y + o.height:
            return True
    return False


def popup_rect(context, region):
    """the rectangle of a pop-up as it is now, None once it closed. A modal's context has no region_popup, and a closed
    pop-up's region is freed: temp_override looks it up among the screen's regions before anything reads it"""
    try:
        with context.temp_override(region=region):
            return region.x, region.y, region.width, region.height
    except TypeError:
        return None


def over_popup(op, context, mx, my):
    """whether the pointer (window pixels) is over the pop-up that started the session `op` (op.popup: the D, which
    stays open under the modal): what the cursor is over there is the pop-up's — a line of a list, a slider, a button
    — never the session's. A pop-up that closed is forgotten (op.popup = None)"""
    if op.popup is None:
        return False
    r = popup_rect(context, op.popup)
    if r is None:
        op.popup = None
        return False
    x, y, w, h = r
    return x <= mx < x + w and y <= my < y + h


def in_viewport(win, area, call):
    """call() with the context of the 3D viewport whose window and area have these pointers, if it is still there (a
    timer has no context of its own: an armed session starts from one)"""
    for w in bpy.context.window_manager.windows:
        if w.as_pointer() != win:
            continue
        for a in w.screen.areas:
            if a.as_pointer() == area and a.type == 'VIEW_3D':
                r = next(x for x in a.regions if x.type == 'WINDOW')
                with bpy.context.temp_override(window=w, area=a, region=r):
                    call()


def painting_through(context, kind):
    """the Density's (TIP) or the Even's (EVEN) Paint Through is on (lot 1.3d)"""
    bp = props(context)
    return bool(bp.brush_even_through if kind == 'EVEN' else bp.brush_tip_through)


def through_hint(context, kind):
    return 'Paint Through is on: the locks hidden from the view are painted too. ' if painting_through(context, kind) else ''


class HAIRMESH_OT_brush(bpy.types.Operator):
    """Paint with the brush in the viewport (the button again, or Esc, ends it): LMB paints, Shift smooths, Ctrl erases (thickness / twist: Ctrl inverts, Ctrl+Alt erases); [ ] or F the radius, Shift+F the hardness, Ctrl + right drag both"""
    bl_idname = 'hairmesh.brush'
    bl_label = 'Brush'
    bl_options = {'REGISTER'}                                       # (each stroke pushes its own undo step: _end_stroke)

    kind: EnumProperty(name='Brush', items=(('WEIGHT', 'Weight', 'The Extras: Mask, Thickness, Twist', 0), ('TIP', 'Density', 'Where a Density works', 1), ('ANCHOR', 'Anchors', 'The anchors under the circle', 2),
                                            ('RIB', 'Flat Lock', 'The weights of the selected flat locks: Extrude, Offset, Glue', 3), ('LOCK', 'Lock Width', "The Draw's Lock mode: the circle of the next point's width", 4),
                                            ('EVEN', 'Even Loops', 'Where an Even Loops works', 5), ('SHELL', 'Proxy Shell', 'The stretch a proxy shell covers', 6)), default='WEIGHT', options={'SKIP_SAVE'})
    weight: EnumProperty(name='Paints', items=[(k, NAMES[k], '', i) for i, (k, _w) in enumerate(WEIGHT_KINDS)], default='MASK', options={'SKIP_SAVE'})
    rib: EnumProperty(name='Section', items=[(k, RIB_NAMES[k], '', i) for i, k in enumerate(RIB_KIND_OF)], default='EXT', options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.kind == 'RIB':
            name = RIB_NAMES[properties.rib]
            if running('RIB') is not None and props(context).brush_rib_kind == properties.rib:
                return f'Leave the {name} Brush (Esc does the same)'
            why = why_off(context, 'RIB', properties.rib)

            return why or f'Paint the {name} weights of the selected flat locks: ' + RIB_HINTS[properties.rib] + '. ' + KEYS_HINT
        if properties.kind == 'LOCK':
            return 'Show the width of the next point of a flat lock at the cursor: [ ] or F set it, Ctrl + right drag too'
        if properties.kind == 'ANCHOR':
            return 'Shape the curves with the Brush: ' + HINTS['ANCHOR'] + '. ' + KEYS_HINT
        if properties.kind == 'TIP':
            return 'Paint with the Density Brush: ' + HINTS['TIP'] + '. With Density modifiers selected only their locks are painted. ' + through_hint(context, 'TIP') + KEYS_HINT
        if properties.kind == 'EVEN':
            return 'Paint with the Even Loops Brush: ' + HINTS['EVEN'] + '. With Even Loops selected only their locks are painted. ' + through_hint(context, 'EVEN') + KEYS_HINT   # (evenBrushControls 10704)
        if properties.kind == 'SHELL':
            why = None if running('SHELL') is not None else why_off(context, 'SHELL')
            return why or 'Paint with the Shell Brush: ' + HINTS['SHELL'] + '. A lock under several proxy shells: the selected one is painted. ' + KEYS_HINT   # (10819)
        why = None if running('WEIGHT') is not None else why_off(context, 'WEIGHT', properties.weight)
        return why or f'Paint the active Extra with the {NAMES[properties.weight]} Brush: ' + HINTS[properties.weight] + '. ' + KEYS_HINT

    @classmethod
    def poll(cls, context):
        if not (owner.visible(context) and session.find_root(context) is not None):
            return False
        if context.area is None or context.area.type != 'VIEW_3D':
            cls.poll_message_set('Over the 3D View')
            return False
        return True

    def invoke(self, context, event):
        bp = props(context)
        cur = STATE.get('op')
        if self.kind in ('ANCHOR', 'LOCK') and cur is not None and cur.kind == self.kind:
            return {'FINISHED'}                                     # (its sub-tool / mode turns it on and off, not a toggle)
        if cur is not None and cur.kind == self.kind and (self.kind != 'WEIGHT' or bp.brush_weight_kind == self.weight) and (self.kind != 'RIB' or bp.brush_rib_kind == self.rib):
            stop(context)                                           # (the toggle again: off)
            return {'FINISHED'}
        why = why_off(context, self.kind, self.weight if self.kind == 'WEIGHT' else self.rib if self.kind == 'RIB' else None)   # (before the switch below: a dimmed section never takes over the running brush)
        if why:
            self.report({'INFO'}, why)
            return {'CANCELLED'}
        from . import tool
        if not tool.activate(context, self.report):                 # (the button is reachable with another tool on — the N panel's popover, Object > HairMesh —: a session
            return {'CANCELLED'}                                    # _still_on would end at its first event; outside Object Mode it says so)
        if self.kind == 'WEIGHT':
            bp.brush_weight_kind = self.weight
        if self.kind == 'RIB':
            bp.brush_rib_kind = self.rib                            # (S.ribBrush.kind, 6116)
            p = prefs.get(context)
            if p is not None:
                p.menu_tab = 'SELECTION'                            # (its buttons are on the curve's sheet)
        elif self.kind not in ('ANCHOR', 'LOCK'):
            p = prefs.get(context)
            if p is not None:
                p.menu_tab = 'MODIFIERS'                            # (brushFor 10329: S.modTab, pickTool('modifier'); here the D's tab, the sub-tool stays)
            context.scene.hairmesh_profile.mod_tab = 'EXTRA' if self.kind == 'WEIGHT' else 'TOPOLOGY'
        if self.kind in MASK_KINDS:
            context.scene.hairmesh_topo.topo_tab = MASK_TAB[self.kind]   # (tipBrushFor 7316: S.modTab = 'tip'; evenBrushFor 10731: 'even')
        if cur is not None and cur.kind == self.kind:
            cur.header(context)                                     # (another kind of the same brush: the running one paints it)
            select.redraw(context)                                  # (the ribbons show the weights of the section painted now, ribCols 6936: the overlay)
            return {'FINISHED'}
        if cur is not None:
            stop(context)
        self.root_name = session.find_root(context).name
        if self.kind == 'ANCHOR':
            P = session.get_project(session.find_root(context))
            if STATE.get('mode_of') is not P:                       # (the file keeps S.brushMode, 10061; a choice not yet stroked stays when the session comes back)
                STATE['mode_of'] = P
                bp.brush_anchor_mode = 'SURFACE' if P.settings.brushMode == 'surface' else 'SCREEN'
        self.subtool_start = context.scene.hairmesh.subtool
        self.ui = pick.ui_scale(context)
        self.stroke = None                                          # {'op', 'last', 'changed', 't0'} while LMB is down
        self.adjust = None                                          # F / Shift+F / Ctrl+RMB: {'what', ...}
        self.mouse = None                                           # the circle's centre (region pixels), None off the viewport
        self.area = context.area
        self.popup = context.region_popup                           # the pop-up of the button that started it, read only through popup_rect
        self.shaded = False                                         # (the view's Color set once a session: the owner's own change stays)
        self.warm_key = None; self.occ = None; self.locks = []      # _warm
        STATE['op'] = self
        pointer.claim('brush')                                      # (over the modals running: Draw > Lock's drawing starts over this one)
        if paints_meshes(self.kind):                                # (the ribbons' colours: the overlay alone, live.rib_colors)
            _colors_on(self, context)
        ensure_handlers()
        if self.kind == 'ANCHOR':
            gc.collect()                                            # (here, with nothing waiting: Python's full collection of a model just read took ~50 ms from the first move of a first stroke)
        try:
            self._warm(context)
        except Exception:                                           # (it only goes ahead of the stroke, which has its own way: the session must start, or STATE keeps a dead operator)
            errorlog.record('brush: warming')
            traceback.print_exc()
        # (the popover of the header, Object > HairMesh, the N panel: a modal keeps the region it started in, and it paints
        # and draws its circle in the viewport's own)
        view = context.region if context.region is not None and context.region.type == 'WINDOW' else next(r for r in context.area.regions if r.type == 'WINDOW')
        with context.temp_override(region=view):
            context.window_manager.modal_handler_add(self)
        self.header(context)
        select.redraw(context)
        return {'RUNNING_MODAL'}

    def header(self, context):
        if self.kind == 'LOCK':
            from . import ops_draw
            d = ops_draw._running[0]
            if d is not None and getattr(d, 'mode', None) == 'LOCK':
                d._header(context, context.area or self.area)       # (while a lock is drawn its own header says the width: the new one at once, an adjust's text replaced)
            elif d is None:
                live.header(context.area or self.area, f'Hair Shapes Draw Lock ({LD.header(props(context).lock_width)})', LOCK_IDLE_KEYS)
            return
        if self.kind == 'RIB':
            k = props(context).brush_rib_kind
            live.header(context.area or self.area, f'Hair Shapes {RIB_NAMES[k]} Brush ({self.values(context)})', PAINT_KEYS['RIB_' + k] + BRUSH_KEYS)
            return
        k = self.kind if self.kind in ('TIP', 'EVEN', 'SHELL', 'ANCHOR') else props(context).brush_weight_kind
        name = {'TIP': 'Density ', 'EVEN': 'Even Loops ', 'SHELL': 'Shell ', 'ANCHOR': ''}.get(k, f'{NAMES.get(k)} ')
        live.header(context.area or self.area, f'Hair Shapes {name}Brush ({self.values(context)})', PAINT_KEYS[k] + BRUSH_KEYS)

    def values(self, context):
        bp = props(context)
        if self.kind == 'LOCK':
            return LD.header(bp.lock_width)
        mode = f'{"Surface" if bp.brush_anchor_mode == "SURFACE" else "Screen"}, ' if self.kind == 'ANCHOR' else ''
        return f'{mode}Radius: {bp.brush_radius} px, Hardness: {round(bp.brush_hardness * 100)}%'

    def adjust_header(self, context):
        assert self.adjust is not None                              # (called right after an adjustment starts, or inside one)
        live.header(context.area, f'Hair Shapes {"Draw Lock" if self.kind == "LOCK" else "Brush"} ({self.values(context)})', ADJUST_KEYS[self.adjust['what']])

    def radius_px(self, context):
        if self.kind == 'LOCK':
            return LD.half(props(context).lock_width) * self.ui     # (S.ribR: the circle is the lock's width at the cursor)
        return props(context).brush_radius * self.ui

    def diameter(self, context):
        """the circle's diameter in px at 100 % (Blender's brush size): pointer.cursor_for"""
        return 2 * self.radius_px(context) / self.ui

    def _pointer(self, context, on):
        """the system's pointer while the circle is at the cursor (lot 1.2a, the owner's request): as over Blender's brushes,
        the paint cross or the dot (pointer.cursor_for), never hidden; Blender's own over the interface, before anything
        that may open a menu and at every exit (pointer.release). A window has one modal cursor and no stack: whoever
        restores it (a rebuild's wait cursor) takes this too, so every move asks for it again"""
        pointer.ask('brush', context, pointer.cursor_for(self.diameter(context)) if on else None)

    def over_popup(self, context, event):
        """a button of the D started this session, so this modal sits above that pop-up, which stays open: what the
        cursor is over there is the pop-up's (a line of the list, a slider), never a stroke under it"""
        return over_popup(self, context, event.mouse_x, event.mouse_y)

    # ---- the modal ----
    def modal(self, context, event):
        try:
            return self._modal(context, event)
        except Exception:
            self._end(context)
            raise

    def _modal(self, context, event):
        if not _still_on(self, context):
            if self.stroke is not None:
                self._end_stroke(context, closing=True)
                return self._end(context)
            # (lot 1.2c, item 15: ended by a state changed under it — the Mode, the sub-tool, a tab — the event is the one
            # after the click that changed it, the release of an expanded enum of a pop-up, which sets its value at the
            # press: swallowed, that button never got it and stayed in Blender's drag toggle, the pointer passing over the
            # other values set them. Handed on)
            return self._end(context) | {'PASS_THROUGH'}
        if self.stroke is None and self.adjust is None and not pointer.shows('brush'):
            return {'PASS_THROUGH'}                                 # (a modal with a circle of its own runs above: this one waits)
        self.area = context.area                                    # (Blender moves a modal to the new area when its own is replaced: the header's)
        if paints_meshes(self.kind):
            show_colors(self, context.area)                         # (the view turned to Solid while it runs)
            if live.paint_follow(self.root_name):
                context.area.tag_redraw()
        if self.kind == 'LOCK':
            ret = self._lock_modal(context, event)
            inside = not over_ui(context, event) and not self.over_popup(context, event)   # (the D's button that armed it: its pop-up stays open over the view)
            pointer.follow('brush', context, event, inside, self.diameter(context), self.adjust is not None, 'PASS_THROUGH' in ret)
            return ret
        t, v = event.type, event.value
        if t == pointer.DEACTIVATE:
            self._pointer(context, False)                           # (another window has the focus: back with the next move here)
        if self.adjust is not None:
            return self._adjust(context, event)
        if self.stroke is None and self.over_popup(context, event):
            self._pointer(context, False)
            if self.mouse is not None:
                self.mouse = None; context.area.tag_redraw()
            return {'PASS_THROUGH'}
        if t == 'MOUSEMOVE' or t == 'INBETWEEN_MOUSEMOVE':
            if over_ui(context, event):
                self._pointer(context, False)
                if self.mouse is not None:
                    self.mouse = None; context.area.tag_redraw()
                return {'PASS_THROUGH'}
            self._pointer(context, True)
            self.mouse = (event.mouse_region_x, event.mouse_region_y)
            if self.stroke is None:
                self._warm(context)                                 # (a Ctrl+Z parsed another model: ready before the next press)
                self._foresee(context)
            if self.stroke is not None and 'lasso' in self.stroke:
                lx, ly = self.stroke['lasso'][-1]
                if math.hypot(self.mouse[0] - lx, self.mouse[1] - ly) >= 3:   # (8770: a point every 3 px)
                    self.stroke['lasso'].append(self.mouse)
                context.area.tag_redraw()
                return {'RUNNING_MODAL'}
            if self.stroke is not None:
                x, y = self.mouse; lx, ly = self.stroke['last']
                dd = math.hypot(x - lx, y - ly)
                self.stroke['last'] = (x, y)
                self._dab(context, x, y, BR.dabAmount(dd))
                context.area.tag_redraw()
                return {'RUNNING_MODAL'}
            context.area.tag_redraw()
            return {'PASS_THROUGH'}
        if t == 'LEFTMOUSE':
            if v == 'RELEASE':
                if self.stroke is not None:
                    if 'lasso' in self.stroke:
                        self._lasso(context, (event.mouse_region_x, event.mouse_region_y))
                    self._end_stroke(context)
                    return {'RUNNING_MODAL'}
                return {'PASS_THROUGH'}
            if v in {'PRESS', 'DOUBLE_CLICK'}:
                if over_ui(context, event) or event.oskey:
                    return {'PASS_THROUGH'}
                follow_active(context)                              # (Ctrl+Z may have brought another Extra back)
                if not self.can_press(event):
                    return {'PASS_THROUGH'}                         # (Alt alone: Blender's — the original's navigation)
                self.mouse = (event.mouse_region_x, event.mouse_region_y)
                self._warm(context)
                self.stroke = {'op': self.press_op(event), 'last': self.mouse, 'changed': False, 't0': time.perf_counter(), 'cache': {}}   # (cache: what a painter keeps through the stroke)
                if self.stroke['op'] in ('lasso', 'lasso_erase'):
                    self.stroke['lasso'] = [self.mouse]              # (8532: the lasso, painted at the release)
                    context.area.tag_redraw()
                    return {'RUNNING_MODAL'}
                self._dab(context, *self.mouse, BR.FIRST_DAB)
                context.area.tag_redraw()
                return {'RUNNING_MODAL'}
        if self.stroke is not None:
            if t == 'ESC' and v == 'PRESS':
                self.stroke.pop('lasso', None)                      # (a lasso dropped: nothing painted)
                self._end_stroke(context)                           # (the stroke kept, as the original's release: one undo step)
            return {'RUNNING_MODAL'}                                # (nothing else while the button is down)
        if v == 'PRESS' and not (event.ctrl or event.alt or event.oskey):
            if t in {'LEFT_BRACKET', 'RIGHT_BRACKET'} and not event.shift:
                bp = props(context)
                bp.brush_radius = int(round(BR.smaller(bp.brush_radius) if t == 'LEFT_BRACKET' else BR.bigger(bp.brush_radius)))
                self.header(context)
                context.area.tag_redraw(); select.redraw(context)
                if self.mouse is not None:
                    self._pointer(context, True)                    # (the size may cross 12 or 28 px: the dot or the cross for it)
                return {'RUNNING_MODAL'}
            if t == 'F' and self.mouse is not None:
                bp = props(context); x, y = self.mouse
                # (Blender's radial control: the circle stays where the pointer was, the pointer's way sets the value)
                self.adjust = {'what': 'hardness' if event.shift else 'radius', 'centre': (x, y), 'x': x, 'dx': 0.0, 'slow': not event.shift, 'r0': bp.brush_radius, 'h0': bp.brush_hardness}
                self.adjust_header(context)
                context.area.tag_redraw()
                return {'RUNNING_MODAL'}
        if t == 'RIGHTMOUSE' and v == 'PRESS' and event.ctrl and not event.shift and not over_ui(context, event):
            bp = props(context)
            self.adjust = {'what': 'drag', 'x0': event.mouse_region_x, 'y0': event.mouse_region_y, 'r0': bp.brush_radius, 'h0': bp.brush_hardness}
            self.mouse = (event.mouse_region_x, event.mouse_region_y)
            self.adjust_header(context)
            return {'RUNNING_MODAL'}
        if t == 'ESC' and v == 'PRESS' and not over_ui(context, event):
            if self.kind == 'ANCHOR':
                context.scene.hairmesh.subtool = 'SELECT'           # (Esc comes back to Select, as from the other sub-tools)
            return self._end(context)
        if pointer.may_open_menu(t, v):
            self._pointer(context, False)                           # (a pie or a menu may open: Blender gives the modal no event until it closes)
        return {'PASS_THROUGH'}                                     # (navigation, Shift+RMB's pie, Ctrl+Z, every other key)

    def _adjust(self, context, event):
        bp = props(context); a = self.adjust; t, v = event.type, event.value
        x, y = event.mouse_region_x, event.mouse_region_y
        if a['what'] == 'drag':
            if t == 'MOUSEMOVE':
                r, h = BR.adjust(a['r0'], a['h0'], (x - a['x0']) / self.ui, -(y - a['y0']))   # (the original's y grows downwards; the radius in its own pixels)
                bp.brush_radius = int(round(r)); bp.brush_hardness = h
                self.adjust_header(context)                         # (5935)
                context.area.tag_redraw()
            elif t == 'RIGHTMOUSE' and v == 'RELEASE':
                self.adjust = None; self.header(context); select.redraw(context)
            elif t == 'ESC' and v == 'PRESS':
                bp.brush_radius = a['r0']; bp.brush_hardness = a['h0']; self.adjust = None; self.header(context)
            return {'RUNNING_MODAL'}
        if t == 'MOUSEMOVE':
            a['slow'] = a['slow'] or not event.shift                # (the Shift of Shift+F still held is not Precision)
            a['dx'] += (x - a['x']) * (SLOW if event.shift and a['slow'] else 1.0) / self.ui
            a['x'] = x
            if a['what'] == 'radius':
                bp.brush_radius = radial_radius(a['r0'], a['dx'], event.ctrl)
            else:
                bp.brush_hardness = radial_hardness(a['h0'], a['dx'], event.ctrl)
            self.adjust_header(context)
            context.area.tag_redraw()
        elif (t == 'LEFTMOUSE' and v == 'PRESS') or (t in {'RET', 'NUMPAD_ENTER'} and v == 'PRESS'):
            self.adjust = None; self.header(context); select.redraw(context)
        elif (t == 'RIGHTMOUSE' and v == 'PRESS') or (t == 'ESC' and v == 'PRESS'):
            bp.brush_radius = a['r0']; bp.brush_hardness = a['h0']; self.adjust = None; self.header(context)
            context.area.tag_redraw()
        return {'RUNNING_MODAL'}

    # ---- 1.1f: the Draw's Lock width (S.ribR): the circle follows the cursor, the clicks are the Draw's ----
    def _lock_modal(self, context, event):
        t, v = event.type, event.value
        if self.adjust is not None:
            return self._lock_adjust(context, event)
        if t in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'):
            m = None if over_ui(context, event) else (event.mouse_region_x, event.mouse_region_y)
            if m != self.mouse:
                self.mouse = m; context.area.tag_redraw()
            return {'PASS_THROUGH'}                                 # (the clicks place the points; the pointer: _modal, pointer.follow)
        if over_ui(context, event):
            return {'PASS_THROUGH'}
        bp = props(context)
        what = LD.lock_key(t, v, event.shift, event.ctrl, event.alt, event.oskey)
        if what in ('smaller', 'bigger'):
            bp.lock_width = LD.smaller(bp.lock_width) if what == 'smaller' else LD.bigger(bp.lock_width)
            context.area.tag_redraw(); select.redraw(context)
            return {'RUNNING_MODAL'}
        x, y = event.mouse_region_x, event.mouse_region_y
        if what == 'radial':
            self.mouse = self.mouse or (x, y)
            self.adjust = {'what': 'lock_radial', 'centre': self.mouse, 'x': x, 'dx': 0.0, 'w0': bp.lock_width}
            self.adjust_header(context); context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if what == 'drag':                                          # (7561: Ctrl+RMB with the Lock mode on — its width)
            self.adjust = {'what': 'lock_drag', 'x0': x, 'w0': bp.lock_width}
            self.mouse = (x, y)
            self.adjust_header(context)
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}                                     # (LMB: the Draw's keymap places the point; Esc: back to Select; navigation, the pies)

    def _lock_adjust(self, context, event):
        bp = props(context); a = self.adjust; t, v = event.type, event.value
        assert a is not None                                        # (_lock_modal calls it while an adjustment runs)
        x = event.mouse_region_x
        if a['what'] == 'lock_drag':
            if t == 'MOUSEMOVE':
                bp.lock_width = LD.dragged(a['w0'], (x - a['x0']) / self.ui)   # (7731: right = wider; the width in its own pixels)
                self.adjust_header(context); context.area.tag_redraw()
            elif t == 'RIGHTMOUSE' and v == 'RELEASE':
                self.adjust = None; self.header(context); select.redraw(context)
            elif t == 'ESC' and v == 'PRESS':
                bp.lock_width = a['w0']; self.adjust = None; self.header(context)
            return {'RUNNING_MODAL'}
        if t == 'MOUSEMOVE':
            a['dx'] += (x - a['x']) * (SLOW if event.shift else 1.0) / self.ui
            a['x'] = x
            bp.lock_width = LD.radial(a['w0'], a['dx'], event.ctrl)
            self.adjust_header(context); context.area.tag_redraw()
        elif (t == 'LEFTMOUSE' and v == 'PRESS') or (t in {'RET', 'NUMPAD_ENTER'} and v == 'PRESS'):
            self.adjust = None; self.header(context); select.redraw(context)
        elif (t == 'RIGHTMOUSE' and v == 'PRESS') or (t == 'ESC' and v == 'PRESS'):
            bp.lock_width = a['w0']; self.adjust = None; self.header(context)
            context.area.tag_redraw()
        return {'RUNNING_MODAL'}

    def can_press(self, event):
        if self.kind == 'RIB':
            return BR.weightPress('thick' if props().brush_rib_kind == 'OFF' else 'mask', event.ctrl, event.alt)   # (7551: Alt is navigation, Ctrl+Alt erases an Offset)
        if self.kind == 'ANCHOR':
            return AB.anchorOp(event.shift, event.ctrl, event.alt) is not None   # (Ctrl+Alt shrinks; Alt alone is Blender's)
        if self.kind in MASK_KINDS:
            return not event.alt
        return BR.weightPress(WEIGHT_OF[props().brush_weight_kind], event.ctrl, event.alt)

    def press_op(self, event):
        if self.kind == 'RIB':
            return rib_op(props().brush_rib_kind, event.shift, event.ctrl, event.alt)
        if self.kind == 'ANCHOR':
            return AB.anchorOp(event.shift, event.ctrl, event.alt)
        if self.kind == 'SHELL':
            return BR.shellOp(event.shift, event.ctrl)             # (8531: Shift — the lasso)
        if self.kind in MASK_KINDS:
            return BR.tipOp(event.shift, event.ctrl)               # (the Even loops brush: the same keys, paintMask 9940)
        return BR.weightOp(WEIGHT_OF[props().brush_weight_kind], event.shift, event.ctrl, event.alt)

    # ---- painting ----
    def _warm(self, context, keep_seen=False):
        """the Density brush: what a stroke reads built now, never at the press: pick.Occluder (the walls' soup, the previews'
        triangles) and the locks, again only when the model, the grids, the selection or the head changed. keep_seen: the
        release of a stroke; its rebuild moved the loops, not the surfaces, so what was seen from this view stays seen"""
        if self.kind == 'ANCHOR':
            _warm_anchor(self, context)
        if self.kind not in MASK_KINDS:
            return
        root = bpy.data.objects.get(self.root_name)
        if root is None:
            return
        P = session.get_project(root)

        def state():
            hm = context.scene.hairmesh
            return (id(P), P.gen, P.rev, live.revision(root), hm.sel_curves, hm.sel_anchors, pick.head_visible(root), hm.live_preview)
        if state() == self.warm_key:
            return
        view = next(r for r in self.area.regions if r.type == 'WINDOW')
        rv3d = self.area.spaces.active.region_3d
        with slow.part('the brush made ready'), context.temp_override(region=view), live.as_they_are(root, P):
            occ = pick.Occluder(bpy.context, root, P, pick.region_projector(view, rv3d, root.matrix_world))
            T = live.row_tables(root, P)
        if keep_seen and self.occ is not None and self.occ.P is P:
            occ.memo = self.occ.memo; occ.view = self.occ.view
        self.occ = occ
        self.locks = [e['L'] for e in T.LOCK_CACHE.values()] if T is not None and T.LOCK_CACHE else []
        self.warm_key = state()

    def _foresee(self, context):
        """a mask brush (Density, Even loops, Proxy shell) with the button up: what is seen under the circle answered ahead,
        a slice per move (a press from a new view would ask ~90 rays at once, ~120 ms on the example). A dab that paints
        nothing: paintTipMask / paintShellMask itself says which points it would ask, and the answer is kept for the press
        (the shell's: its walls' points made too)"""
        occ = self.occ
        root = bpy.data.objects.get(self.root_name)
        if self.kind not in MASK_KINDS or occ is None or root is None or self.mouse is None:
            return
        from ..core import density as DN
        P = session.get_project(root)
        if occ.P is not P:
            return
        project = pick.region_projector(context.region, context.region_data, root.matrix_world)
        occ.aim(context, project)
        sc = occ.screen
        until = time.perf_counter() + FORESEE

        def screen(p):
            s = sc.get(id(p))
            if s is None or s[0] is not p:
                s = sc[id(p)] = (p, project(p))
            return s[1]

        def ask(L, c, i, p):
            if time.perf_counter() < until:
                occ.seen(L, c, i, p)
            return False
        bp = props(context)
        sel = select.load(context.scene.hairmesh).prune(P)
        if self.kind == 'SHELL':                                    # (lot 1.3b: the walls' points made and the seen points answered ahead)
            if bp.brush_shell_through:
                return                                              # (painting through asks nothing; a dab of 0 would still write a file's null weights as 0)
            from ..core import shellpaint as SP

            def ask_shell(L, q):
                if time.perf_counter() < until:
                    occ.seen_shell(L, q)
                return False
            SP.paintShellMask(P, self.locks, sel.items, self.mouse, 'paint', 0, 1, bool(bp.brush_shell_through), self.radius_px(context) * FORESEE_AROUND,
                              f32(bp.brush_hardness), screen, ask_shell, _shell_walls(root, P), pts_of=mask_points)
            return
        if painting_through(context, self.kind):
            return                                                  # (lot 1.3d: painting through asks nothing)
        (DN.paintEvenMask if self.kind == 'EVEN' else DN.paintTipMask)(P, self.locks, sel.items, self.mouse, 'paint', 0, 1, self.radius_px(context) * FORESEE_AROUND, f32(bp.brush_hardness), screen, ask, mask_points)

    def _dab(self, context, x, y, amt):
        root = bpy.data.objects.get(self.root_name)
        if root is None:
            return
        t0 = time.perf_counter()
        P = session.get_project(root)
        sel = select.load(context.scene.hairmesh).prune(P)
        project = pick.region_projector(context.region, context.region_data, root.matrix_world)
        bp = props(context)
        changed = PAINTERS[self.kind](self, context, root, P, sel, project, (x, y), self.stroke['op'], amt, bp)
        if changed:
            self.stroke['changed'] = True
            if self.kind in ('WEIGHT', 'RIB'):
                live.schedule(root.name)                            # (the live object follows when the cursor pauses; the release updates it — the Density's loops: once per stroke, 6002)
        TIMES['dab'].append(time.perf_counter() - t0)
        del TIMES['dab'][:-400]

    def _lasso(self, context, m):
        """the lasso released (8869): the last point added, the walls inside it painted (shellLasso)"""
        root = bpy.data.objects.get(self.root_name)
        if root is None:
            return
        s = self.stroke
        assert s is not None                                        # (the release of a lasso: its stroke)
        pts = s['lasso'] + [m]
        P = session.get_project(root)
        sel = select.load(context.scene.hairmesh).prune(P)
        project = pick.region_projector(context.region, context.region_data, root.matrix_world)
        if _paint_shell(self, context, root, P, sel, project, None, s['op'], 1, props(context), lasso=pts):
            s['changed'] = True

    def _end_stroke(self, context, closing=False):
        s = self.stroke; self.stroke = None
        live.hold(self.root_name, False)                            # (the anchor brush held the root through the stroke: _paint_anchor)
        root = bpy.data.objects.get(self.root_name)
        if s is None or root is None:
            return
        if s['changed']:
            t0 = time.perf_counter()
            P = session.get_project(root)
            END[self.kind](self, context, root, P, s)
            session.save_project(root, P)
            live.update(context, root)                              # (the Density's loops too, 6002-6004, here and not later: this undo step has to carry them)
            bpy.ops.ed.undo_push(message=UNDO.get(self.kind, 'Hair Shapes Paint'))
            TIMES['stroke'].append(time.perf_counter() - t0)
            del TIMES['stroke'][:-50]
            if not closing:                                         # (the session died: its area may be gone)
                self._warm(context, keep_seen=True)
                if context.area is not None:
                    self.header(context)                            # (a long rebuild just said so in the headers, and took this one)
        else:
            live.cancel(root.name)
        if pointer.holds('brush'):
            self._pointer(context, True)                            # (a rebuild's wait cursor took it)
        select.redraw(context)

    def _end(self, context):
        live.hold(self.root_name, False)                            # (a stroke cut short by an error)
        if STATE.get('op') is self:
            STATE['op'] = None
            _colors_off(self)
        alone = STATE.get('op') is None                             # (a session started meanwhile owns the area, the pointer and the pending rebuild)
        if alone:
            pointer.release('brush')
            live.cancel(self.root_name)
            try:
                _release_area(self.area)
            except Exception:
                pass
        elif STATE['op'].area == context.area:
            STATE['op'].header(context)                             # (a long rebuild just said so in the headers, and took the new session's)
        try:
            select.redraw(context)
        except Exception:
            pass
        return {'FINISHED'}

    def cancel(self, context):
        self._end(context)                                          # (a file loaded, Blender quitting)


def stop(context=None):
    """ends the running session (its toggle button again, a tab left): it returns at its next event"""
    op = STATE.get('op')
    STATE['op'] = None
    if op is not None:
        _colors_off(op)
        try:
            _release_area(op.area)
        except Exception:
            pass
        pointer.release('brush')
    if context is not None:
        select.redraw(context)


# ---- the weight brush's colors in the view (4.8b) ----

def _space_at(ptr):
    """the 3D View's space with this pointer, on any screen, else None. Numbers compared, as _release_area: a closed area
    is freed with its spaces and nothing of it may be touched; another editor on top keeps the space in the area's list,
    another workspace keeps its screen, Ctrl+Space hands the space to the maximized area"""
    for s in bpy.data.screens:
        for a in s.areas:
            for sp in a.spaces:
                if sp.as_pointer() == ptr:
                    return sp
    return None


def show_colors(op, area):
    """the view's Color on Attribute, on the brush's own view and in Solid only (the other modes don't read it), once a
    session; the value it had kept to go back"""
    if op.shaded:
        return
    sp = area.spaces.active
    if sp.shading.type != 'SOLID':
        return
    op.shaded = True
    if sp.shading.color_type != 'VERTEX':
        STATE['shade'] = (sp.as_pointer(), sp.shading.color_type)
        sp.shading.color_type = 'VERTEX'


def hide_colors():
    """the view's Color back, unless the owner changed it meanwhile"""
    s = STATE.get('shade')
    STATE['shade'] = None
    sp = _space_at(s[0]) if s is not None else None
    if sp is not None and sp.shading.color_type == 'VERTEX':
        sp.shading.color_type = s[1]


def paints_meshes(kind):
    """the brush of this kind puts its colours on the live meshes and the view's Color on Attribute: the weight brush.
    The ribbons' brush does not (lot 1.2a: the ribbon is the overlay's, coloured by live.rib_colors). The one rule of
    the session's start, its events and its end"""
    return kind == 'WEIGHT'


def _colors_on(op, context):
    """the weight brush on: its colours on the live meshes and the view's Color on Attribute (paints_meshes)"""
    if not paints_meshes(op.kind):
        return
    try:
        root = session.find_root(context)
        live.paint_begin(root, session.get_project(root))
        show_colors(op, context.area)
    except Exception as e:                                          # (what is shown must not cost the session)
        errorlog.record('brush: colors on')
        print('Hair Shapes brush:', repr(e))


def _colors_off(op):
    """the session is over: the view's Color back, the mesh without colors"""
    try:
        hide_colors()
        if paints_meshes(op.kind):
            live.paint_end(op.root_name)
    except Exception as e:                                          # (its end never raises: _end runs from the modal's own except)
        errorlog.record('brush: colors off')
        print('Hair Shapes brush:', repr(e))


# ---- what each brush paints (4.7b: the weights; 4.8: the Density) ----

def _paint_weight(op, context, root, P, sel, project, m, how, amt, bp):
    cache = op.stroke['cache']
    if 'shown' not in cache:                                        # (the modifiers' surfaces of this model: after an undo the parsed model has none until an update)
        live.tube_previews(root, P)
        cache['shown'] = live.tubes_under_curves(root, P)
        cache['live'] = {gid: ob.name for gid, ob in live.live_objects(root).items()}
    shown = cache['shown']
    changed = TB.paintMask(P, sel.items, m, how, amt, mask_brush(bp), op.radius_px(context), f32(bp.brush_hardness), project, lambda t: t.id in shown,
                           paint_ids(P, sel, bp.brush_weight_kind))
    if changed:
        live.paint_tubes(cache['live'], P, {t.id: live.tube_colors(root, P, t) for t in P.tubes() if t.dirty and t.id in shown})   # (the painted weights at once, where the mesh's rings are; the shape when the cursor pauses)
    return changed


def _end_weight(op, context, root, P, stroke):
    pass                                                            # (the modifiers are dirty: live.update rebuilds their displays)


_MASK_PTS = {}                                                      # curve id -> (its samples list, the MASK_N points along it)


def mask_points(c):
    """the MASK_N points pointOnCurve(c, i / (MASK_N - 1)) the masks are painted at, kept while the curve keeps its
    samples (the same points: lot 4.8 — the Density brush and its preview asked for them on every dab and redraw)"""
    from ..core.density import MASK_N
    from ..core.geom import pointOnCurve
    e = _MASK_PTS.get(c.id)
    if e is None or e[0] is not c.samples:
        e = (c.samples, [pointOnCurve(c, i / (MASK_N - 1)) for i in range(MASK_N)])
        _MASK_PTS[c.id] = e
        if len(_MASK_PTS) > 4096:
            _MASK_PTS.pop(next(iter(_MASK_PTS)))
    return e[1]


def _seen_all(L, c, i, p):
    """Paint Through: every point within the circle counts as seen"""
    return True


def _paint_tip(op, context, root, P, sel, project, m, how, amt, bp):
    """4.8: a dab of the Density brush (paintTipMask 9817) over the locks of the row tables, a point painted only where it
    is seen (pick.Occluder: built by the session's _warm, aimed at the view by the stroke's first dab), or every point
    within the circle with the brush's Paint Through on (ours, lot 1.3d); the Even loops brush the same (paintEvenMask
    9811 of 1.0.3: its items, its strength)"""
    from ..core import density as DN
    cache = op.stroke['cache']
    if 'occ' not in cache:
        occ = getattr(op, 'occ', None)
        if occ is not None and occ.P is P:
            cache['locks'] = op.locks
        else:
            with live.as_they_are(root, P):
                occ = pick.Occluder(context, root, P, project)
                T = live.row_tables(root, P)
            cache['locks'] = [e['L'] for e in T.LOCK_CACHE.values()] if T is not None and T.LOCK_CACHE else []
        occ.aim(context, project)
        cache['occ'] = occ
        cache['tips'] = set()
        cache['screen'] = occ.screen                                # (what _foresee projected from this very view: aim emptied it for another one; the points are checked by identity)
    sc = cache.setdefault('screen', {})

    def screen(p):                                                  # (the view stays through the stroke: each point projected once)
        s = sc.get(id(p))
        if s is None or s[0] is not p:
            s = sc[id(p)] = (p, project(p))
        return s[1]
    even = getattr(op, 'kind', 'TIP') == 'EVEN'
    type_ = 'even' if even else 'tip'
    before = {k.id: {c: list(W) for c, W in (k.mask or {}).items()} for k in P.of_type(type_)}
    seen = _seen_all if (bp.brush_even_through if even else bp.brush_tip_through) else cache['occ'].seen
    changed = (DN.paintEvenMask if even else DN.paintTipMask)(P, cache['locks'], sel.items, m, how, amt, f32(bp.brush_even_strength if even else bp.brush_tip_strength),
                                                                op.radius_px(context), f32(bp.brush_hardness), screen, seen, mask_points)
    if changed:
        cache['tips'].update(k.id for k in P.of_type(type_) if {c: list(W) for c, W in (k.mask or {}).items()} != before.get(k.id))
    return changed


def _shell_walls(root, P):
    """the walls' A / B mask points of the Proxy shell brush (SHELL_WALL, 9826): kept with this parse of the project
    (session.state: a new one after an undo, as the walls' curves)"""
    return session.state(root, P).setdefault('shell_walls', {})


def _paint_shell(op, context, root, P, sel, project, m, how, amt, bp, lasso=None):
    """lot 1.3b F8: a dab of the Proxy shell brush (paintShellMask 9852 of 1.0.3) or its lasso (shellLasso 9837) over
    the locks of the row tables, a point painted only where pick.Occluder.seen_shell says it is seen (unless painting
    through or erasing)"""
    from ..core import shellpaint as SP
    cache = op.stroke['cache']
    if 'occ' not in cache:
        occ = getattr(op, 'occ', None)
        if occ is not None and occ.P is P:
            cache['locks'] = op.locks
        else:
            with live.as_they_are(root, P):
                occ = pick.Occluder(context, root, P, project)
                T = live.row_tables(root, P)
            cache['locks'] = [e['L'] for e in T.LOCK_CACHE.values()] if T is not None and T.LOCK_CACHE else []
        occ.aim(context, project)
        cache['occ'] = occ
        cache['tips'] = set()
        cache['screen'] = occ.screen
    sc = cache.setdefault('screen', {})

    def screen(p):
        s = sc.get(id(p))
        if s is None or s[0] is not p:
            s = sc[id(p)] = (p, project(p))
        return s[1]
    occ = cache['occ']
    strength = f32(bp.brush_shell_strength); through = bool(bp.brush_shell_through)
    if lasso is not None:
        return SP.shellLasso(P, cache['locks'], sel.items, lasso, how == 'lasso_erase', strength, through, op.radius_px(context), f32(bp.brush_hardness), screen, occ.seen_shell, _shell_walls(root, P), mask_points)
    return SP.paintShellMask(P, cache['locks'], sel.items, m, how, amt, strength, through, op.radius_px(context), f32(bp.brush_hardness), screen, occ.seen_shell, _shell_walls(root, P),
                             pts_of=mask_points)


def _end_shell(op, context, root, P, stroke):
    """the release: a shell being painted shapes no loop until converted — nothing to rebuild (the preview follows the mask)"""


def _end_tip(op, context, root, P, stroke):
    """the release (6002): S.surfDirty on the painted Densities' (Even loops') locks; _end_stroke rebuilds them"""
    from ..core import groups as G
    ids = []
    for kid in stroke['cache'].get('tips', ()):
        k = P.items.get(kid); g = P.items.get(k.parent) if k is not None else None
        if g is not None:
            ids += [c.id for c in G.curvesIn(P, g)]
    if ids:
        live.touch(root, ids)


# ---- 4.9: the anchor brush (core/anchorbrush.py) ----

ANCHOR_HELP = '\n'.join(('LMB drag: the anchors under the circle follow, softer towards its rim.',
                         'Shift + LMB drag: smooth them.',
                         'Ctrl + LMB drag: inflate the lock. Ctrl + Alt + LMB drag: shrink it.',
                         'With curves or a NURBS disc selected, only their anchors.',
                         '[ ] or F: the radius. Shift + F: the hardness. Ctrl + RMB drag: both.',
                         'Esc: back to Select.'))


def anchor_brush_rows(context):
    """the Brush's panel (9004-9011): Screen / Surface, Radius, Hardness"""
    from .tool import GAP, align_fields, enum, field, fitted
    return align_fields([[fitted(context, 'Mode', enum('brush_anchor_mode', ''))], [GAP],
                         [field('Radius', ('prop', 'brush_radius', ''))], [field('Hardness', ('prop', 'brush_hardness', ''))]])


def _arm(ctx):
    """the sub-tool is Brush with no session on this view (an undo brought it back, a file opened with it, the tool or Object
    Mode came back, the sub-tool was set by the header's own buttons): one starts after this draw. A draw cannot start a
    modal, a timer can, with this area in its context"""
    hm = ctx.scene.hairmesh
    kind = armed_kind(hm)
    if kind is None or STATE.get('armed') is not None or STATE.get('arm_failed') or ctx.window is None or ctx.mode != 'OBJECT':
        return
    from . import tool
    if not tool.is_active(ctx) or not owner.visible(ctx) or session.find_root(ctx) is None:
        return
    STATE['armed'] = (ctx.window.as_pointer(), ctx.area.as_pointer(), kind)
    bpy.app.timers.register(_start_armed, first_interval=0.0)


def armed_kind(hm):
    """the session a sub-tool keeps on by itself: the anchor brush with Brush, the Lock width with the Draw's Lock mode
    (1.1f: the circle shows as soon as the mode is chosen, 11366), else None"""
    if hm.subtool == 'BRUSH':
        return 'ANCHOR'
    if hm.subtool == 'DRAW' and hm.draw_mode == 'LOCK':
        return 'LOCK'
    return None


def _start_armed():
    armed = STATE.pop('armed', None)
    if armed is None or STATE.get('op') is not None:
        return None
    try:
        in_viewport(armed[0], armed[1], lambda: bpy.ops.hairmesh.brush('INVOKE_DEFAULT', kind=armed[2]))
    except Exception:                                               # (a timer must never raise, and no redraw tries again)
        errorlog.record('timer: brush armed')
        traceback.print_exc()
        STATE['arm_failed'] = True
    return None


def follow_subtool(context):
    """the sub-tool was just chosen: the anchor brush on with it, here and not at the next draw (a button of the D: the
    session has to know that pop-up), off with any other. Its keys and buttons call this"""
    op = STATE.get('op')
    kind = armed_kind(context.scene.hairmesh)
    if op is not None and op.kind in ('ANCHOR', 'LOCK') and op.kind != kind:
        stop(context)
        op = None
    if op is not None and op.kind == 'RIB' and context.scene.hairmesh.subtool == 'DRAW':
        stop(context)                                               # (ribBrushOn 6916: never in the Draw)
        op = None
    if kind is None:
        return
    from . import tool
    if (op is None or op.kind != kind) and tool.is_active(context) and context.area is not None and context.area.type == 'VIEW_3D' and session.find_root(context) is not None:
        bpy.ops.hairmesh.brush('INVOKE_DEFAULT', kind=kind)


def _warm_anchor(op, context):
    """Surface: what the press reads ready before it, the walls' arrays, the head's and the crowns' (a first press paid
    them, ~40 ms on the example; a Ctrl+Z parsed another model, and the next one paid them again)"""
    root = bpy.data.objects.get(op.root_name)
    if root is None or props(context).brush_anchor_mode != 'SURFACE':
        return
    P = session.get_project(root)
    key = (id(P), P.gen, P.rev, live.revision(root))
    if key != op.warm_key:
        pick.warm_hits(context, root, P)
        op.warm_key = key


def _brush_view(context, root, P, project, sel):
    """the BrushView of a 3D View (6081-6090, 5656): the model's space, the region's pixels. The view stays through a
    stroke: what reads it is made once; `hit` sees the walls as the press found them (the root is held: Surface + Shift
    asks at every move; the original's frame loop had rebuilt them, ours does at the release)"""
    from .pick import model_ray
    region = context.region; rv3d = context.region_data
    cam_dir, cam_pos, tan_half, ortho = view_frame(root, rv3d)
    discs = [g for g in P.guides() if g.kind == 'disc' and edit.isVisible(P, g) and g.id in _shown_guides(P, sel)]
    shown_curves = None
    st_ = session.state(root, P)

    def hit(m):
        kept = st_.get('wall_soup')
        if kept is not None:
            st_['wall_soup'] = ((P.gen, P.rev, live.revision(root)), kept[1])   # (see above: wall_soup would gather the arrays again after every move)
        ray = model_ray(root, region, rv3d, m)
        p = pick.brush_hit(context, root, P, ray, discs)
        return (p, p.distanceTo(cam_pos)) if p is not None else None

    def near(m, r):
        nonlocal shown_curves
        if shown_curves is None:
            shown_curves = [x for x in P.curves() if x.id in view.shown]
        x, y = m
        for c_ in shown_curves:
            b = pick.screen_box(c_, project)
            if b is not None and b[0] - r <= x <= b[2] + r and b[1] - r <= y <= b[3] + r:
                yield from c_.samples

    view = AB.BrushView(project, lambda m: model_ray(root, region, rv3d, m), cam_dir, cam_pos, region.height, tan_half, ortho, hit, near)
    return view


def view_frame(root, rv3d):
    """(cam_dir, cam_pos, tan_half, ortho) of a 3D View in the model's space, what worldPerPixelAt (8923) reads: the
    camera's direction and place, tan of half the vertical field of view (perspective) or the view's height in model
    units (orthographic)"""
    from .coords import from_blender
    from .pick import model_cam
    cam_dir, _piv = model_cam(root, rv3d)
    c = root.matrix_world.inverted() @ rv3d.view_matrix.inverted().translation
    cam_pos = AB.V3(*from_blender(c.x, c.y, c.z))
    m11 = rv3d.window_matrix[1][1]
    ortho = None; tan_half = None
    if rv3d.is_perspective:
        tan_half = 1 / m11
    else:
        ortho = 2 / m11 / (sum(root.matrix_world.to_scale()) / 3)
    return cam_dir, cam_pos, tan_half, ortho


def _shown_guides(P, sel):
    return {g.id for g in G.shownGuides(P, *G.shownCurves(P, sel.items, sel.anchors)[1:])}


def _paint_anchor(op, context, root, P, sel, project, m, how, amt, bp):
    """the press and the moves of a stroke (6123-6143, 5938-5953): on the anchors and in memory alone; the draw handler
    resamples the dirty curves it draws, and the release (_end_stroke) saves, rebuilds the walls and pushes the undo step"""
    cache = op.stroke['cache']
    st = cache.get('st')
    if st is None:
        CM.rebuild_dirty(P)
        mode = AB.SURFACE if bp.brush_anchor_mode == 'SURFACE' else AB.SCREEN
        if mode == AB.SURFACE:
            pick.wall_soup(root, P)
        live.hold(root.name)                                        # (nothing rebuilds the locks until the release: a redraw that reads the walls keeps them as they are)
        shown = AB.brushVisible(P, sel.items, sel.anchors)
        hair = {c.id for c in G.shownCurves(P, sel.items, sel.anchors)[0]}
        view = cache['view'] = _brush_view(context, root, P, project, sel)
        view.shown = shown
        anchors = AB.brushAnchors(P, sel.items, edit.anchorList(P, sel.items, sel.anchors, shown=hair))
        cache['st'] = st = AB.startStroke(P, view, m, how, op.radius_px(context), f32(bp.brush_hardness), mode, anchors, shown, P.S.scale, op.ui)
        cache['mode'] = mode
        if st.type == 'inflate' and not st.cap:
            live.notify(context, AB.NO_LOCK)
        changed = st.moved
    else:
        changed = AB.moveStroke(P, cache['view'], m, st)
    if changed:
        live._drag_sync(root.name)                                  # (the frame's sync: a symmetric crown, the anchors attached to a moved connector or to a curve)
    return changed


def _end_anchor(op, context, root, P, stroke):
    """the release (6001-6002): nothing to mark, the curves resampled count as changed (live.row_tables)"""
    P.settings.brushMode = stroke['cache'].get('mode', P.settings.brushMode)
    CM.rebuild_dirty(P)


# ---- 1.1f: the ribbons' brushes (paintRib 6951) ----

def rib_op(kind, shift, ctrl, alt):
    """the press's operation (5765, 7552): Offset as Thickness (Ctrl inverts, Ctrl+Alt erases), Extrude and Glue as the
    mask (Ctrl erases); Shift smooths"""
    return BR.weightOp('thick' if kind == 'OFF' else 'mask', shift, ctrl, alt)


def rib_brush(bp):
    """S.ribBrush as core/rib.paintRib reads it"""
    return {'kind': RIB_KIND_OF[bp.brush_rib_kind], 'strength': f32(bp.brush_rib_strength), 'intensity': f32(bp.brush_rib_intensity)}


def _paint_rib(op, context, root, P, sel, project, m, how, amt, bp):
    """a dab on the selected flat locks' weights, in memory: their colours on the ribbons at once (where the live mesh
    has its rings), the shape when the cursor pauses (live.schedule), the text and the undo step at the release"""
    cache = op.stroke['cache']
    if 'live' not in cache:
        cache['live'] = {gid: ob.name for gid, ob in live.live_objects(root).items()}
    changed = RB.paintRib(P, sel.items, sel.anchors, m, how, amt, rib_brush(bp), op.radius_px(context), f32(bp.brush_hardness), project)
    if changed:
        cols = live.rib_colors(root, P)
        live.paint_tubes(cache['live'], P, {c.id: cols[c.id] for c in RB.ribCurvesSel(P, sel.items, sel.anchors) if c.id in cols})
    return changed


def _end_rib(op, context, root, P, stroke):
    pass                                                            # (the locks are ribDirty: live.update rebuilds their ribbons)


PAINTERS = {'WEIGHT': _paint_weight, 'TIP': _paint_tip, 'EVEN': _paint_tip, 'SHELL': _paint_shell, 'ANCHOR': _paint_anchor, 'RIB': _paint_rib}
END = {'WEIGHT': _end_weight, 'TIP': _end_tip, 'EVEN': _end_tip, 'SHELL': _end_shell, 'ANCHOR': _end_anchor, 'RIB': _end_rib}


# ---------------- drawing ----------------

HANDLERS_DRAWN = ('brush_px', 'brush_tips')                         # (blender/state.py: the circle, POST_PIXEL; the masks and the shells, POST_VIEW)


def ensure_handlers():
    from . import state
    if not state.has('brush_px'):
        state.add('brush_px', bpy.types.SpaceView3D, draw_circle, (), 'WINDOW', 'POST_PIXEL')
    if not state.has('brush_tips'):
        state.add('brush_tips', bpy.types.SpaceView3D, draw_tips, (), 'WINDOW', 'POST_VIEW')


def remove_handlers():
    from . import state
    for name in HANDLERS_DRAWN:
        state.remove(name)


CIRCLE_PX = 1.5                                                     # the brush's circles (at 100 %: pick.line_scale)


def circle_points(x, y, r, n=48):
    """pure: a closed loop of n + 1 points around (x, y)"""
    return [(x + r * math.cos(2 * math.pi * j / n), y + r * math.sin(2 * math.pi * j / n)) for j in range(n + 1)]


def draw_circle():
    op = STATE.get('op')
    ctx = bpy.context
    if op is None and ctx.area is not None:
        _arm(ctx)
    if op is None or ctx.area is None or ctx.area != op.area or not pointer.shows('brush'):
        return                                                      # (shows: one circle on the screen, the modal's on top)
    import gpu
    from .draw import polyline2d
    bp = props(ctx)
    if op.adjust is not None and op.adjust['what'] not in ('drag', 'lock_drag'):
        x, y = op.adjust['centre']
    elif op.mouse is not None:
        x, y = op.mouse
    else:
        return
    r = op.radius_px(ctx)
    w = CIRCLE_PX * pick.line_scale(ctx)
    gpu.state.blend_set('ALPHA')
    lasso = op.stroke.get('lasso') if op.stroke is not None else None
    if lasso is not None:                                           # (8533: the outline, magenta — red erasing; the circle hidden)
        col = (1.0, 0.54, 0.54, 0.95) if op.stroke['op'] == 'lasso_erase' else (1.0, 0.44, 0.86, 0.95)
        polyline2d(ctx.region, [*lasso, (x, y), lasso[0]], col, w)
        gpu.state.blend_set('NONE')
        return
    painting = op.stroke is not None
    polyline2d(ctx.region, circle_points(x, y, r), (1.0, 1.0, 1.0, 0.95 if painting else 0.75), w)
    if op.kind != 'LOCK':                                           # (the Lock's circle is its width alone: no hardness, 7998)
        polyline2d(ctx.region, circle_points(x, y, max(2.0, r * bp.brush_hardness)), (1.0, 1.0, 1.0, 0.35), w)   # (the inner circle: full strength, 6155)
    what = op.adjust['what'] if op.adjust is not None else None
    if what == 'radius':
        polyline2d(ctx.region, circle_points(x, y, op.adjust['r0'] * op.ui), (1.0, 1.0, 1.0, 0.5), max(1.0, w / 2))   # (Blender's thin ring: where the value started)
    elif what == 'lock_radial':
        assert op.adjust is not None                                # (what came from it)
        polyline2d(ctx.region, circle_points(x, y, LD.half(op.adjust['w0']) * op.ui), (1.0, 1.0, 1.0, 0.5), max(1.0, w / 2))
    elif what == 'hardness':
        import blf
        text = f'{round(bp.brush_hardness * 100)}%'
        blf.size(0, 18 * op.ui); blf.color(0, 1.0, 1.0, 1.0, 0.95)
        tw, th = blf.dimensions(0, text)
        blf.position(0, x - tw / 2, y - th / 2, 0); blf.draw(0, text)
    gpu.state.blend_set('NONE')


def _srgb(c):
    return [(12.92 * v if v <= 0.0031308 else 1.055 * math.pow(v, 1 / 2.4) - 0.055) for v in c]


TIPV = ((0x7a / 255, 0x30 / 255, 0x06 / 255), (0xff / 255, 0xe0 / 255, 0x4a / 255))   # TIPV (9464): dark orange (weak) … yellow (full), as sRGB
EVENV = ((0x0b / 255, 0x4d / 255, 0x4a / 255), (0x8d / 255, 0xff / 255, 0x9c / 255))   # EVENV (9467 of 1.0.3): dark teal (weak) … light green (full)
_tip_cache = {}                                                     # 'key' -> (key, batch)


def _lin(c):
    return [v / 12.92 if v <= 0.04045 else math.pow((v + 0.055) / 1.055, 2.4) for v in c]


def tips_shown(context, P):
    """updateTipViz (9468 of 1.0.3): the selected Density and Even loops items, else all of one kind while its brush runs
    (the original also on its Modifiers' Density / Even tab; here the tab stays in the preferences with the D closed: the
    lines would never go away)"""
    sel = select.load(context.scene.hairmesh)
    ks = [P.items[i] for i in sel.items if i in P.items and P.items[i].type in ('tip', 'even')]
    if ks:
        return ks
    if running('TIP') is not None:
        return list(P.of_type('tip'))
    if running('EVEN') is not None:
        return list(P.of_type('even'))
    return []


def tips_drawn(context, P):
    """what draw_tips draws: tips_shown, nothing while a conversion is pending (the Convert preview shows the meshes alone;
    a cancel brings them back)"""
    return [] if P.conv else tips_shown(context, P)


def tip_segments(P, ks):
    """the painted mask of the Density / Even loops items along their curves (updateTipViz 9468 of 1.0.3): segments where
    a weight is above 0.02, colored dark orange (weak) … yellow (full), an Even loops dark teal … light green — lerped in
    three.js's linear space, given as sRGB"""
    from ..core.density import MASK_N
    from ..core.edit import isVisible
    seg = []; col = []
    for k in ks:
        CV = EVENV if k.type == 'even' else TIPV
        lo = _lin(CV[0]); hi = _lin(CV[1])
        for cid, W in (k.mask or {}).items():
            c = P.items.get(cid)
            if c is None or c.arc is None or len(c.samples) < 2 or not isVisible(P, c):
                continue
            prev = None; pw = 0
            pts = mask_points(c)
            for i in range(MASK_N):
                p = pts[i]; w = W[i] or 0
                if prev is not None and (w > 0.02 or pw > 0.02):
                    seg += [prev, p]
                    col += [_srgb([lo[j] + (hi[j] - lo[j]) * pw for j in range(3)]), _srgb([lo[j] + (hi[j] - lo[j]) * w for j in range(3)])]
                prev = p; pw = w
    return seg, col


def draw_tips():
    """the Density and Even loops preview (updateTipViz 9468): the painted masks along the curves, depth-tested, over the
    curves; then the Proxy shells' (updateShellViz 10895 of 1.0.3: draw_shells)"""
    ctx = bpy.context
    if not owner.visible(ctx) or ctx.region_data is None:
        return
    root = session.find_root(ctx)
    if root is None:
        return
    try:
        P = session.get_project(root)
    except Exception:
        return
    if P.of_type('shell'):
        draw_shells(ctx, root, P)
    if not P.of_type('tip') and not P.of_type('even'):
        return
    ks = tips_drawn(ctx, P)
    if not ks:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader
    from mathutils import Vector
    from .coords import to_blender
    from .draw import offset_projection
    key = (root.name, tuple(root.matrix_world.col[3]), tuple((k.id, k.visible, tuple((c, tuple(W)) for c, W in (k.mask or {}).items())) for k in ks),
           tuple((c.id, c.sample_key if c.sample_key is not None else id(c.samples)) for k in ks for c in (P.items.get(i) for i in (k.mask or {})) if c is not None))
    c = _tip_cache.get('k')
    if c is None or c[0] != key:
        seg, col = tip_segments(P, ks)
        M = root.matrix_world
        batch = None
        if seg:
            sh = gpu.shader.from_builtin('POLYLINE_SMOOTH_COLOR')
            batch = batch_for_shader(sh, 'LINES', {'pos': [tuple(M @ Vector(to_blender(p))) for p in seg], 'color': [(*rgb, 1.0) for rgb in col]})
        c = (key, batch); _tip_cache['k'] = c
    if c[1] is None:
        return
    sh = gpu.shader.from_builtin('POLYLINE_SMOOTH_COLOR')
    sh.bind()
    sh.uniform_float('viewportSize', (ctx.region.width, ctx.region.height))
    sh.uniform_float('lineWidth', 4.0 * pick.line_scale(ctx))
    gpu.state.blend_set('ALPHA'); gpu.state.depth_test_set('LESS_EQUAL'); gpu.state.depth_mask_set(False)
    gpu.matrix.push_projection()
    try:
        gpu.matrix.load_projection_matrix(offset_projection(gpu.matrix.get_projection_matrix(), ctx.region_data, 2.0))
        c[1].draw(sh)
    finally:
        gpu.matrix.pop_projection()
        gpu.state.depth_test_set('NONE'); gpu.state.blend_set('NONE')


SHV = ((0x0b / 255, 0x3a / 255, 0x46 / 255), (0x6f / 255, 0xe6 / 255, 0xff / 255))   # SHV (10885 of 1.0.3): the stocking's rings, dark … cyan
SHM = ((0x4a / 255, 0x0a / 255, 0x3c / 255), (0xff / 255, 0x3f / 255, 0xd2 / 255))   # SHM (10889): the mask being painted, dark … magenta
SHELL_SKIN = (0x5f / 255, 0xd8 / 255, 0xf0 / 255, 0.22)              # shellSurfObj (10891): a see-through skin
_shell_cache = {}                                                   # 'k' -> (key, batches)


def shells_shown(context, P):
    """updateShellViz (10896): the selected Proxy shells, else all of them while the Shell brush runs (the original also on
    its Modifiers' Shell tab: the tab stays in the preferences here, as tips_shown says)"""
    if P.conv:
        return []
    sel = select.load(context.scene.hairmesh)
    ks = [P.items[i] for i in sel.items if i in P.items and P.items[i].type == 'shell']
    if ks:
        return ks
    if running('SHELL') is not None:
        return list(P.of_type('shell'))
    return []


def shell_segments(P, ks, rt, walls):
    """what updateShellViz (10895 of 1.0.3) draws, as sRGB: (mask_seg, mask_col) — a shell being painted, its mask along
    the curves and its walls hatched across, magenta; (ring_seg, ring_col) — a converted one, its rings and a few lines
    along it, cyan; skin — its surface (triangles, the points of k._surf). rt: the row build (LOCK_CACHE, SHELL_VIZ),
    walls: the brush's wall points (SHELL_WALL)"""
    from ..core import shellpaint as SP
    from ..core.density import MASK_N, shellsOf
    from ..core.edit import isVisible
    from ..core.shell import SHELL_SIDES
    from ..core.js import truthy
    mlo, mhi = _lin(SHM[0]), _lin(SHM[1]); vlo, vhi = _lin(SHV[0]), _lin(SHV[1])

    def mix(lo, hi, w):
        return _srgb([lo[j] + (hi[j] - lo[j]) * w for j in range(3)])
    mseg = []; mcol = []; seg = []; col = []; skin = []
    locks = [e['L'] for e in rt.LOCK_CACHE.values()] if rt is not None and rt.LOCK_CACHE else []
    viz = getattr(rt, 'SHELL_VIZ', {}) if rt is not None else {}
    for k in ks:
        if k.visible is False:
            continue
        if not truthy(getattr(k, 'baked', None)):
            for cid, W in (k.mask or {}).items():
                c = P.items.get(cid)
                if c is None or c.arc is None or len(c.samples) < 2 or not isVisible(P, c):
                    continue
                prev = None; pw = 0; pts = mask_points(c)
                for i in range(MASK_N):
                    p = pts[i]; w = W[i] or 0
                    if prev is not None and (w > 0.02 or pw > 0.02):
                        mseg += [prev, p]; mcol += [mix(mlo, mhi, pw), mix(mlo, mhi, w)]
                    prev = p; pw = w
            M = k.mask or {}
            for L in locks:                                         # (the painted walls: hatched across, between their two curves)
                if not any(x is k for x in shellsOf(P, L)):
                    continue
                for sf in SP.shellWalls(P, L):
                    A = P.items.get(sf.a); B = P.items.get(sf.b); WA = M.get(sf.a); WB = M.get(sf.b)
                    if (not A or not B or (not WA and not WB) or A.arc is None or B.arc is None or len(A.samples) < 2 or len(B.samples) < 2
                            or not isVisible(P, A) or not isVisible(P, B)):
                        continue
                    e = SP.shellWallPts(sf, A, B, walls)
                    for i in range(0, MASK_N, 2):
                        w = (((WA[i] or 0) if WA else 0) + ((WB[e['jb'][i]] or 0) if WB else 0)) / 2
                        if w > 0.02:
                            mseg += [e['pa'][i], e['pb'][e['jb'][i]]]; mcol += [mix(mlo, mhi, w)] * 2
            continue
        v = viz.get(k.id)
        if v is None:
            continue
        for w, pts in v['rings']:
            for j in range(len(pts)):
                seg += [pts[j], pts[(j + 1) % len(pts)]]; col += [mix(vlo, vhi, w)] * 2
        sf = v['surf']; n = SHELL_SIDES
        for q, pts in enumerate(sf):
            if q:
                prev = sf[q - 1]
                for j in range(n):
                    a, b, c, d = prev[j], prev[(j + 1) % n], pts[(j + 1) % n], pts[j]
                    skin += [a, b, c, a, c, d]
            if q and (q % 3 == 0 or q == len(sf) - 1):              # (a few lines along it)
                pr = sf[max(0, q - 3)]
                for j in range(0, n, 2):
                    seg += [pr[j], pts[j]]; col += [mix(vlo, vhi, 0.35)] * 2
    return mseg, mcol, seg, col, skin


SKIN_GROUP_PULL = 1.0                                               # (polygon offset units: the wire overlay of the live walls and of the
                                                                    # converted meshes is drawn pulled about this much, and writes depth)
_skin_gpu: dict[str, Any] = {'off': {}, 'own': {}}                                  # 'skin' / 'depth': shaders (None: unavailable); 'off': (w, h) -> GPUOffScreen; 'own': gid -> (key, batches)


def _skin_shaders():
    """(depth, skin) or None. depth: an object's depth (gl_FragCoord.z) written as colour, into an offscreen. skin: the
    see-through skin, its depth the nearer of its own and its group's in that offscreen (gl_FragDepth): the viewport's
    depth test then passes wherever the skin is in front of everything or its own group is the surface in front, and
    anything else in front of the group (another lock, the head, an object of the user) still hides it. The colour is
    given linear: UNIFORM_COLOR turns its sRGB into the viewport's linear space, and a shader of ours cannot call that"""
    if bpy.app.background:                                          # (no GPU in background mode: the tests' mocked gpu takes the plain path)
        return None
    if 'skin' in _skin_gpu:
        return _skin_gpu['skin']
    import gpu
    try:
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', 'ModelViewProjectionMatrix')
        info.vertex_in(0, 'VEC3', 'pos')
        info.fragment_out(0, 'VEC4', 'FragColor')
        info.vertex_source('void main() { gl_Position = ModelViewProjectionMatrix * vec4(pos, 1.0); }')
        info.fragment_source('void main() { FragColor = vec4(gl_FragCoord.z, 0.0, 0.0, 1.0); }')
        depth = gpu.shader.create_from_info(info)
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', 'ModelViewProjectionMatrix')
        info.push_constant('VEC4', 'color')
        info.push_constant('VEC2', 'origin')
        info.sampler(0, 'FLOAT_2D', 'own')
        info.vertex_in(0, 'VEC3', 'pos')
        info.fragment_out(0, 'VEC4', 'FragColor')
        info.depth_write('ANY')
        info.vertex_source('void main() { gl_Position = ModelViewProjectionMatrix * vec4(pos, 1.0); }')
        info.fragment_source('void main() {\n'
                             '  float o = texelFetch(own, ivec2(gl_FragCoord.xy - origin), 0).r;\n'
                             '  gl_FragDepth = min(gl_FragCoord.z, o);\n'
                             '  FragColor = color;\n'
                             '}')
        _skin_gpu['skin'] = (depth, gpu.shader.create_from_info(info))
    except Exception:                                               # (no such shader on this GPU: the skin as before, depth-tested only)
        from . import errorlog
        errorlog.record('brush._skin_shaders')
        _skin_gpu['skin'] = None
    return _skin_gpu['skin']


RING_VS = """
void main() {
  vec4 pa = ModelViewProjectionMatrix * vec4(a, 1.0);
  vec4 pb = ModelViewProjectionMatrix * vec4(b, 1.0);
  col_v = color; side_v = corner.y;
  const float NEAR = 1e-5;
  if (pa.w < NEAR && pb.w < NEAR) { gl_Position = vec4(0.0, 0.0, 2.0, 1.0); return; }
  if (pa.w < NEAR) { pa = mix(pa, pb, (NEAR - pa.w) / (pb.w - pa.w)); }
  if (pb.w < NEAR) { pb = mix(pb, pa, (NEAR - pb.w) / (pa.w - pb.w)); }
  vec2 half_px = viewportSize * 0.5;
  vec2 d = (pb.xy / pb.w - pa.xy / pa.w) * half_px;
  float l = length(d);
  vec2 n = l > 1e-6 ? vec2(-d.y, d.x) / l : vec2(0.0);
  vec4 p = corner.x < 0.5 ? pa : pb;
  p.xy += n * corner.y * (lineWidth * 0.5 + 1.0) / half_px * p.w;
  gl_Position = p;
}
"""
RING_FS = """
void main() {
  float o = texelFetch(own, ivec2(gl_FragCoord.xy - origin), 0).r;
  gl_FragDepth = min(gl_FragCoord.z, o);
  float edge = (lineWidth * 0.5 + 1.0) * (1.0 - abs(side_v));
  FragColor = vec4(col_v.rgb, col_v.a * clamp(edge, 0.0, 1.0));
}
"""
RING_CORNERS = ((0.0, -1.0), (0.0, 1.0), (1.0, 1.0), (0.0, -1.0), (1.0, 1.0), (1.0, -1.0))


def _ring_shader():
    """the shell's rings and lines by the skin's rule (lot 1.4c, item 3): a line `lineWidth` px wide, each segment two
    triangles spread across the screen in the vertex shader (cut where it passes behind the camera), its edge smoothed
    over 1 px, and its depth the nearer of its own and its group's in the skin's offscreen — over its own lock wherever
    the skin is, still hidden behind the other locks, the head and anything in front. None in background mode or where
    the shader cannot be built (the rings as before, depth-tested only). The colours are given linear (_skin_shaders)"""
    if bpy.app.background:
        return None
    if 'ring' in _skin_gpu:
        return _skin_gpu['ring']
    import gpu
    try:
        iface = gpu.types.GPUStageInterfaceInfo('hairmesh_ring_iface')
        iface.smooth('VEC4', 'col_v')
        iface.smooth('FLOAT', 'side_v')
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', 'ModelViewProjectionMatrix')
        info.push_constant('VEC2', 'viewportSize')
        info.push_constant('VEC2', 'origin')
        info.push_constant('FLOAT', 'lineWidth')
        info.sampler(0, 'FLOAT_2D', 'own')
        info.vertex_in(0, 'VEC3', 'a')
        info.vertex_in(1, 'VEC3', 'b')
        info.vertex_in(2, 'VEC2', 'corner')
        info.vertex_in(3, 'VEC4', 'color')
        info.vertex_out(iface)
        info.fragment_out(0, 'VEC4', 'FragColor')
        info.depth_write('ANY')
        info.vertex_source(RING_VS)
        info.fragment_source(RING_FS)
        _skin_gpu['ring'] = gpu.shader.create_from_info(info)
    except Exception:
        from . import errorlog
        errorlog.record('brush._ring_shader')
        _skin_gpu['ring'] = None
    return _skin_gpu['ring']


def ring_attrs(pos, col) -> dict[str, Any]:
    """the ring shader's vertices for the LINES `pos` (pairs of points) with their colours `col` (sRGB): six per
    segment, each with both ends, its corner and its colour made linear"""
    a, b, corner, color = [], [], [], []
    for i in range(0, len(pos) - 1, 2):
        p, q = pos[i], pos[i + 1]
        ca = (*_lin(col[i]), 1.0); cb = (*_lin(col[i + 1]), 1.0)
        for cx, cy in RING_CORNERS:
            a.append(p); b.append(q); corner.append((cx, cy)); color.append(ca if cx < 0.5 else cb)
    return {'a': a, 'b': b, 'corner': corner, 'color': color}


def free_skin_gpu():
    """the offscreens and the group batches (a file opened, the add-on unregistered)"""
    for off in _skin_gpu['off'].values():
        try:
            off.free()
        except Exception:
            pass
    _skin_gpu['off'].clear(); _skin_gpu['own'].clear()


def _group_objects(ctx, root, gid):
    """the objects drawn for group `gid` of this root, as surfaces in this view: its live walls and its converted
    meshes (pending or confirmed)"""
    sp = ctx.space_data
    out = []
    for o in bpy.data.objects:
        if (o.type == 'MESH' and o.get('hairmesh_group_id') == gid and o.get('hairmesh_type') in ('live', 'mesh')
                and (o.parent == root or o.get('hairmesh_root') == root.name) and o.display_type in ('SOLID', 'TEXTURED')
                and o.visible_get(viewport=sp)):
            out.append(o)
    return out


def _own_key(o, me):
    """(the vertex coordinates, float32 flat; what the depth batch of this object is kept by): its matrix, a digest of
    every coordinate and of the corners of every face (a turned edge keeps the vertices and changes the triangles: the
    review of lot 1.4b)"""
    import zlib
    import numpy as np
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get('co', co)
    lv = np.empty(len(me.loops), dtype=np.int32)
    me.loops.foreach_get('vertex_index', lv)
    return co, (o.name, me.as_pointer(), n, len(me.polygons), tuple(map(tuple, o.matrix_world)), zlib.crc32(co.tobytes()),
                zlib.crc32(lv.tobytes()))


def _own_batches(gid, obs, depth):
    """one batch per object, world space, kept while the object, its mesh and its matrix stay the same"""
    import numpy as np
    from gpu_extras.batch import batch_for_shader
    parts = []
    for o in obs:
        me = o.data
        co, k = _own_key(o, me)
        parts.append((o, me, co, k))
    key = tuple(p[3] for p in parts)
    c = _skin_gpu['own'].get(gid)
    if c is not None and c[0] == key:
        return c[1]
    out = []
    for o, me, co, _k in parts:
        tris = me.loop_triangles
        if not len(tris) and len(me.polygons) and hasattr(me, 'calc_loop_triangles'):
            me.calc_loop_triangles()
            tris = me.loop_triangles
        if not len(tris):
            continue
        idx = np.empty(len(tris) * 3, dtype=np.int32)
        tris.foreach_get('vertices', idx)
        M = np.array(o.matrix_world, dtype=np.float64)
        pts = co.reshape(-1, 3).astype(np.float64) @ M[:3, :3].T + M[:3, 3]
        out.append(batch_for_shader(depth, 'TRIS', {'pos': pts.astype(np.float32)}, indices=idx.reshape(-1, 3)))
    _skin_gpu['own'][gid] = (key, out)
    return out


def _draw_skin_over_group(ctx, root, gid, batch, mvp, mvp_own, color, shaders, rings=None, lw=1.0):
    """the skin of group `gid`'s shells: its group's depth into an offscreen first, then the skin (mvp: pulled towards
    the camera) with the shader that takes the nearer depth (the owner's decision of 23/11: the skin always over its own
    lock — its live walls and its converted mesh — and still hidden behind the other locks and the head). The group's
    depth comes out equal to the viewport's (measured in 5.1 and 5.3), but the wire overlay of those objects is drawn a
    little nearer and writes depth: mvp_own pulls the group by SKIN_GROUP_PULL, less than the skin's 2.0, since every
    unit of pull lets the skin through a neighbour lock that close in front of the group. Then its shells' rings and
    lines (`rings`: a batch of _ring_shader), by the same depth and after the skin: over it (lot 1.4c, item 3)"""
    import gpu
    depth, sk = shaders
    obs = _group_objects(ctx, root, gid)
    own = _own_batches(gid, obs, depth) if obs else []
    x, y, w, h = gpu.state.viewport_get()
    off = _skin_gpu['off'].get((w, h))
    if off is None:
        if len(_skin_gpu['off']) > 3:
            free_skin_gpu()
        off = _skin_gpu['off'][(w, h)] = gpu.types.GPUOffScreen(w, h, format='RGBA32F')
    with off.bind():
        fb = gpu.state.active_framebuffer_get()
        fb.clear(color=(1.0, 1.0, 1.0, 1.0), depth=1.0)
        if own:
            gpu.state.blend_set('NONE'); gpu.state.depth_test_set('LESS_EQUAL'); gpu.state.depth_mask_set(True)
            depth.bind(); depth.uniform_float('ModelViewProjectionMatrix', mvp_own)
            for b in own:
                b.draw(depth)
            gpu.state.depth_mask_set(False)
    gpu.state.blend_set('ALPHA'); gpu.state.depth_test_set('LESS_EQUAL')
    if batch is not None:
        sk.bind()
        sk.uniform_float('ModelViewProjectionMatrix', mvp); sk.uniform_float('color', color)
        sk.uniform_float('origin', (float(x), float(y))); sk.uniform_sampler('own', off.texture_color)
        batch.draw(sk)
    rs = _skin_gpu.get('ring')
    if rings is not None and rs is not None:
        rs.bind()
        rs.uniform_float('ModelViewProjectionMatrix', mvp); rs.uniform_float('viewportSize', (float(w), float(h)))
        rs.uniform_float('origin', (float(x), float(y))); rs.uniform_float('lineWidth', 2.0 * lw)
        rs.uniform_sampler('own', off.texture_color)
        rings.draw(rs)


def draw_shells(ctx, root, P):
    """the Proxy shells' preview (updateShellViz 10895 of 1.0.3): the mask being painted over everything (thick magenta),
    a converted shell's rings and lines (cyan) and its see-through skin, depth-tested and pulled a little towards the
    camera; the skin also over its own group (_draw_skin_over_group)"""
    ks = shells_shown(ctx, P)
    if not ks:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader
    from mathutils import Vector
    from .coords import to_blender
    from .draw import offset_projection
    rt = (session.runtime(root) or {}).get('rows')
    viz = getattr(rt, 'SHELL_VIZ', {}) if rt is not None else {}
    shaders = _skin_shaders()
    key = (root.name, tuple(root.matrix_world.col[3]), id(rt), shaders is None,
           tuple((k.id, k.visible, bool(getattr(k, 'baked', False)), id(viz.get(k.id)), tuple((c, tuple(W)) for c, W in (k.mask or {}).items())) for k in ks),
           tuple((c.id, c.sample_key if c.sample_key is not None else id(c.samples)) for k in ks for c in (P.items.get(i) for i in (k.mask or {})) if c is not None))
    c = _shell_cache.get('k')
    if c is None or c[0] != key:
        walls = _shell_walls(root, P)
        mseg, mcol, seg, col, skins, ring_of = [], [], [], [], {}, {}
        by_group = {}
        for k in ks:
            by_group.setdefault(k.parent, []).append(k)
        for gid, kg in by_group.items():                            # (each group's skin over its own group only)
            m1, m2, s1, s2, sk = shell_segments(P, kg, rt, walls)
            mseg += m1; mcol += m2; seg += s1; col += s2
            if sk:
                skins[gid] = sk
            if s1:
                ring_of[gid] = (s1, s2)
        M = root.matrix_world
        to = lambda ps: [tuple(M @ Vector(to_blender(p))) for p in ps]   # noqa: E731
        line = gpu.shader.from_builtin('POLYLINE_SMOOTH_COLOR')
        flat = shaders[1] if shaders is not None else gpu.shader.from_builtin('UNIFORM_COLOR')
        rs = _ring_shader() if shaders is not None else None        # (lot 1.4c: the rings by the skin's rule, group by group)
        b = {'mask': batch_for_shader(line, 'LINES', {'pos': to(mseg), 'color': [(*x, 1.0) for x in mcol]}) if mseg else None,
             'rings': batch_for_shader(line, 'LINES', {'pos': to(seg), 'color': [(*x, 1.0) for x in col]}) if seg and rs is None else None,
             'ring_of': {gid: batch_for_shader(rs, 'TRIS', ring_attrs(to(s1), s2)) for gid, (s1, s2) in ring_of.items()} if rs is not None else {},
             'skin': {gid: batch_for_shader(flat, 'TRIS', {'pos': to(sk)}) for gid, sk in skins.items()}}
        c = (key, b); _shell_cache['k'] = c
    skin, rings, mask, ring_of = c[1]['skin'], c[1]['rings'], c[1]['mask'], c[1]['ring_of']
    lw = pick.line_scale(ctx)
    gpu.state.blend_set('ALPHA'); gpu.state.depth_mask_set(False)
    proj = gpu.matrix.get_projection_matrix()
    gpu.matrix.push_projection()
    try:
        # (lot 1.3d: the skin and the rings lie on the lock's walls, and on its converted mesh: pulled towards the camera
        # as the masks' preview is, else they fight with the walls' depth and show in patches; still depth-tested.
        # Lot 1.4b: the skin is a tube that runs inside its lock in places, so a pull is not enough: its group's depth)
        gpu.matrix.load_projection_matrix(offset_projection(gpu.matrix.get_projection_matrix(), ctx.region_data, 2.0))
        if skin or ring_of:
            if shaders is not None:
                mv = gpu.matrix.get_model_view_matrix()
                mvp, mvp_own = gpu.matrix.get_projection_matrix() @ mv, offset_projection(proj, ctx.region_data, SKIN_GROUP_PULL) @ mv
                color = (*_lin(SHELL_SKIN[:3]), SHELL_SKIN[3])
                for gid in list(skin) + [g for g in ring_of if g not in skin]:   # (a group's rings after its skin, over it)
                    _draw_skin_over_group(ctx, root, gid, skin.get(gid), mvp, mvp_own, color, shaders, ring_of.get(gid), lw)
            else:
                flat = gpu.shader.from_builtin('UNIFORM_COLOR'); flat.bind()
                flat.uniform_float('color', (*_srgb(_lin(SHELL_SKIN[:3])), SHELL_SKIN[3]))
                gpu.state.depth_test_set('LESS_EQUAL')
                for batch in skin.values():
                    batch.draw(flat)
        line = gpu.shader.from_builtin('POLYLINE_SMOOTH_COLOR'); line.bind()
        line.uniform_float('viewportSize', (ctx.region.width, ctx.region.height))
        if rings is not None:
            line.uniform_float('lineWidth', 2.0 * lw)
            gpu.state.depth_test_set('LESS_EQUAL'); rings.draw(line)
        if mask is not None:                                        # (shellMaskObj: depthTest false — over the walls)
            line.uniform_float('lineWidth', 5.0 * lw)
            gpu.state.depth_test_set('NONE'); mask.draw(line)
    finally:
        gpu.matrix.pop_projection()
        gpu.state.depth_test_set('NONE'); gpu.state.blend_set('NONE')


CLASSES = (HairMeshBrushProps, HAIRMESH_OT_brush)


@bpy.app.handlers.persistent
def _on_load(_dummy):
    STATE['op'] = None; STATE['shade'] = None; STATE['armed'] = None; STATE['arm_failed'] = False
    pointer.reset()                                                 # (every modal with a circle ended with the file: their cancel released it already)
    free_skin_gpu()


@bpy.app.handlers.persistent
def _on_load_pre(*_args):
    hide_colors()                                                   # (a file opened without its UI keeps this very view)


@bpy.app.handlers.persistent
def _on_save_pre(*_args):
    """the .blend gets the view's Color of the owner, not the brush's"""
    s = STATE.get('shade')
    sp = _space_at(s[0]) if s is not None else None
    if sp is not None and sp.shading.color_type == 'VERTEX':
        sp.shading.color_type = s[1]
        STATE['saving'] = s[0]


@bpy.app.handlers.persistent
def _on_save_post(*_args):
    ptr = STATE.pop('saving', None)
    sp = _space_at(ptr) if ptr is not None and STATE.get('shade') is not None else None
    if sp is not None:
        sp.shading.color_type = 'VERTEX'


HANDLERS = (('load_post', _on_load), ('load_pre', _on_load_pre), ('save_pre', _on_save_pre), ('save_post', _on_save_post), ('save_post_fail', _on_save_post))


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.WindowManager.hairmesh_brush = bpy.props.PointerProperty(type=HairMeshBrushProps)
    for name, fn in HANDLERS:
        getattr(bpy.app.handlers, name).append(fn)
    ensure_handlers()


def unregister():
    STATE['op'] = None
    pointer.reset()
    hide_colors()
    remove_handlers()
    free_skin_gpu()
    for name, fn in HANDLERS:
        if fn in getattr(bpy.app.handlers, name):
            getattr(bpy.app.handlers, name).remove(fn)
    del bpy.types.WindowManager.hairmesh_brush
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
