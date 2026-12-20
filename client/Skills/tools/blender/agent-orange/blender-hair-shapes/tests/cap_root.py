# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/cap_root.py.

Root On Cap, Length Off Head (1.2.163) on a made-up head: a ball 9 cm across with an ear, a slab that stands 2 mm off
the side and 12 mm out, and by the other ear a plate leaning out from a foot half a mm off the head (1.2.169); the
hair cap is the top of a ball 0.3 mm bigger, open below a hairline 1 cm over the middle, so the face, the cheeks and
the ears have no cap. A lock traced on a sculpt whose cheek lies 5 mm inside the
head's (the cheek blades of a fitted bust) begins 5 cm below the hairline."""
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
HAIRLINE = CENTRE.z + .01                                           # the cap's rim
EAR_X = (HEAD + .002, HEAD + .014)
EAR_Y = .005
EAR_Z = (1.50, 1.53)
TRAGUS = (.003, .012, .014)                                         # thick, deep, tall: the plate by the other ear
TRAGUS_FOOT = 1.494
TRAGUS_GAP = .0005                                                  # its foot this far off the head
OFF = .001                                                          # off_skin's default
TOL = .00015                                                        # the ball's faces lie up to 0.1 mm inside it


def ball(name, radius, ear=False, above=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=radius, matrix=Matrix.Translation(CENTRE))
    if ear:
        size = (EAR_X[1] - EAR_X[0], 2 * EAR_Y, EAR_Z[1] - EAR_Z[0])
        middle = (sum(EAR_X) / 2, 0., sum(EAR_Z) / 2)
        bmesh.ops.create_cube(bm, size=1., matrix=Matrix.Translation(middle) @ Matrix.Diagonal((*size, 1.)))
        bmesh.ops.create_cube(bm, size=1., matrix=tragus())
    if above is not None:
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().z < above], context='FACES')
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def at(radius, azimuth, up):
    """the point this far from the head's middle, `azimuth` round from +X (the face is -Y) and `up` over level"""
    return CENTRE + radius * Vector((math.cos(up) * math.cos(azimuth), math.cos(up) * math.sin(azimuth), math.sin(up)))


def off_head(head, p):
    """how far world point p lies off the head's skin (negative under it)"""
    ok, q, n, _i = head.closest_point_on_mesh(p)
    return (p - q).length * (1 if (p - q).dot(n) >= 0 else -1)


def off_cap(cap, p):
    return (cap.closest_point_on_mesh(p)[1] - p).length


def length(line):
    return sum((b - a).length for a, b in zip(line, line[1:]))


def cheek(azimuth=-1.1, count=70):
    """a blade traced on the cheek, root first: 30 points 5 mm inside the head, then out to 5 mm over it"""
    out = []
    for k in range(count):
        up = -.45 - .006 * k
        r = HEAD - .005 if k < 30 else min(HEAD + .005, HEAD - .005 + .001 * (k - 30))
        out.append(at(r, azimuth - .002 * k, up))
    return out


def test_cheek(head, cap):
    """A blade that begins 5 cm below the hairline, on a sculpt 5 mm inside the head."""
    line = cheek()
    assert max(off_head(head, p) for p in line[:30]) < -.004
    # As before (cap=): the first Root Rise flies to the cap's rim, the rest stays inside the head.
    old = shapes.place_flow(line, cap=cap, rise=.008)
    assert (old[0] - line[0]).length > .04 and old[0].z > HAIRLINE - .002
    assert min(off_head(head, p) for p in old[12:30]) < -.004
    # Root On Cap: the root on the cap's rim, a bridge up the skin, the traced points all there and off the skin.
    rep = []
    got = shapes.place_flow(line, cap=cap, rise=.008, root_on_cap=True, report=rep)
    info = rep[0]
    extra = len(got) - len(line)
    assert info["root"] == "bridge" and extra == info["bridge_points"] + 1 and extra > 10, (info, extra)
    assert off_cap(cap, got[0]) < 1e-5 and abs(got[0].z - HAIRLINE) < .002, got[0]
    assert info["root_from"] > .04 and .04 < info["bridge"] < .08 and not info["straight"], info
    assert info["left"] == 0. and .005 < info["pushed"] < .008, info
    bridge = got[:extra + 1]
    assert max((b - a).length for a, b in zip(bridge, bridge[1:])) < .002 + 1e-6
    for p in got[1:]:
        assert off_head(head, p) > OFF * .25 - TOL, off_head(head, p)
    for p in got[6:]:                                               # (past the root's easing: the full distance)
        assert off_head(head, p) > OFF - TOL, off_head(head, p)
    body = got[extra:]
    assert len(body) == len(line)
    for a, b in zip(line, body):                                    # every traced point, only ever pushed out
        assert (b - a).dot((a - CENTRE).normalized()) > -1e-7
    assert all(a == b for a, b in zip(line[-12:], body[-12:]))      # those that stood clear: exactly as traced
    # The bridge arrives the way the blade runs, and the blade keeps its run.
    into = (body[0] - got[extra - 2]).normalized()
    run = (body[4] - body[0]).normalized()
    assert math.degrees(into.angle(run)) < 30, math.degrees(into.angle(run))
    assert abs(length(body) - length(line)) < .2 * length(line)
    # The curves and walls made of it go through no skin.
    ids = made("Blade", [got])
    assert not shapes.through_head(["Blade"])["Blade"]["through"]
    shapes.delete(["Blade"])
    return ids


