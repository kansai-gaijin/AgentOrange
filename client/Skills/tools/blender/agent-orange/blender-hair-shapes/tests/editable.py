# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/editable.py.

Shape first, and old buns and braids made editable (1.2.149):
- Make Editable on a braid made with the Braid button (fixed strands; with a tail and tail locks, and without): a Live
  Braid on a curve along the path the strands were woven along (within PATH_TOL of it, both ways), with the old
  braid's widths, weave cycles, tail and tail locks; the old strands gone, the hair kept, reading the new strands.
- On a bun made with the Braided Bun button (braided, and twisted from 4 strands): a Ball bun shape with a Braid (Rope)
  covering at Set in 0, whose coil runs within BUN_TOL of the old one away from the scalp, PRESSED_TOL where bun()
  pressed it onto the scalp; its hair follows the covering.
- A bun wound with another Underside than 160 degrees is no Ball's: refused, nothing changed.
- Live Braid along Curve makes the shape alone (tubes shown); Grow Hair grows its hair with the braid buttons'
  settings. A covered bun's Grow Hair draws the covering again first when its shape changed.
- With a project, the Braid and Braided Bun buttons put their section under it and their hair in its Hair collection:
  Gather into Project finds nothing outside.
The head is a 9 cm sphere, the cap its skin above a hairline. The time Make Editable takes is printed (COST lines)."""
import importlib
import math
import sys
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
olds = hs.old_sections
grow = importlib.import_module("scripts.grow")
gathering = importlib.import_module("scripts.gather")

CENTRE = Vector((0., 0., 1.5))
HEAD = .09
PATH_TOL = .00012  # the braids' paths: measured 0.053 and 0.109 mm (at the tail braid's elastic)
# the buns' coils (the Braided Bun button's defaults) away from the scalp, and where bun() pressed them onto it
# (measured 1.2.157: braided 0.077 and 0.077 mm, twisted 0.025 and 0.338 mm). bun() pressed each point along the normal
# of the cap's nearest face; a point over the edge between two faces is equally near both, and which one answers goes
# by the last bits of the numbers: the true settings put the twisted bun's pressed coil 0.35 mm off the old one, and
# moving its ball a ten-thousandth of a millimetre moved it up to 0.36 mm. Make Editable cannot do better there without
# changing what bun() and cover() make.
BUN_TOL, PRESSED_TOL = .0001, .0005
SMALL = dict(guides=3, children=2)
CAUGHT = []
REAL_BRAID = hs.braid


def spy(name, points, *a, **k):
    """hs.braid, noting the path each braid is woven along (as it smooths it)"""
    CAUGHT.append(hs._smooth(points, k.get("resolution", 96)))
    return REAL_BRAID(name, points, *a, **k)


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.unregister()
    addon.register()
    hs.braid = spy


def sphere(name, keep=None):
    """the sphere, its vertices and faces in a fixed order: bmesh's create_uvsphere places the same vertices every run
    but numbers its faces (and where each face's loop starts) differently from run to run, and so which of two faces
    meeting at an edge a nearest-point lookup answers with, and the normal bun() pressed a coil along there. Up to
    1.2.153 the old buns here differed from run to run by tenths of a millimetre where pressed, and so did Make
    Editable's numbers (it gives the same on one file every time)."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=HEAD, matrix=Matrix.Translation(CENTRE))
    if keep is not None:
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep(f.calc_center_median())], context="FACES")
    verts = sorted(bm.verts, key=lambda v: tuple(v.co))
    at = {v: i for i, v in enumerate(verts)}
    faces = []
    for f in bm.faces:
        ids = [at[v] for v in f.verts]
        k = ids.index(min(ids))
        faces.append(tuple(ids[k:] + ids[:k]))  # (the winding kept)
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v.co) for v in verts], [], sorted(faces))
    me.update()
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def scene():
    clear()
    head = sphere("Head")
    cap = sphere("HairCap", lambda c: c.z > CENTRE.z - .025 + .035 * max(0., -(c.y - CENTRE.y) / HEAD) and
                 not (c.y < CENTRE.y - .06 and c.z < CENTRE.z + .045))
    sc = bpy.context.scene
    sc.hs_surface, sc.hs_cap = head, cap
    return head, cap


def activate(ob):
    vl = bpy.context.view_layer
    vl.update()
    for o in bpy.context.scene.objects:
        o.select_set(False)
    ob.select_set(True)
    vl.objects.active = ob


def strands(ob):
    return len(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.curves)


def drawn_curve(name, pts):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts):
        p.co = (*q, 1.)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    return ob


BRAIDS = {"Notail": ([CENTRE + Vector((.02, .095, -.01 - .03 * k)) + Vector((.004 * math.sin(k), .01 * k, 0.))
                      for k in range(6)], 0.),
          "Tail": ([CENTRE + Vector((-.03, .09, -.005 - .035 * k)) + Vector((.006 * math.cos(k), .012 * k, 0.))
                    for k in range(5)], .05)}


