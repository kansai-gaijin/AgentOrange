# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/move.py.

Moving Hair Shapes anchors by hand, on made-up geometry: a ball head 9 cm across the middle, a hair cap on its top
above a hairline 3 cm over the middle, and a box beside the head to snap to. Blender has no viewport in the background:
the drag in Select, G and the gizmo's move run their own code with a stand-in 3D View whose projection matrix is a
perspective camera's (region 1000 x 1000 px, focal 1000 px), from the front, at 45 degrees and from the side.

1.2.150: Blender's snapping (snapping.py): Vertex (mesh vertices and other anchors), Edge, Face Project, Face Nearest,
Increment; Ctrl turns it the other way; a vertex hidden behind the head is passed over; an axis keeps the snapped move
on it; the target marked for the viewport.

1.2.154: the dragged anchor stays under the cursor (at the offset it was grabbed at, within a pixel) on the plane facing
the view through where it started, from every view, over the head or not; several anchors keep their offsets; X / Y /
Z and a typed value during the drag; Esc puts them back; a root slides over the scalp under the cursor, on its edge
when aimed past it.

1.2.155: a root ends on the scalp after every way of moving it: G with an axis and a typed value, R, S, the gizmo's
ring and box, snapping, the gizmo from Python, a tool that moves anchors (Snap to Mirror Plane), a change saved from
Python, Reverse (the new root), Apply Symmetry (the mirrored roots), Duplicate then G, with the head hidden; past the
cap's edge on the edge; a root off the scalp in an older file stays until it is moved."""
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import shape_tools as S

CENTRE = Vector((0., 0., 1.5))
HEAD = .09
HAIRLINE = .03
EYE = .6
FOCAL = 1000.
SIZE = 1000
BOX = Vector((.16, -.02, 1.5))                                      # the middle of the box beside the head (on the camera's side)
BOX_HALF = .02

get = S._mods()[1]
coords = get('blender.coords'); V3 = get('core.vec3').V3; Ray = get('core.raycast').Ray
ops_select = get('blender.ops_select'); ops_transform = get('blender.ops_transform'); ops_gizmo = get('blender.ops_gizmo')
ops_draw = get('blender.ops_draw'); select = get('blender.select'); session = get('blender.session')
snapping = get('blender.snapping'); drawmod = get('blender.draw'); pick = get('blender.pick')
Selection = get('core.selection').Selection


def ball(name, radius, above=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=radius, matrix=Matrix.Translation(CENTRE))
    if above is not None:
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().z < CENTRE.z + above], context='FACES')
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    return ob


def box():
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2 * BOX_HALF, matrix=Matrix.Translation(BOX))
    me = bpy.data.meshes.new('Box'); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new('Box', me); bpy.context.scene.collection.objects.link(ob)
    return ob


class Camera:
    """a perspective camera `angle` degrees round from the front (the front looks along +y), `elev` up, at EYE from the
    head's middle, as a 3D View's projection matrix (world -> clip) over a SIZE x SIZE region"""

    def __init__(self, angle, elev=0., dist=EYE):
        a, e = math.radians(angle), math.radians(elev)
        self.pos = CENTRE + Vector((dist * math.sin(a) * math.cos(e), -dist * math.cos(a) * math.cos(e), dist * math.sin(e)))
        self.fwd = (CENTRE - self.pos).normalized()
        self.right = self.fwd.cross(Vector((0., 0., 1.))).normalized()
        self.up = self.right.cross(self.fwd)
        view = Matrix((tuple(self.right) + (-self.right.dot(self.pos),), tuple(self.up) + (-self.up.dot(self.pos),),
                       tuple(-self.fwd) + (self.fwd.dot(self.pos),), (0., 0., 0., 1.)))
        n, f = .01, 100.
        k = 2 * FOCAL / SIZE
        proj = Matrix(((k, 0., 0., 0.), (0., k, 0., 0.), (0., 0., -(f + n) / (f - n), -2 * f * n / (f - n)), (0., 0., -1., 0.)))
        self.persp = proj @ view

    def screen(self, p):
        rel = Vector(p) - self.pos; z = rel.dot(self.fwd)
        return FOCAL * rel.dot(self.right) / z + SIZE / 2, FOCAL * rel.dot(self.up) / z + SIZE / 2


def model(root, p):
    return V3(*coords.from_blender(*(root.matrix_world.inverted() @ Vector(p))))


def world(root, v):
    return root.matrix_world @ Vector(coords.to_blender(v))


def model_ray(root, cam, x, y):
    o, d = snapping.ray_at(cam.persp, SIZE, SIZE, x, y)
    inv = root.matrix_world.inverted()
    return Ray(V3(*coords.from_blender(*(inv @ o))), V3(*coords.from_blender(*(inv.to_3x3() @ d).normalized())).normalize())


