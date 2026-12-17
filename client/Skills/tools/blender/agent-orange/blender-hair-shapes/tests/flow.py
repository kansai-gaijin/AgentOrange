# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/flow.py."""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import shape_tools as shapes


def panels():
    # Two separate strips with identical topology. Both are flat, one has very little contrast.
    me = bpy.data.meshes.new("Panels")
    me.from_pydata([(x + dx, 0, z) for x in (0., .08)
                    for dx, z in ((0., 0.), (.04, 0.), (.04, .1), (0., .1))], [],
                   [(0, 1, 2, 3), (4, 5, 6, 7)])
    ob = bpy.data.objects.new("Reference", me)
    bpy.context.scene.collection.objects.link(ob)
    uv = me.uv_layers.new()
    for i, corner in enumerate(uv.data):
        corner.uv = (.25 if i < 4 else .75, .5)
    img = bpy.data.images.new("Two colours", width=2, height=1)
    img.pixels[:] = [.05, .04, .08, 1., .05, .74, .08, 1.]
    mat = bpy.data.materials.new("Base")
    mat.use_nodes = True
    mat.node_tree.nodes.new('ShaderNodeTexImage').image = img
    me.materials.append(mat)
    bpy.context.view_layer.update()
    ob.location = (1., 0., 0.)   # not yet evaluated
    return ob


def test_sampling(ref):
    opts = dict(texture=False, step=.002, spacing=.012, include_streaks=False, hair_samples=[0])
    lines, info = shapes.flow_lines(ref, **opts, keep_all=True)
    assert info["faces"] == 1 and info["covered"] > .9 and lines
    assert all(1. <= p.x <= 1.041 for line in lines for p in line)
    assert min(map(len, lines)) > 45
    spaced, _ = shapes.flow_lines(ref, **opts, anchor_gap=.025)
    assert len(lines) == len(spaced)
    for a, b in zip(lines, spaced):
        assert len(b) == 5 and (a[0] - b[0]).length < 1e-6 and (a[-1] - b[-1]).length < 1e-6
    _, both = shapes.flow_lines(ref, **dict(opts, hair_samples=[0, 1]))
    assert both["faces"] == 2
    rejected, short = shapes.flow_lines(ref, **opts, min_length=.2)
    assert not rejected and short["covered"] == 0 and short["why"]
    for bad in ([], [-1], [2]):
        try:
            shapes.flow_lines(ref, **dict(opts, hair_samples=bad))
        except ValueError as e:
            assert "hair face" in str(e)
        else:
            raise AssertionError("Accepted a missing colour sample")


def test_distances():
    flow = shapes._mods()[1]("blender.flow")
    points = [Vector((0, 0, 0)), Vector((0, 1, 0)), Vector((1, 1, 0))]
    dd = flow._distances(points, [(0., .25, 0.), (.75, 1., 0.), (1., 1., 0.)])
    assert list(dd) == [.25, .25, 0.]


def test_active_face(ref):
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = ref
    ref.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    import bmesh
    bm = bmesh.from_edit_mesh(ref.data)
    bm.faces.ensure_lookup_table()
    bm.faces[1].select_set(True)
    bm.faces.active = bm.faces[1]
    bmesh.update_edit_mesh(ref.data)
    opts = dict(mask_source='COLOR', keep_all=True, texture=False, spacing=.012)
    assert bpy.ops.hairmesh.flow_curves(min_length=.2, **opts) == {'CANCELLED'}
    assert ref.mode == 'EDIT'
    assert bpy.ops.hairmesh.flow_curves(**opts) == {'FINISHED'}
    curves = bpy.context.active_object.data.splines
    assert curves and all(len(s.points) > 45 for s in curves)
    assert all(p.co.x > 1.075 for s in curves for p in s.points)


def test_guided(ref):
    field = shapes.flow_field(ref, texture=False, hair_only=False)
    pins = [(1.01, 0., .011), (1.02, .001, .066), (1.03, 0., .082)]
    lines, info = shapes.flow_lines(field, guides=[pins], step=.004)
    assert len(lines) == 1 and info['guided'] and info["covered"] is None
    line = lines[0]
    assert len(line) > 18 and (line[0] - Vector(pins[0])).length < 1e-6
    assert (line[-1] - Vector(pins[-1])).length < 1e-6
    assert min((p - Vector((1.02, 0., .066))).length for p in line) < 1e-6
    assert max(abs(p.y) for p in line) < 1e-6
    # Repeating the trace with the other end first must keep its direction.
    reverse, _ = shapes.flow_lines(field, guides=[pins[::-1]], step=.004)
    assert (reverse[0][0] - line[-1]).length < 1e-6
    auto, info = shapes.flow_lines(field, spacing=.012)
    assert auto and not info.get("guided") and info["covered"] > .9
    for bad in ([pins[0]], [pins[0], pins[0]], [pins[0], (1.06, 0., .05)], [pins[0], (1.09, 0., .05)]):
        try:
            shapes.flow_lines(field, guides=[bad], reach=.005)
        except ValueError as e:
            assert 'Guide 1' in str(e)
        else:
            raise AssertionError("Accepted a missing pin or bridged a gap")
    guide = shapes._mods()[1]('blender.flow').curve_object([line], 'Pins')
    bpy.ops.object.select_all(action='DESELECT')
    guide.select_set(True)
    ref.select_set(True)
    bpy.context.view_layer.objects.active = ref
    result = bpy.ops.hairmesh.flow_curves(guided=True, texture=False, hair_only=False, step=.002)
    assert result == {'FINISHED'} and len(bpy.context.active_object.data.splines[0].points) >= len(line)


def test_conform():
    import numpy as np
    flow = shapes._mods()[1]('blender.flow')
    # Two sloping panels meeting at a ridge above the straight chord.
    xyz = np.array([(x, y, z) for x, z in ((0., 0.), (.01, .004), (.02, 0.)) for y in (0., .01)])
    tri = np.array([(0, 2, 3), (0, 3, 1), (2, 4, 5), (2, 5, 3)])
    field = flow.Field(xyz, tri, np.tile((1., 0., 0.), (6, 1)))
    pins = [(.001, .005, .0004), (.019, .005, .0004)]
    full, soft = [field.guided(pins, .01, 0., .01, weight) for weight in (1., .3)]
    assert len(full) == len(soft) == 3 and full[0] == soft[0] and full[2] == soft[2]
    assert full[1].z > soft[1].z > .0004
    try:
        field.guided(pins, .01, 0., .001, 0.)
    except ValueError as e:
        assert 'Snap Distance' in str(e)
    else:
        raise AssertionError("A relaxed span ignored Snap Distance")


def straight(root, tip, count=9):
    return [Vector(root).lerp(Vector(tip), k / (count - 1)) for k in range(count)]


def length(line):
    return sum((q - p).length for p, q in zip(line, line[1:]))


def root_gaps(lines, closed=False):
    roots = [l[0] for l in lines]
    return [(b - a).length for a, b in zip(roots, roots[1:] + roots[:1] if closed else roots[1:])]


