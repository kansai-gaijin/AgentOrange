# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/through.py.

Check Through Head and the Root Rise that keeps a stroke out of the head (1.2.114), on a made-up head: a ball with
an ear, a slab that stands 2 mm off the scalp and 14 mm out. The hair cap is the ball alone, 0.3 mm off it, so
measured from the cap the ear does not exist. The reference is a ball 1 cm bigger: hair 1 cm thick, inside the ear
where the two meet."""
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
HAIR = .10
EAR_X = (HEAD + .002, HEAD + .014)   # the slab: this far out,
EAR_Y = .005                         # this far to either side of y = 0,
EAR_Z = (1.50, 1.53)                 # and between these heights
RISE = .004


def ball(name, radius, ear=False):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=radius, matrix=Matrix.Translation(CENTRE))
    if ear:
        size = (EAR_X[1] - EAR_X[0], 2 * EAR_Y, EAR_Z[1] - EAR_Z[0])
        middle = (sum(EAR_X) / 2, 0., sum(EAR_Z) / 2)
        bmesh.ops.create_cube(bm, size=1., matrix=Matrix.Translation(middle) @ Matrix.Diagonal((*size, 1.)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def rays(y, top=2.2, bottom=-.1, count=60):
    """rays onto the reference along a line up the side of the head at depth y, root first: from under the ear, up
    behind it and over the top"""
    out = []
    reach = math.sqrt(HAIR * HAIR - y * y)
    for k in range(count):
        angle = bottom + (top - bottom) * k / (count - 1)
        n = Vector((reach * math.cos(angle), y, reach * math.sin(angle))).normalized()
        out.append((CENTRE + n * .4, -n))
    return out


def at(radius, angle, y=0.):
    """the point this far from the head's middle, at depth y, this angle up from level"""
    reach = math.sqrt(radius * radius - y * y)
    return CENTRE + Vector((reach * math.cos(angle), y, reach * math.sin(angle)))


def in_ear(p):
    return EAR_X[0] < p.x < EAR_X[1] and abs(p.y) < EAR_Y and EAR_Z[0] < p.z < EAR_Z[1]


def length(line):
    return sum((b - a).length for a, b in zip(line, line[1:]))


def made(name, lines, walls=True, segs=3):
    with shapes.batch():
        gid = shapes.group(name)
        ids = [shapes.curve(gid, line) for line in lines]
        if walls and len(ids) > 1:
            shapes.walls(ids, segs=segs, bulge=0.)
    return ids


def test_check(head):
    """Check Through Head on curves put there by hand."""
    # A line up behind the ear at the reference's height runs through the ear for the ear's 3 cm.
    up = [CENTRE + Vector((HAIR * math.cos(a), 0., HAIR * math.sin(a))) for a in (x * .01 for x in range(-10, 60))]
    root = CENTRE + Vector((CAP * math.cos(-.1), 0., CAP * math.sin(-.1)))
    ids = made("Through", [[root] + up[1:]], walls=False)
    got = shapes.through_head(["Through"])["Through"]
    assert got["curves"] == 1 and got["walls"] == 0 and not got["rest"], got
    assert len(got["through"]) == 1, got
    hit = got["through"][0]
    assert hit["curve"] == ids[0] and hit["index"] == 0
    assert abs(hit["length"] - .0305) < .002 and abs(hit["to"] - hit["from"] - hit["length"]) < 1e-9, hit
    assert .0035 < hit["deepest"] <= .0061 and in_ear(Vector(hit["where"])), hit   # (the slab is 12 mm thick, and 10 wide)
    assert .018 < hit["from"] < .023, hit                              # 1 cm out from the root, then 1 cm up to the ear
    # Hair that lies on the skin is not through it: 0.2 mm under the scalp counts only when asked for.
    skin = [at(HEAD - .0003, .02 * k, .03) for k in range(30)]      # (the ball's faces lie up to 0.1 mm inside it)
    made("On skin", [skin], walls=False)
    assert not shapes.through_head(["On skin"])["On skin"]["through"]
    deep = shapes.through_head(["On skin"], deep=0.)["On skin"]["through"]
    assert deep and .0001 < max(s["deepest"] for s in deep) < .0003, deep
    # A root lies at the cap: the first 2 mm are not judged, however deep, and what goes on under the skin is.
    start = [at(HEAD - .001 + .003 * min(k, 3), .008 * k, -.03) for k in range(40)]   # out of the skin 1 mm along
    made("Rooted", [start], walls=False)
    assert not shapes.through_head(["Rooted"])["Rooted"]["through"]
    assert shapes.through_head(["Rooted"], root=0.)["Rooted"]["through"]
    # A lock that hangs clear and then runs into the head is Rest On Body's: listed apart.
    made("Hanging", [[Vector((.2 - .01 * k, -.01, 1.46)) for k in range(18)]], walls=False)
    got = shapes.through_head(["Hanging"])["Hanging"]
    assert got["rest"] and not got["through"], got
    # Every group that holds curves, each by itself, when none is named.
    everything = shapes.through_head()
    assert set(everything) == {"Through", "On skin", "Rooted", "Hanging"}
    assert [bool(v["through"]) for v in everything.values()] == [True, False, False, False]
    for bad in (dict(deep=-1.), dict(root=-1.)):
        try:
            shapes.through_head(**bad)
        except ValueError:
            continue
        raise AssertionError(f"Accepted {bad}")
    return ids