class FakeView(ops_select.View):
    """ops_select.View over the stand-in camera"""

    def __init__(self, root, cam):
        self.context = bpy.context; self.root = root; self.P = session.get_project(root)
        self.camera = cam; self.ui = 1.0
        self.region = SimpleNamespace(x=0, y=0, width=SIZE, height=SIZE)
        self.rv3d = SimpleNamespace(perspective_matrix=cam.persp)
        self.project = pick.region_projector(self.region, self.rv3d, root.matrix_world)

    def ray(self, event):
        return self.ray_xy(event.mouse_region_x, event.mouse_region_y)

    def ray_xy(self, x, y):
        return model_ray(self.root, self.camera, x, y)

    def cam(self):
        inv = self.root.matrix_world.inverted()
        return V3(*coords.from_blender(*(inv.to_3x3() @ self.camera.fwd).normalized())).normalize()

    def occluder(self, depth=0.002):
        return None


class Area:
    type = 'VIEW_3D'

    def tag_redraw(self):
        pass

    def header_text_set(self, _t):
        pass


def context(view):
    return SimpleNamespace(scene=bpy.context.scene, window_manager=SimpleNamespace(modal_handler_add=lambda _op: None), area=Area(),
                           region=view.region, region_data=view.rv3d, preferences=bpy.context.preferences, view_layer=bpy.context.view_layer,
                           mode='OBJECT', evaluated_depsgraph_get=bpy.context.evaluated_depsgraph_get)


def event(x, y, **k):
    return SimpleNamespace(mouse_region_x=x, mouse_region_y=y, mouse_x=x, mouse_y=y, shift=k.get('shift', False), ctrl=k.get('ctrl', False),
                           alt=k.get('alt', False), type=k.get('type', 'MOUSEMOVE'), value=k.get('value', 'NOTHING'), oskey=False)


class Drag(ops_select._AnchorDragMixin):
    """the drag of Select (LMB on an anchor), as HAIRMESH_OT_select runs it"""

    def report(self, *_a):
        pass


class Grab(ops_transform._Transform):
    """G, as HAIRMESH_OT_grab_anchors runs it"""
    mode = 'translate'

    def report(self, *_a):
        pass


Gizmo = type('Gizmo', (), {k: v for k, v in ops_gizmo.HAIRMESH_OT_gizmo_drag.__dict__.items() if callable(v) and not k.startswith('__')})
Gizmo.report = lambda self, *a: None


def use_view(view, cam):
    """the stand-in for the module functions that read Blender's own 3D View"""
    ops_select.View.of = classmethod(lambda cls, _c: view)
    ops_draw.model_ray = lambda root, _r, _v, co: model_ray(root, cam, co[0], co[1])
    sn = snapping.Snapper(bpy.context.scene, view.root, cam.persp, (SIZE, SIZE))
    ops_transform.pixel_size = lambda _c, _root, p: sn.pixel_size(p)


def choose(ids):
    select.store(bpy.context.scene.hairmesh, Selection([], list(ids)))


def snap_to(elements, on=True):
    ts = bpy.context.scene.tool_settings
    ts.use_snap = on
    base = {e for e in elements if e not in ('FACE_PROJECT', 'FACE_NEAREST')}
    ts.snap_elements_base = base or {'INCREMENT'}
    ts.snap_elements_individual = {e for e in elements if e in ('FACE_PROJECT', 'FACE_NEAREST')}
    ts.snap_target = 'CLOSEST'


def drag(root, cam, ids, lead_id, path, ctrl=False, keep=False):
    """the drag of Select from path[0] (the press, near the lead anchor) through the rest; returns the view; the anchors
    are put back unless `keep` (then released: the drag's end, saved)"""
    P = session.get_project(root)
    view = FakeView(root, cam); use_view(view, cam)
    choose(ids)
    d = Drag(); d.view = view; d.mode = 'drag'
    ctx = context(view)
    d._drag_start(ctx, event(*path[0]), [P.anchors[i] for i in ids], P.anchors[lead_id].pos)
    for x, y in path[1:]:
        d._drag_move(ctx, event(x, y, ctrl=ctrl))
    if keep:
        d._drag_end(ctx)
    return d, ctx


def grab(root, cam, ids, path, ctrl=False, keys=()):
    P = session.get_project(root)
    view = FakeView(root, cam); use_view(view, cam)
    choose(ids)
    t = Grab(); ctx = context(view)
    t.invoke(ctx, event(*path[0]))
    for k in keys:
        t._modal(ctx, event(*path[0], type=k, value='PRESS'))
    for x, y in path[1:]:
        t._modal(ctx, event(x, y, ctrl=ctrl))
    return t, ctx


def gizmo(root, cam, ids, path, axis='VIEW', ctrl=False):
    view = FakeView(root, cam); use_view(view, cam)
    choose(ids)
    g = Gizmo(); g.mode = 'TRANSLATE'; g.axis = axis
    ctx = context(view)
    assert g.invoke(ctx, event(*path[0])) == {'RUNNING_MODAL'}
    for x, y in path[1:]:
        g._move(ctx, event(x, y, ctrl=ctrl))
    return g, ctx


