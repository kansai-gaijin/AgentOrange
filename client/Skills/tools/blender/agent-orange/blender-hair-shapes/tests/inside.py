# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/inside.py.

What report() counts as inside and what Keep Out Of Head moves (1.2.122, group version 5), on made-up meshes.
The bust is a bell: a cone closed at its top whose wall flares out at 45 degrees down to an open edge, the way a
shoulder runs out to where a bust is cut off. Under that cut a point can lie far behind the wall's faces with its
nearest point of the mesh some millimetres in from the edge, and no skin was gone through to get there. The closed
head is a ball, moved and turned as an object; the same ball with one face taken out, far from the hair, has an open
edge and is judged by the new rule. Each strand is an object of its own, its points given."""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hair_shapes as hs
from rest import behind_skin, keep_out_moves, open_edges

TOP, LOW, WIDE = .3, .1, .2          # the bell: its top, the height of its open edge, the radius there
SIDES, RINGS = 64, 40
BALL = .09
MM = .001


def bell(name, knob=None):
    """knob: a closed ball of this radius as well, part of the same mesh, its centre in the wall .1 up from the open
    edge in the strands' plane: half of it stands out of the bell and half lies in its hollow"""
    bm = bmesh.new()
    if knob is not None:
        bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=knob, matrix=Matrix.Translation(wall(.1, 0.)))
    apex = bm.verts.new((0., 0., TOP))
    last = None
    for k in range(1, RINGS + 1):
        r, z = WIDE * k / RINGS, TOP + (LOW - TOP) * k / RINGS
        ring = [bm.verts.new((r * math.cos(2 * math.pi * j / SIDES), r * math.sin(2 * math.pi * j / SIDES), z))
                for j in range(SIDES)]
        for j in range(SIDES):
            a, b = ring[j], ring[(j + 1) % SIDES]
            bm.faces.new((apex, a, b) if last is None else (last[j], a, b, last[(j + 1) % SIDES]))
        last = ring
    return built(name, bm)


def ball(name, matrix, hole=False):
    """hole: the face nearest its own -X is taken out"""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=BALL)
    if hole:
        bmesh.ops.delete(bm, geom=[min(bm.faces, key=lambda f: f.calc_center_median().x)], context='FACES')
    ob = built(name, bm)
    ob.matrix_world = matrix
    bpy.context.view_layer.update()
    return ob


def built(name, bm):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


# The strands of the bell lie in the plane through the middle of one of its flat sides.
SIDE = Vector((math.cos(math.pi / SIDES), math.sin(math.pi / SIDES), 0.))
EDGE = SIDE * (WIDE * math.cos(math.pi / SIDES)) + Vector((0., 0., LOW))     # the middle of that side's open edge
ALONG = (EDGE - Vector((0., 0., TOP))).normalized()                          # down the wall
OUT = (SIDE * (TOP - LOW) + Vector((0., 0., EDGE.dot(SIDE)))).normalized()   # the wall's front


def wall(up, off):
    """the point whose nearest point of the wall lies `up` from the open edge, `off` in front of the wall (behind: < 0)"""
    return EDGE - ALONG * up + OUT * off


def below(inward, down):
    """a point under the open edge: this far in towards the axis and this far down from it"""
    return EDGE - SIDE * inward - Vector((0., 0., down))


ACROSS = Vector((-SIDE.y, SIDE.x, 0.))                                       # level, along that side of the bell


def hanging(up, deep=.015, step=.005):
    """the middle line of a lock that hangs beside the bell, root first, a point every `step` at most: from 8 cm out
    and 12 cm over its open edge down to 3 cm outside the edge and 5 mm under it, then in under the edge to the point
    whose nearest point of the wall lies `up` in from the edge and `deep` behind the wall (tests/through.py and
    tests/rest.py: Check Through Head and Rest On Body past an open edge, 1.2.126 and 1.2.127)"""
    corners = [EDGE + SIDE * .08 + Vector((0., 0., .12)), EDGE + SIDE * .03 - Vector((0., 0., .005)), wall(up, -deep)]
    out = [corners[0]]
    for a, b in zip(corners, corners[1:]):
        count = max(1, math.ceil((b - a).length / step))
        out += [a.lerp(b, k / count) for k in range(1, count + 1)]
    return out


