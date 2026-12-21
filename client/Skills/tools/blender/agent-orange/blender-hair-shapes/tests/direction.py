# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/direction.py.

report()'s `backwards` (1.2.175): a strand is measured along the one lock it lies along, not against the nearest root of
any lock of its section. Made-up sections where hair ends at other locks' roots (locks gathered into a tie where braid
strands start, short hair in close root rows, a strip that runs on into the next), a fan whose loops meet at a shared
tip, baby hair, sections with no lock, and real reversals: imported copies with every strand or some strands turned
round, and a bake turned round. Every judged strand turned round must count as backwards."""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import hair_shapes as hs

PLAIN = dict(guides=6, points=24, children=0, trim=0, noise=0, frizz=0, clump=0)


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def strands_of(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg).data
    pos = ev.attributes["position"].data
    mw = ob.evaluated_get(dg).matrix_world
    return [[mw @ pos[i].vector for i in range(c.first_point_index, c.first_point_index + c.points_length)]
            for c in ev.curves]


def plain(name, curves):
    """imported strands: a curves object with no modifier and no source, its points as given (world)"""
    hc = bpy.data.hair_curves.new(name)
    hc.add_curves([len(c) for c in curves])
    hc.attributes["position"].data.foreach_set("vector", [x for c in curves for p in c for x in p])
    ob = bpy.data.objects.new(name, hc)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def old_backwards(collection, curves):
    """1.2.174's rule, to show what each test is about: the tip nearer any root of the section than the root is"""
    starts = []
    for s in bpy.data.collections[collection].all_objects:
        if s.type == "CURVE":
            starts += [s.matrix_world @ Vector(sp.points[0].co[:3]) for sp in s.data.splines]
        elif s.type == "MESH" and "crease_edge" in s.data.attributes:
            cr = s.data.attributes["crease_edge"].data
            starts += [s.matrix_world @ s.data.vertices[v].co for e in s.data.edges if cr[e.index].value > .5
                       for v in e.vertices]
    kd = KDTree(len(starts))
    for i, p in enumerate(starts):
        kd.insert(p, i)
    kd.balance()
    return sum(kd.find(c[-1])[2] < kd.find(c[0])[2] for c in curves)


def both_ways(section, hair, expect_all=True):
    """the hair as grown runs forwards; an imported copy of it turned round runs backwards, strand for strand"""
    forward = hs.report([hair])[hair.name]
    assert forward["backwards"] == 0, forward
    if expect_all:
        assert forward["direction_checked"] == forward["checked"] and "direction_unjudged" not in forward, forward
    curves = strands_of(hair)
    copy = plain(f"{hair.name} imported", curves)
    turned = plain(f"{hair.name} turned", [c[::-1] for c in curves])
    got = hs.report([copy, turned], shapes=section)
    assert got[copy.name]["backwards"] == 0, got
    assert got[turned.name]["backwards"] == got[turned.name]["direction_checked"] == forward["direction_checked"], got
    return forward, curves


def test_gathered():
    """Six locks from the crown gathered into a tie; three braid strands start on the scalp 1 mm from where they meet
    (the selftest's pigtail: up to 1.2.174, 32 of its 3,227 strands counted backwards there)."""
    fresh()
    tie = Vector((0., .06, -.04))
    for i in range(6):
        x = -.03 + .012 * i
        hs.lock(f"Lock{i}", [(x, 0., .1), (x * .5, .03, .03), tie], (.004, .003, .001), collection="Gathered")
    for k in range(3):
        start = tie + Vector((.001 * (k - 1), .001, -.0005))
        hs.lock(f"Strand{k}", [start, start + Vector((.004 * (k - 1), .02, -.08)), start + Vector((.006 * (k - 1), .02, -.16))],
                (.003, .003, .002), collection="Gathered")
    hair = hs.hair("Gathered hair", collection="Gathered", **PLAIN)
    forward, curves = both_ways("Gathered", hair)
    old = old_backwards("Gathered", curves)
    assert old > 0, old
    print(f"gathered: {len(curves)} strands, 1.2.174 counted {old} backwards, now {forward['backwards']}")


def test_close_rows():
    """Short nape hair in shingled rows: three rows of 15 mm locks 3 mm apart, 3 mm thick at the root, each row
    rooted 0.5 mm past the tips of the row above. Every tip lies beside the next row's roots."""
    fresh()
    for row in range(3):
        top, y = -.0155 * row, .002 * row
        for j in range(12):
            x = -.0165 + .003 * j
            hs.lock(f"Nape{row}_{j}", [(x, y, top), (x, y + .001, top - .0075), (x, y + .002, top - .015)],
                    (.003, .0022, .0015), collection="Nape")
    hair = hs.hair("Nape hair", collection="Nape", **PLAIN)
    forward, curves = both_ways("Nape", hair)
    old = old_backwards("Nape", curves)
    assert old > 0, old
    print(f"close rows: {len(curves)} strands, 1.2.174 counted {old} backwards, now {forward['backwards']}")