def line(a, b, n=30):
    return [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n + 1)]


def setup():
    bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete()
    head = ball('Head', HEAD); cap = ball('Cap', HEAD + .0003, above=HAIRLINE); target = box()
    bpy.context.view_layer.update()
    S.project(head, 'Move test')
    if not hasattr(bpy.types.Scene, 'hs_cap'):
        bpy.types.Scene.hs_cap = bpy.props.PointerProperty(type=bpy.types.Object)
    bpy.context.scene.hs_cap = cap                                  # (the project's hair cap: roots go on it)
    g = S.group('Locks')
    top = CENTRE + Vector((0., 0., HEAD * 1.012))
    side = CENTRE + Vector((-HEAD * .5 * 1.012, 0., HEAD * .866 * 1.012))
    S.curve(g, [top, top + Vector((0., -.06, .02)), top + Vector((0., -.11, -.03)), top + Vector((0., -.13, -.09))])
    S.curve(g, [side, side + Vector((-.03, -.03, .0)), side + Vector((-.05, -.05, -.05))])
    return head, cap, target


def curves():
    root, P = S._current()
    return root, P, list(P.curves())


# ---------------- 1.2.150: snapping ----------------

def test_snap():
    root, P, (c0, c1) = curves()
    tgt = bpy.data.objects['Box']
    corner = BOX + Vector((-BOX_HALF, -BOX_HALF, BOX_HALF))         # (the box's corner facing the front camera, top left)
    cam = Camera(0.)
    mid = c0.anchors[1]
    start = mid.pos.clone()
    s = cam.screen(world(root, mid.pos))
    # Vertex: the cursor passes 12 px from the corner: the anchor on it, the circle on it
    snap_to({'VERTEX'})
    c = cam.screen(corner)
    d, ctx = drag(root, cam, [mid.id], mid.id, line(s, (c[0] + 9, c[1] - 8)))
    assert (world(root, mid.pos) - corner).length < 1e-6, world(root, mid.pos)
    assert drawmod.snap_mark is not None and (Vector(drawmod.snap_mark) - corner).length < 1e-6
    # Ctrl held turns it off: the anchor under the cursor again
    d._drag_move(ctx, event(c[0] + 9, c[1] - 8, ctrl=True))
    got = cam.screen(world(root, mid.pos))
    assert math.hypot(got[0] - (c[0] + 9), got[1] - (c[1] - 8)) < .5, got
    assert drawmod.snap_mark is None
    d._drag_end(ctx, cancel=True)
    assert mid.pos.distanceTo(start) < 1e-12
    # with the magnet off, Ctrl turns Vertex on
    snap_to({'VERTEX'}, on=False)
    d, ctx = drag(root, cam, [mid.id], mid.id, line(s, (c[0] + 9, c[1] - 8)), ctrl=True)
    assert (world(root, mid.pos) - corner).length < 1e-6
    d._drag_end(ctx, cancel=True)
    # Vertex onto another curve's anchor
    snap_to({'VERTEX'})
    other = c1.anchors[1]
    o = cam.screen(world(root, other.pos))
    d, ctx = drag(root, cam, [mid.id], mid.id, line(s, (o[0] + 6, o[1] + 5)))
    assert mid.pos.distanceTo(other.pos) < 1e-9
    d._drag_end(ctx, cancel=True)
    # Edge: the middle of the box's top front edge (no vertex within 30 px): on the edge, under the cursor
    snap_to({'EDGE'})
    a, b = BOX + Vector((-BOX_HALF, -BOX_HALF, BOX_HALF)), BOX + Vector((BOX_HALF, -BOX_HALF, BOX_HALF))
    m = cam.screen((a + b) / 2)
    aim = (m[0] + 3, m[1] + 7)
    d, ctx = drag(root, cam, [mid.id], mid.id, line(s, aim))
    p = world(root, mid.pos)
    assert ((p - a).cross(b - a)).length / (b - a).length < 1e-6, p
    got = cam.screen(p)
    assert abs(got[0] - aim[0]) < 1. and abs(got[1] - m[1]) < 1., (got, aim)
    d._drag_end(ctx, cancel=True)
    # Face Project: the box's front face under the cursor
    snap_to({'FACE_PROJECT'})
    f = cam.screen(BOX + Vector((.004, -BOX_HALF, -.005)))
    d, ctx = drag(root, cam, [mid.id], mid.id, line(s, f))
    p = world(root, mid.pos)
    assert abs(p.y - (BOX.y - BOX_HALF)) < 1e-6 and abs(p.x - (BOX.x + .004)) < 1e-4, p
    d._drag_end(ctx, cancel=True)
    # Face Nearest: the anchor put on the nearest face to where the drag takes it
    snap_to({'FACE_NEAREST'})
    near = BOX + Vector((0., -BOX_HALF - .01, 0.))                  # (1 cm in front of the front face)
    d, ctx = drag(root, cam, [mid.id], mid.id, line(s, cam.screen(near)))
    p = world(root, mid.pos)
    on_box = abs(max(abs(p.x - BOX.x), abs(p.y - BOX.y), abs(p.z - BOX.z)) - BOX_HALF) < 1e-6
    assert on_box or abs((p - CENTRE).length - HEAD) < 1e-3, p          # (on the surface nearest to where the drag took it)
    assert (cam.screen(p)[0] - cam.screen(near)[0]) ** 2 + (cam.screen(p)[1] - cam.screen(near)[1]) ** 2 > 1., p
    d._drag_end(ctx, cancel=True)
    # Increment: Ctrl with the magnet off: the move in steps of the grid
    snap_to({'INCREMENT'}, on=False)
    d, ctx = drag(root, cam, [mid.id], mid.id, line(s, (s[0] + 137, s[1] + 93)), ctrl=True)
    step = d.snapper.step(world(root, start))
    mv = mid.pos.clone().sub(start)
    assert all(abs(x / step - round(x / step)) < 1e-6 for x in (mv.x, mv.y, mv.z)) and mv.length() > 0, (mv, step)
    d._drag_end(ctx, cancel=True)
    # a vertex hidden behind the head is passed over (the box's far corner seen from behind the head)
    snap_to({'VERTEX'})
    back = Camera(-90.)                                             # (from the side opposite the box: the box behind the head)
    hidden = BOX + Vector((-BOX_HALF, BOX_HALF, -BOX_HALF))
    h = back.screen(hidden)
    s2 = back.screen(world(root, mid.pos))
    d, ctx = drag(root, back, [mid.id], mid.id, line(s2, h))
    assert (world(root, mid.pos) - hidden).length > 1e-3
    d._drag_end(ctx, cancel=True)
    snap_to({'INCREMENT'}, on=False)
    print('snap: vertex, anchor, edge, face project, face nearest, increment, ctrl, hidden: ok')