def test_spread_roots():
    """Neighbouring roots that coincide are spread along the root row. Roots with room and all tips stay."""
    oc = shapes._mods()[1]('blender.ops_curves')
    gap = .001
    # A fan from one apex: there is no root row, so the roots spread the way the lines fan out.
    apex = Vector((0., 0., .1))
    fan = [straight(apex, apex + Vector((math.sin(a), 0., -math.cos(a))) * .04)
           for a in (.15 * (i - 4) for i in range(9))]
    out, moved = oc.spread_roots(fan, gap)
    gaps = root_gaps(out)
    assert moved == 8 and out[4] is fan[4]                          # the middle line is where the others part from
    assert min(gaps) > .999 * gap and max(gaps) < 1.2 * gap, gaps
    assert all((b[0] - a[0]).dot(b[-1] - a[-1]) > 0 for a, b in zip(out, out[1:]))   # the order across is kept
    assert all(new[-1] == old[-1] and len(new) == len(old) for old, new in zip(fan, out))
    assert max(abs(length(new) / length(old) - 1) for old, new in zip(fan, out)) < .02
    middle = sum((l[0] for l in out), Vector()) / 9 - apex          # about its own place, across each line's way
    assert abs(middle.x) < 1e-6 and abs(middle.y) < 1e-9 and 0 < middle.z < .0015
    turns = [math.degrees((b - a).angle(c - b)) for l in out for a, b, c in zip(l, l[1:], l[2:])]
    assert max(turns) < 12, max(turns)                              # a bend near the root, no kink
    assert max((new[5] - old[5]).length for old, new in zip(fan, out)) < 1e-9       # the far half has not moved
    # Roots that are apart already: every line comes back as it was given.
    apart = [straight((.004 * k, 0., .1), (.004 * k, 0., .06)) for k in range(8)]
    out, moved = oc.spread_roots(apart, gap)
    assert moved == 0 and all(new is old for old, new in zip(apart, out))
    assert oc.spread_roots(fan, 0.) == (fan, 0)
    # A cluster in the middle of a sheet: five roots in one point, 1.5 mm before the next root. The five need
    # 4 mm, so they push that one along. The least move sets the six 1 mm apart about the middle of their places.
    xs = [0., .004, .008, .012, .012, .012, .012, .012, .0135, .02, .024]
    sheet = [straight((x, 0., .1), (.004 * k, 0., .06)) for k, x in enumerate(xs)]
    out, moved = oc.spread_roots(sheet, gap)
    assert moved == 6 and all(out[k] is sheet[k] for k in (0, 1, 2, 9, 10))
    want = [.00975 + gap * k for k in range(6)]
    assert max(abs(out[3 + k][0].x - x) for k, x in enumerate(want)) < 1e-7
    assert all(abs(l[0].y) < 1e-7 and abs(l[0].z - .1) < 1e-7 for l in out)         # along the row
    assert all(new[-1] == old[-1] for old, new in zip(sheet, out))
    # A closed lock's root row is a ring: two roots in one point part along it, and the rest stay.
    ring = [straight((.01 * math.cos(a), .01 * math.sin(a), .1), (.012 * math.cos(a), .012 * math.sin(a), .06))
            for a in (math.tau * k / 8 for k in range(8))]
    ring[0][0] = ring[7][0].copy()                                  # the pair that closes the ring
    out, moved = oc.spread_roots(ring, gap, True)
    assert moved == 2 and all(out[k] is ring[k] for k in range(1, 7))
    assert min(root_gaps(out, True)) > .999 * gap
    # Each goes half a gap along the chord to its neighbours, which on a ring of eight leaves the circle a little.
    assert all(abs(out[k][0].xy.length - .01) < .5 * gap and abs(out[k][0].z - .1) < 1e-7 for k in (0, 7))
    # A row that doubles back (1.2.113): two lines begin on one point, and the line between them in the order
    # across begins 1.5 mm past it. Neighbours all have their room, but the walls to either side of the middle
    # line have the same root row. The three are set 1 mm apart in a row about the middle of their places.
    xs = [0., .004, .008, .0095, .008, .016, .02]
    folded = [straight((x, 0., .1), (.004 * k, 0., .06)) for k, x in enumerate(xs)]
    assert min(root_gaps(folded)) > 1.4 * gap and (folded[2][0] - folded[4][0]).length == 0
    out, moved = oc.spread_roots(folded, gap)
    assert moved == 3 and all(out[k] is folded[k] for k in (0, 1, 5, 6))
    assert max(abs(out[2 + k][0].x - x) for k, x in enumerate((.0075, .0085, .0095))) < 1e-7
    assert all(abs(l[0].y) < 1e-7 and abs(l[0].z - .1) < 1e-7 for l in out)
    assert all(new[-1] == old[-1] for old, new in zip(folded, out)) and oc.spread_roots(out, gap)[1] == 0
    # Roots two apart in the order that lie apart across the row are no fold: a row that zigzags stays as it is.
    zigzag = [straight((.002 * k, .003 * (k % 2), .1), (.004 * k, 0., .06)) for k in range(7)]
    assert oc.spread_roots(zigzag, gap) == (zigzag, 0)
    # Lines given from code spread the same way.
    again, moved = shapes.spread_roots([[tuple(p) for p in l] for l in sheet], gap)
    assert moved == 6 and all((a[0] - b[0]).length < 1e-7 for a, b in zip(again, oc.spread_roots(sheet, gap)[0]))
    try:
        shapes.spread_roots(sheet, -1.)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted a negative gap")


def converging():
    """a flat triangle whose hair runs from its apex at the top down to its base: every trace up it ends on the apex"""
    import numpy as np
    flow = shapes._mods()[1]('blender.flow')
    apex = (0., 0., .1)
    xyz, tri, rows = [], [], []
    for j in range(13):
        rows.append([len(xyz) + i for i in range(j + 1)])
        xyz += [(.005 * (i - j / 2), 0., .1 - .005 * j) for i in range(j + 1)]
    for a, b in zip(rows, rows[1:]):
        tri += [(a[i], b[i], b[i + 1]) for i in range(len(a))] + [(a[i], b[i + 1], a[i + 1]) for i in range(len(a) - 1)]
    xyz = np.array(xyz)
    axis = xyz - np.array(apex)
    axis[0] = (0., 0., -1.)
    axis /= np.linalg.norm(axis, axis=1)[:, None]
    return flow.Field(xyz, np.array(tri), axis)