def test_braid(name):
    """a braid from the Braid button, made editable"""
    scene()
    pts, tail = BRAIDS[name]
    activate(drawn_curve(name, pts))
    CAUGHT.clear()
    assert bpy.ops.hair_shapes.braid(tail=tail, tail_locks=4 if tail else 0, **SMALL) == {"FINISHED"}
    orig = CAUGHT[-1]
    coll = bpy.data.collections["Braid"]
    hair = hs.grown_from(coll)
    assert len(hair) == 1
    old = olds.old_parts(coll)
    assert old is not None and len(old[0]) == 3 and len(old[1]) == (4 if tail else 0)
    activate(hair[0])  # the button: on the old braid's hair
    assert addon.HS_OT_make_editable.poll(bpy.context)
    t = time.perf_counter()
    assert bpy.ops.hair_shapes.make_editable() == {"FINISHED"}
    ms = 1000 * (time.perf_counter() - t)
    cv = bpy.context.active_object
    md = bb.weave_modifier(cv)
    assert md is not None and cv.name in coll.objects, cv.name
    assert olds.old_parts(coll) is None and not any(o.name.startswith("Braid_") for o in coll.objects)
    path = [cv.matrix_world @ Vector(p.co[:3]) for p in cv.data.splines[0].points]
    there, back = olds.path_gap(path, orig), olds.path_gap(orig, path)
    assert there < PATH_TOL and back < PATH_TOL, (there, back)
    w0, w1 = bb.setting(md, "Width Top"), bb.setting(md, "Width End")
    assert abs(w0 - .014) < 1e-6 and abs(w1 - .010) < 1e-6, (w0, w1)
    length = sum((q - p).length for p, q in zip(pts, pts[1:]))
    weave = max(2., length / (5. * .012))
    assert abs(bb.setting(md, "Weave Cycles") - weave) < .01 * weave, (bb.setting(md, "Weave Cycles"), weave)
    assert abs(bb.setting(md, "Tail") - tail) < .002, bb.setting(md, "Tail")
    assert bb.setting(md, "Tail Locks") == (4 if tail else 0)
    assert hs.grown_from(coll) == hair and strands(hair[0]) > 0  # the hair kept, on the woven strands
    print(f"COST Make Editable, braid {name}: {ms:.0f} ms; its path {1000 * there:.3f} mm from the old one, the old "
          f"{1000 * back:.3f} mm from it; weave {bb.setting(md, 'Weave Cycles'):.3f} (made with {weave:.3f}), tail "
          f"{1000 * bb.setting(md, 'Tail'):.1f} mm")


def old_bun(style="BRAID", under=160.0):
    """a bun from the Braided Bun button at the 3D cursor (on the scalp): (its section, the path it was wound along)"""
    _head, cap = scene()
    base = hs._onto(hs._surface(cap), CENTRE + Vector((.03, .08, .04)))[0]
    bpy.context.scene.cursor.location = base
    CAUGHT.clear()
    assert bpy.ops.hair_shapes.bun(style=style, under=under, **SMALL) == {"FINISHED"}
    return bpy.data.collections["Bun"], CAUGHT[-1]


def test_bun(style):
    coll, orig = old_bun(style)
    hair = hs.grown_from(coll)
    assert len(hair) == 1
    activate(olds.old_parts(coll)[0][0])  # the button: on a strand of the old bun
    CAUGHT.clear()
    t = time.perf_counter()
    assert bpy.ops.hair_shapes.make_editable() == {"FINISHED"}
    ms = 1000 * (time.perf_counter() - t)
    ob = bpy.context.active_object
    assert bb.bun_modifier(ob) is not None and ob.name in coll.objects
    st = bb.settings(ob)
    assert st["style"] == style.replace("TWIST", "ROPE") and st["set_in"] == 0.
    assert abs(st["width_top"] - .022) < 1e-6 and abs(st["width_end"] - .0165) < 1e-6
    assert style == "BRAID" or st["strands"] == 4
    assert olds.old_parts(coll) is None
    new = CAUGHT[-1]  # the covering's coil, as its braid was woven along it
    srf = hs._surface(bpy.context.scene.hs_cap)
    need = .022 * (.9 if style == "BRAID" else 1.)  # (how far bun() kept the coils off the scalp)
    off = [p for p in orig if (p - hs._onto(srf, p)[0]).dot(hs._onto(srf, p)[1]) > need + .001]
    free = olds.path_gap(off, new)
    there, back = olds.path_gap(new, orig), olds.path_gap(orig, new)
    assert free < BUN_TOL and there < PRESSED_TOL and back < PRESSED_TOL, (free, there, back)
    sub = bb.covering_collection(ob, make=False)
    assert bb.hair_of(ob) == hair and hs.grown_from(sub) == hair and strands(hair[0]) > 0
    print(f"COST Make Editable, {style.lower()} bun: {ms:.0f} ms; the old coil away from the scalp ({len(off)} of "
          f"{len(orig)} points) within {1000 * free:.3f} mm of the new one; all of it: the new {1000 * there:.3f} mm from "
          f"the old, the old {1000 * back:.3f} mm from it; turns {st['turns']} (0: as many as fit), start {st['start']}")
    # Grow Hair on it after the shape moved: the covering is drawn again first
    ob.location.z += .002
    bpy.context.view_layer.update()
    assert bb.stale(ob)
    before = coil_height(ob)
    assert bpy.ops.hair_shapes.cover_hair(section=coll.name, **SMALL) == {"FINISHED"}
    rose = coil_height(ob) - before
    assert not bb.stale(ob) and abs(rose - .002) < .0005, rose
    print("  Grow Hair after moving the shape: its covering was drawn again first")


