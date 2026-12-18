# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/braid.py.

Live hanging braids (1.2.136): hs.braid_live() and Live Braid along Curve put the AO Braid Weave modifier on the
person's own curve, and the hair grows from the woven strands.

- The woven strands are braid()'s: the same three strands (to 0.05 mm) and radii along the same curve, with and
  without a hair cap; the tail locks are as many, as long and in the tail (their random lengths and leans are drawn
  by Blender, not Python, so they are checked loosely).
- Live Braid along Curve makes a section under the project's collection, the curve in it with its modifier, and
  hair growing from it; a second press on the same curve is refused.
- Moving a curve point moves the braid and its hair, in Object Mode and in Edit Mode, and after a save and reload.
- Light while editing hides the hair's modifiers after Shapes to Hair while the braid is dragged (guides only) and
  shows again just the ones it hid; off, it changes nothing.
The cost of one change of the curve is printed (COST lines)."""
import importlib
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
hs = addon.hs
bb = hs.bun_braid

CENTRE = Vector((0., 0., 1.5))
TAIL = .05
W = (.014, .010)


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.unregister()
    addon.register()


def sphere(name, radius):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=radius, matrix=Matrix.Translation(CENTRE))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def head():
    ob = sphere("Head", .09)
    bpy.context.scene.hs_surface = ob
    return ob


def path_at(s):
    """a braid hanging down the back of the head, swinging a little side to side"""
    return CENTRE + Vector((.012 * math.sin(3 * s), .095 + .03 * s * s, -.02 - .16 * s))


def curve(name, count):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(count - 1)
    for i, p in enumerate(sp.points):
        p.co = (*path_at(i / (count - 1)), 1.)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def woven(ob):
    """[(points, radii)] of the curve's woven strands, in world space"""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    geo = ev.evaluated_geometry()
    cv = geo.curves
    n = len(cv.points)
    pos, rad = np.empty(3 * n), np.empty(n)
    cv.attributes["position"].data.foreach_get("vector", pos)
    cv.attributes["radius"].data.foreach_get("value", rad)
    mw = np.array(ob.matrix_world)
    pos = pos.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    return [(pos[c.first_point_index:c.first_point_index + c.points_length],
             rad[c.first_point_index:c.first_point_index + c.points_length]) for c in cv.curves]


def guides(hair):
    """the hair's points (its modifiers as they are shown) and how many curves"""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = hair.evaluated_get(dg)
    geo = ev.evaluated_geometry()
    cv = geo.curves
    pos = np.empty(3 * len(cv.points))
    cv.attributes["position"].data.foreach_get("vector", pos)
    return len(cv.curves), pos.reshape(-1, 3)


def off(P, Q):
    """the farthest any point of P is from the polyline Q"""
    a, ab = Q[:-1], Q[1:] - Q[:-1]
    L = np.maximum((ab * ab).sum(1), 1e-18)
    far = 0.
    for p in P:
        t = np.clip(((p - a) * ab).sum(1) / L, 0., 1.)
        far = max(far, float(np.sqrt((((a + ab * t[:, None]) - p) ** 2).sum(1)).min()))
    return far


def length(P):
    return float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum())


def test_same_as_braid():
    for with_cap in (False, True):
        clear()
        hd = head()
        cap = sphere("Cap", .092) if with_cap else None
        cv = curve("Path", 300)  # dense: braid() smooths the points it is given, the modifier follows the curve
        bb.braid_live("Braid", cv, width=W, tail=TAIL, tail_locks=4, tail_stagger=0., scalp=cap, head=hd, tubes=False)
        live = woven(cv)
        pts = [path_at(i / 299) for i in range(300)]
        long = sum((q - p).length for p, q in zip(pts, pts[1:]))
        res = max(96, int(long / .002))
        path = hs._smooth(pts, res)
        d = (path[-1] - path[-2]).normalized()
        tail = [path[-1] + d * (TAIL * k / 8) + Vector((0, 0, -TAIL * .15 * (k / 8) ** 2)) for k in range(9)]
        obs = hs.braid("Old", pts, width=W, turns=max(2., long / (5. * sum(W) / 2)), tail=tail, tail_locks=4,
                       resolution=res, up=lambda p: (p - CENTRE).normalized(), root=cap, tail_stagger=0.)
        old = [(np.array([o.matrix_world @ Vector(p.co[:3]) for p in o.data.splines[0].points]),
                np.array([p.radius for p in o.data.splines[0].points])) for o in obs]
        assert len(live) == len(old) == 7, (len(live), len(old))
        for k in range(3):
            (P, rp), (Q, rq) = live[k], old[k]
            far = max(off(P, Q), off(Q, P))
            assert len(P) == len(Q) and far < 5e-5, (k, len(P), len(Q), far)
            assert np.abs(rp - rq).max() < 1e-6, (k, np.abs(rp - rq).max())
        print(f"strands {'on a cap' if cap else 'no cap'}: {len(live[0][0])} points each, at most "
              f"{1000 * max(max(off(live[k][0], old[k][0]), off(old[k][0], live[k][0])) for k in range(3)):.3f} mm "
              "off braid()'s")
        longest = max(length(q) for q, _r in old[3:])
        for P, r in live[3:]:
            assert .4 * longest < length(P) < 1.2 * longest, (length(P), longest)
            assert r.max() < W[1] * .35, r.max()
            tip = P[-1]
            assert np.linalg.norm(tip - np.array(path[-1])) < TAIL * 1.1 + W[1], np.linalg.norm(tip - np.array(path[-1]))
            if cap is not None:  # from the scalp, down inside the braid
                assert np.linalg.norm(P[0] - live[0][0][0]) < W[0], np.linalg.norm(P[0] - live[0][0][0])
        print(f"tail locks: {len(live) - 3}, {', '.join(f'{1000 * length(P):.0f}' for P, _r in live[3:])} mm long "
              f"(braid()'s {', '.join(f'{1000 * length(q):.0f}' for q, _r in old[3:])})")
    print("Same as braid() passed")


