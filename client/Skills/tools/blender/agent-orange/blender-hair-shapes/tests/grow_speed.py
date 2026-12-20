# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --offline-mode -t 1 --python-exit-code 1 -P tests/grow_speed.py.

Grow Hair no longer evaluates all the older hair again three times for each section it grows (1.2.170).

In Blender 5.3.1, setting an object's hide_viewport, hide_render or hide_select (to any value, even the one it has)
and removing any datablock mark every collection as changed. Every hair object reads its section's collection, so
each such mark evaluates all the hair of the file again at the next depsgraph update. Up to 1.2.169, Grow Hair ran
hairmesh.convert, then hairmesh.confirm_conversion, as operators. Blender evaluates the scene around each operator
run from Python. The first operator also made orange preview objects that the second one set unselectable,
recoloured and took a material away from. Every older hair object was evaluated three times for one section's grow,
so each grow took longer than the one before it.
Now the steps of both operators run in one pass. Two more hide flags that were set to their current value are now set
only when they change: a mesh's selectability in meshes.sync, and the stand-in's hide_viewport in strand_counts.

Made-up file: a ball head with two projects, "twoops" and "onepass", holding the same groups at the same places. In "twoops",
shape_tools._build_and_confirm is swapped for the two operators, the way it built up to 1.2.169.

1. Same meshes. Built the old way in "twoops" and the new way in "onepass", the meshes match exactly: vertices, faces,
   attributes, custom properties, names, collections, visibility flags, display, selectability, materials and
   modifiers. The written project and mesh texts match too. Then each mesh object is renamed by hand, given a
   material and a modifier, and its group gets another curve and wall. Built again, both projects keep the same
   object, with the user's name, material and modifier, and with the same new geometry.
2. Same hair. Grow Hair (Look Keep, style Layers) on a section of each project gives the same modifier stacks and
   settings, strand and guide counts, visibility flags and material.
3. Fewer evaluations. Sections are grown one after another, the way a groom script does it: Grow Hair, a material,
   Strand Layers with its viewport share, strand_counts twice, and the group hidden with the add-on's eye. A depsgraph
   handler counts how often each older hair object is evaluated. In "onepass" that is at most once per Grow Hair (three
   times in "twoops"), never in a strand_counts call (1.2.173: the new section is read in place; on a stand-in, as
   strand_counts(in_place=False) still counts, once per call, and twice before 1.2.170), and once for the eye. The
   times of both are printed.
   A section grown again with no edits builds nothing and evaluates the older hair at most twice (it removes and
   replaces its own hair). The strands, settings, visibility flags and meshes match between the projects.
Older node groups (1.2.166) are covered by tests/group_reuse.py: run it as well.