def test_rest(head):
    """Rest On Body leaves hair that lies on the head from its root where it is, also inside an ear: a curve that
    goes into the ear's near face no deeper than the clearance, having never stood clear of the skin before."""
    line = []
    for k in range(40):
        angle = -.1 + .011 * k
        z = CENTRE.z + HAIR * math.sin(angle)
        if z < EAR_Z[0] - .0005:
            r = CAP                                                 # on the cap, under the ear's lower edge
        elif z < EAR_Z[1]:
            r = None                                                # 0.8 mm inside the ear's near face
        else:
            r = CAP + min(.012, (z - EAR_Z[1]) * 2.)                # past the ear: away from the head
        p = CENTRE + Vector((r * math.cos(angle), 0., r * math.sin(angle))) if r else Vector((EAR_X[0] + .0008, 0., z))
        line.append(p)
    ids = made("In the ear", [line], walls=False)
    found = shapes.through_head(["In the ear"])["In the ear"]
    assert found["through"] and not found["rest"], found
    assert abs(max(s["deepest"] for s in found["through"]) - .0008) < .0002, found
    before = shapes.through_head(["In the ear"], deep=0.)["In the ear"]
    info = shapes.rest(["In the ear"], body=head, clearance=.002)
    assert info["curves"] == 1 and info["moved"] == 0 and info["added"] == 0, info
    assert shapes.through_head(["In the ear"], deep=0.)["In the ear"] == before
    return ids


