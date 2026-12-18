# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/project.py.

One project for the whole head (1.2.129), and the Hair tab's section tools by the section's kind (1.2.130).

The Hair tab's Project and Head are the Hair Shapes project's: New Project and Set Head fill them, and the Head field
sets the project's head. Braid, Cards to Hair and hs.lock() put their sections under the project's collection,
where the Hair Shapes tools must leave them alone: their outliner, their collection tree (sync_collections) and a
save and reload. The hair of every section still grows after the reload.

A drawn section (a Hair Shapes group) is the project's: Delete Section takes it out of the project, so it does not
come back after a reload; Stack, Tubes and Hide leave it as it is; Convert Section refuses it.

The panels go in the order of the work, and Hair Shapes' Convert reads Build Meshes (1.2.131), its id unchanged."""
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
shapes = importlib.import_module("scripts.shape_tools")
_pkg = shapes.tools()
session = importlib.import_module(_pkg.__name__ + ".blender.session")
outliner = importlib.import_module(_pkg.__name__ + ".blender.ops_outliner")

CENTRE = Vector((0., 0., 1.5))
HEAD = .09


def ball(name, radius, centre=CENTRE):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=radius, matrix=Matrix.Translation(centre))
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def at(radius, up, around):
    """a point this far from the head's middle, `up` radians above level, `around` radians round from +x"""
    return CENTRE + Vector((radius * math.cos(up) * math.cos(around), radius * math.cos(up) * math.sin(around),
                            radius * math.sin(up)))


def activate(ob):
    vl = bpy.context.view_layer
    vl.update()
    for o in bpy.context.scene.objects:
        o.select_set(False)
    ob.select_set(True)
    vl.objects.active = ob


def strands(name):
    ob = bpy.data.objects[name]
    return len(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.curves)


def project_collection():
    return bpy.data.collections["Hair Shapes: hair"]


def drawn(name, around):
    """a drawn section: three curves down the side of the head from the crown, walls between them, converted"""
    lines = [[at(HEAD + .004, math.radians(70 - 8 * k), around + d) for k in range(9)] for d in (-.25, 0., .25)]
    with shapes.batch():
        gid = shapes.group(name)
        ids = [shapes.curve(gid, line) for line in lines]
        shapes.walls(ids, segs=2, bulge=0.)
    shapes.convert([name])
    shapes.strands([name], layers={"layer1": 2, "layer2": 2}, density=0, points=8)
    return gid


def card_object(name):
    """one hair card: a grid two quads across and six along, its root row (the lowest vertex numbers) on the scalp"""
    bm = bmesh.new()
    rows = [[bm.verts.new(at(HEAD + .002 + .004 * j, math.radians(30 - 6 * j), math.pi + .02 * (i - 1)))
             for i in range(3)] for j in range(7)]
    for j in range(6):
        for i in range(2):
            bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def clear():
    """an empty scene (not read_factory_settings: the add-on is registered by this script, not by the preferences)"""
    for kind in (bpy.data.objects, bpy.data.collections, bpy.data.meshes, bpy.data.curves, bpy.data.hair_curves,
                 bpy.data.texts):
        for d in list(kind):
            kind.remove(d)
    bpy.context.scene.hs_shapes = bpy.context.scene.hs_surface = None


def build():
    clear()
    sc = bpy.context.scene
    head = ball("Head", HEAD)
    other = ball("Other head", HEAD * 1.05)
    activate(head)
    assert bpy.ops.hairmesh.new_project(name="hair", use_head=True) == {"FINISHED"}
    root = bpy.data.objects["Hair Shapes hair"]
    # New Project fills the Hair tab: the project's collection, the project's head
    assert sc.hs_shapes == project_collection() and sc.hs_surface == head, (sc.hs_shapes, sc.hs_surface)
    assert session.head_object(root) == head
    # the Head field sets the project's head, and Set Head the Head field
    sc.hs_surface = other
    assert session.head_object(root) == other, session.head_object(root)
    activate(head)
    assert bpy.ops.hairmesh.set_head() == {"FINISHED"}
    assert sc.hs_surface == head and session.head_object(root) == head
    # the Project dropdown lists the project and picks it
    items = [i[0] for i in addon._project_choices(None, bpy.context)]
    assert items == [project_collection().name], items
    sc.hs_shapes = None
    assert bpy.ops.hair_shapes.use_project(project=project_collection().name) == {"FINISHED"}
    assert sc.hs_shapes == project_collection() and sc.hs_surface == head
    assert addon._project_label(bpy.context) == "hair"

    gid = drawn("Bangs", 0.)
    # a braid along a curve: a section under the project
    cu = bpy.data.curves.new("Path", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    pts = [at(HEAD + .006, math.radians(20 - 10 * k), math.pi / 2) for k in range(6)]
    sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts):
        p.co = (*q, 1.)
    path = bpy.data.objects.new("Path", cu)
    sc.collection.objects.link(path)
    activate(path)
    assert bpy.ops.hair_shapes.braid(guides=4, children=2, tail=0., tail_locks=0) == {"FINISHED"}
    braid = bpy.data.collections["Braid"]
    assert braid.name in project_collection().children, [c.name for c in project_collection().children]
    braid_objects = sorted(o.name for o in braid.all_objects)
    # cards: a section under the project too
    card = card_object("Card")
    activate(card)
    assert bpy.ops.hair_shapes.cards(children=2) == {"FINISHED"}
    assert "Cards Card" in project_collection().children
    # hs.lock() from code: HairShapes made under the project
    hs.lock("Coded", [at(HEAD + .003, math.radians(10 - 10 * k), -math.pi / 2) for k in range(5)], radii=.004)
    assert hs.SHAPES in project_collection().children and bpy.data.collections[hs.SHAPES].objects.get("Coded")
    # the Hair Shapes tools leave the braid alone: a new group syncs the collection tree, the outliner lists groups
    shapes.group("Side")
    assert braid.name in project_collection().children and sorted(o.name for o in braid.all_objects) == braid_objects
    P = session.get_project(root)
    names = {r.name for r in outliner.rows_of(bpy.context, P, root)[0]}
    assert "Bangs" in names and not names & {"Braid", "Cards Card", hs.SHAPES, "Hair Braid"}, names
    assert {it.name for it in P.items.values() if it.type == "group"} == {"Bangs", "Side"}
    assert strands("Hair Braid") > 0 and strands("Hair Cards Card") > 0 and strands("Hair Bangs") > 0
    section_tools(root)
    return gid, braid_objects