def test_snap_grab_gizmo():
    root, P, (c0, _c1) = curves()
    cam = Camera(-20., 15.)                                         # (from the front left and a little above: the box clear of the head)
    mid = c0.anchors[2]
    start = mid.pos.clone()
    corner = BOX + Vector((-BOX_HALF, -BOX_HALF, BOX_HALF))
    c = cam.screen(corner)
    s = cam.screen(world(root, mid.pos))
    snap_to({'VERTEX'})
    # G free: on the corner
    t, ctx = grab(root, cam, [mid.id], line(s, (c[0] - 2, c[1] + 1)))
    assert (world(root, mid.pos) - corner).length < 1e-6, world(root, mid.pos)
    t._cancel(ctx)
    assert mid.pos.distanceTo(start) < 1e-12
    # G along X (the Blender axis): the snapped move kept on the axis, as far along as the corner
    t, ctx = grab(root, cam, [mid.id], line(s, (c[0] - 2, c[1] + 1)), keys=('X',))
    p = world(root, mid.pos); p0 = world(root, start)
    assert abs(p.y - p0.y) < 1e-9 and abs(p.z - p0.z) < 1e-9 and abs(p.x - corner.x) < 1e-6, (p, p0)
    t._cancel(ctx)
    # the gizmo's view handle: on the corner
    g, ctx = gizmo(root, cam, [mid.id], line(s, (c[0] - 2, c[1] + 1)))
    assert (world(root, mid.pos) - corner).length < 1e-6
    g._cancel(ctx)
    assert mid.pos.distanceTo(start) < 1e-12
    snap_to({'INCREMENT'}, on=False)
    print('snap with G, G along an axis and the gizmo: ok')


# ---------------- 1.2.154: under the cursor ----------------

VIEWS = ((0., 0.), (45., 20.), (90., 0.), (180., -10.), (-30., 55.))


def cap_hit(cam, x, y):
    """whether the cursor at (x, y) has the hair cap first under it (the scalp), before the head"""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    o, d = snapping.ray_at(cam.persp, SIZE, SIZE, x, y)
    c = BVHTree.FromObject(bpy.data.objects['Cap'], dg).ray_cast(o, d)
    h = BVHTree.FromObject(bpy.data.objects['Head'], dg).ray_cast(o, d)
    return c[0] is not None and (h[0] is None or c[3] < h[3])


def off_cap(p):
    """how far world point p lies from the hair cap"""
    from mathutils.bvhtree import BVHTree
    cap = bpy.data.objects['Cap']
    tree = BVHTree.FromObject(cap, bpy.context.evaluated_depsgraph_get())
    return tree.find_nearest(p)[3]


