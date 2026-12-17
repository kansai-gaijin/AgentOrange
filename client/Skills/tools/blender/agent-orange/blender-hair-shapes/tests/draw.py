# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/draw.py.

Drawing in the Hair Shapes tool, on a made-up head: a ball 9 cm across the middle (life size), and a hair cap on its top
above a hairline 3 cm over the middle, 0.3 mm off it. The views are cameras 60 cm from the head at its height: from the
front, from 45 degrees and from the side.

1.2.132: every drawn curve has its root on the head (or on the cap when one is set): a first click or a stroke's start
off the head lands on the head's point nearest to the cursor's ray, a stroke drawn from its tip in the air onto the head
is turned round, and a root moved later goes back on the head."""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import shape_tools as shapes

CENTRE = Vector((0., 0., 1.5))
HEAD = .09
CAP = HEAD + .0003
HAIRLINE = .03                       # the cap covers the ball from this far above the middle
EYE = .6                             # the cameras' distance from the head's middle
FOCAL = 1000.                        # pixels


def ball(name, radius, above=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=radius, matrix=Matrix.Translation(CENTRE))
    if above is not None:
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().z < CENTRE.z + above], context='FACES')
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def mods():
    get = shapes._mods()[1]
    return SimpleMods(get)


class SimpleMods:
    def __init__(self, get):
        self.edit, self.freehand, self.rooted = get('core.edit'), get('core.freehand'), get('core.rooted')
        self.pick, self.coords, self.draw = get('blender.pick'), get('blender.coords'), get('blender.ops_draw')
        self.V3, self.Ray = get('core.vec3').V3, get('core.raycast').Ray


class Camera:
    """a perspective camera at the head's height, `angle` degrees round from the front (the front looks along +y),
    in world space; rays and directions in the project's space"""

    def __init__(self, m, root, angle, height=0.):
        a = math.radians(angle)
        self.m, self.root = m, root
        self.pos = CENTRE + Vector((EYE * math.sin(a), -EYE * math.cos(a), height))
        self.fwd = (CENTRE - self.pos).normalized()
        self.right = self.fwd.cross(Vector((0., 0., 1.))).normalized()
        self.up = self.right.cross(self.fwd)
        self.inv = root.matrix_world.inverted()

    def screen(self, p):
        rel = Vector(p) - self.pos
        z = rel.dot(self.fwd)
        return FOCAL * rel.dot(self.right) / z, FOCAL * rel.dot(self.up) / z

    def model_dir(self, d):
        return self.m.V3(*self.m.coords.from_blender(*(self.inv.to_3x3() @ d).normalized())).normalize()

    def ray(self, x, y):
        d = self.fwd + self.right * (x / FOCAL) + self.up * (y / FOCAL)
        return self.m.Ray(model(self.m, self.root, self.pos), self.model_dir(d))

    def cam(self):
        return self.model_dir(self.fwd)


def model(m, root, p):
    return m.V3(*m.coords.from_blender(*(root.matrix_world.inverted() @ Vector(p))))


def world(m, root, v):
    return root.matrix_world @ Vector(m.coords.to_blender(v))


def off_head(m, root, v):
    """how far a model point lies from the ball's surface, in metres (out: positive)"""
    return (world(m, root, v) - CENTRE).length - HEAD


def stroke_of(m, cam, screen, hits, rules, P, lift=0., rise=0., place=None):
    """a Freehand stroke through the screen points, as ops_draw._sample takes them (the filter, the edge, the samples in
    between, the point), then settle as _stroke_finish: (points, normals, turned)"""
    fh = m.freehand
    st = fh.Stroke(lift=lift, rise=rise)
    jump = P.S.scale * (fh.JUMP / 100)
    piv = model(m, cam.root, CENTRE)
    cd = cam.cam()
    ground = rules.ground if rules is not None else None
    edge_px = fh.ENTER_PX if ground is not None else None
    for x, y in screen:
        before = st.screen
        if not fh.farEnough(st, x, y):
            continue
        edge = fh.enterSurface(st, before, (x, y), cam.ray, cd, piv, hits, jump, gap_of=None, rules=rules, edge_px=edge_px)
        if edge is not None:
            before = edge
        fh.fillIn(st, before, (x, y), cam.ray, cd, piv, hits, jump, gap_of=None, rules=rules)
        fh.strokePoint(st, cam.ray(x, y), cd, piv, hits, jump, gap_of=None, rules=rules)
    if ground is None:
        return list(st.pts), list(st.normals), False
    return fh.settle(st.pts, st.normals, ground, place, st.rays, st.held, lift, rise)


def line(a, b, step=2.):
    """screen points from a to b, `step` pixels apart"""
    n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / step))
    return [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n + 1)]