def test_scalp(head, cap):
    """A line traced 2 cm over the cap, combed up over the top: it lies over the cap, so its root is drawn down onto
    the cap over Root Rise, under its first point, and the rest stays as traced."""
    line = [at(HEAD + .02, .3, .3 + .02 * k) for k in range(40)]
    rep = []
    got = shapes.place_flow(line, cap=cap, rise=.008, root_on_cap=True, report=rep)
    info = rep[0]
    assert info["root"] == "rise" and len(got) == len(line) and info["bridge"] == 0., info
    assert off_cap(cap, got[0]) < 1e-5
    assert (got[0] - (CENTRE + (line[0] - CENTRE).normalized() * CAP)).length < .0005
    at_ = [0.]
    for a, b in zip(line, line[1:]):
        at_.append(at_[-1] + (b - a).length)
    assert all(a == b for a, b, s in zip(line, got, at_) if s >= .008)    # past Root Rise: as traced
    assert info["left"] == 0. and info["pushed"] == 0.
    # Depth and Deeper at Tip from the head: 2 mm under the trace, never nearer the skin than off_skin.
    deep = shapes.place_flow(line, cap=cap, rise=.008, depth=.002, root_on_cap=True)
    assert all(abs((p - CENTRE).length - (HEAD + .018)) < .0002 for p in deep[20:])
    flat = shapes.place_flow(line, cap=cap, rise=.008, depth=.03, root_on_cap=True)
    assert all(abs(off_head(head, p) - OFF) < TOL for p in flat[20:]), [off_head(head, p) for p in flat[20:]]


def test_ear(head, cap):
    """A line traced on hair 1 cm thick up the side of the head, from below the hairline through the ear: the ear is
    part of the head, so the length goes round it."""
    line = [at(HEAD + .01, 0., -.12 + .012 * k) for k in range(60)]
    assert sum(1 for p in line if off_head(head, p) < 0) > 5         # (the sculpt runs through the ear's slab)
    rep = []
    got = shapes.place_flow(line, cap=cap, rise=.004, root_on_cap=True, report=rep)
    info = rep[0]
    assert info["left"] == 0., info
    assert off_cap(cap, got[0]) < 1e-5
    assert all(off_head(head, p) > OFF * .25 - TOL for p in got[1:])
    made("Ear", [got])
    assert not shapes.through_head(["Ear"])["Ear"]["through"]
    shapes.delete(["Ear"])


def tragus():
    """a plate 3 mm thick by the other ear (-X), leaning out 30 degrees from where it all but meets the head (half a
    mm off it at its foot): over its foot a crease that closes, under it open skin, as where an ear joins a head"""
    tilt = math.radians(30.)
    foot = at(HEAD + TRAGUS_GAP, math.pi, math.asin((TRAGUS_FOOT - CENTRE.z) / (HEAD + TRAGUS_GAP)))
    turn = Matrix.Rotation(-tilt, 4, 'Y')                          # (its top out along -X)
    middle = foot + (turn @ Vector((-TRAGUS[0] / 2, 0., TRAGUS[2] / 2)))
    return Matrix.Translation(middle) @ turn @ Matrix.Diagonal((*TRAGUS, 1.))


def crease_lines(count=5):
    """a sideburn traced 1 mm inside the head down past the plate, roots higher, over the cap: pushed 1 mm out, each
    line would run into the plate's foot (the sculpt lay in the ear)"""
    out = []
    for i in range(count):
        y = -.004 + .002 * i
        line = []
        for k in range(46):
            z = 1.522 - .001 * k
            r = math.sqrt(max((HEAD - .001) ** 2 - y * y - (z - CENTRE.z) ** 2, 0.))
            line.append(Vector((-r, y, z)))
        out.append(line)
    return out


