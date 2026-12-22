# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/tie.py."""
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import shape_tools as shapes

HEAD_CENTRE = Vector((0., 0., 1.5))
TIE_CENTRE = Vector((.11, 0., 1.52))
OPENING = .009                       # a torus of major radius 12 mm and a 3 mm cord


def scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.09, location=HEAD_CENTRE, segments=48, ring_count=24)
    head = bpy.context.active_object
    bpy.ops.mesh.primitive_torus_add(major_radius=.012, minor_radius=.003, location=TIE_CENTRE)
    tie = bpy.context.active_object
    tie.rotation_euler = (0., -math.pi / 2, 0.)   # its hole along -X: the head's side, so the frame has to turn it
    bpy.context.view_layer.update()
    return head, tie


def ring(tie_centre, way, radius=.02, count=8, start=.02, end=.2):
    """lines round a straight lock that leaves the tie along `way`, in order round it"""
    way = Vector(way).normalized()
    side = way.cross(Vector((0., 1., 0.))).normalized()
    up = side.cross(way)
    lines = []
    for i in range(count):
        a = math.tau * i / count
        off = (side * math.cos(a) + up * math.sin(a)) * radius
        lines.append([tie_centre + way * (start + .01 * k) + off for k in range(int(round((end - start) / .01)) + 1)])
    return lines


def way_report(report):
    """what through_tie() reports of the ways (its report also says where the cross-section was taken, 1.2.159)"""
    return {k: report[k] for k in ("kinks", "straight", "hooks")}


def on_head(head, p):
    ok, q, _n, _i = head.closest_point_on_mesh(head.matrix_world.inverted() @ p)
    return ok and (head.matrix_world @ q - p).length < 1e-6


def test_frame(head, tie):
    oc = shapes._mods()[1]('blender.ops_curves')
    c, a, r, foot = oc.tie_frame(tie, head)
    assert (c - TIE_CENTRE).length < 1e-6 and (a - Vector((1., 0., 0.))).length < 1e-5
    assert abs(r - OPENING) < 2e-4 and on_head(head, foot) and foot.x > .08
    spot = bpy.data.objects.new("Spot", None)
    bpy.context.scene.collection.objects.link(spot)
    spot.location, spot.empty_display_size = TIE_CENTRE, .01
    bpy.context.view_layer.update()
    assert abs(oc.tie_frame(spot, head)[2] - .01) < 1e-6
    bpy.data.objects.remove(spot)


def test_lines(tie):
    down = [TIE_CENTRE + Vector((.01, 0., -.01 * k)) for k in range(1, 12)]
    up = [TIE_CENTRE + Vector((.01 * k, 0., .01 * k)) for k in range(1, 9)]
    got = shapes.tie_lines([down[::-1], up, down[::-1] + up], tie)
    assert len(got) == 4
    assert got[0] == down and got[1] == up
    # The pass is cut where it comes nearest the tie: both halves start there.
    assert got[2][0] == got[3][0] == down[0] and got[2][-1] == down[-1] and got[3][-1] == up[-1]
    # A trace round the lock's tip and back up its other side: two lines to the tip.
    back = [p + Vector((0., .004, 0.)) for p in down[-2::-1]]
    there, again = shapes.tie_lines([down + back], tie)
    assert there == down and again[0] == back[-1] and again[-1] == down[-1] and len(again) == len(back) + 1
    # A lock that only curls at its end stays whole.
    curl = down + [down[-1] + Vector((.005 * k, 0., .004 * k)) for k in range(1, 4)]
    assert shapes.tie_lines([curl], tie) == [curl]


def test_through(head, tie):
    lines = ring(TIE_CENTRE, (.6, 0., -.8))
    lines[3] = [TIE_CENTRE.lerp(lines[3][0], .2)] + lines[3]      # one drawn from inside the opening
    out = shapes.through_tie(lines, tie, head)
    assert len(out) == len(lines)
    axis = Vector((1., 0., 0.))
    angles, roots = [], []
    for old, new in zip(lines, out):
        old = old[1:] if old is lines[3] else old
        assert new[-len(old):] == old and on_head(head, new[0])
        inside = [p for p in new[:-len(old)] if abs((p - TIE_CENTRE).dot(axis)) < 1e-6]
        assert len(inside) == 1
        off = inside[0] - TIE_CENTRE
        assert abs(off.length - .7 * OPENING) < 3e-4               # a round lock fills the opening's share evenly
        angles.append(math.atan2(off.z, off.y))
        roots.append(new[0])
        steps = [(q - p).length for p, q in zip(new, new[1:])]
        assert max(steps) < .0101 and min(steps) > 1e-4           # no long straight span, no doubled point
    turns = [(b - a) % math.tau for a, b in zip(angles, angles[1:] + angles[:1])]
    assert all(t < math.pi for t in turns) or all(t > math.pi for t in turns)   # still in order round the lock
    assert min((p - q).length for i, p in enumerate(roots) for q in roots[:i]) > .002
    # A lock thinner than the opening keeps its size, and one line goes through the middle.
    thin = shapes.through_tie(ring(TIE_CENTRE, (1., 0., 0.), radius=.002), tie, head)
    assert all(any(abs((p - TIE_CENTRE).length - .002) < 1e-5 for p in l) for l in thin)
    single = shapes.through_tie([lines[0]], tie, head)[0]
    assert any((p - TIE_CENTRE).length < 1e-6 for p in single)
    for bad in (0., 1.5):
        try:
            shapes.through_tie(lines, tie, head, fill=bad)
        except ValueError:
            continue
        raise AssertionError("Accepted a fill outside the opening")


def test_sparse_exit(head, tie):
    # A hand-drawn fall can have samples farther apart than the whole elastic.
    # Its first point is beside the cord. A direct segment from the opening cuts the cord.
    line = [TIE_CENTRE + Vector((.0015, 0., -z)) for z in (.016, .050, .086, .125)]
    path = shapes.through_tie([line], tie, head)[0]
    assert path[-len(line):] == line and on_head(head, path[0])
    k = next(i for i, p in enumerate(path) if (p - TIE_CENTRE).length < 1e-6)
    assert (path[k + 1] - path[k]).normalized().x > .97
    way = path[k:len(path) - len(line) + 1]
    for p, q in zip(way, way[1:]):
        for i in range(11):
            v = p.lerp(q, i / 10.) - TIE_CENTRE
            assert math.hypot(v.x, math.hypot(v.y, v.z) - .012) > .003


def test_join(head, tie):
    """Hair reaches a vertical lock from the side. Ease into its direction without moving the trace."""
    start = TIE_CENTRE + Vector((.022, .045, -.021))
    line = [start + Vector((0., 0., -.012 * i)) for i in range(8)]
    new = shapes.through_tie([line], tie, head)[0]
    assert new[-len(line):] == line and on_head(head, new[0])
    k = next(i for i, p in enumerate(new) if (p - TIE_CENTRE).length < 1e-6)
    way = new[k:len(new) - len(line) + 1]
    assert (way[1] - way[0]).normalized().x > .97
    assert max((q - p).length for p, q in zip(way, way[1:])) < .0031
    turns = [math.degrees((b - a).angle(c - b)) for a, b, c in zip(way, way[1:], way[2:] + line[1:2])]
    assert turns[-1] < 15 and max(turns[-8:]) < 23, turns
    assert sum((b - a).length for a, b in zip(way, way[1:])) < 1.35 * (start - TIE_CENTRE).length

    # The straight approach clears the underside of a ledge. The rounded one would hit it.
    oc = shapes._mods()[1]('blender.ops_curves')
    me = bpy.data.meshes.new("Ledge")
    me.from_pydata([(-.1, -.1, .008), (-.1, .1, .008), (.1, .1, .008), (.1, -.1, .008)], [], [(0, 1, 2, 3)])
    ledge = bpy.data.objects.new("Ledge", me)
    bpy.context.scene.collection.objects.link(ledge)
    bpy.context.view_layer.update()
    args = (Vector(), Vector((.07, 0., 0.)), Vector((1., 0., 0.)), .01, .003)
    tangent = Vector((0., 0., -.02))
    assert max(p.z for p in oc._way(*args, tangent=tangent)) > .008
    assert oc._way(*args, ledge, tangent=tangent) == oc._way(*args, ledge)


def test_cross_section(head, tie):
    """Two samplings of the same slanted lock must pass the opening in the same places."""
    def opening(step):
        lines = [[TIE_CENTRE + Vector((.022, .01 + .01 * i / 15, -.021 - step * j))
                  for j in range(round(.084 / step) + 1)] for i in range(16)]
        paths = shapes.through_tie(lines, tie, head)
        assert all(path[-len(line):] == line for line, path in zip(lines, paths))
        return [next(p for p in path if abs(p.x - TIE_CENTRE.x) < 1e-6) for path in paths]

    coarse, fine = opening(.012), opening(.003)
    assert max((a - b).length for a, b in zip(coarse, coarse[1:])) < .001
    assert max((a - b).length for a, b in zip(coarse, fine)) < 1e-6


def test_round_head(head, tie):
    """A lock that shows only low on the head's side: its way from the tie goes round the head, not through it."""
    start = Vector((0., 0., 1.39))                                  # under the head; the straight way there crosses it
    lines = ring(start, (0., 0., -1.), radius=.008, start=0., end=.08)
    skin = .09 * math.cos(math.pi / 48) ** 2                        # the sphere's flat faces lie this far in
    axis = Vector((1., 0., 0.))

    def way(new, old):
        """the points from the one in the opening to the line's own first point"""
        pts = new[:len(new) - len(old) + 1]
        first = next(i for i, p in enumerate(pts) if abs((p - TIE_CENTRE).dot(axis)) < 1e-6)
        return pts[first:]

    oc = shapes._mods()[1]('blender.ops_curves')
    straight = oc.through_tie(lines, tie, head)                     # no head named: straight, as before 1.2.94
    assert any((p - HEAD_CENTRE).length < skin - .01 for new, old in zip(straight, lines) for p in way(new, old))
    for clearance in (.005, .012):
        out = oc.through_tie(lines, tie, head, head=head, clearance=clearance)
        for new, old in zip(out, lines):
            assert new[-len(old):] == old and on_head(head, new[0])
            pts = way(new, old)
            assert (pts[1] - pts[0]).normalized().dot(axis) > .9    # out of the opening along its hole
            assert min((p - HEAD_CENTRE).length for p in pts[:-1]) > skin + clearance - 3e-4
            length = sum((q - p).length for p, q in zip(pts, pts[1:]))
            assert length < 1.4 * (pts[-1] - pts[0]).length         # drawn taut: no detour
            steps = [(q - p).length for p, q in zip(new, new[1:])]
            assert max(steps) < .0101 and min(steps) > 1e-4
    # A lock that hangs clear of the head goes as straight with the head given as without.
    clear = ring(TIE_CENTRE, (.6, 0., -.8))
    a, b = oc.through_tie(clear, tie, head), oc.through_tie(clear, tie, head, head=head)
    assert all(len(p) == len(q) and max((x - y).length for x, y in zip(p, q)) < 1e-9 for p, q in zip(a, b))
    try:
        shapes.through_tie(lines, tie, head, clearance=-.001)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted a negative clearance")


def test_group(head, tie):
    """A traced lock hanging from the tie becomes a closed group rooted on the head."""
    way = Vector((.6, 0., -.8)).normalized()
    data = bpy.data.meshes.new("Lock")
    bm = bmesh.new()
    turn = Vector((0., 0., 1.)).rotation_difference(way).to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=24, radius1=.02, radius2=.02, depth=.16,
                          matrix=Matrix.Translation(TIE_CENTRE + way * .11) @ turn)
    for _ in range(3):
        bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if abs((e.verts[0].co - e.verts[1].co).dot(way)) > .005],
                                  cuts=1)
    bm.to_mesh(data)
    bm.free()
    ref = bpy.data.objects.new("Lock", data)
    bpy.context.scene.collection.objects.link(ref)
    bpy.context.view_layer.update()
    shapes.project(head, "Tie test", attach_head=False)
    info = shapes.flow_group(ref, "Tail", walls="CLOSED", tie=tie, hair_only=False, texture=False, spacing=.012,
                             min_length=.05)
    assert len(info["curves"]) >= 6 and info["walls"] == len(info["curves"])
    _root, project = shapes._current()
    coords = shapes._mods()[1]('blender.coords')
    for cid in info["curves"]:
        first = project.items[cid].anchors[0]
        assert on_head(head, Vector(coords.to_blender(first.pos)))
    meshes = shapes.convert([info["group"]])
    assert meshes and all(len(m.data.polygons) for m in meshes)
    # A trace with no line as long as asked makes no group.
    groups = sum(it.type == 'group' for it in project.items.values())
    try:
        shapes.flow_group(ref, "Nowhere", walls="CLOSED", tie=tie, hair_only=False, texture=False,
                          spacing=.012, min_length=.5)
    except ValueError as e:
        assert 'min_length' in str(e)
    else:
        raise AssertionError("Accepted a trace with no line long enough")
    assert sum(it.type == 'group' for it in shapes._current()[1].items.values()) == groups
    # Stubs: with every line as long as the next none goes, and a share over 1 is refused.
    whole = shapes.flow_group(ref, "Whole", walls="CLOSED", tie=tie, hair_only=False, texture=False, spacing=.012,
                              min_length=.05, stubs=.4)
    assert whole["stubs"] == 0 and len(whole["curves"]) == len(info["curves"])
    try:
        shapes.flow_group(ref, "Bad", tie=tie, hair_only=False, texture=False, stubs=1.5)
    except ValueError as e:
        assert 'Stubs' in str(e)
    else:
        raise AssertionError("Accepted a stub share over 1")
    # A closed lock traced so coarsely that two lines are left still converts: one wall between them, a ribbon.
    for spacing in (.04, .05, .06, .08):
        two = shapes.flow_group(ref, "Two", walls="CLOSED", tie=tie, hair_only=False, texture=False, spacing=spacing,
                                min_length=.05)
        if len(two["curves"]) == 2:
            break
        shapes.delete(two["group"])
    assert len(two["curves"]) == 2 and two["walls"] == 1
    ribbon = [m for m in shapes.convert([two["group"]]) if m.get("hairmesh_group") == "Two"]
    assert len(ribbon) == 1 and len(ribbon[0].data.polygons)
    shapes.delete(two["group"])
    # Deleting a group takes its curves, its mesh and its collection along.
    shapes.convert([whole["group"]])
    assert any(o.get("hairmesh_group") == "Whole" for o in bpy.data.objects)
    shapes.delete("Whole")
    _root, project = shapes._current()
    assert whole["group"] not in project.items and not any(c in project.items for c in whole["curves"])
    assert not any(o.get("hairmesh_group") == "Whole" for o in bpy.data.objects)
    assert info["group"] in project.items and any(o.get("hairmesh_group") == "Tail" for o in bpy.data.objects)
    try:
        shapes.delete("Whole")
    except KeyError:
        pass
    else:
        raise AssertionError("Deleted a group that is gone")