Every check is run and the failures listed together at the end."""
import contextlib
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
shapes = importlib.import_module("scripts.shape_tools")
_pkg = shapes.tools()
session = importlib.import_module(_pkg.__name__ + ".blender.session")
meshes = importlib.import_module(_pkg.__name__ + ".blender.meshes")

CENTRE = Vector((0., 0., 1.5))
HEAD = .09
# Grow Hair as a groom script calls it; few strands (a weak machine)
SET = dict(look="KEEP", style="LAYERS", clumping_auto=False, smoothness_auto=True, strays=False, density=1, points=16,
           layer1=4, layer2=6)
NAMES = ("twoops", "onepass")
FAILS = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


def ball(name, radius, top_only=False):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=radius, matrix=Matrix.Translation(CENTRE))
    if top_only:
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < CENTRE.z - .01], context="VERTS")
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def at(radius, up, around):
    return CENTRE + Vector((radius * math.cos(up) * math.cos(around), radius * math.cos(up) * math.sin(around),
                            radius * math.sin(up)))


def lines(around, n=3, step=.2):
    return [[at(HEAD + .004, math.radians(72 - 8 * k), around + d) for k in range(9)]
            for d in [step * (i - (n - 1) / 2) for i in range(n)]]


def pick(ob):
    vl = bpy.context.view_layer
    vl.update()
    for o in bpy.context.scene.objects:
        o.select_set(False)
    ob.select_set(True)
    vl.objects.active = ob


def root(project):
    return bpy.data.objects[f"Hair Shapes {project}"]


def coll(project):
    return bpy.data.collections[f"Hair Shapes: {project}"]


def use(project):
    """the project the shape tools and Grow Hair work on"""
    shapes.use(project)
    bpy.context.scene.hs_shapes = coll(project)


def drawn(project, name, around):
    use(project)
    with shapes.batch():
        gid = shapes.group(f"{project} {name}")
        ids = [shapes.curve(gid, line) for line in lines(around)]
        shapes.walls(ids, segs=2, bulge=.1)
    return gid, ids


def ops_path(root_ob):
    """Build Meshes and Confirm as Grow Hair ran them up to 1.2.169: the two operators, one after the other"""
    for op in (bpy.ops.hairmesh.convert, bpy.ops.hairmesh.confirm_conversion):
        r = op()
        if r != {"FINISHED"}:
            raise RuntimeError(f"{op}: {r}")


@contextlib.contextmanager
def built_by(project):
    """In "twoops", shape_tools builds the meshes the old way; in "onepass", the way it does now"""
    keep = shapes._build_and_confirm
    if project == "twoops":
        shapes._build_and_confirm = ops_path
    try:
        yield
    finally:
        shapes._build_and_confirm = keep


def grow(project, name):
    use(project)
    with built_by(project):
        r = bpy.ops.hair_shapes.grow_hair(section=f"{project} {name}", **SET)
    assert r == {"FINISHED"}, (project, name, r)
    return bpy.data.objects[f"Hair {project} {name}"]


def plain(v, project):
    """a value with the project's own name taken out, comparable between the projects"""
    if isinstance(v, str):
        return v.replace(f"Hair Shapes {project}", "<root>").replace(f"Hair Shapes: {project}", "<coll>") \
                .replace(f"{project} ", "<p> ").replace(project, "<p>")
    if hasattr(v, "to_dict"):
        v = v.to_dict()
    if hasattr(v, "to_list"):
        v = v.to_list()
    if isinstance(v, dict):
        return {plain(k, project): plain(x, project) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x, project) for x in v]
    if isinstance(v, bpy.types.ID):
        return plain(v.name, project)
    return v


def attribute_values(a):
    out = []
    for d in a.data:
        for key in ("value", "vector", "color"):
            if hasattr(d, key):
                v = getattr(d, key)
                out.append(tuple(v) if hasattr(v, "__len__") and not isinstance(v, str) else v)
                break
    return out


def mesh_print(o, project, tokens):
    """everything of a converted mesh object that the two ways of building could make different"""
    me = o.data
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    props = {k: plain(o[k], project) for k in o.keys()}
    if props.get("hairmesh_token"):
        props["hairmesh_token"] = tokens.setdefault(props["hairmesh_token"], f"token {len(tokens)}")
    return dict(
        name=plain(o.name, project), data=plain(me.name, project), co=co.tobytes(),
        faces=[tuple(p.vertices) for p in me.polygons],
        attributes=sorted((a.name, a.domain, a.data_type, tuple(attribute_values(a))) for a in me.attributes),
        props=props, collections=sorted(plain(c.name, project) for c in o.users_collection),
        parent=plain(o.parent.name if o.parent else None, project),
        flags=(o.hide_viewport, o.hide_render, o.hide_select, o.hide_get(), o.show_wire, o.display_type,
               tuple(o.color)),
        materials=[plain(s.material.name if s.material else None, project) for s in o.material_slots],
        modifiers=[(m.name, m.type, m.show_viewport, m.show_render) for m in o.modifiers],
        matrix=tuple(tuple(r) for r in o.matrix_world))


def meshes_print(project):
    r = root(project)
    tokens = {}
    obs = sorted(meshes.mesh_objects(r).values(), key=lambda o: plain(o.name, project))
    return [mesh_print(o, project, tokens) for o in obs], tokens