def lock_lines(middle, width=.11, out=.04):
    """three curves of a closed lock round its middle line: two `width` to either side of it along the bell's side
    (with no bulge the wall between them, half way, is that middle line) and one `out` further out from the bell"""
    return [[p + ACROSS * width for p in middle], [p - ACROSS * width for p in middle], [p + SIDE * out for p in middle]]


def strand(name, line, head=None):
    """a hair object of one strand; with `head`, under a Keep Out Of Head modifier"""
    data = bpy.data.hair_curves.new(name)
    data.add_curves([len(line)])
    for p, co in zip(data.points, line):
        p.position = co
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    if head is not None:
        hs._keep_out(ob, head)
    return ob


def kept(ob):
    """the strand's points as its modifiers leave them"""
    bpy.context.view_layer.update()
    return [p.position.copy() for p in ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.points]


def measured(body, p):
    """(height over the nearest face, distance to it, the nearest point) of world point p against mesh object body"""
    ok, q, n, _i = body.closest_point_on_mesh(body.matrix_world.inverted() @ p)
    c = body.matrix_world @ q
    return (p - c).dot(body.matrix_world.to_3x3() @ n), (p - c).length, c


def as_before(body, edges, line):
    """report()'s measure up to 1.2.121: each point after the root by its nearest face alone, in metres"""
    deep = 0.
    for p in line[1:]:
        h, _d, c = measured(body, p)
        if h < -.0005 and not any(_near(c, a, b) for a, b in edges):
            deep = max(deep, -h)
    return deep


def _near(c, a, b):
    t = max(0., min(1., (c - a).dot(b - a) / max((b - a).length_squared, 1e-18)))
    return (c - a - (b - a) * t).length <= .002


def counted(body, name, line, inside, depth=None, avoid=None):
    """One strand against `body`: report() on it as given counts it or not (`inside`), `depth` deep in metres, and
    the same when `body` is a mesh in `avoid` (with the head `avoid`, which the strand is nowhere near)."""
    raw = strand(name, line)
    said = hs.report([raw], body)[raw.name]
    assert said["inside"] == (1 if inside else 0), (name, said)
    if depth is not None:
        assert said["inside_deepest_mm"] == round(depth * 1000, 1), (name, said, depth)
    if avoid is not None:
        other = hs.report([raw], avoid, avoid=[body])[raw.name]
        assert (other["inside"], other["inside_deepest_mm"]) == (said["inside"], said["inside_deepest_mm"]), (name, other)


def kept_out(body, edges, name, line, inside, moved=None):
    """One strand under Keep Out Of Head on `body`: it moves the points keep_out_moves() says and no other (the root
    aside: it is set on the head anyway), and `moved` of them (a set of indices) when given. Returns what it left."""
    live = strand(name + " kept", line, body)
    new = kept(live)
    told = keep_out_moves(body, edges, line)
    went = [(a - b).length > 1e-6 for a, b in zip(line, new)]
    assert went[1:] == told[1:], (name, went, told)
    if moved is not None:
        assert {k for k, m in enumerate(went) if m and k} == moved, (name, went)
    for k, p in enumerate(new):
        if k and went[k]:                                           # set Margin over the skin
            assert abs(measured(body, p)[0] - .0005) < 5e-5, (name, k)
    # report() counts no point the modifier would leave, as long as the strand stays within its Reach
    if all(measured(body, p)[1] < .03 for p in line):
        assert inside == any(m and measured(body, p)[0] < -.0005 for m, p in list(zip(told, line))[1:]), name
    return new


def checked(body, edges, name, line, inside, depth=None, moved=None, avoid=None):
    counted(body, name, line, inside, depth, avoid)
    return kept_out(body, edges, name, line, inside, moved)