def test_strips():
    """Mesh locks: a strip that ends 1 mm above the root row of the next strip, as a section. Their strands root on the
    root vertices, so 1.2.174 did not miscount them; measured along the strips, a reversed copy is found whole."""
    fresh()
    xs = [-.02 + .01 * k for k in range(5)]
    hs.strip("Upper", [(x, 0., 0.) for x in xs], [(x, .005, -.05) for x in xs], rows=10, collection="Strips")
    hs.strip("Lower", [(x, .005, -.051) for x in xs], [(x, .01, -.1) for x in xs], rows=10, collection="Strips")
    hair = hs.hair("Strip hair", collection="Strips", **PLAIN)
    forward, curves = both_ways("Strips", hair)
    old = old_backwards("Strips", curves)
    print(f"strips: {len(curves)} strands, 1.2.174 counted {old} backwards, now {forward['backwards']}")


def test_fan():
    """A converted lock whose columns meet at one shared tip (a fan into a tie): measured along its loops (hs_row), the
    shared tip is no shortcut back up a long column that hooks round to it."""
    fresh()
    tip = Vector((0., 0., -.03))
    half = [[(-.04, -0.), (-.06, -.04), (-.05, -.09), (-.006, -.034)],        # the long column: down, then back up
            [(-.02, 0.), (-.02, -.01), (-.015, -.02), (-.008, -.027)]]
    middle = [(0., -.0075 * k) for k in range(4)]
    cols = [[Vector((x, 0., z)) for x, z in c] for c in half + [middle] + [[(-x, z) for x, z in c] for c in half[::-1]]]
    verts = [p for c in cols for p in c] + [tip]
    t = len(verts) - 1
    faces = [(j * 4 + k, j * 4 + k + 1, (j + 1) * 4 + k + 1, (j + 1) * 4 + k) for j in range(4) for k in range(3)]
    faces += [(j * 4 + 3, t, (j + 1) * 4 + 3) for j in range(4)]
    me = bpy.data.meshes.new("Fan")
    me.from_pydata([tuple(v) for v in verts], [], faces)
    crease = me.attributes.new("crease_edge", "FLOAT", "EDGE")
    for e in me.edges:
        crease.data[e.index].value = float(all(v % 4 == 0 and v < t for v in e.vertices))
    row = me.attributes.new("hs_row", "FLOAT", "POINT")
    row.data.foreach_set("value", [float(i % 4 + 1) for i in range(t)] + [5.])
    coll = bpy.data.collections.new("Fan")
    bpy.context.scene.collection.children.link(coll)
    coll.objects.link(bpy.data.objects.new("Fan", me))
    dg = bpy.context.evaluated_depsgraph_get()
    own = sum((b - a).length for a, b in zip(cols[0], cols[0][1:]))
    piece = [cols[0][2].lerp(cols[0][3], f / 6) for f in range(7)]   # up the hook, root first: the way the lock runs
    paths = hs._LockPaths(coll, dg)
    kd, s, _t, _r = paths.locks[0]
    assert abs(s[kd.find(cols[0][3])[1]] - own) < 1e-6, (s[kd.find(cols[0][3])[1]], own)
    assert paths.judge(piece) is False and paths.judge(piece[::-1]) is True
    me.attributes.remove(me.attributes["hs_row"])                    # by the shortest way the tip is a shortcut
    shortcut = hs._LockPaths(coll, dg)
    kd, s, _t, _r = shortcut.locks[0]
    short = s[kd.find(cols[0][3])[1]]
    assert short < own - .05 and shortcut.judge(piece) is True, (short, own)
    print(f"fan: the long column's last vertex {own * 1000:.1f} mm along its loops, {short * 1000:.1f} mm by the "
          "shortest way, which would turn the hook round")


def head_and_cap():
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.1, segments=32, ring_count=16)
    head = bpy.context.active_object
    head.name = "Head"
    sph = lambda th, ph, r=.1: Vector((r * math.sin(th) * math.cos(ph), r * math.sin(th) * math.sin(ph), r * math.cos(th)))
    ring = [sph(.45 + 1.45 * (.5 + .5 * math.sin(a)), a) for a in (k * 2 * math.pi / 48 for k in range(48))]
    return head, hs.hair_cap(head, ring), ring, sph