def test_converging_group():
    """Traced lines that end on one corner of their region grow hair between every pair once their roots are spread."""
    if bpy.context.object is not None and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.09, location=(0., .2, 0.))
    shapes.project(bpy.context.active_object, "Flow test", attach_head=False)
    field = converging()
    opts = dict(walls="OPEN", segs=2, root_end="HIGHER", spacing=.004, min_length=.01)

    def made(name, **kw):
        info = shapes.flow_group(field, name, **opts, **kw)
        project = shapes._current()[1]
        coords = shapes._mods()[1]('blender.coords')
        roots = [Vector(coords.to_blender(project.items[c].anchors[0].pos)) for c in info["curves"]]
        meshes = [ob for ob in shapes.convert([info["group"]]) if ob.get("hairmesh_group") == name]
        assert len(meshes) == 1 and info["sheets"] == [len(info["curves"])]
        return info, [(b - a).length for a, b in zip(roots, roots[1:])], meshes[0]["hs_roots"]

    info, gaps, edges = made("Shared", root_gap=0.)
    assert info["walls"] >= 8 and "roots_moved" not in info
    shared = sum(g < 1e-5 for g in gaps)
    assert shared >= 4 and edges < 2 * info["walls"]                # lines share the apex, and no hair grows between them
    walls = info["walls"]
    info, gaps, edges = made("Spread")                              # root_gap: a quarter of the spacing
    assert info["walls"] == walls and info["roots_moved"] > shared
    assert min(gaps) > .999 * .001 and edges == 2 * walls, (min(gaps), edges, walls)
    info, gaps, edges = made("Wide", root_gap=.002)
    assert min(gaps) > .999 * .002 and edges == 2 * walls
    try:
        shapes.flow_group(field, "Bad", **opts, root_gap=-.001)
    except ValueError as e:
        assert 'Root gap' in str(e)
    else:
        raise AssertionError("Accepted a negative root gap")
    # A root row that doubles back (1.2.113): seven lines, the third and the fifth from one point, the fourth from
    # 1.5 mm past it. As traced, two of the six walls have the same root row. flow_group sets the three apart.
    flow = shapes._mods()[1]('blender.flow')
    xs = [0., .004, .008, .0095, .008, .016, .02]
    folded = [straight((x, .5, .1), (.004 * k, .5, .06)) for k, x in enumerate(xs)]
    trace = flow.trace
    flow.trace = lambda *a, **kw: ([list(l) for l in folded], {"lines": len(folded)})  # the lines as if traced
    try:
        info, gaps, edges = made("Folded", root_gap=0.)
        assert info["walls"] == 6 and min(gaps) > .0014 and edges == 2 * 6 - 2, (info, gaps, edges)
        info, gaps, edges = made("Unfolded")
        assert info["walls"] == 6 and info["roots_moved"] == 3 and edges == 2 * 6, (info, gaps, edges)
    finally:
        flow.trace = trace
    # Curves to Hair Shapes > Spread Roots does the same for curves drawn from one point.
    apex = Vector((0., 0., .1))
    fan = [straight(apex, apex + Vector((math.sin(a), 0., -math.cos(a))) * .04) for a in (.15 * (i - 4) for i in range(9))]
    coords = shapes._mods()[1]('blender.coords')
    for gap, least, most in ((0., 0., 1e-6), (.001, .000999, .0012)):
        curves = shapes._mods()[1]('blender.flow').curve_object(fan, "Fan")
        bpy.ops.object.select_all(action='DESELECT')
        root, project = shapes._current()
        curves.select_set(True)
        root.select_set(True)
        bpy.context.view_layer.objects.active = root
        before = set(project.items)
        assert bpy.ops.hairmesh.curves_to_shapes(join=0., stubs=0., root_end='HIGHER', spread_roots=gap) == {'FINISHED'}
        project = shapes._current()[1]
        roots = [Vector(coords.to_blender(it.anchors[0].pos)) for i, it in project.items.items()
                 if i not in before and it.type == 'curve']
        gaps = sorted((q - p).length for i, p in enumerate(roots) for q in roots[:i])
        assert len(roots) == 9 and least <= gaps[0] <= most, gaps[:3]


def fan(x, count, tip_x=None, z=.1, length=.06, gap=.001, tip_gap=.008):
    """a sheet's lines in order across: roots `gap` apart from x on, tips tip_gap apart about tip_x"""
    tip_x = x + gap * (count - 1) / 2 if tip_x is None else tip_x
    return [straight((x + gap * i, 0., z), (tip_x + tip_gap * (i - (count - 1) / 2), 0., z - length))
            for i in range(count)]


def test_sheets_in_one_group():
    """Sheets of one group that stand apart, or meet in a point, keep their whole root rows; sheets that lie along
    each other or share an anchor convert as before."""
    _, get = shapes._mods()
    convert = get('core.convert')
    step = .01438                                                   # the loop step of a bust half a metre tall
    assert .04 * step > .0005                                       # root columns of 0.5 mm are under every weld distance

    def made(name, sheets, at, weld=()):
        with shapes.batch():
            group = shapes.group(name, loop_step=step)
            ids = [[shapes.curve(group, [p + Vector((0., 0., at)) for p in line]) for line in lines] for lines in sheets]
            for curves in ids:
                shapes.walls(curves, segs=2, bulge=0.)
        root, project = shapes._current()
        for (sheet, curve), (other, its) in weld:                   # the first anchors of two curves made one
            project.items[ids[other][its]].anchors[0] = project.items[ids[sheet][curve]].anchors[0]
            project.items[ids[other][its]].dirty = True
        if weld:
            get('core.curves').rebuild_dirty(project)
            shapes._commit(root, project)
            root, project = shapes._current()
        ob = next(o for o in shapes.convert([group]) if o.get("hairmesh_group") == name)
        tables = get('blender.meshes').tables(root, project)
        walls = convert.collect(project, group, set(), ['surface'])
        new = convert.buildGroupMesh(project, walls, tables, {'mergeOpts': {}})
        old = convert.buildGroupMesh(project, walls, tables, {'mergeOpts': {'alone': False}})   # every lock together, as before 1.2.108
        same = new.faces == old.faces and len(new.pos) == len(old.pos) and all(
            a.distanceTo(b) == 0 for a, b in zip(new.pos, old.pos))
        quads = all(len(f.vertices) == 4 for f in ob.data.polygons)
        return (len(ob.data.vertices), len(ob.data.polygons), ob["hs_roots"]), quads, same, (len(old.pos), len(old.faces))

    apart = [fan(0., 6), fan(.1, 4), fan(.2, 9)]
    alone = [made(f"Alone {k}", [lines], .3)[0] for k, lines in enumerate(apart)]
    assert alone == [(55, 40, 10), (35, 24, 6), (85, 64, 16)], alone   # five loops: rows x (2 x walls + 1) vertices
    # Three sheets a hand apart: each as it converts alone, two root edges for every wall.
    got, quads, same, before = made("Apart", apart, 0.)
    assert got == (175, 128, 32) and quads and not same, (got, quads, same)
    assert before == (156, 128), before                             # converted together they lost root columns
    # Sheets that meet in a point, as sheets traced off a sculpt do: the second begins on the first's last root, the
    # third on the tip of the first's first line.
    first = fan(0., 6, tip_x=-.03)
    tip = first[0][-1]
    meet = [first, fan(.005, 5, tip_x=.05), fan(tip.x, 4, z=tip.z, tip_x=tip.x - .02)]
    got, quads, same, before = made("Meet", meet, .6)
    assert got == (175, 132, 24) and quads and not same, (got, quads, same)
    # Sheets that lie along each other are sewn as before: the same mesh, vertex for vertex. Vertices, faces and
    # root edges as counted at 1.2.107.
    first = fan(0., 6)
    edge = first[-1]
    seam = [first, [list(edge)] + [[p + Vector((.006 * k, 0., 0.)) for p in edge] for k in (1, 2, 3)]]
    tee = [first, [straight(edge[k], edge[k] + Vector((.03, 0., -.002 * k))) for k in (1, 3, 5, 7)]]
    welded = [fan(0., 6, tip_x=-.03), fan(.005, 5, tip_x=.05)]
    for name, sheets, at, weld, want in (("Seam", seam, .9, (), (79, 64, 10)), ("Tee", tee, 1.2, (), (68, 54, 7)),
                                         ("Welded", welded, 1.5, [((0, 5), (1, 0))], (128, 108, 7))):
        got, quads, same, before = made(name, sheets, at, weld)
        assert got == want and same and before == want[:2], (name, got, same, before)
    # A sheet apart from two that lie along each other: those two as before, the third whole.
    got, quads, same, before = made("Mixed", seam + [fan(.2, 6)], 1.8)
    assert got == (79 + 55, 64 + 40, 10 + 10) and not same, (got, same)
    # Two sheets that meet in two points (1.2.113): the second begins on the first's last root and ends on its last
    # tip, and bows 3 mm away from it between. They lie along no stretch of each other, so each keeps its whole
    # root row. Taken for lying along each other, as before, they lost root columns.
    first = fan(0., 6)
    edge = first[-1]

    def bowed(k):
        root, tip = edge[0] + Vector((.001 * k, 0., 0.)), edge[-1] + Vector((.008 * k, 0., 0.))
        return [root, root.lerp(tip, .5) + Vector((0., .003, 0.)), tip]
    corners = [first, [bowed(k) for k in range(5)]]
    whole = [made(f"Corner {k}", [lines], 2.1 + .3 * k)[0] for k, lines in enumerate(corners)]
    got, quads, same, before = made("Corners", corners, 2.7)
    assert got == tuple(a + b for a, b in zip(*whole)) and got[2] == 2 * (5 + 4) and quads and not same, (got, whole, same)
    assert before[0] < got[0], before                               # built together they lost columns


