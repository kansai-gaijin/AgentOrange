# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/gather.py.

Gather into Project (1.2.148) on a file made the old way: a HairShapes collection at the top of the scene (a coded
lock in it, and a section with its hair, strays and a bake), then a Hair Shapes project with a drawn group whose hair
sits loose in the Scene Collection.
- The Project panel's notice names what is outside: "HairShapes (1 section), 5 hair objects".
- Gather into Project moves HairShapes under the project (its eyes as they were) and the hair into the project's
  Hair collection; report() and every hair object's strands are the same before and after, and after a save and
  reload; the bake still finds its source (unbake).
- The whole gather is one undo step: one Ctrl+Z puts the file back as it was. (A script's operator call pushes no
  undo step, so the test pushes the one a click pushes, then undoes once.)"""
import importlib
import math
import os
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
hs = addon.hs
grow = importlib.import_module("scripts.grow")
gather = importlib.import_module("scripts.gather")
shapes = importlib.import_module("scripts.shape_tools")
shapes.tools()

CENTRE = Vector((0., 0., 1.5))
HEAD = .09
HAIR = ["Hair Side", "Strays Side", "Hair Side (baked)", "Hair Bangs", "Strays Bangs"]


def ball(name, radius, centre=CENTRE):
    bm = bmesh.new()
    bm.loops.layers.uv.new("UVMap")                                 # (a bake attaches to the head by its UVs)
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=radius, matrix=Matrix.Translation(centre),
                              calc_uvs=True)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def at(radius, up, around):
    return CENTRE + Vector((radius * math.cos(up) * math.cos(around), radius * math.cos(up) * math.sin(around),
                            radius * math.sin(up)))


def activate(ob):
    vl = bpy.context.view_layer
    vl.update()
    for o in bpy.context.scene.objects:
        o.select_set(False)
    ob.select_set(True)
    vl.objects.active = ob


def layer(name):
    def find(lc):
        if lc.collection.name == name:
            return lc
        for ch in lc.children:
            got = find(ch)
            if got is not None:
                return got
        return None
    return find(bpy.context.view_layer.layer_collection)


def old_file():
    """HairShapes at the top of the scene with a section, its hair, strays and a bake; then a project whose drawn
    group's hair sits loose in the Scene Collection, as before 1.2.129 (and as Strands from Hair Shapes still does)."""
    for kind in (bpy.data.objects, bpy.data.collections, bpy.data.meshes, bpy.data.curves, bpy.data.hair_curves,
                 bpy.data.texts):
        for d in list(kind):
            kind.remove(d)
    sc = bpy.context.scene
    sc.hs_shapes = sc.hs_surface = None
    head = ball("Head", HEAD)
    hs.lock("Coded", [at(HEAD + .003, math.radians(10 - 10 * k), -math.pi / 2) for k in range(5)], radii=.004)
    for k, d in enumerate((-.12, .12)):
        hs.lock(f"Side {k}", [at(HEAD + .003, math.radians(20 - 12 * j), math.pi / 2 + d) for j in range(6)],
                radii=(.006, .003), collection="Side")
    side = bpy.data.collections["Side"]
    sc.collection.children.unlink(side)
    bpy.data.collections[hs.SHAPES].children.link(side)
    assert hs.SHAPES in sc.collection.children
    hs.preview("Side", on=False)
    live = hs.hair("Hair Side", "Side", guides=3, children=2, points=8, parent=head)
    hs.strays("Strays Side", "Side", parent=head)
    hs.bake(live, head)
    layer("Side").hide_viewport = True                              # an eye turned off: it stays off
    assert gather.outside(bpy.context) is None                      # no project: no notice, nothing to gather into
    activate(head)
    assert bpy.ops.hairmesh.new_project(name="hair", use_head=True) == {"FINISHED"}
    lines = [[at(HEAD + .004, math.radians(70 - 8 * k), d) for k in range(9)] for d in (-.25, 0., .25)]
    with shapes.batch():
        gid = shapes.group("Bangs")
        shapes.walls([shapes.curve(gid, line) for line in lines], segs=2, bulge=0.)
    shapes.convert(["Bangs"])
    shapes.strands(["Bangs"], layers={"layer1": 2, "layer2": 2}, density=0, points=8, strays=True)
    for n in HAIR:
        assert n in sc.collection.objects, n
    return head