def test_strokes(head, cap, ref):
    """reference_path() and place_flow(): a stroke its Root Rise takes through the ear stays down until it is past."""
    get = shapes._mods()[1]
    behind, beside = rays(0.), rays(.008)
    plain = shapes.reference_path(ref, behind, rise=RISE, cap=cap, clear_head=False)
    assert any(in_ear(p) for p in plain)                             # as before 1.2.114: up through the ear
    log = []
    clear = shapes.reference_path(ref, behind, rise=RISE, cap=cap, report=log)
    assert len(clear) == len(plain) and len(log) == 1
    did = log[0]
    assert did["asked"] == RISE and .04 < did["rise"] < .5 * length(plain), did
    assert did["through"] > .003 and did["left"] == 0., did
    assert (clear[0] - plain[0]).length < 1e-6 and (clear[-1] - plain[-1]).length < 1e-6   # the root and the tip stay
    assert not any(in_ear(p) for p in clear)
    made("Plain", [plain], walls=False)
    made("Clear", [clear], walls=False)
    got = shapes.through_head(["Plain", "Clear"], deep=0.)
    assert got["Plain"]["through"] and not got["Plain"]["rest"]
    assert not got["Clear"]["through"] and not got["Clear"]["rest"], got["Clear"]
    # A stroke beside the ear is clear: exactly as without the check, and its report says so.
    log = []
    assert shapes.reference_path(ref, beside, rise=RISE, cap=cap, report=log) == \
        shapes.reference_path(ref, beside, rise=RISE, cap=cap, clear_head=False)
    assert log == [{"asked": RISE, "rise": RISE, "through": 0., "left": 0.}], log
    # With no Root Rise nothing is judged, and measured from the head the ear holds the stroke by itself.
    assert shapes.reference_path(ref, behind, cap=cap) == shapes.reference_path(ref, behind, cap=cap, clear_head=False)
    # A stroke too short for a rise that would pass the ear (half its length at most) is placed as asked.
    short, log = rays(0., top=.5, count=24), []
    assert length(shapes.reference_path(ref, short, rise=RISE, cap=cap, clear_head=False)) < .07
    assert shapes.reference_path(ref, short, rise=RISE, cap=cap, report=log) == \
        shapes.reference_path(ref, short, rise=RISE, cap=cap, clear_head=False)
    assert log[0]["rise"] == RISE and log[0]["left"] > .003 and log[0]["left"] == log[0]["through"], log
    # place_flow(): the same on a line that is placed already (depth 0 moves it only where it must).
    log = []
    again = shapes.place_flow(plain, cap=cap, rise=RISE, report=log)
    assert log[0]["rise"] > .04 and log[0]["left"] == 0. and not any(in_ear(p) for p in again)
    assert max((a - b).length for a, b in zip(shapes.place_flow(plain, cap=cap, rise=RISE, clear_head=False), plain)) < 1e-4
    core = get('core.freehand')
    # The search itself: the least rise that clears, a tenth more, and the stroke as asked when none does.
    place, through = (lambda r: r), (lambda r: max(0., 1. - r / 20.))
    pts, used, left, found = core.clearedRise(place, through, 4., 100.)
    assert 20. <= used <= 20. * core.RISE_SPARE * 1.05 and left == 0. and abs(found - .8) < 1e-9 and pts == used
    assert core.clearedRise(place, through, 4., 10.) == (4., 4., found, found)
    assert core.clearedRise(place, through, 4., 100., lies=.9) == (4., 4., 0., found)
    return plain, clear


def test_sheet(head, cap, ref):
    """place_sheet(): the wall beside a stroke that stays down is kept out of the ear too."""
    lines = [shapes.reference_path(ref, rays(y), rise=RISE, cap=cap, clear_head=False) for y in (0., .008, .016)]
    alone = [shapes.place_flow(line, cap=cap, rise=RISE) for line in lines]
    assert alone[1] == shapes.place_flow(lines[1], cap=cap, rise=RISE, clear_head=False)   # clear by itself
    made("Alone", alone)
    got = shapes.through_head(["Alone"])["Alone"]
    assert got["walls"] == 2 and not [s for s in got["through"] if "curve" in s]
    walls = [s for s in got["through"] if "wall" in s]
    assert walls and {s["index"] for s in walls} == {(0, 1)}, got      # the wall from the stroke that stays down
    sheet, info = shapes.place_sheet(lines, cap=cap, rise=RISE)
    assert info["rises"] == 2 and info["rises_walls"] == 1 and info["through"] == 0 and info["walls_through"] == 0, info
    rises = [d["rise"] for d in info["lines"]]
    assert rises[0] > .04 and RISE < rises[1] <= rises[0] and rises[2] == RISE, rises
    assert info["lines"][1].get("wall") and not info["lines"][0].get("wall")
    assert abs(info["rise_max"] - rises[0]) < 1e-9 and .005 < info["moved_max"] < .012, info
    assert sheet[2] == alone[2]                                      # the stroke two along: as it always was
    made("Sheet", sheet)
    got = shapes.through_head(["Sheet"], deep=0.)["Sheet"]
    assert got["curves"] == 3 and got["walls"] == 2 and not got["through"] and not got["rest"], got
    # A sheet with no stroke through the head comes out exactly as place_flow() gives it.
    clear = [shapes.reference_path(ref, rays(y), rise=RISE, cap=cap, clear_head=False) for y in (.008, .016, .024)]
    same, info = shapes.place_sheet(clear, cap=cap, rise=RISE)
    assert same == [shapes.place_flow(line, cap=cap, rise=RISE, clear_head=False) for line in clear]
    assert info["rises"] == 0 and info["rise_max"] == 0. and info["through"] == 0, info
    off, info = shapes.place_sheet(lines, cap=cap, rise=RISE, clear_head=False)
    assert off == [shapes.place_flow(line, cap=cap, rise=RISE, clear_head=False) for line in lines] and not info["lines"]
    try:
        shapes.place_sheet(lines, cap=cap, height=.1)
    except TypeError:
        pass
    else:
        raise AssertionError("Accepted a setting place_flow() does not have")