def refused(op, why, **kw):
    """the operator cancels, saying why (in background an error report raises)"""
    try:
        r = op(**kw)
    except RuntimeError as e:
        assert why in str(e), e
        return
    raise AssertionError(f"{op} did not refuse: {r}")


def coords(ob):
    return [tuple(round(c, 7) for c in v.co) for v in ob.data.vertices]


def curve_points(coll):
    return {o.name: [tuple(p.co) for sp in o.data.splines for p in sp.points]
            for o in bpy.data.collections[coll].all_objects if o.type == "CURVE"}


def section_tools(root):
    """1.2.130: Stack, Hide, Tubes, Convert Section and Delete Section on a project with both kinds of section."""
    sc = bpy.context.scene
    text = bpy.data.texts[root["hairmesh_text"]]
    saved = text.as_string()
    bangs = {o.name: coords(o) for o in bpy.data.collections["Bangs"].all_objects if o.type == "MESH"}
    assert len(bangs) == 2, bangs                                   # its live walls and its converted mesh
    looks = {o.name: o.display_type for o in bpy.data.collections["Bangs"].all_objects}
    # a lock section lying in the bangs' walls, after them in the Outliner: Stack lifts it over them
    over = hs.lock("Over", [at(HEAD + .004, math.radians(60 - 5 * k), .05) for k in range(9)], radii=.004,
                   collection="Over")
    coll = bpy.data.collections["Over"]
    sc.collection.children.unlink(coll)
    project_collection().children.link(coll)
    before = [tuple(p.co) for p in over.data.splines[0].points]
    braid = curve_points("Braid")
    assert bpy.ops.hair_shapes.stack() == {"FINISHED"}
    assert [tuple(p.co) for p in over.data.splines[0].points] != before, "Over was not lifted over the bangs"
    assert {o.name: coords(o) for o in bpy.data.collections["Bangs"].all_objects if o.type == "MESH"} == bangs
    assert text.as_string() == saved                                # the project's saved data is untouched
    assert curve_points("Braid") == braid                           # nothing under it
    # Hide: the lock sections, never the project's collection (the tool's curves would go too) or a drawn one
    assert bpy.ops.hair_shapes.hide_shapes() == {"FINISHED"}
    top = bpy.context.view_layer.layer_collection.children[project_collection().name]
    assert not top.hide_viewport and top.children["Braid"].hide_viewport and top.children["Over"].hide_viewport
    assert not top.children["Bangs"].hide_viewport and not top.children["Side"].hide_viewport
    # Tubes: on the lock sections; a drawn section's meshes are drawn as they were
    assert bpy.ops.hair_shapes.tubes(on=True) == {"FINISHED"}
    assert over.modifiers.get("Lock Tube") is not None and not top.children["Over"].hide_viewport
    assert {o.name: o.display_type for o in bpy.data.collections["Bangs"].all_objects} == looks
    assert bpy.ops.hair_shapes.tubes(on=False) == {"FINISHED"}
    # Convert Section: the section asked for, not the Outliner's active collection; never a drawn one
    bpy.context.view_layer.active_layer_collection = top.children["Braid"]
    refused(bpy.ops.hair_shapes.convert, "drawn with Hair Shapes", section="Bangs")
    refused(bpy.ops.hair_shapes.convert, "a whole Hair Shapes project", section=project_collection().name)
    assert bpy.ops.hair_shapes.convert(section="Over", guides=3, children=2, strays=False) == {"FINISHED"}
    assert strands("Hair Over") > 0 and bpy.data.objects.get("Hair Braid") is not None
    assert text.as_string() == saved
    # Delete Section on a drawn section: the group leaves the project with its meshes and hair
    activate(root)
    drawn("Fringe", 2.4)
    assert strands("Hair Fringe") > 0
    assert bpy.ops.hair_shapes.delete_section(section="Fringe") == {"FINISHED"}
    gone()