def test_open(avoid):
    """The bell: past its open edge nothing is inside; through its wall, or under it from the root, is."""
    body = bell("Bell")
    edges = open_edges(body)
    assert len(edges) == SIDES
    assert abs(OUT.dot(ALONG)) < 1e-6 and all(abs(measured(body, wall(up, off))[0] - off) < 1e-6
                                              for up, off in ((.05, .003), (.003, -.010), (.008, -.015)))
    outside = [wall(.14 - .02 * k, 3 * MM) for k in range(7)]       # down the front of the wall, 3 mm off it
    turn = [below(-4 * MM, 3 * MM), below(0., 6 * MM)]              # round the open edge, under it
    end = [below(2 * MM, 5 * MM), wall(3 * MM, -10 * MM), wall(8 * MM, -15 * MM)]
    # The end hangs under the cut, behind the wall's faces: its nearest point of the mesh on the open edge, then
    # 3 and 8 mm in from it. Every point is nearer the mesh than the modifier's Reach.
    for p, (far_in, deep) in zip(end, ((0., 4.95), (3., 10.), (8., 15.))):
        h, d, c = measured(body, p)
        assert p.z < LOW - 4 * MM and abs((c - EDGE).length - far_in * MM) < .05 * MM and abs(h + deep * MM) < .05 * MM
        assert d < .03
    past = outside + turn + end
    assert as_before(body, edges, past) > 14.9 * MM                 # (1.2.121 counted it, 15 mm deep)
    assert [behind_skin(body, edges, p) for p in end] == [False, True, True]    # (and group version 4 moved the last two)
    new = checked(body, edges, "Past the cut", past, inside=False, moved=set(), avoid=avoid)
    assert all((a - b).length < 1e-6 for a, b in zip(past[1:], new[1:]))
    # On up into the hollow of the bell through its opening: no skin was gone through.
    hollow = past + [wall(.02 * k, -10 * MM) for k in (1, 2, 3)]
    assert measured(body, hollow[-1])[0] < -9.9 * MM and hollow[-1].z > LOW + .03
    checked(body, edges, "Into the hollow", hollow, inside=False, moved=set(), avoid=avoid)
    # The same strand pushed in through the wall above the cut: from there on it is under the skin, down to its end.
    through = outside[:4] + [wall(.07 - .01 * k, -6 * MM) for k in range(6)] + end
    deep = max(-measured(body, p)[0] for p in through)
    assert abs(deep - 15 * MM) < .05 * MM
    new = checked(body, edges, "Through the wall", through, inside=True, depth=deep, avoid=avoid,
                  moved={k for k in range(4, len(through)) if k != len(through) - 3})   # all but the one at the open edge
    said = hs.report([strand("Kept out", new)], body)["Kept out"]
    assert not said["inside"], said
    # It dips 2 mm under the wall and comes out again, then hangs past the cut: the dip counts, the end does not.
    dip = outside[:2] + [wall(.10, -2 * MM), wall(.09, -2 * MM)] + outside[3:] + turn + end
    checked(body, edges, "A dip", dip, inside=True, depth=2 * MM, moved={2, 3}, avoid=avoid)
    # A root 3 mm under the wall, the strand under it from there for two points more, then out and past the cut.
    rooted = [wall(.10 - .01 * k, -3 * MM) for k in range(3)] + [wall(.07 - .01 * k, 3 * MM) for k in range(7)] + turn + end
    checked(body, edges, "Root under", rooted, inside=True, depth=3 * MM, moved={1, 2}, avoid=avoid)
    # A strand that begins under the cut, its root's nearest point of the mesh the open edge: beside the mesh.
    hanging = end + [wall(12 * MM, -20 * MM), wall(16 * MM, -25 * MM)]
    assert as_before(body, edges, hanging) > 24.9 * MM
    checked(body, edges, "From under the cut", hanging, inside=False, moved=set(), avoid=avoid)
    # Deeper than the modifier's Reach: report() counts it, the modifier moves only what it reaches.
    far = outside[:3] + [wall(.09, -20 * MM), wall(.09, -40 * MM)]
    assert measured(body, far[-1])[1] > .03
    checked(body, edges, "Past Reach", far, inside=True, depth=40 * MM, moved={3}, avoid=avoid)
    # In the skin, within Margin of it either side: lifted as before, and not counted.
    skin = outside[:2] + [wall(.10, -.3 * MM), wall(.09, .2 * MM)] + outside[3:]
    checked(body, edges, "In the skin", skin, inside=False, moved={2, 3}, avoid=avoid)


