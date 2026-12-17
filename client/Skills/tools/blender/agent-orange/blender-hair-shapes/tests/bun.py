# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/bun.py.

Buns as shapes you model (1.2.135): hs.bun_shape() and Add Bun make a mesh with the AO Bun Shape modifier, and
hair() (Convert Section, the panel's Grow Hair) grows over it.

- Every preset (Ball, Funnel, Donut, Chignon, Top knot) traces from its root to its tip: every guide starts on the
  root (the open edge nearest the scalp) and ends where the shape ends.
- Flip swaps root and tip on a donut; on a shape with one open edge it is refused and says why.
- A closed mesh of the person's (a plain UV sphere) gets its Opening from the modifier, its own mesh unchanged, and
  traces; Mark Root picks other edges, Clear Marks finds the root again.
- Swirl turns the hair round the bun and keeps it on the shape.
- The hair follows the shape while it is edited in Edit Mode, and after a save and reload.
- hs.bun, hs.bun_path and hs.braid give what they gave before (numbers taken from 1.2.134 with --fingerprint; a bun
  pressed onto a cap varied by a point from run to run in 1.2.134 already, so it is held to them within that).
The cost of one change while editing is printed (COST lines)."""
import importlib
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
hs = addon.hs
bb = getattr(hs, "bun_braid", None)  # (None in 1.2.134, where --fingerprint took the old calls' numbers)

CENTRE = Vector((0., 0., 1.5))
HEAD = .09
BASE = CENTRE + Vector((0, .09, .03)).normalized() * HEAD  # the back of the head
AXIS = (BASE - CENTRE).normalized()


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.unregister()
    addon.register()


def head():
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=HEAD, matrix=Matrix.Translation(CENTRE))
    me = bpy.data.meshes.new("Head")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("Head", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.scene.hs_surface = ob
    return ob


def guides(hair):
    """[(points of each guide)] in world space"""
    bpy.context.view_layer.update()
    ev = hair.evaluated_get(bpy.context.evaluated_depsgraph_get())
    cv = ev.data
    pos = [ev.matrix_world @ Vector(p.vector) for p in cv.attributes["position"].data]
    offs = [c.first_point_index for c in cv.curves] + [len(pos)]
    return [pos[offs[i]:offs[i + 1]] for i in range(len(offs) - 1)]


def ends(ob):
    """(root vertices, tip vertices) of the evaluated shape, world space: hs_hops 0 and the most"""
    bpy.context.view_layer.update()
    me = bb.evaluated(ob)
    h = [v.value for v in me.attributes[bb.HOPS_ATTR].data]
    most = max(x for x in h if x < 1e9)
    mw = ob.matrix_world
    return ([mw @ v.co for v, x in zip(me.vertices, h) if x < .5], [mw @ v.co for v, x in zip(me.vertices, h)
                                                                     if abs(x - most) < .5])


def near(p, pts, tol):
    return min((p - q).length for q in pts) < tol


def bare_hair(name, section):
    return hs.hair(name, section, children=0, clump=0, trim=0, frizz=0, noise=0)


def traces(ob, hair, tol=.004):
    """every guide runs from the root to the tip: (guides, how many start on the root, how many end on the tip)"""
    roots, tips = ends(ob)
    gs = guides(hair)
    return len(gs), sum(near(g[0], roots, tol) for g in gs), sum(near(g[-1], tips, tol) for g in gs)


def test_presets():
    clear()
    h = head()
    for preset in bb.PRESETS:
        ob = hs.bun_shape(preset.title(), preset, BASE, AXIS, scalp=h)
        info = bb.root_info(ob)
        assert info["root"] > 0 and info["open"] == (2 if preset == "DONUT" else 1), (preset, info)
        hair = bare_hair(f"Hair {preset}", ob.users_collection[0].name)
        n, rooted, tipped = traces(ob, hair)
        print(f"TRACE {preset:8s} guides {n:3d}  start on the root {rooted}/{n}  end on the tip {tipped}/{n}  "
              f"most hops {info['hops']}")
        assert n >= 12 and rooted == n and tipped == n, (preset, n, rooted, tipped)
        # the arrows the panel draws: each along an edge, one step away from the root
        arrows = bb.arrows(ob)
        me = bb.evaluated(ob)
        from mathutils.kdtree import KDTree
        kd = KDTree(len(me.vertices))
        for v in me.vertices:
            kd.insert(ob.matrix_world @ v.co, v.index)
        kd.balance()
        hops = [v.value for v in me.attributes[bb.HOPS_ATTR].data]
        assert arrows and all(abs(hops[kd.find(b)[1]] - hops[kd.find(a)[1]] - 1) < .01 for a, b in arrows), preset
        # the root is the open edge at the head: the guides start round a point a few mm from the scalp (a donut's
        # open end is a ring of its tube, standing up off the head)
        roots = [g[0] for g in guides(hair)]
        mid = sum(roots, Vector()) / len(roots)
        assert abs((mid - CENTRE).length - HEAD) < .005, (preset, (mid - CENTRE).length - HEAD)
    # the old Bun operator's tested numbers are untouched; Add Bun stands where Bun would
    bpy.context.scene.cursor.location = BASE + AXIS * .01
    assert bpy.ops.hair_shapes.add_bun(shape="FUNNEL") == {"FINISHED"}
    ob = bpy.context.active_object
    assert bb.bun_modifier(ob) is not None and ob.users_collection[0].get(bb.KIND) == "bun", ob
    assert (ob.matrix_world.translation - BASE).length < .002, ob.matrix_world.translation
    assert bpy.ops.hair_shapes.add_bun(shape="BALL", pair=True) == {"FINISHED"}
    pair = [o for o in bpy.context.selected_objects]
    assert len(pair) == 2 and abs(pair[0].matrix_world.translation.x + pair[1].matrix_world.translation.x) < .002, \
        [o.matrix_world.translation for o in pair]
    assert abs(bb.setting(bb.bun_modifier(pair[0]), "Swirl") + bb.setting(bb.bun_modifier(pair[1]), "Swirl")) < 1e-6


def test_flip_and_marks():
    clear()
    h = head()
    ob = hs.bun_shape("Donut", "DONUT", BASE, AXIS, scalp=h)
    hair = bare_hair("Hair Donut", ob.users_collection[0].name)
    roots, tips = ends(ob)
    before = guides(hair)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    assert bpy.ops.hair_shapes.bun_flip.poll()
    assert bpy.ops.hair_shapes.bun_flip() == {"FINISHED"}
    n, rooted, tipped = traces(ob, hair)
    after = guides(hair)
    assert n == len(before) and rooted == n and tipped == n, (n, rooted, tipped)
    # the other way: the guides start where they ended
    assert all(near(g[0], tips, .004) for g in after) and all(near(g[-1], roots, .004) for g in after)
    print(f"FLIP donut: {n} guides, now from the other cut end")
    # a ball has one open edge: Flip refused, saying why
    ball = hs.bun_shape("Ball", "BALL", BASE, AXIS, scalp=h)
    bpy.context.view_layer.objects.active = ball
    assert not bpy.ops.hair_shapes.bun_flip.poll()
    # Mark Root: the donut's far ring (by hand, in Edit Mode) becomes the root, whatever Flip says
    bb.setting(bb.bun_modifier(ob), "Flip", False)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    bm = bmesh.from_edit_mesh(ob.data)
    far = max((e for e in bm.edges if e.is_boundary), key=lambda e: (e.verts[0].co.x + e.verts[1].co.x))
    side = far.verts[0].co.x > 0
    for e in bm.edges:
        e.select_set(e.is_boundary and (e.verts[0].co.x > 0) == side and (e.verts[1].co.x > 0) == side)
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.hair_shapes.bun_mark_root() == {"FINISHED"}
    bpy.ops.object.mode_set(mode="OBJECT")
    assert bb.marked(ob) and not bpy.ops.hair_shapes.bun_flip.poll()
    marked_roots, _t = ends(ob)
    xs = [(ob.matrix_world.inverted() @ p).x for p in marked_roots]
    assert all((x > 0) == side for x in xs), xs
    n, rooted, tipped = traces(ob, hair)
    assert rooted == n and tipped == n, (n, rooted, tipped)
    assert bpy.ops.hair_shapes.bun_clear_root() == {"FINISHED"} and not bb.marked(ob)
    print("MARK ROOT donut: the marked end is the root; cleared, found again")


def uv_ball(name, radius, centre):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=radius)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = centre
    return ob


def test_closed_mesh():
    clear()
    h = head()
    mine = uv_ball("My bun", .028, BASE + AXIS * .03)
    verts = len(mine.data.vertices)
    assert bb.open_edges(mine.data) == 0
    bpy.context.view_layer.objects.active = mine
    for o in bpy.context.scene.objects:
        o.select_set(o == mine)
    assert bpy.ops.hair_shapes.add_bun(shape="MINE") == {"FINISHED"}
    assert bb.bun_modifier(mine) is not None and len(mine.data.vertices) == verts  # its own mesh as it was
    info = bb.root_info(mine)
    assert info["open"] == 1 and info["root"] > 0, info
    hair = bare_hair("Hair Mine", mine.users_collection[0].name)
    n, rooted, tipped = traces(mine, hair)
    print(f"CLOSED ball (rings across the bun) with the Opening and Wrap: guides {n}, start on the root {rooted}/{n}, end on the tip {tipped}/{n}")
    assert n >= 12 and rooted == n and tipped == n
    # the tip is the far pole: the guides end at the top of the ball, away from the head
    top = max((mine.matrix_world @ v.co - BASE).dot(AXIS) for v in mine.data.vertices)
    assert all((g[-1] - BASE).dot(AXIS) > top - .004 for g in guides(hair))
    # its own edges (Wrap off): a ball whose rings run round the bun traces too; this one's lie across it
    md = bb.bun_modifier(mine)
    bb.setting(md, "Wrap", False)
    mine.update_tag()
    n2, rooted2, tipped2 = traces(mine, hair)
    print(f"CLOSED ball, its own edges (rings across the bun): end on the tip {tipped2}/{n2}")
    mine.rotation_euler = AXIS.to_track_quat("Z", "Y").to_euler()
    n2, rooted2, tipped2 = traces(mine, hair)
    print(f"CLOSED ball, its own edges, turned so its rings run round the bun: end on the tip {tipped2}/{n2}")
    assert n2 >= 12 and rooted2 == n2 and tipped2 == n2
    bb.setting(md, "Wrap", True)
    mine.rotation_euler = (0, 0, 0)
    # a bigger Opening: a wider hole, the root further up
    r0 = ends(mine)[0]
    bb.setting(md, "Opening", .02)
    mine.update_tag()
    r1 = ends(mine)[0]
    lift = lambda pts: sum((p - BASE).dot(AXIS) for p in pts) / len(pts)
    assert lift(r1) > lift(r0) + .003, (lift(r0), lift(r1))


def test_swirl():
    clear()
    h = head()
    straight = hs.bun_shape("Straight", "BALL", BASE, AXIS, scalp=h, swirl=0.)
    turned = hs.bun_shape("Turned", "BALL", BASE, AXIS, scalp=h, swirl=math.radians(60))
    a = guides(bare_hair("Hair Straight", "Straight"))
    b = guides(bare_hair("Hair Turned", "Turned"))
    side = AXIS.orthogonal().normalized()
    up = AXIS.cross(side)

    def turn(g):
        """how far a guide turns round the axis from its root to the point 3/4 up it (degrees)"""
        p, q = g[0] - BASE, g[len(g) * 3 // 4] - BASE
        ang = lambda v: math.atan2(v.dot(up), v.dot(side))
        return math.degrees((ang(q) - ang(p) + math.pi) % (2 * math.pi) - math.pi)
    ta, tb = sum(map(turn, a)) / len(a), sum(map(turn, b)) / len(b)
    print(f"SWIRL 0: the guides turn {ta:.1f} deg round the bun; Swirl 60: {tb:.1f} deg")
    assert abs(ta) < 3 and abs(tb) > 20, (ta, tb)
    # on the shape: every swirled vertex lies on the unswirled ball
    from mathutils.bvhtree import BVHTree
    me = straight.data
    mw = straight.matrix_world
    tree = BVHTree.FromPolygons([mw @ v.co for v in me.vertices], [p.vertices for p in me.polygons])
    ev = bb.evaluated(turned)
    off = max(tree.find_nearest(turned.matrix_world @ v.co)[3] for v in ev.vertices)
    print(f"SWIRL keeps the shape: at most {off * 1000:.2f} mm off it")
    assert off < .0005, off
    n, rooted, tipped = traces(turned, bare_hair("Hair Turned 2", "Turned"))
    assert rooted == n and tipped == n


def test_live_edit_and_reload():
    clear()
    h = head()
    ob = hs.bun_shape("Funnel", "FUNNEL", BASE, AXIS, scalp=h)
    bpy.context.scene.hs_cap = h
    assert bpy.ops.hair_shapes.convert(section="Funnel") == {"FINISHED"}
    hair = hs.grown_from(bpy.data.collections["Funnel"])[0]
    reach = lambda: max((p - BASE).dot(AXIS) for g in guides(hair) for p in g)
    r0 = reach()
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    bm = bmesh.from_edit_mesh(ob.data)
    top = max(v.co.z for v in bm.verts)
    costs = []
    for step in range(5):  # a drag: the cap pulled out 2 mm at a time
        for v in bm.verts:
            if v.co.z > top * .6:
                v.co.z += .002
        bmesh.update_edit_mesh(ob.data)
        t = time.perf_counter()
        r = reach()
        costs.append(time.perf_counter() - t)
    print(f"COST bun (Funnel, Convert Section's hair at viewport share {bpy.context.scene.hs_viewport:.2f}): "
          f"{1000 * sum(costs) / len(costs):.0f} ms per change in Edit Mode")
    # the shape alone (its modifier), the hair hidden
    hair.hide_viewport = True
    t = time.perf_counter()
    for step in range(5):
        for v in bm.verts:
            if v.co.z > top * .6:
                v.co.z += .0001
        bmesh.update_edit_mesh(ob.data)
        bpy.context.view_layer.update()
    print(f"COST bun shape alone (its AO Bun Shape modifier): {1000 * (time.perf_counter() - t) / 5:.0f} ms per change")
    t = time.perf_counter()
    na = len(bb.arrows(ob))
    print(f"COST the arrows ({na}, worked out again after a change): {1000 * (time.perf_counter() - t):.1f} ms")
    assert na > 0
    hair.hide_viewport = False
    r = reach()
    print(f"LIVE Edit Mode: the hair reached {r0 * 1000:.1f} mm out, now {r * 1000:.1f} mm")
    assert r > r0 + .006, (r0, r)  # the cap went 10.5 mm out; the hair's smoothing rounds its top
    bpy.ops.object.mode_set(mode="OBJECT")
    n, name = len(guides(hair)), hair.name
    path = os.path.join(tempfile.mkdtemp(), "bun.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    hair, ob = bpy.data.objects[name], bpy.data.objects["Funnel"]
    assert len(guides(hair)) == n and abs(reach() - r) < 1e-4, (len(guides(hair)), n)
    assert bb.setting(bb.bun_modifier(ob), "Scalp") is not None
    # after the reload it is still live
    ob.data.vertices[0].co.z -= .001
    ob.data.update()
    assert len(guides(hair)) == n
    print(f"RELOAD: {n} guides, still live")


def fingerprint():
    """the old calls, on the head of 1.2.134's fingerprint"""
    clear()
    h = head()
    bpy.context.scene.hs_surface = None
    bpy.context.view_layer.update()

    def fp(obs):
        out = []
        for o in obs:
            sp = o.data.splines[0]
            co = [c for p in sp.points for c in p.co[:3]]
            out.append([o.name, len(sp.points), round(sum(co), 6), round(sum(abs(c) for c in co), 6),
                        round(sum(p.radius for p in sp.points), 7)])
        return out
    res = {"bun_free": fp(hs.bun("FF", BASE, AXIS, collection="FP0")),
           "bun_free_rope": fp(hs.bun("FG", BASE, AXIS, rope=4, clockwise=True, collection="FP5")),
           "bun_braid": fp(hs.bun("FB", BASE, AXIS, root=h, head=h, collection="FP1")),
           "bun_rope": fp(hs.bun("FR", BASE, AXIS, rope=4, clockwise=True, root=h, collection="FP2",
                                 gather=BASE + Vector((0.03, 0, -0.03)), head=h))}
    pts = [CENTRE + Vector((0.02, .095, .02 - .03 * k)) for k in range(6)]
    tail = [pts[-1] + Vector((0, 0.004 * k, -.008 * k)) for k in range(9)]
    res["braid"] = fp(hs.braid("BR", pts, width=(.014, .010), turns=5., tail=tail, tail_locks=4, root=h,
                               up=lambda p: (p - CENTRE).normalized(), collection="FP3"))
    res["braid_plain"] = fp(hs.braid("BP", pts, collection="FP4"))
    p, c = hs.bun_path(BASE, AXIS)
    res["bun_path"] = [len(p), round(sum(x for q in p for x in q), 6), round(sum(c), 6)]
    return res


def test_old_calls():
    import json
    got = fingerprint()
    # as 1.2.134 gave them: per strand object (its name, points, sum of coordinates, sum of |coordinates|, sum of radii)
    want = json.loads(Path(__file__).with_name("bun_before.json").read_text())
    for k in want:
        if k in UNSTEADY:  # the same within a point and a fraction of a millimetre on average
            assert [o[0] for o in got[k]] == [o[0] for o in want[k]], k
            for g, w in zip(got[k], want[k]):
                assert abs(g[1] - w[1]) <= 2, (k, g, w)
                for i in (2, 3):
                    assert abs(g[i] / (3 * g[1]) - w[i] / (3 * w[1])) < .0005, (k, g, w)
                assert abs(g[4] / g[1] - w[4] / w[1]) < .01 * w[4] / w[1], (k, g, w)
            continue
        assert json.dumps(got[k]) == json.dumps(want[k]), (k, got[k], want[k])
    print(f"OLD CALLS: hs.bun, hs.bun_path and hs.braid as before ({', '.join(want)})")


# hs.bun pressed onto a cap (root=) gave 204 or 205 points from one run to the next already in 1.2.134 (the same code,
# run again): those are held to it loosely, the rest exactly
UNSTEADY = ("bun_braid", "bun_rope")


if __name__ == "__main__":
    if "--fingerprint" in sys.argv:
        import json
        print("FP=" + json.dumps(fingerprint()))
    else:
        test_old_calls()  # first, as --fingerprint took them: hs.bun's nearest points on the cap depend on what ran before
        test_presets()
        test_flip_and_marks()
        test_closed_mesh()
        test_swirl()
        test_live_edit_and_reload()
        print("bun: all passed")
