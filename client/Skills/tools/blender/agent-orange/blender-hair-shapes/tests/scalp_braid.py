# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/scalp_braid.py.

Scalp braids (1.2.144, 1.2.145): hs.scalp_braid() and the Scalp Braid button lay a braid on the scalp along the person's
curve and take hair in as it goes: the weave and a pick-up sheet a side.

- Cornrows: every root on the hair cap; a row running past the cap's rim at the nape leaves out the pick-ups that
  would root past it; two neighbouring rows share their parting: none roots the scalp the other does, a thin line
  (Parting) between them; the hair grows (Grow Hair).
- The braid is drawn again when its curve changed and is out of Edit Mode, and its neighbour with it.
- French and Dutch (1.2.145): raised (lifted 0.9 of its width, the pick-ups reaching further), the same weave mirrored
  through the scalp (over or under); a tail where the curve leaves the scalp, no pick-ups beside the hanging part;
  around(): a spiral round a point whose turns share their partings (no root past the half-way line).
The head is a 9 cm sphere and its cap its skin above a hairline, open at the face and the nape. How the braids look
was not judged here (no render against a reference). The cost of one change is printed (COST lines)."""
import importlib
import math
import sys
import time
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
hs = addon.hs
bb = hs.bun_braid
sb = hs.scalp_braids

CENTRE = Vector((0., 0., 1.5))
HEAD = .09


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.unregister()
    addon.register()


def sphere(name, keep=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=HEAD, matrix=Matrix.Translation(CENTRE))
    if keep is not None:
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep(f.calc_center_median())], context="FACES")
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def scene():
    clear()
    head = sphere("Head")
    # the scalp: above the ears all round, down to the nape at the back, the forehead and face left out
    cap = sphere("HairCap", lambda c: c.z > CENTRE.z - .025 + .035 * max(0., -(c.y - CENTRE.y) / HEAD) and
                 not (c.y < CENTRE.y - .06 and c.z < CENTRE.z + .045))
    sc = bpy.context.scene
    sc.hs_surface, sc.hs_cap = head, cap
    return head, cap


def over(start, end, n=40, via=None):
    """points over the head from start to end (directions from the centre), on its surface, through `via` if given"""
    if via is not None:
        return over(start, via, n // 2) + over(via, end, n - n // 2)[1:]
    a, b = Vector(start).normalized(), Vector(end).normalized()
    return [CENTRE + a.slerp(b, k / (n - 1)) * HEAD for k in range(n)]


def cap_tree(cap):
    me, mw = cap.data, cap.matrix_world
    return BVHTree.FromPolygons([mw @ v.co for v in me.vertices], [p.vertices for p in me.polygons])


def rim(cap):
    """the cap's open edges, as points every millimetre or so"""
    me, mw = cap.data, cap.matrix_world
    faces = {}
    for p in me.polygons:
        for k in p.edge_keys:
            faces[k] = faces.get(k, 0) + 1
    out = []
    for (a, b), n in faces.items():
        if n == 1:
            pa, pb = mw @ me.vertices[a].co, mw @ me.vertices[b].co
            out += [pa.lerp(pb, i / 4) for i in range(4)]
    return out


def roots_of(ob):
    """(the braid's own strands' roots, the pick-up sheets' roots) of a scalp braid, world space"""
    strands, sheets = [], []
    for o in bb.made_for(ob):
        if o.type == "CURVE":
            if "_strand" in o.name:  # (a tail's locks start in the braid, past the scalp)
                strands.append(o.matrix_world @ Vector(o.data.splines[0].points[0].co[:3]))
        else:
            me = o.data
            cr = me.attributes["crease_edge"].data
            vs = {v for e in me.edges if cr[e.index].value > .5 for v in e.vertices}
            sheets += [o.matrix_world @ me.vertices[v].co for v in vs]
    return strands, sheets


