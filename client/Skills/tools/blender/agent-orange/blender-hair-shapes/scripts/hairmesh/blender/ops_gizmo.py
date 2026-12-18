# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""The anchor gizmo and Duplicate (3.8b; D11 (a) of docs/fase-3-plano-ciclo-nativo.md).

The original's gizmo (4404-4708) is three TransformControls on one proxy, one per tool: Move (E: arrows), Rotate (R:
rings), Scale (T: boxes), with W for world / local axes and X / Y / Z to lock an axis. Here:

  HAIRMESH_GGT_anchors   the GizmoGroup of the Hair Shapes tool (bl_widget): Blender's own arrows, dials and boxes on the
                         selected anchors, the pivot on their median point (the original's on the LAST one selected, gizmoTargets 4567), the axes of the
                         world or of the curve's frame (localFrame 6559); since 3.8d also on selected items (curves,
                         walls, groups: the anchors inside them, the pivot at the center of their box, 4568-4588; the
                         Local axes the last item's, 4548; their own rotations turned on release, rotateOwnAxes 6564;
                         since 4.0 the converted meshes inside follow, baked on release, 4646: MeshFollow).
                         Shown only with the tool active, in Select, with something selected and a gizmo mode on.
  hairmesh.gizmo_drag    what a handle runs (target_set_operator): the modal drag. The proxy follows the mouse as
                         TransformControls makes it (an axis line, the view plane, a ring, scaleFromScreen 6627), and the
                         model changes through the core (edit.gizmoMatrix / gizmoStep / gizmoSlide: bit for bit with the
                         original). One undo step on release; Esc or the right button go back to where it started, as
                         the direct drag of 3.3. The live walls follow with the same debounce (live.schedule). Moving one
                         anchor ends in the weld pie (checkWeld, 6670). The non-modal form (execute) takes the mode,
                         the axes, the locks, Ctrl / Shift and the proxy's change (delta / axis + angle / scale), as the
                         harness's `gizmo` op, and an optional pivot: tests and the stress test.
  hairmesh.gizmo_move / gizmo_rotate / gizmo_scale   the modes (the original's E / R / T; pressed again: off)
  hairmesh.gizmo_space / gizmo_lock                  W (world / local) and X / Y / Z of the original, as buttons
  hairmesh.duplicate     Shift+D: duplicateSelection (14132), one undo step, the copy's anchors selected (no drag:
                         the original starts none)

The gizmo's axes are the MODEL's (the original's x, y, z under the root): with the root unrotated, model x is
Blender's X (red), model y Blender's Z (blue) and model z Blender's -Y (green); the locks and the handles are named by
the Blender axis they show as."""
import math

import bpy
from bpy.props import BoolProperty, BoolVectorProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty
from mathutils import Matrix, Vector

from ..core import curves as CM, duplicate as DUP, edit, effects, groups as G, weld as W
from ..core.hairmesh_io import defaultStep
from ..core.mat4 import applyQuaternion
from ..core.selection import Selection
from ..core.vec3 import V3
from . import draw as drawmod, live, modal_keys, owner, select, session, wording
from .coords import f32, to_blender
from .ops_draw import NAV_EVENTS

MODES = (('NONE', 'Off', 'No gizmo on the selection', 'BLANK1', 0),
         ('TRANSLATE', 'Move', 'Move the selection with arrows', 'EMPTY_ARROWS', 1),
         ('ROTATE', 'Rotate', 'Turn the selection with rings', 'DRIVER_ROTATIONAL_DIFFERENCE', 2),
         ('SCALE', 'Scale', 'Scale the selection with boxes', 'MOD_LENGTH', 3))
SPACES = (('WORLD', 'World', 'The gizmo follows the axes of the world', 'WORLD', 0),
          ('LOCAL', 'Local', "The gizmo follows the axes of the last anchor's curve and its groups (their own rotation from the file)", 'ORIENTATION_LOCAL', 1))
CORE_MODE = {'TRANSLATE': 'translate', 'ROTATE': 'rotate', 'SCALE': 'scale'}
# a Blender axis shown by the gizmo -> the model axis it is (the root unrotated: (x, y, z)_three -> (x, -z, y)_blender)
MODEL_AXIS = {'X': 'x', 'Y': 'z', 'Z': 'y'}
UNIT = {'x': V3(1, 0, 0), 'y': V3(0, 1, 0), 'z': V3(0, 0, 1)}
NEED_ANCHORS = 'The gizmo moves the selection: select anchors (click one, Shift+click adds, or drag a box), curves, walls or a group (the Hair Shapes Outliner, O)'
NEED_SELECT = 'The gizmo works in the Select sub-tool (key 1)'
HEADER = 'Hair Shapes Gizmo'
KEYS = ((('LMB Drag',), 'Move the Handle'), (('Ctrl',), 'Uniform Scale'), (('Shift',), '0.1 Steps / Slide Along Curve'), (('RMB', 'Esc'), 'Cancel'))


DRAG = None                                                       # (root name, pos, quat) of the proxy while a drag runs (3.8d): the handles stay on it


def has_anchors(context):
    """anything the gizmo can act on is selected (3.8d: anchors or items)"""
    return select.has_any(context.scene.hairmesh)


def blocked_reason(context):
    """why the gizmo and G / R / S cannot act on the Hair Shapes selection now, or None (3.8d): nothing selected, no
    project, or what edit.gizmoBlocked says (imported meshes inside: phase 5; nothing that moves)"""
    hm = context.scene.hairmesh
    if not select.has_any(hm):
        return NEED_ANCHORS
    root, P, sel = select.current(context)                          # (an unreadable project text: no project, never an error per redraw)
    if P is None:
        return 'No Hair Shapes project in this scene'
    if not (sel.items or sel.anchors):
        return NEED_ANCHORS
    return wording.core(edit.gizmoBlocked(select.gizmo_targets(P, sel)))


# R and S that would change nothing (lot 1.0.2, issue #1; lot 1.4b, item 4): G / R / S and the gizmo's handles start no
# modal and say why; the gizmo's mode buttons are dimmed with it (effects.rotateActs / scaleActs, by the effect)
ONE_ANCHOR = 'Rotate needs 2 or more anchors: one anchor turns about itself'
SCALE_ONE_ANCHOR = 'Scale needs 2 or more anchors: one anchor scales about itself'


def still_why(P, tg, mode):
    """why a turn or a scale of these targets about their pivot would change nothing, or None; mode: the gizmo's
    (ROTATE / SCALE) or G / R / S's (rotate / scale)"""
    m = mode.upper()
    if m == 'ROTATE' and not effects.rotateActs(P, tg):
        return ONE_ANCHOR
    if m == 'SCALE' and not effects.scaleActs(P, tg):
        return SCALE_ONE_ANCHOR
    return None


def still_modes(context):
    """the gizmo modes that would change nothing on the Hair Shapes selection now (a set of ROTATE / SCALE); empty when
    the gizmo cannot act at all (blocked_reason says that)"""
    try:
        _r, P, sel = select.current(context)
        tg = select.gizmo_targets(P, sel) if P is not None and sel else None
    except Exception:                                               # (a tooltip or a redraw never raises)
        return set()
    if tg is None:
        return set()
    return {m for m in ('ROTATE', 'SCALE') if still_why(P, tg, m)}


def mode_why(context, mode):
    """why the gizmo's `mode` cannot act on the selection now, or None"""
    why = blocked_reason(context)
    if why is None and mode in still_modes(context):
        why = ONE_ANCHOR if mode == 'ROTATE' else SCALE_ONE_ANCHOR
    return why


def blocked_short(why):
    """a short form of blocked_reason for a menu row (a menu widens to its longest row; the tooltips say it whole)"""
    if why == NEED_ANCHORS:
        return 'Nothing selected: click an anchor, a curve or a wall; a group in the Outliner (O)'
    if why.startswith('Imported meshes'):
        return 'Imported meshes cannot be transformed directly: select curves or walls'
    return why.split('. ')[0]


# (x, y, z)_three -> (x, -z, y)_blender as a matrix: a model matrix M shows in Blender as AXES @ M @ AXES⁻¹
AXES = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))