def by_length(oc, lines, share):
    """the lines Leave Out Stubs took before 1.2.109, when it judged a line by its own length: those shorter than
    `share` of the full length"""
    own = [length(l) for l in lines]
    return [i for i, x in enumerate(own) if x < share * oc.full_length(own)]


def test_stub_ends():
    """Leave Out Stubs judges a line by where it ends among the lines beside its end, not by how long it is."""
    oc = shapes._mods()[1]('blender.ops_curves')
    tip = Vector((0., 0., .1))
    # a) A wedge: 28 roots along a slanted stretch of hairline, lines of 2.5 to 7.6 cm that meet within 1 mm of one
    # tip. Nothing is left out at any share. By their lengths 14 of them went at 0.8, though they reach the tip.
    wedge = [straight((-.012 + .034 * k / 27, 0., .122 + .051 * k / 27),
                      tip + Vector(((7 * k % 11 - 5) * 1e-4, 0., (3 * k % 7 - 3) * 1e-4))) for k in range(28)]
    own = sorted(length(l) for l in wedge)
    assert .024 < own[0] < .026 and .075 < own[-1] < .077
    for share in (.4, .6, .8, .9, .95):
        assert oc.judge_ends(wedge, share) == [''] * 28, share
    assert len(by_length(oc, wedge, .8)) == 14 and by_length(oc, wedge, .4) == []
    # b) The wedge and a long line that ends 35 mm from the tip. Past the tip, or beside it away from every line:
    # it ends off the lock. One that left the lock and came back to its flank, where the lock runs on to its tip,
    # ends short. Either way it goes at 0.8, alone, and by its length it stayed at every share. The 35 mm are
    # under 60 % of the lines' length, so at 0.4 it stays.
    start = wedge[-1][0] + Vector((.002, 0., .002))
    flank = tip + Vector((.0131, 0., .0325))
    for stray, why in ((straight(start, tip + Vector((0., 0., -.035))), 'off'),
                       (straight(start, tip + Vector((.035, 0., 0.))), 'off'),
                       (straight(start, (.05, 0., .148)) + straight((.05, 0., .148), flank)[1:], 'short')):
        lines = wedge + [stray]
        assert length(stray) > .075 and abs((stray[-1] - tip).length - .035) < .001
        for share in (.6, .8):
            assert oc.judge_ends(lines, share) == [''] * 28 + [why], (why, share)
        assert oc.judge_ends(lines, .4) == [''] * 29
        assert oc.leave_out_stubs(lines, .8) == (wedge, 1)
        assert not any(28 in by_length(oc, lines, share) for share in (.4, .6, .8, .9))
    # c) Lines side by side, one of which ends at 60 % of the way: left out at 0.8, kept at 0.4, as by its length.
    side = [straight((.008 * k, 0., .2), (.008 * k, 0., .16 if k == 4 else .1)) for k in range(9)]
    assert oc.judge_ends(side, .8) == [''] * 4 + ['short'] + [''] * 4 and by_length(oc, side, .8) == [4]
    assert oc.judge_ends(side, .4) == [''] * 9 and by_length(oc, side, .4) == []
    # d) An open sheet whose hem slants: 16 lines 8 mm apart, 5 to 13 cm long. Nothing is left out. By their lengths
    # 3 went at 0.6, 7 at 0.8 and 9 at 0.9: the short side of the fringe.
    hem = [straight((.008 * k, 0., .2), (.008 * k, 0., .15 - .08 * k / 15)) for k in range(16)]
    for share in (.4, .6, .8, .9):
        assert oc.judge_ends(hem, share) == [''] * 16, share
    assert [len(by_length(oc, hem, share)) for share in (.4, .6, .8, .9)] == [0, 3, 7, 9]
    # f) Eleven lines of 12 cm that meet in one tip, one of them ending 17 mm before it: 14 % of the lines beside
    # it. It stays at 0.8 and 0.85 and goes at 0.87 and 0.9.
    ring = [(.01 * math.cos(a), .01 * math.sin(a), .22) for a in (math.tau * k / 11 for k in range(11))]
    petal = [straight(p, tip) for p in ring]
    petal[3] = straight(ring[3], tip.lerp(Vector(ring[3]), .017 / length(petal[3])))
    assert abs(length(petal[0]) - .12) < .001 and abs((petal[3][-1] - tip).length - .017) < 1e-6
    for share, why in ((.8, ''), (.85, ''), (.87, 'short'), (.9, 'short')):
        assert oc.judge_ends(petal, share) == [''] * 3 + [why] + [''] * 7, share
    # Two lines are left as they are, and so are lines that agree on no end: fewer than two would stay.
    assert oc.judge_ends(side[3:5], .8) == ['', '']
    steps = [straight((.008 * k, 0., .2), (.008 * k, 0., .16 - .06 * k)) for k in range(3)]
    assert oc.judge_ends(steps, .8) == [''] * 3 and oc.leave_out_stubs(steps, .8) == (steps, 0)
    # Curves to Hair Shapes judges the curves root first, whichever way their splines were drawn.
    coords = shapes._mods()[1]('blender.coords')
    lines = wedge + [straight(start, tip + Vector((.035, 0., 0.)))]
    drawn = [l[::-1] if k % 3 == 0 else l for k, l in enumerate(lines)]
    curves = shapes._mods()[1]('blender.flow').curve_object(drawn, "Wedge")
    bpy.ops.object.select_all(action='DESELECT')
    root, project = shapes._current()
    curves.select_set(True)
    root.select_set(True)
    bpy.context.view_layer.objects.active = root
    before = set(project.items)
    assert bpy.ops.hairmesh.curves_to_shapes(join=0., stubs=.8, root_end='HIGHER') == {'FINISHED'}
    project = shapes._current()[1]
    tips = [Vector(coords.to_blender(it.anchors[-1].pos)) for i, it in project.items.items()
            if i not in before and it.type == 'curve']
    assert len(tips) == 28 and max((p - tip).length for p in tips) < .001