def test_cornrow():
    head, cap = scene()
    tree = cap_tree(cap)
    edge = rim(cap)
    # a row from the forehead's hairline over the top to the nape and past the cap's rim there
    t = time.perf_counter()
    ob = hs.scalp_braid("Cornrow", over((0, -.62, .78), (0, .55, -.84), 60, via=(0, 0, 1)), cap=cap)
    dt = time.perf_counter() - t
    made = bb.made_for(ob)
    kinds = sorted(o.type for o in made)
    print(f"CORNROW: {len(made)} pieces ({', '.join(kinds)}), drawn in {dt * 1000:.0f} ms")
    assert kinds.count("CURVE") == 6 and kinds.count("MESH") == 2, kinds  # 3 strands, 3 locks in its tail past the nape
    strands, sheets = roots_of(ob)
    off = max(tree.find_nearest(p)[3] for p in strands + sheets)
    print(f"ROOTS: {len(strands)} strands and {len(sheets)} pick-up roots, all within {off * 1000:.2f} mm of the cap")
    assert off < .002, off  # (roots sink 1-1.5 mm into the scalp, as braid()'s do)
    # none past the rim: a root over the cap, not out past its open edge
    path, on, feet, wid, _srf = sb.path_of(ob)
    assert on < len(path), "the row should run past the cap's rim at the nape"
    past = [p for p in sheets if min((p - e).length for e in edge) < .0005]
    print(f"RIM: the curve leaves the cap after {on} of its {len(path)} points; {len(past)} roots on the rim itself")
    # pick-ups stop where the curve leaves the cap: none rooted beyond the last point on it
    last = feet[on - 1][0]
    beyond = [p for p in sheets if (p - CENTRE).normalized().dot(Vector((0, .55, -.84)).normalized()) >
              (last - CENTRE).normalized().dot(Vector((0, .55, -.84)).normalized()) + .02]
    assert not beyond, len(beyond)
    # the weave lies on the scalp: lifted 0.55 of its width (a cornrow: its plaits half sunk)
    lift = [(path[i] - feet[i][0]).length / wid[i] for i in range(0, on, 5)]
    assert all(abs(x - .55) < .01 for x in lift), lift
    # Grow Hair: the braid's hair, all of it rooted on the cap
    sec = ob.users_collection[0]
    assert bpy.ops.hair_shapes.cover_hair(section=sec.name) == {"FINISHED"}
    hair = sb.hair_of(ob)[0]
    hair.modifiers[1].show_viewport = False  # (the children: the guides are what is rooted)
    bpy.context.view_layer.update()
    ev = hair.evaluated_get(bpy.context.evaluated_depsgraph_get())
    cv = ev.data
    first = [ev.matrix_world @ Vector(cv.attributes["position"].data[c.first_point_index].vector) for c in cv.curves]
    worst = max(tree.find_nearest(p)[3] for p in first)
    print(f"HAIR: {len(first)} guides, every root within {worst * 1000:.2f} mm of the cap")
    assert len(first) > 100 and worst < .002, (len(first), worst)
    hair.modifiers[1].show_viewport = True
    t = time.perf_counter()
    bpy.context.view_layer.update()
    print(f"COST cornrow hair (Braided Bun's settings, Viewport {bpy.context.scene.hs_viewport:.1f}): "
          f"{(time.perf_counter() - t) * 1000:.0f} ms to grow")
    # editing: a point moved in Edit Mode costs the curve alone (the braid and its hair wait)
    bpy.context.view_layer.update()
    addon._cover_update(bpy.context)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    times = []
    for k in range(5):
        ob.data.splines[0].points[30].co.x += .0005
        ob.data.update_tag()
        t = time.perf_counter()
        bpy.context.view_layer.update()
        times.append(time.perf_counter() - t)
    assert addon._cover_update(bpy.context) == []
    bpy.ops.object.mode_set(mode="OBJECT")
    t = time.perf_counter()
    assert addon._cover_update(bpy.context) == [ob.name]
    t1 = time.perf_counter()
    bpy.context.view_layer.update()
    t2 = time.perf_counter()
    print(f"COST cornrow, editing its curve: {min(times) * 1000:.0f}-{max(times) * 1000:.0f} ms an update (the curve "
          f"alone); on leaving Edit Mode drawn again and its hair grown again: {(t2 - t) * 1000:.0f} ms (the "
          "braid alone: the Info line above)")
    assert sb.hair_of(ob) == [hair]