def blender_matrix(Mx):
    """a Mat4 of the model (three.js, column-major elements) as the Blender matrix it is under the root"""
    e = Mx.e
    return AXES @ Matrix([[e[i], e[i + 4], e[i + 8], e[i + 12]] for i in range(4)]) @ AXES.inverted()


class MeshFollow:
    """4.0 (D4.11): the converted meshes of a drag (st.meshes). While it runs, their objects show the drag's matrix
    (the original: m.obj.matrix = M, 4674) — the data is not touched; on release the matrix is baked into the mesh
    items (edit.bakeMeshes, 4646) and the objects are back at the identity, refilled from the new data by
    live.update (meshes.sync, a new token); a cancel only puts the objects back."""

    def __init__(self, root, st):
        from . import meshes
        obs = meshes.mesh_objects(root) if st.meshes else {}
        self.root = root.name
        self.names = [obs[m.id].name for m in st.meshes if m.id in obs]   # (names, never the objects: an undo may free them)
        self.ptr = {n: bpy.data.objects[n].as_pointer() for n in self.names}   # (a file loaded since: another object of that name is left alone)
        self.baked = []                                            # (what the release baked: commit_release)
        self.start = {n: bpy.data.objects[n].matrix_basis.copy() for n in self.names}   # (identity, unless the user moved the object with Blender's own G)

    def _obs(self):
        return [ob for n in self.names if (ob := bpy.data.objects.get(n)) is not None and ob.as_pointer() == self.ptr[n]]

    def show(self, Mx):
        if self.names:
            B = blender_matrix(Mx)
            for ob in self._obs():
                ob.matrix_basis = self.start[ob.name] @ B

    def reset(self):
        for ob in self._obs():
            ob.matrix_basis = self.start[ob.name]

    def bake(self, P, st, Mx):
        self.baked = edit.bakeMeshes(P, st, Mx) if st.meshes else []
        self.reset()
        return self.baked


def commit_release(context, root, P, baked):
    """the release of a drag (the gizmo's, G / R / S's; modal and not): the text written (one undo step) and the
    preview rebuilt, the meshes it baked kept through that update and then while their walls stay as they are
    (meshes.baking / baked: a pending mesh moved alone stays where it went; Convert never reuses a baked data)"""
    from . import meshes
    session.save_project(root, P)
    if baked:
        meshes.baking(root, P, baked)
    live.update(context, root)
    if baked:
        meshes.baked(root, P)


def set_drag(pos, quat, root=None):
    """the proxy of a running drag (gizmo or G / R / S) of the project `root`: the handles are drawn there, as
    TransformControls draws the proxy it moves (updateGizmo places it only when no drag runs, 4705) — the targets' box
    moves under a turn"""
    global DRAG
    DRAG = (root.name if root is not None else (DRAG[0] if DRAG else None), pos.clone(), quat.clone()) if pos is not None else None


def shown(context):
    """the gizmo shows: the tool active in Select, a mode on, something selected, a project (the GizmoGroup's poll)"""
    from . import tool
    hm = context.scene.hairmesh
    return (hm.gizmo_mode != 'NONE' and hm.subtool == 'SELECT' and has_anchors(context) and owner.visible(context)
            and tool.is_active(context) and session.find_root(context) is not None)


def locks(hm):
    """the locked axes as the core reads them (S.axisLock: model axes)"""
    return {MODEL_AXIS['X']: hm.gizmo_lock_x, MODEL_AXIS['Y']: hm.gizmo_lock_y, MODEL_AXIS['Z']: hm.gizmo_lock_z}


def frame(P, tg, space):
    """(pivot, quaternion): where the proxy sits and its axes (gizmoTargets 6576, localFrame 6559), for the targets tg"""
    q = edit.localFrame(P, [] if tg.items else tg.anchors, tg.items) if space == 'LOCAL' else edit.Quat()
    return tg.pivot.clone(), q


def targets(P, sel, report=None):
    """the gizmo's targets of the selection, or None with the reason reported (edit.gizmoBlocked: imported meshes
    inside it are phase 5; the converted ones move since 4.0)"""
    tg = select.gizmo_targets(P, sel) if P is not None else None
    why = wording.core(edit.gizmoBlocked(tg)) if (P is not None and (sel.items or sel.anchors)) else NEED_ANCHORS
    if why is not None:
        if report is not None:
            report({'INFO'}, why)
        return None
    return tg


def axis_world(root, q, ax):
    """the direction Blender axis `ax` (X / Y / Z) of the frame q takes in the world (unit), and its model direction"""
    d = applyQuaternion(edit.AXIS_LOCAL[ax].clone(), q)
    m = root.matrix_world.to_3x3() @ Vector(to_blender(d))
    return (m.normalized() if m.length > 0 else Vector((0, 0, 1))), d


def pivot_world(root, p):
    return root.matrix_world @ Vector(to_blender(p))


# the status bar while ONE curve end is dragged — where it can go (the owner's rule, 02/12: the gesture decides)
ATTACH_HINT = ((), 'Release Over an Anchor: Weld · Over a Curve: Attach')


def weld_by_hand():
    """Hair from Shapes 1.2.150: False. Weld Ends left the Viewport tab (the owner: the add-on makes real hair, not
    stylized meshes): a dragged anchor lights no anchor, the weld pie never opens on a release, and a drawn curve's
    end welds into nothing. Scene.hairmesh.weld_ends stays registered for old files and scripts, unread. Welds made
    on purpose keep working: Zip, the crown, X-junctions, Curve Between, a Lock from selected anchors, hairmesh.weld"""
    return False


def attach_by_hand():
    """Hair from Shapes 1.2.150: False. Attach Ends left the Viewport tab: a dragged or drawn end never attaches to a
    curve's body. An end attached in an older file stays attached and still slides along its curve when dragged
    (Ctrl + drag too); dragged off it, it comes off. Scene.hairmesh.attach_ends stays registered, unread"""
    return False


def drag_targets(P, anchors, view=None):
    """the curves the drag of ONE curve end may attach it to (attach.targets: a curve of any group, shown or hidden by its
    group's Auto mode; not a disc's ring, a service curve, a curve through the end nor one hanging on it); none with the
    Display's Curves off, nor the connectors of a crown whose eye is closed. With the drag's `view`, kept on it while
    the model's items and anchors (Project.gen) and their eyes stay and the end stays held or free: a drag moves
    anchors only"""
    from ..core import attach as AT
    from . import pick
    if len(anchors) != 1 or not pick.curves_shown(P):              # (the connectors' c.obj.visible holds S.showCurves, 16483)
        return []
    key = (id(P), P.gen, anchors[0].id, anchors[0].att is None, tuple(i.id for i in P.items.values() if not i.visible))   # (an eye turned off hides what it holds)
    kept = getattr(view, 'hm_targets', None)
    if kept is not None and kept[0] == key:
        return kept[1]
    gone = G.hiddenCrownCurves(P)
    out = [c for c in AT.targets(P, anchors[0]) if c.id not in gone]
    if view is not None:
        try:
            view.hm_targets = (key, out)
        except AttributeError:
            pass
    return out


def drag_connectors(P, anchors, view=None):
    """the crown connectors among drag_targets: 4.4 shows them all while ONE curve end is dragged, whatever the
    selection or the groups' modes (the eye of a crown hides its own, the Display's Curves off hides them all)"""
    return [c for c in drag_targets(P, anchors, view) if c.conn]


def drag_weld_pool(view, P, sel, anchors):
    """the anchors a drag may weld onto (S.anchorList), with the anchors of the crown connectors it shows (a loose
    curve's group mode hides the connectors, the drag draws them and their anchors — the anchors drawn are candidates
    too, else the root always went to Attach)"""
    pool = view.anchors(sel)
    have = {a.id for a in pool}
    extra = []
    for c in drag_connectors(P, anchors, view):
        for a in c.anchors:
            if a.id not in have:
                have.add(a.id); extra.append(a)
    return pool + extra if extra else pool