def test_collections():
    """A group made from code has its own collection, with its live walls and its converted mesh in it."""
    root, project = shapes._current()
    ops_groups = shapes._mods()[1]('blender.ops_groups')
    root_col = ops_groups.root_collection(bpy.context, root)
    gid = next(i for i, it in project.items.items() if it.type == 'group' and it.name == "Tail")
    col = ops_groups.collection_of(root_col, gid)
    assert col is not None and col is not root_col and col.name == "Tail"
    mine = [o for o in bpy.data.objects if o.get('hairmesh_root') == root.name and o.get('hairmesh_group_id') == gid]
    assert sorted(o.get('hairmesh_type') for o in mine) == ['live', 'mesh']
    assert all(o.users_collection == (col,) for o in mine)
    # Objects left in the project's collection beside an empty group collection move in at the next change.
    for o in mine:
        col.objects.unlink(o)
        root_col.objects.link(o)
    later = shapes.group("Later")
    assert all(o.users_collection == (col,) for o in mine)
    # A collection that holds objects is left alone: a mesh the user moved out stays where they put it.
    mesh = next(o for o in mine if o.get('hairmesh_type') == 'mesh')
    col.objects.unlink(mesh)
    root_col.objects.link(mesh)
    shapes.delete(later)
    assert mesh.users_collection == (root_col,) and ops_groups.collection_of(root_col, later) is None
    root_col.objects.unlink(mesh)
    col.objects.link(mesh)


def test_operator(head, tie):
    """Curves to Hair Shapes > Root End > Hangs From Tie, as the dialog runs it."""
    flow = shapes._mods()[1]('blender.flow')
    lines = ring(TIE_CENTRE, (.6, 0., -.8))
    lines[2] = lines[2][::-1]                                       # one spline drawn tip first
    curves = flow.curve_object(lines, "Pigtail")
    bpy.ops.object.select_all(action='DESELECT')
    root, project = shapes._current()
    curves.select_set(True)
    root.select_set(True)
    bpy.context.view_layer.objects.active = root
    before = set(project.items)
    assert bpy.ops.hairmesh.curves_to_shapes(root_end='TIE', tie="Missing", walls='CLOSED') == {'CANCELLED'}
    assert bpy.ops.hairmesh.curves_to_shapes(root_end='TIE', tie=tie.name, walls='CLOSED', join=0.) == {'FINISHED'}
    _root, project = shapes._current()
    coords = shapes._mods()[1]('blender.coords')
    made = [it for i, it in project.items.items() if i not in before and it.type == 'curve']
    assert len(made) == len(lines)
    assert all(on_head(head, Vector(coords.to_blender(c.anchors[0].pos))) for c in made)


def hanging(lengths, radius=.02, below=None):
    """lines that hang straight down round a ring beside the tie, in order round it, each as long as asked. They
    begin 3 cm below the tie, or each as far below it as `below` says"""
    top = TIE_CENTRE + Vector((.04, 0., 0.))
    lines = []
    for i, length in enumerate(lengths):
        a = math.tau * i / len(lengths)
        first = top + Vector((math.cos(a), math.sin(a), -(below[i] if below else .03) / radius)) * radius
        lines.append([first - Vector((0., 0., .01 * k)) for k in range(int(round(length / .01)) + 1)])
    return lines


def strips(name, lines, width=.002):
    """a reference with a narrow flat strip down each line: a trace puts one line on each strip, as long as the strip,
    so a traced lock gets lines of known lengths"""
    centre = sum((l[0] for l in lines), Vector()) / len(lines)
    verts, faces = [], []
    for l in lines:
        out = l[0] - centre
        side = Vector((-out.y, out.x, 0.)).normalized() * (width / 2)
        base = len(verts)
        for p in l:
            verts += [tuple(p - side), tuple(p + side)]
        faces += [(base + 2 * k, base + 2 * k + 1, base + 2 * k + 3, base + 2 * k + 2) for k in range(len(l) - 1)]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    ref = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ref)
    bpy.context.view_layer.update()
    return ref


def by_length(oc, lines, share):
    """the lines Leave Out Stubs took before 1.2.109, when it judged a line by its own length: those shorter than
    `share` of the full length"""
    own = [sum((q - p).length for p, q in zip(l, l[1:])) for l in lines]
    return [i for i, x in enumerate(own) if x < share * oc.full_length(own)]