def test_rows_share_partings():
    head, cap = scene()
    tree = cap_tree(cap)
    rows = []
    for x in (-.11, .11):  # two rows 2 cm apart over the top, front to back
        rows.append(hs.scalp_braid("Row", over((x, -.6, .8), (x, .6, .8), 40), cap=cap, parting=.0015))
    pa, pb = (sb.path_of(r)[0] for r in rows)
    ra, rb = (roots_of(r)[1] for r in rows)
    dist = lambda p, path: min((p - q).length for q in path)
    wrong = sum(dist(p, pb) < dist(p, pa) for p in ra) + sum(dist(p, pa) < dist(p, pb) for p in rb)
    gap = min((p - q).length for p in ra for q in rb)
    print(f"PARTINGS: two rows 2 cm apart, {len(ra)} and {len(rb)} pick-up roots, {wrong} nearer the other row; "
          f"the nearest two roots of the two rows {gap * 1000:.1f} mm apart")
    assert wrong == 0 and .0008 < gap < .006, (wrong, gap)
    # the side away from the other row reaches the full Pick-up Width
    far = max(dist(p, pa) for p in ra)
    assert far > .009, far
    # Parting 0: the rows touch (the nearest roots nearer than with a parting)
    for r in rows:
        r.hs_scalp.parting = 0.0
    for r in rows:
        sb.draw(r)
    ra, rb = (roots_of(r)[1] for r in rows)
    gap0 = min((p - q).length for p in ra for q in rb)
    print(f"PARTING 0: the nearest two roots {gap0 * 1000:.1f} mm apart")
    assert gap0 < gap, (gap0, gap)


def test_redraw():
    head, cap = scene()
    a = hs.scalp_braid("Row", over((-.11, -.6, .8), (-.11, .6, .8), 40), cap=cap)
    b = hs.scalp_braid("Row", over((.11, -.6, .8), (.11, .6, .8), 40), cap=cap)
    bpy.context.view_layer.update()
    addon._cover_update(bpy.context)
    bb.PENDING.clear()
    before = roots_of(a)[1]
    bpy.context.view_layer.objects.active = b
    bpy.ops.object.mode_set(mode="EDIT")
    for p in b.data.splines[0].points:  # row b moved 5 mm towards row a
        p.co.x -= .005
    b.data.update_tag()
    bpy.context.view_layer.update()
    assert b.name in bb.PENDING and addon._cover_update(bpy.context) == []
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    t = time.perf_counter()
    done = addon._cover_update(bpy.context)
    dt = time.perf_counter() - t
    assert done == [b.name], done
    done = addon._cover_update(bpy.context)  # its neighbour's parting moved: drawn again on the next tick
    assert done == [a.name], done
    after = roots_of(a)[1]
    far = lambda roots: max(r.x for r in roots)
    print(f"REDRAW: row b moved 5 mm closer, drawn again in {dt * 1000:.0f} ms (the operator, its undo step); row a's "
          f"parting followed: its roots reach {far(before) * 1000:.1f} -> {far(after) * 1000:.1f} mm across")
    assert far(after) < far(before) - .001
    assert addon._cover_update(bpy.context) == []