def test_ends_short():
    """flow_group names the lines it keeps that end short of the lines beside them, with the share Leave Out Stubs
    holds against 1 - stubs (1.2.125)."""
    oc = shapes._mods()[1]('blender.ops_curves')
    flow = shapes._mods()[1]('blender.flow')
    coords = shapes._mods()[1]('blender.coords')
    assert oc.ENDS_SHORT == .1 and oc.STUB_BESIDE == .2

    def made(name, lines, stubs, **kw):
        """the group flow_group makes of `lines`, as if traced: its report, and where each of its curves ends"""
        trace = flow.trace
        flow.trace = lambda *a, **k: ([list(l) for l in lines], {"lines": len(lines)})
        try:
            info = shapes.flow_group(None, name, segs=2, root_end="HIGHER", stubs=stubs, root_gap=0., **kw)
        finally:
            flow.trace = trace
        project = shapes._current()[1]
        ends = [Vector(coords.to_blender(project.items[c].anchors[-1].pos)) for c in info["curves"]]
        shapes.delete(info["group"])
        return info, ends

    # a) A closed lock 2 cm across: eight lines of 30 cm that end together, one that ends 30 % short and one that
    # ends 62 % short. The figure is the same whatever stubs is; what changes is which lines are there to list.
    top, full = .45, .30
    lengths = [full] * 10
    lengths[3], lengths[7] = .70 * full, .38 * full
    lock = [straight((.01 * math.cos(a), .01 * math.sin(a), top), (.01 * math.cos(a), .01 * math.sin(a), top - x), 31)
            for a, x in zip((math.tau * k / 10 for k in range(10)), lengths)]
    share = oc.ends_short(lock)
    assert abs(share[3] - .30) < 1e-6 and abs(share[7] - .62) < 1e-6 and max(abs(share[i]) for i in (0, 1, 2, 4, 5, 6, 8, 9)) < 1e-6
    for stubs, gone, listed in ((0., 0, [.30, .62]), (.4, 1, [.30]), (.8, 2, [])):
        info, ends = made("Lock", lock, stubs, walls="CLOSED", spacing=.003)
        assert info.get("stubs", 0) == gone and len(info["curves"]) == 10 - gone, (stubs, info)
        assert sorted(s for _n, s in info["ends_short"]) == listed, (stubs, info["ends_short"])
        for n, s in info["ends_short"]:                             # n: the curve that ends there
            assert abs(ends[n].z - (top - (1 - s) * full)) < 1e-4
        assert [n for n, _s in info["ends_short"]] == sorted(n for n, _s in info["ends_short"])
    # Read off the list: a stubs just over 1 - share leaves that line out, and every line listed with a larger
    # share; one just under it keeps the line.
    for stubs, gone in ((1 - .62 + .01, 1), (1 - .62 - .01, 0), (1 - .30 + .01, 2), (1 - .30 - .01, 1)):
        info, ends = made("Lock", lock, stubs, walls="CLOSED", spacing=.003)
        assert info["stubs"] == gone and len(info["ends_short"]) == 2 - gone, (stubs, info)
    # A line under the floor is not named: one that ends 8 % short of the others (it goes only over 0.92).
    near = [list(l) for l in lock[:3]] + [straight(lock[3][0], lock[3][0] - Vector((0., 0., .92 * full)), 31)] + lock[4:7] + lock[8:]
    assert abs(oc.ends_short(near)[3] - .08) < 1e-6
    for stubs in (0., .8):
        info, ends = made("Near", near, stubs, walls="CLOSED", spacing=.003)
        assert info["ends_short"] == [] and len(info["curves"]) == 9
    # b) A wedge whose 28 lines of 2.5 to 7.6 cm meet within 1 mm of one tip (test_stub_ends a): none ends short.
    tip = Vector((0., 0., .1))
    wedge = [straight((-.012 + .034 * k / 27, 0., .122 + .051 * k / 27),
                      tip + Vector(((7 * k % 11 - 5) * 1e-4, 0., (3 * k % 7 - 3) * 1e-4))) for k in range(28)]
    assert max(oc.ends_short(wedge)) < .03
    # c) A sheet whose hem slants, 16 lines 8 mm apart and 5 to 13 cm long (test_stub_ends d): none is named. Its
    # shortest line, at the sheet's edge, scores 0.096: the two lines beside it end 5 and 11 mm lower. A hem that
    # slants more than a tenth of its lines' length between neighbours is named, and is no stub: SKILL.md says so.
    hem = [straight((.008 * k, 0., .2), (.008 * k, 0., .15 - .08 * k / 15)) for k in range(16)]
    share = oc.ends_short(hem)
    assert max(share) == share[0] and .09 < share[0] < .1, share
    for stubs in (0., .4, .8):
        for name, lines, spacing in (("Wedge", wedge, .003), ("Hem", hem, .008)):
            info, ends = made(name, lines, stubs, walls="OPEN", spacing=spacing)
            assert info["ends_short"] == [] and info.get("stubs", 0) == 0 and len(info["curves"]) == len(lines), (name, stubs, info)
    # The figure is the one judge_ends() goes by: a line goes as a stub exactly when it is over 1 - stubs, and
    # as a stray when the line runs on that far past its lock's end (the figure is negative there). On lines
    # side by side with ends at uneven heights, at 0.8 and over (under 0.8 a sheet's lines are read wider).
    ragged = [straight((.008 * k, 0., .2), (.008 * k, 0., .1 + .004 * (7 * k * k % 11)), 21) for k in range(14)]
    share = oc.ends_short(ragged)
    for stubs, short in ((.8, 2), (.9, 6), (.95, 9)):
        verdict = oc.judge_ends(ragged, stubs)
        assert verdict.count('short') == short and verdict.count('off') == 2, (stubs, verdict)
        assert verdict == ['short' if s > 1 - stubs else 'off' if s < stubs - 1 else '' for s in share], (stubs, verdict, share)
    # Two lines, and guides: nothing to measure, and with guides no key.
    assert oc.ends_short(lock[:2]) == [0., 0.] and made("Two", [lock[0], lock[7]], .8, walls="OPEN", spacing=.003)[0]["ends_short"] == []
    # Curves to Hair Shapes counts them in its report when Leave Out Stubs is on.
    curves = flow.curve_object(lock, "Short ends")
    bpy.ops.object.select_all(action='DESELECT')
    root, project = shapes._current()
    curves.select_set(True)
    root.select_set(True)
    bpy.context.view_layer.objects.active = root
    before = set(project.items)
    assert bpy.ops.hairmesh.curves_to_shapes(walls='CLOSED', join=0., stubs=.4, root_end='HIGHER') == {'FINISHED'}
    project = shapes._current()[1]
    assert sum(1 for i, it in project.items.items() if i not in before and it.type == 'curve') == 9
    bpy.data.objects.remove(curves)


def hooked(x, back=.03, apart=.006, count=1):
    """a line that hangs 10 cm from (x, 0, 0.2), rounds a turn `apart` wide and comes `back` up behind itself"""
    r = apart / 2
    return (straight((x, 0., .2), (x, 0., .1))
            + [Vector((x, r - r * math.cos(a), .1 - r * math.sin(a))) for a in (math.pi * k / 4 for k in range(1, 5))]
            + straight((x, apart, .1), (x, apart, .1 + back), 4)[1:])