def test_under_cursor():
    """from five views, the clicked anchor follows the cursor within a pixel: a middle anchor, a tip, both over the head
    and away from it; it stays on the plane facing the view through where it started (no jump onto the head); a root
    follows on the scalp while the cursor is over it, and stops on its edge past it"""
    root, P, (c0, c1) = curves()
    snap_to({'INCREMENT'}, on=False)
    bpy.context.scene.hairmesh.drag_on_head = True                  # (read no more: it changes nothing)
    worst = {'mid': 0., 'tip': 0., 'root on scalp': 0.}
    most = P.S.scale * .012 * root.matrix_world.to_scale().x
    for angle, elev in VIEWS:
        cam = Camera(angle, elev)
        for name, a in (('mid', c0.anchors[1]), ('tip', c0.anchors[3]), ('root', c0.anchors[0])):
            start = a.pos.clone()
            s = cam.screen(world(root, a.pos))
            grab_at = (s[0] + 4, s[1] - 3)                          # (clicked 5 px off the anchor)
            for goal in ((s[0] + 160, s[1] + 90), (500., 500.), (s[0] - 140, s[1] - 170)):   # (away, over the head's middle, the other way)
                path = line(grab_at, goal, 40)
                view = FakeView(root, cam); use_view(view, cam); choose([a.id])
                d = Drag(); d.view = view; d.mode = 'drag'; ctx = context(view)
                d._drag_start(ctx, event(*path[0]), [a], a.pos)
                for x, y in path[1:]:
                    d._drag_move(ctx, event(x, y))
                    p = world(root, a.pos); got = cam.screen(p)
                    err = math.hypot(got[0] + 4 - x, got[1] - 3 - y)
                    if name != 'root':
                        assert err < 1., (angle, name, x, y, err)
                        assert abs((p - world(root, start)).dot(cam.fwd)) < 1e-6, (angle, name, (p - world(root, start)).dot(cam.fwd), x, y)   # (on the plane facing the view)
                        worst[name] = max(worst[name], err)
                    elif cap_hit(cam, x - 4, y + 3):
                        assert err < 1. and off_cap(p) < most + 1e-5, (angle, x, y, err, off_cap(p))
                        worst['root on scalp'] = max(worst['root on scalp'], err)
                    else:
                        assert off_cap(p) < most + 1e-5, (angle, x, y, off_cap(p))   # (past the scalp: on its edge)
                d._drag_end(ctx, cancel=True)
                assert a.pos.distanceTo(start) < 1e-12              # (Esc: back where it started)
    bpy.context.scene.hairmesh.drag_on_head = False
    print('under the cursor, worst px off:', {k: round(v, 4) for k, v in worst.items()})


def test_grab_gizmo_follow():
    """G and the gizmo's view handle: the anchor moves with the mouse (the move on screen is the mouse's, within a pixel);
    a root moved so stays on the scalp under its place on screen"""
    root, P, (c0, _c1) = curves()
    most = P.S.scale * .012 * root.matrix_world.to_scale().x
    for angle, elev in VIEWS[:3]:
        cam = Camera(angle, elev)
        for a in (c0.anchors[2], c0.anchors[0]):
            start = a.pos.clone()
            s = cam.screen(world(root, a.pos))
            path = line((s[0] + 30, s[1] + 20), (s[0] + 50, s[1] + 45), 10)   # (G pressed away from the anchor)
            for how in ('G', 'gizmo'):
                op, ctx = (grab if how == 'G' else gizmo)(root, cam, [a.id], path)
                got = cam.screen(world(root, a.pos))
                err = math.hypot(got[0] - (s[0] + 20), got[1] - (s[1] + 25))
                if a is c0.anchors[0]:
                    assert off_cap(world(root, a.pos)) < most + 1e-5
                    if cap_hit(cam, s[0] + 20, s[1] + 25):
                        assert err < 1., (how, angle, err)
                else:
                    assert err < 1., (how, angle, err)
                op._cancel(ctx)
                assert a.pos.distanceTo(start) < 1e-12
    print('G and the gizmo follow the mouse: ok')


