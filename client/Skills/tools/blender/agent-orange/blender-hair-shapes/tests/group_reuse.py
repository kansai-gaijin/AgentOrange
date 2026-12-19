# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup -t 2 --python-exit-code 1 -P tests/group_reuse.py.

A new project leaves an older groom's node groups alone (1.2.166). Up to 1.2.165 Grow Hair found each of the add-on's
node groups by its exact name. When the group under that name was older (AO Keep Out Of Head, HS Strand Layers, HS
Volume, AO Shapes to Hair, AO Even Roots, the hair material's groups, AO Bun Shape, AO Braid Weave), it renamed it
"<name> (vN)" and built the new one under the name. Every modifier of every older hair object in the file, hidden or
not, then showed the new name on its old group, and anything that found the group by its name got the new one. HS Thin
Tips, HS Clear Of and HS Clump Map were rebuilt in place instead, which changed the older hair itself (Thin Tips also
lost its modifiers' settings).

Made-up file: a ball head with two projects. The first ("old") is grown with Grow Hair and given Thin Tips, Clear Of,
big clumps, Volume and a hair material. Then its groups are made older: hs_version set back, and Thin Tips' Clump
Amount and Clear Of's ray cast taken out, as older versions built them. The old hair is hidden. A second project
("second") is grown with Grow Hair on the same head.

1. The old groups keep their names, contents and modifiers, and the old hair's modifier settings are unchanged. The
   new hair uses new groups named <name>.001, of this version. No "(v" name appears.
2. Growing again, in the second project or after a save and reload, reuses those .001 groups (no .002).
3. The Settings panel (its base names and millimetre fields), socket lookup and strand counts work on the .001 groups.
4. Explicit updates still move older hair on: update_keep_out, strand_layers, thin_tips, big_clumps,
   update_hair_material and a bun shape's up_to_date. The old groups stay as they were.
5. A guides group whose Even Roots is older is not patched in place: a new AO Shapes to Hair.001 is built.
6. Files from up to 1.2.165 are read as before: an old group named "<name> (v2)" is old, and a current one under the
   plain name is reused.

Every check is run and the failures listed together at the end."""
import importlib
import math
import os
import shutil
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
bb = hs.bun_braid
shapes = importlib.import_module("scripts.shape_tools")

CENTRE = Vector((0., 0., 1.5))
HEAD = .09
SMALL = dict(layer1=2, layer2=2, density=0, points=8, guides=3, children=2)  # few strands: a weak machine
FAILS = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


def ball(name, radius, centre=CENTRE):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=radius, matrix=Matrix.Translation(centre))
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def at(radius, up, around):
    return CENTRE + Vector((radius * math.cos(up) * math.cos(around), radius * math.cos(up) * math.sin(around),
                            radius * math.sin(up)))


def pick(*obs):
    vl = bpy.context.view_layer
    vl.update()
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    vl.objects.active = obs[0]


def drawn_group(name, around):
    with shapes.batch():
        gid = shapes.group(name)
        ids = [shapes.curve(gid, [at(HEAD + .004, math.radians(70 - 8 * k), around + d) for k in range(9)])
               for d in (-.25, 0., .25)]
        shapes.walls(ids, segs=2, bulge=0.)


def grow(section):
    assert bpy.ops.hair_shapes.grow_hair(section=section, **SMALL) == {"FINISHED"}, section
    return bpy.data.objects[f"Hair {section}"]


def tree_print(ng):
    """everything of a node group that a rename or a rebuild changes: name, version, interface, nodes, links"""
    items = [(i.item_type, getattr(i, "name", ""), getattr(i, "in_out", ""), getattr(i, "socket_type", ""),
              repr(getattr(i, "default_value", None))) for i in ng.interface.items_tree]
    nodes = sorted((n.name, n.bl_idname, getattr(getattr(n, "node_tree", None), "name", None),
                    tuple(repr(getattr(s, "default_value", None)) for s in n.inputs)) for n in ng.nodes)
    links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier)
                   for l in ng.links)
    return (ng.name, ng.get("hs_version"), tuple(items), tuple(nodes), tuple(links))


def modifier_print(ob):
    """each node modifier: its group (by identity and name) and every input's value"""
    out = []
    for md in ob.modifiers:
        if md.type != "NODES" or md.node_group is None:
            continue
        vals = []
        for i in md.node_group.interface.items_tree:
            if getattr(i, "in_out", "") == "INPUT" and i.socket_type != "NodeSocketGeometry":
                h = getattr(md.properties.inputs, i.identifier, None)
                v = getattr(h, "value", None)
                vals.append((i.name, v.name if isinstance(v, bpy.types.ID) else repr(v)))
        out.append((md.name, md.node_group.as_pointer(), md.node_group.name, tuple(vals)))
    return out


def group_of(ob, base):
    return next((m.node_group for m in ob.modifiers if m.type == "NODES" and m.node_group
                 and m.node_group.name.startswith(base)), None)


def named(base):
    """the groups of an add-on name: base, base.001 and so on, and an older version's base (vN)"""
    return sorted(g.name for g in bpy.data.node_groups if g.name == base or g.name.startswith((base + ".", base + " (v")))


def setup():
    sc = bpy.context.scene
    sc.hs_shapes = sc.hs_surface = sc.hs_material = None
    head = ball("Head", HEAD)
    pick(head)
    shapes.project(head, "old")
    return head


def make_old_project(head):
    """the first project, grown and given every kind of group; then its groups are made older"""
    drawn_group("Old Bangs", 0.)
    old = grow("Old Bangs")
    ear = ball("Ear", .01, CENTRE + Vector((0., HEAD, 0.)))
    hs.thin_tips(old, amount=.33, bias=2.5, clump_amount=.05, seed=4)
    hs.clear_of(old, ear, margin=.003)
    hs.big_clumps(old, size=.007, factor=.6)
    hs.fill_volume(old, amount=.4)
    mat = hs.hair_material("Old Mat")
    hs.use_material(old, mat)
    bun = hs.bun_shape("Old Bun", "BALL", at(HEAD, math.radians(30), math.pi), Vector((-1, 0, .5)).normalized(),
                       scalp=head)
    # older versions of each group, as files from before these versions have them
    for base, v in ((hs.KEEP_OUT, 2), (hs.LAYERS, 2), (hs.VOLUME, 0), (hs.CLUMP_MAP, 5), (bb.BUN_SHAPE, 1)):
        bpy.data.node_groups[base]["hs_version"] = v
    thin = group_of(old, hs.THIN)
    thin.interface.remove(next(i for i in thin.interface.items_tree if getattr(i, "name", "") == "Clump Amount"))
    clear = group_of(old, hs.CLEAR_OF)
    for n in [n for n in clear.nodes if n.bl_idname == "GeometryNodeRaycast"]:
        clear.nodes.remove(n)
    pick_group = mat.node_tree.nodes[hs.MAT_PICK].node_tree
    pick_group["hs_version"] = 1
    for o in (old, bpy.data.objects.get("Strays Old Bangs")):
        if o is not None:
            o.hide_set(True)
            o.hide_viewport = True
    return old, ear, mat, bun


def snapshot(objs, mat, bun):
    groups = {g.as_pointer(): tree_print(g) for g in bpy.data.node_groups}
    mods = {o.name: modifier_print(o) for o in objs}
    mat_groups = {n.name: n.node_tree.as_pointer() for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeGroup"}
    return groups, mods, mat_groups, bb.bun_modifier(bun).node_group.as_pointer()


def test_second_project(head, old, mat, bun):
    print("1. a second project leaves the old groups alone")
    olds = [old] + [o for o in (bpy.data.objects.get("Strays Old Bangs"),) if o is not None]
    before = snapshot(olds, mat, bun)
    old_ptrs = {base: group_of(old, base).as_pointer() for base in (hs.KEEP_OUT, hs.LAYERS, hs.CORE)}
    shapes.project(head, "second")
    drawn_group("Crown", math.pi / 2)
    new = grow("Crown")
    hs.thin_tips(new, amount=.2)
    hs.clear_of(new, bpy.data.objects["Ear"])
    hs.big_clumps(new, size=.006, factor=.5)
    hs.fill_volume(new, amount=.3)
    new_mat = hs.hair_material("New Mat")
    hs.use_material(new, new_mat)
    new_bun = hs.bun_shape("New Bun", "BALL", at(HEAD, math.radians(30), 0.), Vector((1, 0, .5)).normalized(),
                           scalp=head)
    after = snapshot(olds, mat, bun)
    for p, fp in before[0].items():
        now = after[0].get(p)
        check(now == fp, f"old group {fp[0]!r} kept its name and contents" + ("" if now == fp else f": now {now and now[0]!r}"))
    check(after[1] == before[1], "the old (hidden) hair's modifiers keep their groups and every setting")
    check(after[2] == before[2], "the old material keeps its node groups")
    check(after[3] == before[3], "the old bun shape keeps its group")
    for base, ver in ((hs.KEEP_OUT, hs.KEEP_OUT_VERSION), (hs.LAYERS, hs.LAYERS_VERSION),
                      (hs.VOLUME, hs.VOLUME_VERSION), (hs.CLUMP_MAP, hs.CLUMP_MAP_VERSION)):
        g = group_of(new, base)
        check(g is not None and g.name == base + ".001" and g.get("hs_version") == ver,
              f"new hair: {base}.001 of version {ver} ({g and g.name}, {g and g.get('hs_version')})")
        check(g is not None and g.as_pointer() != old_ptrs.get(base, 0), f"new hair: {base} is not the old group")
    g = group_of(new, hs.THIN)
    check(g is not None and g.name == hs.THIN + ".001" and any(i.name == "Clump Amount" for i in g.interface.items_tree),
          f"new hair: {hs.THIN}.001 with Clump Amount ({g and g.name})")
    g = group_of(new, hs.CLEAR_OF)
    check(g is not None and g.name == hs.CLEAR_OF + ".001" and any(n.bl_idname == "GeometryNodeRaycast" for n in g.nodes),
          f"new hair: {hs.CLEAR_OF}.001 with its ray cast ({g and g.name})")
    check(group_of(new, hs.CORE).as_pointer() == old_ptrs[hs.CORE], "an up-to-date AO Shapes to Hair is shared, as before")
    pg = new_mat.node_tree.nodes[hs.MAT_PICK].node_tree
    check(pg.name == hs.MAT_PICK + ".001" and pg.get("hs_version") == hs.MAT_GROUPS_VERSION,
          f"new material: {hs.MAT_PICK}.001 ({pg.name})")
    check(not hs.hair_material_outdated(new_mat) and hs.hair_material_outdated(mat), "material version checks")
    bg = bb.bun_modifier(new_bun).node_group
    check(bg.name == bb.BUN_SHAPE + ".001" and bg.get("hs_version") == bb.BUN_SHAPE_VERSION,
          f"new bun shape: {bb.BUN_SHAPE}.001 ({bg.name})")
    check(not any(" (v" in g.name for g in bpy.data.node_groups), "no group renamed '(vN)': " +
          ", ".join(g.name for g in bpy.data.node_groups if " (v" in g.name))
    check(old.hide_get() and old.hide_viewport, "the old hair stays hidden")
    # grown again: the .001 groups are reused
    counts = {b: named(b) for b in (hs.KEEP_OUT, hs.LAYERS, hs.VOLUME, hs.THIN, hs.CLEAR_OF, hs.CLUMP_MAP)}
    new = grow("Crown")
    hs.thin_tips(new)
    hs.big_clumps(new)
    hs.fill_volume(new, amount=.3)
    drawn_group("Nape", math.pi)
    nape = grow("Nape")
    again = {b: named(b) for b in counts}
    check(again == counts, f"grown again and a third section: no new groups ({again})")
    check(group_of(nape, hs.KEEP_OUT).name == hs.KEEP_OUT + ".001" and group_of(nape, hs.LAYERS).name == hs.LAYERS + ".001",
          "a third section uses the same .001 groups")
    return new, new_mat


def test_settings_and_counts(new):
    print("2. Settings, socket lookup and strand counts on the .001 groups")
    lay = group_of(new, hs.LAYERS)
    check(addon._base(lay) == hs.LAYERS, f"Settings knows {lay.name} as {hs.LAYERS}")
    check(addon._base(group_of(new, hs.KEEP_OUT)) == hs.KEEP_OUT, "Settings knows Keep Out Of Head.001")
    md = next(m for m in new.modifiers if m.node_group == lay)
    hs._set_inputs(md, {"Wander 1": .011})
    prop = addon._mm_prop(hs.LAYERS, "Wander 1")
    check(abs(getattr(new, prop) - 11.0) < 1e-4, f"Wander 1 in millimetres reads {getattr(new, prop):.4f}")
    setattr(new, prop, 9.0)
    check(abs(addon._held(md, "Wander 1").value - .009) < 1e-7, "Wander 1 set in millimetres")
    mprop = addon._mm_prop(hs.KEEP_OUT, "Margin")
    check(abs(getattr(new, mprop) - .5) < 1e-4, f"Keep Out's Margin in millimetres reads {getattr(new, mprop):.4f}")
    plan = hs._count_plan(new)
    check(plan["core"] and plan["inputs"] and "first" in plan["inputs"], "the strand count finds Strand Layers.001")
    hs.strand_layers(new, layer1=2, layer2=2, viewport=1.0)          # the counts below without Keep Share
    plan = hs._count_plan(new)
    check(not plan["why"].startswith(hs.KEEP_OUT), f"Keep Out Of Head.001 keeps the count ({plan['why']!r})")
    counts = hs.strand_counts([new], evaluate=True, quiet=True)["objects"][new.name]
    real = hs._stand_in_counts([new], guides=False)[new]
    check(counts["strands"] is not None and counts["strands"] > 0, f"strand count {counts['strands']}")
    if not counts.get("why"):
        check(counts["strands"] == real, f"counted from guides {counts['strands']} = evaluated {real}")


def test_explicit_updates(old, mat, bun):
    print("3. explicit updates move the old hair on, the old groups stay")
    olds = {b: group_of(old, b) for b in (hs.KEEP_OUT, hs.LAYERS, hs.THIN, hs.CLUMP_MAP)}
    prints = {b: tree_print(g) for b, g in olds.items()}
    ko = next(m for m in old.modifiers if m.node_group == olds[hs.KEEP_OUT])
    head, cap = addon._held(ko, "Head").value, addon._held(ko, "Cap").value
    margin = addon._held(ko, "Margin").value
    check(hs.update_keep_out([old]) == 1, "update_keep_out changed the old hair's Keep Out")
    check(ko.node_group.name == hs.KEEP_OUT + ".001", f"... to {ko.node_group.name}")
    check(addon._held(ko, "Head").value == head and addon._held(ko, "Cap").value == cap
          and abs(addon._held(ko, "Margin").value - margin) < 1e-9, "... keeping Head, Cap and Margin")
    hs.strand_layers(old, layer1=2, layer2=2)
    check(group_of(old, hs.LAYERS).name == hs.LAYERS + ".001", "strand_layers moved it to Strand Layers.001")
    hs.thin_tips(old, amount=.33)
    check(group_of(old, hs.THIN).name == hs.THIN + ".001", "thin_tips moved it to Thin Tips.001")
    hs.big_clumps(old, size=.007, factor=.6)
    check(group_of(old, hs.CLUMP_MAP).name == hs.CLUMP_MAP + ".001", "big_clumps moved it to Clump Map.001")
    for b, g in olds.items():
        check(tree_print(g) == prints[b], f"the old {b} is unchanged, under its own name")
    hs.update_hair_material(mat)
    check(not hs.hair_material_outdated(mat), "update_hair_material brought the old material up to date")
    md = bb.bun_modifier(bun)
    bb.up_to_date(md)
    check(md.node_group.name == bb.BUN_SHAPE + ".001", f"up_to_date moved the old bun to {md.node_group.name}")


def test_core_even():
    print("4. an older Even Roots inside the guides group: a new guides group, the old one untouched")
    core = group_of(bpy.data.objects["Hair Crown"], hs.CORE)
    fill = next(n for n in core.nodes if n.bl_idname == "GeometryNodeGroup" and n.node_tree.name.startswith(hs.EVEN))
    even = fill.node_tree
    even["hs_version"] = hs.EVEN_VERSION - 1
    before = tree_print(core)
    new = hs.core_group()
    check(new != core and new.name == hs.CORE + ".001", f"a new {new.name}")
    nf = next(n for n in new.nodes if n.bl_idname == "GeometryNodeGroup" and n.node_tree.name.startswith(hs.EVEN))
    check(nf.node_tree != even and nf.node_tree.get("hs_version") == hs.EVEN_VERSION, f"with {nf.node_tree.name}")
    check(tree_print(core) == before and fill.node_tree == even, "the old guides group keeps its Even Roots")
    check(hs.core_group() == new, "found again")


def test_reload(new):
    print("5. saved and opened again: the names stay and the groups are reused")
    path = os.path.join(tempfile.mkdtemp(prefix="hs_group_reuse_"), "two_projects.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    # (a group with no users is left out of the save, as Blender does: the guides group step 4 built and nobody uses)
    names = sorted(g.name for g in bpy.data.node_groups if g.users)
    bpy.ops.wm.open_mainfile(filepath=path)
    check(sorted(g.name for g in bpy.data.node_groups) == names, "every saved group's name kept")
    shapes.use("second")
    families = (hs.KEEP_OUT, hs.LAYERS, hs.VOLUME, hs.EVEN, hs.THIN, hs.CLEAR_OF, hs.CLUMP_MAP)
    before = {b: named(b) for b in families}
    grow("Crown")
    after = {b: named(b) for b in families}
    check(after == before, f"grown again after opening: the same groups ({after})")
    check(group_of(bpy.data.objects["Hair Crown"], hs.KEEP_OUT).name == hs.KEEP_OUT + ".001", "it uses Keep Out Of Head.001")
    return os.path.dirname(path)


def test_older_files():
    print("6. names from up to 1.2.165")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.register() if not hasattr(bpy.types.Scene, "hs_shapes") else None
    old = bpy.data.node_groups.new(hs.LAYERS, "GeometryNodeTree")
    old["hs_version"] = 2
    old.name = hs.LAYERS + " (v2)"
    cur = hs.layers_group()
    check(cur.name == hs.LAYERS, f"with only '{hs.LAYERS} (v2)' in the file the new one takes the plain name ({cur.name})")
    check(hs.layers_group() == cur and old.name == hs.LAYERS + " (v2)", "reused; the (v2) group kept")
    stray = bpy.data.node_groups.new(hs.KEEP_OUT + " copy", "GeometryNodeTree")
    stray["hs_version"] = hs.KEEP_OUT_VERSION
    shader = bpy.data.node_groups.new(hs.KEEP_OUT + ".005", "ShaderNodeTree")
    shader["hs_version"] = hs.KEEP_OUT_VERSION
    ko = hs.keep_out_group()
    check(ko not in (stray, shader) and ko.name == hs.KEEP_OUT, "another name or another kind of tree is not taken")
    check(hasattr(hs, "is_group") and not hs.is_group(stray, hs.KEEP_OUT) and hs.is_group(ko, hs.KEEP_OUT), "is_group")


head = setup()
old, ear, mat, bun = make_old_project(head)
new, new_mat = test_second_project(head, old, mat, bun)
test_settings_and_counts(new)
test_explicit_updates(old, mat, bun)
test_core_even()
saved = test_reload(new)
test_older_files()
shutil.rmtree(saved, ignore_errors=True)
if FAILS:
    print(f"group_reuse: {len(FAILS)} FAILED")
    for f in FAILS:
        print("  - " + f)
    sys.exit(1)
print("group_reuse: all passed")