def test_crease(head, cap):
    """A sheet traced through the foot of a crease that closes (1.2.169): every traced point kept, no curve and no
    wall through the head. Before, the points that lay in the head by the plate's foot went out each to its own
    closest skin, some into the crease and some under the plate, and the course between them, and the walls, ran
    through the plate's foot."""
    get = shapes._mods()[1]
    flow, coords = get('blender.flow'), get('blender.coords')
    lines = crease_lines()
    assert all(off_head(head, p) < -.0008 for line in lines for p in line)
    trace = flow.trace
    flow.trace = lambda *a, **k: ([list(l) for l in lines], {"lines": len(lines)})
    try:
        info = shapes.flow_group(None, "Crease", walls="OPEN", segs=2, root_end="HIGHER", spacing=.002,
                                 placement=dict(cap=cap, rise=.006, root_on_cap=True))
    finally:
        flow.trace = trace
    assert info["sheets"] == [5], info
    project = shapes._current()[1]
    curves = [[Vector(coords.to_blender(a.pos)) for a in project.items[c].anchors] for c in info["curves"]]
    assert all(len(c) >= 46 for c in curves), [len(c) for c in curves]
    found = shapes.through_head(["Crease"])["Crease"]
    assert not found["through"] and not found["rest"], found
    assert info["through"] == 0 and info["walls_through"] == 0, info
    shapes.delete(["Crease"])


def test_crease_points(head):
    """keep_out() on lines through the crease's foot: no point dropped or left under the skin, the course clear, and
    no straight step through the plate"""
    get = shapes._mods()[1]
    CR, coords = get('blender.cap_root'), get('blender.coords')
    root, P = shapes._current()
    unit = root.matrix_world.to_scale().x
    skin = CR.Skin(P, OFF / unit)
    inv = root.matrix_world.inverted()
    for line in crease_lines(3):
        pts = [Vector(coords.from_blender(*(inv @ p))) for p in line]
        got, _far = CR.keep_out(skin, pts, first=0, P=P)
        assert len(got) == len(pts)
        assert all(skin.depth(p) <= 0. for p in got), [i for i, p in enumerate(got) if skin.depth(p) > 0.]
        deep = CR._course_depth(P, skin, got, 0.) * unit
        assert deep < .0003, deep                                    # (Check Through Head: hair this near lies on it)
        # the steps that stood 1 mm apart still join: none through the tragus
        cuts = [(i, skin.cut(a, b) * unit) for i, (a, b) in enumerate(zip(got, got[1:])) if skin.cut(a, b) > 0.]
        assert not cuts, cuts


def test_narrow_crease(head):
    """Skin.clear() in a crease narrower than twice the distance: half way across it, and a point there stays"""
    get = shapes._mods()[1]
    CR, coords = get('blender.cap_root'), get('blender.coords')
    root, P = shapes._current()
    unit = root.matrix_world.to_scale().x
    skin = CR.Skin(P, .002 / unit)                                  # (the ear 2 mm off: no room for 2 mm each side)
    inv = root.matrix_world.inverted()
    x = Vector(coords.from_blender(*(inv @ Vector((HEAD + .0004, 0., 1.5015)))))
    q, n = skin.clear(x)
    assert n is not None
    gap = skin.bvh.find_nearest(q)[3] * unit
    assert .0009 < gap < .0011, gap
    again, n2 = skin.clear(q)
    assert n2 is None or (again - q).length * unit < 1e-6, (again - q).length * unit
    # with room for it, the full distance as before
    wide = CR.Skin(P, OFF / unit)
    q, _n = wide.clear(Vector(coords.from_blender(*(inv @ Vector((HEAD + .0002, 0., 1.5015))))))
    assert abs(wide.bvh.find_nearest(q)[3] * unit - OFF) < 1e-6


def made(name, lines, segs=2):
    with shapes.batch():
        gid = shapes.group(name)
        ids = [shapes.curve(gid, line) for line in lines]
        if len(ids) > 1:
            shapes.walls(ids, segs=segs, bulge=0.)
    return ids