def test_knob():
    """Two shells in one mesh, the bell and a ball through its wall: under the bell's skin by way of the ball."""
    body = bell("Knobbed", knob=.02)
    edges = open_edges(body)
    assert len(edges) == SIDES
    # In through the ball where it stands out of the bell, on through the bell's wall inside the ball, out of the
    # ball into the bell's hollow and along under the wall: in twice and out once, the last of them out.
    # The deepest points are the last two, 9 mm under the wall, after a point that is not deep: it lies in the hollow
    # and its nearest face is the ball's, from the front.
    line = [wall(.1, .03), wall(.1, .012), wall(.1, -.012), wall(.07, -.03), wall(.06, -.009), wall(.05, -.009)]
    assert [measured(body, p)[0] < -.0005 for p in line] == [False, True, True, False, True, True]
    deep = as_before(body, edges, line)
    assert abs(deep - .009) < 1e-5 and max(-measured(body, p)[0] for p in line[:3]) < .0085
    checked(body, edges, "Through the knob", line, inside=True, depth=deep, moved={1, 2, 4, 5})
    # Round the open edge and up the hollow to the same place: no skin was gone through.
    line = [wall(.03, .003), below(-4 * MM, 3 * MM), below(0., 6 * MM), below(.03, 5 * MM), wall(.06, -.009), wall(.05, -.009)]
    assert as_before(body, edges, line) > .0089
    checked(body, edges, "Round to the knob", line, inside=False, moved=set())


def test_closed(matrix, hole=False):
    """A closed head: what counted before 1.2.122 counts, as deep. With `hole` it has an open edge, far from the hair,
    and the rule for meshes with open edges gives the same."""
    body = ball("Holed" if hole else "Ball", matrix, hole)
    edges = open_edges(body)
    assert len(edges) == (4 if hole else 0)
    at = lambda r, a: matrix @ (Vector((math.sin(a), .02, math.cos(a))) * r)   # noqa: E731
    over = BALL + 3 * MM
    lines = {
        "dips": ([at(over, .1 * k) for k in range(3)] + [at(BALL - 2 * MM, .3), at(BALL - 2 * MM, .4)]
                 + [at(over, .1 * k) for k in range(5, 8)], True),
        "skims": ([at(over, .1 * k) for k in range(3)] + [at(BALL - .3 * MM, .3)] + [at(over, .1 * k) for k in range(4, 7)], False),
        "goes in and stays": ([at(over, .1 * k) for k in range(3)] + [at(BALL - 5 * MM * k, .3) for k in range(1, 5)], True),
        "goes through": ([at(over, 0.)] + [matrix @ Vector((0., .02, BALL - .01 * k)) for k in range(1, 18)]
                         + [matrix @ Vector((0., .02, -over))], True),
        "root under": ([at(BALL - 3 * MM, .1 * k) for k in range(3)] + [at(over, .1 * k) for k in range(3, 6)], True),
        "root under, stays": ([at(BALL - 3 * MM - 2 * MM * k, .1 * k) for k in range(5)], True),
        "clear": ([at(over, .1 * k) for k in range(8)], False),
    }
    for name, (line, inside) in lines.items():
        deep = as_before(body, edges, line)
        assert (deep > 0.) == inside, (name, deep)
        new = checked(body, edges, body.name + " " + name, line, inside=inside, depth=deep)
        assert [(a - b).length > 1e-6 for a, b in zip(line, new)][1:] == [behind_skin(body, edges, p) for p in line][1:]


if __name__ == "__main__":
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    assert hs.keep_out_group()["hs_version"] == hs.KEEP_OUT_VERSION == 5
    turned = Matrix.Translation((1., .4, .2)) @ Euler((.4, -.7, 1.1)).to_matrix().to_4x4()
    far_off = ball("Far off", Matrix.Translation((3., 0., 0.)))     # a head the strands are nowhere near
    test_open(far_off)
    test_knob()
    test_closed(turned)
    test_closed(turned, hole=True)
    print("Inside checks passed")
