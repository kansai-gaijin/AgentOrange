# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""G / R / S on the Hair Shapes selection (3.8c; the owner's decision of 24/10/2026 — nothing of the original: its keys are
E / R / T, the gizmo tools; 3.8d, the owner's option (a) of 28/10/2026: any selection, not only anchors).

With the Hair Shapes tool active, in Select, with anything of the Hair Shapes selected — anchors, or curves, walls, groups
(the anchors inside them, as the gizmo takes them: gizmoTargets 6576) — G moves, R turns and S scales them in a modal in
Blender's own style (not through the gizmo); with nothing of the Hair Shapes selected (or the tool off) the operators fail
their poll and G / R / S reach Blender as always (its transform of the active object). A selection that moves nothing
here (a guide line; imported meshes inside it: phase 5) keeps the key and says why in the status bar, so Blender's
objects never move by mistake; the converted meshes inside it move with it (4.0, D4.11: baked on confirm). R on one
anchor alone (with no frozen handle) would turn it about itself: it keeps the key, says so and starts no modal (lot
1.0.2, issue #1: effects.rotateActs). The modal:

  - follows the mouse from where the key was pressed: G on the plane facing the view (as the direct drag), R the angle
    about the pivot on the screen, S the ratio of the distances to the pivot on the screen;
  - X / Y / Z lock an axis, the same key again its local axis (the frame of the last anchor's curve, the gizmo's Local),
    again none; Shift+X / Y / Z lock the plane of the other two axes;
  - a typed value (digits, point, minus, Backspace) in the viewport header: G in the project's units (the model's, as
    the Loop Step), R in degrees, S a factor;
  - Ctrl: steps (5°, 0.1, a grid step of the view — a power of ten of ~20 px — for G); Shift: fine (a tenth);
  - Enter or LMB confirm (one undo step; G of a single anchor ends in the weld pie when it lands near another, as the
    direct drag and the gizmo), Esc or RMB cancel (everything back, nothing written).

The pivot of R and S is the gizmo's: the median point of the selected anchors (the original's, the last selected), or the center of the box of the items' anchors; G keeps its plane through the last selected anchor. The model changes through the gizmo's core
(edit.gizmoMatrix / gizmoStep: positions from the start, frozen handles by the increment), so G along X typed 10 is the
gizmo's arrow X moved 10 bit for bit, R about Z 30° its ring Z turned 30°, S along Y 1.5 its box Y at 1.5. The live
walls follow with the debounce of the drag (live.schedule). A non-modal form (axis, local, plane, value, delta, scale,
cancel) serves the tests and the stress test."""
import math
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty
from mathutils import Vector

from ..core import curves as CM, edit, thicken as TH
from ..core.mat4 import applyQuaternion
from ..core.selection import Selection
from ..core.vec3 import V3
from . import draw as drawmod, errorlog, live, modal_keys, owner, select, session
from .coords import f32, to_blender
from .ops_draw import NAV_EVENTS
from .ops_gizmo import ATTACH_TO, ONE_ANCHOR, SCALE_ONE_ANCHOR, MeshFollow, _Undo, attach_replay, blocked_reason, check_weld, commit_release, drag_weld_pool, find_weld, set_drag, still_why, targets   # noqa: F401 (the texts: the tests read them here)

MODAL_KEYS = ((('LMB', 'Enter'), 'Confirm'), (('RMB', 'Esc'), 'Cancel'), (('X', 'Y', 'Z'), 'Axis (Twice: Local)'), (('Shift', 'X', 'Y', 'Z'), 'Plane'),
        (('Digits',), 'Type a Value'), (('Ctrl',), 'Snap'), (('Shift',), 'Precision'))
FOLLOW_KEY = (('Alt',), 'Follow Head')                              # (lot 4.7b item 6)

AXES = (('NONE', 'None', 'No constraint: the view plane (G), the view axis (R), every axis (S)'),
        ('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', ''))
LABEL = {'translate': 'Move', 'rotate': 'Rotate', 'scale': 'Scale'}
UNITS = {'translate': '', 'rotate': '°', 'scale': '×'}
KEYS = {'X', 'Y', 'Z'}
DIGITS = {'ZERO': '0', 'ONE': '1', 'TWO': '2', 'THREE': '3', 'FOUR': '4', 'FIVE': '5', 'SIX': '6', 'SEVEN': '7', 'EIGHT': '8', 'NINE': '9',
          'NUMPAD_0': '0', 'NUMPAD_1': '1', 'NUMPAD_2': '2', 'NUMPAD_3': '3', 'NUMPAD_4': '4', 'NUMPAD_5': '5', 'NUMPAD_6': '6',
          'NUMPAD_7': '7', 'NUMPAD_8': '8', 'NUMPAD_9': '9', 'PERIOD': '.', 'NUMPAD_PERIOD': '.'}
NEED = ('Select anchors (click one, Shift+click adds, or drag a box), curves, walls or a group first: G / R / S then move, '
        "turn or scale them; with nothing of the Hair Shapes selected G / R / S stay Blender's")


def in_view(context):
    return context.area is not None and context.area.type == 'VIEW_3D'


def can_run(context, why=None):
    """the poll: anything of the Hair Shapes selected and a project; inside a 3D View also the tool active in Select — the keys reach
    Blender's own G / R / S otherwise (a keymap item whose poll fails lets the event go on). `why`: the poll's
    poll_message_set, for a greyed button"""
    say = why or (lambda _m: None)
    if not owner.visible(context) or context.mode != 'OBJECT':
        return False
    hm = context.scene.hairmesh
    if session.find_root(context) is None:
        say('No Hair Shapes project in this scene')
        return False
    if not select.has_any(hm):
        say(NEED)
        return False
    if not (select.current(context)[2]):                            # (ids of items deleted since: Blender's keys, not a message)
        say(NEED)
        return False
    if in_view(context):
        from . import tool
        if not (hm.subtool == 'SELECT' and tool.is_active(context)):
            say('G / R / S move the anchors with the Hair Shapes tool active (Shift+Alt+H), in Select (key 1)')
            return False
    return True                                                     # (a script, the tests: no key involved)


def proxy(st, mode, axis, value, plane=False):
    """the gizmo proxy after a constrained transform of `value` (ours, 3.8c): G along / R about the Blender axis
    `axis` of the drag's frame (edit.AXIS_LOCAL; the frame's own rotation is st.quat), S along it (or the two other
    axes: `plane`) — what the gizmo's arrow / ring / box give for the same axis and value. Returns (pos, quat, scale)."""
    pos = st.pos.clone(); quat = st.quat.clone(); sc = V3(1, 1, 1)
    if mode == 'translate':
        pos.addScaledVector(applyQuaternion(edit.AXIS_LOCAL[axis].clone(), st.quat), value)
    elif mode == 'rotate':
        quat = edit.gizmoRotation(st.quat, edit.AXIS_LOCAL[axis], value, 'local' if st.space == 'local' else 'world')
    else:
        if abs(value) < 0.01:                                       # (as the gizmo's box, max(0.01, …): never through 0)
            value = -0.01 if value < 0 else 0.01
        for k in ('X', 'Y', 'Z'):
            if (k != axis) == plane:
                setattr(sc, edit.AXIS_SCALE[k], value)
    return pos, quat, sc