def test_group(head, cap):
    """flow_group(placement=dict(root_on_cap=True)): a sheet of eight blades side by side, each bridged, their roots
    set apart on the rim, nothing through the head, and the mesh keeps every root column."""
    get = shapes._mods()[1]
    flow, coords = get('blender.flow'), get('blender.coords')
    lines = [cheek(-1.1 + .025 * i) for i in range(8)]
    trace = flow.trace
    flow.trace = lambda *a, **k: ([list(l) for l in lines], {"lines": len(lines)})
    try:
        info = shapes.flow_group(None, "Blades", walls="OPEN", segs=2, root_end="HIGHER", spacing=.002,
                                 placement=dict(cap=cap, rise=.008, root_on_cap=True))
    finally:
        flow.trace = trace
    assert info["sheets"] == [8] and info["bridged"] == 8, info
    assert info["through"] == 0 and info["walls_through"] == 0 and info["bridge_max"] < .08, info
    project = shapes._current()[1]
    curves = [[Vector(coords.to_blender(a.pos)) for a in project.items[c].anchors] for c in info["curves"]]
    roots = [c[0] for c in curves]
    assert max(off_cap(cap, p) for p in roots) < 1e-5
    assert min((b - a).length for a, b in zip(roots, roots[1:])) > .95 * .0005, roots
    assert all(len(c) > 70 for c in curves)                          # every traced point and a bridge
    assert min(off_head(head, p) for c in curves for p in c[6:]) > OFF - TOL
    found = shapes.through_head(["Blades"])["Blades"]
    assert not found["through"] and not found["rest"], found
    mesh = next(ob for ob in shapes.convert([info["group"]]) if ob.get("hairmesh_group") == "Blades")
    assert mesh["hs_roots"] == 2 * info["walls"], (mesh["hs_roots"], info["walls"])
    shapes.delete(["Blades"])


def test_reference(head, cap):
    """reference_path(root_on_cap=True): rays onto a sculpt whose face lies 5 mm inside the head; Max Height from the
    head, not the cap."""
    inner = ball("Inner", HEAD - .005)
    outer = ball("Outer", HEAD + .01)
    bpy.context.view_layer.update()
    rays = [(at(.4, -1.2, -.45 - .01 * k), (CENTRE - at(.4, -1.2, -.45 - .01 * k)).normalized()) for k in range(30)]
    rep = []
    got = shapes.reference_path(inner, rays, rise=.008, cap=cap, root_on_cap=True, report=rep)
    assert rep[0]["root"] == "bridge" and off_cap(cap, got[0]) < 1e-5, rep
    assert len(got) == len(rays) + rep[0]["bridge_points"] + 1
    assert min(off_head(head, p) for p in got[6:]) > OFF - TOL
    # Max Height 3 mm over the head on hair 1 cm thick, by the ear: measured from the head, not from the cap.
    up = [(at(.4, -.4, -.2 + .02 * k), (CENTRE - at(.4, -.4, -.2 + .02 * k)).normalized()) for k in range(20)]
    low = shapes.reference_path(outer, up, max_height=.003, cap=cap, root_on_cap=True, rise=.004)
    body = low[-len(up):]
    assert all(abs(off_head(head, p) - .003) < .0004 for p in body[8:]), [off_head(head, p) for p in body]
    for o in (inner, outer):
        bpy.data.objects.remove(o)


def test_errors(cap):
    line = cheek()
    for kw in (dict(root_on_cap=True), dict(root_on_cap=True, cap=cap, bridge="SOMETIMES"),
               dict(root_on_cap=True, cap=cap, lean=2.), dict(root_on_cap=True, cap=cap, off_skin=-.001)):
        try:
            shapes.place_flow(line, **kw)
        except ValueError:
            continue
        raise AssertionError(f"Accepted {kw}")
    try:
        shapes.place_sheet([line, line], cap=cap, off_skin=.002)
    except TypeError:
        pass
    else:
        raise AssertionError("Took a Root On Cap setting without root_on_cap")
    # bridge="NEVER" draws the root down along the line as Root Rise does; "ALWAYS" bridges a line over the cap too.
    rep = []
    shapes.place_flow(line, cap=cap, rise=.008, root_on_cap=True, bridge="NEVER", report=rep)
    assert rep[0]["root"] == "rise" and rep[0]["left"] == 0., rep
    over = [at(HEAD + .02, .3, .3 + .02 * k) for k in range(40)]
    rep = []
    shapes.place_flow(over, cap=cap, rise=.008, root_on_cap=True, bridge="ALWAYS", report=rep)
    assert rep[0]["root"] == "bridge", rep
    # lean moves the root back along the way the line points
    a, b = [], []
    pa = shapes.place_flow(line, cap=cap, root_on_cap=True, report=a)
    pb = shapes.place_flow(line, cap=cap, root_on_cap=True, lean=1., report=b)
    assert off_cap(cap, pb[0]) < 1e-5 and (pa[0] - pb[0]).length > .002, (pa[0], pb[0])


if __name__ == "__main__":
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    head = ball("Head", HEAD, ear=True)
    cap = ball("Cap", CAP, above=HAIRLINE)
    bpy.context.view_layer.update()
    shapes.project(head, "Cap root test")
    test_cheek(head, cap)
    test_scalp(head, cap)
    test_ear(head, cap)
    test_group(head, cap)
    test_narrow_crease(head)
    test_crease_points(head)
    test_crease(head, cap)
    test_reference(head, cap)
    test_errors(cap)
    print("Cap root checks passed")