def test_turned_back():
    """A line that rounds its lock's tip and runs back along the lock is cut where it turns, and the part up to the
    turn stays. Lines that all hook together are left as they are."""
    oc = shapes._mods()[1]('blender.ops_curves')
    tip = Vector((0., 0., .1))
    wedge = [straight((-.012 + .034 * k / 27, 0., .122 + .051 * k / 27),
                      tip + Vector(((7 * k % 11 - 5) * 1e-4, 0., (3 * k % 7 - 3) * 1e-4))) for k in range(28)]
    turn = tip + Vector((.0005, 0., -.004))                         # 4 mm past the tip
    # a) From beside the wedge's longest line up to the turn, then 2.7 cm back along its shortest lines, to their
    # roots. b) From beside the shortest line to the turn, then 3.5 cm back up along the longest.
    long_way = (straight(wedge[-1][0] + Vector((.002, 0., .002)), turn, 7)
                + straight(turn, wedge[0][0] + Vector((-.002, 0., .001)), 4)[1:])
    short_way = (straight(wedge[0][0] + Vector((-.002, 0., -.002)), turn, 4)
                 + straight(turn, tip + Vector((.0116, 0., .033)), 5)[1:])
    for line, upto, back in ((long_way, .086, .027), (short_way, .0316, .035)):
        lines = wedge + [line]
        assert abs(length(line) - upto - back) < .001 and abs((line[-1] - tip).length - back) < .001
        for share in (.4, .6, .8, .9, .95):
            # As it is, it ends off the lock: beside the roots of the lines it ran back along.
            assert oc.judge_ends(lines, share) == [''] * 28 + ['off'], share
            out, cut = oc.cut_turned_back(lines, share)
            assert cut == 1 and all(new is old for new, old in zip(out, wedge))
            part = out[28]
            assert part[0] == line[0] and (part[-1] - tip).length < .0045 and abs(length(part) - upto) < .004, share
            assert all((p - q).length < 1e-9 for p, q in zip(part[:-1], line))     # its own points, up to the turn
            assert oc.judge_ends(out, share) == [''] * 29, share   # the part kept ends where the lock ends
            assert oc.cut_turned_back(out, share) == (out, 0)
        assert oc.leave_out_stubs(lines, .8) == (wedge, 1)
    assert oc.cut_turned_back(wedge, .8) == (wedge, 0) and oc.cut_turned_back(lines, 0.) == (lines, 0)
    assert oc.cut_turned_back(lines[27:], .8) == (lines[27:], 0)    # two lines are left as they are
    # A line that leaves the lock and comes back to its flank has not turned back along it: left out as a stub.
    start = wedge[-1][0] + Vector((.002, 0., .002))
    stray = straight(start, (.05, 0., .148)) + straight((.05, 0., .148), tip + Vector((.0131, 0., .0325)))[1:]
    assert oc.cut_turned_back(wedge + [stray], .8)[1] == 0 and oc.judge_ends(wedge + [stray], .8)[28] == 'short'
    # c) A flick: twelve lines 4 mm apart that all round the same turn and come 3 cm back up, the two legs 3, 6 or
    # 20 mm apart. They hook together, so none has turned back and none is left out. Among lines that hang
    # straight, the one that hooks is cut at the turn.
    for apart in (.003, .006, .02):
        flick = [hooked(.004 * k, apart=apart) for k in range(12)]
        for share in (.4, .8, .9):
            assert oc.cut_turned_back(flick, share) == (flick, 0), (apart, share)
            assert oc.judge_ends(flick, share) == [''] * 12, (apart, share)
        hang = [straight((.004 * k, 0., .2), (.004 * k, 0., .1)) for k in range(12)]
        one = hang[:5] + [flick[5]] + hang[6:]
        for share in (.4, .8, .9):
            assert oc.judge_ends(one, share) == [''] * 5 + ['off'] + [''] * 6, (apart, share)
            out, cut = oc.cut_turned_back(one, share)
            assert cut == 1 and abs(length(out[5]) - .1) < .0015 + apart and oc.judge_ends(out, share) == [''] * 12
    # d) Two halves of a sheet that run against each other: neither is the lock, and nothing is cut.
    halves = hang[:6] + [l[::-1] for l in hang[6:]]
    assert oc.cut_turned_back(halves, .8) == (halves, 0)
    # Curves to Hair Shapes cuts it too: 29 curves, every one ending at the tip.
    coords = shapes._mods()[1]('blender.coords')
    flow = shapes._mods()[1]('blender.flow')
    lines = wedge + [long_way]
    curves = flow.curve_object([l[::-1] if k % 3 == 0 else l for k, l in enumerate(lines)], "Hooked")
    bpy.ops.object.select_all(action='DESELECT')
    root, project = shapes._current()
    curves.select_set(True)
    root.select_set(True)
    bpy.context.view_layer.objects.active = root
    before = set(project.items)
    assert bpy.ops.hairmesh.curves_to_shapes(join=0., stubs=.8, root_end='HIGHER') == {'FINISHED'}
    project = shapes._current()[1]
    tips = [Vector(coords.to_blender(it.anchors[-1].pos)) for i, it in project.items.items()
            if i not in before and it.type == 'curve']
    assert len(tips) == 29 and max((p - tip).length for p in tips) < .0045
    # flow_group() cuts it before the walls, and reports it. A closed lock with volume: twelve lines of 12 cm from
    # a ring 2 cm across to one tip, and a thirteenth that rounds the tip and comes 4 cm back up the far side.
    ring = [Vector((.01 * math.cos(a), .01 * math.sin(a), .22)) for a in (math.tau * k / 12 for k in range(12))]
    lock = [straight(p, tip + (p - Vector((0., 0., .22))) * .03) for p in ring]
    far = tip + (ring[6] * 1.25 - tip) * (.04 / .12)
    lock.append(straight(ring[0] * 1.15 + Vector((0., .002, 0.)), tip + Vector((0., .0005, -.003)))
                + straight(tip + Vector((0., .0005, -.003)), far, 5)[1:])
    mended = oc.cut_turned_back(lock, .8)[0]
    trace = flow.trace
    try:
        edge, at = {}, {}
        for name, given, share in (("Whole", lock, 0.), ("Cut", lock, .8), ("Mended", mended, 0.)):
            flow.trace = lambda *a, **kw: ([list(l) for l in given], {"lines": len(given)})    # the lines as if traced
            info = shapes.flow_group(None, name, walls="CLOSED", segs=2, root_end="HIGHER", spacing=.003, stubs=share,
                                     root_gap=0.)
            project = shapes._current()[1]
            tips = [Vector(coords.to_blender(project.items[c].anchors[-1].pos)) for c in info["curves"]]
            assert len(tips) == 13 and info["walls"] == 13 and info["sheets"] == [13], info
            assert (info.get("stubs_cut"), info.get("stubs")) == ((1, 0) if share else (None, None)), info
            assert (max((p - tip).length for p in tips) < .004) == (name != "Whole")
            mesh = next(ob for ob in shapes.convert([info["group"]]) if ob.get("hairmesh_group") == name)
            at[name] = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
            edge[name] = max((at[name][a] - at[name][b]).length for a, b in (e.vertices for e in mesh.data.edges))
        # Cut by flow_group, the lock converts to the mesh it has when the line is given cut. Whole, the walls
        # beside the line stretch from the tip back up the lock.
        assert len(at["Cut"]) == len(at["Mended"]) and max((p - q).length for p, q in zip(at["Cut"], at["Mended"])) < 1e-6
        assert edge["Whole"] > 1.5 * edge["Cut"], edge
    finally:
        flow.trace = trace