def make_live():
    """A head, a cap, a curve and Live Braid along Curve on it (few children)."""
    clear()
    hd = head()
    cap = sphere("Cap", .092)
    cap.name = "HairCap"
    bpy.context.scene.hs_cap = cap
    cv = curve("Path", 6)
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = cv
    cv.select_set(True)
    return hd, cap, cv


def grow_on(cv, **kw):
    """Live Braid along Curve makes the shape alone (1.2.149): its hair from the section's Grow Hair, with the braid
    buttons' settings (cover_hair, as Grow Hair grows it)"""
    coll = addon._section_of(cv)
    assert not hs.grown_from(coll), "Live Braid along Curve grew hair itself"
    assert bpy.ops.hair_shapes.cover_hair(section=coll.name, **kw) == {"FINISHED"}
    return hs.grown_from(coll)


def test_operator():
    hd, cap, cv = make_live()
    assert bpy.ops.hair_shapes.braid_live(guides=4, children=2) == {"FINISHED"}
    coll = addon._section_of(cv)
    assert addon.grow.covered(coll)[0] == cv  # Grow Hair grows it with the braid buttons' settings
    assert cv.modifiers.get("Lock Tube") is not None, "the braid shows as tubes until it has hair"
    grow_on(cv, guides=4, children=2)
    md = bb.weave_modifier(cv)
    assert md is not None and cv.modifiers[0] == md and md.show_in_editmode
    coll = addon._section_of(cv)
    assert coll is not None and coll.get(bb.KIND) == "braid", coll
    parent = hs.project_collection() if hasattr(hs, "project_collection") else None
    shapes = bpy.context.scene.hs_shapes or parent or bpy.data.collections.get(hs.SHAPES)
    assert coll.name in shapes.children, (coll.name, shapes.name)
    assert bb.setting(md, "Scalp") == cap and bb.setting(md, "Head") == hd
    hair = hs.grown_from(coll)
    assert len(hair) == 1, hair
    n, P = guides(hair[0])
    assert n > 0, n
    assert addon.HS_PT_braid.poll(bpy.context)
    assert not addon.HS_OT_braid_live.poll(bpy.context)  # a live braid already
    assert bpy.ops.hair_shapes.braid.poll()  # the fixed braid stays
    print(f"Live Braid along Curve: section {coll.name} under {shapes.name}, {hair[0].name} with {n} curves")
    print("Operator passed")


def moved_end(cv, hair, by, edit=False):
    """move the curve's last point by `by`; (how far the hair moved at most, the woven strands' nearest point to
    where the braid now ends)"""
    _n, before = guides(hair)
    sp = cv.data.splines[0]
    if edit:
        bpy.context.view_layer.objects.active = cv
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.curve.select_all(action="DESELECT")
        sp = cv.data.splines[0]
        sp.points[-1].select = True
        bpy.ops.transform.translate(value=by)
        bpy.ops.object.mode_set(mode="OBJECT")
        sp = cv.data.splines[0]
    else:
        sp.points[-1].co = (*(Vector(sp.points[-1].co[:3]) + Vector(by)), 1.)
        cv.data.update_tag()
    _n, after = guides(hair)
    end = cv.matrix_world @ Vector(sp.points[-1].co[:3])
    near = min(float(np.linalg.norm(P - np.array(end), axis=1).min()) for P, _r in woven(cv)[:3])
    moved = float(np.abs(after - before).max()) if after.shape == before.shape else float("inf")
    return moved, near, end