def test_baby_hair():
    """Baby hair along the back hairline, under a nape section swept up from that hairline. Baby hair grows from no
    lock: its direction is untested, and said so, also for its bake. An untagged copy (baby hair from an older file)
    is judged only where it lies along a lock and gets past the lock's root zone."""
    fresh()
    head, cap, ring, sph = head_and_cap()
    for i in range(9):
        ph = math.pi / 2 - .4 + .1 * i
        th = .45 + 1.45 * (.5 + .5 * math.sin(ph)) - .03            # just inside the hairline at the nape
        hs.lock(f"Up{i}", [sph(th, ph, .0985), sph(th - .4, ph, .105), sph(th - .8, ph, .108)], (.006, .005, .002),
                collection="Swept up")
    baby = hs.baby_hair("Baby", head, ring[:25], cap=cap)
    got = hs.report([baby], head, shapes="Swept up", cap=cap)[baby.name]
    assert got["strands"] > 100 and got["backwards"] is None and got["direction_checked"] == 0, got
    assert got["direction"].startswith("untested: baby hair grows from the hairline"), got
    baked = hs.bake(baby, cap)
    got = hs.report([baked], head, shapes="Swept up", cap=cap)[baked.name]
    assert got["backwards"] is None and got["direction"].startswith("untested: baby hair"), got
    hs.unbake(baked)
    curves = strands_of(baby)
    older = plain("Baby from an older file", curves)
    got = hs.report([older], shapes="Swept up")[older.name]
    old = old_backwards("Swept up", curves)
    print(f"baby hair: {len(curves)} strands, untested; untagged copy: 1.2.174 counted {old} backwards, now "
          f"{got['backwards']} of {got['direction_checked']} judged, {got.get('direction_unjudged', 0)} not judged")
    assert got["direction_checked"] + got.get("direction_unjudged", 0) == len(curves), got
    assert old > 100 and (got["backwards"] is None or got["backwards"] * 10 < old), (got, old)
    lock = hs.hair("Swept hair", collection="Swept up", **PLAIN)    # the section's own hair is judged, and right
    both_ways("Swept up", lock)


def test_untested():
    """Nothing to measure against: said so, never a count of 0."""
    fresh()
    hs.lock("Lock", [(0., 0., 0.), (0., .003, -.05), (0., 0., -.1)], collection="Section")
    hair = hs.hair("Hair", collection="Section", **PLAIN)
    curves = strands_of(hair)
    copy = plain("Imported", curves)
    bpy.data.collections.new("Empty")
    got = hs.report([copy], shapes="Empty")[copy.name]
    assert got["backwards"] is None and got["direction"] == "untested: its section 'Empty' has no lock (a curve, or a " \
        "mesh with a creased root edge)", got
    got = hs.report([copy], shapes="No such collection")[copy.name]
    assert got["backwards"] is None and got["direction"].startswith("untested: no shapes to measure it against"), got
    far = plain("Far away", [[p + Vector((.2, 0., 0.)) for p in c] for c in curves])
    got = hs.report([far], shapes="Section")[far.name]
    assert got["backwards"] is None and got["direction"].startswith("untested: no lock of 'Section' lies along"), got
    across = plain("Across", [[Vector((-.01 + .002 * k, .0, -.05)) for k in range(11)]])
    got = hs.report([across], shapes="Section")[across.name]
    assert got["backwards"] is None, got                             # a strand across its lock says nothing of its way
    got = hs.report([copy], shapes="Section")[copy.name]
    assert got["backwards"] == 0 and got["direction_checked"] == len(curves) and "direction" not in got, got


def test_reversals():
    """Real reversals are never passed: some strands of an imported copy turned round, and a bake turned round."""
    fresh()
    for i in range(5):
        x = -.02 + .01 * i
        hs.lock(f"Lock{i}", [(x, 0., 0.), (x, .01, -.05), (x, .012, -.12)], (.005, .004, .001), collection="Sides")
    hair = hs.hair("Side hair", collection="Sides", guides=8, points=24, children=4, spread=.003, trim=.02, noise=.002,
                   frizz=.001, clump=.4)
    forward = hs.report([hair])[hair.name]
    assert forward["backwards"] == 0 and forward["direction_checked"] > 0, forward
    curves = strands_of(hair)
    mixed = plain("Some turned", [c[::-1] if k % 3 == 0 else c for k, c in enumerate(curves)])
    got = hs.report([mixed], shapes="Sides")[mixed.name]
    paths = hs._LockPaths(bpy.data.collections["Sides"], bpy.context.evaluated_depsgraph_get())
    judged = [k for k, c in enumerate(curves) if paths.judge(c) is not None]
    assert got["backwards"] == sum(1 for k in judged if k % 3 == 0) > 0, (got, len(judged))
    assert got["direction_checked"] == len(judged), got
    print(f"reversals: {got['backwards']} of {len(curves)} turned strands found, {got['direction_checked']} judged")
    baked = hs.bake(hair)
    assert hs.report([baked])[baked.name]["backwards"] == 0
    pos = baked.data.attributes["position"].data
    for c in baked.data.curves:
        a, n = c.first_point_index, c.points_length
        pts = [pos[i].vector.copy() for i in range(a, a + n)]
        for i, p in enumerate(reversed(pts)):
            pos[a + i].vector = p
    baked.data.update_tag()
    got = hs.report([baked])[baked.name]                             # found through the bake's source, no shapes=
    assert got["backwards"] == got["direction_checked"] > 0, got


if __name__ == "__main__":
    test_gathered()
    test_close_rows()
    test_strips()
    test_fan()
    test_baby_hair()
    test_untested()
    test_reversals()
    print("Direction checks passed")