def coil_height(ob):
    """the mean height of the covering's strands"""
    zs = [(o.matrix_world @ Vector(p.co[:3])).z for o in bb.made_for(ob) if o.type == "CURVE"
          for p in o.data.splines[0].points]
    return sum(zs) / len(zs)


def test_refused():
    """a bun wound from 140 degrees: no Ball's; left as it was"""
    coll, _orig = old_bun("BRAID", under=140.)
    names = sorted(o.name for o in coll.objects)
    activate(olds.old_parts(coll)[0][0])
    try:
        r = bpy.ops.hair_shapes.make_editable()
    except RuntimeError as e:  # (in the background an error report raises)
        r, why = {"CANCELLED"}, str(e)
    else:
        why = ""
    assert r == {"CANCELLED"}, r
    assert sorted(o.name for o in coll.objects) == names and olds.old_parts(coll) is not None
    print(f"Underside 140: refused, nothing changed ({why.strip().splitlines()[-1] if why else 'cancelled'})")


def test_live_braid_shape_first():
    scene()
    cv = drawn_curve("Path", BRAIDS["Notail"][0])
    activate(cv)
    assert bpy.ops.hair_shapes.braid_live() == {"FINISHED"}
    coll = addon._section_of(cv)
    assert not hs.grown_from(coll) and cv.modifiers.get("Lock Tube") is not None
    assert grow.covered(coll)[0] == cv
    assert bpy.ops.hair_shapes.cover_hair(section=coll.name, **SMALL) == {"FINISHED"}
    hair = hs.grown_from(coll)
    assert len(hair) == 1 and strands(hair[0]) > 0 and cv.modifiers.get("Lock Tube") is None
    print("Live Braid along Curve: the shape alone, shown as tubes; Grow Hair grew it")


def test_project_buttons():
    """with a project the old buttons' hair goes into its Hair collection"""
    head, cap = scene()
    activate(head)
    assert bpy.ops.hairmesh.new_project(name="hair", use_head=True) == {"FINISHED"}
    sc = bpy.context.scene
    sc.hs_surface, sc.hs_cap = head, cap
    project = sc.hs_shapes
    assert project is not None
    activate(drawn_curve("Path", BRAIDS["Notail"][0]))
    assert bpy.ops.hair_shapes.braid(tail=0., tail_locks=0, **SMALL) == {"FINISHED"}
    sc.cursor.location = hs._onto(hs._surface(cap), CENTRE + Vector((.03, .08, .04)))[0]
    assert bpy.ops.hair_shapes.bun(**SMALL) == {"FINISHED"}
    hc = grow.hair_collection(project, make=False)
    assert hc is not None
    for sec, name in (("Braid", "Hair Braid"), ("Bun", "Hair Bun")):
        assert sec in project.children, (sec, [c.name for c in project.children])
        assert [c.name for c in bpy.data.objects[name].users_collection] == [hc.name], name
    assert gathering.notice(gathering.outside(bpy.context)) is None, gathering.notice(gathering.outside(bpy.context))
    # and Make Editable keeps them there
    activate(bpy.data.objects["Hair Braid"])
    assert bpy.ops.hair_shapes.make_editable() == {"FINISHED"}
    assert [c.name for c in bpy.data.objects["Hair Braid"].users_collection] == [hc.name]
    assert gathering.notice(gathering.outside(bpy.context)) is None
    print("with a project: Braid and Braided Bun's hair in its Hair collection; nothing outside it")


def main():
    for name in BRAIDS:
        test_braid(name)
    for style in ("BRAID", "TWIST"):
        test_bun(style)
    test_refused()
    test_live_braid_shape_first()
    test_project_buttons()
    print("editable: all passed")


main()
