# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/cover.py.

Rope and Braid coverings on any bun shape, and the gather point (1.2.143): hs.cover(shape, "BRAID" or "ROPE") winds a
braid or a rope round a bun shape (bun_braid.coil()), as hs.bun() winds one round its ball.

- A Ball preset left as made, with Set In 0, gives hs.bun()'s strands point for point (braided, and a twisted rope wound
  the other way), pressed onto the cap and off the head.
- On every preset, and on a messy closed mesh of the person's, both coverings wind from the root to near the tip and,
  set in (Set In 1), stand out of the shape by about a millimetre at most (95 % of their points; a flat chignon and a
  messy mesh a little more).
- The gather point: a Smooth bun's hair runs down a collar onto the scalp there, and follows it when it moves; a
  covering's strands start there.
- The covering is drawn again (the add-on's timer, as its own operator) once the shape is out of Edit Mode and has
  changed, not before; after an undo the shapes are taken as they are; Gathered hair from a point; the hair grown with
  Grow Hair follows a redraw; a save and reload keeps the settings and the covering.
The cost of one change while editing is printed (COST lines)."""
import importlib
import math
import os
import random
import sys
import tempfile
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


def pts(o):
    return [o.matrix_world @ Vector(p.co[:3]) for p in o.data.splines[0].points]


def guides(hair):
    bpy.context.view_layer.update()
    ev = hair.evaluated_get(bpy.context.evaluated_depsgraph_get())
    cv = ev.data
    pos = [ev.matrix_world @ Vector(p.vector) for p in cv.attributes["position"].data]
    offs = [c.first_point_index for c in cv.curves] + [len(pos)]
    return [pos[offs[i]:offs[i + 1]] for i in range(len(offs) - 1)]


def test_ball_is_hs_bun():
    clear()
    h = head()
    for rope, cw in ((0, False), (4, True)):
        old = hs.bun("Old", BASE, AXIS, root=h, head=h, rope=rope, clockwise=cw, collection=f"Old{rope}")
        ob = hs.bun_shape("Ball", "BALL", BASE, AXIS, scalp=h, collection=f"Ball{rope}")
        new = hs.cover(ob, "ROPE" if rope else "BRAID", strands=rope or 4, set_in=0.0, clockwise=cw, head=h)
        assert len(old) == len(new), (len(old), len(new))
        worst = 0.0
        for a, b in zip(old, new):
            A, B = pts(a), pts(b)
            assert len(A) == len(B), (a.name, len(A), len(B))
            worst = max(worst, max((p - q).length for p, q in zip(A, B)))
            ra = [p.radius for p in a.data.splines[0].points]
            rb = [p.radius for p in b.data.splines[0].points]
            assert max(abs(x - y) for x, y in zip(ra, rb)) < 1e-7
        print(f"BALL + {'ROPE' if rope else 'BRAID'} (Set In 0) against hs.bun: {len(new)} strands, at most "
              f"{worst * 1000:.4f} mm apart")
        assert worst < 1e-4, worst
        # the shape only shows: the hair leaves it out (hs_preview), so it grows from the strands alone
        bpy.context.view_layer.update()
        me = bb.evaluated(ob)
        assert bb.PREVIEW in me.attributes and ob.display_type == "WIRE"


def shape_tree(ob):
    bpy.context.view_layer.update()
    me = bb.evaluated(ob)
    mw = ob.matrix_world
    co = [mw @ v.co for v in me.vertices]
    mid = sum(co, Vector()) / len(co)
    nm = mw.to_3x3()
    flip = 1 if sum((nm @ p.normal).dot(mw @ p.center - mid) for p in me.polygons) > 0 else -1
    return BVHTree.FromPolygons(co, [p.vertices for p in me.polygons]), flip


def outside(ob, made):
    """how far each covering strand's surface stands out of the shape (m), its lead and tucked end left out"""
    tree, flip = shape_tree(ob)
    out = []
    for o in made:
        for p in o.data.splines[0].points[4:-6]:
            q = Vector(p.co[:3])
            loc, nrm, _i, d = tree.find_nearest(q)
            out.append((1 if (q - loc).dot(nrm) > 0 else -1) * flip * d + p.radius)
    return sorted(out)


def messy_ball(name, at):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=.03)
    rnd = random.Random(1)
    for v in bm.verts:
        v.co += Vector([rnd.uniform(-.001, .001) for _ in range(3)])
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if rnd.random() < .4])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = at
    return ob