def test_drag_keys():
    """several anchors keep their offsets; X during the drag: along X only; a typed value: exactly it; Esc: back"""
    root, P, (c0, c1) = curves()
    cam = Camera(30., 10.)
    a, b, t = c0.anchors[1], c0.anchors[2], c1.anchors[2]
    starts = [x.pos.clone() for x in (a, b, t)]
    s = cam.screen(world(root, a.pos))
    d, ctx = drag(root, cam, [a.id, b.id, t.id], a.id, line(s, (s[0] + 70, s[1] - 40)))
    for x, s0 in zip((b, t), starts[1:]):
        assert x.pos.clone().sub(a.pos).distanceTo(s0.clone().sub(starts[0])) < 1e-9     # (the offsets kept)
    d._drag_key(ctx, event(s[0] + 70, s[1] - 40, type='X', value='PRESS'))
    pa, p0 = world(root, a.pos), world(root, starts[0])
    assert abs(pa.y - p0.y) < 1e-9 and abs(pa.z - p0.z) < 1e-9 and abs(pa.x - p0.x) > 1e-3, (pa, p0)
    for k in ('ZERO', 'PERIOD', 'ZERO', 'TWO'):
        d._drag_key(ctx, event(s[0] + 70, s[1] - 40, type=k, value='PRESS'))
    pa = world(root, a.pos); sc = root.matrix_world.to_scale().x
    assert abs((pa - p0).x - .02 * sc) < 1e-7 and abs(pa.y - p0.y) < 1e-9 and abs(pa.z - p0.z) < 1e-9, (pa - p0)
    d._drag_end(ctx, cancel=True)
    assert all(x.pos.distanceTo(s0) < 1e-12 for x, s0 in zip((a, b, t), starts))
    # G: X then a typed value, and Esc
    tr, ctx = grab(root, cam, [a.id], [s, s], keys=('X', 'ONE'))
    tr._modal(ctx, event(*s, type='MOUSEMOVE'))
    assert abs((world(root, a.pos) - p0).x - 1. * sc) < 1e-6 and abs(world(root, a.pos).y - p0.y) < 1e-9
    tr._cancel(ctx)
    assert a.pos.distanceTo(starts[0]) < 1e-12
    print('drag keys: offsets, X, typed, Esc: ok')


# ---------------- 1.2.155: roots firm on the scalp, whatever moves them ----------------

hold = get('blender.hold')


class Turn(ops_transform._Transform):
    """R, as HAIRMESH_OT_rotate_anchors runs it"""
    mode = 'rotate'

    def report(self, *_a):
        pass


class Size(ops_transform._Transform):
    """S, as HAIRMESH_OT_scale_anchors runs it"""
    mode = 'scale'

    def report(self, *_a):
        pass


def fresh(d, group='Locks'):
    """a new curve of three anchors rooted on the hair cap in direction d from the head's middle (as drawn: just over
    the cap), hanging down and back"""
    d = d.normalized()
    r = CENTRE + d * (HEAD + .0003 + .0006)
    cid = S.curve(group, [r, r + d * .02 + Vector((0., -.03, 0.)), r + d * .03 + Vector((0., -.06, -.04))])
    root, P = S._current()
    return root, P, next(c for c in P.curves() if c.id == cid)


def most_of(root, P):
    return P.S.scale * .012 * root.matrix_world.to_scale().x


def on_scalp(root, P, a):
    """whether anchor a stands on the hair cap: within a drawn root's height of it"""
    return off_cap(world(root, a.pos)) < most_of(root, P) + 1e-5


def at_rim(root, P, a):
    """whether anchor a stands on the cap's edge (its lowest ring, at the hairline)"""
    return on_scalp(root, P, a) and abs(world(root, a.pos).z - (CENTRE.z + HAIRLINE)) < most_of(root, P) + .002