def text_print(project, tokens):
    """the project's written texts (the model and the meshes' coordinates), with its own name and tokens taken out"""
    r = root(project)
    out = []
    for key in ("hairmesh_text", "hairmesh_meshes_text"):
        txt = bpy.data.texts.get(r.get(key) or "")
        s = txt.as_string() if txt else ""
        for t, n in tokens.items():
            s = s.replace(t, n)
        out.append(plain(s, project))
    out.append(plain(r.get(meshes.MADE_KEY), project))
    return out


def first_difference(a, b, path=""):
    """where two values first differ, and how"""
    if type(a) is not type(b):
        return f"{path}: {str(a)[:200]} != {str(b)[:200]}"
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b), key=str):
            if a.get(k) != b.get(k):
                return first_difference(a.get(k), b.get(k), f"{path}.{k}")
    elif isinstance(a, (list, tuple)) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return first_difference(x, y, f"{path}[{i}]")
    elif isinstance(a, str) and a != b:
        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        return f"{path} at {i}: ...{a[max(0, i - 80):i + 80]!r} != ...{b[max(0, i - 80):i + 80]!r}"
    return f"{path}: {str(a)[:200]} != {str(b)[:200]}"


def same(what, a, b):
    check(a == b, what if a == b else f"{what}: {first_difference(a, b)}")


def compare_meshes(what):
    a, ta = meshes_print("twoops")
    b, tb = meshes_print("onepass")
    check(len(a) == len(b) and len(a) > 0, f"{what}: {len(a)} and {len(b)} mesh objects")
    same(f"{what}: the meshes match (vertices, faces, attributes, properties, flags, materials, modifiers)", a, b)
    same(f"{what}: the written project and mesh texts match", text_print("twoops", ta), text_print("onepass", tb))
    return a, b


def test_same_meshes():
    print("1. built the old way (two operators) and in one pass: the same meshes")
    for p in NAMES:
        drawn(p, "Bangs", 0.)
        drawn(p, "Side", math.pi / 2)
    for p in NAMES:
        use(p)
        with built_by(p):
            shapes.convert([f"{p} Bangs", f"{p} Side"])
    compare_meshes("first build")
    check(not any(o.get("hairmesh_type") == "mesh" and o.hide_select for o in bpy.data.objects),
          "no mesh is left unselectable (a preview's flag)")
    check(bpy.data.materials.get("Hair Shapes Preview") is None, "no preview material is left")
    # the user's own touches on each Bangs mesh, then the group changes: built again
    mine = {}
    for p in NAMES:
        P = session.get_project(root(p))
        gid = next(i for i, it in P.items.items() if it.type == "group" and it.name == f"{p} Bangs")
        ob = next(o for o in meshes.mesh_objects(root(p)).values() if o.get("hairmesh_group_id") == gid)
        ob.name = f"{p} my bangs"
        mat = bpy.data.materials.get("Mine") or bpy.data.materials.new("Mine")
        ob.data.materials.append(mat)
        ob.modifiers.new("My Smooth", "SMOOTH")
        mine[p] = (ob.as_pointer(), ob)
        use(p)
        with shapes.batch():
            P = session.get_project(root(p))
            ids = [i for i, it in P.items.items() if it.type == "curve" and it.parent == gid]
            c = shapes.curve(gid, lines(-.45, n=1)[0])
            shapes.walls([ids[0], c], segs=2, bulge=.1)
    for p in NAMES:
        use(p)
        with built_by(p):
            shapes.convert([f"{p} Bangs"])
    a, b = compare_meshes("built again after an edit")
    for p in NAMES:
        ptr, ob = mine[p]
        now = next((o for o in meshes.mesh_objects(root(p)).values() if o.as_pointer() == ptr), None)
        check(now is not None and now.name == f"{p} my bangs" and "Mine" in [s.material and s.material.name
              for s in now.material_slots] and [m.name for m in now.modifiers] == ["My Smooth"],
              f"{p}: the user's mesh object kept its name, material and modifier, refilled" +
              ("" if now is None else f" ({now.name}, {[s.material and s.material.name for s in now.material_slots]}, "
                                      f"{[m.name for m in now.modifiers]})") +
              f"; the meshes now: {sorted(o.name for o in meshes.mesh_objects(root(p)).values())}")