def strands():
    """every hair object's evaluated strands: how many, and the sum of their points (rounded). One disabled in
    viewports (the bake's source) is not evaluated by Blender, or only when something else makes it: its count
    (strand_counts, read without evaluating it) instead"""
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for n in HAIR:
        ob = bpy.data.objects[n]
        if ob.hide_viewport:
            out[n] = hs.strand_counts([ob], quiet=True)["strands"]
            continue
        cv = ob.evaluated_get(dg).data
        pts = [p.position for p in cv.points]
        out[n] = (len(cv.curves), len(pts), tuple(round(sum(v[i] for v in pts), 4) for i in range(3)))
    return out


def report():
    r = hs.report([bpy.data.objects[n] for n in HAIR], bpy.data.objects["Head"])
    return repr(r)


def project():
    return bpy.data.collections["Hair Shapes: hair"]


def gathered():
    sc = bpy.context.scene
    hc = grow.hair_collection(project(), make=False)
    assert hs.SHAPES in project().children and hs.SHAPES not in sc.collection.children
    assert hc is not None and hc.name in project().children
    for n in HAIR:
        assert [c.name for c in bpy.data.objects[n].users_collection] == [hc.name], n
    assert layer("Side").hide_viewport and not layer(hs.SHAPES).hide_viewport
    assert gather.notice(gather.outside(bpy.context)) is None
    assert [i[0] for i in addon._project_choices(None, bpy.context)] == [project().name]
    assert bpy.data.objects["Hair Side"].hide_viewport               # the bake's source stays hidden


def main():
    old_file()
    sc = bpy.context.scene
    assert sc.hs_shapes == project()
    what = gather.notice(gather.outside(bpy.context))
    assert what == "HairShapes (1 section), 5 hair objects", what
    before_strands, before_report = strands(), report()
    # one undo step: a marked step before, the gather, one undo
    sc["hs_test_marker"] = 1
    bpy.ops.ed.undo_push(message="marker 1")
    sc["hs_test_marker"] = 2
    bpy.ops.ed.undo_push(message="marker 2")
    assert bpy.ops.hair_shapes.gather() == {"FINISHED"}
    assert "UNDO" in bpy.types.HAIR_SHAPES_OT_gather.bl_options
    bpy.ops.ed.undo_push(message="Gather into Project")            # (what a click's UNDO flag does in a window;
    gathered()                                                      #  an operator called from a script pushes none)
    assert strands() == before_strands
    assert report() == before_report
    bpy.ops.ed.undo()
    sc = bpy.context.scene
    assert sc["hs_test_marker"] == 2, sc["hs_test_marker"]
    assert hs.SHAPES in sc.collection.children and hs.SHAPES not in project().children
    assert all(n in sc.collection.objects for n in HAIR)
    assert gather.notice(gather.outside(bpy.context)) == what
    assert strands() == before_strands
    print("one undo puts it back")
    # gather again, save, reload
    assert bpy.ops.hair_shapes.gather() == {"FINISHED"}
    gathered()
    path = os.path.join(tempfile.mkdtemp(), "gather.blend")
    bpy.ops.wm.save_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    gathered()
    assert strands() == before_strands
    assert report() == before_report
    # the bake still finds its source by name
    src = hs.unbake(bpy.data.objects["Hair Side (baked)"])
    assert src.name == "Hair Side" and not src.hide_viewport
    # nothing outside: the button is greyed out
    assert not bpy.ops.hair_shapes.gather.poll()
    print(f"gather: {what}; report() and the strands the same after the gather and after a reload")
    print("gather: all passed")


try:
    main()
finally:
    addon.unregister()