def flat(name, corners):
    """a flat open mesh in the plane y = 0 with the given (x, z) corners: a piece of scalp, its outline the rim"""
    me = bpy.data.meshes.new(name)
    me.from_pydata([(x, 0., z) for x, z in corners], [], [tuple(range(len(corners)))])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def test_late_starts():
    """Leave Out Stubs leaves out a line that begins in the air part-way down its lock, and two short lines that
    end beside each other only. Hair begins on the scalp: what begins over the cap stays."""
    oc = shapes._mods()[1]('blender.ops_curves')
    cap = flat("Scalp", [(-.1, .2), (.1, .2), (.1, .3), (-.1, .3)])      # the hairline: its lower rim, at z = 0.2
    # b) A leaf-shaped lock that comes out from under the hair above, 15 mm past the rim: twelve lines of 9 cm,
    # narrow where they begin, 16 mm wide half-way down, one tip. Two more begin together on its widest part,
    # 1.5 mm beside it, where the twelve are 4.6 cm along, and end in the tip with them.
    tip = Vector((0., 0., .095))
    ends = [tip + Vector(((7 * k % 11 - 5) * 1e-4, 0., (3 * k % 7 - 3) * 1e-4)) for k in range(14)]
    leaf = [straight((.0005 * (k - 5.5), 0., .185), (.016 * (k - 5.5) / 11, 0., .14), 6)
            + straight((.016 * (k - 5.5) / 11, 0., .14), ends[k], 6)[1:] for k in range(12)]
    late = [straight((.0095 + .0015 * k, 0., .14), ends[12 + k], 6) for k in range(2)]
    lock = leaf[:6] + late[:1] + leaf[6:] + late[1:]
    where = [6, 13]
    assert all(.089 < length(l) < .092 for l in leaf) and all(.044 < length(l) < .048 for l in late)
    free = oc.begins_in_air(lock, cap)
    assert free == [True] * 14
    want = ['late' if k in where else '' for k in range(14)]
    for share in (.6, .8, .9):
        assert oc.judge_ends(lock, share, None, free) == want, share
    assert oc.judge_ends(lock, .8) == [''] * 14                     # no surface given: no beginning is judged
    assert oc.judge_ends(lock, .4, None, free) == [''] * 14         # 4.6 cm is under 60 % of the lines' 9 cm
    assert oc.leave_out_stubs(lock, .8, None, free) == (leaf, 2)
    flow = shapes._mods()[1]('blender.flow')
    assert flow.runs(leaf, oc.order_across(leaf), .003, 2.5) == [oc.order_across(leaf)]     # one sheet
    # d) A lock whose lines all begin past the rim at about the same place stays whole.
    assert oc.begins_in_air(leaf, cap) == [True] * 12 and oc.judge_ends(leaf, .8, None, [True] * 12) == [''] * 12
    # c) The same two lines when they begin over the scalp: hair can root there, however late it begins.
    cheek = flat("Sideburn", [(.004, .12), (.1, .12), (.1, .3), (.004, .3)])
    over = oc.begins_in_air(lock, cheek)
    assert not over[6] and not over[13] and oc.judge_ends(lock, .8, None, over) == [''] * 14
    # A line that begins within 8 mm of the rim lies on the hairline, and a closed surface has no rim.
    near = [straight((.002 * k, 0., .2 - .003 * k), (.002 * k, 0., .1)) for k in range(5)]   # 0 to 12 mm past it
    assert oc.begins_in_air(near, cap) == [False, False, False, True, True]
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.05, location=(0., 0., .3))
    assert oc.begins_in_air(lock, bpy.context.active_object) == [False] * 14
    bpy.data.objects.remove(bpy.context.active_object)
    # a) A wedge on a slanted hairline, its roots on the cap's rim: all stay, though each short line begins
    # beside longer ones that are already on their way. Were they in the air, short lines would go as late.
    wedge = [straight((-.012 + .034 * k / 27, 0., .122 + .051 * k / 27),
                      tip + Vector(((7 * k % 11 - 5) * 1e-4, 0., (3 * k % 7 - 3) * 1e-4))) for k in range(28)]
    slant = flat("Slant", [(-.012, .122), (.022, .173), (.022, .3), (-.012, .3)])
    on_rim = oc.begins_in_air(wedge, slant)
    assert on_rim == [False] * 28
    for share in (.4, .6, .8, .9, .95):
        assert oc.judge_ends(wedge, share, None, on_rim) == [''] * 28, share
    assert 'late' in oc.judge_ends(wedge, .9, None, [True] * 28)
    # e) What the ends say holds with beginnings judged: a line that ends at 60 % of the way goes as short, a
    # slanted hem keeps every line, a stray goes as off.
    side = [straight((.008 * k, 0., .18), (.008 * k, 0., .14 if k == 4 else .08)) for k in range(9)]
    assert oc.begins_in_air(side, cap) == [True] * 9
    assert oc.judge_ends(side, .8, None, [True] * 9) == [''] * 4 + ['short'] + [''] * 4
    hem = [straight((.008 * k, 0., .18), (.008 * k, 0., .13 - .08 * k / 15)) for k in range(16)]
    assert oc.judge_ends(hem, .8, None, [True] * 16) == [''] * 16
    stray = straight(wedge[-1][0] + Vector((.002, 0., .002)), tip + Vector((.035, 0., 0.)))
    assert oc.judge_ends(wedge + [stray], .8, None, [True] * 29)[-1] == 'off'
    # f) Lengths from a shared root (hair through a tie): no beginning is judged.
    assert oc.judge_ends(lock, .8, [.1] * 14, free) == [''] * 14
    # Two short lines that leave a lock at its root row and end beside each other, 14 mm from every other line:
    # each is the other's only line there. Both go, at every share; a pair as long as the lock stays.
    point = [straight((.002 * (k - 5), 0., .2), (.0002 * (k - 5), 0., .15)) for k in range(11)]
    pair = [straight((.011 + .0015 * k, 0., .2), (.026 - .0005 * k, 0., .203 + .0015 * k), 4) for k in range(2)]
    assert all(.049 < length(l) < .052 for l in point) and all(.013 < length(l) < .016 for l in pair)
    for share in (.4, .6, .8, .9):
        assert oc.judge_ends(point + pair, share) == [''] * 11 + ['off'] * 2, share
    ribbon = [straight((.011 + .0015 * k, 0., .2), (.058 - .0005 * k, 0., .21 + .0015 * k)) for k in range(2)]
    assert oc.judge_ends(point + ribbon, .8) == [''] * 13
    # Curves to Hair Shapes judges beginnings against the scene's hair cap, and says how many it left out.
    coords = shapes._mods()[1]('blender.coords')
    root, project = shapes._current()
    bpy.types.Scene.hs_cap = bpy.props.PointerProperty(type=bpy.types.Object)
    try:
        for given, made in ((cap, 12), (None, 14)):
            bpy.context.scene.hs_cap = given
            curves = flow.curve_object(lock, "Leaf")
            bpy.ops.object.select_all(action='DESELECT')
            curves.select_set(True)
            root.select_set(True)
            bpy.context.view_layer.objects.active = root
            before = set(project.items)
            assert bpy.ops.hairmesh.curves_to_shapes(join=0., stubs=.8, root_end='HIGHER') == {'FINISHED'}
            project = shapes._current()[1]
            roots = [Vector(coords.to_blender(it.anchors[0].pos)).z for i, it in project.items.items()
                     if i not in before and it.type == 'curve']
            assert len(roots) == made and (min(roots) > .18) == (given is cap), (given, len(roots), min(roots))
            bpy.data.objects.remove(curves)
    finally:
        bpy.context.scene.hs_cap = None
        del bpy.types.Scene.hs_cap
    # flow_group() judges them against cap=, else placement's cap, else the project's head, and reports them.
    # Ten lines 4 mm apart, hanging from 15 mm past the rim; the last two begin 4.5 cm further down.
    row = [straight((.004 * k, 0., .14 if k >= 8 else .185), (.004 * k, 0., .095)) for k in range(10)]
    me = bpy.data.meshes.new("Strips")
    verts = [(p.x + side, 0., p.z) for l in row for p in l for side in (-.001, .001)]
    me.from_pydata(verts, [], [(18 * i + 2 * k, 18 * i + 2 * k + 1, 18 * i + 2 * k + 3, 18 * i + 2 * k + 2)
                               for i in range(10) for k in range(8)])
    ref = bpy.data.objects.new("Strips", me)
    bpy.context.scene.collection.objects.link(ref)
    bpy.context.view_layer.update()
    opts = dict(walls="OPEN", segs=2, root_end="HIGHER", hair_only=False, texture=False, spacing=.004,
                min_length=.02, stubs=.8, root_gap=0., outside=False)
    for name, kw, judged in (("Cap", dict(cap=cap), True), ("Placed", dict(placement=dict(cap=cap, rise=.02)), True),
                             ("Head", {}, False)):                  # (the test project's head is a closed sphere)
        info = shapes.flow_group(ref, name, **opts, **kw)
        begun_low = sum(x < 6. for x in info["lengths_cm"])        # a strip can get more than one line
        assert info["lines"] >= 10 and begun_low >= 2 and max(info["lengths_cm"]) < 9.1, (name, info)
        assert info["stubs_late"] == info["stubs"] == (begun_low if judged else 0), (name, info)
        assert len(info["curves"]) == info["lines"] - info["stubs"] and info["stubs_short"] == info["stubs_off"] == 0
        # Left out, the rest is one sheet. Kept, the late starters are a sheet of their own beside it.
        assert info["sheets"] == ([len(info["curves"])] if judged else [info["lines"] - begun_low, begun_low]), (name, info)
        shapes.delete(info["group"])