HOVER_TRIES = 4                                                     # (the curves under the end whose point there the head hides, tried before giving up)
# the head hides a curve's point from the release only when its hit comes before the point by more than this, of the
# head's scale: a curve lying on the head runs a little under its surface between its anchors (a crown's connector up
# to 10 %), a curve behind the head lies 40 % and more away (the original's 0.2 %, Shift + drag's, would hide the first)
SIGHT_DEPTH = 0.2
ON_CURVE = 1e-4                                                     # (of the head's scale: the end lies on the curve, where a slide left it — under the attach tolerance, 0.2 %)


def _occluder(view):
    """the view's `occluded(point)` (View.occluder: the head hides the point; None without a head or with Blender's
    X-Ray), made once for the drag — the view lives as long as it"""
    if getattr(view, 'hm_occluder_made', False):
        return view.hm_occluder
    f = getattr(view, 'occluder', None)
    o = f(depth=SIGHT_DEPTH) if f is not None else None
    try:
        view.hm_occluder = o; view.hm_occluder_made = True
    except AttributeError:
        pass
    return o


def hovered(view, P, a, cand=None):
    """the curve under the dragged end among the ones it may attach to (pickCurve over them, the curves' pick radius),
    in sight: a curve whose point under the end the head hides is passed over for the next one (as Shift + drag sees
    only what is in sight); the curve the end lies on (Shift slid it along) is as much in sight as the end; or None"""
    from ..core.geom import pointOnCurve
    from . import pick
    from .ops_select import PICK_CURVE_PX
    cand = drag_targets(P, [a], view) if cand is None else cand
    s = view.project(a.pos) if cand else None
    if s is None:
        return None
    for _ in range(HOVER_TRIES):
        ch = pick.pick_curve(cand, view.project, s[0], s[1], view.px(PICK_CURVE_PX))
        if ch is None:
            return None
        occ = _occluder(view)                                       # (made at the first curve under the end: the head's triangles, kept on the project)
        if occ is None or not occ(ch['point']):
            return ch['curve']
        c = ch['curve']; q = pointOnCurve(c, W.nearestT(c, a.pos))
        if q is not None and q.distanceTo(a.pos) <= ON_CURVE * P.S.scale:
            return c                                                # (the end on it: where Shift + drag left it)
        cand = [c for c in cand if c is not ch['curve']]
    return None


def drop_choice(view, P, sel, a, cand=None, pool=None):
    """where ONE dragged end goes when released (the owner's rule, 02/12): over an anchor — the weld candidate, an
    anchor of the curve under it too (a middle anchor never attaches) — ('weld', b); over the body of a curve it may
    attach to, ('attach', the curve); else None. `cand` and `pool` (the Draw's ends, end_choice): the curves it may go
    on and the anchors it may weld onto, when `a` is not yet an end of a curve"""
    h = hovered(view, P, a, cand)
    pool = drag_weld_pool(view, P, sel, [a]) if pool is None else pool
    if h is not None:
        have = {x.id for x in pool}
        pool = pool + [x for x in h.anchors if x.id not in have and x is not a]
    b = find_weld(view, P, a, pool)
    if b is not None:
        return ('weld', b)
    return ('attach', h) if h is not None else None


def attach_preview(view, P, anchors):
    """while ONE curve end is dragged (Select, G, the gizmo): every crown's connectors show (4.4, whatever the selection
    or the groups' modes), the curve under the end shows too, and a dot on it says where the end would attach — gone
    out of reach and while the weld pie would win (the candidate anchor is the one lit then: an anchor of that curve
    too); the status bar says where the end can go"""
    from mathutils import Vector
    from ..core.geom import pointOnCurve
    from . import modal_keys
    if not attach_by_hand():                                        # (1.2.150: no dot, no curve lit, nothing said)
        drawmod.connectors_on = False; drawmod.attach_curve = None; drawmod.attach_dot = None
        modal_keys.hint(bpy.context, None)
        return
    cand = drag_targets(P, anchors, view)
    drawmod.connectors_on = any(c.conn for c in cand)
    modal_keys.hint(bpy.context, ATTACH_HINT if cand else None)
    dot = None; under = None
    if cand:
        a = anchors[0]; h = hovered(view, P, a, cand)
        if h is not None:
            under = h.id
            if drawmod.weld_cand is None:
                b = find_weld(view, P, a, [x for x in h.anchors if x is not a])
                if b is not None:
                    drawmod.weld_cand = b.id                       # (released here it welds: the anchor lit, no dot)
            if drawmod.weld_cand is None:
                q = pointOnCurve(h, W.nearestT(h, a.pos))
                if q is not None:
                    dot = tuple(view.root.matrix_world @ Vector(to_blender(q)))
    drawmod.attach_curve = under
    drawmod.attach_dot = dot


def drawn_curves(P, sel):
    """(shown, drawn): the hair curves the viewport shows now, as the draw handler does (draw._batches) — by their
    group's mode, the group of the curve being drawn counting as active (S.drawing): their anchors are drawn —, and of
    them the curves drawn on screen (a service curve only while selected; none with the Display's Curves off)"""
    from . import pick
    d = drawmod.drawing
    shown = G.shownCurves(P, sel.items, sel.anchors, P.items.get(d) if d is not None else None, None, drawmod.snap_curve)[0]
    return shown, (G.visibleCurves(shown, sel.items) if pick.curves_shown(P) else [])


def new_end_targets(P, view, exclude=(), drawn=None):
    """the curves a new curve end may go on (the Draw's ends, lot 1.4c phase 2b): those an end of a curve whose ids are
    `exclude` may attach to (attach.targets: canReceive, none of them, none hanging on them), among the curves drawn on
    screen (`drawn`, drawn_curves' second: a curve a group's Auto mode hides takes no end — question 10 of the stop of phase
    2b, the owner's answer B; the drag of an end, drag_targets, still reaches every curve); kept on the view while the
    model's items and anchors, their eyes and the curves drawn stay"""
    from ..core import attach as AT
    ex = frozenset(exclude)
    shown = frozenset(c.id for c in drawn) if drawn is not None else None
    key = (id(P), P.gen, ex, shown, tuple(i.id for i in P.items.values() if not i.visible))
    kept = getattr(view, 'hm_new_targets', None)
    if kept is not None and kept[0] == key:
        return kept[1]
    pool = drawn if drawn is not None else P.curves()
    gone = G.hiddenCrownCurves(P)
    out = [c for c in pool if c.id not in ex and c.id not in gone and AT.canReceive(P, c) and not AT.dependsOn(P, c, ex)]
    try:
        view.hm_new_targets = (key, out)
    except AttributeError:
        pass
    return out


def end_choice(view, P, sel, a, exclude=()):
    """where a curve end the Draw places at `a` goes (lot 1.4c, phase 2b: the release's choice, drop_choice, for the
    end of the curve being drawn): ('weld', anchor), ('attach', curve) or None. `a` may be an anchor of no curve yet
    (the cursor before a click: a probe at the point the click would place); `exclude`, the ids of the curve being
    drawn: none of its own anchors nor itself. Only what is drawn on screen: the curves drawn_curves gives and their
    anchors (the close of lot 1.4c: a curve the Auto mode hides neither welds nor attaches the end)"""
    ex = set(exclude)
    own = {x.id for i in ex if (c := P.items.get(i)) is not None for x in c.anchors}
    shown, drawn = drawn_curves(P, sel)
    cand = new_end_targets(P, view, ex, drawn)
    have = set(own); pool = []
    for x in edit.anchorList(P, sel.items, sel.anchors, shown={c.id for c in shown}):   # (the anchors drawn: rebuildAnchors, as View.anchors with the curve being drawn)
        if x.id not in have and x is not a:
            have.add(x.id); pool.append(x)
    return drop_choice(view, P, sel, a, cand=cand, pool=pool)


def end_preview(view, P, choice, a):
    """the highlight of `choice` (end_choice) for the end at `a`: the anchor it would weld into lit (magenta), or the
    curve it would attach to shown with the dot where (green) — as the drag's; None clears them"""
    from mathutils import Vector
    from ..core.geom import pointOnCurve
    drawmod.weld_cand = choice[1].id if choice and choice[0] == 'weld' else None
    drawmod.attach_curve = drawmod.attach_dot = None
    if choice and choice[0] == 'attach':
        h = choice[1]; q = pointOnCurve(h, W.nearestT(h, a.pos))
        drawmod.attach_curve = h.id
        if q is not None:
            drawmod.attach_dot = tuple(view.root.matrix_world @ Vector(to_blender(q)))