def test_button():
    head, cap = scene()
    cu = bpy.data.curves.new("Stroke", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    pts = over((0, -.6, .8), (0, .5, .86), 20)
    sp.points.add(len(pts) - 1)
    for p, co in zip(sp.points, pts):
        p.co = (*co, 1.)
    ob = bpy.data.objects.new("Stroke", cu)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    assert bpy.ops.hair_shapes.scalp_braid(preset="CORNROW") == {"FINISHED"}
    sec = ob.users_collection[0]
    assert sec.get(bb.KIND) == sb.KIND and sb.is_scalp_braid(ob) and len(bb.made_for(ob)) == 5
    assert ob.hs_scalp.preset == "CORNROW" and not bpy.ops.hair_shapes.scalp_braid.poll()
    print(f"BUTTON: {sec.name} with {ob.name} and its {len(bb.made_for(ob))} pieces")
    # saved and opened again: taken as it is (not drawn again), still a scalp braid with its settings
    import tempfile
    path = str(Path(tempfile.mkdtemp()) / "scalp_braid.blend")
    ob.hs_scalp.parting = .002
    sb.draw(ob)
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    ob = bpy.data.objects["Stroke"]
    assert sb.is_scalp_braid(ob) and abs(ob.hs_scalp.parting - .002) < 1e-6 and len(bb.made_for(ob)) == 5
    bpy.context.view_layer.update()
    assert addon._cover_update(bpy.context) == [] and not sb.stale(ob)
    print("RELOAD: saved and opened again, taken as it is")


def sides_kept(ob):
    """(left roots on its right, right roots on its left): a root on the wrong side of its nearest path point came from
    another row or turn's sheet, past the parting"""
    path, on, feet, wid, srf = sb.path_of(ob)
    foot = [feet[i][0] for i in range(on)]
    wrong = [0, 0]
    for o in bb.made_for(ob):
        if o.type != "MESH":
            continue
        sgn = 1 if o.name.endswith("left") else -1
        me = o.data
        cr = me.attributes["crease_edge"].data
        for v in {v for e in me.edges if cr[e.index].value > .5 for v in e.vertices}:
            r = o.matrix_world @ me.vertices[v].co
            j = min(range(on), key=lambda i: (foot[i] - r).length)
            tan = (path[min(j + 1, on - 1)] - path[max(j - 1, 0)]).normalized()
            if (r - foot[j]).dot(tan.cross(feet[j][1])) * sgn < 0:
                wrong[sgn < 0] += 1
    return wrong


def strand_points(ob):
    return [[Vector(p.co[:3]) for p in o.data.splines[0].points]
            for o in sorted((o for o in bb.made_for(ob) if o.type == "CURVE"), key=lambda o: o.name)]


def test_french_dutch():
    head, cap = scene()
    tree = cap_tree(cap)
    pts = over((-.3, -.6, .75), (-.3, .6, .75), 50)  # a row on the scalp from front to back, ending on it
    ob = hs.scalp_braid("Row", pts, cap=cap)
    lifts, strands_of = {}, {}
    for preset in ("CORNROW", "FRENCH", "DUTCH"):
        ob.hs_scalp.preset = preset
        t = time.perf_counter()
        sb.draw(ob)
        dt = time.perf_counter() - t
        path, on, feet, wid, srf = sb.path_of(ob)
        assert on == len(path)
        lifts[preset] = sum((path[i] - feet[i][0]).length / wid[i] for i in range(on)) / on
        strands_of[preset] = strand_points(ob)
        strands, sheets = roots_of(ob)
        off = max(tree.find_nearest(p)[3] for p in strands + sheets)
        far = max(min((p - f[0]).length for f in feet) for p in sheets)
        print(f"{preset}: lifted {lifts[preset]:.2f} of its width, pick-ups reaching {far * 1000:.1f} mm, every root "
              f"within {off * 1000:.2f} mm of the cap; drawn in {dt * 1000:.0f} ms")
        assert off < .002 and len(strands_of[preset]) == 3 and sides_kept(ob) == [0, 0], off
        if preset != "CORNROW":
            assert far > .9 * .03 * 1.5, far  # raised: hair from further out, rising to it
            assert ob.hs_scalp.under is (preset == "DUTCH")
    assert abs(lifts["CORNROW"] - .55) < .01 and abs(lifts["FRENCH"] - .9) < .01, lifts
    # French and Dutch: the same weave mirrored through the scalp (the side strands over the middle, or under it)
    srf = sb.path_of(ob)[4]
    across = along = 0.0
    n = 0
    for a, b in zip(strands_of["FRENCH"], strands_of["DUTCH"]):
        for pa, pb in list(zip(a, b))[2:]:  # (past the lead from the scalp)
            nrm = hs._onto(srf, pa)[1]
            d = pb - pa
            across += abs(d.dot(nrm))
            along += (d - nrm * d.dot(nrm)).length
            n += 1
    print(f"OVER / UNDER: French and Dutch strands {across / n * 1000:.2f} mm apart through the scalp on average, "
          f"{along / n * 1000:.2f} mm along it")
    assert across / n > .0015 and along / n < .4 * across / n, (across / n, along / n)
    # Cross under off on a Dutch braid: it is a French braid
    ob.hs_scalp.under = False
    sb.draw(ob)
    worst = max((p - q).length for a, b in zip(strands_of["FRENCH"], strand_points(ob)) for p, q in zip(a, b))
    assert worst < 1e-5, worst


def test_tail():
    head, cap = scene()
    ob = hs.scalp_braid("French", over((0, -.62, .78), (0, .55, -.84), 60, via=(0, 0, 1)), cap=cap, preset="FRENCH",
                        tail=.05, tail_locks=3)
    path, on, feet, wid, srf = sb.path_of(ob)
    curves = [o for o in bb.made_for(ob) if o.type == "CURVE"]
    end = path[-1]
    tips = [o.matrix_world @ Vector(o.data.splines[0].points[-1].co[:3]) for o in curves[:3]]
    below = min(end.z - t.z for t in tips)
    # pick-ups only over the scalp part: none of the sheets' points beside the hanging part
    hang = path[on + 3:]
    near = min((o.matrix_world @ v.co - q).length for o in bb.made_for(ob) if o.type == "MESH"
               for v in o.data.vertices for q in hang)
    print(f"TAIL: {len(curves)} curves (3 strands, 3 locks); the strands end {below * 1000:.0f} mm below the curve's "
          f"end; past the cap ({len(path) - on} points) no pick-up nearer the hanging braid than {near * 1000:.1f} mm")
    assert len(curves) == 6 and below > .02 and near > .004, (len(curves), below, near)
    # its hair, and a change to its curve: drawn again and the hair grown again
    assert bpy.ops.hair_shapes.cover_hair(section=ob.users_collection[0].name) == {"FINISHED"}
    bpy.context.view_layer.update()
    addon._cover_update(bpy.context)
    ob.data.splines[0].points[20].co.x += .003
    ob.data.update_tag()
    bpy.context.view_layer.update()
    t = time.perf_counter()
    assert addon._cover_update(bpy.context) == [ob.name]
    bpy.context.view_layer.update()
    print(f"COST French braid with its tail, a change to its curve: drawn again and its hair grown again: "
          f"{(time.perf_counter() - t) * 1000:.0f} ms")
    ob.hs_scalp.tail = 0.0
    sb.draw(ob)
    assert len([o for o in bb.made_for(ob) if o.type == "CURVE"]) == 3


def test_around():
    head, cap = scene()
    tree = cap_tree(cap)
    centre = CENTRE + Vector((0, .25, 1)).normalized() * HEAD  # the crown
    t = time.perf_counter()
    ob = sb.around("Crown", cap, centre, radius=.05, turns=2.0, preset="DUTCH", pickup=.008)
    dt = time.perf_counter() - t
    path, on, feet, wid, srf = sb.path_of(ob)
    strands, sheets = roots_of(ob)
    off = max(tree.find_nearest(p)[3] for p in strands + sheets)
    wrong = sides_kept(ob)
    print(f"AROUND: a Dutch braid round the crown, 2 turns out to 5 cm, {len(path)} points ({on} on the cap), "
          f"{len(sheets)} pick-up roots within {off * 1000:.2f} mm of the cap, {wrong} on the wrong side of their "
          f"nearest turn; drawn in {dt * 1000:.0f} ms")
    assert off < .002 and wrong == [0, 0], (off, wrong)
    print(f"COST around a point (2 turns): {dt * 1000:.0f} ms to draw")
    # the button: round the 3D cursor, French by default
    bpy.context.scene.cursor.location = CENTRE + Vector((0, -.4, 1)).normalized() * HEAD
    assert bpy.ops.hair_shapes.scalp_braid_around(radius=.04, turns=1.0) == {"FINISHED"}
    ob2 = bpy.context.active_object
    assert sb.is_scalp_braid(ob2) and ob2.hs_scalp.preset == "FRENCH" and ob2 is not ob
    assert ob2.users_collection[0].name.startswith("Crown Braid") and len(bb.made_for(ob2)) >= 5
    print(f"AROUND BUTTON: {ob2.name} round the 3D cursor, {len(bb.made_for(ob2))} pieces")


if __name__ == "__main__":
    test_cornrow()
    test_rows_share_partings()
    test_redraw()
    test_button()
    test_french_dutch()
    test_tail()
    test_around()
    print("scalp_braid: all passed")