def look(ob, project):
    st = []
    for md in ob.modifiers:
        vals = []
        ng = md.node_group if md.type == "NODES" else None
        if ng is not None:
            for it in ng.interface.items_tree:
                if getattr(it, "in_out", "") == "INPUT" and it.socket_type != "NodeSocketGeometry":
                    h = getattr(md.properties.inputs, it.identifier, None)
                    v = getattr(h, "value", None)
                    vals.append((it.name, plain(v, project) if isinstance(v, (bpy.types.ID, str)) else
                                 tuple(v) if hasattr(v, "__len__") else v))
        st.append((md.name, md.type, md.show_viewport, md.show_render, ng.name if ng else None, tuple(vals)))
    counts = hs.strand_counts([ob], quiet=True)["objects"][ob.name]
    return dict(stack=st, counts=counts, flags=(ob.hide_viewport, ob.hide_render, ob.hide_select, ob.hide_get()),
                materials=[s.material.name if s.material else None for s in ob.material_slots],
                collections=sorted(plain(c.name.split(".0")[0], project) for c in ob.users_collection),
                parent=ob.parent.name if ob.parent else None)


def test_same_hair():
    print("2. Grow Hair on a built section: the same hair")
    got = {p: look(grow(p, "Bangs"), p) for p in NAMES}
    same("the same stacks, settings, counts, flags and material", got["twoops"], got["onepass"])
    check((got["onepass"]["counts"]["strands"] or 0) > 0, f"{got['onepass']['counts']['strands']} strands")


evaluated = []


def on_update(scene, depsgraph):
    for u in depsgraph.updates:
        if isinstance(u.id, bpy.types.Object) and u.id.type == "CURVES" and u.is_updated_geometry:
            evaluated.append(u.id.name)


def older(names):
    """how many times the most evaluated of the older hair objects was evaluated"""
    return max((evaluated.count(n) for n in names), default=0)


def evaluate():
    bpy.context.evaluated_depsgraph_get()


def groom(project, sections, mat):
    """sections grown one after another as a groom script does it; returns per section (seconds, the most any
    older hair object was evaluated in Grow Hair, in each strand_counts, in hiding the group)"""
    rows = []
    for i, n in enumerate(sections):
        done = [f"Hair {project} {s}" for s in sections[:i]] + [f"Hair {project} Bangs"]
        evaluated.clear()
        t = time.perf_counter()
        ob = grow(project, n)
        evaluate()
        g = older(done)
        hs.use_material(ob, mat)
        hs.strand_layers(ob, layer1=4, layer2=6, seed=i, viewport=.1)
        evaluate()
        evaluated.clear()
        hs.strand_counts([ob], quiet=True)
        evaluate()
        c1 = older(done)
        evaluated.clear()
        hs.strand_counts([ob], quiet=True)
        evaluate()
        c2 = older(done)
        evaluated.clear()
        P = session.get_project(root(project))
        gid = next(k for k, it in P.items.items() if it.type == "group" and it.name == f"{project} {n}")
        with bpy.context.temp_override(active_object=root(project), object=root(project)):
            assert bpy.ops.hairmesh.toggle_visible(item=gid) == {"FINISHED"}
        evaluate()
        h = older(done)
        took = time.perf_counter() - t
        evaluated.clear()                                           # the same count on a stand-in (not timed above)
        t_stand = time.perf_counter()
        hs.strand_counts([ob], quiet=True, in_place=False)
        evaluate()
        rows.append((took, g, c1, c2, h, older(done), time.perf_counter() - t_stand))
    return rows