def test_root_core(m, root, P, cap):
    """rooted.rootAt and placePoint: a ray beside the head roots on the head's outline nearest to it; one on the
    head roots where it hits; with the cap, one on the face roots on the cap's edge, one beside the head on the cap"""
    ground = m.pick.draw_ground(root, P)
    front = Camera(m, root, 0.)
    unit = root.matrix_world.to_scale().x
    rules = m.rooted.Rules(ground=ground, centre=P.S.center.clone())
    # beside the head, 2 cm out from its outline at its middle's height
    x = front.screen(CENTRE + Vector((HEAD + .02, 0., 0.)))[0]
    ray = front.ray(x, 0.)
    got = m.rooted.rootAt(ground, ray)
    p = world(m, root, got[0])
    assert abs((p - CENTRE).length - HEAD) < 2e-4, p
    o, d = front.pos, (world(m, root, ray.origin.clone().add(ray.direction)) - front.pos).normalized()
    off = lambda q: ((q - o) - d * (q - o).dot(d)).length                    # noqa: E731 (how far q is from the ray)
    assert abs(p.z - CENTRE.z) < 1e-3 and p.x > 0 and abs(off(p) - (off(CENTRE) - HEAD)) < 2e-4, p   # (the outline nearest the ray)
    old = m.edit.placePoint(P, ray, front.cam(), model(m, root, CENTRE), None, True)
    new = m.edit.placePoint(P, ray, front.cam(), model(m, root, CENTRE), None, True, rules)
    lift = .012 * P.S.scale * unit
    assert abs(off_head(m, root, new) - lift) < 2e-4, off_head(m, root, new)
    print(f"ROOT beside the head (2 cm out, front view, pivot at the head's middle): before {off_head(m, root, old) * 1000:.1f} mm "
          f"off the head, after {off_head(m, root, new) * 1000:.1f} mm (the click's lift)")
    piv = model(m, root, CENTRE + Vector((0., -.3, 0.)))                    # (the pivot 30 cm in front of the head)
    old = m.edit.placePoint(P, ray, front.cam(), piv, None, True)
    print(f"ROOT the same with the pivot 30 cm in front: before {off_head(m, root, old) * 1000:.1f} mm off the head")
    # on the head: where the ray hits, lifted
    ray = front.ray(*front.screen(CENTRE + Vector((.03, -.08, .02))))
    hit = m.pick.head_hit(P, ray)
    new = m.edit.placePoint(P, ray, front.cam(), model(m, root, CENTRE), None, True, rules)
    assert abs((world(m, root, new) - world(m, root, hit[0])).length - lift) < 1e-6
    # under the cursor, below the head
    ray = front.ray(*front.screen(CENTRE + Vector((0., 0., -HEAD - .05))))
    o, d = front.pos, (world(m, root, ray.origin.clone().add(ray.direction)) - front.pos).normalized()
    p = world(m, root, m.rooted.rootAt(ground, ray)[0])
    assert abs((p - CENTRE).length - HEAD) < 2e-4 and p.z < CENTRE.z - .08 and abs(off(p) - (off(CENTRE) - HEAD)) < 2e-4, p
    # the cap: on the forehead (the head hit first) -> the cap's edge above it; beside the head -> the cap
    scalp = m.pick.draw_ground(root, P, cap)
    brow = CENTRE + Vector((0., -math.sqrt(HEAD ** 2 - .01 ** 2), .01))      # (the forehead, 2 cm under the hairline)
    ray = front.ray(*front.screen(brow))
    p = world(m, root, m.rooted.rootAt(scalp, ray)[0])
    assert abs((p - CENTRE).length - CAP) < 3e-4 and abs(p.z - (CENTRE.z + HAIRLINE)) < 2.5e-3 and p.y < 0 and abs(p.x) < 3e-3, p
    ray = front.ray(*front.screen(CENTRE + Vector((0., -.03, HEAD * .9))))    # (on the cap, near the top)
    hit = scalp.hit(ray)
    p = world(m, root, m.rooted.rootAt(scalp, ray)[0])
    assert hit is not None and (p - world(m, root, hit[0])).length < 1e-6 and abs((p - CENTRE).length - CAP) < 3e-4
    ray = front.ray(x, 0.)                                                  # (beside the head at its middle: under the hairline)
    p = world(m, root, m.rooted.rootAt(scalp, ray)[0])
    assert abs((p - CENTRE).length - CAP) < 3e-4 and abs(p.z - (CENTRE.z + HAIRLINE)) < 2.5e-3 and p.x > 0, p
    n = m.rooted.rootAt(scalp, ray)[1]
    assert n.dot(model(m, root, p).clone().sub(model(m, root, CENTRE))) > 0  # (out of the head)