def end_preview_clear():
    drawmod.weld_cand = None; drawmod.attach_curve = None; drawmod.attach_dot = None


def attach_drag_end():
    from . import modal_keys
    drawmod.connectors_on = False; drawmod.attach_dot = None; drawmod.attach_curve = None
    modal_keys.hint(bpy.context, None)


def slide_held(view, P, anchors):
    """the plain drag of ONE attached end: while the end stays within the curves' pick radius of the curve that holds
    it (on screen), it slides along it — on the point of that curve nearest to where the drag puts it; farther, it
    comes off with the notice and follows the drag (since 1.2.150 a release attaches it nowhere)."""
    from ..core import attach as AT
    from ..core.geom import pointOnCurve
    from . import pick
    from .ops_select import PICK_CURVE_PX
    if len(anchors) != 1 or anchors[0].att is None:
        return False
    a = anchors[0]; h = P.items.get(a.att.c)                       # (1.2.150: an end attached before slides along its curve, as with Attach Ends on)
    if h is None or h.type != 'curve' or len(h.samples) < 2:
        return False
    s = view.project(a.pos)
    ch = pick.pick_curve([h], view.project, s[0], s[1], view.px(PICK_CURVE_PX)) if s is not None else None
    if ch is None:
        a.att = None; a.attPos = None
        live.notify(bpy.context, AT.CAME_OFF_CONNECTOR if h.conn else AT.CAME_OFF, header=True)
        return False
    t = W.nearestT(h, ch['point']); q = pointOnCurve(h, t)
    if q is None:
        return False
    a.pos.copy(q); a.att.t = t; a.attPos = q.clone()
    CM.markAnchorsDirty(P, [a])
    return True


def refused_under(view, P, a, at=None):
    """the release of ONE dragged end that neither welds nor attaches: when a curve it may not go on lies under it, in
    sight — a service curve, one hanging on the end (a loop), the live mirror image of a curve (the owner, 02/12: the
    preview is no target) — why (attach.refusal, attach.NOT_IMAGE), else None. An end that is also an anchor of a
    service curve never attaches (the owner's answer to question 6 of the stop, 03/12): it says so only where a free
    end would have attached — over the body of a curve that may hold an end, in sight, with no anchor to weld onto
    (question 16 of the stop of phase 2b, the owner's answer B: a plain move of it near another curve says nothing).
    Looked for at the release only. `at` (the Draw's ends): the model point under the cursor, where to look instead of
    the end's."""
    from ..core import attach as AT
    from ..core.convert import mirrorPt
    from . import pick
    from .ops_select import PICK_CURVE_PX
    if not AT.isEnd(P, a):
        return _service_weld_why(view, P, a) if AT.serviceWeld(P, a) is not None and at is None else None
    s = view.project(a.pos if at is None else at)
    if s is None:
        return None
    r = view.px(PICK_CURVE_PX); occ = _occluder(view)
    mine = {c.id for c in edit.curvesWith(P, a)}
    f = getattr(view, 'curves', None)
    shown = [c for c in (f() if f is not None else []) if c.id not in mine]
    have = {c.id for c in shown}
    shown += [c for c in P.curves() if c.id not in have and c.id not in mine and (c.ring or c.junc or c.path) and edit.isVisible(P, c)]   # (a service curve is drawn with its owner)
    shown = [c for c in shown if len(c.samples) >= 2]
    ch = pick.pick_curve(shown, view.project, s[0], s[1], r) if shown else None
    if ch is not None and (occ is None or not occ(ch['point'])):
        return AT.refusal(P, a, ch['curve'])
    for ax in ('x', 'y', 'z'):
        cs = [c for c in shown if AT.imageAxis(P, c) == ax]
        if not cs:
            continue
        ch = pick.pick_curve(cs, lambda p, _ax=ax: view.project(mirrorPt(P, p, _ax)), s[0], s[1], r)
        if ch is not None:
            return AT.NOT_IMAGE.format(name=ch['curve'].name)
    return None


def _service_weld_why(view, P, a):
    """refused_under for an end that is also an anchor of a service curve: why it did not attach (attach.NOT_WELDED),
    only when a free end released here would have — over the body of a curve shown that may hold an end, in sight
    (hovered), with no anchor near to weld onto (drop_choice's weld first) —, else None"""
    from ..core import attach as AT
    mine = {c.id for c in edit.curvesWith(P, a)}
    f = getattr(view, 'curves', None)
    cand = [c for c in (f() if f is not None else []) if c.id not in mine and AT.canReceive(P, c) and not AT.dependsOn(P, c, mine)]
    h = hovered(view, P, a, cand) if cand else None
    if h is None:
        return None
    sel = select.load(view.context.scene.hairmesh).prune(P)
    pool = view.anchors(sel)
    have = {x.id for x in pool}
    pool = pool + [x for x in h.anchors if x.id not in have]
    if find_weld(view, P, a, [x for x in pool if x is not a]) is not None:
        return None
    return AT.refusal(P, a, h)


def attach_on_release(view, P, sel, anchors, report=None):
    """the release of ONE dragged end over the body of a curve it may attach to (no anchor near: drop_choice): attached
    there, in memory, before the release's save — one undo step. Returns the ids of the curves through the end (to be
    touched), or None when it did not attach."""
    from ..core import attach as AT
    if len(anchors) != 1 or not attach_by_hand():                   # (1.2.150: a release never attaches)
        return None
    a = anchors[0]
    ch = drop_choice(view, P, sel, a)
    if ch is None:
        why = refused_under(view, P, a)                             # (over a curve it may not go on: the release says why)
        if why is not None and report is not None:
            report({'INFO'}, why)
        return None
    if ch[0] != 'attach':
        return None
    ids = [c.id for c in edit.curvesWith(P, a)]
    msg = AT.attachTip(P, a, ch[1])
    if report is not None:
        report({'INFO'}, msg)
    return ids


def release_one(view, P, sel, anchors, report=None):
    """the release of a drag of ONE anchor (Select, G / E, the gizmo), before its save: over the body of a curve the end
    may go on, it attaches there (attach_on_release; the curves through it touched). Returns the id of the curve it
    attached to, or None. A release that attached asks no weld after it (check_weld): the end moved onto the curve
    and may sit near one of its anchors now"""
    ids = attach_on_release(view, P, sel, anchors, report)
    if not ids:
        return None
    live.touch(view.root, ids)
    return anchors[0].att.c


def attach_replay(P, anchors, cid):
    """Adjust Last Operation of a G / E or gizmo release that attached: the modal keeps the curve (`attach_to`) and a
    move that ends on it, so execute attaches the moved end to it again — when it is still a curve the end may go on
    and the move puts the end on it, within the tolerance (a move changed in the panel that leaves it: no attachment).
    An end held by another curve before the drag (the undo put it back there) is let go first, as the drag did: only a
    free end attaches on a release. Returns the ids of the curves through the end (to be touched), or None."""
    from ..core import attach as AT
    from ..core.geom import pointOnCurve
    if cid < 0 or len(anchors) != 1:
        return None
    a = anchors[0]; c = P.items.get(cid)
    held = (a.att, a.attPos, a.attSig)
    a.att = None; a.attPos = None; a.attSig = None
    t = q = None
    if c is not None and c.type == 'curve' and c in AT.targets(P, a):
        t = W.nearestT(c, a.pos); q = pointOnCurve(c, t)
    if q is None or q.distanceTo(a.pos) > AT.tol(P):
        a.att, a.attPos, a.attSig = held                            # (not attached again: the end as the undo left it)
        return None
    ids = [x.id for x in edit.curvesWith(P, a)]
    AT.attachTip(P, a, c, t)
    return ids


ATTACH_TO = 'The curve the release attached the end to (Adjust Last Operation attaches it again)'


def find_weld(view, P, a, pool):
    """the weld candidate of the dragged anchor `a` among `pool` (findWeldCandidate), within WELD_PX at the interface's
    Resolution Scale (as picking an anchor or a curve, View.px); none since 1.2.150 (weld_by_hand)"""
    if not weld_by_hand():
        return None
    return W.findWeldCandidate(P, a, pool, view.project, view.px(W.WELD_PX))