def test_stubs():
    """Leave Out Stubs measures a line against the lock's full-length lines, however many of its lines are short.
    The lock hangs from no tie and its lines begin at one height, so a line ends short by the length it lacks
    (with a tie: test_stubs_from_tie; lines that begin and end elsewhere: flow.py, test_stub_ends)."""
    coords = shapes._mods()[1]('blender.coords')
    opts = dict(walls="CLOSED", hair_only=False, texture=False, spacing=.007, min_length=.04)

    def traced(name, lines, stubs, convert=False):
        ref = strips(name, lines)
        info = shapes.flow_group(ref, name, stubs=stubs, **opts)
        project = shapes._current()[1]
        tips = [Vector(coords.to_blender(project.items[c].anchors[-1].pos)).z for c in info["curves"]]
        if convert:                                                 # the converted lock's longest mesh edge
            meshes = [ob for ob in shapes.convert([info["group"]]) if ob.get("hairmesh_group") == name]
            assert meshes
            info["edge"] = max((ob.matrix_world.to_3x3() @ (ob.data.vertices[a].co - ob.data.vertices[b].co)).length
                               for ob in meshes for a, b in (e.vertices for e in ob.data.edges))
        shapes.delete(info["group"])
        bpy.data.objects.remove(ref)
        return info, tips

    # A lock with 9 short lines among its 17: eight of 33 cm, two of 20 and 23 cm, seven stubs. The median of all 17
    # is the 23 cm line, and 80 % of that left out the seven stubs but kept the 20 and 23 cm lines.
    short = [.05, .23, .06, .07, .20, .08, .09, .10, .12]
    many = hanging([short[i // 2] if i % 2 == 0 else .33 for i in range(17)])
    info, tips = traced("Many", many, .8, convert=True)
    assert info["lines"] == 17 and info["stubs"] == 9 and len(info["curves"]) == 8
    assert info["stubs_short"] == 9 and info["stubs_off"] == 0      # the lock runs on past every one of them
    assert max(tips) - min(tips) < .005                             # the eight left all reach the lock's tip
    # A curve of a lock gets all the lock's loops, a short one's packed into its length, and the walls beside it
    # stretch along the lock by what it lacks (edges of 9 cm beside a curve of half the length). With the short lines
    # out nothing is stretched: the longest edge is a wall's width or a loop's step.
    assert info["edge"] < .02
    info, tips = traced("Many", many, .4)
    assert info["stubs"] == 7 and len(info["curves"]) == 10         # 20 and 23 cm are over 40 % of 33 cm
    # One short line among 9, at two thirds of the others: out at 80 %, in at 40 %.
    one = hanging([.33] * 8 + [.22])
    info, tips = traced("One", one, .8, convert=True)
    assert info["lines"] == 9 and info["stubs"] == 1 and len(info["curves"]) == 8
    assert max(tips) - min(tips) < .005 and info["edge"] < .02
    info, tips = traced("One", one, .4)
    assert info["stubs"] == 0 and len(info["curves"]) == 9
    # Curves to Hair Shapes applies the same rule.
    flow = shapes._mods()[1]('blender.flow')
    curves = flow.curve_object(many, "Stubby")
    bpy.ops.object.select_all(action='DESELECT')
    root, project = shapes._current()
    curves.select_set(True)
    root.select_set(True)
    bpy.context.view_layer.objects.active = root
    before = set(project.items)
    done = bpy.ops.hairmesh.curves_to_shapes(walls='CLOSED', join=0., stubs=.8)
    assert done == {'FINISHED'}
    project = shapes._current()[1]
    made = [it for i, it in project.items.items() if i not in before and it.type == 'curve']
    assert len(made) == 8
    tips = [Vector(coords.to_blender(c.anchors[-1].pos)).z for c in made]
    assert max(tips) - min(tips) < .005
    # One overlong line (a trace that ran on past the lock's end) is not the measure, even among few lines: the
    # others stay. Since 1.2.109 it goes itself, as a line that ends off the lock. A share of 0 is off, and two
    # lines are left as they are.
    oc = shapes._mods()[1]('blender.ops_curves')
    for lengths in ([.2, .2, .4], [.2, .2, .2, .4], [.2] * 8 + [.4]):
        lines = hanging(lengths)
        assert oc.judge_ends(lines, .8) == [''] * (len(lines) - 1) + ['off']
        assert oc.leave_out_stubs(lines, .8) == (lines[:-1], 1)
        assert by_length(oc, lines, .8) == []                       # (by its length none went)
    assert oc.leave_out_stubs(many, 0.) == (many, 0)
    assert oc.leave_out_stubs(hanging([.05, .33]), .8)[1] == 0
    info, tips = traced("Long", hanging([.33] * 8 + [.5]), .8)
    assert info["stubs"] == 1 and info["stubs_off"] == 1 and info["stubs_short"] == 0 and len(info["curves"]) == 8
    assert max(tips) - min(tips) < .005


def test_stubs_from_tie(head, tie):
    """With a tie, Leave Out Stubs judges a line by its curve from the root under the tie, not by its trace."""
    oc = shapes._mods()[1]('blender.ops_curves')
    coords = shapes._mods()[1]('blender.coords')
    opts = dict(walls="CLOSED", segs=2, tie=tie, hair_only=False, texture=False, spacing=.007, min_length=.03)

    def traced(name, lines, stubs):
        """the lock traced off strips down `lines`: the report, and for each curve where it ends and its length"""
        ref = strips(name, lines)
        info = shapes.flow_group(ref, name, stubs=stubs, **opts)
        project = shapes._current()[1]
        made = [[Vector(coords.to_blender(a.pos)) for a in project.items[c].anchors] for c in info["curves"]]
        shapes.delete(info["group"])
        bpy.data.objects.remove(ref)
        return info, [l[-1].z for l in made], [sum((q - p).length for p, q in zip(l, l[1:])) for l in made]

    # A lock that shows in three pieces: its end from 20 to 29 cm below the tie (eight lines of 9 cm, and lines of
    # 4, 5 and 6 cm that begin with them), a piece from 5 to 12 cm, a piece from 11 to 19 cm and one from 16 to 20.
    length = [.09, .07, .09, .04, .09, .09, .08, .09, .05, .09, .04, .09, .06, .09]
    below = [.20, .05, .20, .20, .20, .20, .11, .20, .20, .20, .16, .20, .20, .20]
    pieces = hanging(length, below=below)
    end = TIE_CENTRE.z - .29
    # The curves' lengths, as measured: the way from the root to where a line begins, then the line.
    curve = oc.tie_lengths(pieces, tie, head, head)
    full = oc.full_length(curve)
    assert all(b + x < c < b + x + .08 for b, x, c in zip(below, length, curve))
    assert abs(full - max(curve)) < .01 and max(curve) < .36
    # By their own lengths (before 1.2.106) the lines of 4 to 6 cm at the lock's end went, and the piece of 8 cm
    # that ends 10 cm above it stayed.
    short = by_length(oc, pieces, .8)
    assert len(short) == 5 and 6 not in short and all(i in short for i in (3, 8, 12))
    # By their curves the three that end 9 to 17 cm above the lock's end go, and the eight that reach it stay.
    kept, gone = oc.leave_out_stubs(pieces, .8, curve)
    assert gone == 3 and not any(pieces[i] in kept for i in (1, 6, 10))
    assert all(pieces[i] in kept for i, x in enumerate(length) if x == .09)
    info, tips, made = traced("Pieces", pieces, .8)
    assert info["lines"] == 14 and info["stubs"] == 3 and len(info["curves"]) == 11
    assert max(tips) < end + .055 and sum(z < end + .005 for z in tips) == 8
    assert min(made) > .8 * max(made)
    # The share is of the whole curve: the lines of 4 and 5 cm end 5 and 4 cm above the others, are over 80 % of
    # the full curve and stay at 0.8. They go at 0.9.
    info, tips, made = traced("Pieces", pieces, .9)
    assert info["stubs"] in (5, 6) and max(tips) < end + .035
    # Lines that begin at different heights and all reach the lock's end: none goes.
    below = [.05, .20, .08, .17, .11, .14, .23, .06, .19, .10, .21, .13]
    reach = hanging([.29 - b for b in below], below=below)
    assert len(by_length(oc, reach, .8)) == 6                       # (by their own lengths six would)
    for share in (.2, .4, .6, .8):
        info, tips, made = traced("Reach", reach, share)
        assert info["lines"] == 12 and info["stubs"] == 0 and len(info["curves"]) == 12
        assert max(tips) - min(tips) < .005
    # A line that ends 17 mm short of the end the others share, on a lock 12 cm long below the tie. The share is of
    # the whole curve from the root under the tie (about 20 cm here), so the line stays at 0.8 and goes only at a
    # share above 1 - 17 mm / that length. (Without a tie it is 1 - 17 mm / 12 cm: flow.py, test_stub_ends.)
    petal = hanging([.12] * 10 + [.103], radius=.005)
    curve = oc.tie_lengths(petal, tie, head, head)
    full = oc.full_length(curve)
    lacks = full - curve[-1]
    assert .18 < full < .23 and abs(lacks - .017) < .003, (full, lacks)
    need = 1 - lacks / full
    assert .9 < need < .94, need
    for share in (.8, need - .01):
        assert oc.leave_out_stubs(petal, share, curve) == (petal, 0)
    assert oc.judge_ends(petal, need + .01, curve) == [''] * 10 + ['short']
    # Curves to Hair Shapes > Hangs From Tie applies the same rule.
    flow = shapes._mods()[1]('blender.flow')
    curves = flow.curve_object(pieces, "Pieces")
    bpy.ops.object.select_all(action='DESELECT')
    root, project = shapes._current()
    curves.select_set(True)
    root.select_set(True)
    bpy.context.view_layer.objects.active = root
    before = set(project.items)
    done = bpy.ops.hairmesh.curves_to_shapes(root_end='TIE', tie=tie.name, walls='CLOSED', join=0., stubs=.8)
    assert done == {'FINISHED'}
    project = shapes._current()[1]
    made = [it for i, it in project.items.items() if i not in before and it.type == 'curve']
    tips = [Vector(coords.to_blender(c.anchors[-1].pos)).z for c in made]
    assert len(made) == 11 and max(tips) < end + .055


def test_ends_short(head, tie):
    """With a tie, flow_group names the curves it keeps that end short of the others, by the curves' lengths from
    the root under the tie: the figure Leave Out Stubs holds against 1 - stubs (1.2.125)."""
    oc = shapes._mods()[1]('blender.ops_curves')
    coords = shapes._mods()[1]('blender.coords')
    opts = dict(walls="CLOSED", segs=2, tie=tie, hair_only=False, texture=False, spacing=.007, min_length=.03)

    def traced(name, lines, stubs):
        """the lock traced off strips down `lines`: the report, and where each curve ends"""
        ref = strips(name, lines)
        info = shapes.flow_group(ref, name, stubs=stubs, **opts)
        project = shapes._current()[1]
        tips = [Vector(coords.to_blender(project.items[c].anchors[-1].pos)).z for c in info["curves"]]
        shapes.delete(info["group"])
        bpy.data.objects.remove(ref)
        return info, tips

    # A lock 16 mm across that hangs from 3 cm below the tie: eight lines of 30 cm that end together, one of
    # 19 cm and one of 5 cm. As curves, with their way up to the root under the tie, they end about 30 % and
    # 65 % short.
    lengths = [.30] * 10
    lengths[3], lengths[7] = .19, .05
    lock = hanging(lengths, radius=.008)
    top = lock[0][0].z
    curve = oc.tie_lengths(lock, tie, head, head)
    full = oc.full_length(curve)
    want = oc.ends_short(lock, curve)
    assert all(abs(w - (1 - c / full)) < 1e-9 for w, c in zip(want, curve))    # 1 - the curve's length / the full one
    assert .25 < want[3] < .35 and .62 < want[7] < .72, want
    # (The eight differ by their ways from the root: the lines on one side of the lock make curves 5 % shorter
    # than those on the other, and on a lock 4 cm across up to 9.5 %. That is under the floor and not named.)
    assert max(abs(want[i]) for i in range(10) if i not in (3, 7)) < .06, want
    wide = hanging(lengths)
    far = oc.ends_short(wide, oc.tie_lengths(wide, tie, head, head))
    assert .08 < max(far[i] for i in range(10) if i not in (3, 7)) < oc.ENDS_SHORT, far
    for stubs, gone, short in ((0., 0, [3, 7]), (.4, 1, [3]), (.8, 2, [])):
        info, tips = traced("Short ends", lock, stubs)
        assert info["lines"] == 10 and info.get("stubs", 0) == gone and len(info["curves"]) == 10 - gone, (stubs, info)
        assert len(info["ends_short"]) == len(short), (stubs, info["ends_short"])
        for (n, share), i in zip(sorted(info["ends_short"], key=lambda e: e[1]), short):
            assert abs(share - want[i]) < .02 and abs(tips[n] - (top - lengths[i])) < .005, (stubs, n, share, want[i])
    # Read off the list: stubs = 1 - share + 0.01 leaves that curve out and keeps the one with the smaller share.
    info, tips = traced("Short ends", lock, 0.)
    least, most = sorted(share for _n, share in info["ends_short"])
    info, tips = traced("Short ends", lock, 1 - most + .01)
    assert info["stubs"] == 1 and [abs(share - least) < .005 for _n, share in info["ends_short"]] == [True]
    info, tips = traced("Short ends", lock, 1 - least + .01)
    assert info["stubs"] == 2 and info["ends_short"] == []
    # Lines that begin 5 to 23 cm below the tie and all reach the lock's end: their traces are 6 to 24 cm long,
    # their curves end together, and none is named.
    below = [.05, .20, .08, .17, .11, .14, .23, .06, .19, .10, .21, .13]
    reach = hanging([.29 - b for b in below], below=below)
    for stubs in (0., .8):
        info, tips = traced("Reach", reach, stubs)
        assert info["ends_short"] == [] and len(info["curves"]) == 12, (stubs, info["ends_short"])


def flick(count=8, radius=.012, bend=.04, turn=170):
    """lines round a lock that hangs straight down beside the tie to 28 cm below it and then flicks: it turns
    through `turn` degrees in the YZ plane, round and back up towards the tie. The lines, root first, in order
    round the lock, and at(angle, off): the point of the flick that far round it, `off` from the lock's middle.
    The flick is furthest from the tie about 98 degrees round, so a piece along it past there has its tip nearer
    the tie than its beginning"""
    top = TIE_CENTRE + Vector((.04, 0., -.03))

    def at(angle, off=(0., 0., 0.)):
        a = math.radians(angle)
        return top + Vector(off) + Vector((0., bend * (1 - math.cos(a)), -.25 - bend * math.sin(a)))

    lines = []
    for i in range(count):
        a = math.tau * i / count
        off = Vector((math.cos(a), math.sin(a), 0.)) * radius
        lines.append([top + off - Vector((0., 0., .01 * k)) for k in range(25)]
                     + [at(t, off) for t in range(0, turn + 1, 10)])
    return lines, at


def test_flick(head, tie):
    """A piece along a flick, its two ends about as far from the tie, runs the way the lines beside it run."""
    lock, at = flick()
    far = lambda p: (p - TIE_CENTRE).length
    # Two pieces along the flick, from 75 to 130 degrees round it. By the distance both would begin at their tips:
    # 2.5 mm nearer the tie than their beginnings, on 37 mm between the ends.
    piece = [at(t, (.004, 0., 0.)) for t in range(75, 131, 5)]
    other = [at(t, (-.004, .003, 0.)) for t in range(75, 131, 5)]
    for p in (piece, other):
        assert 0 < far(p[0]) - far(p[-1]) < .25 * (p[-1] - p[0]).length
    # However each line was traced, the lock's lines begin by the tie and the pieces end where those lines run to.
    for turned in ((), (8,), (9,), (8, 9), (1, 3, 5, 8)):
        report = {}
        given = [l[::-1] if i in turned else l for i, l in enumerate(lock + [piece, other])]
        assert shapes.tie_lines(given, tie, report) == lock + [piece, other], turned
        assert report == {"turned": [8, 9], "unsure": []}, (turned, report)
    # Lines that begin low on the lock and reach its end go by the distance, as before, with or without the lines
    # from the tie. Alone with a piece they tell it too: the clearer line tells the less clear.
    low = [l[22:] for l in lock[:3]]
    assert all(far(l[0]) > .5 * far(l[-1]) for l in low)
    report = {}
    assert shapes.tie_lines(lock[3:] + [l[::-1] for l in low], tie, report) == lock[3:] + low
    assert report == {"turned": [], "unsure": []}
    assert shapes.tie_lines([l[::-1] for l in low] + [piece[::-1]], tie, report) == low + [piece]
    assert report == {"turned": [3], "unsure": []}
    # The pieces with no other line: nothing tells which end is the root. They go by the distance, as before
    # 1.2.115, the same way as each other however they were traced, and the report names them.
    for a in (piece, piece[::-1]):
        for b in (other, other[::-1]):
            got = shapes.tie_lines([a, b], tie, report)
            assert got == [piece[::-1], other[::-1]] and report == {"turned": [], "unsure": [0, 1]}
    assert shapes.tie_lines([piece], tie, report) == [piece[::-1]] and report == {"turned": [], "unsure": [0]}
    # A piece further round the flick has its tip clearly nearer the tie (14 mm on 34 mm): alone it goes by the
    # distance and is not named, and beside the lock it is turned like the others.
    steep = [at(t, (.004, 0., 0.)) for t in range(100, 151, 5)]
    assert far(steep[0]) - far(steep[-1]) > .25 * (steep[-1] - steep[0]).length
    assert shapes.tie_lines([steep], tie, report) == [steep[::-1]] and report == {"turned": [], "unsure": []}
    assert shapes.tie_lines(lock + [steep], tie, report)[8] == steep and report == {"turned": [8], "unsure": []}
    # A line across the lock is told nothing by the lines it crosses.
    across = [at(98, (x, 0., 0.)) for x in (-.02, -.01, 0., .01, .02)]
    shapes.tie_lines(lock + [across], tie, report)
    assert report == {"turned": [], "unsure": [8]}
    # Without a report nothing else changes, and lines that begin by the tie are returned as they were.
    assert shapes.tie_lines(lock, tie) == lock
    # flow_group reports both. The tracer follows straight strips only, so here the lock hangs straight down beside
    # the tie from 1 cm above its height, and the piece runs beside it from 3.5 cm above to 2.5 cm below: its lower
    # end is the nearer one, by 5 mm on 6 cm, and the lock runs down past it.
    coords = shapes._mods()[1]('blender.coords')
    opts = dict(walls="CLOSED", segs=2, tie=tie, hair_only=False, texture=False, spacing=.007, min_length=.03)

    def traced(name, lines):
        ref = strips(name, lines)
        info = shapes.flow_group(ref, name, **opts)
        project = shapes._current()[1]
        made = [[Vector(coords.to_blender(a.pos)) for a in project.items[c].anchors] for c in info["curves"]]
        shapes.delete(info["group"])
        bpy.data.objects.remove(ref)
        return info, made

    beside = hanging([.26] * 8 + [.06], below=[-.01] * 8 + [-.035])
    assert far(beside[8][-1]) < far(beside[8][0]) and all(far(l[0]) < .5 * far(l[-1]) for l in beside[:8])
    info, made = traced("Beside", beside)
    assert info["lines"] == 9 and len(made) == 9 and info["tie_turned"] == 1 and info["tie_unsure"] == 0, info
    ends = sorted(l[-1].z - TIE_CENTRE.z for l in made)
    assert ends[7] < -.24 and abs(ends[8] + .025) < .004, ends       # the piece ends at its lower end, as the lock does
    assert all(on_head(head, l[0]) for l in made)
    info, made = traced("Alone", hanging([.06, .06], below=[-.035, -.035]))
    assert len(made) == 2 and info["tie_turned"] == 0 and info["tie_unsure"] == 2, info
    # A lock with no such piece reports none.
    info, made = traced("Plain", hanging([.2] * 8))
    assert info["tie_turned"] == 0 and info["tie_unsure"] == 0
    assert info["tie_kinks"] == [] and info["tie_straight"] == []       # (1.2.120: no curve with a kink on its way)


def off_line(p, line):
    """how far point p lies from the polyline"""
    best = math.inf
    for a, b in zip(line, line[1:]):
        d = b - a
        t = max(0., min(1., (p - a).dot(d) / max(d.length_squared, 1e-18)))
        best = min(best, (a + d * t - p).length)
    return best


def test_follow(head, tie):
    """A line that begins part-way down its lock goes down the lock from the tie, not straight across to it."""
    oc = shapes._mods()[1]('blender.ops_curves')
    axis = Vector((1., 0., 0.))
    turn = 2 * OPENING
    # A tail that hangs from beside the tie and hooks round: 8 lines round an arc of radius 12 cm, through 150
    # degrees. A piece begins on the tail's middle line 110 degrees round, 4 mm off it, and runs to its end.
    top, bend = TIE_CENTRE + Vector((.04, 0., -.03)), .12

    def at(angle, across=0., out=0.):
        a = math.radians(angle)
        radial = Vector((0., -math.cos(a), -math.sin(a)))
        return top + Vector((0., bend, 0.)) + radial * (bend + out) + Vector((across, 0., 0.))

    tail = [[at(t, .012 * math.cos(math.tau * i / 8), .012 * math.sin(math.tau * i / 8)) for t in range(0, 151, 5)]
            for i in range(8)]
    piece = [at(t, .004) for t in range(110, 151, 5)]
    lines = tail + [piece]
    guides, order = oc._tie_guides(lines, TIE_CENTRE, turn)
    assert list(guides) == [8] and order.index(guides[8][0]) < order.index(8)
    guide = guides[8][0]
    out = shapes.through_tie(lines, tie, head)
    assert all(new[-len(old):] == old and on_head(head, new[0]) for new, old in zip(out, lines))
    k = next(i for i, p in enumerate(out[8]) if abs((p - TIE_CENTRE).dot(axis)) < 1e-6)
    way = out[8][k:len(out[8]) - len(piece) + 1]
    # The straight span from the opening to the piece's beginning crosses the inside of the hook, 4 cm and more
    # from every line of the tail. The way lies along its guide instead, no further from it than the piece is in
    # the opening or at its beginning, and is as long as the tail is to there.
    chord = [way[0].lerp(piece[0], i / 20) for i in range(21)]
    assert max(min(off_line(p, l) for l in tail) for p in chord) > .04
    opening = next(p for p in out[guide] if abs((p - TIE_CENTRE).dot(axis)) < 1e-6)
    reach = max((way[0] - opening).length, off_line(piece[0], tail[guide]))
    assert reach < .013 and max(off_line(p, out[guide]) for p in way) < reach + 1e-6
    length = sum((q - p).length for p, q in zip(way, way[1:]))
    assert .9 * bend * math.radians(110) < length - .05 < 1.1 * bend * math.radians(110), length
    assert (way[1] - way[0]).normalized().dot(axis) > .97           # out of the opening along its hole
    assert sum(abs((p - TIE_CENTRE).dot(axis)) < 1e-6 for p in out[8]) == 1
    steps = [(q - p).length for p, q in zip(out[8], out[8][1:])]
    assert max(steps) < .012 and min(steps) > 1e-4
    # Every line has its own root and its own place in the opening: the piece is on no other line's.
    roots = [new[0] for new in out]
    assert min((p - q).length for i, p in enumerate(roots) for q in roots[:i]) > .001
    places = [next(p for p in new if abs((p - TIE_CENTRE).dot(axis)) < 1e-6) for new in out]
    assert min((p - q).length for i, p in enumerate(places) for q in places[:i]) > .001
    # Leave Out Stubs measures the curve: the piece's is the tail's length to its end, within a centimetre.
    curve = oc.tie_lengths(lines, tie, head, head)
    assert abs(curve[8] - curve[guide]) < .01 and oc.judge_ends(lines, .8, curve) == [''] * 9
    # Lines that begin together follow nobody, whatever their order; nor does a line that begins within the
    # turn out of the tie.
    assert oc._tie_guides(tail, TIE_CENTRE, turn)[0] == {} and oc._tie_guides(tail[::-1], TIE_CENTRE, turn)[0] == {}
    early = [at(t, .004) for t in range(5, 151, 5)]
    assert oc._tie_guides(tail + [early], TIE_CENTRE, turn)[0] == {}
    # A guide can follow a line itself: three lines one after the other down a straight lock.
    chain = hanging([.1, .12, .1], radius=.005, below=[.03, .1, .2])
    guides, order = oc._tie_guides(chain, TIE_CENTRE, turn)
    assert {i: g[0] for i, g in guides.items()} == {1: 0, 2: 1} and order == [0, 1, 2]
    out = shapes.through_tie(chain, tie, head)
    for i, (new, old) in enumerate(zip(out, chain)):
        assert new[-len(old):] == old and on_head(head, new[0])
        steps = [(q - p).length for p, q in zip(new, new[1:])]
        assert max(steps) < .0101 and min(steps) > 1e-4
    # Round the head: a piece that begins 4 cm down a lock under the head, on its middle. Its guide's way is
    # drawn round the head, and the piece's stays as far off the skin.
    start = Vector((0., 0., 1.39))
    under = ring(start, (0., 0., -1.), radius=.008, start=0., end=.08)
    low = [start - Vector((0., 0., .04 + .01 * i)) for i in range(5)]
    skin = .09 * math.cos(math.pi / 48) ** 2
    assert list(oc._tie_guides(under + [low], TIE_CENTRE, turn)[0]) == [8]
    for clearance in (.005, .012):
        out = oc.through_tie(under + [low], tie, head, head=head, clearance=clearance)
        new = out[8]
        assert new[-len(low):] == low and on_head(head, new[0])
        k = next(i for i, p in enumerate(new) if abs((p - TIE_CENTRE).dot(axis)) < 1e-6)
        way = new[k:len(new) - len(low) + 1]
        assert (way[1] - way[0]).normalized().dot(axis) > .9
        assert min((p - HEAD_CENTRE).length for p in way[:-1]) > skin + clearance - 3e-4
        steps = [(q - p).length for p, q in zip(new, new[1:])]
        assert max(steps) < .012 and min(steps) > 1e-4


def bust():
    """a head with shoulders, cut open under them: the test head's sphere on a cone that widens downwards from
    the neck (5 cm) to 15 cm, its lower edge open at z = 1.305. Every point below that edge and inside its
    outline is behind the face at the edge, by that face's normal"""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=.09, matrix=Matrix.Translation(HEAD_CENTRE))
    bmesh.ops.create_cone(bm, cap_ends=False, segments=48, radius1=.15, radius2=.05, depth=.12,
                          matrix=Matrix.Translation((0., 0., 1.365)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    data = bpy.data.meshes.new("Bust")
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new("Bust", data)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def turns(line):
    return [math.degrees((b - a).angle(c - b)) for a, b, c in zip(line, line[1:], line[2:])]


def test_open_edge(head, tie):
    """A way down a lock is not thrown onto the open edge of a bust, comes down to a line that begins under the
    skin, and a line with no sound way down the lock goes straight (1.2.120)."""
    oc = shapes._mods()[1]('blender.ops_curves')
    axis = Vector((1., 0., 0.))
    shoulders = bust()
    edge = 1.305
    assert len(oc._open_rim(shoulders)) == 96                       # the cone's two edges
    off = lambda p: (shoulders.matrix_world @ shoulders.closest_point_on_mesh(p)[1] - p).length
    # A pigtail that hangs straight down past the shoulder, 8 lines round it from beside the tie to 12 cm below
    # the cut, and two pieces that begin 3.5 and 5.5 cm below the cut, inside the lock.
    top = TIE_CENTRE + Vector((.05, 0., 0.))
    tail = ring(top, (0., 0., -1.), radius=.012, start=.01, end=.34)
    pieces = [[Vector((.154, .003, 1.27 - .01 * k)) for k in range(10)],
              [Vector((.163, -.005, 1.25 - .01 * k)) for k in range(8)]]
    lines = tail + pieces
    # By the bust's own measure the pieces begin under its skin, 2 cm and more: there is nothing there.
    assert all(oc._height(shoulders, l[0])[0] < -.02 for l in pieces)
    assert sorted(oc._tie_guides(lines, TIE_CENTRE, 2 * OPENING)[0]) == [8, 9]
    report = {}
    out = oc.through_tie(lines, tie, shoulders, head=shoulders, report=report)
    assert way_report(report) == {"kinks": [], "straight": [], "hooks": []}, report
    lift = oc._in_the_way(shoulders, .005)
    for new, old in zip(out, lines):
        assert new[-len(old):] == old
        k = next(i for i, p in enumerate(new) if abs((p - TIE_CENTRE).dot(axis)) < 1e-6)
        steps = [(q - p).length for p, q in zip(new[k:], new[k + 1:])]
        assert max(steps) < .0101 and min(steps) > .001, (min(steps), max(steps))     # no doubled point
        # Down the lock the curve runs straight down, as its lines do: no step back up, no turn.
        down = [i for i, p in enumerate(new) if p.z < 1.45]
        assert all(new[i + 1].z < new[i].z for i in down[:-1])
        assert max(turns(new[down[0] - 1:])) < 12, max(turns(new[down[0] - 1:]))
        assert all(lift(p)[1] is None for p in new[k:] if p.z < edge - .006)      # below the cut nothing is lifted
    for i in (8, 9):                                                # the pieces stay in their lock all the way down
        way = out[i][:len(out[i]) - len(lines[i])]
        assert max(math.hypot(p.x - top.x, p.y) for p in way if p.z < 1.45) < .0125
    # 1.2.116 set every point of such a way that lay below the cut on the rim, 5 mm off it: all in one place.
    assert not [p for p in out[8] + out[9] if p.z < edge and abs(off(p) - .005) < 1e-4]
    # Where the shoulder does stand in the way, the way keeps its clearance: 12 mm takes it off the shoulder's
    # slope, and only there (skin further from the open edge than the clearance; nearer the edge the lift falls off).
    wide = oc.through_tie(lines, tie, shoulders, head=shoulders, clearance=.012)
    assert all(a[-len(l):] == l for a, l in zip(wide, lines))
    rim = [Vector((.15 * math.cos(a), .15 * math.sin(a), edge)) for a in (math.tau * i / 480 for i in range(480))]
    seen = 0
    for i in (8, 9):
        near, far = out[i][:len(out[i]) - len(lines[i])], wide[i][:len(wide[i]) - len(lines[i])]
        for p in far:
            foot = shoulders.matrix_world @ shoulders.closest_point_on_mesh(p)[1]
            if edge + .002 < p.z < 1.4 and min((foot - q).length for q in rim) > .012:
                assert off(p) > .012 - 3e-4, off(p)
        seen += sum(off(p) < .011 for p in near if edge + .002 < p.z < 1.4)
        assert max(turns(far[len(far) // 2:] + lines[i][:2])) < 25
    assert seen                                                     # (with 5 mm the pieces' ways did pass nearer than that)
    # A piece that begins under real skin: a lock down the side of the closed head, 6 mm off it, and a piece 4 mm
    # under the skin beside it from 35 degrees down. Its way keeps 5 mm off the skin and comes down to it over the
    # last of the way: no step down at its beginning.
    arc = lambda r, t, y: HEAD_CENTRE + Vector((r * math.cos(math.radians(t)), y, -r * math.sin(math.radians(t))))
    side = [[arc(.096 + .004 * math.cos(math.tau * i / 6), t, .004 * math.sin(math.tau * i / 6)) for t in range(0, 61, 4)]
            for i in range(6)]
    sunk = [arc(.086, t, 0.) for t in range(35, 61, 4)]
    report = {}
    out = oc.through_tie(side + [sunk], tie, head, head=head, report=report)
    # The three lines nearest the head begin 2 cm behind the elastic's plane, beside its band, 2.6 to 3 radii from
    # its middle: their ways come out of the hole and back down the head and meet the traces at 58 to 63 degrees.
    # Before 1.2.164 the same curves, unreported; the join itself is read now, however near the tie
    # (1.2.164), and the sharpest of them are listed.
    assert 3 in report["kinks"] and set(report["kinks"]) <= {2, 3, 4}, report
    assert report["straight"] == [] and report["hooks"] == []
    assert list(oc._tie_guides(side + [sunk], TIE_CENTRE, 2 * OPENING)[0]) == [6]
    new = out[6]
    assert new[-len(sunk):] == sunk
    k = next(i for i, p in enumerate(new) if abs((p - TIE_CENTRE).dot(axis)) < 1e-6)
    way = new[k:len(new) - len(sunk) + 1]
    ran = [0.]
    for p, q in zip(way, way[1:]):
        ran.append(ran[-1] + (q - p).length)
    skin = .09 * math.cos(math.pi / 48) ** 2
    high = [(p - HEAD_CENTRE).length for p, at in zip(way, ran) if at < ran[-1] - .03]
    assert min(high) > skin + .005 - 3e-4, min(high)
    last = [p for p, at in zip(way, ran) if at >= ran[-1] - .03] + sunk[1:3]
    assert max(turns(last)) < 35, turns(last)                       # (stepped down to, it turned 60 degrees and more)
    steps = [(q - p).length for p, q in zip(new[k:], new[k + 1:])]
    assert min(steps) > .001 and max(steps) < .0101
    # No sound way down the lock: a piece that begins beside the hooked tail of test_follow() and runs straight
    # out of it, across it. Down the lock it would turn 90 degrees where it begins. It goes straight from the
    # opening, as before 1.2.116, the report says so, and Leave Out Stubs measures that curve.
    start, bend = TIE_CENTRE + Vector((.04, 0., -.03)), .12

    def at(angle, across=0., out=0.):
        a = math.radians(angle)
        return start + Vector((0., bend, 0.)) + Vector((0., -math.cos(a), -math.sin(a))) * (bend + out) + Vector((across, 0., 0.))

    hook = [[at(t, .012 * math.cos(math.tau * i / 8), .012 * math.sin(math.tau * i / 8)) for t in range(0, 151, 5)]
            for i in range(8)]
    across = [at(110, .004 + .01 * k) for k in range(7)]
    report = {}
    out = oc.through_tie(hook + [across], tie, head, head=head, report=report)
    assert list(oc._tie_guides(hook + [across], TIE_CENTRE, 2 * OPENING)[0]) == [8]
    assert way_report(report) == {"kinks": [], "straight": [8], "hooks": []}, report
    new = out[8]
    k = next(i for i, p in enumerate(new) if abs((p - TIE_CENTRE).dot(axis)) < 1e-6)
    length = lambda l: sum((q - p).length for p, q in zip(l, l[1:]))
    assert new[-len(across):] == across and length(new[k:len(new) - len(across) + 1]) < 1.3 * (across[0] - new[k]).length
    curve = oc.tie_lengths(hook + [across], tie, head, head)
    assert all(abs(a - length(b)) < 1e-9 for a, b in zip(curve, out))
    assert shapes.through_tie(hook + [across], tie, head, report=report) == out and report["straight"] == [8]
    # What the report looks for: a doubled point, and a turn of more than 60 degrees within a step either side
    # of a point, further from the opening than five radii of it.
    line = [Vector((0., 0., -.01 * i)) for i in range(20)]
    assert not oc._doubled(line, 0, 12, .0025) and oc._sharpest(line, 0, 12, .045) == 0.
    twin = line[:9] + [line[9] + Vector((0., 0., .0098))] + line[9:]
    assert oc._doubled(twin, 0, 13, .0025) and not oc._doubled(twin, 0, 8, .0025)
    jog = line[:10] + [p + Vector((.02, 0., .01)) for p in line[10:]]
    assert 85 < oc._sharpest(jog, 0, 12, .045) < 95 and oc._sharpest(jog, 0, 12, .12) == 0.
    assert oc._sharpest(jog, 0, 8, .045) == 0.                      # (past the line's own first point: its own turns)
    fine = line[:10] + [line[9] + Vector((.002 * (1 - math.cos(a)), 0., -.002 * math.sin(a)))
                        for a in (math.radians(20 * i) for i in range(1, 10))]
    fine += [fine[-1] + Vector((0., 0., .01 * i)) for i in range(1, 6)]
    assert max(turns(fine)) < 25 and oc._sharpest(fine, 0, len(fine) - 2, .045, .01) > 150     # a hairpin in short steps
    bpy.data.objects.remove(shoulders)


def s_bend(line, start=0., end=None, step=.004, window=.04):
    """the most a polyline turns one way and back, in degrees: walked in steps of `step` from `start` along it to
    `end`, and over every `window` of it the turns between the steps added up, less the turn from the window's
    first step to its last. An arc gives 0; 30 degrees out and 30 back give 60"""
    at = [0.]
    for p, q in zip(line, line[1:]):
        at.append(at[-1] + (q - p).length)
    end = at[-1] if end is None else min(end, at[-1])

    def point(x):
        k = max(i for i in range(len(line) - 1) if at[i] <= x + 1e-12)
        return line[k].lerp(line[k + 1], min(1., (x - at[k]) / max(at[k + 1] - at[k], 1e-12)))

    pts = [point(start + step * i) for i in range(int((end - start) / step + 1e-9) + 1)]
    ways = [(q - p).normalized() for p, q in zip(pts, pts[1:])]
    bends = [math.degrees(a.angle(b)) for a, b in zip(ways, ways[1:])]
    n, worst = int(round(window / step)), 0.
    for i in range(max(1, len(ways) - n + 1)):
        j = min(i + n, len(ways)) - 1
        worst = max(worst, sum(bends[i:j]) - math.degrees(ways[i].angle(ways[j])))
    return worst


def test_join_bends(head, tie):
    """A way from the tie arrives running the way its line runs on: no S where it meets a line whose trace
    begins with a step across the lock, on that line's curve or on those that follow it (1.2.124)."""
    oc = shapes._mods()[1]('blender.ops_curves')
    axis = Vector((1., 0., 0.))
    radius, reach = OPENING, 2 * OPENING                            # (TIE_RUN radii)
    assert abs(oc.tie_frame(tie, head)[2] - radius) < 2e-4 and oc.TIE_RUN == 2. and oc.TIE_EASED == 5.
    assert oc.TIE_HOOK == 22.5 and oc.TIE_KINK == 60. and oc.TIE_SAME == 15.
    top = TIE_CENTRE + Vector((.04, 0., 0.))
    down = Vector((0., 0., -1.))

    def fall(i, n, start, end, lock=.012):
        """line i of n round a lock that hangs straight down beside the tie, from `start` to `end` below it"""
        a = math.tau * i / n
        first = top + Vector((math.cos(a), math.sin(a), 0.)) * lock + down * start
        return [first + down * (.01 * k) for k in range(int(round((end - start) / .01)) + 1)]

    def step_across(line, degrees, length=.0094):
        """the line with one more point ahead of it: a first segment that lies `degrees` off straight down"""
        a = math.radians(degrees)
        return [line[0] + Vector((0., math.sin(a), math.cos(a))) * length] + line

    def opening(curve):
        return next(i for i, p in enumerate(curve) if abs((p - TIE_CENTRE).dot(axis)) < 1e-6)

    def far(curve):
        """how far along the curve it has left the tie behind: 5 cm from it"""
        at = 0.
        for p, q in zip(curve, curve[1:]):
            at += (q - p).length
            if (q - TIE_CENTRE).length > .05:
                break
        return at

    def before(curve, line):
        """the curve as made before 1.2.124: the same root and place in the opening, a free way that eases into
        the line's first segment, and every point of the line"""
        k = opening(curve)
        way = oc._way(curve[k], line[0], axis, radius, .003, head, .005, line[1] - line[0])
        return curve[:k + 1] + way + line[1:], k

    # 1. A lock whose only early lines are stubs, and whose kept lines begin part-way down: the earliest 9 cm
    # below the tie with a first segment 55 degrees across the lock, six more from 13 to 20 cm below. All end
    # 30 cm below. As flow_group does: stubs out by the curves' lengths, then through the tie.
    hooked = step_across(fall(0, 7, .10, .30), 55)
    lines = [fall(0, 2, .01, .05, .004), fall(1, 2, .01, .05, .004), hooked]
    lines += [fall(i, 7, start, .30) for i, start in zip(range(1, 7), (.13, .13, .15, .15, .20, .20))]
    verdict = oc.judge_ends(lines, .8, oc.tie_lengths(lines, tie, head, head))
    assert verdict == ['short', 'short'] + [''] * 7, verdict
    kept = lines[2:]
    guides = oc._tie_guides(kept, TIE_CENTRE, 2 * radius)[0]
    assert sorted(guides) == [1, 2, 3, 4, 5, 6] and all(g[0] == 0 for g in (guides[1], guides[2]))
    report = {}
    out = oc.through_tie(kept, tie, head, head=head, report=report)
    assert way_report(report) == {"kinks": [], "straight": [], "hooks": [0]}, report
    # The hooked line's course past the hook is its own, and the curve does not swing out to the first point.
    new = out[0]
    assert new[-(len(hooked) - 1):] == hooked[1:] and hooked[0] not in new
    assert off_line(hooked[0], new) > .006 and on_head(head, new[0])
    k, end = opening(new), len(new) - (len(hooked) - 1)
    assert math.degrees((new[end] - new[end - 1]).angle(down)) < 8      # the way arrives running down the lock
    # The S is gone, there and on the curves that follow that one, by the add-on's own measure and by one made here.
    for curve, line in zip(out, kept):
        join = len(curve) - len(line) + (1 if line is hooked else 0)
        assert curve[-len(line[1:]):] == line[1:]
        assert s_bend(curve, far(curve)) < 20, s_bend(curve, far(curve))
        assert oc._swing(curve, opening(curve), join, 5 * radius, reach) < 20
        steps = [(q - p).length for p, q in zip(curve, curve[1:])]
        assert max(steps) < .012 and min(steps) > 1e-4
    # Before, the way eased into the step across and the line turned back: over 60 degrees one way and back,
    # with no single turn over 60. The report's measure sees that curve, and the followers that copied it.
    old, k = before(new, hooked)
    end = len(old) - len(hooked)
    assert old[-len(hooked):] == hooked and max(turns(old[k + 6:])) < 60
    assert oc._sharpest(old, k, end, 5 * radius) < 60
    assert s_bend(old, far(old)) > 60 and oc._swing(old, k, end, 5 * radius, reach) > 60
    copied = old[:end + 3] + [p + Vector((.004, 0., 0.)) for p in hooked[3:]]      # a follower: that way, then its own line
    assert oc._swing(copied, k, end + 3, 5 * radius, reach) > 60

    # 2. A short piece near the tip, 5 mm beside a line of the lock, with a first segment off its run. At 45
    # and at 30 degrees the first point is a hook and is left out: no S at the join. At 12 the step is the
    # trace's own and stays: the curve turns into it and back out, twice 12 degrees, and no more than that.
    lock = [fall(i, 8, .03, .30) for i in range(8)]
    for degrees, hooks, limit in ((45, [8], 10), (30, [8], 10), (12, [], 30)):
        piece = step_across([top + Vector((.007, 0., -.25 - .01 * i)) for i in range(6)], degrees)
        assert list(oc._tie_guides(lock + [piece], TIE_CENTRE, 2 * radius)[0]) == [8]
        report = {}
        out = oc.through_tie(lock + [piece], tie, head, head=head, report=report)
        assert way_report(report) == {"kinks": [], "straight": [], "hooks": hooks}, report
        assert all(a[-len(l):] == l for a, l in zip(out[:8], lock))      # the lock's own lines are whole
        new = out[8]
        whole = 8 not in report["hooks"]
        assert new[-len(piece):] == piece if whole else new[-(len(piece) - 1):] == piece[1:] and piece[0] not in new
        join = len(new) - len(piece) + (0 if whole else 1)
        at = sum((q - p).length for p, q in zip(new[:join], new[1:join + 1]))
        bend = s_bend(new, at - .02, at + .02, step=.002)
        assert bend < limit, (degrees, bend)
        assert oc._swing(new, opening(new), join, 5 * radius, reach) < limit

    # 3. Lines that curve evenly from their first points have no hook, however tight the curl: every point
    # stays, and the way arrives along the first segment as before 1.2.124 (the same points, to a micrometre).
    # Round the tight curl the lines differ in length, three begin further from the tie than the others and
    # follow them, and their ways are made straight: 1.2.123 reports the same three.
    def curl(i, n, per_step, start=.10, count=9):
        """line i of n round a lock that begins `start` below the tie and curls in the YZ plane, turning
        `per_step` degrees at every point"""
        a = math.tau * i / n
        p = top + Vector((math.cos(a), math.sin(a), 0.)) * .012 + down * start
        line, way = [p], 0.
        for _ in range(count):
            p = p + Vector((0., math.sin(way), -math.cos(way))) * .01
            line.append(p)
            way += math.radians(per_step)
        return line

    for per_step, straight in ((10, []), (35, [0, 1, 2])):
        curls = [curl(i, 6, per_step) for i in range(6)]
        assert all(oc._hook(l, reach) == 0 for l in curls)
        report = {}
        out = oc.through_tie(curls, tie, head, head=head, report=report)
        assert way_report(report) == {"kinks": [], "straight": straight, "hooks": []}, report
        for new, line in zip(out, curls):
            old, k = before(new, line)
            assert len(new) == len(old) and max((p - q).length for p, q in zip(new, old)) < 1e-6
    # 4. A lock whose lines all begin at the tie, each with a first segment 40 degrees off the next (the lock
    # turning out of the elastic): within five radii of the opening a line is as traced, and so is its way.
    way = Vector((.6, 0., -.8)).normalized()
    side = way.cross(Vector((0., 1., 0.))).normalized()
    bent = [[l[0] - (way * math.cos(math.radians(40)) + side * math.sin(math.radians(40))) * .008] + l
            for l in ring(TIE_CENTRE, (.6, 0., -.8))]
    assert all(radius < (l[0] - TIE_CENTRE).length < 5 * radius and oc._hook(l, reach) == 1 for l in bent)
    report = {}
    out = oc.through_tie(bent, tie, head, head=head, report=report)
    assert way_report(report) == {"kinks": [], "straight": [], "hooks": []}, report
    for new, line in zip(out, bent):
        k = opening(new)
        leave = min(radius, .5 * (line[0] - new[k]).length)
        old = new[:k + 1] + oc._way(new[k], line[0], axis, leave, min(.005, leave / 3), head, .005,
                                    line[1] - line[0], None, oc._tie_band(tie, *oc.tie_frame(tie, head)[:3])) + line[1:]
        assert len(new) == len(old) and max((p - q).length for p, q in zip(new, old)) < 1e-6
    # What a hook is. One or two first points more than 22.5 degrees off the way the line runs on, when it does
    # run on after them; not a third of the line or more, and nothing at a line's tip.
    straight = [Vector((0., 0., -.01 * i)) for i in range(12)]
    aside = lambda degrees, size=.01: Vector((0., math.sin(math.radians(degrees)), math.cos(math.radians(degrees)))) * size
    assert oc._hook(straight, reach) == 0
    assert [oc._hook([straight[0] + aside(d)] + straight, reach) for d in (15, 25, 60, 90)] == [0, 1, 1, 1]
    two = [straight[0] + aside(60, .004) + aside(70, .004), straight[0] + aside(60, .004)] + straight
    assert oc._hook(two, reach) == 2                                # two short steps across, then down the lock
    three = [straight[0] + aside(40, .008) + aside(80, .008) + aside(120, .008),
             straight[0] + aside(40, .008) + aside(80, .008), straight[0] + aside(40, .008)] + straight
    assert oc._hook(three, reach) == 0                              # still off its run after two points: it curves
    assert oc._hook([straight[0] + aside(50)] + straight[:3], reach) == 0     # a third of a 3 cm line
    assert oc._hook([straight[0] + aside(50, .02)] + straight, reach) == 0    # longer than a run is read over
    flicked = straight + [straight[-1] + Vector((0., .008, .006))]
    assert oc._hook(flicked, reach) == 0 and oc._hook(flicked[::-1], reach) == 1     # (told from the root end only)
    report = {}
    out = oc.through_tie([[top + down * .10 + p for p in flicked]], tie, head, head=head, report=report)
    assert report["hooks"] == [] and out[0][-len(flicked):] == [top + down * .10 + p for p in flicked]
    # What the report measures: an arc swings nothing, and the fine steps of a way that slides over a faceted
    # head are no S (each point 0.5 mm to one side, the next to the other: a turn of 37 degrees at every point,
    # and well under half a kink by this measure, which reads a direction over a stretch).
    arc = [Vector((0., .1 * math.sin(a), -.1 * math.cos(a))) for a in (math.radians(2 * i) for i in range(60))]
    assert oc._swing(arc, 0, 50, .045, reach) < 1 and s_bend(arc) < 1
    rough = [Vector((.0005 * (-1) ** i, 0., -.003 * i)) for i in range(60)]
    assert max(turns(rough)) > 35 and oc._swing(rough, 0, 50, .045, reach) < 25
    # flow_group reports the hooks too: none on a plain lock.
    ref = strips("Plain", hanging([.2] * 8))
    shapes.project(head, "Bend test", attach_head=False)
    info = shapes.flow_group(ref, "Plain", walls="CLOSED", segs=2, tie=tie, hair_only=False, texture=False,
                             spacing=.007, min_length=.03)
    assert info["tie_hooks"] == [] and info["tie_kinks"] == [] and info["tie_straight"] == []
    shapes.delete(info["group"])
    bpy.data.objects.remove(ref)


def tapering(count=12, radius=.015, length=.25, late=None, tip=.0005, merge=1, merge_from=.5):
    """lines round a lock that hangs straight down beside the tie and tapers from `radius` to `tip`, in order round
    it. late: {line: share} lines that begin that share of the way down. merge: lines in runs of this many come onto
    one path from `merge_from` of the way down (traces that run together)"""
    top = TIE_CENTRE + Vector((.04, 0., -.03))
    steps = round(length / .01)
    lines = []
    for i in range(count):
        own, lead = math.tau * i / count, math.tau * (i - i % merge) / count
        pts = []
        for k in range(steps + 1):
            s = k / steps
            if s < (late or {}).get(i, 0.) - 1e-9:
                continue
            w = min(1., max(0., (s - (merge_from - .2)) / .2))
            a = own + (lead - own) * w * w * (3 - 2 * w)
            rr = radius + (tip - radius) * s ** 1.5
            pts.append(top + Vector((math.cos(a) * rr, math.sin(a) * rr, -length * s)))
        lines.append(pts)
    return lines


def fanning(count=12, spread=.012, length=.2, start=0.):
    """lines that begin together beside the tie (within `start` of one point) and fan out round a cone down the lock,
    `spread` from its axis at their ends, in order round it (traces that stop on one corner)"""
    top = TIE_CENTRE + Vector((.04, 0., -.03))
    lines = []
    for i in range(count):
        out = Vector((math.cos(math.tau * i / count), math.sin(math.tau * i / count), 0.))
        lines.append([top + out * (start + spread * k / 20) + Vector((0., 0., -length * k / 20)) for k in range(21)])
    return lines


def test_crowded_roots(head, tie):
    """Roots through a tie stay apart where the lock tapers and where traces run together (1.2.159). The
    cross-section was taken where the last line begins: beside a lock's point, every line passed the tie within the
    point's width, and lines that met there had one root."""
    oc = shapes._mods()[1]('blender.ops_curves')
    axis = Vector((1., 0., 0.))
    room = .7 * OPENING

    def run(lines, **kw):
        report = {}
        out = oc.through_tie(lines, tie, head, head=head, report=report, **kw)
        for new, old in zip(out, lines):
            assert new[-len(old):] == old and on_head(head, new[0])      # every traced sample kept, rooted on the head
        places = [next(p for p in new if abs((p - TIE_CENTRE).dot(axis)) < 1e-6) - TIE_CENTRE for new in out]
        assert max(p.length for p in places) < room + 1e-6               # within the opening's share
        return out, places, report

    def round_gaps(points):
        return [(p - q).length for p, q in zip(points, points[1:] + points[:1])]

    def in_order(places):
        angles = [math.atan2(p.z, p.y) for p in places]
        turns = [(b - a) % math.tau for a, b in zip(angles, angles[1:] + angles[:1])]
        return all(t < math.pi for t in turns) or all(t > math.pi for t in turns)

    def converted(name, out):
        g = shapes.group(name)
        cs = [shapes.curve(g, l) for l in out]
        shapes.walls(cs, closed=True, segs=2)
        ob = next(o for o in shapes.convert([g]) if o.get("hairmesh_group") == name)
        crease = ob.data.attributes['crease_edge'].data
        edges = [(ob.data.vertices[e.vertices[0]].co - ob.data.vertices[e.vertices[1]].co).length
                 for e, v in zip(ob.data.edges, crease) if v.value > .5]
        roots = ob["hs_roots"]
        shapes.delete(g)                                            # (takes the mesh with it)
        return roots, len(cs) * 2, min(edges)

    shapes.project(head, "Crowd test", attach_head=False)
    # A lock that tapers to a point, with a trace that begins on the point. Before, the section was the point:
    # every place in the opening and every root in one spot, and the converted lock had no root edge.
    # The late trace is the point alone, where the lock has no width: it tells no place of its own, and takes one
    # between its neighbours round the ring (in the opening's middle the walls to it folded the ring in).
    point = tapering(tip=0., late={5: .97})
    assert len(point[5]) == 1
    out, places, report = run(point)
    assert report["section"] < .8 * report["last"] and report["apart"] == [] and report["kinks"] == []
    assert report["drawn_in"] == 1.
    assert abs(max(p.length for p in places) - room) < 3e-4 and in_order(places)
    assert min(round_gaps([l[0] for l in out])) > .002
    angle = lambda p: math.atan2(p.z, p.y)
    assert angle(places[6]) < angle(places[5]) < angle(places[4]) and places[5].length > .5 * room
    roots, need, shortest = converted("Point", out)
    assert roots == need and shortest > 1e-3, (roots, need, shortest)
    # A trace that begins one step before the point keeps its own share of the narrow section there.
    out, places, report = run(tapering(tip=0., late={5: .93}))
    assert report["section"] < .8 * report["last"] and in_order(places) and min(round_gaps([l[0] for l in out])) > .002
    # A lock that tapers to a narrow tip with a trace beginning by it: the section was a sixth of the lock's width.
    out, places, report = run(tapering(late={5: .9}))
    assert report["section"] < report["last"] and abs(max(p.length for p in places) - room) < 3e-4
    assert in_order(places) and min(round_gaps([l[0] for l in out])) > .002
    # Locks whose section where the last line begins is wide enough are as before, gap or none: a tapered lock
    # whose lines all begin together, a straight one with a piece at its end and a plain ring.
    for lines in (tapering(), tapering(radius=.015, tip=.015, late={5: .9}), ring(TIE_CENTRE, (.6, 0., -.8))):
        out, places, report = run(lines)
        assert report["section"] == report["last"] and report["apart"] == []
        again, _places, report = run(lines, gap=.001, closed=True)
        assert again == out and report["apart"] == []
    # Traces that run together from halfway down, in pairs, and a piece that begins where they do. The section is
    # where the lock is still half its width, and the pairs meet there: one place for two lines. With a gap they
    # are set that far apart round the ring, in order, and places with room stay.
    merged = tapering(merge=2, late={5: .85})
    out, places, report = run(merged)
    assert min(round_gaps(places)) < 1e-5
    spread, apart, report = run(merged, gap=.001, closed=True)
    assert min(round_gaps(apart)) > .001 * .999 and in_order(apart), round_gaps(apart)
    assert min(round_gaps([l[0] for l in spread])) > .00085        # (roots: the scalp's nearest points under them)
    assert report["apart"] and all(apart[i] == places[i] for i in range(len(merged)) if i not in report["apart"])
    assert run(merged, gap=.001, closed=True)[0] == spread           # the same every time
    roots, need, shortest = converted("Merged", spread)
    assert roots == need and shortest > 4e-4, (roots, need, shortest)  # (two segments a wall: half a gap each)
    # A gap the ring has no room for within the opening's share: every place is drawn in by one share, and all
    # of them are reported as moved.
    _out, drawn, report = run(merged, gap=.004, closed=True)
    assert report["drawn_in"] < 1. and report["apart"] == list(range(len(merged))) and in_order(drawn)
    assert abs(max(p.length for p in drawn) - room) < 1e-6
    # Lines that begin in one point beside the tie (or within a hundredth of a millimetre of it) and fan out: the
    # section where they begin has no width, and before every place was the opening's middle, every root one spot.
    # Now it is taken on down the lock, where they have come apart: in order, as thin as the lock is there. With
    # a gap, the thin ring is opened out about its middle and set that far apart.
    for start in (0., 1e-5):
        fan = fanning(start=start)
        out, places, report = run(fan)
        assert report["last"] < report["section"] < report["last"] + OPENING and report["apart"] == []
        assert in_order(places) and min(round_gaps(places)) > 1e-4 and max(p.length for p in places) < .25 * room
        roots, need, shortest = converted("Fan", out)
        assert roots == need, (roots, need)
        spread, apart, report = run(fan, gap=.001, closed=True)
        assert min(round_gaps(apart)) > .001 * .999 and in_order(apart), round_gaps(apart)
        assert report["apart"] == list(range(len(fan))) and report["drawn_in"] == 1.
        assert min(round_gaps([l[0] for l in spread])) > .0009
    try:
        shapes.through_tie(merged, tie, head, gap=-.001)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted a negative gap")
    # An open row is set apart along itself, no more than its share of the opening.
    row = [[TIE_CENTRE + Vector((.022, .01 + .01 * i / 15, -.021 - .003 * j)) for j in range(29)] for i in range(16)]
    _out, places, report = run(row)
    assert max((a - b).length for a, b in zip(places, places[1:])) < .001
    _out, wide, report = run(row, gap=.002)
    least = min(.002, 2 * room / 15)
    assert min((a - b).length for a, b in zip(wide, wide[1:])) > least * .99 and len(report["apart"]) > 8
    # flow_group: the default root_gap (a quarter of the spacing, on the lock) leaves a plain lock as it was, and
    # says where the section was taken and how near its roots lie.
    ref = strips("Plain", hanging([.2] * 8))
    opts = dict(walls="CLOSED", segs=2, tie=tie, hair_only=False, texture=False, spacing=.007, min_length=.03)
    info = shapes.flow_group(ref, "Plain", **opts)
    assert info["tie_roots_moved"] == 0 and info["tie_section"][0] == info["tie_section"][1]
    assert info["tie_root_gap"] > .002
    project = shapes._current()[1]
    first = [[tuple(a.pos.toArray()) for a in project.items[c].anchors] for c in info["curves"]]
    shapes.delete(info["group"])
    off = shapes.flow_group(ref, "Plain", root_gap=0., **opts)
    project = shapes._current()[1]
    assert [[tuple(a.pos.toArray()) for a in project.items[c].anchors] for c in off["curves"]] == first
    shapes.delete(off["group"])
    bpy.data.objects.remove(ref)
    # Curves to Hair Shapes > Hangs From Tie with Spread Roots sets the merged lines' roots apart too.
    flow = shapes._mods()[1]('blender.flow')
    coords = shapes._mods()[1]('blender.coords')
    for gap, least in ((0., 0.), (.001, .0009)):
        curves = flow.curve_object(merged, "Merged")
        bpy.ops.object.select_all(action='DESELECT')
        root, project = shapes._current()
        curves.select_set(True)
        root.select_set(True)
        bpy.context.view_layer.objects.active = root
        before = set(project.items)
        assert bpy.ops.hairmesh.curves_to_shapes(root_end='TIE', tie=tie.name, walls='CLOSED', join=0.,
                                                 spread_roots=gap) == {'FINISHED'}
        project = shapes._current()[1]
        made = [it for i, it in project.items.items() if i not in before and it.type == 'curve']
        roots = [Vector(coords.to_blender(c.anchors[0].pos)) for c in made]
        assert len(made) == len(merged)
        near = min(round_gaps(roots))
        assert near > least if gap else near < 1e-5, (gap, near)
        shapes.delete([i for i in project.items if i not in before and project.items[i].type == 'group'])
        bpy.data.objects.remove(curves)


def locks(spec, radius=.006, count=8):
    """lines of locks that hang side by side below the tie, each tapering to its own point, and their rows (lines
    in order round each lock). spec: (across, length, {line: share of the way down it begins}) a lock"""
    lines, rows = [], []
    for across, length, late in spec:
        top = TIE_CENTRE + Vector((.03, across, -.03))
        steps = round(length / .01)
        rows.append(list(range(len(lines), len(lines) + count)))
        for i in range(count):
            a = math.tau * i / count
            lines.append([top + Vector((math.cos(a), math.sin(a), 0.)) * radius * (1 - k / steps) ** 1.2
                          + Vector((0., 0., -length * k / steps)) for k in range(steps + 1)
                          if k / steps >= late.get(i, 0.) - 1e-9])
    return lines, rows


def test_relayed_tail(head, tie):
    """A tail cut into locks, each traced to its own tip, through one tie (1.2.164). The section was taken where the
    last line begins, past the short locks' tips: their lines gave their tips as places, and the lines of a lock,
    which end in one point, had one root. Now each line is read where it is, relayed from where most are under way."""
    oc = shapes._mods()[1]('blender.ops_curves')
    axis = Vector((1., 0., 0.))
    room = .7 * OPENING
    lines, rows = locks([(-.012, .1, {}), (0., .16, {}), (.012, .24, {3: .6})])
    for kw in (dict(), dict(rows=rows, gap=.001, closed=True)):
        report = {}
        out = oc.through_tie(lines, tie, head, head=head, report=report, **kw)
        for new, old in zip(out, lines):
            assert new[-len(old):] == old and on_head(head, new[0])     # every traced sample kept, rooted on the head
        places = [next(p for p in new if abs((p - TIE_CENTRE).dot(axis)) < 1e-6) - TIE_CENTRE for new in out]
        assert max(p.length for p in places) < room + 1e-6
        assert report["relayed"] and report["section"] < report["last"], report
        for row in rows:                                            # (before: 0.0 mm and 0.07 mm in the short locks)
            roots = [out[i][0] for i in row]
            assert min((p - q).length for k, p in enumerate(roots) for q in roots[:k]) > .001, kw
            mid = sum((places[i] for i in row), Vector()) / len(row)
            angles = [math.atan2((places[i] - mid).z, (places[i] - mid).y) for i in row]
            turns = [(b - a) % math.tau for a, b in zip(angles, angles[1:] + angles[:1])]
            assert all(t < math.pi for t in turns) or all(t > math.pi for t in turns), kw   # round each lock in order
        assert oc.through_tie(lines, tie, head, head=head, **kw) == out    # the same every time
    # A lock whose lines all run past where the last begins is read in one section, as before.
    report = {}
    oc.through_tie(tapering(late={5: .9}), tie, head, head=head, report=report)
    assert report["relayed"] == []
    for rows in ([[0, 1], [1, 2]], [[0, 1]]):
        try:
            shapes.through_tie(lines, tie, head, rows=rows)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted rows that do not hold every line once")


def plume(count=8, radius=.005, out=.012, way=(.3, 0., .95), length=.1):
    """lines round a lock that goes up from right beside the tie: its first points `out` from the tie's centre
    along the hole, `way` the way it runs from there"""
    way = Vector(way).normalized()
    side = Vector((0., 1., 0.))
    up = way.cross(side).normalized()
    top = TIE_CENTRE + Vector((out, 0., .004))
    return [[top + (side * math.cos(math.tau * i / count) + up * math.sin(math.tau * i / count)) * radius
             + way * (.008 * k) for k in range(round(length / .008) + 1)] for i in range(count)]


def test_near_plume(head, tie):
    """A lock traced from right beside its tie, within a few radii of the opening (1.2.164). The turn out of the
    tie took the whole span and the way met the trace at 80 to 123 degrees here, unreported. Now one even curve
    from the hole into the line's own way, clear of the band, with steps short enough that none turns sharply."""
    oc = shapes._mods()[1]('blender.ops_curves')
    c, a, r, _foot = oc.tie_frame(tie, head)
    for kw in (dict(), dict(out=.016, way=(-.2, 0., 1.)), dict(out=.02, way=(0., .5, .9))):
        lines = plume(**kw)
        assert (lines[0][0] - c).length < oc.TIE_NEAR * r
        report = {}
        out = oc.through_tie(lines, tie, head, head=head, report=report)
        assert way_report(report) == {"kinks": [], "straight": [], "hooks": []}, report
        for new, old in zip(out, lines):
            assert new[-len(old):] == old and on_head(head, new[0])
            inside = next(k for k, p in enumerate(new) if abs((p - c).dot(a)) < 1e-6)
            end = len(new) - len(old)
            steps = [q - p for p, q in zip(new[inside:end + 2], new[inside + 1:end + 2])]
            assert math.degrees(steps[0].angle(a)) < 15                 # out along the hole
            assert max(math.degrees(u.angle(v)) for u, v in zip(steps, steps[1:])) < 35, kw
            assert math.degrees(steps[-2].angle(steps[-1])) < 25, kw    # into the trace running its way (faded in past 2 radii)
            for p in new[inside + 1:end]:                               # clear of the cord (12 mm round, 3 mm thick)
                h = (p - c).dot(a)
                assert math.hypot((p - c - a * h).length - .012, h) > .003


def anchors_of(curve_id):
    """a Hair Shapes curve's anchors in world space"""
    root, project = shapes._current()
    coords = shapes._mods()[1]('blender.coords')
    return [root.matrix_world @ Vector(coords.to_blender(x.pos)) for x in project.items[curve_id].anchors]


def test_keep_points(head, tie):
    """keep_points (1.2.168): through_tie() and flow_group() keep every traced point when asked. By default a hook
    (1.2.124) and the points inside the opening are left out, and the report now says which lines lost how many."""
    oc = shapes._mods()[1]('blender.ops_curves')
    c, a, r, _foot = oc.tie_frame(tie, head)
    reach = oc.TIE_RUN * r
    top = TIE_CENTRE + Vector((.04, 0., 0.))
    down = Vector((0., 0., -1.))

    def fall(i, n, start, end, lock=.012):
        t = math.tau * i / n
        first = top + Vector((math.cos(t), math.sin(t), 0.)) * lock + down * start
        return [first + down * (.01 * k) for k in range(int(round((end - start) / .01)) + 1)]

    def aside(degrees, size):
        return Vector((0., math.sin(math.radians(degrees)), math.cos(math.radians(degrees)))) * size

    def opening(curve):
        return next(k for k, p in enumerate(curve) if abs((p - c).dot(a)) < 1e-6)

    def whole(new, line):
        """the curve ends in the line exactly, and no two of its points are one"""
        return new[-len(line):] == line and min((q - p).length for p, q in zip(new, new[1:])) > oc.DUP

    # 1. Hooks: a first step 55 degrees across the lock (one point) and two short steps across (two points), on
    # lines that begin far down the lock. The default leaves them out; keep_points keeps every point.
    one = [fall(0, 7, .10, .30)[0] + aside(55, .0094)] + fall(0, 7, .10, .30)
    two = fall(3, 7, .15, .30)
    two = [two[0] + aside(60, .004) + aside(70, .004), two[0] + aside(60, .004)] + two
    assert oc._hook(one, reach) == 1 and oc._hook(two, reach) == 2
    lines = [one, fall(1, 7, .13, .30), fall(2, 7, .13, .30), two] + [fall(i, 7, s, .30) for i, s in
                                                                      zip((4, 5, 6), (.15, .20, .20))]
    before, after = {}, {}
    old = oc.through_tie(lines, tie, head, head=head, report=before)
    new = oc.through_tie(lines, tie, head, head=head, report=after, keep_points=True)
    assert before["hooks"] == [0, 3] and before["hooks_kept"] == [] and before["dropped"] == [(0, 1), (3, 2)]
    assert before["opening"] == [] and before["band"] == []
    assert old[0][-(len(one) - 1):] == one[1:] and one[0] not in old[0]          # (as 1.2.164 made it)
    assert after["hooks"] == [] and after["hooks_kept"] == [0, 3] and after["dropped"] == [], after
    assert after["opening"] == [] and after["band"] == [] and after["straight"] == []
    assert set(after["kinks"]) <= {0, 3}, after["kinks"]                         # (only a kept hook's join can be)
    for o, n, l in zip(old, new, lines):
        assert whole(n, l) and on_head(head, n[0])
        assert (o[0] - n[0]).length < 1e-9 and (o[opening(o)] - n[opening(n)]).length < 1e-9      # the same root and place
    # flow_group measures the curves it will make (tie_lengths, for stubs and ends_short): these.
    def length(l):
        return sum((q - p).length for p, q in zip(l, l[1:]))
    for got, made in ((oc.tie_lengths(lines, tie, head, head), old),
                      (oc.tie_lengths(lines, tie, head, head, keep_points=True), new)):
        assert all(abs(g - length(m)) < 1e-6 for g, m in zip(got, made))

    # 2. Near the band: a plume whose traces begin inside the opening, one of them with a hook of two points, and a
    # line that begins on the cord. The default leaves out every point inside the opening's radius (`opening`,
    # `dropped`); keep_points goes to the first of them, and names the line on the band (both ways: no point of it
    # lies inside the opening, so the default keeps it too).
    lines = plume(out=.003, radius=.004, way=(1., 0., .3))                    # (out along the hole, clear of the cord)
    assert all((l[0] - c).length < r for l in lines)
    lines[2] = [lines[2][0] + a * .002 + aside(80, .003), lines[2][0] + aside(80, .002)] + lines[2]
    cord = c + Vector((0., 0., .012)) + a * .001                                # on the circle the cord runs round
    lines.append([cord, cord + Vector((.005, 0., .003))] + [cord + Vector((.009 + .008 * k, 0., .005 + .004 * k))
                                                             for k in range(10)])
    before, after = {}, {}
    old = oc.through_tie(lines, tie, head, head=head, report=before)
    new = oc.through_tie(lines, tie, head, head=head, report=after, keep_points=True)
    near = [i for i, l in enumerate(lines) if (l[0] - c).length < r]               # (the hooked line begins outside)
    assert near == [0, 1, 3, 4, 5, 6, 7], near
    assert before["opening"] == near and after["opening"] == near, (before["opening"], after["opening"])
    assert set(near) <= {i for i, _k in before["dropped"]} and all(k >= 1 for _i, k in before["dropped"]), before["dropped"]
    assert before["band"] == after["band"] == [8], (before["band"], after["band"])
    assert after["dropped"] == [] and after["hooks"] == []
    for i, (o, n, l) in enumerate(zip(old, new, lines)):
        assert whole(n, l) and on_head(head, n[0]), i
        assert (o[0] - n[0]).length < 1e-9                                       # the same root
        if i in near:
            assert not whole(o, l) and o[-1] == l[-1]                           # (the default: only the part outside)
    print("keep_points near the band: kinks", before["kinks"], "->", after["kinks"])
    # A doubled point is no step: through_tie from code refuses it with keep_points, naming the line.
    try:
        shapes.through_tie([fall(0, 4, .03, .2), fall(1, 4, .03, .1) + [fall(1, 4, .03, .1)[-1]]], tie, cap=head,
                           keep_points=True)
    except ValueError as e:
        assert "Line 1" in str(e)
    else:
        raise AssertionError("keep_points took a doubled point")

    # 3. flow_group: eight lines that hang down beside the tie, four that begin inside its opening and bend out of
    # it, and one that passes the opening (cut at the tie into a piece of 12 mm and the rest).
    def bending(t):
        first = c + a * .003 + Vector((0., math.cos(t), math.sin(t))) * .004
        line, way = [first], 0.
        for _k in range(12):
            way += math.radians(7.5)
            line.append(line[-1] + (a * math.cos(way) + down * math.sin(way)) * .004)
        return line + [line[-1] + down * (.006 * k) for k in range(1, 16)]
    traced = hanging([.2] * 8) + [bending(math.tau * k / 4 + .4) for k in range(4)]
    traced.append([c + a * .005 + Vector((0., 0., .012 - .003 * k)) for k in range(50)])
    ref = strips("Keep", traced)
    shapes.project(head, "Keep test", attach_head=False)
    kw = dict(walls="CLOSED", segs=2, tie=tie, hair_only=False, texture=False, spacing=.004, min_length=.03,
              keep_all=True)
    plain = shapes.flow_group(ref, "Keep default", **kw)
    kept = shapes.flow_group(ref, "Keep all", keep_points=True, **kw)
    print("keep_points flow_group:", {k: (plain.get(k), kept.get(k)) for k in (
        "tie_opening", "tie_points_dropped", "tie_dropped", "tie_short", "tie_hooks", "tie_hooks_kept", "tie_band",
        "tie_kinks", "doubled")}, len(plain["curves"]), len(kept["curves"]))
    assert plain["tie_points_dropped"] > 0 and plain["tie_opening"] and plain["tie_dropped"] == 1
    assert plain["tie_short"] == [] and plain["tie_hooks_kept"] == []
    assert kept["tie_points_dropped"] == 0 and kept["tie_dropped"] == 0 and kept["tie_hooks"] == []
    assert len(kept["curves"]) == len(plain["curves"]) + 1 and len(kept["tie_short"]) == 1
    assert len(kept["tie_opening"]) == len(plain["tie_opening"]) + 1
    # Every curve of the kept group ends in its traced line, point for point: the trace (deduped, turned at the
    # tie) as flow_lines gives it with the same settings.
    lines, _info = shapes.flow_lines(ref, **{k: v for k, v in kw.items() if k not in ("walls", "segs", "tie")})
    lines = oc.tie_lines([l for l in (oc.dedupe(l) for l in lines) if len(l) >= 2], tie)
    assert len(lines) == len(kept["curves"])
    for cid in kept["curves"]:
        got = anchors_of(cid)
        line = min(lines, key=lambda l: (l[-1] - got[-1]).length + (l[0] - got[-len(l)]).length if len(l) <= len(got)
                   else math.inf)
        assert all((p - q).length < 1e-6 for p, q in zip(got[-len(line):], line)), cid
        assert min((q - p).length for p, q in zip(got, got[1:])) > oc.DUP and on_head(head, got[0])
    # fill is through_tie()'s: the places in the opening come within that share of it.
    def spread(info):
        return max((p - c).length for cid in info["curves"] for p in anchors_of(cid) if abs((p - c).dot(a)) < 1e-6)
    narrow = shapes.flow_group(ref, "Keep narrow", keep_points=True, fill=.35, **kw)
    assert spread(narrow) <= .35 * r + 1e-5 and spread(kept) > spread(narrow) + .001, (spread(narrow), spread(kept))
    for bad in (dict(fill=0.), dict(fill=1.2), dict(keep_points=True, tie=None)):
        try:
            shapes.flow_group(ref, "Bad", **{**kw, **bad})
        except ValueError:
            pass
        else:
            raise AssertionError(f"Accepted {bad}")
    for info in (plain, kept, narrow):
        meshes = [m for m in shapes.convert([info["group"]]) if m.get("hairmesh_group") == shapes._current()[1].items[info["group"]].name]
        assert meshes and all(len(m.data.polygons) for m in meshes)
        shapes.delete(info["group"])
    bpy.data.objects.remove(ref)


def test_round_way(head, tie):
    """A sharp way from the tie is rounded with keep_points (1.2.178). A line that follows another down the lock
    copied that one's hook onto its own way, where the bend was never traced. Only made points move: every traced
    line stays whole and in its place, and a line with a sound way keeps it number for number."""
    oc = shapes._mods()[1]('blender.ops_curves')
    c, a, r, _foot = oc.tie_frame(tie, head)
    top = TIE_CENTRE + Vector((.04, 0., 0.))
    down = Vector((0., 0., -1.))
    rounding = oc._round_tie_way

    def fall(i, n, start, end, lock=.012):
        t = math.tau * i / n
        first = top + Vector((math.cos(t), math.sin(t), 0.)) * lock + down * start
        return [first + down * (.01 * k) for k in range(int(round((end - start) / .01)) + 1)]

    def hooked(line, degrees, size):
        t = math.radians(degrees)
        return [line[0] + Vector((0., math.sin(t), math.cos(t))) * size] + line

    def opening(curve):
        return next(k for k, p in enumerate(curve) if abs((p - c).dot(a)) < 1e-6)

    def both(lines, **kw):
        """the curves and the report without the rounding (1.2.177) and with it"""
        got = []
        for how in (lambda *_a: None, rounding):
            oc._round_tie_way = how
            try:
                report = {}
                got += [oc.through_tie(lines, tie, head, head=head, report=report, **kw), report]
            finally:
                oc._round_tie_way = rounding
        return got

    def check(lines, old, new, report):
        """what holds for every line, rounded or not"""
        assert len(new) == len(lines)
        for i, (o, n, l) in enumerate(zip(old, new, lines)):
            assert n[-len(l):] == l and len(n) == len(o), i             # the whole trace, in its place in the list
            if i not in report["eased"]:
                assert n == o, i                                        # (a sound way, and one that could not be rounded)
                continue
            at, k = 0., opening(o)
            assert n[:k + 1] == o[:k + 1], i                            # the root and the place in the opening
            for m in range(k + 1, len(o)):
                at += (o[m] - o[m - 1]).length
                assert at > 2 * r or n[m] == o[m], (i, m)               # the turn out of the hole
                assert (n[m] - o[m]).length <= .5 * r + 1e-5, (i, m)
            assert min((q - p).length for p, q in zip(n, n[1:])) > oc.DUP and n != o
            end = len(n) - len(l)
            assert oc._sharpest(n, k, end, 5 * r) <= 60 and oc._sharpest(n, end - 1, end, 0., None, True) <= 60
            assert max(turns(n[k + 6:end + 1])) < 60

    # 1. The earliest line begins with a hook of 75 degrees, and six clean lines begin below it and follow it. All
    # were reported. The six are rounded. The first one's bend is in its trace: it stays, and stays reported.
    lines = [hooked(fall(0, 7, .10, .30), 75, .0094)]
    lines += [fall(i, 7, s, .30) for i, s in zip(range(1, 7), (.12, .12, .13, .13, .18, .18))]
    given = [[p.copy() for p in l] for l in lines]
    old, before, new, after = both(lines, keep_points=True)
    assert before["kinks"] == list(range(7)) and before["eased"] == [], before
    assert after["kinks"] == [0] and after["eased"] == [1, 2, 3, 4, 5, 6], after
    assert lines == given and after["dropped"] == [] and after["hooks_kept"] == before["hooks_kept"] == [0]
    assert {k: v for k, v in before.items() if k not in ("kinks", "eased")} == {
        k: v for k, v in after.items() if k not in ("kinks", "eased")}
    check(lines, old, new, after)
    for o, n, l in list(zip(old, new, lines))[1:]:                      # (by the measure made here)
        k, end = opening(o), len(o) - len(l)
        far = sum((q - p).length for p, q in zip(o[:k + 1], o[1:k + 2])) + 5 * r
        till = sum((q - p).length for p, q in zip(o[:end], o[1:end + 1]))
        assert s_bend(n, far, till) < s_bend(o, far, till) - 10
    # 2. A sound lock beside it, in the same call: its lines are the ones made without the rounding.
    sound = [fall(i, 6, .03, .30, .03) for i in range(6)]
    old, before, new, after = both(sound + lines, rows=[list(range(6)), list(range(6, 13))], closed=True,
                                   keep_points=True)
    assert after["eased"] and min(after["eased"]) >= 6 and set(after["eased"]) <= set(before["kinks"]), after
    assert sorted(after["eased"] + after["kinks"]) == before["kinks"]
    check(sound + lines, old, new, after)
    # 3. Without keep_points nothing is rounded: the curves are the ones made before.
    old, before, new, after = both(sound + lines)
    assert old == new and before == after and after["eased"] == []

    # 4. The rounding by itself, on a way that runs 20 cm down and turns 80 degrees 4 cm before its line begins.
    t = math.radians(80)
    turn = Vector((0., math.sin(t), -math.cos(t)))
    corner = down * .16
    way = [down * (.004 * k) for k in range(41)] + [corner + turn * (.004 * k) for k in range(1, 11)]
    way = [p + Vector((.5, 0., 1.)) for p in way]
    line = way + [way[-1] + turn * (.01 * k) for k in range(1, 12)]
    end, corner = len(way) - 1, way[40]
    free = lambda x, came=None: (x, None)

    def go(lift=free, keep_out=None, line=line):
        return rounding(line, 0, end, r, .0005, 60., lift, keep_out)
    assert oc._tie_kink(line, 0, end, r, .0005, 60.)
    got = go()
    assert got[end:] == line[end:] and not oc._tie_kink(got, 0, end, r, .0005, 60.) and got[40] != corner
    # The band in the way of it: refused, and the way stays reported.
    assert go(keep_out=lambda X: False) is None
    # A small ball on the inside of the turn. Rounded freely, the way comes within the clearance of it. With the
    # ball there it is set back off it, and where that leaves no room for a round turn it stays as it was.
    inward = (turn - down).normalized()

    def ball(at, size):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=size, location=at, segments=64, ring_count=32)
        ob = bpy.context.active_object
        bpy.context.view_layer.update()
        return ob
    size, clear = .002, .005
    for gap, room in ((.0055, True), (.0051, False)):                   # (how far off the legs of the turn)
        centre = corner + inward * ((size + gap) / math.cos(t / 2))
        ob = ball(centre, size)
        off = lambda l: min((p - centre).length for p in l[:end]) - size
        assert off(got) < clear - .0005 and off(line) > clear
        kept_off = go(oc._in_the_way(ob, clear))
        assert (kept_off is not None) == room, gap
        if room:                                                        # (3e-5: the ball's facets)
            assert off(kept_off) > clear - 3e-5 and kept_off[end:] == line[end:]
        bpy.data.objects.remove(ob)
    # Skin 1 mm off the outside of the turn: the way lies nearer than the clearance already (as one does that comes
    # down to a line at the skin). It is rounded all the same, and no point of it comes nearer than it lay.
    ob = ball(corner - inward * .021, .02)
    lift = oc._in_the_way(ob, .005)
    kept_off = go(lift)
    assert kept_off is not None and kept_off[end:] == line[end:]
    assert all((lift(p)[0] - p).length <= (lift(q)[0] - q).length + 3e-5 for p, q in zip(kept_off, line[:end]))
    bpy.data.objects.remove(ob)
    # Nothing to move: a way of one step, a line of one point, a way no longer than the turn out of the hole.
    assert rounding(line, end - 1, end, r, .0005, 60., free, None) is None
    assert rounding(way, 0, end, r, .0005, 60., free, None) is None
    assert rounding(line, end - 3, end, r, .0005, 60., free, None) is None

    # 5. flow_group names the curves, in the order it makes them, and every traced point is in them.
    ref = strips("Round", lines)
    shapes.project(head, "Round test", attach_head=False)
    info = shapes.flow_group(ref, "Round", guides=lines, walls="CLOSED", segs=2, tie=tie, hair_only=False,
                             texture=False, keep_points=True)
    print("round_way flow_group:", info["tie_eased"], info["tie_kinks"], len(info["curves"]))
    assert info["tie_eased"] and not set(info["tie_eased"]) & set(info["tie_kinks"])
    assert info["tie_points_dropped"] == 0
    plain = shapes.flow_group(ref, "Round plain", guides=lines, walls="CLOSED", segs=2, tie=tie, hair_only=False,
                              texture=False)
    assert plain["tie_eased"] == []
    for made in (info, plain):
        shapes.delete(made["group"])
    # 6. By hand: Curves to Hair Shapes says how many it rounded, and only with Keep Every Traced Point.
    said, commit = [], oc.select.commit

    def heard(*args, **kw):
        said.append(kw.get("msg") or "")
        return commit(*args, **kw)
    oc.select.commit = heard
    try:
        for keep in (True, False):
            ob = shapes._mods()[1]('blender.flow').curve_object(lines, "Round")
            bpy.ops.object.select_all(action='DESELECT')
            root, _project = shapes._current()
            ob.select_set(True)
            root.select_set(True)
            bpy.context.view_layer.objects.active = root
            assert bpy.ops.hairmesh.curves_to_shapes(root_end='TIE', tie=tie.name, join=0., stubs=0., walls='CLOSED',
                                                     keep_points=keep, hide_source=False) == {'FINISHED'}
            bpy.data.objects.remove(ob)
            assert ("6 with the way from the tie rounded" in said[-1]) == keep, said[-1]
    finally:
        oc.select.commit = commit
    bpy.data.objects.remove(ref)


class Recorder:
    """a stand-in for the redo panel's layout (Blender draws nothing in background): what it offers, in order, and
    whether each row is active"""
    def __init__(self, drawn, active=True):
        self.__dict__.update(_drawn=drawn, _active=active)

    def __setattr__(self, name, value):
        if name == "active":
            self.__dict__["_active"] = self._active and value

    def row(self, **_kw):
        return Recorder(self._drawn, self._active)

    column = row

    def prop(self, _data, name, **_kw):
        self._drawn.append((name, self._active))

    def prop_search(self, _data, name, *_a, **_kw):
        self._drawn.append((name, self._active))

    def label(self, text='', **_kw):
        self._drawn.append(("label: " + text, self._active))


def test_keep_points_operator(head, tie):
    """Curves to Hair Shapes > Root End Hangs From Tie > Keep Every Traced Point and Opening Fill (1.2.174): the
    dialog's counterpart to through_tie(keep_points=, fill=) of 1.2.168, run as the real operator. Off, it makes the
    curves it made before and now says what it left out; on, every curve ends in its whole spline, point for point,
    the roots are the same, and the report names the kept hooks, the band hit and the doubled point it merged."""
    oc = shapes._mods()[1]('blender.ops_curves')
    flow = shapes._mods()[1]('blender.flow')
    op = oc.HAIRMESH_OT_curves_to_shapes
    c, a, r, _foot = oc.tie_frame(tie, head)
    top = TIE_CENTRE + Vector((.04, 0., 0.))
    down = Vector((0., 0., -1.))

    def fall(i, n, start, end, lock=.012):
        t = math.tau * i / n
        first = top + Vector((math.cos(t), math.sin(t), 0.)) * lock + down * start
        return [first + down * (.01 * k) for k in range(int(round((end - start) / .01)) + 1)]

    def aside(degrees, size):
        return Vector((0., math.sin(math.radians(degrees)), math.cos(math.radians(degrees)))) * size

    # A: a closed lock whose lines begin far down it, two of them with a hook (one point, two points), one with a
    # doubled point (a step of no length).
    one = [fall(0, 7, .10, .30)[0] + aside(55, .0094)] + fall(0, 7, .10, .30)
    two = fall(3, 7, .15, .30)
    two = [two[0] + aside(60, .004) + aside(70, .004), two[0] + aside(60, .004)] + two
    lock = [one, fall(1, 7, .13, .30), fall(2, 7, .13, .30), two] + [fall(i, 7, s, .30) for i, s in
                                                                     zip((4, 5, 6), (.15, .20, .20))]
    lock[1] = lock[1][:3] + [lock[1][2].copy()] + lock[1][3:]
    # B: a plume whose traces begin inside the opening, a line that begins on the cord, a line that passes the
    # opening (cut there into a 12 mm piece and the rest) and a piece under 0.1 mm.
    plume_lines = plume(out=.003, radius=.004, way=(1., 0., .3))
    cord = c + Vector((0., 0., .012)) + a * .001
    plume_lines.append([cord, cord + Vector((.005, 0., .003))] +
                       [cord + Vector((.009 + .008 * k, 0., .005 + .004 * k)) for k in range(10)])
    plume_lines.append([c + a * .005 + Vector((0., 0., .012 - .003 * k)) for k in range(50)])
    speck = top + down * .1 + Vector((0., .05, 0.))
    plume_lines.append([speck, speck + Vector((0., 0., -.00005))])

    said, commit = [], oc.select.commit

    def heard(*args, **kw):                                         # (the real operator; what it reports kept to read)
        if kw.get("msg"):
            said.append(kw["msg"])
        return commit(*args, **kw)
    oc.select.commit = heard

    def run(name, lines, **kw):
        """the operator on a curve object of `lines`: the curves it made (world anchors), what it said, and the
        lines as it reads them off the spline object (float points), cut at the tie"""
        ob = flow.curve_object(lines, name)
        bpy.ops.object.select_all(action='DESELECT')
        root, project = shapes._current()
        ob.select_set(True)
        root.select_set(True)
        bpy.context.view_layer.objects.active = root
        before = set(project.items)
        del said[:]
        opts = dict(root_end='TIE', tie=tie.name, join=0., stubs=0., hide_source=False)
        assert bpy.ops.hairmesh.curves_to_shapes(**{**opts, **kw}) == {'FINISHED'}
        project = shapes._current()[1]
        made = [anchors_of(i) for i, it in project.items.items() if i not in before and it.type == 'curve']
        traced = oc.tie_lines([oc.spline_points(ob, sp) for sp in ob.data.splines], tie)
        shapes.delete([i for i in project.items if i not in before and project.items[i].type == 'group'])
        bpy.data.objects.remove(ob)
        return made, said[-1], [l for l in (oc.dedupe(l) for l in traced) if len(l) >= 2]

    def ends_in(curve, line):
        return len(curve) >= len(line) and all((p - q).length < 1e-6 for p, q in zip(curve[-len(line):], line))

    def whole(made, lines):
        """every curve ends in one of the lines exactly, each line once, and no two points of a curve are one"""
        left = list(range(len(lines)))
        for m in made:
            k = next((k for k in left if ends_in(m, lines[k])), None)
            if k is None or min((q - p).length for p, q in zip(m, m[1:])) <= oc.DUP:
                return False
            left.remove(k)
        return not left

    try:
        for name, lines, walls in (("Lock", lock, 'CLOSED'), ("Plume", plume_lines, 'NONE')):
            plain, plain_said, traced = run(name, lines, walls=walls)
            kept, kept_said, _traced = run(name, lines, walls=walls, keep_points=True)
            print(f"keep_points operator, {name}:\n  off: {plain_said}\n  on:  {kept_said}")
            # No line goes either way (Leave Out Stubs 0): the short piece left by the cut stays.
            assert len(plain) == len(kept) == len(traced), (len(plain), len(kept), len(traced))
            assert whole(kept, traced) and not whole(plain, traced)
            for p, k in zip(plain, kept):                               # the same roots and places in the opening
                assert (p[0] - k[0]).length < 1e-9 and on_head(head, k[0])
            assert "Keep Every Traced Point keeps them" in plain_said and "left out at the tie" not in kept_said
            if name == "Lock":
                assert "3 traced points on 2 curves left out at the tie" in plain_said, plain_said
                assert "2 keep a hook" in kept_said and "1 doubled point merged" in kept_said, kept_said
                assert "merged" not in plain_said and "hook," not in plain_said
            else:
                assert "merged" not in kept_said, kept_said             # (the speck's second point is the piece's)
                for said_now in (plain_said, kept_said):                # (a trace on the band is one both ways)
                    assert "1 has a traced point on the tie's band" in said_now, said_now
                    assert "1 piece left out: every point within 0.1 mm" in said_now, said_now
        # Opening Fill: the places in the opening within that share of it (the default 0.7 makes the curves above).
        def spread(made):
            return max((p - c).length for m in made for p in m if abs((p - c).dot(a)) < 1e-6)
        wide, _s, _t = run("Lock", lock, walls='CLOSED', keep_points=True)
        narrow, _s, _t = run("Lock", lock, walls='CLOSED', keep_points=True, fill=.35)
        assert spread(narrow) <= .35 * r + 1e-5 and spread(wide) > spread(narrow) + .001, (spread(narrow), spread(wide))
        # Anchors resamples the splines; with every traced point kept it is not used, and the report says so.
        resampled, said_now, traced = run("Lock", lock, walls='CLOSED', keep_points=True, anchors=6)
        assert whole(resampled, traced) and "Anchors not used" in said_now, said_now
        # Leave Out Stubs still leaves out what it finds (asked for): a short piece goes, and the rest stay whole.
        stubbed, said_now, traced = run("Plume", plume_lines, walls='NONE', keep_points=True, stubs=.8)
        assert len(stubbed) < len(traced) and all(any(ends_in(m, l) for l in traced) for m in stubbed), said_now
        assert "left out" in said_now
    finally:
        oc.select.commit = commit
    # The redo panel: Opening Fill and Keep Every Traced Point only under Hangs From Tie, Anchors greyed out while
    # every point is kept, and a note when Leave Out Stubs would still leave curves out.
    rna = bpy.ops.hairmesh.curves_to_shapes.get_rna_type()

    def drawn(**kw):
        got = []
        props = {k: p.default for k, p in rna.properties.items() if k != "rna_type"}
        stand_in = SimpleNamespace(**{**props, **kw}, layout=Recorder(got))
        stand_in.layout.use_property_split = True
        op.draw(stand_in, bpy.context)
        return got
    names = [n for n, _on in drawn()]
    assert "fill" not in names and "keep_points" not in names and ("anchors", True) in drawn()
    tied = drawn(root_end='TIE')
    assert [n for n, _on in tied if n in ("tie", "fill", "keep_points")] == ["tie", "fill", "keep_points"]
    assert ("anchors", True) in tied and not any(n.startswith("label") for n, _on in tied)
    keeping = drawn(root_end='TIE', keep_points=True)
    assert ("anchors", False) in keeping and ("label: Leave Out Stubs still applies: 0 keeps every curve", True) in keeping
    assert not any(n.startswith("label") for n, _on in drawn(root_end='TIE', keep_points=True, stubs=0.))
    assert ("anchors", True) in drawn(root_end='HIGHER', keep_points=True)
    assert abs(rna.properties["fill"].default - oc.TIE_FILL) < 1e-6 and not rna.properties["keep_points"].default


if __name__ == "__main__":
    head_object, tie_object = scene()
    test_frame(head_object, tie_object)
    test_lines(tie_object)
    test_through(head_object, tie_object)
    test_sparse_exit(head_object, tie_object)
    test_join(head_object, tie_object)
    test_cross_section(head_object, tie_object)
    test_round_head(head_object, tie_object)
    test_group(head_object, tie_object)
    test_collections()
    test_operator(head_object, tie_object)
    test_stubs()
    test_stubs_from_tie(head_object, tie_object)
    test_ends_short(head_object, tie_object)
    test_flick(head_object, tie_object)
    test_follow(head_object, tie_object)
    test_open_edge(head_object, tie_object)
    test_join_bends(head_object, tie_object)
    test_crowded_roots(head_object, tie_object)
    test_relayed_tail(head_object, tie_object)
    test_near_plume(head_object, tie_object)
    test_keep_points(head_object, tie_object)
    test_round_way(head_object, tie_object)
    test_keep_points_operator(head_object, tie_object)
    print("Tie checks passed")