def g_pivot(tg, mode):
    """the targets of a move (G, E of anchors) with the pivot as before the median point of R and S (the close of lot
    1.4c): on the last anchor selected — the plane the drag runs on, the line of an axis, the pixel size and the grid
    step at its depth"""
    if tg is not None and mode == 'translate' and tg.anchors and not tg.items:
        tg.pivot = tg.anchors[len(tg.anchors) - 1].pos.clone()
    return tg


def pixel_size(context, root, pivot_world):
    """the model's units per region pixel at the pivot (None when the pivot is behind the view)"""
    from bpy_extras import view3d_utils
    region, rv3d = context.region, context.region_data
    a = view3d_utils.location_3d_to_region_2d(region, rv3d, pivot_world)
    if a is None:
        return None
    p0 = view3d_utils.region_2d_to_location_3d(region, rv3d, a, pivot_world)
    p1 = view3d_utils.region_2d_to_location_3d(region, rv3d, (a[0] + 20, a[1]), pivot_world)
    w = (p1 - p0).length / 20
    s = root.matrix_world.to_scale().x or 1.0
    return w / s if w > 0 else None


def grid_step(ps):
    """a step of the view's grid at the pivot, in the model's units: the power of ten of ~20 px there"""
    return 10 ** math.ceil(math.log10(20 * ps)) if ps else 1.0


def snap(v, step):
    return round(v / step) * step if step > 0 else v