def test_anchors(m, root, P):
    """the Draw's Anchors (addDrawPoint, as a click does): a curve begun beside the head roots on it"""
    ground = m.pick.draw_ground(root, P)
    rules = m.rooted.Rules(ground=ground, centre=P.S.center.clone())
    front = Camera(m, root, 30.)
    piv = model(m, root, CENTRE)
    state = m.edit.DrawState()
    for p in (CENTRE + Vector((HEAD + .03, 0., .01)), CENTRE + Vector((HEAD + .03, 0., -.08))):
        m.edit.addDrawPoint(P, state, front.ray(*front.screen(p)), front.cam(), piv, rules=rules)
    c = m.edit.finishDrawing(P, state)
    assert c is not None and len(c.anchors) == 2
    lift = .012 * P.S.scale * root.matrix_world.to_scale().x
    assert abs(off_head(m, root, c.anchors[0].pos) - lift) < 2e-4, off_head(m, root, c.anchors[0].pos)
    m.edit.deleteItem(P, c.id)


def test_freehand(m, root, P):
    """Freehand strokes (the core's samples as the Draw takes them, then settle): drawn from the tip onto the head,
    turned round; pressed just beside the outline, started where they meet it (1.2.36, as before); all in the air,
    rooted on the head's outline nearest the press; begun on the head, as before"""
    ground = m.pick.draw_ground(root, P)
    rules = m.rooted.Rules(ground=ground, centre=P.S.center.clone())
    hits = [lambda ray: m.pick.head_hit(P, ray)]
    cam = Camera(m, root, 20.)
    place = m.draw.hang_place(rules, cam.cam())
    below = cam.screen(CENTRE + Vector((.04, 0., -HEAD - .08)))
    onto = cam.screen(CENTRE + Vector((.04, -.07, .02)))
    # from the tip in the air up onto the head: turned round, the root the end on the head
    pts, normals, turned = stroke_of(m, cam, line(below, onto), hits, rules, P, place=place)
    assert turned and normals[0] is not None and normals[-1] is None
    assert abs(off_head(m, root, pts[0])) < 2e-4 and off_head(m, root, pts[-1]) > .02
    end = m.pick.head_hit(P, cam.ray(*onto))[0]
    assert (world(m, root, pts[0]) - world(m, root, end)).length < .005      # (the last sample the filter kept, by the release)
    # pressed 2 px beside the outline (4 over the top's own point, which lies just behind it), then over the head: not turned, the root where it meets the head (1.2.36)
    edge = cam.screen(CENTRE + Vector((0., 0., HEAD)))
    pts, normals, turned = stroke_of(m, cam, line((edge[0], edge[1] + 4.), (edge[0] + 5., edge[1] - 60.)), hits, rules, P, place=place)
    assert not turned and normals[0] is not None and abs(off_head(m, root, pts[0])) < 2e-4
    assert world(m, root, pts[0]).z > CENTRE.z + HEAD - .01
    # all in the air beside the head: the root on the head's outline next to the press
    side = cam.screen(CENTRE + Vector((HEAD + .02, 0., .02)))
    pts, normals, turned = stroke_of(m, cam, line(side, (side[0] + 10., side[1] - 150.)), hits, rules, P, place=place)
    assert not turned and normals[0] is not None and abs(off_head(m, root, pts[0])) < 2e-4
    assert all(n is None for n in normals[1:]) and all(off_head(m, root, p) > .005 for p in pts[1:])
    # the same without the rules (the original's way): the root on the plane through the pivot
    old = stroke_of(m, cam, line(side, (side[0] + 10., side[1] - 150.)), hits, None, P)[0]
    print(f"FREEHAND all in the air beside the head: root before {off_head(m, root, old[0]) * 1000:.1f} mm off the head, "
          f"after {off_head(m, root, pts[0]) * 1000:.2f} mm")
    # begun on the head: as before
    a = stroke_of(m, cam, line(onto, below), hits, rules, P, place=place)
    b = stroke_of(m, cam, line(onto, below), hits, None, P)
    assert not a[2] and a[0][0].distanceTo(b[0][0]) < 1e-12