def check_weld(view, P, sel, a):
    """checkWeld (7340) after a drag of one anchor (the gizmo, 4657; G, 3.8c; Select): the weld pie when another anchor
    is close — one of the curve under it too (drop_choice); released over the body of a curve, the end was attached
    already (attach_on_release, before the save). Returns whether the pie was asked for."""
    from . import ops_weld
    if not weld_by_hand():                                          # (1.2.150: released where it is, nothing asked)
        ops_weld.pending = None
        return False
    if a.att is None:
        ch = drop_choice(view, P, sel, a)
    else:                                                           # (attached: it may weld, it attaches nowhere else)
        b = find_weld(view, P, a, drag_weld_pool(view, P, sel, [a]))
        ch = ('weld', b) if b is not None else None
    if ch is None or ch[0] != 'weld':
        ops_weld.pending = None
        return False
    ops_weld.ask_weld(a, ch[1], P)
    bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', name=ops_weld.HAIRMESH_MT_weld_pie.bl_idname)
    return True


class _Undo:
    """what a cancel needs to put back: where every anchor started and the frozen handles of the moved anchors
    (gizmoStep turns them by increments, so they are kept whole)"""

    def __init__(self, P, anchors):
        self.pos = [(a, a.pos.clone()) for a in anchors]
        ids = {a.id for a in anchors}
        self.ovr = [(o, o.in_.clone() if o.in_ is not None else None, o.out.clone() if o.out is not None else None)
                    for c in P.curves() for aid, o in c.ovr.items() if aid in ids]
        # (4.2c, item 2: the sample lists of the curves through them, put back with them — a curve resampled back to the
        # very list the row tables were built from is no change, so the Esc of a ring dragged rebuilds no lock)
        self.samples = [(c, c.samples, c.sample_key, c.arc) for c in P.curves() if any(a.id in ids for a in c.anchors)]
        from ..core.crowntool import syncSnapshot
        self.P = P; self.sync = syncSnapshot(P)                     # (4.3: what the crown's frame step moves during the drag — the pairs, the attached anchors)

    def restore(self):
        for a, p in self.pos:
            a.pos.copy(p)
        for o, i, u in self.ovr:
            if i is not None:
                o.in_.copy(i)
            if u is not None:
                o.out.copy(u)
        for c, s, k, arc in self.samples:
            c.samples = s; c.sample_key = k; c.arc = arc
        from ..core.crowntool import syncRestore
        syncRestore(self.P, self.sync)
        attach_drag_end()