def test_fewer_evaluations():
    print("3. sections grown one after another: the older hair is evaluated again once per Grow Hair")
    sections = [f"S{i}" for i in range(4)]
    for p in NAMES:
        for i, s in enumerate(sections):
            drawn(p, s, math.pi * (.5 + .35 * i))
    mat = hs.hair_material("M_Hair")
    bpy.app.handlers.depsgraph_update_post.append(on_update)
    rows = {}
    try:
        for p in NAMES:
            for o in bpy.data.objects:                              # only this project's hair in the viewport
                if o.type == "CURVES":
                    want = not o.name.startswith(f"Hair {p} ")
                    if o.hide_viewport != want:
                        o.hide_viewport = want
            evaluate()
            rows[p] = groom(p, sections, mat)
    finally:
        bpy.app.handlers.depsgraph_update_post.remove(on_update)
    for p in NAMES:
        tot = sum(r[0] for r in rows[p])
        print(f"   {p}: " + ", ".join(f"{r[0]:.2f}s (grow {r[1]}, counts {r[2]}+{r[3]}, eye {r[4]})" for r in rows[p])
              + f"; {tot:.2f}s in all; a count on a stand-in: "
              + ", ".join(f"{r[6]:.2f}s ({r[5]})" for r in rows[p]))
    one, ops = rows["onepass"], rows["twoops"]
    check(all(r[1] <= 1 for r in one), f"Grow Hair evaluates the older hair at most once: {[r[1] for r in one]}")
    check(all(r[1] >= s[1] for r, s in zip(ops, one)),
          f"(the operators, as up to 1.2.169: {[r[1] for r in ops]})")
    check(all(r[2] == 0 and r[3] == 0 for r in one),
          f"no strand_counts call evaluates it (read in place): {[(r[2], r[3]) for r in one]}")
    check(all(r[5] >= 1 for r in one),
          f"(on a stand-in, strand_counts(in_place=False), each call evaluates it: {[r[5] for r in one]})")
    check(all(r[4] <= 1 for r in one), f"the eye evaluates it at most once: {[r[4] for r in one]}")
    # a section grown again with no edits: nothing built, its own hair replaced
    use("onepass")
    tokens = sorted(o.get("hairmesh_token") for o in meshes.mesh_objects(root("onepass")).values())
    bpy.app.handlers.depsgraph_update_post.append(on_update)
    try:
        evaluated.clear()
        grow("onepass", "S1")
        evaluate()
        again = older([f"Hair onepass {s}" for s in sections if s != "S1"])
    finally:
        bpy.app.handlers.depsgraph_update_post.remove(on_update)
    check(sorted(o.get("hairmesh_token") for o in meshes.mesh_objects(root("onepass")).values()) == tokens,
          "grown again with no edits: no mesh built again")
    check(again <= 2, f"grown again: the older hair evaluated at most twice ({again})")
    grow("twoops", "S1")                                            # (the same in the other project, to compare)
    for o in bpy.data.objects:
        if o.type == "CURVES" and o.hide_viewport:
            o.hide_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    for s in sections:
        a, b = bpy.data.objects[f"Hair twoops {s}"], bpy.data.objects[f"Hair onepass {s}"]
        na, nb = (len(x.evaluated_get(dg).data.curves) for x in (a, b))
        pa, pb = (len(x.evaluated_get(dg).data.points) for x in (a, b))
        check(na == nb and pa == pb and na > 0, f"{s}: the same strands and points ({na}, {pa}) and ({nb}, {pb})")
        same(f"{s}: the same stacks, settings, counts, flags and material", look(a, "twoops"), look(b, "onepass"))
    compare_meshes("after the groom")


def setup():
    sc = bpy.context.scene
    head = ball("Head", HEAD)
    cap = ball("Cap", HEAD + .0003, top_only=True)
    cap.parent = head
    for p in NAMES:
        pick(head)
        shapes.project(head, p)
    sc.hs_cap = cap
    sc.hs_material = hs.hair_material("M_Hair")


def main():
    setup()
    test_same_meshes()
    test_same_hair()
    test_fewer_evaluations()
    if FAILS:
        print(f"{len(FAILS)} FAILED:")
        for f in FAILS:
            print("  " + f)
        raise SystemExit(1)
    print("grow_speed: all passed")


main()
