# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/rest.py."""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import shape_tools as shapes

HEAD_CENTRE = Vector((0., 0., 1.5))
HEAD_RADIUS = .09
SHOULDERS = Vector((0., 0., 1.36))
RADII = Vector((.2, .1, .07))        # the shoulders: an ellipsoid, its ends at x = -0.2 and 0.2
CUT = 1.33                           # a bust is cut off here: the shoulders open below
CLEAR = .005
FLAP = .004                          # an ear stands off a skull: a plate this thick beside the head


def bust(name, cut=False, seam=False, flap=None):
    """a head on shoulders, one mesh. cut: the shoulders are open below CUT. seam: the shoulders' top is split
    along y = 0 on the +x side, an unwelded seam (two rows of vertices in one place). flap: a plate FLAP thick
    stands that far off the side of the head at +x"""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=HEAD_RADIUS, matrix=Matrix.Translation(HEAD_CENTRE))
    made = bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1.,
                                     matrix=Matrix.Translation(SHOULDERS) @ Matrix.Diagonal((*RADII, 1.)))
    if cut:
        low = [f for f in bm.faces if all(v in made['verts'] for v in f.verts) and f.calc_center_median().z < CUT]
        bmesh.ops.delete(bm, geom=low, context='FACES')
    if seam:
        line = [e for e in bm.edges if all(abs(v.co.y) < 1e-7 and v.co.x > .01 and v.co.z > SHOULDERS.z + .01
                                           and abs(v.co.z - HEAD_CENTRE.z) > HEAD_RADIUS + 1e-4 for v in e.verts)]
        assert len(line) > 4
        bmesh.ops.split_edges(bm, edges=line)
    if flap is not None:
        bmesh.ops.create_cube(bm, size=1., matrix=Matrix.Translation((HEAD_RADIUS + flap + .5 * FLAP, 0., HEAD_CENTRE.z))
                              @ Matrix.Diagonal((FLAP, .06, .08, 1.)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def gap(body, p):
    """how far p stands off the body's nearest face: negative behind it"""
    ok, q, n, _i = body.closest_point_on_mesh(body.matrix_world.inverted() @ p)
    assert ok
    d = p - body.matrix_world @ q
    return d.length if d.dot(n) >= 0 else -d.length


def length(line):
    return sum((b - a).length for a, b in zip(line, line[1:]))


def down(x, y=0., top=1.62, bottom=1.2, step=.01):
    return [Vector((x, y, top - step * k)) for k in range(int(round((top - bottom) / step)) + 1)]


def checked(body, old, new, least=.9 * CLEAR):
    """a laid line: as many points, as long, its steps much as they were, nowhere nearer the skin than asked"""
    assert len(new) == len(old)
    assert abs(length(new) / length(old) - 1.) < .01
    for (a, b), (c, d) in zip(zip(old, old[1:]), zip(new, new[1:])):
        assert .6 * (b - a).length < (d - c).length < 1.1 * (b - a).length
    assert min(gap(body, p) for p in new) > least - 2e-4


def test_lines(oc, body):
    """One line at a time: down a shoulder, the way its own end leads, clear of the body, and from the scalp."""
    # Straight down through the shoulder: it lands, slides off the end and hangs on from there.
    old = down(.12)
    assert min(gap(body, p) for p in old) < -.02
    new = oc.rest_on([old], body, CLEAR, 0.)[0]
    checked(body, old, new)
    high = [k for k, p in enumerate(old) if p.z > 1.45]
    assert all((new[k] - old[k]).length < 1e-9 for k in high)       # as drawn down to where it lands
    assert new[-1].x > RADII.x and new[-1].z < SHOULDERS.z          # off the shoulder's end, below its widest
    tail = new[-5:]
    assert max(p.x for p in tail) - min(p.x for p in tail) < .004   # hanging: it does not cling round the end
    assert all(b.z < a.z for a, b in zip(tail, tail[1:]))
    # Laid again it stays as it is.
    again = oc.rest_on([new], body, CLEAR, 0.)[0]
    assert max((a - b).length for a, b in zip(new, again)) < 1e-6
    # Its end curled in towards the neck: it lies in that way, up the slope.
    curl = down(.13, bottom=1.45)
    curl += [curl[-1] + Vector((-.006, 0., -.008)) * k for k in range(1, 7)]
    assert gap(body, curl[-1]) < -.01
    new = oc.rest_on([curl], body, CLEAR, 0.)[0]
    checked(body, curl, new)
    assert new[-1].x < .115 and abs(gap(body, new[-1]) - CLEAR) < 1e-3
    # A line that hangs clear of the body comes back as it went in.
    clear = down(.3)
    assert oc.rest_on([clear], body, CLEAR, .6)[0] == clear
    # A root on the scalp, and hair that lies on the head from there, stays; below, it rests on the shoulder.
    arc = [HEAD_CENTRE + Vector((math.cos(a), 0., math.sin(a))) * HEAD_RADIUS
           for a in (math.radians(60 - 6 * k) for k in range(11))]
    scalp = arc + [arc[-1] + Vector((.0005, 0., -.01 * k)) for k in range(1, 26)]
    new = oc.rest_on([scalp], body, CLEAR, 0.)[0]
    assert len(new) == len(scalp) and all((a - b).length < 1e-9 for a, b in zip(new[:len(arc)], arc))
    assert min(gap(body, p) for p in new[len(arc) + 3:]) > .9 * CLEAR - 2e-4
    assert abs(length(new) / length(scalp) - 1.) < .01


def test_pile(oc, body):
    """Lines that land one behind the other: flat with no stack, piled with it, the one that lands ahead on top."""
    old = [down(x, bottom=1.3) for x in (.10, .11, .12, .13, .14)]

    def lying(new):
        """how far off the skin each line lies, a few steps after it lands"""
        out = []
        for a, b in zip(old, new):
            first = next(k for k, (p, q) in enumerate(zip(a, b)) if (p - q).length > 1e-6)
            out.append(gap(body, b[first + 4]))
        return out

    flat = oc.rest_on(old, body, CLEAR, 0.)
    for a, b in zip(old, flat):
        checked(body, a, b)
    assert max(lying(flat)) < CLEAR + 1e-3
    piled = oc.rest_on(old, body, CLEAR, .6)
    for a, b in zip(old, piled):
        checked(body, a, b)
    heights = lying(piled)
    assert heights[0] < CLEAR + 1e-3                                # nothing passes under the line that lands behind all
    assert all(b > a + .002 for a, b in zip(heights, heights[1:]))  # each on the ones that pass under it
    assert heights[-1] < .6 * .04 + CLEAR + 1e-3                    # at most the share of how far apart they came down


def by_open_edge(edges, c):
    """is c, a point of the body, within 2 mm of one of its open edges?"""
    for a, b in edges:
        t = max(0., min(1., (c - a).dot(b - a) / max((b - a).length_squared, 1e-18)))
        if (c - a - (b - a) * t).length < .002:
            return True
    return False


def behind_skin(body, edges, p):
    """Keep Out Of Head's test of one point alone (hair_shapes.keep_out_group, under_it and the open edge): is p
    behind the body's nearest face, within the modifier's reach of it and not near an open edge? Up to group version
    4 that was all of its test, and on a body with no open edge it still is; from 5, on a body with an open edge, a
    point deeper than Margin must also have gone in through the skin (keep_out_moves)."""
    ok, q, n, _i = body.closest_point_on_mesh(body.matrix_world.inverted() @ p)
    c, n = body.matrix_world @ q, body.matrix_world.to_3x3() @ n    # (a body that is moved or turned, not scaled)
    h, d = (p - c).dot(n), (p - c).length
    return h < .0005 and d < .03 and .5 * d + h <= .0005 and not by_open_edge(edges, c)


def keep_out_moves(body, edges, line):
    """Keep Out Of Head's own test (hair_shapes.keep_out_group, group version 5): which points of a strand, given
    root first, would it take for inside and move? One True or False a point.
    A point is taken when it is behind the skin within reach (behind_skin) and, if the body has an open edge and the
    point lies deeper than Margin, when the strand got there through the skin (went_in). Each step from one point to
    the next is looked at for the last face it goes through, with a ray back along it: through the face's front the
    strand comes in, through its back it goes out. The strand is under the skin when it has come in more often than
    it has gone out, or came in through the last face it met; a deep root that is not by an open edge counts as
    having come in. The step to the first deep point after one that is not deep is taken from 0.1 mm over that
    point's nearest face when it lies lower."""
    if not edges:
        return [behind_skin(body, edges, p) for p in line]
    to_body, turned = body.matrix_world.inverted(), body.matrix_world.to_3x3()
    near = []
    for p in line:
        ok, q, n, _i = body.closest_point_on_mesh(to_body @ p)
        c, n = body.matrix_world @ q, turned @ n
        near.append((c, n, (p - c).dot(n)))
    came_in = near[0][2] < -.0005 and not by_open_edge(edges, near[0][0])
    moves, tally, latest = [behind_skin(body, edges, line[0]) and (near[0][2] >= -.0005 or came_in)], int(came_in), int(came_in)
    for k in range(1, len(line)):
        deep = near[k][2] < -.0005
        start = line[k - 1]
        if deep and near[k - 1][2] >= -.0005:
            start = start + near[k - 1][1] * max(0., .0001 - near[k - 1][2])
        back = start - line[k]
        hit, _co, normal, _i = body.ray_cast(to_body @ line[k], to_body.to_3x3() @ back.normalized(), distance=back.length)
        if hit:
            latest = 1 if (turned @ normal).dot(back) > 0. else -1
            tally += latest
        moves.append(behind_skin(body, edges, line[k]) and (not deep or tally > 0 or latest > 0))
    return moves


def test_cut(oc):
    """A bust cut off under the shoulders: hair that gets in under the shell round the cut went through no skin and
    is left (1.2.127), hair that goes in through the skin is laid out of it and not into the hollow, and an
    unwelded seam is no opening."""
    body = bust("Cut", cut=True)
    bm = bmesh.new()
    bm.from_mesh(body.data)
    edges = [(e.verts[0].co.copy(), e.verts[1].co.copy()) for e in bm.edges if e.is_boundary]
    bm.free()
    assert len(edges) > 8
    # Past the shoulder's end, in under the cut and up inside the shell.
    old = down(.215, bottom=1.31)
    old += [old[-1] + Vector((-.01, 0., 0.)) * k for k in range(1, 10)]
    old += [old[-1] + Vector((0., 0., .01)) * k for k in range(1, 9)]
    hollow = lambda p: p.z > CUT + .001 and sum(((p - SHOULDERS)[k] / RADII[k]) ** 2 for k in range(3)) < 1.
    assert any(behind_skin(body, edges, p) for p in old)            # as drawn its end lies just under the skin
    assert any(hollow(p) for p in old)                              # in the hollow of the bust
    assert not any(keep_out_moves(body, edges, old))                # (it got there past the cut: the modifier leaves it, from group version 5)
    assert any(keep_out_moves(body, edges, down(.12)))              # (hair that goes in through the shoulder's skin it moves)
    # It went through no skin: from 1.2.127 Rest On Body leaves it where it is, as the modifier, report() and Check
    # Through Head do. (Up to 1.2.126 its end was taken out of the hollow and off the skin: the plug in the opening
    # counted as skin. Hair under a cut is for a body under it: test_proxy.)
    new = oc.rest_on([old], body, CLEAR, 0.)[0]
    assert len(new) == len(old) and max((a - b).length for a, b in zip(new, old)) < 1e-9
    # Hair that goes in through the shoulder's skin and on down past the cut is laid out of the shoulder, and the plug
    # in the opening still keeps it out of the hollow: it hangs on down beside the bust, as long as it was.
    for x in (.15, .17, .185):
        line = down(x)
        assert any(hollow(p) for p in line) and min(gap(body, p) for p in line if p.z > CUT) < -.01
        new = oc.rest_on([line], body, CLEAR, 0.)[0]
        assert not any(hollow(p) for p in new) and not any(behind_skin(body, edges, p) for p in new)
        assert min(gap(body, p) for p in new if p.z > CUT) > .9 * CLEAR - 2e-4
        assert len(new) == len(line) and abs(length(new) / length(line) - 1.) < .01 and new[-1].x > RADII.x - .01
    # The same shoulders with a seam where the line lands: laid as on the whole ones.
    whole, seamed = bust("Whole"), bust("Seamed", seam=True)
    assert len(seamed.data.vertices) > len(whole.data.vertices)
    line = down(.12)
    a, b = oc.rest_on([line], whole, CLEAR, 0.)[0], oc.rest_on([line], seamed, CLEAR, 0.)[0]
    assert len(a) == len(b) and max((p - q).length for p, q in zip(a, b)) < 1e-6
    for ob in (body, whole, seamed):
        bpy.data.objects.remove(ob)
    bpy.context.view_layer.update()


def ring(x, radius=.015, count=6, bottom=1.25):
    """lines round a lock that hangs straight down at x, in order round it"""
    return [down(x + radius * math.cos(math.tau * i / count), radius * math.sin(math.tau * i / count), bottom=bottom)
            for i in range(count)]


def world(root, coords, v):
    return root.matrix_world @ Vector(coords.to_blender(v))


def test_groups(body):
    """shapes.rest(): the curves of a group laid on the project's head, and a curve of few anchors given more."""
    shapes.project(body, "Rest test", attach_head=False)
    coords = shapes._mods()[1]('blender.coords')
    with shapes.batch():
        tail = shapes.group("Tail")
        ids = [shapes.curve(tail, line) for line in ring(.13)]
        shapes.walls(ids, closed=True)
        other = shapes.group("Beside the shoulder")
        free_ids = [shapes.curve(other, line) for line in ring(.3)]
        shapes.walls(free_ids, closed=True)
    root, project = shapes._current()
    live = shapes._mods()[1]('blender.live')
    before = dict(live.grids(root, project, immediate=True)[0])
    info = shapes.rest(["Tail"])
    assert info["curves"] == info["moved"] == len(ids) and info["added"] == 0 and info["cut"] == 0
    root, project = shapes._current()
    after = live.grids(root, project, immediate=True)[0]
    # Only the resting lock needs new grids. Check all of them against a fresh build.
    assert len(before) == len(after) == len(ids) + len(free_ids)
    for wall in project.surfaces():
        assert (after[wall.id] is before[wall.id]) == (wall.a in free_ids)
    live.invalidate_rows(root)
    fresh = live.grids(root, project, immediate=True)[0]
    for key, grid in after.items():
        assert grid.faces == fresh[key].faces
        assert [v.toArray() for v in grid.pos] == [v.toArray() for v in fresh[key].pos]
    for cid in ids:
        pts = [world(root, coords, a.pos) for a in project.items[cid].anchors]
        assert len(pts) == 38 and min(gap(body, p) for p in pts) > .9 * CLEAR - 2e-4
        assert abs(length(pts) / .37 - 1.) < .01
    meshes = [m for m in shapes.convert([tail]) if m.get("hairmesh_group") == "Tail"]
    assert meshes and all(len(m.data.polygons) for m in meshes)
    assert shapes.rest("Tail")["moved"] == 0                        # laid already: nothing runs into the body
    # Three anchors through the shoulder: anchors are added from the span before the one that meets it.
    sparse = shapes.group("Sparse")
    cid = shapes.curve(sparse, [Vector((.12, 0., 1.6)), Vector((.12, 0., 1.45)), Vector((.12, 0., 1.25))])
    kept = shapes.rest([sparse], step=0.)
    root, project = shapes._current()
    assert kept["added"] == 0 and kept["moved"] == 1 and len(project.items[cid].anchors) == 3
    shapes.delete(sparse)
    sparse = shapes.group("Sparse")
    cid = shapes.curve(sparse, [Vector((.12, 0., 1.6)), Vector((.12, 0., 1.45)), Vector((.12, 0., 1.25))])
    info = shapes.rest([sparse])
    root, project = shapes._current()
    curve = project.items[cid]
    assert info["added"] > 20 and info["moved"] == 1 and len(curve.anchors) == 3 + info["added"]
    assert min(gap(body, world(root, coords, s.p)) for s in curve.samples) > .5 * CLEAR   # between its anchors too
    assert abs(length([world(root, coords, a.pos) for a in curve.anchors]) / .35 - 1.) < .02
    # A group that hangs clear is left as it is, and so are bad settings.
    with shapes.batch():
        free = shapes.group("Free")
        far = shapes.curve(free, down(.3))
    before = [a.pos.clone() for a in shapes._current()[1].items[far].anchors]
    info = shapes.rest([free])
    assert info["moved"] == 0 and info["added"] == 0
    after = shapes._current()[1].items[far].anchors
    assert len(after) == len(before) and all(a.pos.distanceTo(b) < 1e-12 for a, b in zip(after, before))
    for bad in ({"clearance": 0.}, {"stack": 1.5}, {"step": -.01}):
        try:
            shapes.rest([free], **bad)
        except ValueError:
            continue
        raise AssertionError(f"Accepted {bad}")
    try:
        shapes.rest(["Nowhere"])
    except KeyError:
        pass
    else:
        raise AssertionError("Rested a group that does not exist")


def test_operator(body):
    """Rest On Body on the Hair Shapes selection: a group's curves, as the menu runs it."""
    get = shapes._mods()[1]
    select, Selection = get('blender.select'), get('core.selection').Selection
    with shapes.batch():
        gid = shapes.group("Menu")
        ids = [shapes.curve(gid, line) for line in ring(-.13)]      # the other shoulder
    root, project = shapes._current()
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = root
    hm = bpy.context.scene.hairmesh
    select.store(hm, Selection([], []))
    assert bpy.ops.hairmesh.rest_on_body() == {'CANCELLED'}         # nothing of the Hair Shapes selected
    select.store(hm, Selection([gid], []))
    assert bpy.ops.hairmesh.rest_on_body(body="Missing") == {'CANCELLED'}
    assert bpy.ops.hairmesh.rest_on_body(stack=0.) == {'FINISHED'}
    root, project = shapes._current()
    coords = get('blender.coords')
    for cid in ids:
        pts = [world(root, coords, a.pos) for a in project.items[cid].anchors]
        assert min(gap(body, p) for p in pts) > .9 * CLEAR - 2e-4, min(gap(body, p) for p in pts)
        assert pts[-1].z < SHOULDERS.z and abs(length(pts) / .37 - 1.) < .01, (pts[-1], length(pts))
    assert bpy.ops.hairmesh.rest_on_body(stack=0.) == {'CANCELLED'}  # laid already
    select.store(hm, Selection([ids[0]], []))                       # one curve, on a body named in Body
    assert bpy.ops.hairmesh.rest_on_body(body=body.name, clearance=.01) == {'FINISHED'}
    pts = [world(root, coords, a.pos) for a in shapes._current()[1].items[ids[0]].anchors]
    assert min(gap(body, p) for p in pts[20:]) > .009 - 2e-4
    # The sampled curve grazes the shoulder between steps. The new anchors are all
    # clear already. The menu must still save the edit and give it an undo step.
    grazing = shapes.group("Grazing")
    cid = shapes.curve(grazing, [Vector((.204, 0., z)) for z in (1.58, 1.45, 1.27)])
    select.store(hm, Selection([cid], []))
    assert bpy.ops.hairmesh.rest_on_body(step=.04) == {'FINISHED'}
    count = len(shapes._current()[1].items[cid].anchors)
    assert count > 3
    get('blender.session').forget_model(root.name)
    assert len(shapes._current()[1].items[cid].anchors) == count


def over(y, off=.007, top=1.6, start=.10, end=.17, step=.005):
    """a line that comes down beside the neck and lies along the top of the shoulder to its end, `off` off the skin,
    this far to the front (y < 0) or the back of the shoulder's ridge"""
    lying = []
    for k in range(int(round((end - start) / step)) + 1):
        x = start + k * step
        on = Vector((x, y, SHOULDERS.z + RADII.z * math.sqrt(1. - (x / RADII.x) ** 2 - (y / RADII.y) ** 2)))
        n = Vector(((on.x - SHOULDERS.x) / RADII.x ** 2, (on.y - SHOULDERS.y) / RADII.y ** 2, (on.z - SHOULDERS.z) / RADII.z ** 2))
        lying.append(on + n.normalized() * off)
    count = int((top - lying[0].z - .02) / .01)
    return [Vector((start, y, top - .01 * k)) for k in range(count + 1)] + lying


def anchors(cid):
    root, project = shapes._current()
    coords = shapes._mods()[1]('blender.coords')
    return [world(root, coords, a.pos) for a in project.items[cid].anchors]


def test_walls(body):
    """The wall between two curves that each stand clear of the body (1.2.117): brought out of it by lifting its
    two curves, no further than `push`; where a lift would take a curve into skin, one curve is brought over to
    the other's side (1.2.121), and the wall is left and reported where `push` is not enough for that."""
    def lock(name, lines):
        with shapes.batch():
            gid = shapes.group(name)
            ids = [shapes.curve(gid, line) for line in lines]
            shapes.walls(ids, segs=2, bulge=0.)
        return ids

    def through(name, head):
        found = shapes.through_head([name], head=head)[name]
        return [s for s in found["through"] if "wall" in s], [s for s in found["rest"] if "wall" in s], \
            [s for s in found["through"] + found["rest"] if "curve" in s]

    # Two curves along the top of a shoulder, 4 cm to either side of its ridge: both clear, and the wall between
    # them, drawn straight from one to the other, runs under the ridge.
    lines = [over(-.04), over(.04)]
    assert min(gap(body, p) for line in lines for p in line) > CLEAR
    ids = lock("Over", lines)
    up, hangs, curves = through("Over", body)
    assert not up and not curves and len(hangs) == 1 and .004 < hangs[0]["deepest"] < .007, hangs
    deep = hangs[0]["deepest"]
    # With a push too short for it the curves are lifted that far and the wall is reported as left.
    info = shapes.rest(["Over"], body=body, push=.002)
    assert info["walls"] == 1 and info["walls_left"] == 1 and info["walls_mended"] == 0 and info["walls_root"] == 0, info
    assert info["moved"] == 2 and .001 < info["walls_lift"] < .0025 and .001 < info["walls_deepest"] < deep - .001, info
    hangs = through("Over", body)[1]
    assert hangs and abs(max(s["deepest"] for s in hangs) - info["walls_deepest"]) < 1e-6
    # With the default one it comes out: the check finds nothing, the curves are as long as they were and stand off
    # the skin by no more than the wall was deep, and a second call moves nothing.
    info = shapes.rest(["Over"], body=body)
    assert info["walls"] == 1 and info["walls_mended"] == 1 and info["walls_left"] == 0 and info["walls_deepest"] == 0., info
    assert info["moved"] == 2 and .002 < info["walls_lift"] < .012, info
    assert through("Over", body) == ([], [], [])
    for cid, line in zip(ids, lines):
        new = anchors(cid)
        assert len(new) == len(line) and abs(length(new) / length(line) - 1.) < .01
        assert min(gap(body, p) for p in new) > CLEAR and max((a - b).length for a, b in zip(new, line)) < .012
        assert max((a - b).length for a, b in zip(new[:5], line[:5])) < 1e-6      # the hair above it stays
    again = shapes.rest(["Over"], body=body)
    assert again["moved"] == 0 and again["walls_left"] == 0 and again["walls_mended"] == 0 and again["walls_lift"] == 0., again
    # The same inside batch(), as locks are rested one by one: the walls are judged there too.
    ids = lock("Over 2", lines)
    with shapes.batch():
        info = shapes.rest(["Over 2"], body=body)
    assert info["walls_mended"] == 1 and info["walls_left"] == 0 and through("Over 2", body) == ([], [], [])
    # Curves with a clear wall between them come out as they went in.
    near = [over(-.006), over(.006)]
    ids = lock("Near", near)
    info = shapes.rest(["Near"], body=body)
    assert info["moved"] == 0 and info["walls"] == 1 and info["walls_mended"] == info["walls_left"] == 0, info
    assert all((a - b).length < 1e-6 for cid, line in zip(ids, near) for a, b in zip(anchors(cid), line))
    # Two curves either side of an ear (a plate 12 mm off the head): the wall runs through the plate, and lifting
    # it out would take the curve behind the plate into it. With a push too short to bring a curve round the
    # plate nothing moves, and the report says the wall is left (with any push, before 1.2.121).
    ear = bust("Eared", flap=.012)
    plate = HEAD_RADIUS + .012
    sides = [down(plate - .006, top=1.62, bottom=1.45), down(plate + FLAP + .007, top=1.62, bottom=1.45)]
    ids = lock("Ear", sides)
    hangs = through("Ear", ear)[1]
    assert len(hangs) == 1 and .001 < hangs[0]["deepest"] < .0022, hangs
    info = shapes.rest(["Ear"], body=ear, push=.01)
    assert info["moved"] == 0 and info["walls_left"] == 1 and info["walls_mended"] == 0 and info["walls_lift"] == 0., info
    assert info["walls_over"] == [] and abs(info["walls_deepest"] - hangs[0]["deepest"]) < 1e-6
    assert all((a - b).length < 1e-6 for cid, line in zip(ids, sides) for a, b in zip(anchors(cid), line))
    # With the default push the curve behind the plate is brought over to the side the other is on (1.2.121): it
    # has 15.75 mm to go, the other would have 16.75. It passes the plate outside it, clear of the skin, as long
    # as it was; the other curve stays, the wall is out, and a second call moves nothing.
    info = shapes.rest(["Ear"], body=ear)
    assert info["walls_over"] == [ids[0]] and info["moved"] == 1 and info["walls_mended"] == 1, info
    assert info["walls_left"] == 0 and info["walls_deepest"] == 0. and .015 < info["walls_lift"] < .017, info
    assert through("Ear", ear) == ([], [], [])
    new = anchors(ids[0])
    assert len(new) == len(sides[0]) and abs(length(new) / length(sides[0]) - 1.) < .01
    assert (new[0] - sides[0][0]).length < 1e-6 and min(gap(ear, p) for p in new) > .9 * CLEAR - 1e-4
    beside = [p for p in new if 1.46 < p.z < 1.54]
    assert beside and all(p.x > plate + FLAP + .9 * CLEAR - 1e-4 for p in beside)
    assert all((a - b).length < 1e-6 for a, b in zip(anchors(ids[1]), sides[1]))
    again = shapes.rest(["Ear"], body=ear)
    assert again["moved"] == 0 and again["walls_over"] == [] and again["walls_left"] == 0, again
    # A wall that goes into the plate on its way up from its root is Root Rise's: counted, not moved.
    short = [down(plate - .006, top=1.55, bottom=1.45), down(plate + FLAP + .007, top=1.55, bottom=1.45)]
    lock("Ear root", short)
    up, hangs, _curves = through("Ear root", ear)
    assert up and not hangs
    info = shapes.rest(["Ear root"], body=ear)
    assert info["moved"] == 0 and info["walls_root"] == 1 and info["walls_left"] == 0 and info["walls_mended"] == 0, info
    # The menu says what it did about the walls.
    get = shapes._mods()[1]
    select, Selection = get('blender.select'), get('core.selection').Selection
    root, project = shapes._current()
    gid = shapes.group("Over 3")
    with shapes.batch():
        ids = [shapes.curve(gid, line) for line in lines]
        shapes.walls(ids, segs=2, bulge=0.)
    bpy.context.view_layer.objects.active = root
    select.store(bpy.context.scene.hairmesh, Selection([gid], []))
    assert bpy.ops.hairmesh.rest_on_body(body=body.name) == {'FINISHED'}
    assert through("Over 3", body) == ([], [], [])


def test_thin():
    """A lock that hangs past something thin with curves on both sides of it (1.2.121): the curve behind it is
    brought over to the side its neighbour is on, and a lock that is all on one side is left exactly."""
    ear = bust("Flap", flap=.016)                                   # a plate 4 mm thick, 16 mm off the head, 6 by 8 cm
    back, front = HEAD_RADIUS + .016, HEAD_RADIUS + .016 + FLAP

    def lock(name, spots, closed):
        lines = [down(x, y, top=1.62, bottom=1.45) for x, y in spots]
        with shapes.batch():
            gid = shapes.group(name)
            ids = [shapes.curve(gid, line) for line in lines]
            shapes.walls(ids, closed=closed, segs=2, bulge=0.)
        return ids, lines

    def walls_through(name):
        found = shapes.through_head([name], head=ear)[name]
        return [s for s in found["through"] + found["rest"] if "wall" in s], \
            [s for s in found["through"] + found["rest"] if "curve" in s]

    # A ring of five curves round the plate's edge at y = 3 cm: two beyond the edge, two behind the plate (10 and
    # 6 mm behind it) and one outside it, 7 mm off. All stand clear, and the one wall from behind the plate to
    # outside it runs through the plate.
    spots = [(.118, .040), (.100, .042), (.096, .028), (.100, .016), (.117, .0)]
    ids, lines = lock("Past the flap", spots, True)
    assert min(gap(ear, p) for line in lines for p in line) > CLEAR
    walls, curves = walls_through("Past the flap")
    assert not curves and len(walls) == 1 and set(walls[0]["between"]) == {ids[3], ids[4]}, walls
    info = shapes.rest(["Past the flap"], body=ear)
    assert info["walls_over"] == [ids[3]] and info["moved"] == 1 and info["walls"] == 5, info
    assert info["walls_mended"] == 1 and info["walls_left"] == 0 and .016 < info["walls_lift"] < .02, info
    assert walls_through("Past the flap") == ([], [])
    for k, (cid, line) in enumerate(zip(ids, lines)):
        new = anchors(cid)
        if k != 3:                                                  # the curves that were not behind the wall stay
            assert all((a - b).length < 1e-6 for a, b in zip(new, line))
            continue
        assert len(new) == len(line) and abs(length(new) / length(line) - 1.) < .01
        assert (new[0] - line[0]).length < 1e-6                     # its root stays
        assert min(gap(ear, p) for p in new) > .9 * CLEAR - 1e-4    # never in the skin, nor nearer it than hair may lie
        beside = [p for p in new if 1.46 < p.z < 1.54]
        assert beside and all(p.x > front + .9 * CLEAR - 1e-4 for p in beside)     # outside the plate all the way past it
        assert max((a - b).length for a, b in zip(new, line)) < .02
    again = shapes.rest(["Past the flap"], body=ear)
    assert again["moved"] == 0 and again["walls_over"] == [] and again["walls_left"] == again["walls_mended"] == 0, again
    # A lock that passes the plate all behind it has no such wall and comes out as it went in.
    ids, lines = lock("Behind the flap", [(.096, .028), (.100, .016), (.098, .0)], False)
    assert walls_through("Behind the flap") == ([], [])
    info = shapes.rest(["Behind the flap"], body=ear)
    assert info["moved"] == 0 and info["walls_over"] == [] and info["walls_left"] == info["walls_mended"] == 0, info
    assert all((a - b).length < 1e-6 for cid, line in zip(ids, lines) for a, b in zip(anchors(cid), line))
    bpy.data.objects.remove(ear)


def test_dip(body):
    """A dip between two anchors (1.2.118): a curve that sags into the body between two anchors that stand clear
    gets anchors there, whatever the step, and is pushed out; one that does not sag is left as it is."""
    def beside(near, far=.012):
        """a line down the side of the head, its anchors 1 cm apart in height and this far off the skin: the
        two in the middle `near`, those next to them `far`. The curve through them sags towards the skin between
        the two near ones"""
        out = []
        for z, off in ((1.525, .02), (1.515, far), (1.505, near), (1.495, near), (1.485, far), (1.475, .02)):
            reach = math.sqrt(HEAD_RADIUS ** 2 - (z - HEAD_CENTRE.z) ** 2)
            out.append(Vector((reach + off, 0., z)))
        return out

    def sampled(cid):
        root, project = shapes._current()
        coords = shapes._mods()[1]('blender.coords')
        return [world(root, coords, x.p) for x in project.items[cid].samples]

    clear, touch = .002, .9 * .002
    with shapes.batch():
        gid = shapes.group("Dip")
        dip = shapes.curve(gid, beside(.002))
        still = shapes.group("Dip, no step")
        same = shapes.curve(still, beside(.002))
        flat = shapes.group("No dip")
        level = shapes.curve(flat, beside(.004, far=.004))
    line = anchors(dip)
    assert max((b - a).length for a, b in zip(line, line[1:])) < .015        # no span gets an anchor for its length
    assert min(gap(body, p) for p in line) > .002 and min(gap(body, p) for p in sampled(dip)) < touch - .0003
    assert min(gap(body, p) for p in sampled(level)) > touch + .0003
    info = shapes.rest(["Dip"], body=body, clearance=clear)
    assert info["moved"] == 1 and info["added"] == 9 and info["cut"] == 0, info   # the span it sags in, and the two next to it
    new = sampled(dip)
    assert min(gap(body, p) for p in new) > touch - 1e-4, min(gap(body, p) for p in new)
    assert abs(length(anchors(dip)) / length(line) - 1.) < .02
    assert (anchors(dip)[0] - line[0]).length < 1e-6
    again = shapes.rest(["Dip"], body=body, clearance=clear)
    assert again["moved"] == 0 and again["added"] == 0, again
    # Step 0 adds no anchor, as before, and the curve stays.
    info = shapes.rest(["Dip, no step"], body=body, clearance=clear, step=0.)
    assert info["moved"] == 0 and info["added"] == 0, info
    # A curve that does not sag between its anchors comes out as it went in.
    before = anchors(level)
    info = shapes.rest(["No dip"], body=body, clearance=clear)
    assert info["moved"] == 0 and info["added"] == 0, info
    assert len(anchors(level)) == len(before) and all((a - b).length < 1e-9 for a, b in zip(anchors(level), before))


def open_edges(ob):
    """a mesh object's open edges, as pairs of world points"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    out = [tuple(ob.matrix_world @ v.co for v in e.verts) for e in bm.edges if e.is_boundary]
    bm.free()
    return out


def test_proxy(oc, whole):
    """Make Collision Proxy: a cut bust continued to the floor as a mesh of its own, and hair rested on it hangs
    beside the body where on the bust alone it turns in under the shoulder."""
    body = bust("Cut", cut=True, seam=True)
    before = [v.co.copy() for v in body.data.vertices]
    faces, seamed = len(body.data.polygons), len(open_edges(body))
    exact = shapes.collision_proxy(body, angle=0.)
    assert exact.name == "Cut Collision Proxy" and exact.type == 'MESH' and exact.data is not body.data
    assert exact.display_type == 'WIRE' and exact.hide_render
    assert len(body.data.polygons) == faces and all(a == v.co for a, v in zip(before, body.data.vertices))   # the bust as it was
    ring = open_edges(exact)                                        # its seam welded: open only where it stands on the floor
    assert len(ring) == 64 < seamed and all(abs(p.z) < 1e-6 for e in ring for p in e)
    assert len(exact.data.polygons) == faces + 64                   # every face of the bust, and the column's
    rx, ry = max(abs(p.x) for e in ring for p in e), max(abs(p.y) for e in ring for p in e)
    assert .15 < rx < RADII.x and .07 < ry < RADII.y                # the outline of the cut, straight down
    for f in exact.data.polygons:                                   # the column faces out
        if f.center.z < 1.3:
            assert f.normal.dot(Vector((f.center.x / rx ** 2, f.center.y / ry ** 2, 0.))) > 0.
    # As it comes (faces within 5 degrees made one): fewer faces, the same silhouette.
    proxy = shapes.collision_proxy(body)
    bpy.context.view_layer.update()
    assert len(proxy.data.polygons) < .6 * len(exact.data.polygons) and len(open_edges(proxy)) <= 64
    assert max(abs(gap(proxy, body.matrix_world @ v.co)) for v in body.data.vertices) < .002
    raised = shapes.collision_proxy(body, floor=.5)
    assert abs(min((raised.matrix_world @ v.co).z for v in raised.data.vertices) - .5) < 1e-6
    # A closed body is only copied, and a head that stands elsewhere keeps its proxy under it.
    copy = shapes.collision_proxy(whole)
    assert not open_edges(copy) and min(v.co.z for v in copy.data.vertices) > SHOULDERS.z - RADII.z - 1e-6
    moved = bust("Moved", cut=True)
    moved.location, moved.rotation_euler.z = (.3, -.2, .25), .7
    bpy.context.view_layer.update()
    under = shapes.collision_proxy(moved)
    low = [under.matrix_world @ v.co for v in under.data.vertices]
    assert abs(min(p.z for p in low)) < 1e-6 and all(abs(p.z) < 1e-6 or p.z > 1.5 for p in low)
    assert (under.matrix_world.translation - moved.matrix_world.translation).length < 1e-9
    for bad in (lambda: shapes.collision_proxy(body, angle=45.), lambda: shapes.collision_proxy(3)):
        try:
            bad()
        except ValueError:
            continue
        raise AssertionError("Accepted a bad angle or head")
    # Past the shoulder's end and in under the cut: on the bust alone the line ends up under it, on the proxy beside it.
    old = down(.215, bottom=1.31)
    old += [old[-1] + Vector((-.01, 0., 0.)) * k for k in range(1, 10)]
    old += [old[-1] + Vector((0., 0., .01)) * k for k in range(1, 9)]
    inside = lambda p: p.z < CUT - .005 and (p.x / rx) ** 2 + (p.y / ry) ** 2 < .97   # where the body would be
    bare = oc.rest_on([old], body, CLEAR, 0., 0.)[0]                # (laid, nothing pushed: test_push() has the push)
    new = oc.rest_on([old], proxy, CLEAR, 0., 0.)[0]
    assert any(inside(p) for p in bare) and not any(inside(p) for p in new)
    assert len(new) == len(old) and abs(length(new) / length(old) - 1.) < .02
    assert min(gap(proxy, p) for p in new) > .9 * CLEAR - 2e-4
    assert all((a - b).length < 1e-9 for a, b in zip(new[:30], old[:30]))   # down to there it hangs as drawn
    # Hair that stays on the shoulders lies on the exact copy as on the bust itself.
    line = down(.12, bottom=1.4)
    a, b = oc.rest_on([line], body, CLEAR, 0.)[0], oc.rest_on([line], exact, CLEAR, 0.)[0]
    assert len(a) == len(b) and max((p - q).length for p, q in zip(a, b)) < 1e-5
    # From code and from the menu: a group rested on the proxy named as the body.
    get = shapes._mods()[1]
    coords, select, Selection = get('blender.coords'), get('blender.select'), get('core.selection').Selection
    gid = shapes.group("Under")
    cid = shapes.curve(gid, old)
    assert shapes.rest(["Under"], body=proxy, push=0.)["moved"] == 1
    root, project = shapes._current()
    assert not any(inside(world(root, coords, a.pos)) for a in project.items[cid].anchors)
    count = len(bpy.data.objects)
    assert bpy.ops.hairmesh.collision_proxy(head="Missing") == {'CANCELLED'}
    assert bpy.ops.hairmesh.collision_proxy(head=body.name, floor=.1) == {'FINISHED'} and len(bpy.data.objects) == count + 1
    assert bpy.ops.hairmesh.collision_proxy() == {'FINISHED'}       # the project's head
    assert bpy.data.objects.get(f"{whole.name} Collision Proxy.001") is not None
    again = shapes.group("Under again")
    shapes.curve(again, old)
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = shapes._current()[0]
    select.store(bpy.context.scene.hairmesh, Selection([again], []))
    assert bpy.ops.hairmesh.rest_on_body(body=proxy.name, stack=0., push=0.) == {'FINISHED'}
    root, project = shapes._current()
    pts = [world(root, coords, a.pos) for c in get('core.groups').curvesIn(project, project.items[again]) for a in c.anchors]
    assert pts and not any(inside(p) for p in pts)


def test_open_edge():
    """Rest On Body on a mesh with an open edge (1.2.127): it asks whether hair is in the body by the rule of Check
    Through Head and report(), the hair got under the skin through the skin, or is under it from its root on. Hair
    that hangs past the edge and behind the faces there is not moved, and no wall is lifted for it. On
    tests/inside.py's bell (a wall that flares out at 45 degrees to an open edge), with the locks of
    tests/through.py's test_open_edge()."""
    from inside import SIDE, bell, hanging, lock_lines, measured, wall
    from through import bell_lock
    body = bell("Bell")

    def found(name, on=body):
        got = shapes.through_head([name], head=on)[name]
        return got["through"] + got["rest"]

    def lines(ids):
        return [anchors(cid) for cid in ids]

    def rest(name, on=body):
        info = shapes.rest([name], body=on)
        return {k: v for k, v in info.items() if k != "changed"}

    nothing = dict(moved=0, added=0, cut=0, walls_mended=0, walls_left=0, walls_lift=0., walls_root=0, walls_over=[])
    for up in (0., .003, .008):
        # A lock whose middle wall passes behind the faces at the edge, 15 mm, its nearest point of the mesh on the
        # edge, 3 or 8 mm in from it (up to 1.2.125 its two curves were lifted 12 to 13 mm for that wall at 3 and 8).
        mid = hanging(up)
        name = f"Bell beside {up}"
        ids = bell_lock(name, lock_lines(mid))
        before = lines(ids)
        info = rest(name)
        assert {k: info[k] for k in nothing} == nothing and info["curves"] == 3 and info["walls"] == 3, (up, info)
        assert lines(ids) == before
        # A curve along that middle line: its end lies 15 mm behind the faces, got there past the edge. Up to
        # 1.2.126 the plug of _body() in the opening counted as skin, and it was pushed out from under the edge.
        under = shapes.group(f"Bell under {up}")
        cid = shapes.curve(under, mid)
        before = anchors(cid)
        assert measured(body, before[-1])[0] < -.014 and not found(f"Bell under {up}")
        assert rest(f"Bell under {up}")["moved"] == 0 and anchors(cid) == before
    # The same lock moved in through the wall above the edge, 1 cm up and 1 cm in: its middle wall is under the skin.
    # Its two curves are lifted together and the wall comes out, as before.
    mid = hanging(.008)
    ids = bell_lock("Bell in", [[p - SIDE * .01 + Vector((0., 0., .01)) for p in line] for line in lock_lines(mid)])
    assert len(found("Bell in")) == 1
    info = rest("Bell in")
    assert info["moved"] == 2 and info["walls_mended"] == 1 and info["walls_left"] == 0, info
    assert .015 < info["walls_lift"] < .0175 and not found("Bell in"), info
    # A curve whose end curls 5 mm into the wall above the edge, through its skin: pushed out, as before.
    dip = [wall(.04, .03) + Vector((0., 0., .01 * (6 - k))) for k in range(6)]
    dip += [wall(.04, .03).lerp(wall(.04, -.005), k / 6) for k in range(1, 7)]
    gid = shapes.group("Bell dip")
    cid = shapes.curve(gid, dip)
    assert [s["curve"] for s in found("Bell dip")] == [cid]
    assert rest("Bell dip")["moved"] == 1 and not found("Bell dip")
    assert min(measured(body, p)[0] for p in anchors(cid)) > .9 * CLEAR - 2e-4
    # A curve in through the wall above the edge and on down past the cut: it has not come out (Check Through Head
    # lists it from where it goes in to under the cut). Rest On Body takes it out of the skin, and it hangs on below.
    down = [wall(.06, .031) + Vector((0., 0., .01 * (5 - k))) for k in range(5)]
    down += [wall(.06, .031).lerp(wall(.06, -.019), k / 10) for k in range(1, 11)]
    down += [down[-1] - Vector((0., 0., .005 * k)) for k in range(1, 30)]
    gid = shapes.group("Bell down")
    cid = shapes.curve(gid, down)
    assert len(found("Bell down")) == 1
    assert rest("Bell down")["moved"] == 1 and not found("Bell down")
    new = anchors(cid)
    assert len(new) == len(down) and abs(length(new) / length(down) - 1.) < .01
    # The order for a cut bust: on its stand-in first, then on the bust. The stand-in (the bell continued down to
    # the floor) has the lock's middle wall in it: that rest brings it out. The rest on the bell then moves nothing,
    # and the stand-in stays clear.
    proxy = shapes.collision_proxy(body)
    bpy.context.view_layer.update()
    ids = bell_lock("Bell two", lock_lines(mid))
    assert len(found("Bell two", proxy)) == 1 and not found("Bell two")
    info = rest("Bell two", proxy)
    assert info["walls_mended"] == 1 and info["walls_left"] == 0 and not found("Bell two", proxy), info
    before = lines(ids)
    info = rest("Bell two")
    assert {k: info[k] for k in nothing} == nothing, info
    assert lines(ids) == before and not found("Bell two", proxy) and not found("Bell two")


def turn(old, new):
    """the most any step of `new` has turned from the same step of `old`, degrees"""
    return max(math.degrees((b - a).angle(d - c)) for (a, b), (c, d) in zip(zip(old, old[1:]), zip(new, new[1:])))


def test_push(oc, whole):
    """Hair that only dips into the body is pushed out of it and keeps its shape; hair that meets the skin end-on,
    or goes through the body, is laid as before."""
    body = bust("Cut", cut=True)
    proxy = shapes.collision_proxy(body)
    bpy.context.view_layer.update()
    wall = max(p.x for p in (proxy.matrix_world @ v.co for v in proxy.data.vertices) if abs(p.z) < 1e-6)
    # A curled end: down beside the body under the shoulder's end, round a quarter turn and in through its side.
    curl = down(wall + .035, bottom=1.3)
    curl += [Vector((wall + .005 + .03 * math.cos(a), 0., 1.3 - .03 * math.sin(a)))
             for a in (math.radians(18 * k) for k in range(1, 6))]
    curl += [curl[-1] + Vector((-.01, 0., 0.)) * k for k in range(1, 4)]
    deep = -min(gap(proxy, p) for p in curl)
    assert .02 < deep < .03 and abs(gap(proxy, curl[-1]) + deep) < 1e-9     # its tip ends 2 to 3 cm inside
    assert min(gap(proxy, p) for p in curl[:-3]) > CLEAR - 1e-4     # and only its last three points are in
    new = oc.rest_on([curl], proxy, CLEAR, 0.)[0]
    checked(proxy, curl, new)
    assert turn(curl, new) < 20.                                    # the curl as it was drawn,
    assert all(deep + .9 * CLEAR < b.x - a.x < deep + .01 for a, b in zip(curl[-4:], new[-4:]))    # moved out whole by
    assert all((a - b).length < 1e-9 for a, b in zip(new[:5], curl[:5]))    # as far as it was in; far above, as it hung
    moved = [(a - b).length for a, b in zip(curl, new)]
    assert all(b - a < .0035 for a, b in zip(moved, moved[1:]))     # the hair above bends along: no step in it
    again = oc.rest_on([new], proxy, CLEAR, 0.)[0]
    assert max((a - b).length for a, b in zip(new, again)) < 1e-6   # at rest: pushed again it stays
    # Laid instead (push 0) the same end is straightened along the skin.
    laid = oc.rest_on([curl], proxy, CLEAR, 0., 0.)[0]
    checked(proxy, curl, laid)
    assert turn(curl, laid) > 45.
    # `push` is how far hair may have to go: 6 cm does no more for this curl than the 4 it comes with, 1 cm does for
    # none of it (it is laid), and with 2 cm it is pushed that far (the point that needed no more is out) and its
    # tip laid from there.
    assert oc.REST_PUSH == .04 and deep + 1.15 * CLEAR < oc.REST_PUSH
    assert max((a - b).length for a, b in zip(oc.rest_on([curl], proxy, CLEAR, 0., .06)[0], new)) < 1e-9
    assert max((a - b).length for a, b in zip(oc.rest_on([curl], proxy, CLEAR, 0., .01)[0], laid)) < 1e-9
    part = oc.rest_on([curl], proxy, CLEAR, 0., .02)[0]
    checked(proxy, curl, part)
    assert .008 < part[-5].x - curl[-5].x < .013 and laid[-5].x - curl[-5].x < .002
    # Hair that meets the skin end-on gains nothing by a push: straight down through a shoulder it is laid exactly
    # as with no push, and so is a lock that ends deep in the shoulder.
    for line in (down(.12), down(.14, bottom=1.3), down(.10, bottom=1.3)):
        a, b = oc.rest_on([line], whole, CLEAR, 0.)[0], oc.rest_on([line], whole, CLEAR, 0., 0.)[0]
        assert len(a) == len(b) and max((p - q).length for p, q in zip(a, b)) < 1e-9
    # Hair that passes 2 mm from the side of the head is moved off it and bends gently; the rest hangs as it did.
    brush = down(HEAD_RADIUS + .002, bottom=1.44)
    assert 0. < min(gap(whole, p) for p in brush) < .003
    new = oc.rest_on([brush], whole, CLEAR, 0.)[0]
    checked(whole, brush, new)
    assert turn(brush, new) < 15. and max((a - b).length for a, b in zip(brush, new)) < .006
    assert (new[0] - brush[0]).length < 1e-9 and (new[3] - brush[3]).length < 1e-9
    # From code and from the menu, with Push Out as it comes and at 0.
    get = shapes._mods()[1]
    coords, select, Selection = get('blender.coords'), get('blender.select'), get('core.selection').Selection
    for name, push in (("Curl pushed", None), ("Curl laid", 0.)):
        gid = shapes.group(name)
        cid = shapes.curve(gid, curl)
        info = shapes.rest([gid], body=proxy) if push is None else shapes.rest([gid], body=proxy, push=push)
        root, project = shapes._current()
        pts = [world(root, coords, a.pos) for a in project.items[cid].anchors]
        assert info["moved"] == 1 and len(pts) == len(curl) and min(gap(proxy, p) for p in pts) > .9 * CLEAR - 2e-4
        assert (turn(curl, pts) < 20.) == (push is None)
    gid = shapes.group("Curl menu")
    cid = shapes.curve(gid, curl)
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = shapes._current()[0]
    select.store(bpy.context.scene.hairmesh, Selection([gid], []))
    assert bpy.ops.hairmesh.rest_on_body(body=proxy.name) == {'FINISHED'}
    root, project = shapes._current()
    pts = [world(root, coords, a.pos) for a in project.items[cid].anchors]
    assert turn(curl, pts) < 20. and min(gap(proxy, p) for p in pts) > .9 * CLEAR - 2e-4
    try:
        shapes.rest([gid], push=-.01)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted a negative push")


def test_gap(oc):
    """Hair in the gap between two skins (behind an ear) goes through neither of them, pushed or laid."""
    # A plate 9.4 mm off the side of the head, and hair straight down through the gap, 4.2 mm from the head: nearer
    # than it may be, with no room to stand clear of both. It is not pushed (off the head it went on through the
    # plate, 19 mm past the plate's near face) and is laid in the middle of the gap.
    eared, near = bust("Eared", flap=.0094), HEAD_RADIUS + .0094
    line = down(HEAD_RADIUS + .0042, top=1.6, bottom=1.44, step=.004)
    assert .004 < min(gap(eared, p) for p in line) < .9 * CLEAR
    new, laid = oc.rest_on([line], eared, CLEAR, 0.)[0], oc.rest_on([line], eared, CLEAR, 0., 0.)[0]
    assert len(new) == len(line) and max((a - b).length for a, b in zip(new, laid)) < 1e-9
    assert max((a - b).length for a, b in zip(line, new)) < .001
    assert min(gap(eared, p) for p in new) > .0044 and max(p.x for p in new) < near - .0044
    # Behind a plate 4 mm off the head no hair stands 5 mm off the skin. Hair that dips into the head there comes
    # out into the middle of that gap, whole, whether it is pushed or laid (pushed it came out 51 mm past the
    # plate's near face; laid, 9 mm past it, and it ended there).
    close, near = bust("Close", flap=.004), HEAD_RADIUS + .004
    for depth in (.002, .008):
        dip = down(HEAD_RADIUS - depth, top=1.6, bottom=1.44, step=.004)
        assert abs(min(gap(close, p) for p in dip) + depth) < 2e-4
        for push in (oc.REST_PUSH, 0.):
            new = oc.rest_on([dip], close, CLEAR, 0., push)[0]
            assert len(new) == len(dip) and abs(length(new) / length(dip) - 1.) < .01
            assert min(gap(close, p) for p in new) > .0018 and max(p.x for p in new) < near - .0018
    # Where the plate stands 2 cm off, the same hair is pushed out of the head and stands clear of both.
    far = bust("Far", flap=.02)
    dip = down(HEAD_RADIUS - .002, top=1.6, bottom=1.44, step=.004)
    checked(far, dip, oc.rest_on([dip], far, CLEAR, 0.)[0])


if __name__ == "__main__":
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    curves = shapes._mods()[1]('blender.ops_curves')
    whole_bust = bust("Bust")
    test_lines(curves, whole_bust)
    test_pile(curves, whole_bust)
    test_cut(curves)
    test_groups(whole_bust)
    test_operator(whole_bust)
    test_walls(whole_bust)
    test_thin()
    test_dip(whole_bust)
    test_proxy(curves, whole_bust)
    test_push(curves, whole_bust)
    test_gap(curves)
    test_open_edge()
    print("Rest checks passed")