def test_follow_and_reload():
    _hd, _cap, cv = make_live()
    assert bpy.ops.hair_shapes.braid_live() == {"FINISHED"}
    hair = grow_on(cv, guides=4, children=2)[0]
    moved, near, _end = moved_end(cv, hair, (.03, 0., 0.))
    assert moved > .02 and near < W[1], (moved, near)
    print(f"Object Mode: the end moved 30 mm, the hair up to {1000 * moved:.0f} mm; the braid ends "
          f"{1000 * near:.1f} mm from it")
    try:
        moved, near, _end = moved_end(cv, hair, (-.02, 0., 0.), edit=True)
        assert moved > .012 and near < W[1], (moved, near)
        print(f"Edit Mode (G): the end moved 20 mm, the hair up to {1000 * moved:.0f} mm; the braid ends "
              f"{1000 * near:.1f} mm from it")
    except RuntimeError as e:  # transform needs a window
        print(f"Edit Mode move not run here: {e}")
        if cv.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
    md = bb.weave_modifier(cv)
    bb.setting(md, "Tail", .08)
    hair_name, curve_name = hair.name, cv.name
    n0, P0 = guides(hair)
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "braid.blend")
        bpy.ops.wm.save_as_mainfile(filepath=f)
        bpy.ops.wm.open_mainfile(filepath=f)
    cv, hair = bpy.data.objects[curve_name], bpy.data.objects[hair_name]
    md = bb.weave_modifier(cv)
    assert md is not None and abs(bb.setting(md, "Tail") - .08) < 1e-6
    n1, P1 = guides(hair)
    assert n1 == n0 and np.abs(P1 - P0).max() < 1e-5, (n0, n1)
    moved, near, _end = moved_end(cv, hair, (0., .02, 0.))
    assert moved > .012 and near < W[1], (moved, near)
    print(f"after a save and reload: Tail kept, the same {n1} curves; a point moved 20 mm moved the hair "
          f"{1000 * moved:.0f} mm")
    print("Follow and reload passed")


def test_light():
    _hd, _cap, cv = make_live()
    assert bpy.ops.hair_shapes.braid_live() == {"FINISHED"}
    hair = grow_on(cv, guides=4, children=40)[0]
    shown = [m.name for m in hair.modifiers if m.show_viewport]
    hair.modifiers[2].show_viewport = False  # hidden by the person: stays hidden
    kept_hidden = hair.modifiers[2].name
    bpy.context.view_layer.objects.active = cv
    changed = addon._light_update(bpy.context, True)
    assert changed == [hair], changed
    assert [m.name for m in hair.modifiers if m.show_viewport] == [hair.modifiers[0].name]
    n_light, _P = guides(hair)
    assert addon._light_update(bpy.context, True) == []  # already light
    assert addon._light_update(bpy.context, False) == [hair]
    now = [m.name for m in hair.modifiers if m.show_viewport]
    assert now == [s for s in shown if s != kept_hidden], (now, shown)
    assert bb.LIGHT not in hair
    hair.modifiers[2].show_viewport = True
    n_full, _P = guides(hair)
    assert n_full > n_light, (n_full, n_light)
    assert addon._light_tick() == .1 and not addon._dragging(bpy.context)  # no window here: nothing dragged
    bpy.context.scene.hs_light_edit = False
    assert addon._light_update(bpy.context, True) == []
    bpy.context.scene.hs_light_edit = True
    bpy.context.view_layer.objects.active = hair  # dragging the hair itself: not a shape
    assert addon._light_update(bpy.context, True) == []
    print(f"Light while editing: {n_light} guides while dragged, {n_full} curves after; a modifier hidden by hand "
          "stayed hidden")
    print("Light passed")


def test_cost():
    hd, cap, cv = make_live()
    assert bpy.ops.hair_shapes.braid_live() == {"FINISHED"}
    hair = grow_on(cv)[0]  # the panel's defaults: 28 guides a strand, 90 children
    sp = cv.data.splines[0]
    base = Vector(sp.points[3].co[:3])

    def nudge(k):
        sp.points[3].co = (*(base + Vector((.002 * (k % 3), 0., 0.))), 1.)
        cv.data.update_tag()

    def per_change(fn):
        fn(0)
        t = time.perf_counter()
        for k in range(1, 6):
            fn(k)
        return 1000 * (time.perf_counter() - t) / 5

    def weave_only(k):
        nudge(k)
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        cv.evaluated_get(dg).evaluated_geometry()

    hair.hide_viewport = True
    print(f"COST the weave alone (AO Braid Weave, {sum(len(P) for P, _r in woven(cv))} points): "
          f"{per_change(weave_only):.1f} ms per change")
    hair.hide_viewport = False
    bpy.context.view_layer.objects.active = cv
    addon._light_update(bpy.context, True)
    n, _P = guides(hair)
    print(f"COST with Light while editing (guides only, {n}): "
          f"{per_change(lambda k: (nudge(k), guides(hair))):.0f} ms per change")
    addon._light_update(bpy.context, False)
    n, _P = guides(hair)
    print(f"COST the whole hair ({n} curves at viewport share {bpy.context.scene.hs_viewport:.2f}): "
          f"{per_change(lambda k: (nudge(k), guides(hair))):.0f} ms per change")


test_same_as_braid()
test_operator()
test_follow_and_reload()
test_light()
test_cost()
print("Braid checks passed")