def test_any_shape():
    """the coil itself on each shape (no cap or head to press it onto: hs.bun's pressing is held to it above)"""
    clear()
    h = head()
    bpy.context.scene.hs_surface = None
    shapes = []
    for preset in bb.PRESETS:
        ob = hs.bun_shape(preset.title(), preset, BASE, AXIS)
        if preset in ("BALL", "CHIGNON"):  # modelled a little: read off its mesh, not as the exact ball
            ob.data.vertices[0].co.x += 1e-5
            ob.data.update()
        shapes.append((preset, ob))
    mine = messy_ball("Mine", BASE + AXIS * .035)
    hs.bun_shape("Mine", mine)
    shapes.append(("MINE (closed)", mine))
    for label, ob in shapes:
        for style in ("BRAID", "ROPE"):
            t = time.perf_counter()
            made = hs.cover(ob, style, width_top=.012, width_end=.009)
            dt = time.perf_counter() - t
            o = outside(ob, made)
            p95 = o[int(.95 * len(o))]
            # how far up: the vertex of the shape nearest the coil's last point before the tuck, in edges from the root
            co, hops, _f = bb._world_mesh(ob)
            path, _out = bb.coil(ob, dict(bb.settings(ob)))
            end = path[-5]
            ok = [i for i, x in enumerate(hops) if x < 1e8]
            i = min(ok, key=lambda i: (Vector(co[i]) - end).length)
            reach = hops[i] / max(hops[j] for j in ok)
            print(f"COVER {label:14s} {style:5s} {len(made)} strands, {len(path)} path points, outside the shape: 95 % "
                  f"within {p95 * 1000:.1f} mm (most {o[-1] * 1000:.1f}); the coil ends {reach * 100:.0f} % of the way "
                  f"from the root to the tip (in rings); drawn in {dt * 1000:.0f} ms")
            assert len(made) == (3 if style == "BRAID" else 4)
            assert p95 < (.004 if label in ("CHIGNON", "MINE (closed)") else .001), (label, style, p95)
            assert reach >= .6, (label, style, reach)


def test_gather():
    clear()
    h = head()
    bpy.context.scene.hs_cap = h
    ob = hs.bun_shape("Funnel", "FUNNEL", BASE, AXIS, scalp=h, gather=True)
    g = ob[bb.GATHER]
    assert g.type == "EMPTY" and abs((g.matrix_world.translation - CENTRE).length - HEAD) < 1e-3
    hair = hs.hair("Hair Funnel", "Funnel", children=0, clump=0, trim=0, frizz=0, noise=0)
    gs = guides(hair)
    on = [abs((p[0] - CENTRE).length - HEAD) for p in gs]
    near = [(p[0] - g.matrix_world.translation).length for p in gs]
    print(f"GATHER Smooth: {len(gs)} guides; roots at most {max(on) * 1000:.2f} mm off the scalp, within "
          f"{max(near) * 1000:.1f} mm of the gather point")
    assert max(on) < .001 and max(near) < .02, (max(on), max(near))
    # moved 2 cm along the scalp: the roots follow
    side = AXIS.orthogonal().normalized()
    bb.gather(ob, CENTRE + (AXIS + side * .22).normalized() * HEAD)
    gs2 = guides(hair)
    mid = lambda G: sum((p[0] for p in G), Vector()) / len(G)
    moved = (mid(gs2) - mid(gs)).length
    print(f"GATHER moved: the roots' middle moved {moved * 1000:.1f} mm")
    assert moved > .012 and max(abs((p[0] - CENTRE).length - HEAD) for p in gs2) < .001
    # a braid covering starts there: each strand's root on the scalp near it
    made = hs.cover(ob, "BRAID", width_top=.012, width_end=.009)
    starts = [(pts(o)[0] - ob[bb.GATHER].matrix_world.translation).length for o in made]
    print(f"GATHER Braid: the strands start {max(starts) * 1000:.1f} mm or nearer from the gather point")
    assert max(starts) < .01, starts
    # Gathered hair from a point: locks on the scalp from there to the gather point
    gf = bb.gathered_from(ob)
    made = hs.cover(ob)
    locks = [o for o in made if "_gather" in o.name]
    assert len(locks) == bb.settings(ob)["gathered"], len(locks)
    first = [(pts(o)[0] - gf.matrix_world.translation).length for o in locks]
    print(f"GATHERED hair: {len(locks)} locks from {max(first) * 1000:.1f} mm or nearer the point")
    assert max(first) < .02
    bb.ungather(ob)
    assert not [o for o in hs.cover(ob) if "_gather" in o.name]
    # the Hair Shapes tool's Root End Tips At takes the gather point: a curve's end nearer it is its tip
    oc = importlib.import_module("scripts.hairmesh.blender.ops_curves")
    gp = ob[bb.GATHER].matrix_world.translation
    line = [gp + Vector((0, 0, .08)) * (1 - k / 9) for k in range(10)]  # from above down to the gather point
    assert oc.root_score(line, None, "TIPS_AT", ob[bb.GATHER]) > 0 and oc.root_score(line[::-1], None, "TIPS_AT",
                                                                                     ob[bb.GATHER]) < 0