def test_operator(m, root, P, cap):
    """the Draw operator's non-modal forms: a stroke given root-last (in the air first) is turned round, its root on the
    head; with the scene's hair cap set, a click's root given on the face goes to the cap's edge"""
    hm = bpy.context.scene.hairmesh
    hm.draw_distance, hm.draw_rise, hm.draw_simplify_mode = 0., 0., 'ALL'
    bpy.context.view_layer.objects.active = root
    on = CENTRE + Vector((.02, -math.sqrt(HEAD ** 2 - .02 ** 2 - .01 ** 2), .01))
    hang = [CENTRE + Vector((.03, -.09, -.02 - .02 * k)) for k in range(6)]
    pts = [model(m, root, p) for p in reversed(hang)] + [model(m, root, on)]
    normals = [None] * len(hang) + [model(m, root, on).clone().sub(model(m, root, CENTRE)).normalize()]
    gid = shapes.group("Turned")
    stroke = json.dumps({'pts': [[p.x, p.y, p.z] for p in pts], 'normals': [[n.x, n.y, n.z] if n else None for n in normals]})
    assert bpy.ops.hairmesh.draw_curve(stroke_json=stroke, group=gid) == {'FINISHED'}
    root2, P = shapes._current()
    c = next(c for c in P.curves() if c.parent == gid)
    assert abs(off_head(m, root, c.anchors[0].pos)) < 2e-4 and (world(m, root, c.anchors[0].pos) - on).length < 1e-4
    assert (world(m, root, c.anchors[-1].pos) - hang[-1]).length < 1e-4 and (world(m, root, c.anchors[1].pos) - hang[0]).length < 1e-4
    # a click's root given on the face, with the cap set: on the cap's edge
    if not hasattr(bpy.types.Scene, 'hs_cap'):
        bpy.types.Scene.hs_cap = bpy.props.PointerProperty(type=bpy.types.Object)
    bpy.context.scene.hs_cap = cap
    face = CENTRE + Vector((0., -HEAD - .012 * .18, -.02))
    gid = shapes.group("Scalp")
    assert bpy.ops.hairmesh.draw_curve(points_json=json.dumps([list(model(m, root, p).toArray()) for p in (face, face + Vector((0., -.02, -.05)))]), group=gid) == {'FINISHED'}
    root2, P = shapes._current()
    c = next(c for c in P.curves() if c.parent == gid)
    p = world(m, root, c.anchors[0].pos)
    assert abs(p.z - (CENTRE.z + HAIRLINE)) < 2.5e-3 and p.y < 0 and (p - CENTRE).length > CAP - 1e-4, p
    bpy.context.scene.hs_cap = None
    hm.draw_distance, hm.draw_simplify_mode = 1.2, 'TOLERANCE'


def test_moved(m):
    """a root moved off the head goes back on it (ops_draw.RootKeep, as the drag, G and the gizmo use it), at its
    height; the one under a dragged cursor where the cursor aims. Only roots: not a curve's other anchors, nor the first
    anchor of a curve that is another's middle"""
    root, P = shapes._current()
    e = m.edit
    c = e.newCurveLook(e.makeCurve(P, None))
    pts = [CENTRE + Vector((0., 0., HEAD + .002)), CENTRE + Vector((0., -.05, HEAD)), CENTRE + Vector((0., -.1, .05))]
    for p in pts:
        c.anchors.append(e.newAnchor(P, model(m, root, p)))
    branch = e.newCurveLook(e.makeCurve(P, None))
    branch.anchors += [c.anchors[1], e.newAnchor(P, model(m, root, CENTRE + Vector((.05, -.1, .0))))]
    keep = m.draw.RootKeep(bpy.context, root, P, c.anchors + branch.anchors)
    assert keep.roots == [c.anchors[0]], keep.roots
    assert abs(keep.heights[0] * root.matrix_world.to_scale().x - .002) < 2e-4, keep.heights
    moved = model(m, root, CENTRE + Vector((.04, -.03, HEAD + .03)))       # (G took it 3 cm up and aside)
    c.anchors[0].pos.copy(moved)
    keep.apply(P)
    p = world(m, root, c.anchors[0].pos)
    assert abs((p - CENTRE).length - HEAD - .002) < 3e-4, p
    assert (p - CENTRE).normalized().dot((Vector(world(m, root, moved)) - CENTRE).normalized()) > .999
    others = [world(m, root, a.pos) for a in c.anchors[1:]]
    assert all((q - r).length < 1e-6 for q, r in zip(others, pts[1:]))      # (the rest stay)
    front = Camera(m, root, 0.)                                             # (a drag: the cursor beside the head)
    ray = front.ray(*front.screen(CENTRE + Vector((HEAD + .03, 0., .0))))
    keep.apply(P, c.anchors[0], ray)
    p = world(m, root, c.anchors[0].pos)
    assert abs((p - CENTRE).length - HEAD - .002) < 3e-4 and p.x > .08, p
    e.deleteItem(P, branch.id); e.deleteItem(P, c.id)


if __name__ == "__main__":
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    head, cap = ball("Head", HEAD), ball("Cap", CAP, above=HAIRLINE)
    bpy.context.view_layer.update()
    shapes.project(head, "Draw test")
    root, P = shapes._current()
    m = mods()
    test_root_core(m, root, P, cap)
    test_anchors(m, root, P)
    test_freehand(m, root, P)
    test_operator(m, root, P, cap)
    test_moved(m)
    print("Draw checks passed")
