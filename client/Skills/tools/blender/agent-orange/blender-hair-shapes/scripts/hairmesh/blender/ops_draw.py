# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""The Draw sub-tool (phase 3.2): a port of the original's drawing flow (4645-4665, 5323, 5405, 7415) as a modal
operator. Each click places an anchor on the head under the cursor (lifted a little along the normal) or, off the
head, on a plane facing the view through the last anchor (here since 1.2.142: by runs, hanging round the head while the
run can, else on that plane, core/rooted.hangRun); a ghost line follows the cursor; Enter or a right click
finishes, Esc finishes and goes back to Select. The curve is born in the group of the selection (the
original's targetGroup: a selected group, else the group of the last selected item) and selected; since Hair from Shapes
1.2.151 never at the root level: with nothing of a group selected, the group of the curve drawn last, and a project
with no group gets "Group 1" with its first curve (home_group). A curve with fewer than 2 points is discarded.
The Draw page of the D is ours (the original's Draw has no panel, renderToolPanel 12918): where the next curve goes and
how its anchors are born, and its mode: Anchors, the flow above, or Freehand (ours, core/freehand.py): a modal that lives one
stroke, from the press to the release. It collects points and shows them; the fit, the curve and the walls' preview
come at the release, in the operator's own undo step, the way a drawing ends. Between strokes no modal runs, so
navigation, Ctrl+Z and the pies are Blender's and the tool's.

The geometry is the core's (edit.placePoint over the head kept in the project, with the three.js raycaster port),
so a click here and the same ray in the original land on the same point. The viewport only supplies the ray.
Ours (Hair from Shapes 1.2.132, core/rooted.py): every curve drawn here has its root on the head (or on the scene's hair
cap), wherever the first click or the stroke's start falls (draw_rules)."""
import json
import time
from types import SimpleNamespace

import bpy
from bpy.props import IntProperty, StringProperty
from mathutils import Vector

from ..core import edit, freehand, lockdraw as LD, rib as RB, rooted
from ..core.vec3 import V3
from . import draw as drawmod, errorlog, live, modal_keys, owner, pick, pointer, select, session, slow
from .coords import f32, to_blender

NAV_EVENTS = {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'WHEELINMOUSE', 'WHEELOUTMOUSE', 'TRACKPADPAN', 'TRACKPADZOOM', 'MOUSEROTATE', 'MOUSESMARTZOOM',
              'NUMPAD_0', 'NUMPAD_1', 'NUMPAD_2', 'NUMPAD_3', 'NUMPAD_4', 'NUMPAD_5', 'NUMPAD_6', 'NUMPAD_7', 'NUMPAD_8', 'NUMPAD_9', 'NUMPAD_PERIOD',
              'NUMPAD_MINUS', 'NUMPAD_PLUS', 'NUMPAD_SLASH', 'NUMPAD_ASTERIX', 'HOME', 'NDOF_MOTION'}
NAV_BASE = frozenset(NAV_EVENTS)
# (Hair from Shapes: the mouse buttons the user's own keymap moves the view with, e.g. orbit on side button 5 and pan
# on 4, join NAV_EVENTS, so a curve can be drawn while the view turns. Mouse buttons only: a key such as Ctrl + Minus
# (zoom) must stay a key in the modals that read it, the typed value of a move. NAV_MOUSE: what the keymap added.)
NAV_OPS = frozenset(('view3d.rotate', 'view3d.move', 'view3d.zoom', 'view3d.dolly', 'view3d.navigate', 'view3d.walk', 'view3d.fly',
                     'view3d.view_orbit', 'view3d.view_pan', 'view3d.view_roll', 'view3d.zoom_border'))
NAV_MOUSE = set()


def nav_refresh(context=None):
    """(Hair from Shapes) NAV_EVENTS, POINTER NAV and the scissors' LEAD_GONE with the mouse buttons the user's 3D View keymap
    gives the view's navigation; the sets are shared, so every modal that reads them sees the change"""
    try:
        kc = (context or bpy.context).window_manager.keyconfigs.user
        km = kc.keymaps.get('3D View') if kc else None
        found = set()
        for k in (km.keymap_items if km else ()):
            t = k.type
            mouse = t.endswith('MOUSE') or t.startswith(('TRACKPAD', 'NDOF'))
            if k.active and k.idname in NAV_OPS and mouse and t not in ('LEFTMOUSE', 'RIGHTMOUSE') and t not in NAV_BASE \
                    and not t.startswith('WHEEL'):                          # (the wheel is Blender's already, or the circle's size)
                found.add(t)
    except Exception:
        errorlog.record('draw: the navigation keys of the keymap')
        return
    from . import ops_scissors
    for S in (NAV_EVENTS, pointer.NAV, ops_scissors.LEAD_GONE):
        S.difference_update(NAV_MOUSE - NAV_BASE)
        S.update(found)
    NAV_MOUSE.clear(); NAV_MOUSE.update(found)


def _nav_refresh_later():
    nav_refresh()
    return None


KEYS = ((('LMB',), 'Place Anchor'), (('Enter', 'RMB'), 'Finish Curve'), (('Esc',), 'Finish, Back to Select'))
LOCK_KEYS = ((('LMB',), 'Place Point'), (('Enter', 'RMB'), 'Finish Lock'), (('Esc',), 'Finish, Back to Select'), (('[', ']'), 'Width'), (('F',), 'Width'), (('Ctrl', 'RMB Drag'), 'Width'))
LOCK_HELP = '\n'.join(('Click: a point of the lock\'s middle line; each gets the width of the circle there.',
                       '[ ] or F: the width. Ctrl + right drag: the same.',
                       'Anchors of other curves selected before: two start a flat lock between them, as wide as they are apart; '
                       'three or more start a volume branch through them all. That first click only starts it.',
                       'Enter: finish the lock. Esc: finish, back to Select.',
                       'Select the curve: Profile Smoothing, Tip, the brushes, Convert. Select its anchors: the width and rotation there.'))
_running: list = [None]                                             # the drawing modal of Anchors / Lock while it runs (brush.py: its own header waits)


def draw_running():
    return _running[0] is not None
FREEHAND_HELP = '\n'.join(('LMB drag: draw a stroke; each stroke is a curve.',
                           'Project On: Surface lands on what is nearest, Head on the head alone,',
                           'Reference on a mesh of the hairstyle (Depth under its surface).',
                           'Off the head a stroke hangs round the head, the same from every view.',
                           'Hold Alt while drawing: it hangs on the plane facing the view instead, and lands on nothing (a lock past the jaw).',
                           'Esc during a stroke: cancel it.',
                           'Select two strokes, then Walls in the pie: a wall between them.',
                           'Esc: back to Select.'))
STROKE_KEYS = ((('LMB',), 'Release: Finish Stroke'), (('Alt',), 'Hang in the Air'), (('Esc',), 'Cancel Stroke'), (('MMB',), 'Navigate'))
TIMES = {'move': [], 'release': []}                                  # seconds, the last ones (tools/sim_c49_freehand_perf.py)

# the cursor's ray, the camera direction and the pivot in the model's space, and the head's visibility, live in
# pick.py since 3.6 (the wall picking needs them too); the names stay importable from here
from .pick import head_visible, model_cam, model_ray  # noqa: E402,F401


def home_group(context, P, near=(), made=None, create=True):
    """(Hair from Shapes 1.2.151) the group a curve made by hand goes into (groups.homeGroup: the selection's group,
    else the group of the curves it comes from, else the group of the curve drawn last), never the root level. In a
    project with no group, "Group 1" is made here (project_ops.first_group, ticked for Build Meshes), its id appended to
    `made`: the caller syncs the collections after its save (sync_made). `create` False: None then, nothing made"""
    from ..core import groups as G
    g = G.homeGroup(P, select.load(context.scene.hairmesh).prune(P).items, near)
    if g is None and create:
        from .project_ops import first_group
        g = first_group(context, P)
        if made is not None:
            made.append(g)
    return g


def sync_made(context, root, P, made):
    """after the save of an operator whose home_group made a group: its collection under the project's"""
    if made:
        from .ops_groups import sync_collections
        sync_collections(context, root, P)


def target_group(context, P):
    """targetGroup (6748): the group of the last selected item (a selected group itself), else the root level. Since
    15/10/2026 (U1) the selection holds groups too, chosen in the Hair Shapes Outliner; the active collection does not
    count any more (it stood for the selected group from 3.2 to 3.6)."""
    return select.target_group(P, select.load(context.scene.hairmesh).prune(P))


def born(context, a):
    """the anchor just placed, as New Anchors asks (ours): Smooth leaves it as the core makes it (newAnchor: smooth 1),
    bit by bit; Sharp writes 0 here at the border. No dirty flag to add: addDrawPointAt marked the curve and nothing
    samples it before this line (the samples' key reads the smoothness anyway: curves.sampleKey)"""
    if a is not None and context.scene.hairmesh.draw_anchors == 'SHARP':
        a.smooth = 0
    return a


def simplify_text(hm):
    """the Freehand's Simplify in the modal's header: the value of the mode in use"""
    if hm.draw_simplify_mode == 'ALL':
        return 'Keep all anchors'
    return f'Anchors: {hm.draw_count}' if hm.draw_simplify_mode == 'COUNT' else f'Simplify: {hm.draw_simplify:.2f}'


class HAIRMESH_OT_draw_curve(bpy.types.Operator):
    """Draw a hair curve: in Anchors each click places an anchor on the head (off it, hanging from the last one round the head; the first one always on the head), Enter or right click finishes, Esc finishes and goes back to Select; in Freehand drag a stroke, the release makes the curve. It goes into the selected group, else the group of the curve drawn last (a project with no group gets "Group 1"). Its ends join no other curve"""
    bl_idname = 'hairmesh.draw_curve'
    bl_label = 'Draw Hair Shapes Curve'
    bl_options = {'REGISTER', 'UNDO'}

    points_json: StringProperty(name='Points', description='Non-modal form: a JSON list of [x, y, z] points in the model space (tests, scripts)', default='', options={'HIDDEN', 'SKIP_SAVE'})
    stroke_json: StringProperty(name='Stroke', description='Non-modal form of a Freehand stroke: a JSON {"pts": [[x, y, z]...], "normals": [[x, y, z] or null...]} on the surface, in the model space (tests, scripts)', default='', options={'HIDDEN', 'SKIP_SAVE'})
    group: IntProperty(name='Group', description='Non-modal form: the group id the curve goes into (-1: as by hand, the selected group, else the group of the last curve drawn; Group 1 made in a project with no group)', default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    ends_json: StringProperty(name='Ends', description='Non-modal form: what the first and the last anchor of the curve fall on, a JSON {"first": ["weld", anchor id] or ["attach", curve id] or null, "last": the same} (tests, scripts)', default='', options={'HIDDEN', 'SKIP_SAVE'})
    lock_json: StringProperty(name='Lock', description='Non-modal form of the Lock mode: a JSON {"anchors": [ids selected before], "width": px, "pixel": model units per pixel, "view": [x, y, z] the view direction} (tests, scripts)', default='', options={'HIDDEN', 'SKIP_SAVE'})
    stroke = None                                                   # the Freehand's stroke in course (core/freehand.py); None: Anchors, or no stroke

    @classmethod
    def poll(cls, context):
        return owner.visible(context) and context.mode == 'OBJECT' and session.find_root(context) is not None

    # ---- modal (the viewport) ----
    def invoke(self, context, event):
        hm = context.scene.hairmesh
        if hm.subtool != 'DRAW':
            return {'PASS_THROUGH'}                                 # LMB means select in the other sub-tools
        if context.area is None or context.area.type != 'VIEW_3D' or context.region is None or context.region_data is None:
            return {'PASS_THROUGH'}
        nav_refresh(context)                                        # (Hair from Shapes: the keymap's navigation buttons, as they are now)
        self.root = session.find_root(context)
        self.P = session.get_project(self.root)
        if hm.draw_mode == 'FREEHAND':
            return self._stroke_start(context, event)
        from . import brush
        if brush.over_ui(context, event):
            return {'PASS_THROUGH'}                                 # (the N panel, the toolbar over the view: their own click)
        self.mode = hm.draw_mode
        self.lock_anchors = None
        if self.mode == 'LOCK':                                     # (ribDrawOn: the anchors of other curves selected before, in pick order, 6209)
            self.lock_anchors = select.anchors_of(self.P, select.load(hm).prune(self.P))
            if brush.running('LOCK') is None:
                bpy.ops.hairmesh.brush('INVOKE_DEFAULT', kind='LOCK')   # (the width circle, under this modal: it reads the width keys this one leaves)
        self.ui = pick.ui_scale(context)
        self.state = edit.DrawState()
        self.ends = {}                                              # anchor id -> what that click fell on (end_pick): the first and the last are joined on finish
        self.made = []
        self.parent = home_group(context, self.P, made=self.made)    # (1.2.151: never the root level; Group 1 made in a project with none)
        edit.touchGroup(self.P, self.parent)                        # the target group gets its conv defaults, as its panel would in the app
        self.rules = draw_rules(context, self.root, self.P)          # (1.2.132: the root on the head)
        context.window_manager.modal_handler_add(self)
        _running[0] = self
        pointer.claim('draw')                                       # (over the width session: the pointer is this modal's while it runs)
        pointer.ask('draw', context, pointer.cursor_for(self._diameter(context)))
        self._header(context)
        self._click(context, event)
        self._ghost(context, event)
        return {'RUNNING_MODAL'}

    def _diameter(self, context):
        """the Lock's circle (its width, px at 100 %); None in Anchors: no circle, Blender's own pointer"""
        if getattr(self, 'mode', None) != 'LOCK':
            return None
        from . import brush
        return brush.props(context).lock_width

    def _pointer(self, context, event, ret):
        """the system pointer after an event (pointer.wanted); a width key goes on to the session below, not to Blender"""
        from . import brush
        op = brush.running('LOCK')
        passed = 'PASS_THROUGH' in ret and LD.lock_key(event.type, event.value, event.shift, event.ctrl, event.alt, event.oskey) is None
        inside = not brush.over_ui(context, event) and not (op is not None and op.over_popup(context, event))   # (the D that armed the width session)
        pointer.follow('draw', context, event, inside, self._diameter(context), op is not None and op.adjust is not None, passed)

    def _header(self, context, area=None):
        """`area`: the width session's own when it asks (a field's update may come with another area or none)"""
        area = area or context.area
        if self.mode == 'LOCK':
            from . import brush
            live.header(area, f'Hair Shapes Draw Lock ({LD.header(brush.props(context).lock_width)})', LOCK_KEYS)
        else:
            live.header(area, 'Hair Shapes Draw', KEYS)

    def _ray(self, context, event):
        coord = (event.mouse_region_x, event.mouse_region_y)
        ray = model_ray(self.root, context.region, context.region_data, coord)
        cam, piv = model_cam(self.root, context.region_data)
        return ray, cam, piv

    def _lock(self, context):
        """rib.LockDraw of this click: the anchors selected when the drawing began, the circle's radius (S.ribR in the
        region's pixels) and worldPerPixelAt of this view"""
        from ..core.anchorbrush import worldPerPixelAt
        from . import brush
        cam_dir, cam_pos, tan_half, ortho = brush.view_frame(self.root, context.region_data)
        view = SimpleNamespace(ortho=ortho, H=context.region.height, cam_pos=cam_pos, cam_dir=cam_dir, tan_half=tan_half)
        scale = self.P.S.scale
        return RB.LockDraw(self.lock_anchors or (), LD.half(brush.props(context).lock_width) * self.ui, lambda p: worldPerPixelAt(view, p, scale))

    def _click(self, context, event):
        ray, cam, piv = self._ray(context, event)
        c = self.state.curve
        lock = self._lock(context) if getattr(self, 'mode', None) == 'LOCK' or (c is not None and c.rib) else None
        more = {'lock': lock} if lock is not None else {}           # (a plain curve's click: the call of before)
        a = born(context, edit.addDrawPoint(self.P, self.state, ray, cam, piv, parent=self.parent, head_visible=head_visible(self.root),
                                            rules=getattr(self, 'rules', None), **more))
        if a is not None and lock is None and self.state.curve is not None:
            self.ends[a.id] = end_pick(context, self.P, a, self.state.curve.id, event.ctrl, at=on_ray(ray, a.pos))   # (what is under the cursor: the anchor itself is lifted off the surface)
        if self.state.msg:
            live.notify(context, self.state.msg, header=True)       # (6223: the toast of a lock started from anchors)
            self.state.msg = None
        c = self.state.curve
        if c is not None and c.rib:
            shape_now(self.P, c, cam)                               # (the ribbon of the lock being drawn, at every click: the original's frame, 14823)
        context.area.tag_redraw()
        return a

    def _ghost(self, context, event):
        c = self.state.curve
        drawmod.ghost = None
        drawmod.drawing = c.id if c is not None else None          # S.drawing: its group's curves show while it is drawn (activeGroups, 11911)
        if c is not None and c.anchors:
            ray, cam, piv = self._ray(context, event)
            p = edit.placePoint(self.P, ray, cam, piv, self.state, head_visible(self.root), getattr(self, 'rules', None))
            if p is not None:
                M = self.root.matrix_world
                drawmod.ghost = (tuple(M @ Vector(to_blender(c.anchors[len(c.anchors) - 1].pos))), tuple(M @ Vector(to_blender(p))))
            if not c.rib:
                end_hover(context, self.P, on_ray(ray, p) if p is not None else None, c.id, event.ctrl)   # (where the next click would join the curve's end, if it is the last)
        context.area.tag_redraw()

    def cancel(self, context):
        modal_keys.clear(context)                                   # (Blender ends the modal itself: a window closed, a file loaded)
        pointer.release('draw')
        drawmod.ghost = None; drawmod.drawing = None
        end_clear()
        if _running[0] is self:
            _running[0] = None
        if getattr(self, 'stroke', None) is not None:               # (called on the class too: nothing of an instance is sure here)
            drawmod.pencil = None; self.stroke = None

    def modal(self, context, event):
        if self.stroke is not None:
            return self._stroke_modal(context, event)
        try:
            ret = self._modal(context, event)
            if _running[0] is self:
                self._pointer(context, event, ret)
            return ret
        except Exception:                                           # (a modal that raises: everything it set cleared, the traceback logged, cancelled)
            from . import errorlog
            errorlog.record('draw: the drawing modal')
            pointer.release('draw')
            drawmod.ghost = None; drawmod.drawing = None
            end_clear()
            if _running[0] is self:
                _running[0] = None
            try:
                self.state.curve = None                             # (the drawing ends here, its curve with it: nothing of it saved)
                session.forget_model(self.root.name)                # (the model as its text holds it: the next save keeps no partial curve nor a lock's root)
            except Exception:
                errorlog.record('draw: the drawing modal, its cleanup')
            live.header(context.area, None) if context.area is not None else modal_keys.clear(context)
            return {'CANCELLED'}

    def _modal(self, context, event):
        hm = context.scene.hairmesh
        if hm.draw_mode != self.mode or hm.subtool != 'DRAW':
            # (another mode: the drawing ends, 11366 — finishDrawing before S.drawMode changes; the event, the release of
            # the click on the Mode, is the pop-up's: brush._modal, lot 1.2c)
            return self._finish(context, back_to_select=False) | {'PASS_THROUGH'}
        if self.mode == 'LOCK':
            from . import brush
            op = brush.running('LOCK')
            if LD.leave_to_width(event.type, event.value, event.shift, event.ctrl, event.alt, op is not None and op.adjust is not None, event.oskey):
                if event.type in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE') and (op is None or op.adjust is None):
                    self._ghost(context, event)

                return {'PASS_THROUGH'}                             # (the width session below reads them: the circle, [ ], F, Ctrl+RMB)
        if event.type == 'MOUSEMOVE':
            self._ghost(context, event)
            return {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            from . import brush
            if brush.over_ui(context, event):
                return {'PASS_THROUGH'}                             # (a click on the N panel: its button, never a point under it)
            self._click(context, event)
            self._ghost(context, event)
            return {'RUNNING_MODAL'}
        if event.type in {'RET', 'NUMPAD_ENTER', 'RIGHTMOUSE'} and event.value == 'PRESS':
            return self._finish(context, back_to_select=False)
        if event.type == 'ESC' and event.value == 'PRESS':
            return self._finish(context, back_to_select=True)     # the original: finishDrawing + the cursor tool (7415)
        if event.type in NAV_EVENTS:
            return {'PASS_THROUGH'}                                 # orbit, pan and zoom keep working while drawing
        return {'RUNNING_MODAL'}

    def _finish(self, context, back_to_select):
        pointer.release('draw')                                     # (the width session below asks again at its next event)
        drawmod.ghost = None; drawmod.drawing = None
        end_clear()
        if _running[0] is self:
            _running[0] = None
        if context.area is not None:
            live.header(context.area, None)
        hm = context.scene.hairmesh
        c = edit.finishDrawing(self.P, self.state)
        if back_to_select:
            hm.subtool = 'SELECT'
        else:
            from . import brush
            op = brush.running('LOCK')
            if op is not None:
                op.header(context)                                  # (the width circle goes on: its own header back)
        if context.area is not None:
            context.area.tag_redraw()
        if c is None:
            self.report({'INFO'}, 'A curve needs at least 2 points')
            if getattr(self, 'mode', None) == 'LOCK' or getattr(self, 'made', None):
                session.forget_model(self.root.name)                # (a lock's first click may have placed its root, a Group 1 made for it: the text holds the state before)
            return {'CANCELLED'}
        ends = getattr(self, 'ends', None) or {}
        first, last = ends.get(c.anchors[0].id), ends.get(c.anchors[len(c.anchors) - 1].id)
        return self._done(context, c, join_ends(self.P, c, first, last))

    def _done(self, context, c, said=()):
        hm = context.scene.hairmesh
        session.save_project(self.root, self.P)
        sync_made(context, self.root, self.P, getattr(self, 'made', None))   # (1.2.151: the Group 1 made for it, as a collection)
        hm.sel_curves = json.dumps([c.id]); hm.sel_anchors = '[]'  # the new curve is the selection (4656)
        from . import tool
        tool.show_selection(context)                                # (its sheet in sight under the Draw page: item 14 of lot 1.2c)
        live.update(context, self.root)                              # the preview inside the operator's own undo step
        self.report({'INFO'}, '. '.join([f'Hair Shapes: {c.name}, {len(c.anchors)} anchors', *said]))
        return {'FINISHED'}

    # ---- Freehand: a modal of one stroke ----
    def _stroke_start(self, context, event):
        hm = context.scene.hairmesh
        self.root_name = self.root.name
        self.parent = home_group(context, self.P, create=False)    # (1.2.151: a Group 1 waits for the release, _stroke_made)
        self.world = []                                             # what the overlay shows, in world space
        self.lift = stroke_lift(hm, self.P)
        self.rise = self.P.S.scale * (f32(hm.draw_rise) / 100)       # (Root Rise, ours 1.2.14: freehand.liftedAnchors)
        self.deeper = stroke_deeper(hm, self.P)                      # (Deeper at Tip, ours 1.2.38: freehand.liftedAnchors)
        self.stroke = freehand.Stroke(lift=self.lift, rise=self.rise)   # (in the air at the lifted height: freehand.strokePoint)
        self.jump = self.P.S.scale * (freehand.JUMP / 100)            # (a stroke in the air stays there: freehand.strokePoint)
        self.min_px = freehand.MIN_PX * context.preferences.system.ui_scale
        self.hits = stroke_hits(hm, self.root, self.P)
        self.gap = stroke_gap(hm, self.root, self.P)                # (Project On Reference: how far the head lies under each point)
        self.rules = draw_rules(context, self.root, self.P, freehand=True)   # (1.2.132: the root on the head)
        self._sample(context, event)
        self.first = None                                           # what the stroke's first point fell on (end_pick, with no curve yet: a probe there)
        self.first_ctrl = event.ctrl
        pts = self.stroke.pts if self.stroke is not None else []
        if pts:
            from ..core import model as M
            self.first = end_pick(context, self.P, M.Anchor(id=-1, pos=pts[0].clone()), None, event.ctrl, at=self._first_at())
        end_clear()
        context.window_manager.modal_handler_add(self)
        rise = f', Root Rise: {hm.draw_rise:.1f}%' if hm.draw_rise > 0 else ''
        if ceiling_of(hm, self.P) > 0:
            rise = f', Max Height: {hm.draw_max_height:.1f}%{rise}'
        on, dist = project_text(hm, self.root, self.P)
        tip = f' to {hm.draw_distance + hm.draw_deeper:.2f}% at the tip' if self.deeper != 0 else ''
        live.header(context.area, f'Hair Shapes Freehand (Project On: {on}, {dist}: {hm.draw_distance:.2f}%{tip}{rise}, {simplify_text(hm)})', STROKE_KEYS)
        return {'RUNNING_MODAL'}

    def _sample(self, context, event):
        """a point of the stroke, when the filter takes this sample; nothing here touches the model"""
        x, y = event.mouse_region_x, event.mouse_region_y
        before = self.stroke.screen
        if not freehand.farEnough(self.stroke, x, y, self.min_px):
            return
        t0 = time.perf_counter()
        ray, cam, piv = self._ray(context, event)
        gap = getattr(self, 'gap', None)
        n = len(self.stroke.pts)
        region, rv3d = context.region, context.region_data           # (samples in between where the surface runs away from the view: 1.2.32)
        ray_at = lambda u, v: model_ray(self.root, region, rv3d, (u, v))   # noqa: E731
        rules = getattr(self, 'rules', None)
        edge_px = freehand.ENTER_PX * self.min_px / freehand.MIN_PX if rules is not None and rules.ground is not None else None
        edge = freehand.enterSurface(self.stroke, before, (x, y), ray_at, cam, piv, self.hits, self.jump, hang=event.alt, gap_of=gap,
                                     rules=rules, edge_px=edge_px)
        if edge is not None:                                        # (pressed off the surface: it starts where it meets it, 1.2.36)
            before, n, self.world = edge, 0, []
            self._first_again(context)
        freehand.fillIn(self.stroke, before, (x, y), ray_at, cam, piv, self.hits, self.jump, hang=event.alt, gap_of=gap, rules=rules)
        for q in self.stroke.pts[n:]:
            self.world.append(tuple(self.root.matrix_world @ Vector(to_blender(q))))
        p = freehand.strokePoint(self.stroke, ray, cam, piv, self.hits, self.jump, hang=event.alt, gap_of=gap, rules=rules)
        self.cam = cam
        if p is not None:
            self.world.append(tuple(self.root.matrix_world @ Vector(to_blender(p))))
            if len(self.world) > 1:
                drawmod.pencil = self.world
                if context.area is not None:
                    context.area.tag_redraw()
        TIMES['move'].append(time.perf_counter() - t0)
        del TIMES['move'][:-2000]

    def _first_again(self, context):
        """the stroke's first point moved (freehand.enterSurface): what it falls on, again (_stroke_start)"""
        if not hasattr(self, 'first_ctrl'):
            return                                                  # (the press itself: _stroke_start looks after it)
        from ..core import model as M
        pts = self.stroke.pts
        self.first = end_pick(context, self.P, M.Anchor(id=-1, pos=pts[0].clone()), None, self.first_ctrl, at=self._first_at()) if pts else None
        end_clear()

    def _first_at(self):
        """the stroke's first point as the cursor saw it (on its ray): a root put on the head's outline (1.2.132) lies
        aside of the cursor, and what the press fell on is what lies under the cursor"""
        st = self.stroke
        if st is None or not st.pts or not st.rays:
            return None
        return on_ray(st.rays[0], st.pts[0])

    def _stroke_on(self, context):
        """the sub-tool, the mode's tool or the root gone (a script, another window): the stroke ends with them"""
        return context.scene.hairmesh.subtool == 'DRAW' and owner.visible(context) and bpy.data.objects.get(self.root_name) is not None

    def _stroke_modal(self, context, event):
        t, v = event.type, event.value
        if not self._stroke_on(context):
            return self._stroke_drop(context)
        if t in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            self._sample(context, event)
            pts = self.stroke.pts if self.stroke is not None else None
            if t == 'MOUSEMOVE' and pts:
                end_hover(context, self.P, pts[len(pts) - 1], None, event.ctrl)   # (where the stroke's end would join, released here)
            return {'RUNNING_MODAL'}
        if t == 'LEFTMOUSE' and v in {'RELEASE', 'PRESS'}:          # (a press: the release went elsewhere, the window lost the mouse)
            self._sample(context, event)
            self.last_ctrl = event.ctrl
            return self._stroke_finish(context)
        if t == 'ESC' and v == 'PRESS':
            return self._stroke_drop(context)
        if t == 'RIGHTMOUSE' and v == 'PRESS' and event.shift:
            self._stroke_drop(context)                              # (a pie takes the mouse: the release would never come here)
            return {'CANCELLED', 'PASS_THROUGH'}
        if t in NAV_EVENTS:
            return {'PASS_THROUGH'}
        return {'RUNNING_MODAL'}

    def _stroke_clear(self, context):
        drawmod.pencil = None
        self.stroke = None
        end_clear()
        if context.area is not None:
            live.header(context.area, None)
            context.area.tag_redraw()
        else:
            modal_keys.clear(context)

    def _stroke_drop(self, context):
        self._stroke_clear(context)
        return {'CANCELLED'}

    def _stroke_finish(self, context):
        pts = self.stroke.pts; normals = self.stroke.normals
        gaps = self.stroke.gaps if getattr(self, 'gap', None) is not None else None
        rules = getattr(self, 'rules', None)
        if gaps is None and rules is not None and rules.ground is not None and pts:
            # (1.2.132) the root on the head; a stroke drawn from its tip turned round
            st = self.stroke
            pts, normals, self.turned = freehand.settle(pts, normals, rules.ground, hang_place(rules, getattr(self, 'cam', None)),
                                                        st.rays, st.held, self.lift, self.rise)
        hm = context.scene.hairmesh
        if gaps is not None and (hm.draw_depth_slope or hm.draw_smooth_depth or hm.draw_clearance):
            clearance = 0.0 if hm.draw_max_height > 0 else self.P.S.scale * hm.draw_clearance / 100
            adjust_reference(self.P, pts, normals, gaps, self.stroke.directions, reference_base(hm, self.root, self.P),
                             hm.draw_smooth_depth, ceiling_of(hm, self.P), clearance, hm.draw_depth_slope)
        self._stroke_clear(context)
        return self._stroke_curve(context, pts, normals, gaps)

    def _stroke_curve(self, context, pts, normals, gaps=None):
        if not pts or not freehand.isLine(pts):
            return {'CANCELLED'}                                    # (too short: nothing, no undo step)
        t0 = time.perf_counter()
        hm = context.scene.hairmesh
        try:
            return HAIRMESH_OT_draw_curve._stroke_made(self, context, pts, normals, hm, t0, gaps)   # (by the class: the tests call it on a stand-in)
        except Exception:                                           # (the stroke's modal has no handler of its own: nothing kept half made)
            errorlog.record('draw: the Freehand stroke made a curve')
            if self.root is not None:
                session.forget_model(self.root.name)               # (the model as its text holds it: no curve, no join)
            self.report({'ERROR'}, 'The stroke made no curve (an error, logged)')
            return {'CANCELLED'}

    def _stroke_made(self, context, pts, normals, hm, t0, gaps=None):
        with slow.part('the stroke made a curve'):
            if self.parent is None:                                 # (1.2.151: a project with no group: Group 1, made with the curve)
                self.made = []
                self.parent = home_group(context, self.P, made=self.made)
            edit.touchGroup(self.P, self.parent)
            rise, deeper, sharp, rose = getattr(self, 'rise', 0.0), getattr(self, 'deeper', 0.0), hm.draw_anchors == 'SHARP', {}

            def clear(points, ns, gs, fit_of):
                # (1.2.114) a stroke its Root Rise takes through the head stays down longer: RiseStroke
                anchors = (lambda r: [(q, True) for q, _corner in fit_of(r)]) if sharp else fit_of
                stroke = RiseStroke(self.root, self.P, points, ns, gs, self.lift, rise, deeper, anchors)
                used = stroke.clear()
                rose.update(stroke.did or {})
                return used
            c = freehand.strokeCurve(self.P, pts, self.parent, f32(hm.draw_simplify), sharp, normals, self.lift,
                                     count=hm.draw_count if hm.draw_simplify_mode == 'COUNT' else 0, rise=rise, gaps=gaps,
                                     deeper=deeper, keep_all=hm.draw_simplify_mode == 'ALL',
                                     clear=clear if gaps is not None and rise > 0 and getattr(hm, 'draw_clear_head', True) else None)
            said = ()
            turned = getattr(self, 'turned', False)                 # (1.2.132: drawn from its tip, the curve runs from the release to the press)
            k0, k1 = (len(pts) - 1, 0) if turned else (0, len(pts) - 1)
            if c is not None and len(c.anchors) >= 2 and getattr(self, 'first', 0) != 0:   # (the modal stroke: its ends)
                a0, a1 = (c.anchors[len(c.anchors) - 1], c.anchors[0]) if turned else (c.anchors[0], c.anchors[len(c.anchors) - 1])
                last = end_pick(context, self.P, a1, c.id, getattr(self, 'last_ctrl', False), at=pts[k1])   # (the stroke's own last point: on the release's ray, as the highlight)
                first = self.first if isinstance(self.first, tuple) else None
                if (first is None or first[0] is None) and not getattr(self, 'first_ctrl', False):   # (the first point fell on nothing it may join: a curve under it that may not hold it says why, with the end itself)
                    first = end_pick(context, self.P, a0, c.id, False, choose=False, at=pts[k0])
                said = join_ends(self.P, c, last, first) if turned else join_ends(self.P, c, first, last)
            elif c is not None and getattr(self, 'ends_json', ''):
                said = self._given_ends(c, turned)
            if c is not None and rose:
                share = 100 / self.P.S.scale
                unit = self.root.matrix_world.to_scale().x
                if rose['rise'] > rose['asked']:
                    said = (*said, f"Root Rise {rose['rise'] * share:.1f}% for this stroke, to keep it out of the head "
                                   f"(at {rose['asked'] * share:.1f}% it ran {rose['through'] * unit * 1000:.1f} mm under the skin)")
                elif rose['left'] > 0:
                    said = (*said, f"The stroke runs {rose['left'] * unit * 1000:.1f} mm under the head's skin, and no Root Rise "
                                   "up to half its length takes it out")
            done = self._done(context, c, said) if said else self._done(context, c)
        TIMES['release'].append(time.perf_counter() - t0)
        del TIMES['release'][:-50]
        return done

    # ---- non-modal (tests, scripts): the points are given in the model's space ----
    def execute(self, context):
        if not self.points_json and not self.stroke_json:
            self.report({'ERROR'}, 'Draw in the 3D View with the Draw sub-tool, or pass points_json')
            return {'CANCELLED'}
        self.root = session.find_root(context)
        self.P = session.get_project(self.root)
        self.first = 0                                              # (no modal stroke: ends by ends_json alone)
        if self.stroke_json:
            d = json.loads(self.stroke_json)
            self.parent = self.group if self.group >= 0 else home_group(context, self.P, create=False)
            self.lift = stroke_lift(context.scene.hairmesh, self.P, d.get('gaps') is not None)
            self.rise = self.P.S.scale * (f32(context.scene.hairmesh.draw_rise) / 100)
            self.deeper = stroke_deeper(context.scene.hairmesh, self.P, d.get('gaps') is not None)
            pts, normals = [V3(*p) for p in d['pts']], [V3(*n) if n is not None else None for n in d['normals']]
            rules = draw_rules(context, self.root, self.P) if d.get('gaps') is None else None
            if rules is not None and rules.ground is not None and pts:   # (1.2.132: the root on the head, a stroke from its tip turned round)
                pts, normals, self.turned = freehand.settle(pts, normals, rules.ground)
            return self._stroke_curve(context, pts, normals, d.get('gaps'))
        self.state = edit.DrawState()
        self.made = []
        parent = self.group if self.group >= 0 else home_group(context, self.P, made=self.made)
        if parent is not None and parent not in self.P.items:
            self.report({'ERROR'}, f'No group {parent} in the project')
            return {'CANCELLED'}
        lock = cam = None
        if self.lock_json:                                          # (the Lock mode: {"anchors": [ids], "width": px, "pixel": model units per px, "view": [x, y, z]})
            d = json.loads(self.lock_json)
            missing = [i for i in d.get('anchors', ()) if i not in self.P.anchors]
            if missing:
                self.report({'ERROR'}, f'No anchor {missing[0]} in the project')
                return {'CANCELLED'}
            px = float(d.get('pixel', 0.001)); cam = V3(*d.get('view', (0, 0, -1)))
            lock = RB.LockDraw([self.P.anchors[i] for i in d.get('anchors', ())], LD.half(float(d.get('width', LD.W_DEFAULT))), lambda _p: px)
        edit.touchGroup(self.P, parent)
        rules = draw_rules(context, self.root, self.P)
        for k, p in enumerate(json.loads(self.points_json)):
            q = V3(p[0], p[1], p[2])
            if k == 0 and rules.ground is not None and RB.lockPair(lock) is None:
                q = given_root(self.P, rules.ground, q)              # (1.2.132: the root on the head, at its height over it up to a click's)
            born(context, edit.addDrawPointAt(self.P, self.state, q, parent, lock=lock, cam_dir=cam))
            if self.state.msg:
                self.report({'INFO'}, self.state.msg); self.state.msg = None
        c = edit.finishDrawing(self.P, self.state)
        if c is None:
            self.report({'INFO'}, 'A curve needs at least 2 points')
            if lock is not None or self.made:
                session.forget_model(self.root.name)
            return {'CANCELLED'}
        return self._done(context, c, self._given_ends(c))

    def _given_ends(self, c, turned=False):
        """ends_json applied to curve c (the non-modal form): the toasts. `turned` (1.2.132): the stroke was turned round,
        its first point is the curve's last anchor"""
        if not self.ends_json:
            return ()
        d = json.loads(self.ends_json)
        first = (tuple(d['first']), None) if d.get('first') else None
        last = (tuple(d['last']), None) if d.get('last') else None
        return join_ends(self.P, c, last, first) if turned else join_ends(self.P, c, first, last)


def on_ray(ray, p):
    """the point of the ray nearest to p: it shows under the cursor, at p's depth"""
    d = ray.direction
    return ray.origin.clone().addScaledVector(d, p.clone().sub(ray.origin).dot(d))


def end_pick(context, P, a, curve_id, ctrl, choose=True, at=None):
    """what the Draw's end at anchor `a` (of the curve `curve_id`, or of none yet: a probe where the point goes) falls
    on (lot 1.4c, phase 2b): ((kind, id), None) when it would join — ('weld', anchor id) or ('attach', curve id), the
    release's choice of phase 2 (ops_gizmo.end_choice) —, (None, why) when a curve under it may not hold it (the
    release's refusals: a service curve, the live mirror...), (None, None) on nothing, with Ctrl held, or outside a 3D View.
    `choose` False: the refusal only. `at`: the model point under the cursor (on its ray), which decides — the anchor
    placed there is lifted off the surface and may show some pixels aside. An error is logged and joins nothing.
    Since 1.2.150 (ops_gizmo.weld_by_hand, attach_by_hand) a drawn end joins nothing: (None, None) always"""
    from .ops_gizmo import attach_by_hand, weld_by_hand
    if ctrl or not (weld_by_hand() or attach_by_hand()):
        return (None, None)
    try:
        from ..core import model as M
        from .ops_gizmo import end_choice, refused_under
        from .ops_select import View
        v = View.of(context)
        if v is None:
            return (None, None)
        sel = select.load(context.scene.hairmesh).prune(P)
        probe = a if at is None else M.Anchor(id=-1, pos=at.clone())
        ch = end_choice(v, P, sel, probe, (curve_id,) if curve_id is not None else ()) if choose else None
        if ch is not None:
            if ch[0] == 'attach':                                   # (and where on it: under the cursor, where the green dot was)
                from ..core.weld import nearestT
                return (('attach', ch[1].id, nearestT(ch[1], probe.pos)), None)
            return ((ch[0], ch[1].id), None)
        why = refused_under(v, P, a, at) if a.id in P.anchors else None   # (a probe, no anchor yet: its refusal comes with the end, at the release)
        return (None, why)
    except Exception:
        errorlog.record('draw: what an end falls on')
        return (None, None)


def join_ends(P, c, first, last):
    """the curve's first and last anchor joined where the clicks fell (end_pick's): attach.bornEnds; the refusals of
    the ends that fell on a curve that may not hold them said with the toast"""
    from ..core import attach as AT
    said = AT.bornEnds(P, c, first[0] if first else None, last[0] if last else None)   # (an error goes up: the drawing's modal forgets the model and cancels)
    for x in (first, last):
        if x and x[0] is None and x[1]:
            said.append(x[1])
    return said


def end_hover(context, P, p, curve_id, ctrl):
    """the highlight of where an end placed at model point p would join (end_pick, as a probe): the anchor lit, the
    curve with its dot; Ctrl held, or nothing there: none; since 1.2.150 none at all (end_pick)"""
    from ..core import model as M
    from .ops_gizmo import attach_by_hand, end_choice, end_preview, end_preview_clear, weld_by_hand
    from .ops_select import View
    if p is None or ctrl or not (weld_by_hand() or attach_by_hand()):
        end_preview_clear()
        return
    try:
        v = View.of(context)
        if v is None:
            end_preview_clear()
            return
        a = M.Anchor(id=-1, pos=p.clone())
        end_preview(v, P, end_choice(v, P, select.load(context.scene.hairmesh).prune(P), a, (curve_id,) if curve_id is not None else ()), a)
    except Exception:                                               # (every move: logged, nothing lit, never out of the modal)
        errorlog.record('draw: the highlight of where an end joins')
        end_preview_clear()


def end_clear():
    from .ops_gizmo import end_preview_clear
    end_preview_clear()


class HAIRMESH_OT_draw_hover(bpy.types.Operator):
    """Light what a click of the Draw would join the new curve's end to (an anchor to weld into, a curve to attach to), before the first click (Anchors) or the stroke (Freehand); Ctrl held: nothing"""
    bl_idname = 'hairmesh.draw_hover'
    bl_label = 'Hair Shapes Draw: Under the Cursor'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        from .ops_gizmo import attach_by_hand, weld_by_hand
        if not (weld_by_hand() or attach_by_hand()):
            return False                                            # (1.2.150: a drawn end joins nothing, so nothing to light; the mouse moves on untouched)
        hm = context.scene.hairmesh
        return (hm.subtool == 'DRAW' and hm.draw_mode in ('ANCHORS', 'FREEHAND') and _running[0] is None and owner.visible(context)
                and session.find_root(context) is not None)

    def invoke(self, context, event):
        from . import brush, tool
        region, rv3d, area = context.region, context.region_data, context.area
        if event is None or region is None or rv3d is None or not tool.is_active(context) or brush.over_ui(context, event):
            end_clear()
            return {'PASS_THROUGH'}
        try:
            root = session.find_root(context); P = session.get_project(root)
            ray = model_ray(root, region, rv3d, (event.mouse_region_x, event.mouse_region_y))
            cam, piv = model_cam(root, rv3d)
            p = edit.placePoint(P, ray, cam, piv, None, head_visible(root), draw_rules(context, root, P, freehand=context.scene.hairmesh.draw_mode == 'FREEHAND'))
            end_hover(context, P, on_ray(ray, p) if p is not None else None, None, event.ctrl)   # (under the cursor: the point lifted off the head shows aside)
        except Exception:                                           # (every move of the mouse: logged, nothing lit, the move goes on)
            errorlog.record('draw: the hover of the Draw')
            end_clear()
        if area is not None:
            area.tag_redraw()
        return {'PASS_THROUGH'}


def shape_now(P, c, cam):
    """the lock being drawn shaped now, in memory (its curve sampled, its ribbon: rebuildRib) — the overlay draws it at
    once, as the original's frame would; the release's update builds the rest"""
    from ..core.curves import rebuild_dirty
    rebuild_dirty(P)
    if RB.rebuildRib(P, c, cam) is not None:                         # (a root that followed its anchors: the next frame)
        rebuild_dirty(P)
        RB.rebuildRib(P, c, cam)


def head_shown(root, P):
    return P.head is not None and P.head.visible and head_visible(root)


def draw_rules(context, root, P, freehand=False):
    """what the Draw follows beyond the original (ours, Hair from Shapes 1.2.132: core/rooted.Rules). Roots go on the
    head where it shows, or on the scene's hair cap (Scene.hs_cap, shown or hidden) when it belongs to the project's
    head (heads.scene_cap, 1.2.160: by its parent and Surface Deform, then its tag); with the head hidden on nothing,
    as in the original. A Freehand stroke with Project On Reference keeps its own way to the head (Root Rise under the
    reference), so it gets no ground. The head's middle (1.2.134) is always given: points off the head hang round it
    while they can (rooted.hangRun)"""
    from . import heads
    hm = context.scene.hairmesh
    ground = None
    if head_shown(root, P) and not (freehand and reference_of(hm) is not None):
        ground = pick.draw_ground(root, P, heads.scene_cap(context.scene, root))
    return rooted.Rules(ground=ground, centre=P.S.center.clone())


def root_most(context, P):
    """the most a root stands over the ground as it moves (rooted.rootHeights): what a click lifts it (1.2 %), or the
    Distance from Head when that is more"""
    return P.S.scale * max(0.012, f32(context.scene.hairmesh.draw_distance) / 100)


def given_root(P, ground, p):
    """a root given as a point (the non-modal form): on the ground's closest point, at its height over it, up to what a
    click lifts"""
    got = rooted.onto(ground, p)
    if got is None:
        return p
    h = min(max(p.clone().sub(got[0]).dot(got[1]), 0.0), P.S.scale * 0.012)
    return rooted.lifted(got, h)


class RootKeep:
    """(ours, Hair from Shapes 1.2.132) the roots among anchors moved by hand (the drag in Select, G, the gizmo's move)
    slide over the ground the Draw puts roots on (draw_rules), each at the height it had over it when the move began,
    no more than root_most: rooted.keepRoots. Nothing with the head hidden"""

    def __init__(self, context, root, P, anchors):
        self.ground = draw_rules(context, root, P).ground
        self.roots = rooted.rootAnchors(P, anchors) if self.ground is not None else []
        self.heights = rooted.rootHeights(self.roots, self.ground, root_most(context, P)) if self.roots else []

    def apply(self, P, lead=None, ray=None):
        """after a step of the move (positions from where the move began): the roots back on the ground"""
        if not self.roots:
            return
        from ..core.curves import markAnchorsDirty
        moved = rooted.keepRoots(self.roots, self.heights, self.ground, lead, ray)
        if moved:
            markAnchorsDirty(P, moved); P.rev += 1


def hang_place(rules, cam=None):
    """how settle places the points in the air again, as strokePoint does (1.2.142, rooted.hangRun): place(ray, base)
    for one point, and place.run(rays, leave) for a run of them, hanging round the head while the run can, else on the
    plane facing the view `cam` (the camera's forward direction; None: each ray's own direction)"""
    if rules is None or rules.centre is None:
        return None
    centre = rules.centre

    def place(ray, base):
        return rooted.hangRun([ray], base, centre, cam)[0][0]
    place.run = lambda rays, leave: rooted.hangRun(rays, leave, centre, cam)[0]
    return place


def reference_of(hm):
    """the mesh Project On Reference lands on, None when it is not the mode or no mesh is set"""
    ob = hm.draw_reference if hm.draw_project == 'REFERENCE' else None
    return ob if ob is not None and ob.type == 'MESH' else None


def reference_base(hm, root, P):
    cap = getattr(hm.id_data, 'hs_cap', None) if getattr(hm, 'draw_from_cap', False) else None
    return pick.reference_under(P, root, cap)


def stroke_hits(hm, root, P):
    """what a Freehand stroke lands on (Project On): the head where it shows, and with Surface the meshes too; with
    Reference (ours, 1.2.17) the reference mesh alone. With no head shown the control is dimmed, and a dimmed control
    changes nothing: the meshes, whatever it says"""
    shown = head_shown(root, P)
    ref = reference_of(hm) if shown else None
    under = reference_base(hm, root, P) if ref is not None else None
    if under is not None:
        return [reference_projection(root, P, ref, under, ceiling_of(hm, P), hm.draw_through / 100)]
    hits = [lambda ray: pick.head_hit(P, ray)] if shown else []
    if hm.draw_project == 'SURFACE' or not shown:
        hits.append(lambda ray: pick.meshes_hit(bpy.context, root, P, ray))
    return hits


CEILING_REACH = 0.5                                                 # Max Height looks this far past the reference's surface (model sizes): through a bun


def _clearance_distance(bvh, origin, direction, reach, clearance):
    """The surface facing the viewer, including the lip of a nearby open edge."""
    _, normal, _, distance = bvh.ray_cast(origin, direction, 2 * reach)
    if normal is None or normal.dot(direction) <= 0:
        return distance
    # The first hit is an exit face. The ray entered through an opening, so the far wall
    # cannot tell us where to place a lock on this side. Look for the near rim in the view.
    u = direction.orthogonal().normalized()
    v = direction.cross(u)
    diag = (u + v) * .70710678
    other = (u - v) * .70710678
    for radius in (clearance, 2 * clearance, 4 * clearance):
        nearest = None
        for step in (u, -u, v, -v, diag, -diag, other, -other):
            _, n, _, t = bvh.ray_cast(origin + step * radius, direction, distance)
            if n is not None and n.dot(direction) < 0 and (nearest is None or t < nearest):
                nearest = t
        if nearest is not None:
            return nearest
    return distance


def clear_reference(P, points, directions, gaps, clearance):
    """Where the reference runs into a different bust, bring the stroke in front of the visible surface.
    Spread each push along the lock so it turns before the shoulder. Keep all samples on their own rays."""
    bvh = pick.head_bvh(P)
    if bvh is None or not points:
        return points
    reach = 2 * P.S.scale
    rim = pick.head_rim(P)
    offsets = [0.] * len(points)
    along = [0.]
    for a, b, d in zip(points, points[1:], directions):
        # Distance in the drawing plane. A jump in depth at an open rim is a short step on screen.
        delta = b.clone().sub(a)
        along.append(along[-1] + delta.addScaledVector(d, -delta.dot(d)).length())
    for i, (p, d) in enumerate(zip(points, directions)):
        if gaps[i] is None:
            continue
        direction = Vector((d.x, d.y, d.z))
        point = Vector((p.x, p.y, p.z))
        origin = point - reach * direction
        distance = _clearance_distance(bvh, origin, direction, reach, clearance)
        push = pick.rim_clearance(rim, point, direction, clearance)
        if distance is not None:
            push = max(push, reach + clearance - distance)
        if not push:
            continue
        offsets[i] = max(offsets[i], push)
        span = max(4 * clearance, 2 * push)
        for step in (-1, 1):
            for j in range(i + step, len(points) if step == 1 else -1, step):
                t = abs(along[j] - along[i]) / span
                if t >= 1 or gaps[j] is None or directions[j].dot(d) < .98:
                    break
                # Ease towards the cleared surface itself. A neighbour can start much deeper in
                # the opening, so carrying just this sample's displacement leaves it inside.
                to_surface = push + points[j].clone().sub(p).dot(d)
                offsets[j] = max(offsets[j], to_surface * (1 - t * t * (3 - 2 * t)))
    return [p.clone().addScaledVector(d, -s) if s else p for p, d, s in zip(points, directions, offsets)]


def adjust_reference(P, points, normals, gaps, directions, under, passes, ceiling, clearance, depth_slope=0.):
    """Recheck the surface under moved points before applying Depth and Root Rise. Respect Max Height."""
    if not (passes or clearance or depth_slope) or under is None:
        return
    moved = freehand.limitDepthSlope(points, directions, gaps, depth_slope)
    moved = freehand.smoothDepth(moved, directions, gaps, passes)
    if clearance:
        moved = clear_reference(P, moved, directions, gaps, clearance)
    for i, p in enumerate(moved):
        if gaps[i] is None or (p is points[i] and not (clearance and gaps[i] < 0)):
            continue
        u = under(p)
        if u is not None and (ceiling <= 0 or u[1] <= ceiling):
            # A cleared ray puts p outside the visible head. Beyond an open rim the closest
            # face may look away, giving a negative gap and snapping Depth back onto the rim.
            if clearance and u[1] < 0:
                u = (u[0].clone().negate(), -u[1])
            points[i], normals[i], gaps[i] = p, u[0], u[1]


def reference_projection(root, P, ref, under, ceiling, through=0.0):
    """Shared by the viewport and shape_tools.reference_path. All distances here are in model space."""
    reach = P.S.scale * CEILING_REACH
    if ref is not None and getattr(ref, 'type', None) == 'MESH':
        try:
            pick.reference_fresh(ref)                               # (1.2.176: once a stroke, the kept tree against the mesh)
        except ReferenceError:
            pass                                                    # (the mesh is gone: every ray misses, as before)

    def height(q):
        u = under(q)
        return None if u is None else u[1]

    def ref_hit(ray):
        p = pick.reference_hit(root, ref, ray, through)
        u = under(p) if p is not None else None
        if u is not None and ceiling > 0 and u[1] > ceiling:         # (Max Height: under a bun, not onto it)
            p = freehand.underCeiling(ray, p.distanceTo(ray.origin), ceiling, height, reach)
            u = under(p) if p is not None else None
        return None if u is None else (p, u[0])                    # (its normal: into the hair, towards the head under it)
    return ref_hit


def stroke_lift(hm, P, reference=None):
    """Distance from Head / Depth in model units. Below 0 only with Project On Reference (ours, 1.2.35): the curve then
    lies that far over the reference, where the pictures show more hair than the mesh has; on the head or a surface a
    negative value counts as 0 (the curve never goes into the head). `reference`: whether the stroke landed on the
    reference (a script's stroke_json: its gaps), else the Draw page's mode"""
    d = f32(hm.draw_distance)
    if d < 0 and not (reference if reference is not None else reference_of(hm) is not None):
        d = 0.0
    return P.S.scale * (d / 100)


def stroke_deeper(hm, P, reference=None):
    """Deeper at Tip (ours, 1.2.38) in model units: how much deeper the curve lies at the stroke's end than at its start,
    the depth changing evenly along it. Project On Reference only (there the head stops a point from going deeper than
    the skin); 0 in the other modes. `reference`: as stroke_lift's"""
    if not (reference if reference is not None else reference_of(hm) is not None):
        return 0.0
    return P.S.scale * (f32(hm.draw_deeper) / 100)


def ceiling_of(hm, P):
    """Max Height (ours, 1.2.21) as the height of the surface the stroke lands on, in model units: the curve goes Depth
    under it, so it lies Max Height over the head at most. 0: no limit"""
    if hm.draw_project != 'REFERENCE' or hm.draw_max_height <= 0:
        return 0.0
    return P.S.scale * (f32(hm.draw_max_height) + f32(hm.draw_distance)) / 100


def stroke_gap(hm, root, P):
    """Project On Reference: gap_of(point, normal) -> how far the head lies under a point of the stroke (freehand.strokePoint),
    or None in the other modes"""
    if not head_shown(root, P) or reference_of(hm) is None:
        return None
    under = reference_base(hm, root, P)
    if under is None:
        return None

    def gap(p, _n):
        u = under(p)
        return None if u is None else u[1]
    return gap


# ours (1.2.114, freehand.clearedRise): a stroke that Root Rise takes through the head stays down longer. World units
RISE_ROOT = 0.002                                                   # this much of a stroke from its root lies at the cap: not judged
RISE_REACH = 0.03                                                   # a rise is lengthened only while the stroke stays this near the surface it rises from (Keep Out Of Head's Reach)
RISE_STEP = 0.0005                                                  # the course is walked in steps of this
RISE_LIES = 0.0003                                                  # a stroke no deeper under the skin than this lies on it and is left alone (ops_curves.THROUGH_DEEP)
RISE_CLEAR = 0.00005                                                # a mended stroke goes no deeper than this


class RiseStroke:
    """A Project On Reference stroke whose Root Rise can be lengthened to keep it out of the project's head, whatever
    its Depth and Root Rise are measured from (1.2.114). The hair cap has no ears: measured from it, a stroke rooted
    in the crease behind an ear rises sideways through the ear. Such a stroke gets a longer rise (it stays down on
    the cap until it is past the ear): the least that takes the course of its curve out of the head's skin
    (freehand.clearedRise), half the stroke's length at most and no further than the stroke stays within RISE_REACH
    of the surface it rises from (freehand.riseLimit). The first RISE_ROOT of the stroke lies at the cap and is not
    judged, nor is anything past that limit: a stroke that hangs free and goes through a shoulder is not the rise's
    to mend, and it stays as asked. A stroke that lies no deeper than RISE_LIES under the skin keeps its rise, and
    so does one with no Root Rise.
    pts, normals, gaps, lift, rise, deeper: model space, as freehand.liftedAnchors takes them. anchors(rise) -> the
    fit [(point of pts, corner)] the curve gets with that rise; None: every point is an anchor (Keep All).
    .ok: whether there is anything to judge (a head, gaps, a Root Rise). .clear() sets .used (the rise to place
    with) and .did ({'asked', 'rise', 'through', 'left'} in model units: the rise asked for and the one used, how
    deep the course went under the skin as asked, how deep it still goes: 0 when clear)."""

    def __init__(self, root, P, pts, normals, gaps, lift, rise, deeper, anchors=None):
        self.P, self.pts, self.normals, self.gaps = P, pts, normals, gaps
        self.lift, self.rise, self.deeper, self.anchors = lift, rise, deeper, anchors
        self.used, self.did = rise, None
        self.every = [(p, False) for p in pts]
        self.unit = root.matrix_world.to_scale().x
        self.depth = None
        if rise > 0 and gaps is not None and len(gaps) == len(pts) and normals and len(pts) >= 2:
            self.depth = pick.head_depth(P)
        self.ok = self.depth is not None
        if not self.ok:
            return
        self.limit = freehand.riseLimit(pts, gaps, RISE_REACH / self.unit)
        self.along = [0.0]
        for a, b in zip(pts, pts[1:]):
            self.along.append(self.along[-1] + a.distanceTo(b))

    def place(self, r):
        """the stroke's anchors lifted with Root Rise r, and the fit they are the anchors of"""
        fit = self.every if self.anchors is None else self.anchors(r)
        return freehand.liftedAnchors(self.pts, self.normals, fit, self.lift, r, self.gaps, self.deeper), fit

    def way(self, placed):
        """the course of the placed stroke's curve, and how many of its points lie within the limit: past it the
        rise changes nothing"""
        line, fit = placed
        pts = self.pts
        i = 0; last = len(fit) - 1
        for k, (q, _corner) in enumerate(fit):
            while pts[i].x != q.x or pts[i].y != q.y or pts[i].z != q.z:
                i += 1
            if self.along[i] >= self.limit:
                last = k
                break
        per = freehand.COURSE_PER
        way = freehand.course(self.P, line, per, [corner for _q, corner in fit])
        return way, (last * per + 1 if len(way) > len(line) else last + 1)

    def through(self, placed):
        way, count = self.way(placed)
        return max((s[2] for s in freehand.underSkin(way[:count], self.depth, RISE_STEP / self.unit, RISE_ROOT / self.unit)),
                   default=0.0)

    def clear(self):
        if self.ok:
            _placed, self.used, left, found = freehand.clearedRise(self.place, self.through, self.rise, self.limit,
                                                                   RISE_LIES / self.unit, RISE_CLEAR / self.unit)
            self.did = {'asked': self.rise, 'rise': self.used, 'through': found, 'left': left}
        return self.used


def cleared_rise(root, P, pts, normals, gaps, lift, rise, deeper, anchors=None):
    """(Root Rise, what was done) for one stroke: RiseStroke(...).clear(), and its .did (None: nothing was judged)"""
    stroke = RiseStroke(root, P, pts, normals, gaps, lift, rise, deeper, anchors)
    return stroke.clear(), stroke.did


def _wall_depth(a, b, placed_a, placed_b, lines):
    """how deep the wall between two placed strokes of one sheet goes under the head's skin: over `lines` lines
    blended between their courses, each at one share of the way across, point for point at the same share of each
    course's length (as a wall's rows join its curves). Only as far along as a rise reaches (the further of the two
    strokes' limits), and not the first RISE_ROOT."""
    (wa, na), (wb, nb) = a.way(placed_a), b.way(placed_b)
    if len(wa) < 2 or len(wb) < 2:
        return 0.0

    def measured(w):
        at = [0.0]
        for p, q in zip(w, w[1:]):
            at.append(at[-1] + p.distanceTo(q))
        return at
    ata, atb = measured(wa), measured(wb)
    if ata[-1] <= 0 or atb[-1] <= 0:
        return 0.0
    share = max(ata[na - 1] / ata[-1], atb[nb - 1] / atb[-1])
    step = RISE_STEP / a.unit
    n = max(2, int(share * max(ata[-1], atb[-1]) / step) + 1)

    def at_share(w, at, f):
        s = f * at[-1]
        k = 0
        while k < len(at) - 2 and at[k + 1] < s:
            k += 1
        return w[k].clone().lerp(w[k + 1], (s - at[k]) / max(at[k + 1] - at[k], 1e-18))
    pa = [at_share(wa, ata, share * i / (n - 1)) for i in range(n)]
    pb = [at_share(wb, atb, share * i / (n - 1)) for i in range(n)]
    deep = 0.0
    for j in range(1, lines + 1):
        t = j / (lines + 1)
        mid = [p.clone().lerp(q, t) for p, q in zip(pa, pb)]
        deep = max(deep, max((s[2] for s in freehand.underSkin(mid, a.depth, step, RISE_ROOT / a.unit)), default=0.0))
    return deep


def clear_sheet(strokes, closed=False, lines=2):
    """RiseStrokes in order across one sheet (closed: round a lock), each cleared, and then the walls between them
    (1.2.114). A stroke that stays down beside one that rises at once leaves the wall between them standing on
    edge, and that wall can cut the ear the first stroke goes round. So beside each stroke that got a longer rise,
    a wall that goes under the skin deeper than RISE_CLEAR (_wall_depth, `lines` lines across it) has the stroke
    with the shorter rise of its two lengthened, RISE_GROW at a time, as far as the other's rise at most, and the
    walls beside that stroke are looked at in turn. Walls between two strokes that kept their rise are not looked
    at: such a sheet comes out as it always did.
    Returns (how many strokes got a longer rise for a wall, how many walls still go under the skin)."""
    for s in strokes:
        s.clear()
    n = len(strokes)
    pairs = [(i, i + 1) for i in range(n - 1)] + ([(n - 1, 0)] if closed and n > 2 else [])
    live = [s.ok for s in strokes]
    placed = {}

    def at(i):
        if i not in placed:
            placed[i] = strokes[i].place(strokes[i].used)
        return placed[i]
    todo = [pr for pr in pairs if all(live[i] for i in pr) and any(strokes[i].used > strokes[i].rise for i in pr)]
    grown, bad = set(), set()
    budget = 64 * max(n, 1)
    while todo and budget > 0:
        budget -= 1
        i, j = pr = todo.pop(0)
        a, b = strokes[i], strokes[j]
        if _wall_depth(a, b, at(i), at(j), lines) <= RISE_CLEAR / a.unit:
            bad.discard(pr)
            continue
        lo, hi = (i, j) if a.used <= b.used else (j, i)
        low, high = strokes[lo], strokes[hi]
        top = min(high.used, low.limit)
        if low.used >= top:
            bad.add(pr)                                             # (both as long as each other, or the limit: no more to give)
            continue
        low.used = min(low.used * freehand.RISE_GROW, top)
        placed.pop(lo, None)
        grown.add(lo)
        todo = [pr] + [q for q in pairs if lo in q and q != pr and all(live[k] for k in q)] + [q for q in todo if lo not in q]
    for i in grown:
        s = strokes[i]
        s.did = {**s.did, 'rise': s.used, 'wall': True}
    return len(grown), len(bad)


def project_text(hm, root, P):
    """(what the stroke lands on, the name of its distance) for the Freehand's header"""
    if not head_shown(root, P):
        return 'Surface', 'Distance from Head'
    if hm.draw_project == 'REFERENCE':
        ref = reference_of(hm)
        return (f'Reference {ref.name}' if ref is not None else 'Head (no Reference set)'), ('Depth' if ref is not None else 'Distance from Head')
    return ('Head' if hm.draw_project == 'HEAD' else 'Surface'), 'Distance from Head'


def target_menu_items(context):
    """Change Group ▸: every group, as Move to Group's list, the current one marked. A conscious exception to the rule
    "no selection buttons" (lot 4.3): new curves go to the group of the selection, as in the original, there is no
    destination of its own, so changing it IS selecting that group. No root level since 1.2.151: a curve made by hand
    always goes into a group (home_group)"""
    from .ops_groups import group_tree
    _r, P, _s = select.current(context)
    if P is None:
        return [('label', 'No Hair Shapes project', 'INFO')]
    tree = group_tree(P)
    if not tree:
        return [('label', 'No groups', 'INFO')]
    cur = home_group(context, P, create=False)
    return [*(('op', 'hairmesh.select', '    ' * depth + g.name + ('  ●' if g.id == cur else ''), 'OUTLINER_COLLECTION', {'item': g.id}) for g, depth in tree)]


class HAIRMESH_MT_draw_target(bpy.types.Menu):
    """Pick the group new curves go into: it becomes the selection, as new curves follow the selection"""
    bl_idname = 'HAIRMESH_MT_draw_target'
    bl_label = 'Change Group'

    @classmethod
    def poll(cls, context):
        return owner.visible(context)

    def draw(self, context):
        from .tool import draw_item
        hm = context.scene.hairmesh
        for item in target_menu_items(context):
            draw_item(self.layout, hm, item)


def draw_tool_rows(context, P, room):
    """The Draw page of the D (the Selection tab, before the selection): where the next curve goes, with Change Group
    (dimmed with no group to pick) beside it, and how its anchors are born, as buttons (G6); the mode, and what only Freehand reads when it is on (G4)"""
    from .tool import APART, GAP, align_fields, buttons, cols_fit, dim, enum, field, fitted, item_need, text, why_or_slot
    gid = home_group(context, P, create=False)
    g = P.items.get(gid) if gid is not None else None
    # (G6, G13: every name in one column of names, the modes at the width of their texts; the group a label, Change Group
    # apart beside it; G15: a gap between where the curve goes and how it is made)
    where = ('label', g.name if g is not None else 'Group 1 (made with the first curve)', 'OUTLINER_COLLECTION')
    change = ('menu', HAIRMESH_MT_draw_target.bl_idname, 'Change Group', 'OUTLINER_COLLECTION', *dim(bool(P.groups())))
    born, mode = enum('draw_anchors'), enum('draw_mode')
    per = max(item_need(context, born) / 2, item_need(context, mode) / 3)   # (one width for every button of the two rows: Sharp ends where Freehand does — the owner's call on the capture)
    rows = [[fitted(context, 'New Curves Go To', where, APART, (item_need(context, change), [change]))], [GAP],
            [fitted(context, 'New Anchors', born, width=2 * per)],
            [fitted(context, 'Mode', mode, width=3 * per)]]
    if context.scene.hairmesh.draw_mode == 'FREEHAND':
        hm = context.scene.hairmesh
        root = session.find_root(context)
        on = root is not None and head_shown(root, P)
        say = None if on else 'Project On needs a head: Project > Set Head.' if P.head is None else 'The head is hidden: its eye in the Hair Shapes Outliner (O).'
        project = enum('draw_project', '', on)
        simp = enum('draw_simplify_mode')
        rows += [[GAP], [fitted(context, 'Project On', project, (1.0, [why_or_slot(say)]))]]
        ref = hm.draw_project == 'REFERENCE'
        if ref:
            rows += [[field('Reference', ('prop', 'draw_reference', ''))]]
            rows.append([field('Through Reference', ('prop', 'draw_through', ''))])
            rows.append([field('Depth Slope', ('prop', 'draw_depth_slope', ''))])
            rows.append([field('Smooth Depth', ('prop', 'draw_smooth_depth', ''))])
            if getattr(context.scene, 'hs_cap', None) is not None:
                rows.append([field('Measure from Cap', ('prop', 'draw_from_cap', ''))])
        rows += [[field('Depth' if ref else 'Distance from Head', ('prop', 'draw_distance', ''))]]
        if ref:
            rows += [[field('Deeper at Tip', ('prop', 'draw_deeper', ''))],   # (ours, 1.2.38: stroke_deeper)
                     [field('Max Height', ('prop', 'draw_max_height', ''))]]
            if not hm.draw_max_height:
                rows.append([field('View Clearance', ('prop', 'draw_clearance', ''))])
        rows += [[field('Root Rise', ('prop', 'draw_rise', ''))]]
        if ref:
            rows.append([field('Stay Out Of Head', ('prop', 'draw_clear_head', ''))])   # (ours, 1.2.114: RiseStroke)
        rows += [[GAP],
                 [fitted(context, 'Simplify', simp, width=max(2 * per, item_need(context, simp)))]]
        if hm.draw_simplify_mode == 'COUNT':
            rows.append([field('Anchors', ('prop', 'draw_count', ''))])
        elif hm.draw_simplify_mode == 'TOLERANCE':
            rows.append([field('Tolerance', ('prop', 'draw_simplify', ''))])
    elif context.scene.hairmesh.draw_mode == 'LOCK':
        rows += [[GAP], [field('Width', ('prop', 'lock_width', ''))],
                 [field('Starts', ('label', lock_start_text(P, select.current(context)[2]), 'NONE'))]]
    rows = align_fields(rows)
    if not cols_fit(context, rows[0][0][1], room):                  # (a long group name: the line as a paragraph, never cut, Change Group under it)
        rows[0:1] = [[text(f'New Curves Go To: {where[1]}', where[2])], [buttons(context, change)]]
    return rows


def lock_start_text(P, sel):
    """how the next lock starts with this selection (addDrawPoint 6209-6226): free; between 2 selected anchors; from 3 or
    more, a volume branch"""
    n = len(dict.fromkeys(a.id for a in select.anchors_of(P, sel))) if sel is not None else 0
    if n >= 3:
        return f'Branch From {n} Anchors'
    if n == 2:
        return 'Between 2 Anchors'
    return 'Free'


def register():
    bpy.utils.register_class(HAIRMESH_OT_draw_curve)
    bpy.utils.register_class(HAIRMESH_OT_draw_hover)
    bpy.utils.register_class(HAIRMESH_MT_draw_target)
    bpy.app.timers.register(_nav_refresh_later, first_interval=0.5)   # (Hair from Shapes: the user keyconfig is ready after the add-ons)


def unregister():
    bpy.utils.unregister_class(HAIRMESH_MT_draw_target)
    bpy.utils.unregister_class(HAIRMESH_OT_draw_hover)
    bpy.utils.unregister_class(HAIRMESH_OT_draw_curve)
