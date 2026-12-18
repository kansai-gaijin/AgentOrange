# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/grow.py.

Grow Hair (1.2.147): one button for both kinds of section.
- On a drawn section and on lock sections (curve locks, a bun shape) it gives the same modifier stack and the same
  strand counts (strand_counts) as Strands from Hair Shapes and Convert Section with the same settings.
- A drawn section whose curves or walls changed since its meshes were built (or that was never built) is built first;
  one with no edits is not built again.
- A bun shape and a hanging (live) braid grow through it; a bun with a Rope covering grows from its rope.
- All sections: the sections without hair get it, the others keep theirs.
- The hair goes into the project's Hair collection, which the section tools never list; the meshes the hair grew from
  are drawn as wireframes."""
import importlib
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
hs = addon.hs
grow = importlib.import_module("scripts.grow")
shapes = importlib.import_module("scripts.shape_tools")
_pkg = shapes.tools()
session = importlib.import_module(_pkg.__name__ + ".blender.session")
edit = importlib.import_module(_pkg.__name__ + ".core.edit")
V3 = importlib.import_module(_pkg.__name__ + ".core.vec3").Vec3

CENTRE = Vector((0., 0., 1.5))
HEAD = .09
SMALL = dict(layer1=2, layer2=2, density=0, points=8)              # few strands: a weak machine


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


def project():
    return bpy.data.collections["Hair Shapes: hair"]


def root():
    return bpy.data.objects["Hair Shapes hair"]


def lines(around, n=3, step=.25):
    return [[at(HEAD + .004, math.radians(70 - 8 * k), around + d) for k in range(9)]
            for d in [step * (i - (n - 1) / 2) for i in range(n)]]


def group(name, around):
    """a drawn section, not built: three curves down the head from the crown and the walls between them"""
    with shapes.batch():
        gid = shapes.group(name)
        ids = [shapes.curve(gid, line) for line in lines(around)]
        shapes.walls(ids, segs=2, bulge=0.)
    return gid, ids


def stack(ob):
    """the hair's modifier stack: each modifier's name, node group (without Blender's .001) and input values"""
    out = []
    for md in ob.modifiers:
        ng = md.node_group if md.type == "NODES" else None
        vals = {}
        if ng is not None:
            for it in ng.interface.items_tree:
                if getattr(it, "in_out", "") != "INPUT" or it.socket_type == "NodeSocketGeometry":
                    continue
                try:
                    v = getattr(md.properties.inputs, it.identifier).value
                except AttributeError:
                    continue
                if isinstance(v, float):
                    v = round(v, 6)
                elif hasattr(v, "name"):
                    v = v.name
                elif hasattr(v, "__len__") and not isinstance(v, str):
                    v = tuple(round(x, 6) for x in v)
                vals[it.name] = v
        out.append((md.name, md.type, ng.name.split(".0")[0] if ng else None, sorted(vals.items(), key=str)))
    return out


def look(names):
    """(stacks, strand counts, parents, materials) of these hair objects"""
    obs = [bpy.data.objects[n] for n in names]
    counts = hs.strand_counts(obs, quiet=True)
    return ([stack(o) for o in obs], counts["strands"], counts["shown"], [o.parent for o in obs],
            [tuple(o.data.materials) for o in obs])


def drop(names):
    for n in names:
        ob = bpy.data.objects.get(n)
        if ob is not None:
            data = ob.data
            bpy.data.objects.remove(ob)
            if data.users == 0:
                bpy.data.hair_curves.remove(data)


def in_hair_collection(names):
    hc = grow.hair_collection(project(), make=False)
    assert hc is not None and hc.name in project().children
    for n in names:
        assert [c.name for c in bpy.data.objects[n].users_collection] == [hc.name], \
            (n, [c.name for c in bpy.data.objects[n].users_collection])


def tokens(gid):
    P = session.get_project(root())
    return sorted(o.get("hairmesh_token") for o in grow.mesh_objects(root(), P, gid))


def clear():
    for kind in (bpy.data.objects, bpy.data.collections, bpy.data.meshes, bpy.data.curves, bpy.data.hair_curves,
                 bpy.data.texts):
        for d in list(kind):
            kind.remove(d)
    bpy.context.scene.hs_shapes = bpy.context.scene.hs_surface = None


def setup():
    clear()
    sc = bpy.context.scene
    head = ball("Head", HEAD)
    activate(head)
    assert bpy.ops.hairmesh.new_project(name="hair", use_head=True) == {"FINISHED"}
    sc.hs_material = hs.hair_material("M_Hair")
    return head


def test_drawn_same_as_strands():
    """Grow Hair on a drawn group = Strands from Hair Shapes with the same settings (the meshes already built)."""
    gid, _ids = group("Bangs", 0.)
    shapes.convert(["Bangs"])
    assert bpy.ops.hair_shapes.shape_strands(group="Bangs", **SMALL) == {"FINISHED"}
    old = look(["Hair Bangs", "Strays Bangs"])
    before = tokens(gid)
    drop(["Hair Bangs", "Strays Bangs"])
    assert bpy.ops.hair_shapes.grow_hair(section="Bangs", **SMALL) == {"FINISHED"}
    new = look(["Hair Bangs", "Strays Bangs"])
    assert new[0] == old[0], "\n".join(map(str, (old[0], new[0])))
    assert new[1:] == old[1:], (old[1:], new[1:])
    assert tokens(gid) == before, "built again with no edits"
    in_hair_collection(["Hair Bangs", "Strays Bangs"])
    P = session.get_project(root())
    assert all(o.display_type == "WIRE" for o in grow.mesh_objects(root(), P, gid))
    assert strands("Hair Bangs") > 0
    print(f"drawn: {old[1]} strands render, {old[2]} shown, the same stack ({len(old[0][0])} modifiers)")
    return gid


def lock_section(name, around):
    coll = bpy.data.collections.new(name)
    project().children.link(coll)
    for k, d in enumerate((-.12, .12)):
        hs.lock(f"{name} {k}", [at(HEAD + .003, math.radians(20 - 12 * j), around + d) for j in range(6)],
                radii=(.006, .003), collection=name)
    return coll


def test_lock_same_as_convert():
    """Grow Hair on lock sections = Convert Section with the same settings: curve locks (Clumps) and a bun (Layers,
    a mesh shape: Smoothness 2 by kind)."""
    lock_section("Side", math.pi / 2)
    kw = dict(guides=3, children=2)
    assert bpy.ops.hair_shapes.convert(section="Side", **kw) == {"FINISHED"}
    old = look(["Hair Side", "Strays Side"])
    drop(["Hair Side", "Strays Side"])
    assert bpy.ops.hair_shapes.grow_hair(section="Side", **kw) == {"FINISHED"}
    new = look(["Hair Side", "Strays Side"])
    assert new == old, "\n".join(map(str, (old, new)))
    in_hair_collection(["Hair Side", "Strays Side"])
    print(f"curve locks: {old[1]} strands render, the same stack ({len(old[0][0])} modifiers)")
    base = at(HEAD, math.radians(30), math.pi)
    bun = hs.bun_shape("Bun", "BALL", base, (base - CENTRE).normalized(), scalp=bpy.data.objects["Head"])
    assert bun.users_collection[0].name in project().children
    kw = dict(density=0)
    assert bpy.ops.hair_shapes.convert(section="Bun", **kw) == {"FINISHED"}
    old = look(["Hair Bun", "Strays Bun"])
    drop(["Hair Bun", "Strays Bun"])
    assert bpy.ops.hair_shapes.grow_hair(section="Bun", **kw) == {"FINISHED"}
    new = look(["Hair Bun", "Strays Bun"])
    assert new == old, "\n".join(map(str, (old, new)))
    assert strands("Hair Bun") > 0 and bun.display_type == "WIRE"
    print(f"bun: {old[1]} strands render, the same stack ({len(old[0][0])} modifiers)")
    # a second Grow Hair on one section makes its hair again (no "Hair Bun.001")
    assert bpy.ops.hair_shapes.grow_hair(section="Bun", density=0, children=5) == {"FINISHED"}
    assert bpy.data.objects.get("Hair Bun.001") is None and bpy.data.objects.get("Strays Bun.001") is None
    assert len(hs.grown_from(bpy.data.collections["Bun"])) == 2


def test_builds_first():
    """A group never built, then one whose walls changed, is built by Grow Hair before its hair grows."""
    gid, ids = group("Back", math.pi * 0.75)
    assert not tokens(gid)
    assert bpy.ops.hair_shapes.grow_hair(section="Back", **SMALL) == {"FINISHED"}
    first = tokens(gid)
    assert len(first) == 1 and strands("Hair Back") > 0
    P = session.get_project(root())
    m = grow.mesh_objects(root(), P, gid)[0]
    verts = len(m.data.vertices)
    # a new curve and wall on its side: walls no mesh covers yet
    with shapes.batch():
        c = shapes.curve(gid, lines(math.pi * 0.75 + .5, n=1)[0])
        shapes.walls([ids[-1], c], segs=2, bulge=0.)
    assert bpy.ops.hair_shapes.grow_hair(section="Back", **SMALL) == {"FINISHED"}
    second = tokens(gid)
    assert second != first and len(grow.mesh_objects(root(), session.get_project(root()), gid)[0].data.vertices) > verts
    # a curve's points moved: its walls changed
    P = session.get_project(root())
    edit.moveAnchors(P, P.items[c].anchors[1:], V3(0., -.01, 0.))
    shapes._commit(root(), P)
    plan = grow.build_plan(root(), session.get_project(root()), gid)
    assert plan[1] == "changed", plan
    assert bpy.ops.hair_shapes.grow_hair(section="Back", **SMALL) == {"FINISHED"}
    third = tokens(gid)
    assert third != second
    # nothing changed: not built again, the hair made again
    hair = bpy.data.objects["Hair Back"].as_pointer()
    assert bpy.ops.hair_shapes.grow_hair(section="Back", **SMALL) == {"FINISHED"}
    assert tokens(gid) == third and strands("Hair Back") > 0
    assert bpy.data.objects["Hair Back"].as_pointer() != hair
    print("builds first: never built, new walls, moved points; nothing changed: not built again")


def test_braid_and_all():
    """A hanging braid grows through Grow Hair; All grows the sections without hair and keeps the rest."""
    cu = bpy.data.curves.new("Path", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    pts = [at(HEAD + .006, math.radians(-10 - 10 * k), -math.pi / 2) for k in range(6)]
    sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts):
        p.co = (*q, 1.)
    path = bpy.data.objects.new("Path", cu)
    bpy.context.scene.collection.objects.link(path)
    sc = bpy.context.scene
    hs.braid_live("Braid", path, scalp=sc.hs_cap, head=sc.hs_surface, collection="Braid", tubes=False)
    assert "Braid" in project().children
    group("Crown", -math.pi / 4)
    kept = {n: bpy.data.objects[n].as_pointer() for n in ("Hair Bangs", "Hair Side", "Hair Bun", "Hair Back")}
    assert bpy.ops.hair_shapes.grow_hair(section=grow.ALL, guides=3, children=2, **SMALL) == {"FINISHED"}
    assert strands("Hair Braid") > 0 and strands("Hair Crown") > 0
    assert {n: bpy.data.objects[n].as_pointer() for n in kept} == kept
    in_hair_collection(["Hair Braid", "Hair Crown", *kept])
    # the section tools never list the Hair collection
    hc = grow.hair_collection(project(), make=False)
    locks, drawn = addon._lock_sections(project())
    assert hc not in locks and hc not in drawn
    assert hc.name not in [i[0] for i in addon._section_choices(None, bpy.context)]
    assert hc.name not in [i[0] for i in grow._choices(None, bpy.context)]
    assert bpy.ops.hair_shapes.hide_shapes() == {"FINISHED"}
    top = bpy.context.view_layer.layer_collection.children[project().name]
    assert not top.children[hc.name].hide_viewport
    print("braid and All: grown; the hair kept where it was; the Hair collection is never a section")


def test_covered():
    """A bun with a Rope covering grows from its rope through Grow Hair (cover_hair's hair), not from the shape."""
    base = at(HEAD, math.radians(40), -math.pi * 0.6)
    bun = hs.bun_shape("Roped", "BALL", base, (base - CENTRE).normalized(), scalp=bpy.data.objects["Head"])
    hs.bun_braid.cover(bun, "ROPE")
    coll = bun.users_collection[0]
    assert grow.covered(coll)[0] == bun
    assert bpy.ops.hair_shapes.grow_hair(section=coll.name) == {"FINISHED"}
    hair = bpy.data.objects[f"Hair {coll.name}"]
    sub = hs.bun_braid.covering_collection(bun, make=False)
    assert sub is not None and hs.grown_from(sub) == [hair] and hair not in hs.grown_from(coll)
    assert strands(hair.name) > 0
    in_hair_collection([hair.name])
    # again on its own: made again, not doubled
    assert bpy.ops.hair_shapes.grow_hair(section=coll.name) == {"FINISHED"}
    assert len(hs.bun_braid.hair_of(bun)) == 1
    print(f"covered bun: Hair {coll.name} grows from its rope")


def test_panel():
    """Grow Hair is on the Hair tab's 4 Grow Hair panel in place of Convert Section and Strands from Hair Shapes,
    whose ids stay registered."""
    import inspect
    src = inspect.getsource(addon.HS_PT_grow.draw)
    assert "grow.draw_grow" in src and "shape_strands" not in src and "HS_MT_convert_section" not in src
    assert hasattr(bpy.ops.hair_shapes, "convert") and hasattr(bpy.ops.hair_shapes, "shape_strands")
    assert bpy.types.HAIR_SHAPES_OT_grow_hair.bl_label == "Grow Hair"


def main():
    test_panel()
    setup()
    test_drawn_same_as_strands()
    test_lock_same_as_convert()
    test_builds_first()
    test_braid_and_all()
    test_covered()
    print("grow: all passed")


try:
    main()
finally:
    addon.unregister()