def arc(c, r, a0, a1, n=24):
    return [(c[0] + r * math.cos(a0 + (a1 - a0) * k / n), c[1] + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(n + 1)]


def test_roots_firm():
    """a root ends on the scalp after every way of moving it, whether the head shows or not; aimed past the cap's
    edge it stays on the edge; a root that did not move stays where it is (an older file opens unchanged)"""
    snap_to({'INCREMENT'}, on=False)
    cam = Camera(25., 15.)
    said = []

    # G with an axis and a typed value: 1 m along X, far past the cap: on its edge; confirmed, still there
    root, P, c = fresh(Vector((.2, -.1, 1.)))
    a = c.anchors[0]
    s = cam.screen(world(root, a.pos))
    tr, ctx = grab(root, cam, [a.id], [s, s], keys=('X', 'ONE'))
    tr._modal(ctx, event(*s))
    assert at_rim(root, P, a), (world(root, a.pos), off_cap(world(root, a.pos)))
    tr._finish(ctx)
    root, P = S._current()
    assert at_rim(root, P, P.anchors[a.id])
    said.append('G X 1 m: on the edge')

    # R and S of a whole curve, its root among the anchors; the gizmo's ring and box the same
    root, P, c = fresh(Vector((-.3, .2, 1.)))
    ids = [x.id for x in c.anchors]; a = c.anchors[0]; start = a.pos.clone()
    piv = cam.screen(world(root, c.anchors[1].pos))
    for how in ('R', 'S', 'gizmo ring', 'gizmo box'):
        if how in ('R', 'S'):
            view = FakeView(root, cam); use_view(view, cam); choose(ids)
            op = (Turn if how == 'R' else Size)(); ctx = context(view)
            path = arc(piv, 80, 0., 1.6) if how == 'R' else line((piv[0] + 40, piv[1]), (piv[0] + 120, piv[1]), 20)
            op.invoke(ctx, event(*path[0]))
            for x, y in path[1:]:
                op._modal(ctx, event(x, y))
        else:
            view = FakeView(root, cam); use_view(view, cam); choose(ids)
            op = Gizmo(); op.mode = 'ROTATE' if how == 'gizmo ring' else 'SCALE'; op.axis = 'VIEW'; ctx = context(view)
            g0 = cam.screen(edit_pivot(root, ids))
            path = arc(g0, 80, 0., 1.6) if how == 'gizmo ring' else line((g0[0] + 40, g0[1]), (g0[0] + 160, g0[1] - 60), 20)
            assert op.invoke(ctx, event(*path[0])) == {'RUNNING_MODAL'}
            for x, y in path[1:]:
                op._move(ctx, event(x, y))
        assert a.pos.distanceTo(start) > .003 and on_scalp(root, P, a), (how, a.pos.distanceTo(start), off_cap(world(root, a.pos)))
        op._cancel(ctx)
        assert a.pos.distanceTo(start) < 1e-12, how
    said.append('R, S, the gizmo ring and box: on the scalp')

    # snapping: the root dragged onto the box's corner (Vertex) stays on the scalp, the target still shown
    root, P, c = fresh(Vector((.6, -.3, 1.)))
    a = c.anchors[0]; start = a.pos.clone()
    cam0 = Camera(0.)
    corner = BOX + Vector((-BOX_HALF, -BOX_HALF, BOX_HALF))
    snap_to({'VERTEX'})
    s, t = cam0.screen(world(root, a.pos)), cam0.screen(corner)
    d, ctx = drag(root, cam0, [a.id], a.id, line(s, (t[0] + 2, t[1] + 2)))
    assert drawmod.snap_mark is not None and (Vector(drawmod.snap_mark) - corner).length < 1e-5, drawmod.snap_mark
    assert on_scalp(root, P, a) and a.pos.distanceTo(start) > .003, off_cap(world(root, a.pos))
    d._drag_end(ctx, cancel=True)
    snap_to({'INCREMENT'}, on=False)
    said.append('snapped: on the scalp')

    # the gizmo without the mouse (Python, Adjust Last Operation): a move, a turn, a scale
    for kw in ({'mode': 'TRANSLATE', 'axis': 'X', 'delta': (.3, 0., 0.)},
               {'mode': 'ROTATE', 'axis': 'VECTOR', 'axis_vector': (1., 0., 0.), 'angle': 1.2},
               {'mode': 'SCALE', 'axis': 'VIEW', 'scale': (2.5, 2.5, 2.5)}):
        root, P, c = fresh(Vector((-.1, -.5, 1.)))
        a = c.anchors[0]; start = a.pos.clone()
        choose([x.id for x in c.anchors] if kw['mode'] != 'TRANSLATE' else [a.id])
        assert bpy.ops.hairmesh.gizmo_drag(**kw) == {'FINISHED'}, kw
        root, P = S._current(); a = P.anchors[a.id]
        assert a.pos.distanceTo(start) > .003 and on_scalp(root, P, a), (kw, off_cap(world(root, a.pos)))
    said.append('the gizmo from Python: on the scalp')

    # a tool that moves anchors and saves (Snap to Mirror Plane): a root put inside the head comes out on the scalp
    root, P, c = fresh(Vector((-.6, .1, 1.)))
    a = c.anchors[0]
    choose([a.id])
    assert bpy.ops.hairmesh.snap_mirror_plane() == {'FINISHED'}
    root, P = S._current(); a = P.anchors[a.id]
    assert abs(a.pos.x - P.S.center.x) < most_of(root, P) and on_scalp(root, P, a), (a.pos, off_cap(world(root, a.pos)))
    said.append('Snap to Mirror Plane: on the scalp')

    # any change saved from Python: a root moved by the model alone is held at the next save, past the edge on it
    root, P, c = fresh(Vector((.1, .6, 1.)))
    a = c.anchors[0]
    a.pos.copy(V3(*coords.from_blender(*(root.matrix_world.inverted() @ (CENTRE + Vector((0., .5, -.2)))))))
    session.save_project(root, P)
    assert at_rim(root, P, a), (world(root, a.pos), off_cap(world(root, a.pos)))
    said.append('moved by Python and saved: on the edge')

    # an older file: a root off the scalp stays there when read and saved, until it is moved
    root, P, c = fresh(Vector((.4, .4, 1.)))
    a = c.anchors[0]
    up = V3(*coords.from_blender(*(root.matrix_world.inverted().to_3x3() @ Vector((0., 0., .01)))))
    a.pos.add(up)
    hold.note(root, P)                                              # (as if the file had it so)
    session.save_project(root, P)
    off = world(root, a.pos)
    assert off_cap(off) > .008
    session.forget(root.name)
    root, P = S._current(); a = P.anchors[a.id]
    session.save_project(root, P)
    assert (world(root, a.pos) - off).length < 1e-6                 # (read again and saved: unchanged)
    a.pos.add(V3(.001, 0., 0.))
    session.save_project(root, P)
    assert on_scalp(root, P, a), off_cap(world(root, a.pos))
    said.append('an older root: unchanged until moved')

    # Reverse: the old tip, now the root, goes onto the scalp's nearest point; the old root stays
    root, P, c = fresh(Vector((-.2, -.2, 1.)))
    tip, old = c.anchors[-1], c.anchors[0]
    was = old.pos.clone()
    select.store(bpy.context.scene.hairmesh, Selection([c.id], []))
    assert bpy.ops.hairmesh.reverse_curves() == {'FINISHED'}
    root, P = S._current(); c = next(x for x in P.curves() if x.id == c.id)
    assert c.anchors[0].id == tip.id and on_scalp(root, P, c.anchors[0]), off_cap(world(root, c.anchors[0].pos))
    assert c.anchors[-1].pos.distanceTo(was) < 1e-12
    said.append('Reverse: the new root on the scalp')

    # Apply Symmetry: the mirrored root goes on the scalp; the root it copies, off it in an older file, stays
    gid = S.group('Side')
    root, P, c = fresh(Vector((-.5, -.2, 1.)), group='Side')
    a = c.anchors[0]
    a.pos.add(V3(*coords.from_blender(*(root.matrix_world.inverted().to_3x3() @ Vector((0., 0., .008))))))
    g = P.items[gid]
    g.sym = {'on': True, 'axis': 'x'}
    hold.note(root, P)
    session.save_project(root, P)
    off = world(root, a.pos)
    select.store(bpy.context.scene.hairmesh, Selection([g.id], []))
    assert bpy.ops.hairmesh.apply_symmetry() == {'FINISHED'}
    root, P = S._current()
    mg = next(x for x in P.items.values() if getattr(x, 'name', '') == g.name + ' mirror')
    roots = [x.anchors[0] for x in get('core.groups').curvesIn(P, mg)]
    assert roots and all(on_scalp(root, P, x) for x in roots), [off_cap(world(root, x.pos)) for x in roots]
    assert (world(root, P.anchors[a.id].pos) - off).length < 1e-6
    said.append('Apply Symmetry: the mirrored root on the scalp')

    # Duplicate, then G: the copy's root slides over the scalp
    root, P, c = fresh(Vector((.3, -.4, 1.)))
    select.store(bpy.context.scene.hairmesh, Selection([c.id], []))
    assert bpy.ops.hairmesh.duplicate() == {'FINISHED'}
    root, P = S._current()
    copy = P.curves()[-1]
    assert copy.id != c.id and on_scalp(root, P, copy.anchors[0])
    s = cam.screen(world(root, copy.anchors[0].pos))
    tr, ctx = grab(root, cam, [x.id for x in copy.anchors], line(s, (s[0] + 90, s[1] - 70), 15))
    tr._finish(ctx)
    root, P = S._current(); r = P.anchors[copy.anchors[0].id]
    assert r.pos.distanceTo(c.anchors[0].pos) > .003 and on_scalp(root, P, r), off_cap(world(root, r.pos))
    said.append('Duplicate and G: on the scalp')

    # the head and the cap hidden: the drag of a root still holds it on the scalp
    head, capo = bpy.data.objects['Head'], bpy.data.objects['Cap']
    head.hide_viewport = capo.hide_viewport = True
    root, P, c = fresh(Vector((0., -.3, 1.)))
    a = c.anchors[0]; start = a.pos.clone()
    s = cam.screen(world(root, a.pos))
    d, ctx = drag(root, cam, [a.id], a.id, line(s, (s[0] + 200, s[1] + 150)), keep=True)
    root, P = S._current(); a = P.anchors[a.id]
    head.hide_viewport = capo.hide_viewport = False                 # (shown again to measure: off_cap reads the cap as shown)
    assert a.pos.distanceTo(start) > .003 and on_scalp(root, P, a), off_cap(world(root, a.pos))
    said.append('head hidden: on the scalp')

    # what the save costs: the roots compared at every save, held when one moved
    import time
    root, P = S._current()
    t = time.perf_counter()
    for _ in range(20):
        hold.hold_moved(root, P)
    idle = (time.perf_counter() - t) / 20 * 1000
    a = P.curves()[0].anchors[0]
    a.pos.add(V3(.02, 0., 0.))
    t = time.perf_counter()
    got = hold.hold_moved(root, P)
    busy = (time.perf_counter() - t) * 1000
    assert got == [a]
    session.save_project(root, P)
    print(f'COST roots held at a save: {idle:.2f} ms with none moved, {busy:.1f} ms with one moved ({len(P.curves())} curves)')
    print('roots firm:', '; '.join(said))


def edit_pivot(root, ids):
    """the gizmo's place for these anchors: their middle (world)"""
    root, P = S._current()
    ps = [world(root, P.anchors[i].pos) for i in ids]
    return sum(ps, Vector()) / len(ps)


if __name__ == '__main__':
    setup()
    test_snap()
    test_snap_grab_gizmo()
    test_under_cursor()
    test_grab_gizmo_follow()
    test_drag_keys()
    test_roots_firm()
    print('Move checks passed')