def roof(name, peak, y):
    """a flat cap in the plane at y whose rim rises to a corner at `peak` (x, z), under 45 degrees on both sides"""
    x, z = peak
    me = bpy.data.meshes.new(name)
    me.from_pydata([(x - .1, y, z - .16), (x + .1, y, z - .16), (x + .1, y, z - .1), (x, y, z), (x - .1, y, z - .1)], [],
                   [(0, 1, 2, 3, 4)])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def off(cap, p):
    """how far world point p is from the cap"""
    inv = cap.matrix_world.inverted()
    return (cap.matrix_world @ cap.closest_point_on_mesh(inv @ p)[1] - p).length


def test_placed_roots():
    """Placement takes roots that lie past a cap's rim to the rim, several of them to one corner of it. They are set
    apart again on the cap; roots that kept their room and all tips stay."""
    gap = .001
    # A band combed back from a hairline: the roots 6 mm past the rim and 3 mm over the cap, 1 mm apart in a
    # cluster over the corner and 4 mm apart beside it.
    xs = [-.03 + .004 * k for k in range(6)] + [-.006 + gap * k for k in range(13)] + [.01 + .004 * k for k in range(6)]
    cap = roof("Roof", (0., .3), -.003)
    lines = [straight((x, 0., .306 - abs(x)), (x * 1.5, 0., .25)) for x in xs]
    placed = [shapes.place_flow(l, cap=cap, rise=.003) for l in lines]
    before = root_gaps(placed)
    assert min(root_gaps(lines)) > .999 * gap and sum(g < .1 * gap for g in before) >= 4, before
    assert max(off(cap, l[0]) for l in placed) < 1e-6
    out, moved = shapes.spread_placed(placed, gap, cap=cap)
    after = root_gaps(out)
    assert min(after) > .95 * gap and 4 < moved < len(lines), (min(after), moved)
    assert max(off(cap, l[0]) for l in out) < 1e-6                  # still on the cap
    assert all(new[-1] == old[-1] and len(new) == len(old) for old, new in zip(placed, out))
    room = [k for k in range(len(xs)) if all(g > 2 * gap for g in before[max(k - 1, 0):k + 1])]
    assert len(room) == 12 and all(out[k] == placed[k] for k in room)  # roots with room: their lines as given
    assert all((b[0] - a[0]).x > 0 for a, b in zip(out, out[1:]))  # the order across is kept
    assert shapes.spread_placed(out, gap, cap=cap)[1] == 0          # a second time nothing moves
    # A row that runs on past the end of the cap: its last roots all land on the cap's corner, and are set apart
    # back along the rim from it.
    me = bpy.data.meshes.new("Square")
    me.from_pydata([(-.05, -.05, .5), (.05, -.05, .5), (.05, .05, .5), (-.05, .05, .5)], [], [(0, 1, 2, 3)])
    square = bpy.data.objects.new("Square", me)
    bpy.context.scene.collection.objects.link(square)
    bpy.context.view_layer.update()
    lines = [[Vector((.04 + gap * i, .055, .504)), Vector((.04 + gap * i, .03, .51)), Vector((.04 + .003 * i, -.02, .51))]
             for i in range(24)]
    placed = [shapes.place_flow(l, cap=square, rise=.003) for l in lines]
    assert sum(g < 1e-6 for g in root_gaps(placed)) == 13
    out, moved = shapes.spread_placed(placed, gap, cap=square)
    assert min(root_gaps(out)) > .95 * gap and max(off(square, l[0]) for l in out) < 1e-6
    assert (out[-1][0] - Vector((.05, .05, .5))).length < 1e-6 and all(new[-1] == old[-1] for old, new in zip(placed, out))
    try:
        shapes.spread_placed(out, -1., cap=square)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted a negative gap")
    # flow_group does it after placement=: lines traced to one apex, 6 mm past the corner of a cap.
    field = converging()
    cap = roof("Peak", (0., .094), -.003)
    info = shapes.flow_group(field, "Placed", walls="OPEN", segs=2, root_end="HIGHER", spacing=.004, min_length=.01,
                             placement=dict(cap=cap, rise=.003))
    project = shapes._current()[1]
    coords = shapes._mods()[1]('blender.coords')
    roots = [Vector(coords.to_blender(project.items[c].anchors[0].pos)) for c in info["curves"]]
    gaps = [(b - a).length for a, b in zip(roots, roots[1:])]
    assert info["sheets"] == [len(roots)] and info["roots_moved"] > 4 and info["roots_moved_placed"] > 4, info
    assert min(gaps) > .95 * gap and max(off(cap, p) for p in roots) < 1e-6, (min(gaps), max(off(cap, p) for p in roots))
    mesh = next(ob for ob in shapes.convert([info["group"]]) if ob.get("hairmesh_group") == "Placed")
    assert mesh["hs_roots"] == 2 * info["walls"], (mesh["hs_roots"], info["walls"])
    off_info = shapes.flow_group(field, "Unspread", walls="OPEN", segs=2, root_end="HIGHER", spacing=.004,
                                 min_length=.01, root_gap=0., placement=dict(cap=cap, rise=.003))
    assert "roots_moved_placed" not in off_info


if __name__ == "__main__":
    reference = panels()
    test_sampling(reference)
    test_distances()
    test_active_face(reference)
    test_guided(reference)
    test_conform()
    test_spread_roots()
    test_converging_group()
    test_sheets_in_one_group()
    test_stub_ends()
    test_turned_back()
    test_ends_short()
    test_late_starts()
    test_placed_roots()
    print("Flow checks passed")
