# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/move.py.

Moving Hair Shapes anchors by hand, on made-up geometry: a ball head 9 cm across the middle, a hair cap on its top
above a hairline 3 cm over the middle, and a box beside the head to snap to. Blender has no viewport in the background:
the drag in Select, G and the gizmo's move run their own code with a stand-in 3D View whose projection matrix is a
perspective camera's (region 1000 x 1000 px, focal 1000 px), from the front, at 45 degrees and from the side.

1.2.150: Blender's snapping (snapping.py): Vertex (mesh vertices and other anchors), Edge, Face Project, Face Nearest,
Increment; Ctrl turns it the other way; a vertex hidden behind the head is passed over; an axis keeps the snapped move
on it; the target marked for the viewport."""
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
        return model_ray(self.root, self.camera, event.mouse_region_x, event.mouse_region_y)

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


if __name__ == '__main__':
    setup()
    test_snap()
    test_snap_grab_gizmo()
    print('Move checks passed')