class HAIRMESH_OT_gizmo_drag(bpy.types.Operator):
    """Drag the gizmo of the Hair Shapes selection — anchors, curves, walls or a group (move along an axis or in the view, turn about an axis or the view, scale along an axis or evenly); Esc or right click cancels"""
    bl_idname = 'hairmesh.gizmo_drag'
    bl_label = 'Hair Shapes Gizmo'
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(name='Mode', items=MODES[1:], default='TRANSLATE', options={'SKIP_SAVE'})
    axis: EnumProperty(name='Axis', description='The handle: an axis of the gizmo (by the Blender axis it shows as), the view, or (non-modal) a vector of the model',
                       items=(('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', ''), ('VIEW', 'View', 'The view plane / ring / uniform scale'), ('VECTOR', 'Vector', 'Non-modal: axis_vector (model space)')), default='X', options={'SKIP_SAVE'})
    # the non-modal form (tests, the stress test): the proxy's change, in the MODEL's space (the original's axes, Y up)
    space: EnumProperty(name='Axes', items=SPACES, default='WORLD', options={'SKIP_SAVE'})
    delta: FloatVectorProperty(name='Delta', description='Move: the proxy moved by this (model space)', size=3, default=(0.0, 0.0, 0.0), options={'SKIP_SAVE'})
    angle: FloatProperty(name='Angle', description='Rotate: radians about the axis', default=0.0, options={'SKIP_SAVE'})
    axis_vector: FloatVectorProperty(name='Axis Vector', description='Rotate about this unit vector (model space; axis VECTOR)', size=3, default=(0.0, 1.0, 0.0), options={'SKIP_SAVE'})
    scale: FloatVectorProperty(name='Scale', description='Scale: the proxy scale along the gizmo axes (model x, y, z)', size=3, default=(1.0, 1.0, 1.0), options={'SKIP_SAVE'})
    lock_model: BoolVectorProperty(name='Lock (Model Axes)', description='Non-modal: the locked axes x, y, z of the model', size=3, default=(False, False, False), options={'SKIP_SAVE'})
    ctrl: BoolProperty(name='Ctrl', description='Scale: uniform (the axis that changed most)', default=False, options={'SKIP_SAVE'})
    shift: BoolProperty(name='Shift', description='Scale: 0.1 steps · Move one anchor: slide along the nearest curve', default=False, options={'SKIP_SAVE'})
    use_pivot: BoolProperty(name='Pivot', description='Non-modal: turn / scale about `pivot` instead of the median point of the selected anchors', default=False, options={'SKIP_SAVE'})
    pivot: FloatVectorProperty(name='Pivot', description='Model space', size=3, default=(0.0, 0.0, 0.0), options={'SKIP_SAVE'})
    attach_to: IntProperty(name='Attach To', description=ATTACH_TO, default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return owner.visible(context) and session.find_root(context) is not None

    @classmethod
    def description(cls, context, properties):
        return blocked_reason(context) or cls.__doc__

    # ---- the drag (a handle of the gizmo) ----
    def invoke(self, context, event):
        from .ops_select import View
        v = View.of(context)
        if v is None:
            return self.execute(context)
        sel = select.load(context.scene.hairmesh).prune(v.P)
        tg = targets(v.P, sel, self.report)
        if tg is None:
            return {'CANCELLED'}
        still = still_why(v.P, tg, self.mode)
        if still:
            self.report({'INFO'}, still)                             # (no drag that changes nothing: the reason in the status bar)
            return {'CANCELLED'}
        hm = context.scene.hairmesh
        self.view = v; self.P = v.P; self.sel = sel
        self.st = edit.startGizmo(v.P, tg, CORE_MODE[self.mode], hm.gizmo_space.lower())
        self.undo = _Undo(v.P, tg.anchors)
        self.lk = locks(hm)
        self.m0 = (event.mouse_region_x, event.mouse_region_y)
        self.pos = self.st.pos.clone(); self.quat = self.st.quat.clone(); self.sc = V3(1, 1, 1)
        self.k = MODEL_AXIS.get(self.axis)                          # None: the view handle
        self.dir = applyQuaternion(edit.AXIS_LOCAL[self.axis].clone(), self.st.quat) if self.k else None
        self.cam = v.cam().clone().normalize()
        self.t0 = self._axis_param(event) if self.mode == 'TRANSLATE' and self.k else None
        self.hit0 = edit.planeHit(v.ray(event), self.st.pos, self.cam) if self.mode == 'TRANSLATE' and not self.k else None
        self.turn = 0.0; self.a_last = self._screen_angle(event) if self.mode == 'ROTATE' else None
        self.level_h = defaultStep(v.P)
        self.follow = MeshFollow(v.root, self.st); self.M = None   # (4.0: the converted meshes inside follow the drag)
        from .hold import RootHold
        self.roots_keep = RootHold(context, v.root, v.P, tg.anchors)   # (1.2.132, 1.2.154: a root moved slides over the scalp; 1.2.155: the rings and the boxes hold it too)
        from .snapping import Snapper
        self.snapper = Snapper.of(context, v, tg.anchors, self.follow.names) if self.mode == 'TRANSLATE' else None   # (1.2.150: Blender's snapping)
        set_drag(self.st.pos, self.st.quat, v.root)
        context.window_manager.modal_handler_add(self)
        live.header(context.area, HEADER, KEYS)
        return {'RUNNING_MODAL'}

    def _axis_param(self, event):
        """where the cursor's ray passes closest to the axis line through the pivot: the parameter along the axis
        (TransformControls drags along an axis on a plane holding it; the closest point is the same line)"""
        r = self.view.ray(event); o = r.origin; d = r.direction; a = self.dir; p = self.st.pos
        w = o.clone().sub(p); b = a.dot(d); den = 1 - b * b
        if abs(den) < 1e-9:                                         # the axis faces the camera: no line to follow
            return None
        return (a.dot(w) - b * d.dot(w)) / den

    def _screen_angle(self, event):
        c = self.view.project(self.st.pos)
        if c is None:
            return 0.0
        return math.atan2(event.mouse_region_y - c[1], event.mouse_region_x - c[0])

    def modal(self, context, event):
        try:
            return self._modal(context, event)
        except Exception:                                           # (an error mid-drag: everything back, no handles left on a stale proxy)
            self.cancel(context)
            try:
                live.header(context.area, None)
            except Exception:
                pass
            raise

    def _modal(self, context, event):
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            self._move(context, event)
            return {'RUNNING_MODAL'}
        if event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT', 'LEFT_CTRL', 'RIGHT_CTRL'}:
            self._move(context, event)                              # (Ctrl / Shift change the result at once, as keys[] in the original)
            return {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            return self._finish(context)
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            return self._cancel(context)
        if event.type in NAV_EVENTS:
            return {'PASS_THROUGH'}
        return {'RUNNING_MODAL'}

    def _move(self, context, event):
        st = self.st; v = self.view; P = self.P
        if self.mode == 'TRANSLATE':
            if self.k is not None and self.t0 is not None:
                t = self._axis_param(event)
                if t is None:
                    return
                self.pos = st.pos.clone().addScaledVector(self.dir, t - self.t0)
            else:
                h = edit.planeHit(v.ray(event), st.pos, self.cam)
                if h is None or self.hit0 is None:
                    return
                self.pos = st.pos.clone().add(h.sub(self.hit0))
            self._snap(event)
        elif self.mode == 'ROTATE':
            a = self._screen_angle(event)
            d = a - self.a_last
            d = (d + math.pi) % (2 * math.pi) - math.pi             # the shorter way round: the turns add up past 180°
            self.turn += d; self.a_last = a
            if self.k is not None:
                ang = self.turn if self.dir.dot(self.cam) < 0 else -self.turn   # counter-clockwise on screen = about the axis that points at the viewer
                space = 'local' if context.scene.hairmesh.gizmo_space == 'LOCAL' else 'world'
                self.quat = edit.gizmoRotation(st.quat, edit.AXIS_LOCAL[self.axis], ang, space)
            else:
                self.quat = edit.gizmoRotation(st.quat, self.cam.clone().negate(), self.turn, 'world')   # the view ring (axis E: the eye)
        else:
            self.sc = self._scale_from_screen(event)
        self.mods = (event.ctrl, event.shift)
        set_drag(self.pos, st.quat)
        M = edit.gizmoMatrix(st, self.pos, self.quat, self.sc, self.lk, event.ctrl, event.shift)
        edit.gizmoStep(P, st, M)
        self.M = M; self.follow.show(M)                             # (m.obj.matrix = M, 4674)
        one = self.mode == 'TRANSLATE' and len(st.list) == 1 and len(self.sel.anchors) == 1
        slid = None
        if one and event.shift:
            slid = edit.gizmoSlide(P, st, self.level_h)
            drawmod.snap_curve = slid.id if slid is not None else None
        elif st.snap is not None:
            st.snap = None; drawmod.snap_curve = None
        if slid is None and getattr(self, 'roots_keep', None) is not None:
            from .hold import aim_of
            free = self.mode == 'TRANSLATE' and self.k is None
            self.roots_keep.apply(P, aim_of(v) if free else None)   # (1.2.154: the roots back on the scalp; the view handle: under their place on screen; 1.2.155: a turn, a scale: over the nearest point)
        if self.mode == 'TRANSLATE' and slid is None:
            slide_held(v, P, st.list)                             # (an attached end slides along its curve, or comes off)
        edit.gizmoMoved(P, st)
        cand = None
        if self.mode == 'TRANSLATE' and len(st.list) == 1:          # S.weldCand (4694)
            cand = find_weld(v, P, st.list[0], drag_weld_pool(v, P, self.sel, st.list))
        drawmod.weld_cand = cand.id if cand is not None else None
        live.schedule(v.root.name)                                  # the live walls follow, at most every 0.25 s (D4)
        if self.mode == 'TRANSLATE':
            attach_preview(v, v.P, [a for a, _p in self.undo.pos])  # (4.4: the connectors and the Attach dot; a turn or a scale never attaches)
        context.area.tag_redraw()

    def _snap(self, event):
        """(1.2.150) Blender's snapping on the move: the proxy (and the anchors with it) onto the target near the cursor,
        along the handle's axis when one was grabbed; the Increment steps from where the move began (snapping.py)"""
        sn = getattr(self, 'snapper', None)
        if sn is None:
            return
        from .snapping import snapped
        st = self.st
        d = self.pos.clone().sub(st.pos)
        lead = len(st.list) - 1 if not st.items else -1
        got, _t = snapped(sn, event.mouse_region_x, event.mouse_region_y, st.starts, d, lead, [self.dir] if self.k is not None else None, None, event.ctrl)
        drawmod.snap_mark = tuple(sn.mark) if sn.mark is not None else None
        if got is not d:
            self.pos = st.pos.clone().add(got)

    def _scale_from_screen(self, event):
        """port of scaleFromScreen (6627), the screen in the original's convention (y down): the center (uniform):
        exp((dx - dy) / 250); an axis handle: its tip follows the pointer with a lever of at least 60 px"""
        st = self.st; proj = self.view.project
        mx, my = event.mouse_region_x, -event.mouse_region_y
        dx = mx - self.m0[0]; dy = my - (-self.m0[1])
        if self.k is None:
            s = math.exp((dx - dy) / 250)
            return V3(s, s, s)
        Pc = proj(st.pos)
        sc = V3(1, 1, 1)
        if Pc is None:
            return sc
        px, py = Pc[0], -Pc[1]
        k = self.k
        tip = proj(st.pos.clone().add(applyQuaternion(UNIT[k].clone(), st.quat).multiplyScalar(self.P.S.scale * 0.1)))
        if tip is None:
            return sc
        sx = tip[0] - px; sy = -tip[1] - py; l = math.hypot(sx, sy)
        if l < 1e-3:                                                # the axis points at the camera
            return sc
        sx /= l; sy /= l
        d0 = (self.m0[0] - px) * sx + (-self.m0[1] - py) * sy
        lever = (-1 if d0 < 0 else 1) * max(abs(d0), 60)
        setattr(sc, k, max(0.01, 1 + (dx * sx + dy * sy) / lever))
        return sc

    def _end(self, context):
        drawmod.snap_curve = None; drawmod.weld_cand = None; drawmod.snap_mark = None
        attach_drag_end()
        set_drag(None, None)
        live.header(context.area, None)

    def _finish(self, context):
        self._end(context)
        st = self.st; v = self.view
        if not st.moved:
            live.cancel(v.root.name)
            return {'CANCELLED'}
        self._remember(context)
        self.follow.bake(self.P, st, self.M)                        # (4646): the matrix baked into the converted meshes
        if st.mode == 'rotate':
            edit.rotateOwnAxes(self.P, st, self.quat)               # (4653): the items' own axes turn with them
        attached = None
        if st.mode == 'translate' and len(st.list) == 1 and len(self.sel.anchors) == 1:
            a = st.list[0]; p0 = a.pos.clone()
            attached = release_one(v, self.P, self.sel, st.list, self.report)   # (released over a curve: attached before the commit, one undo step)
            start = next((s for x, s in self.undo.pos if x is a), None)
            if attached is not None:
                # Adjust Last Operation: the whole move of the end, from where it started to the curve, with no lock nor
                # slide (the curve's point lies along a locked axis too), attached again
                self.attach_to = attached
                self.delta = (a.pos.clone().sub(start) if start is not None else V3(*self.delta).add(a.pos.clone().sub(p0))).toArray()
                self.lock_model = (False, False, False); self.shift = False
        commit_release(context, v.root, self.P, self.follow.baked)  # commit (6669): one undo step
        context.area.tag_redraw()
        if st.mode == 'translate' and len(st.list) == 1 and len(self.sel.anchors) == 1 and attached is None:
            self._check_weld(context)                               # checkWeld (6670): the pie when another anchor is close
        return {'FINISHED'}

    def _remember(self, context):
        """the drag as the non-modal properties (Blender's Adjust Last Operation panel redoes it through execute)"""
        st = self.st
        self.space = context.scene.hairmesh.gizmo_space
        self.lock_model = (self.lk['x'], self.lk['y'], self.lk['z'])
        self.ctrl, self.shift = getattr(self, 'mods', (False, False))
        if self.mode == 'TRANSLATE':
            self.delta = self.pos.clone().sub(st.pos).toArray()
        elif self.mode == 'ROTATE':
            d = self.quat.clone().multiply(st.quat.clone().invert())   # the turn in world terms: quat = d · q0
            w = max(-1.0, min(1.0, d.w)); s_ = math.sqrt(max(0.0, 1 - w * w))
            self.axis = 'VECTOR'; self.angle = 2 * math.acos(w)
            self.axis_vector = (d.x / s_, d.y / s_, d.z / s_) if s_ > 1e-9 else (0.0, 1.0, 0.0)
        else:
            self.scale = self.sc.toArray()

    def _check_weld(self, context):
        check_weld(self.view, self.P, self.sel, self.st.list[0])

    def _cancel(self, context):
        # Blender's convention, as the direct drag of 3.3 (the original has no cancel: a release always commits)
        self._end(context)
        self.undo.restore(); self.follow.reset()
        CM.markAnchorsDirty(self.P, self.st.list); self.P.rev += 1
        live.update(context, self.view.root, commit=False); context.area.tag_redraw()
        return {'CANCELLED'}

    def cancel(self, context):
        # Blender ends the modal itself (a window closed, a file loaded): the model back in memory only — no area to
        # talk to, no datablock written while the window manager comes down
        modal_keys.clear(context)
        try:
            self.undo.restore()
            CM.markAnchorsDirty(self.P, self.st.list); self.P.rev += 1
            live.cancel(self.view.root.name)                        # (the drag's debounce timer never fires after: no datablock written from a timer)
            self.follow.reset()
        except Exception:
            pass
        drawmod.snap_curve = None; drawmod.weld_cand = None; drawmod.snap_mark = None
        attach_drag_end()
        set_drag(None, None)

    # ---- non-modal (tests, scripts, the stress test): the harness's `gizmo` op ----
    def execute(self, context):
        root, P, sel = select.current(context)
        tg = targets(P, sel, self.report)
        if tg is None:
            return {'CANCELLED'}
        mode = CORE_MODE[self.mode]
        st = edit.startGizmo(P, tg, mode, self.space.lower())
        if self.use_pivot:
            st.pos = V3(*(f32(x) for x in self.pivot))
        lk = {'x': self.lock_model[0], 'y': self.lock_model[1], 'z': self.lock_model[2]}
        pos = st.pos.clone(); quat = st.quat.clone(); sc = V3(1, 1, 1)
        if mode == 'translate':
            pos = st.pos.clone().add(V3(*(f32(x) for x in self.delta)))
        elif mode == 'rotate':
            if self.axis == 'VECTOR':
                quat = edit.gizmoRotation(st.quat, V3(*(f32(x) for x in self.axis_vector)), f32(self.angle), 'world')
            else:
                ax = self.axis if self.axis != 'VIEW' else 'Z'
                quat = edit.gizmoRotation(st.quat, edit.AXIS_LOCAL[ax], f32(self.angle), 'local' if self.space == 'LOCAL' else 'world')
        else:
            sc = V3(*(f32(x) for x in self.scale))
        M = edit.gizmoMatrix(st, pos, quat, sc, lk, self.ctrl, self.shift)
        edit.gizmoStep(P, st, M)
        if mode == 'translate' and len(st.list) == 1 and not st.items and self.shift:
            edit.gizmoSlide(P, st, defaultStep(P))
        edit.gizmoMoved(P, st)
        if st.meshes:
            baked = edit.bakeMeshes(P, st, M)                       # the release (4646)
        else:
            baked = []
        if mode == 'rotate':
            edit.rotateOwnAxes(P, st, quat)                         # the release (4653): the items' own axes turn with them
        if mode == 'translate':
            ids = attach_replay(P, st.list, self.attach_to)         # (Adjust Last Operation of a release that attached)
            if ids:
                live.touch(root, ids)
        commit_release(context, root, P, baked)
        select.redraw(context)
        return {'FINISHED'}


def _mode_operator(key, label, letter):
    class Op(bpy.types.Operator):
        bl_idname = f'hairmesh.gizmo_{label.lower()}'
        bl_label = f'Hair Shapes {label} Gizmo'
        bl_description = (f'Show the {label} gizmo on the selection — anchors, curves, walls or a group; '
                          f'again: no gizmo. Works in the Select sub-tool')
        bl_options = {'REGISTER'}
        mode = key

        @classmethod
        def poll(cls, context):
            return owner.visible(context)

        @classmethod
        def description(cls, context, properties):
            why = mode_why(context, cls.mode)
            return f'{cls.bl_description}. Now: {why}' if why else cls.bl_description

        def execute(self, context):
            hm = context.scene.hairmesh
            if hm.gizmo_mode != self.mode and blocked_reason(context) is None and self.mode in still_modes(context):
                self.report({'INFO'}, mode_why(context, self.mode) or '')    # (the owner's decision of 28/11: the dimmed Scale / Rotate on one anchor says why and stays off, as S and R)
                return {'CANCELLED'}
            hm.gizmo_mode = 'NONE' if hm.gizmo_mode == self.mode else self.mode
            if hm.gizmo_mode != 'NONE':
                if hm.subtool != 'SELECT':
                    hm.subtool = 'SELECT'                           # (the original's E / R / T are tools of their own: picking one leaves Draw / Scissors)
                why = blocked_reason(context)
                if why:
                    self.report({'INFO'}, f'{label} gizmo on. ' + why)
            select.redraw(context)
            return {'FINISHED'}
    Op.__name__ = Op.__qualname__ = f'HAIRMESH_OT_gizmo_{label.lower()}'
    return Op


MODE_OPS = (_mode_operator('TRANSLATE', 'Move', 'E'), _mode_operator('ROTATE', 'Rotate', 'R'), _mode_operator('SCALE', 'Scale', 'T'))
MODE_IDS = {op.mode: op.bl_idname for op in MODE_OPS}


class HAIRMESH_OT_gizmo_space(bpy.types.Operator):
    """Switch the gizmo's axes: the world's, or the local frame of the last anchor's curve"""
    bl_idname = 'hairmesh.gizmo_space'
    bl_label = 'Hair Shapes Gizmo: World / Local Axes'
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return owner.visible(context)

    @classmethod
    def description(cls, context, properties):
        """(item 8 of the lot after 4.8: the button is an icon — the tooltip says which axes are on)"""
        on = 'Local' if context.scene.hairmesh.gizmo_space == 'LOCAL' else 'World'
        return f'{on} Axes (a click: {"World" if on == "Local" else "Local"}). {cls.__doc__}'

    def execute(self, context):
        hm = context.scene.hairmesh
        hm.gizmo_space = 'LOCAL' if hm.gizmo_space == 'WORLD' else 'WORLD'
        self.report({'INFO'}, f'Gizmo: {"World" if hm.gizmo_space == "WORLD" else "Local"} axes')   # toggleGizmoSpace's toast (6534)
        select.redraw(context)
        return {'FINISHED'}


class HAIRMESH_OT_gizmo_lock(bpy.types.Operator):
    """Lock / unlock an axis of the gizmo: its handles hide and the anchors never move along it"""
    bl_idname = 'hairmesh.gizmo_lock'
    bl_label = 'Hair Shapes Gizmo: Lock Axis'
    bl_options = {'REGISTER'}

    axis: EnumProperty(name='Axis', items=(('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', '')), default='X')

    @classmethod
    def poll(cls, context):
        return owner.visible(context)

    def execute(self, context):
        hm = context.scene.hairmesh
        attr = f'gizmo_lock_{self.axis.lower()}'
        setattr(hm, attr, not getattr(hm, attr))
        self.report({'INFO'}, f'Axis {self.axis} {"locked" if getattr(hm, attr) else "unlocked"}')   # setAxisLock's toast (6529)
        select.redraw(context)
        return {'FINISHED'}


class HAIRMESH_OT_duplicate(bpy.types.Operator):
    """Duplicate the selected curves, walls and groups (a wall takes its two curves, a curve its modifier); without items, the curves of the selected anchors. The copy's anchors are selected, in the same place"""
    bl_idname = 'hairmesh.duplicate'
    bl_label = 'Duplicate Hair Shapes Selection'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return owner.visible(context) and session.find_root(context) is not None

    @classmethod
    def description(cls, context, properties):
        hm = context.scene.hairmesh
        if (hm.sel_anchors or '[]') == '[]' and (hm.sel_curves or '[]') == '[]':
            return 'Nothing to duplicate: select curves, walls or a group (the Hair Shapes Outliner, O), or anchors'
        return cls.__doc__

    def execute(self, context):
        root, P, sel = select.current(context)
        if P is None:
            self.report({'INFO'}, 'No Hair Shapes project in this scene')
            return {'CANCELLED'}
        made, items, anchors = DUP.duplicateSelection(P, sel.items, sel.anchors)
        msg = DUP.duplicateMessage(made)
        if made is None:
            self.report({'INFO'}, msg)
            return {'CANCELLED'}
        select.store(context.scene.hairmesh, Selection(items, anchors))
        from . import tool
        tool.show_selection(context)                                # (the copy's sheet in sight under a sub-tool's page)
        from ..core import groups as G
        G.panelsRendered(P, items[len(items) - 1] if items else None)   # onSelChange -> renderOutliner (9980)
        extra = DUP.surfDirtyCurves(P, made)
        if extra:
            live.touch(root, extra)                                 # (S.surfDirty of a copied cap / fill / density, 9951-9953)
        session.save_project(root, P); live.update(context, root)
        select.redraw(context)
        self.report({'INFO'}, msg)
        return {'FINISHED'}


AXIS_COLOR = {'X': (1.0, 0.2, 0.32), 'Y': (0.54, 0.86, 0.0), 'Z': (0.16, 0.56, 1.0)}   # Blender's own axis colours (theme defaults)
VIEW_COLOR = (0.9, 0.9, 0.9)
BLENDER_AXIS = {v: k for k, v in MODEL_AXIS.items()}               # model axis -> the Blender axis it shows as
_IDENTITY = Matrix.Identity(4)
DRAWN = {}                                                        # (mode, axis) -> a copy of the handle's matrix_world as last drawn (the event simulations find the handles on screen)


def _basis(z, origin):
    """a matrix at `origin` whose Z is the unit vector z (an arrow points along its Z; a dial turns about it)"""
    q = Vector((0, 0, 1)).rotation_difference(z)
    m = q.to_matrix().to_4x4()
    m.translation = origin
    return m


class HAIRMESH_GGT_anchors(bpy.types.GizmoGroup):
    """The gizmo of the Hair Shapes tool (WorkSpaceTool.bl_widget) on the selection (anchors, or items: 3.8d): Move arrows + the view
    ring, Rotate rings about the three axes + the view, Scale boxes + the uniform ring (updateGizmo 6711: one per
    mode). Every handle runs hairmesh.gizmo_drag with its mode and axis."""
    bl_idname = 'HAIRMESH_GGT_anchors'
    bl_label = 'Hair Shapes Gizmo'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'WINDOW'
    bl_options = {'3D', 'PERSISTENT'}

    @classmethod
    def poll(cls, context):
        try:
            return shown(context)
        except Exception:                                           # (a poll never raises: a project text being rewritten)
            return False

    def setup(self, context):
        self.handles = []                                           # (mode, Blender axis or 'VIEW', gizmo)
        for mode in ('TRANSLATE', 'ROTATE', 'SCALE'):
            for ax in ('X', 'Y', 'Z', 'VIEW'):
                if mode == 'ROTATE':
                    gz = self.gizmos.new('GIZMO_GT_dial_3d')
                    gz.draw_options = {'CLIP'} if ax != 'VIEW' else set()
                    gz.scale_basis = 1.0 if ax != 'VIEW' else 1.2
                elif ax == 'VIEW':
                    gz = self.gizmos.new('GIZMO_GT_move_3d')
                    gz.draw_style = 'RING_2D'; gz.draw_options = {'ALIGN_VIEW'}
                    gz.scale_basis = 0.18 if mode == 'TRANSLATE' else 0.28
                else:
                    gz = self.gizmos.new('GIZMO_GT_arrow_3d')
                    gz.draw_style = 'NORMAL' if mode == 'TRANSLATE' else 'BOX'
                    gz.scale_basis = 1.0 if mode == 'TRANSLATE' else 0.8
                col = AXIS_COLOR.get(ax, VIEW_COLOR)
                gz.color = col; gz.alpha = 0.8
                gz.color_highlight = tuple(min(1.0, c + 0.3) for c in col); gz.alpha_highlight = 1.0
                gz.line_width = 2.0
                gz.use_draw_modal = True
                props = gz.target_set_operator(HAIRMESH_OT_gizmo_drag.bl_idname)
                props.mode = mode; props.axis = ax
                self.handles.append((mode, ax, gz))

    def draw_prepare(self, context):
        try:
            self._place(context)
        except Exception:                                           # (never an error per redraw: the handles hide)
            for _m, _a, gz in self.handles:
                gz.hide = True

    def _place(self, context):
        hm = context.scene.hairmesh
        root = session.find_root(context)
        P = session.get_project(root) if root is not None else None
        if DRAG is not None and root is not None and DRAG[0] == root.name:
            p, q = DRAG[1], DRAG[2]                                 # (while a drag of this project runs: the proxy it moves, nothing recomputed)
        else:
            sel = select.load(hm).prune(P) if P is not None else Selection()
            tg = targets(P, sel)
            if tg is None:
                for _m, _a, gz in self.handles:
                    gz.hide = True
                return
            p, q = frame(P, tg, hm.gizmo_space)
        o = pivot_world(root, p)
        view = context.region_data.view_rotation if context.region_data is not None else None
        locked = {'X': hm.gizmo_lock_x, 'Y': hm.gizmo_lock_y, 'Z': hm.gizmo_lock_z}
        for mode, ax, gz in self.handles:
            gz.hide = mode != hm.gizmo_mode or (ax != 'VIEW' and locked[ax])
            if gz.hide:
                continue
            if ax == 'VIEW':
                z = (view @ Vector((0, 0, 1))) if view is not None else Vector((0, 0, 1))
            else:
                z = axis_world(root, q, ax)[0]                     # (AXIS_LOCAL: the green handle points to +Y, the model's -z)
            gz.matrix_basis = _basis(z, o)
            # 3.8c, item 1: a dragged arrow / box keeps the drag as its own offset (the native modal of
            # GIZMO_GT_arrow_3d runs, the operator target notwithstanding, and its basis adds that offset along its Z),
            # while matrix_basis already follows the moved pivot: the handle flew ahead by the drag again. Whatever the
            # final matrix adds is taken back, so the handle stays on the pivot, as Blender's object gizmo.
            if gz.matrix_offset != _IDENTITY:
                gz.matrix_offset = _IDENTITY
            extra = gz.matrix_world.translation - o
            if extra.length > 1e-5 * max(1.0, o.length):               # (above the float32 of matrix_basis: only a real offset)
                m = gz.matrix_basis.copy(); m.translation = o - extra
                gz.matrix_basis = m
            DRAWN[(mode, ax)] = gz.matrix_world.copy()


_CLASSES = (HAIRMESH_OT_gizmo_drag, *MODE_OPS, HAIRMESH_OT_gizmo_space, HAIRMESH_OT_gizmo_lock, HAIRMESH_OT_duplicate, HAIRMESH_GGT_anchors)


def register():
    for c in _CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(_CLASSES):
        bpy.utils.unregister_class(c)