def gone():
    """the drawn section Fringe is gone, with its group, collection, meshes and hair"""
    root = bpy.data.objects["Hair Shapes hair"]
    P = session.get_project(root)
    assert "Fringe" not in {it.name for it in P.items.values() if it.type == "group"}
    assert bpy.data.collections.get("Fringe") is None and bpy.data.objects.get("Hair Fringe") is None
    left = [o.name for o in bpy.data.objects if o.get("hairmesh_group") == "Fringe" or o.name.startswith("Fringe")]
    assert not left, left


def after_reload(braid_objects):
    sc = bpy.context.scene
    head = bpy.data.objects["Head"]
    root = bpy.data.objects["Hair Shapes hair"]
    assert sc.hs_shapes == project_collection() and sc.hs_surface == head == session.head_object(root)
    braid = bpy.data.collections["Braid"]
    assert braid.name in project_collection().children
    assert sorted(o.name for o in braid.all_objects) == braid_objects
    for name in ("Hair Braid", "Hair Cards Card", "Hair Bangs"):
        assert strands(name) > 0, name
    # a Hair Shapes edit after the reload: the braid stays, and its hair still grows
    gone()
    activate(root)
    drawn("Back", math.pi)
    assert braid.name in project_collection().children and strands("Hair Braid") > 0 and strands("Hair Back") > 0
    gone()                                                          # a change to the project does not bring it back
    # the Head field still sets the project's head both ways after a reload
    other = bpy.data.objects["Other head"]
    sc.hs_surface = other
    assert session.head_object(root) == other
    activate(head)
    assert bpy.ops.hairmesh.set_head() == {"FINISHED"}
    assert sc.hs_surface == head == session.head_object(root)


def test_no_project():
    """Without a project nothing changes: HairShapes at the top of the scene, the dropdown lists it."""
    clear()
    hs.lock("Coded", [CENTRE + Vector((0., 0., HEAD + .01 * k)) for k in range(4)], radii=.004)
    assert hs.SHAPES in bpy.context.scene.collection.children
    assert [i[0] for i in addon._project_choices(None, bpy.context)] == [hs.SHAPES]
    assert addon._project_label(bpy.context) == f"{hs.SHAPES} (lock sections)"


def test_panels():
    """the sidebar's panels in their order (bl_order), and the new words on the same operators"""
    def order(tab):
        found = [c for c in bpy.types.Panel.__subclasses__() if getattr(c, "bl_category", "") == tab
                 and c.bl_region_type == "UI" and not getattr(c, "bl_parent_id", "") and c.__name__ != "HAIRMESH_PT_hidden"
                 and getattr(bpy.types, c.__name__, None) is c]
        return [c.bl_label for c in sorted(found, key=lambda c: getattr(c, "bl_order", 0))]
    # (1.2.146: one Hair tab in stage order; tests/panels.py checks it further)
    assert order("Hair") == ["1 Setup", "2 References", "3 Draw", "3 Draw: Outliner", "3 Draw: Selection",
                             "3 Draw: Viewport", "3 Draw: Braids, Buns, Cards", "4 Grow Hair", "4 Grow: Build Meshes",
                             "5 Style", "5 Style: Hair Settings", "5 Style: Hair Material", "6 Check",
                             "7 Bake & Export", "Hair Shapes Shortcuts"], order("Hair")
    assert order("Hair Shapes") == [], order("Hair Shapes")
    assert bpy.types.HAIRMESH_OT_convert.bl_idname == "hairmesh.convert"
    assert bpy.types.HAIRMESH_OT_convert.bl_label == "Build Hair Shapes Meshes"
    tool = importlib.import_module(_pkg.__name__ + ".blender.tool")
    assert tool.ACT["convert"][:3] == ("hairmesh.convert", "Build Meshes", "Build Meshes"), tool.ACT["convert"]
    for op in ("hair_shapes.convert", "hair_shapes.shape_strands", "hair_shapes.stack", "hair_shapes.delete_section",
               "hairmesh.convert", "hairmesh.confirm_conversion", "hairmesh.new_project", "hairmesh.set_head"):
        mod, name = op.split(".")
        assert hasattr(getattr(bpy.ops, mod), name), op


def main():
    test_panels()
    test_no_project()
    _gid, braid_objects = build()
    path = os.path.join(tempfile.mkdtemp(), "project.blend")
    bpy.ops.wm.save_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    after_reload(braid_objects)
    print("project: all passed")


try:
    main()
finally:
    addon.unregister()