def test_draw(head, cap, ref):
    """The Freehand stroke with Project On Reference, as the Draw page makes it (its non-modal form): Stay Out Of
    Head gives the stroke behind the ear a longer Root Rise, and says so."""
    get = shapes._mods()[1]
    coords, pick, V3 = get('blender.coords'), get('blender.pick'), get('core.vec3').V3
    root, project = shapes._current()
    under = pick.reference_under(project, root, cap)
    inv = root.matrix_world.inverted()
    on_ref = shapes.reference_path(ref, rays(0., count=120), cap=cap)   # no depth, no rise: the reference's surface
    pts = [V3(*coords.from_blender(*(inv @ p))) for p in on_ref]
    normals, gaps = zip(*(under(p) for p in pts))
    stroke = json.dumps({'pts': [[p.x, p.y, p.z] for p in pts], 'normals': [[n.x, n.y, n.z] for n in normals],
                         'gaps': list(gaps)})
    hm = bpy.context.scene.hairmesh
    hm.draw_distance, hm.draw_deeper, hm.draw_rise = 0., 0., 100. * RISE / project.S.scale
    bpy.context.view_layer.objects.active = root
    for mode in ('ALL', 'TOLERANCE'):
        for on in (False, True):
            name = f"Drawn {mode} {on}"
            gid = shapes.group(name)
            hm.draw_simplify_mode, hm.draw_clear_head = mode, on
            assert bpy.ops.hairmesh.draw_curve(stroke_json=stroke, group=gid) == {'FINISHED'}
            got = shapes.through_head([name], deep=0.)[name]
            assert got["curves"] == 1 and bool(got["through"]) == (not on) and not got["rest"], (name, got)
    hm.draw_clear_head = True


def test_operator(ids):
    """Check Through Head on the Hair Shapes selection, as the menu runs it: the curves found are selected."""
    get = shapes._mods()[1]
    select, Selection = get('blender.select'), get('core.selection').Selection
    root, project = shapes._current()
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = root
    hm = bpy.context.scene.hairmesh
    items = {i.name: i.id for i in project.groups()}
    select.store(hm, Selection([items["On skin"]], []))
    assert bpy.ops.hairmesh.through_head() == {'FINISHED'}
    assert select.current(bpy.context)[2].items == [items["On skin"]]    # nothing found: the selection stays
    assert bpy.ops.hairmesh.through_head(head="Missing") == {'CANCELLED'}
    select.store(hm, Selection([items["Through"]], []))
    assert bpy.ops.hairmesh.through_head() == {'FINISHED'}
    assert select.current(bpy.context)[2].items == ids
    select.store(hm, Selection([], []))                              # nothing selected: every curve
    assert bpy.ops.hairmesh.through_head() == {'FINISHED'}
    found = select.current(bpy.context)[2].items
    assert ids[0] in found and len(found) > 1


if __name__ == "__main__":
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    head, cap, ref = ball("Head", HEAD, ear=True), ball("Cap", CAP), ball("Reference", HAIR)
    bpy.context.view_layer.update()
    shapes.project(head, "Through test")
    through = test_check(head)
    test_operator(through)
    test_rest(head)
    test_strokes(head, cap, ref)
    test_sheet(head, cap, ref)
    test_draw(head, cap, ref)
    print("Through checks passed")