class _Transform:
    """the modal of G / R / S (one class per key, so Preferences > Keymap names them apart)"""

    if TYPE_CHECKING:                                               # (the operator's own, from bpy.types.Operator)
        report: Callable[..., Any]
    bl_options = {'REGISTER', 'UNDO'}
    mode = 'translate'
    title = None                                                    # (the header's name of the modal; None: LABEL[mode])
    free_what = 'Free'                                              # (the header's word with no constraint)

    axis: EnumProperty(name='Axis', items=AXES, default='NONE', options={'SKIP_SAVE'})
    local: BoolProperty(name='Local', description='The local axes (the frame of the last anchor\'s curve and its groups), as the gizmo\'s Local', default=False, options={'SKIP_SAVE'})
    plane: BoolProperty(name='Plane', description='Shift+axis: the two other axes (move on their plane, scale both)', default=False, options={'SKIP_SAVE'})
    value: FloatProperty(name='Value', description='Move: the distance in the project\'s units; Rotate: degrees; Scale: the factor', default=0.0, options={'SKIP_SAVE'})
    delta: FloatVectorProperty(name='Delta', description='Move without an axis: the offset in the model\'s space', size=3, default=(0.0, 0.0, 0.0), options={'SKIP_SAVE'})
    axis_vector: FloatVectorProperty(name='Axis Vector', description='Rotate without an axis: the unit axis in the model\'s space', size=3, default=(0.0, 1.0, 0.0), options={'SKIP_SAVE'})
    scale: FloatVectorProperty(name='Scale', description='Scale without an axis: the factors along the model\'s x, y, z', size=3, default=(1.0, 1.0, 1.0), options={'SKIP_SAVE'})
    cancel_: BoolProperty(name='Cancel', description='Non-modal: apply, then cancel (the modal\'s Esc: everything back, no step)', default=False, options={'HIDDEN', 'SKIP_SAVE'})
    attach_to: IntProperty(name='Attach To', description=ATTACH_TO, default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return can_run(context, cls.poll_message_set)

    @classmethod
    def description(cls, context, properties):
        if not select.has_any(context.scene.hairmesh):
            return NEED
        why = blocked_reason(context)
        if why is None and cls.mode in ('rotate', 'scale'):
            try:                                                    # (lot 1.0.2, issue #1; lot 1.4b, item 4: the tooltip says it too)
                _r, P, sel = select.current(context)
                if P is not None:
                    why = still_why(P, select.gizmo_targets(P, sel), cls.mode)
            except Exception:
                pass
        return why or cls.__doc__

    # ---- the modal ----
    def invoke(self, context, event):
        from .ops_select import View
        v = View.of(context)
        if v is None:
            return self.execute(context)
        sel = select.load(context.scene.hairmesh).prune(v.P)
        tg = g_pivot(targets(v.P, sel, self.report), self.mode)    # (none: the reason in the status bar; the key stays ours)
        if tg is None:
            return {'CANCELLED'}
        still = still_why(v.P, tg, self.mode) if self.mode in ('rotate', 'scale') else None
        if still:
            self.report({'INFO'}, still)                             # (no modal that turns or scales nothing: the reason in the status bar, the key stays ours)
            return {'CANCELLED'}
        self.view = v; self.P = v.P; self.sel = sel; self.writing = False
        self.tg = tg; self.anchors = tg.anchors
        self.undo = _Undo(v.P, tg.anchors)
        self.follow = MeshFollow(v.root, tg); self.M = None          # (4.0: the converted meshes inside follow, baked on confirm)
        from . import pick
        from .ops_draw import head_visible
        hd = v.P.head
        self.surface_ok = hd is not None and hd.visible and head_visible(v.root) and not tg.meshes   # (lot 4.7b item 6: Alt follows the head — not with converted meshes, moved whole by the matrix)
        self.surface = None; self.surface_d0 = None                # (the head's BVH at the first Alt)
        self.on_head = False                                        # (1.2.154: Drag on Head is read no more: G moves on the view plane, the roots hold to the scalp)
        from .hold import RootHold
        self.roots_keep = RootHold(context, v.root, v.P, tg.anchors) if self.mode == 'translate' else None   # (1.2.132, 1.2.154: a root moved slides over the scalp)
        from .snapping import Snapper
        self.snapper = Snapper.of(context, v, tg.anchors, self.follow.names) if self.mode == 'translate' else None   # (1.2.150: Blender's snapping)
        from .ops_gizmo import frame
        self.gz_q = frame(v.P, tg, context.scene.hairmesh.gizmo_space)[1]   # (the gizmo's own axes, when it is on: not the constraint's)
        self.cons = None                                             # (axis, local, plane) or None
        self.typed = ''
        # (the mouse in the pixels of the view's region: event.mouse_region_x itself for a key pressed over the 3D View; from
        # a button of a sheet the event's region is the panel's, and the modal's events come in the view's)
        self.m0 = Vector((event.mouse_x - v.region.x, event.mouse_y - v.region.y)); self.virt = self.m0.copy(); self.last = self.m0.copy()
        self.cam = v.cam().clone().normalize()
        self.pivot_world = v.root.matrix_world @ Vector(to_blender(tg.pivot))
        self.ps = pixel_size(context, v.root, self.pivot_world)
        self.step = grid_step(self.ps)
        self._start(context, event)
        # a move whose locks are slow to rebuild (a big sheet: every curve joined by walls is one lock) holds the root:
        # the curves follow the mouse, the walls follow the confirm (as the mouse drag, ops_select._drag_start)
        moved = set(tg.anchors)
        ids = [c.id for c in v.P.curves() if any(a in moved for a in c.anchors)]
        self.held = live.lock_cost(v.P, ids)[1] > live.EXPENSIVE
        if self.held:
            live.hold(v.root.name)
        context.window_manager.modal_handler_add(self)
        self._header(context)
        return {'RUNNING_MODAL'}

    def _unhold(self):
        if getattr(self, 'held', False):
            self.held = False
            live.hold(self.view.root.name, False)                   # (before the confirm's or the cancel's update)

    def _start(self, context, event):
        """a drag from the start (again whenever the constraint changes: from the anchors as they were — marked, so the
        curves, the drawing and the live walls follow even when the next move computes nothing)"""
        self.undo.restore()
        if hasattr(self, 'follow'):
            self.follow.reset()
        CM.markAnchorsDirty(self.P, self.anchors); self.P.rev += 1
        cons = self.cons
        space = 'local' if cons and cons[1] else 'world'
        self.st = edit.startGizmo(self.P, self.tg, self.mode, space)
        self.hit0 = self._hit_cam(self.m0)
        self.hit0p = self._hit_plane(self.m0)
        self.t0 = self._param(self.m0)
        c = self.view.project(self.st.pos)
        self.c = Vector((c[0], c[1])) if c is not None else self.m0.copy()
        if not hasattr(self, 'turn'):                                # (R: the turn so far stays when the axis changes)
            self.turn = 0.0; self.a_last = math.atan2(self.m0.y - self.c.y, self.m0.x - self.c.x)
        self.d0 = max((self.m0 - self.c).length, 1.0)
        self.result = (self.st.pos.clone(), self.st.quat.clone(), V3(1, 1, 1))
        set_drag(self.st.pos, self.gz_q, self.view.root)             # (the gizmo, when on, drawn on the proxy of this drag)

    def _ray(self, m):
        from .ops_draw import model_ray
        v = self.view
        return model_ray(v.root, v.region, v.rv3d, (m.x, m.y))

    def _dir(self, ax):
        return applyQuaternion(edit.AXIS_LOCAL[ax].clone(), self.st.quat)

    def _param(self, m):
        if not self.cons or self.cons[2] or self.mode != 'translate':
            return None
        r = self._ray(m); o = r.origin; d = r.direction; a = self._dir(self.cons[0]); p = self.st.pos
        w = o.clone().sub(p); b = a.dot(d); den = 1 - b * b
        if abs(den) < 1e-9:
            return None
        return (a.dot(w) - b * d.dot(w)) / den

    def _hit_cam(self, m):
        """the cursor on the plane facing the view through the pivot (always defined)"""
        if self.mode != 'translate':
            return None
        return edit.planeHit(self._ray(m), self.st.pos, self.cam)

    def _hit_plane(self, m):
        """the cursor on the constraint plane (Shift+axis) through the pivot; None when the view sees it edge-on (the ray
        nearly in the plane: an intersection far away, or none) — the move then follows the view plane, projected"""
        if self.mode != 'translate' or not (self.cons and self.cons[2]):
            return None
        n = self._dir(self.cons[0]); r = self._ray(m)
        if abs(r.direction.dot(n)) < 0.05:
            return None
        return edit.planeHit(r, self.st.pos, n)

    def _value(self):
        try:
            return float(self.typed) if self.typed not in ('', '-', '.', '-.') else None
        except ValueError:
            return None

    def _compute(self, event):
        st = self.st; ctrl = event.ctrl; cons = self.cons
        typed = self._value()
        axes = [cons[0]] if cons and not cons[2] else [k for k in 'XYZ' if not cons or k != cons[0]]
        if self.mode == 'translate':
            if typed is not None:
                return proxy(st, 'translate', axes[0], typed)
            # (1.2.150) Blender's snapping: the magnet, turned the other way while Ctrl is held; with nothing found (or
            # Snap To's Increment) the steps of the view's grid along the axes, as Ctrl gave before
            sn = getattr(self, 'snapper', None)
            snap_on = sn.on(ctrl) if sn is not None else ctrl
            inc = snap_on and (sn is None or 'INCREMENT' in sn.elements())
            if cons and not cons[2]:
                t = self._param(self.virt)
                if t is not None and self.t0 is not None:
                    d = t - self.t0
                elif self.ps:
                    # the axis points at the view (no line to follow on the screen): up / down moves along it, up away
                    # from the camera (as the original's axisDepthDrag, 6496)
                    d = (self.virt.y - self.m0.y) * self.ps * (1 if self._dir(cons[0]).dot(self.cam) > 0 else -1)
                else:
                    return None
                got = self._snapped(event, self._dir(cons[0]).clone().multiplyScalar(d), [self._dir(cons[0])], None, ctrl)
                if got is not None:
                    return got
                if inc:
                    d = snap(d, self.step)
                return proxy(st, 'translate', cons[0], d)
            hp = self._hit_plane(self.virt) if self.hit0p is not None else None
            if hp is not None:
                d = hp.sub(self.hit0p)
            else:
                h = self._hit_cam(self.virt)
                if h is None or self.hit0 is None:
                    return None
                d = h.sub(self.hit0)
            got = self._snapped(event, d, None, self._dir(cons[0]) if cons else None, ctrl)
            if got is not None:
                return got
            if inc or cons:
                # the offset in the frame's axes: the excluded axis taken out (a plane), each snapped (Ctrl)
                pos = st.pos.clone()
                for k in axes:
                    u = self._dir(k); x = d.dot(u)
                    pos.addScaledVector(u, snap(x, self.step) if inc else x)
                return pos, st.quat.clone(), V3(1, 1, 1)
            return st.pos.clone().add(d), st.quat.clone(), V3(1, 1, 1)
        if self.mode == 'rotate':
            ang = math.radians(typed) if typed is not None else self.turn
            if typed is None and ctrl:
                ang = math.radians(snap(math.degrees(ang), 5.0))
            if cons:
                u = self._dir(cons[0])
                sign = 1 if typed is not None or u.dot(self.cam) < 0 else -1   # (counter-clockwise on the screen = about an axis toward the viewer)
                return proxy(st, 'rotate', cons[0], ang * sign)
            q = edit.gizmoRotation(st.quat, self.cam.clone().negate(), ang, 'world')   # (the view axis, as the gizmo's view ring)
            return st.pos.clone(), q, V3(1, 1, 1)
        f = typed if typed is not None else (self.virt - self.c).length / self.d0
        if typed is None and ctrl:
            f = snap(f, 0.1)
        if abs(f) < 0.01:                                           # never through 0 (a typed "0.5" passes "0"): the frozen handles scale by increments and would never come back
            f = -0.01 if f < 0 else 0.01
        if not cons:
            return st.pos.clone(), st.quat.clone(), V3(f, f, f)
        return proxy(st, 'scale', cons[0], f, plane=cons[2])

    def _snapped(self, event, d, axes, normal, ctrl):
        """(1.2.150) the proxy where Blender's snapping puts the move `d` (model space; `axes` / `normal`: the constraint),
        or None when it snaps to nothing: a vertex, an edge or a face near the cursor (snapping.snapped; the steps of
        Increment are the caller's)"""
        sn = getattr(self, 'snapper', None)
        if sn is None:
            return None
        from .snapping import snapped
        lead = len(self.st.list) - 1 if not self.tg.items else -1
        got, t = snapped(sn, self.last.x, self.last.y, self.st.starts, d, lead, axes, normal, ctrl, increment=False)
        drawmod.snap_mark = tuple(sn.mark) if sn.mark is not None else None
        if got is d:
            return None
        return self.st.pos.clone().add(got), self.st.quat.clone(), V3(1, 1, 1)

    def _apply(self, context, event, alt=None):
        r = self._compute(event)
        if r is None:
            return
        self.result = r
        st = self.st; P = self.P
        set_drag(r[0], self.gz_q, self.view.root)
        self.M = edit.gizmoMatrix(st, *r)
        edit.gizmoStep(P, st, self.M)
        # lot 4.7b item 6 (ours): G with Alt held slides the anchors over the head, each at the distance it had when Alt
        # went down (as Blender's own snapping keys: let go, the free move again)
        alt = (event.alt if alt is None else alt) or (getattr(self, 'on_head', False) and self.cons is None and not self.typed)
        if alt and self.mode == 'translate' and getattr(self, 'surface', None) is None and getattr(self, 'surface_ok', False):
            from . import pick
            self.surface = pick.head_nearest(P)
        near = getattr(self, 'surface', None) if getattr(self, 'surface_ok', False) else None
        if self.mode == 'translate' and alt and near is not None and st.list:
            if getattr(self, 'surface_d0', None) is None:
                self.surface_d0 = edit.surfaceDists(st.list, near)
            edit.followSurface(P, st.list, self.surface_d0, near)
        else:
            self.surface_d0 = None
        if getattr(self, 'roots_keep', None) is not None:
            from .hold import aim_of
            free = self.mode == 'translate' and not alt and self.cons is None and not self.typed
            self.roots_keep.apply(P, aim_of(self.view) if free else None)   # (1.2.154: the roots back on the scalp, under their place on screen in a free move)
        if self.mode == 'translate' and not alt:
            from .ops_gizmo import slide_held
            slide_held(self.view, P, st.list)                       # (an attached end slides along its curve, or comes off)
        self.follow.show(self.M)
        edit.gizmoMoved(P, st)
        cand = None
        if self.mode == 'translate' and len(st.list) == 1:
            cand = find_weld(self.view, P, st.list[0], drag_weld_pool(self.view, P, self.sel, st.list))
        drawmod.weld_cand = cand.id if cand is not None else None
        live.schedule(self.view.root.name)
        if self.mode == 'translate':
            from .ops_gizmo import attach_preview
            attach_preview(self.view, self.view.P, [a for a, _p in self.undo.pos])   # (4.4: the connectors and the Attach dot; R / S never attach)
        context.area.tag_redraw()
        self._header(context)

    def _header(self, context):
        cons = self.cons
        what = self.free_what if not cons else f'{"Plane Not " if cons[2] else ""}{cons[0]}{" Local" if cons[1] else ""}'
        if self.typed:
            val = f'[{self.typed}{UNITS[self.mode]}]'
        else:
            pos, quat, sc = self.result
            if self.mode == 'translate':
                val = f'{pos.clone().sub(self.st.pos).length():.2f}'
            elif self.mode == 'rotate':
                val = f'{math.degrees(self.turn):.1f}°'
            else:
                val = f'{max((sc.x, sc.y, sc.z), key=lambda x: abs(x - 1)):.3f}×'
        follow = self.mode == 'translate' and getattr(self, 'surface_ok', False)
        live.header(context.area, f'Hair Shapes {self.title or LABEL[self.mode]} {what}: {val}',(*MODAL_KEYS, FOLLOW_KEY) if follow else MODAL_KEYS)

    def modal(self, context, event):
        try:
            return self._modal(context, event)
        except Exception:                                           # (an error mid-drag: everything back, no handles left on a stale proxy)
            self.cancel(context)
            try:
                live.header(context.area, None)
                self._after_error(context)
            except Exception:
                errorlog.record('transform: after an error mid-drag')
            raise

    def _modal(self, context, event):
        t, v = event.type, event.value
        if t in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            m = Vector((event.mouse_region_x, event.mouse_region_y))
            self.virt += (m - self.last) * (0.1 if event.shift else 1.0)
            self.last = m
            if self.mode == 'rotate':
                a = math.atan2(self.virt.y - self.c.y, self.virt.x - self.c.x)
                d = (a - self.a_last + math.pi) % (2 * math.pi) - math.pi
                self.turn += d; self.a_last = a
            self._apply(context, event)
            return {'RUNNING_MODAL'}
        if t in {'LEFT_CTRL', 'RIGHT_CTRL'}:
            self._apply(context, event)
            return {'RUNNING_MODAL'}
        if t in {'LEFT_ALT', 'RIGHT_ALT'} and v in {'PRESS', 'RELEASE'}:
            self._apply(context, event, alt=v == 'PRESS')           # (lot 4.7b item 6: Alt follows the head)
            return {'RUNNING_MODAL'}
        if v == 'PRESS' and t in KEYS:
            c = self.cons
            plane = event.shift
            if c and c[0] == t and c[2] == plane:
                self.cons = None if c[1] else (t, True, plane)       # the same key again: local, then none
            else:
                self.cons = (t, False, plane)
            self._start(context, event); self._apply(context, event)
            return {'RUNNING_MODAL'}
        if v == 'PRESS' and (t in DIGITS or t in {'MINUS', 'NUMPAD_MINUS', 'BACK_SPACE'}):
            if t == 'BACK_SPACE':
                self.typed = self.typed[:-1]
            elif t in {'MINUS', 'NUMPAD_MINUS'}:
                self.typed = self.typed[1:] if self.typed.startswith('-') else '-' + self.typed
            elif not (DIGITS[t] == '.' and '.' in self.typed):
                self.typed += DIGITS[t]
            self._apply(context, event)
            return {'RUNNING_MODAL'}
        if (t in {'RET', 'NUMPAD_ENTER'} and v == 'PRESS') or (t == 'LEFTMOUSE' and v == 'PRESS'):
            self._unhold()
            return self._finish(context)
        if t in {'ESC', 'RIGHTMOUSE'} and v == 'PRESS':
            self._unhold()
            return self._cancel(context)
        if t in NAV_EVENTS:
            return {'PASS_THROUGH'}
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        live.header(context.area, None)
        set_drag(None, None); drawmod.snap_mark = None
        from .ops_gizmo import attach_drag_end
        attach_drag_end()
        drawmod.snap_curve = None; drawmod.weld_cand = None
        v = self.view
        if not self.st.moved or self._still():
            return self._unmoved(context)
        self._remember()
        self.follow.bake(self.P, self.st, self.M)                   # (the gizmo's release, 4646: baked into the converted meshes)
        if self.mode == 'rotate':
            edit.rotateOwnAxes(self.P, self.st, self.result[1])     # (the gizmo's release, 4653: the items' own axes turn with them)
        self.writing = True                                         # (from here an error leaves the text as the truth: `cancel`)
        attached = None
        if self.mode == 'translate' and len(self.st.list) == 1 and len(self.sel.anchors) == 1:
            from .ops_gizmo import release_one
            a = self.st.list[0]
            attached = release_one(self.view, self.P, self.sel, self.st.list, self.report)   # (released over a curve: attached before the commit, one undo step)
            start = next((s for x, s in self.undo.pos if x is a), None)
            if attached is not None and start is not None:
                self.attach_to = attached                           # (Adjust Last Operation: the move as it ended, on the curve, and attached again)
                self.axis = 'NONE'; self.plane = False
                self.delta = a.pos.clone().sub(start).toArray()
        commit_release(context, v.root, self.P, self.follow.baked)  # one undo step
        context.area.tag_redraw()
        if self.mode == 'translate' and len(self.st.list) == 1 and len(self.sel.anchors) == 1 and attached is None:
            check_weld(self.view, self.P, self.sel, self.st.list[0])
        return {'FINISHED'}

    def _unmoved(self, context):
        """a confirm that moved nothing: nothing to write"""
        live.cancel(self.view.root.name)
        return {'CANCELLED'}

    def _drop(self, context, P, select_back=True):
        """what a cancel takes away besides the move, in memory, before the preview is redrawn (the extrude's new anchors);
        nothing here"""

    def _still(self):
        """a confirm after steps that displaced nothing (an axis key, Ctrl or a typed 0 run the step with the mouse where it
        was) counts as one that moved nothing where anchors were made for the move (`born`, the extrude): by the
        displacement asked for, exactly zero then — the anchors themselves may sit some 1e-14 away, what the frame's
        matrix and its inverse leave on a local axis. G / R / S make no anchors and write what they have"""
        return bool(getattr(self, 'born', None)) and self.result[0].equals(self.st.pos)

    def _reread(self, context, root):
        """an error once the confirm began to write: the saved text is the truth, written or not — the model read again
        from it at the next access (what the move did in memory is neither undone over a text that has it nor kept over
        one that has not)"""
        session.forget_model(root.name)
        live.cancel(root.name)

    def _after_error(self, context):
        """after an error put the model back (`cancel`), still inside the operator: the preview of the model read again"""
        if getattr(self, 'writing', False):
            live.update(context, self.view.root, commit=False)

    def _gives_up(self):
        """the non-modal form applies and then cancels (the modal's Esc)"""
        return self.cancel_

    def _remember(self):
        """the result as the non-modal properties (Adjust Last Operation redoes it through execute)"""
        pos, quat, sc = self.result; st = self.st
        c = self.cons; typed = self._value()
        self.local = bool(c and c[1])                               # (the scale factors are along the drag's frame)
        if c and typed is not None and not (self.mode == 'translate' and c[2]):
            self.axis, self.plane, self.value = c[0], c[2], typed
            return
        self.axis = 'NONE'; self.plane = False
        if self.mode == 'translate':
            self.delta = pos.clone().sub(st.pos).toArray()
        elif self.mode == 'rotate':
            d = quat.clone().multiply(st.quat.clone().invert())
            w = max(-1.0, min(1.0, d.w)); s_ = math.sqrt(max(0.0, 1 - w * w))
            self.value = math.degrees(2 * math.acos(w))
            self.axis_vector = (d.x / s_, d.y / s_, d.z / s_) if s_ > 1e-9 else (0.0, 1.0, 0.0)
        else:
            self.scale = sc.toArray()

    def _cancel(self, context):
        live.header(context.area, None)
        set_drag(None, None); drawmod.snap_mark = None
        drawmod.snap_curve = None; drawmod.weld_cand = None
        self.undo.restore(); self.follow.reset()
        CM.markAnchorsDirty(self.P, self.anchors); self.P.rev += 1
        self._drop(context, self.P)
        live.update(context, self.view.root, commit=False); context.area.tag_redraw()
        return {'CANCELLED'}

    def cancel(self, context):
        # Blender ends the modal itself (a window closed, a file loaded): the model back in memory only
        modal_keys.clear(context)
        self._unhold()
        if getattr(self, 'writing', False):                         # (the confirm failed while or after writing)
            try:
                self._reread(context, self.view.root)
            except Exception:
                errorlog.record('transform: cancel after the confirm began to write')
        else:
            try:
                self.undo.restore()
                CM.markAnchorsDirty(self.P, self.anchors); self.P.rev += 1
                live.cancel(self.view.root.name)
                self.follow.reset()
            except Exception:
                pass
            try:
                r = session.find_root(context)                      # (the selection back only in the project the modal ran in: not in a file loaded since)
                self._drop(context, self.P, select_back=r is not None and r.as_pointer() == getattr(self, 'root_ptr', None))
            except Exception:
                errorlog.record('transform: cancel')                # (never raised: Blender is ending the modal; written, so a model left apart from its text is seen)
        drawmod.snap_curve = None; drawmod.weld_cand = None; drawmod.snap_mark = None
        from .ops_gizmo import attach_drag_end
        attach_drag_end()
        set_drag(None, None)

    # ---- non-modal (tests, the stress test) ----
    def execute(self, context):
        self.writing = False
        root, P, sel = select.current(context)
        tg = g_pivot(targets(P, sel, self.report), self.mode)
        if tg is None:
            return {'CANCELLED'}
        anchors = tg.anchors
        space = 'local' if self.local else 'world'
        st = edit.startGizmo(P, tg, self.mode, space)
        undo = _Undo(P, anchors) if self._gives_up() else None
        if self.axis != 'NONE':
            v = f32(self.value)
            r = proxy(st, self.mode, self.axis, math.radians(v) if self.mode == 'rotate' else v, plane=self.plane)
        elif self.mode == 'translate':
            r = (st.pos.clone().add(V3(*(f32(x) for x in self.delta))), st.quat.clone(), V3(1, 1, 1))
        elif self.mode == 'rotate':
            r = (st.pos.clone(), edit.gizmoRotation(st.quat, V3(*(f32(x) for x in self.axis_vector)), math.radians(f32(self.value)), 'world'), V3(1, 1, 1))
        else:
            r = (st.pos.clone(), st.quat.clone(), V3(*(f32(x) for x in self.scale)))
        M = edit.gizmoMatrix(st, *r)
        edit.gizmoStep(P, st, M)
        edit.gizmoMoved(P, st)
        if undo is not None:                                        # the modal's Esc: everything back, nothing written
            undo.restore()
            CM.markAnchorsDirty(P, anchors); P.rev += 1
            self._drop(context, P)
            live.update(context, root, commit=False)
            return {'CANCELLED'}
        baked = edit.bakeMeshes(P, st, M) if st.meshes else []    # (the release, 4646)
        if self.mode == 'rotate':
            edit.rotateOwnAxes(P, st, r[1])
        if self.mode == 'translate':
            ids = attach_replay(P, anchors, self.attach_to)         # (Adjust Last Operation of a release that attached)
            if ids:
                live.touch(root, ids)
        self.writing = True
        commit_release(context, root, P, baked)
        select.redraw(context)
        return {'FINISHED'}


class HAIRMESH_OT_grab_anchors(_Transform, bpy.types.Operator):
    """Move the Hair Shapes selection — anchors, or the curves, walls and groups selected (G): follows the mouse on the view plane; X / Y / Z lock an axis (again: local), Shift+X / Y / Z a plane; type a distance; Ctrl: grid steps; Shift: fine; Enter / LMB confirm, Esc / RMB cancel"""
    bl_idname = 'hairmesh.grab_anchors'
    bl_label = 'Hair Shapes Move Selection'
    mode = 'translate'


class HAIRMESH_OT_rotate_anchors(_Transform, bpy.types.Operator):
    """Turn the Hair Shapes selection about the median point of the selected anchors, or the center of the selected items (R): the angle about it on the screen; X / Y / Z lock an axis (again: local); type degrees; Ctrl: 5° steps; Shift: fine; Enter / LMB confirm, Esc / RMB cancel"""
    bl_idname = 'hairmesh.rotate_anchors'
    bl_label = 'Hair Shapes Rotate Selection'
    mode = 'rotate'


class HAIRMESH_OT_scale_anchors(_Transform, bpy.types.Operator):
    """Scale the Hair Shapes selection about the median point of the selected anchors, or the center of the selected items (S): the distance to it on the screen; X / Y / Z one axis (again: local), Shift+X / Y / Z the two others; type a factor; Ctrl: 0.1 steps; Shift: fine; Enter / LMB confirm, Esc / RMB cancel"""
    bl_idname = 'hairmesh.scale_anchors'
    bl_label = 'Hair Shapes Scale Selection'
    mode = 'scale'


EXTRUDE_KEY_OFF = 'E extrudes with the Hair Shapes tool active (Shift+Alt+H), in Select (key 1)'


def view_region(context):
    """the 3D View's own region of the area a button of a sheet was clicked in (the N panel, the Hair Shapes Menu pop-up), or
    None outside a 3D View; with a quad view, its first"""
    a = context.area
    if a is None or a.type != 'VIEW_3D':
        return None
    return next((r for r in a.regions if r.type == 'WINDOW'), None)


def extrude_why(P, sel):
    """why E extrudes nothing with this selection (edit.extrudeTargets), or None"""
    if P is None:
        return 'No Hair Shapes project in this scene'
    return edit.extrudeTargets(P, sel.anchors)[1]


class HAIRMESH_OT_extrude_anchor(_Transform, bpy.types.Operator):
    """Extrude the curve from the selected end anchor (E): a new anchor on the first or the last anchor follows the mouse as with G; X / Y / Z lock an axis (again: local), Shift+X / Y / Z a plane; type a distance; Ctrl: grid steps; Shift: fine; Enter / LMB confirm, Esc / RMB cancel (the new anchor goes)"""
    bl_idname = 'hairmesh.extrude_anchor'
    bl_label = 'Hair Shapes Extrude Curve'
    mode = 'translate'
    title = 'Extrude Curve'

    # (ours, lot 1.2b; nothing of the original.) The selected ends get a new anchor each (edit.extrudeEnd), which becomes
    # the selection, and the G modal moves them: one undo step on confirm (commit_release), the weld pie when one lands near
    # another anchor. Esc / RMB, a confirm that moved nothing, an error or Blender ending the modal take them away again
    # (edit.extrudeUndo) and give back the selection of before, nothing written. Unlike G the key stays ours with any
    # selection: what cannot grow says why in the status bar. From the button of the anchor's sheet (the N panel, the
    # HairMesh Menu pop-up) the modal runs in the area's 3D View region: the new anchor moves by what the mouse moves from
    # the click on, as G called from a menu.

    @classmethod
    def poll(cls, context):
        if not owner.visible(context) or context.mode != 'OBJECT':
            return False
        if session.find_root(context) is None:
            cls.poll_message_set('No Hair Shapes project in this scene')
            return False
        if in_view(context):
            from . import tool
            hm = context.scene.hairmesh
            if not (hm.subtool == 'SELECT' and tool.is_active(context)):
                cls.poll_message_set(EXTRUDE_KEY_OFF)
                return False
        if wall_target(context) is not None:
            cls.poll_message_set(TH.NEED_ANCHOR)                    # (E on a wall: hairmesh.extrude_wall's; lot 1.4c, phase 2b)
            return False
        return True

    @classmethod
    def description(cls, context, properties):
        try:
            _r, P, sel = select.current(context)
            why = extrude_why(P, sel)
        except Exception:
            why = None
        return why or cls.__doc__

    def _grow(self, context, root, P, sel, picks):
        """the new anchors on the ends `picks`, the selection now (in memory: nothing written)"""
        self.sel0 = Selection(list(sel.items), list(sel.anchors)); self.root_ptr = root.as_pointer()
        self.ends_sections = edit.extrudeEndsSections(P, picks)    # (before the anchors are made: the lock as it is now)
        self.marks = {}                                             # (the Apply Symmetry marks the new anchors take off: a cancel puts them back)
        self.made = [edit.extrudeEnd(P, c, a, self.marks) for c, a, _start in picks]
        self.born = [(n, n.pos.clone()) for n in self.made]         # (where each was made: the end it came from)
        select.store(context.scene.hairmesh, Selection([], [n.id for n in self.made]))
        from . import tool
        tool.show_selection(context)                                # (from a sheet's button under a sub-tool's page: the new anchor's sheet in sight)

    def _drop(self, context, P, select_back=True):
        made = getattr(self, 'made', None)
        if not made:
            return
        self.made = None
        edit.extrudeUndo(P, made, getattr(self, 'marks', None))
        if select_back:
            select.store(context.scene.hairmesh, self.sel0)

    def _unmoved(self, context):
        return self._cancel(context)                                # (an anchor on the end it came from: a segment of length zero)

    def _said(self, r):
        """the INFO line of a lock of sections the extrude ended, once it is done"""
        if 'FINISHED' in r:
            for line in getattr(self, 'ends_sections', None) or ():
                self.report({'INFO'}, line)
        return r

    def _finish(self, context):
        return self._said(_Transform._finish(self, context))

    def _reread(self, context, root):
        _Transform._reread(self, context, root)
        made = getattr(self, 'made', None) or []
        self.made = None                                            # (the text's now, or gone with the model that had them)
        P = session.get_project(root)
        if any(n.id not in P.anchors for n in made):                # (the text was not written: the selection of before)
            select.store(context.scene.hairmesh, self.sel0)

    def _after_error(self, context):
        live.update(context, self.view.root, commit=False)          # (the drawn curve loses the anchor the model lost)

    def _gives_up(self):
        return self.cancel_ or getattr(self, 'nothing', False)

    def invoke(self, context, event):
        from .ops_select import View
        if View.of(context) is None and (region := view_region(context)) is not None:
            with context.temp_override(region=region):              # (the button of a sheet: the modal in the area's own 3D View)
                return self._begin(context, event)
        return self._begin(context, event)

    def _begin(self, context, event):
        from .ops_select import View
        v = View.of(context)
        if v is None:
            return self.execute(context)
        sel = select.load(context.scene.hairmesh).prune(v.P)
        picks, why = edit.extrudeTargets(v.P, sel.anchors)
        if why is not None:
            self.report({'INFO'}, why)                              # (no modal; the key stays ours)
            return {'CANCELLED'}
        self._grow(context, v.root, v.P, sel, picks)
        try:
            r = _Transform.invoke(self, context, event)
        except Exception:
            self._drop(context, v.P); live.update(context, v.root, commit=False)
            raise
        if 'RUNNING_MODAL' not in r:
            self._drop(context, v.P); live.update(context, v.root, commit=False)
        return r

    def execute(self, context):
        root, P, sel = select.current(context)
        why = extrude_why(P, sel)
        if why is not None:
            self.report({'INFO'}, why)
            return {'CANCELLED'}
        picks = edit.extrudeTargets(P, sel.anchors)[0]
        # (moved nothing: as the modal's click without a move. Of this run only — Adjust Last Operation runs the same
        # instance again, and the hidden `cancel_` is the caller's)
        self.nothing = (self.axis == 'NONE' and not any(self.delta)) or (self.axis != 'NONE' and self.value == 0.0)
        self._grow(context, root, P, sel, picks)
        try:
            r = _Transform.execute(self, context)
        except Exception:
            if getattr(self, 'writing', False):
                self._reread(context, root)                         # (the text was being written: the model is what it has)
            else:
                self._drop(context, P)
            live.update(context, root, commit=False)
            raise
        if 'FINISHED' not in r and getattr(self, 'made', None):
            self._drop(context, P); live.update(context, root, commit=False)
        self._said(r)
        return r


def wall_target(context):
    """the wall E thickens with the selection now (thicken.target: a wall, or the two curves of one, no anchor), or None"""
    try:
        _r, P, sel = select.current(context)
    except Exception:
        return None
    return TH.target(P, sel.items, sel.anchors) if P is not None else None


class HAIRMESH_OT_extrude_wall(_Transform, bpy.types.Operator):
    """Thicken the lock of the selected wall (E): its two curves are copied, the copies follow the mouse along the wall's normal and the walls that close the volume are made; anchors the two curves share (a pointed tip) stay shared. X / Y / Z lock an axis, Alt follows the head; Enter / LMB confirm, Esc / RMB cancel (nothing made)"""
    bl_idname = 'hairmesh.extrude_wall'
    bl_label = 'Hair Shapes Extrude Wall'
    mode = 'translate'
    title = 'Extrude Wall'
    free_what = 'Normal'

    # (ours, lot 1.4c, phase 2b, the owner's request: a flat lock's thickness in one gesture.) The wall's lock grows two
    # curves and three walls (core/thicken.py), the new anchors become the selection, and the G modal moves them: along
    # the wall's normal with no constraint, X / Y / Z an axis as G, Alt the head. One undo step on confirm; Esc / RMB, a
    # confirm that moved nothing, an error or Blender ending the modal take them all away again (thicken.undo) and give
    # back the selection of before, nothing written. E with anchors selected stays the extrude of anchors
    # (hairmesh.extrude_anchor: its poll leaves a wall to this one, and this one's needs one).

    @classmethod
    def poll(cls, context):
        if not owner.visible(context) or context.mode != 'OBJECT':
            return False
        if session.find_root(context) is None:
            cls.poll_message_set('No Hair Shapes project in this scene')
            return False
        if in_view(context):
            from . import tool
            hm = context.scene.hairmesh
            if not (hm.subtool == 'SELECT' and tool.is_active(context)):
                cls.poll_message_set(EXTRUDE_KEY_OFF)
                return False
        if wall_target(context) is None:
            cls.poll_message_set(TH.NEED)
            return False
        return True

    def _grow(self, context, root, P, sel, w):
        """the copies and the walls, the new anchors the selection now (in memory: nothing written)"""
        self.sel0 = Selection(list(sel.items), list(sel.anchors)); self.root_ptr = root.as_pointer()
        CM.rebuild_dirty(P)
        self.normal = TH.normal(P, w)
        self.made = TH.thicken(P, w)
        self.born = [(n, n.pos.clone()) for n in self.made['anchors']]
        select.store(context.scene.hairmesh, Selection([], [n.id for n in self.made['anchors']]))

    def _drop(self, context, P, select_back=True):
        made = getattr(self, 'made', None)
        if not made:
            return
        self.made = None
        TH.undo(P, made)
        if select_back:
            select.store(context.scene.hairmesh, self.sel0)

    def _unmoved(self, context):
        return self._cancel(context)                                # (copies on the curves they came from: a lock of no thickness)

    def _reread(self, context, root):
        _Transform._reread(self, context, root)
        made = getattr(self, 'made', None)
        self.made = None
        P = session.get_project(root)
        if made and any(i not in P.items for i in made['curves']):  # (the text was not written: the selection of before)
            select.store(context.scene.hairmesh, self.sel0)

    def _after_error(self, context):
        live.update(context, self.view.root, commit=False)

    def _gives_up(self):
        return self.cancel_ or getattr(self, 'nothing', False)

    def _compute(self, event):
        n = getattr(self, 'normal', None)
        if self.cons or n is None:
            return _Transform._compute(self, event)                  # (X / Y / Z: as G)
        st = self.st; typed = self._value()
        if typed is not None:
            d = typed
        else:
            unit = (self.ps or 1e-6) * 100                          # (100 px across the view)
            s0 = self.view.project(st.pos); s1 = self.view.project(st.pos.clone().addScaledVector(n, unit))
            if s0 is None or s1 is None:
                return None
            d = TH.dragAlong((self.m0.x, self.m0.y), (self.virt.x, self.virt.y), s0, s1, unit, self.ps or 1e-6, n.dot(self.cam) > 0)   # (the move along the normal's line on the screen; face on, up and down)
            if event.ctrl:
                d = snap(d, self.step)
        return st.pos.clone().addScaledVector(n, d), st.quat.clone(), V3(1, 1, 1)

    def invoke(self, context, event):
        from .ops_select import View
        if View.of(context) is None and (region := view_region(context)) is not None:
            with context.temp_override(region=region):
                return self._begin(context, event)
        return self._begin(context, event)

    def _begin(self, context, event):
        from .ops_select import View
        v = View.of(context)
        if v is None:
            return self.execute(context)
        sel = select.load(context.scene.hairmesh).prune(v.P)
        w = TH.target(v.P, sel.items, sel.anchors)
        why = TH.NEED if w is None else TH.why(v.P, w)
        if why is not None:
            self.report({'INFO'}, why)                              # (no modal; the key stays ours)
            return {'CANCELLED'}
        self._grow(context, v.root, v.P, sel, w)
        try:
            r = _Transform.invoke(self, context, event)
        except Exception:
            self._drop(context, v.P); live.update(context, v.root, commit=False)
            raise
        if 'RUNNING_MODAL' not in r:
            self._drop(context, v.P); live.update(context, v.root, commit=False)
        return r

    def execute(self, context):
        root, P, sel = select.current(context)
        w = TH.target(P, sel.items, sel.anchors)
        why = TH.NEED if w is None else TH.why(P, w)
        if why is not None:
            self.report({'INFO'}, why)
            return {'CANCELLED'}
        self.nothing = (self.axis == 'NONE' and not any(self.delta)) or (self.axis != 'NONE' and self.value == 0.0)
        self._grow(context, root, P, sel, w)
        try:
            r = _Transform.execute(self, context)
        except Exception:
            if getattr(self, 'writing', False):
                self._reread(context, root)
            else:
                self._drop(context, P)
            live.update(context, root, commit=False)
            raise
        if 'FINISHED' not in r and getattr(self, 'made', None):
            self._drop(context, P); live.update(context, root, commit=False)
        return r


_CLASSES = (HAIRMESH_OT_grab_anchors, HAIRMESH_OT_rotate_anchors, HAIRMESH_OT_scale_anchors, HAIRMESH_OT_extrude_anchor, HAIRMESH_OT_extrude_wall)


def register():
    for c in _CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(_CLASSES):
        bpy.utils.unregister_class(c)