def test_redraw_and_hair():
    clear()
    h = head()
    bpy.context.scene.hs_cap = h
    bpy.context.scene.cursor.location = BASE + AXIS * .01
    assert bpy.ops.hair_shapes.add_bun(shape="TOPKNOT", covering="BRAID", gather_point=True) == {"FINISHED"}
    ob = bpy.context.active_object
    coll = ob.users_collection[0]
    assert ob.hs_cover.style == "BRAID" and len(bb.made_for(ob)) == 3 and ob.get(bb.GATHER) is not None
    assert bpy.ops.hair_shapes.cover_hair(section=coll.name) == {"FINISHED"}
    hair = bb.hair_of(ob)[0]
    assert hair.name == f"Hair {coll.name}"
    before = [pts(o) for o in bb.made_for(ob)]
    top = lambda: max((p - BASE).dot(AXIS) for g in guides(hair) for p in g)
    t0 = top()
    addon._cover_update(bpy.context)  # nothing changed: nothing drawn
    assert [pts(o) for o in bb.made_for(ob)] == before
    # in Edit Mode: the shape is noted, nothing is drawn until it is left
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    bm = bmesh.from_edit_mesh(ob.data)
    zt = max(v.co.z for v in bm.verts)
    for v in bm.verts:
        if v.co.z > zt * .5:
            v.co.z += .015
    bmesh.update_edit_mesh(ob.data)
    bpy.context.view_layer.update()
    assert ob.name in bb.PENDING, bb.PENDING
    assert addon._cover_update(bpy.context) == [] and [pts(o) for o in bb.made_for(ob)] == before
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    assert addon._cover_update(bpy.context) == [ob.name]
    t1 = top()
    print(f"REDRAW: the knot pulled out 15 mm, its hair now reaches {(t1 - t0) * 1000:.1f} mm further")
    assert t1 > t0 + .008, (t0, t1)
    assert addon._cover_update(bpy.context) == []  # drawn: not again

    def cost(label):
        """one change of the shape: the shape's own update, the covering drawn again, its hair grown again"""
        t = time.perf_counter()
        ob.location.x += .001
        bpy.context.view_layer.update()
        t_shape = time.perf_counter() - t
        t = time.perf_counter()
        hs.cover(ob)
        t_draw = time.perf_counter() - t
        t = time.perf_counter()
        bpy.context.view_layer.update()
        t_hair = time.perf_counter() - t
        print(f"COST {label}: while you drag, the shape {t_shape * 1000:.0f} ms (its hair is not grown again); "
              f"after, the covering drawn again {t_draw * 1000:.0f} ms, then its hair (Braided Bun's: 28 guides a "
              f"strand, 90 children, Viewport {bpy.context.scene.hs_viewport:.1f}) {t_hair * 1000:.0f} ms")
    cost("Braid covering (Top knot, the button's 22 to 16.5 mm)")
    # Rope: a setting changed in the panel is drawn on the next tick
    ob.hs_cover.style = "ROPE"
    assert addon._cover_update(bpy.context) == [ob.name] and len(bb.made_for(ob)) == 4
    cost("Rope covering (4 strands)")
    # an undo (or a load) takes the shapes as they are: a change then is not drawn behind its back
    ob.location.x += .002
    bpy.context.view_layer.update()
    addon._cover_accept()
    assert addon._cover_update(bpy.context) == [] and not bb.PENDING
    ob.location.x += .002  # the next change is
    bpy.context.view_layer.update()
    assert addon._cover_update(bpy.context) == [ob.name]
    # Smooth again: the strands go, the shape grows the hair once more
    ob.hs_cover.style = "SMOOTH"
    addon._cover_update(bpy.context)
    assert not bb.made_for(ob) and ob.display_type == "TEXTURED"
    me = bb.evaluated(ob)
    assert bb.PREVIEW not in me.attributes or not any(v.value for v in me.attributes[bb.PREVIEW].data)
    # save and reload: the settings and the covering kept, and still drawn again on a change
    ob.hs_cover.style = "BRAID"
    ob.hs_cover.width_top = .015
    addon._cover_update(bpy.context)
    name, n = ob.name, len(bb.made_for(ob))
    path = os.path.join(tempfile.mkdtemp(), "cover.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    addon._cover_accept()
    ob = bpy.data.objects[name]
    assert ob.hs_cover.style == "BRAID" and abs(ob.hs_cover.width_top - .015) < 1e-6 and len(bb.made_for(ob)) == n
    assert addon._cover_update(bpy.context) == []
    ob.location.x -= .004
    bpy.context.view_layer.update()
    assert addon._cover_update(bpy.context) == [name]
    print(f"RELOAD: Braid kept ({n} strands), drawn again after a move")


def test_old_group():
    """a bun shape from 1.2.135 (AO Bun Shape version 1) is brought up to date with its values when it gets a covering"""
    clear()
    h = head()
    ob = hs.bun_shape("Ball", "BALL", BASE, AXIS, scalp=h, opening=.02, swirl=.3)
    md = bb.bun_modifier(ob)
    md.node_group["hs_version"] = 1
    md.node_group.name = bb.BUN_SHAPE + " (v1)"
    hs.cover(ob, "BRAID")
    assert md.node_group.get("hs_version") == bb.BUN_SHAPE_VERSION
    assert abs(bb.setting(md, "Opening") - .02) < 1e-6 and abs(bb.setting(md, "Swirl") - .3) < 1e-6
    assert bb.setting(md, "Scalp") == h and bb.setting(md, "Covered")
    print("OLD GROUP: brought up to date, its values kept")


if __name__ == "__main__":
    test_ball_is_hs_bun()
    test_any_shape()
    test_gather()
    test_redraw_and_hair()
    test_old_group()
    print("cover: all passed")
