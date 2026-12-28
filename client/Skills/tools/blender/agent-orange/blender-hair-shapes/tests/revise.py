# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --offline-mode -t 1 --python-exit-code 1 -P tests/revise.py.
The first part needs no Blender: python tests/revise.py runs it alone.

shape_tools.revise() (1.2.181): drawn curves take new full paths in place.

1. The model alone (core/revise.py): every new point becomes an anchor, fewer or more than before; the anchors that
   stay keep their ids, handles and Smoothness; painted weights, look, name and walls stay; a curve that would lose
   something or move another one is refused; a computation that fails leaves the curves as they were.
2. In a project on a made-up ball head: paths by id and by name, the guard against edits made since, wrong calls that
   change nothing, a root left off the scalp where the path puts it, batch(), and the old paths putting it all back.
3. After convert(): the same mesh object with the user's name, material and modifier, the same hair object with its
   settings, the hair following the new shape, the other group's mesh and hair untouched.
4. One undo step takes it back and one redo brings it again."""
import math
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
try:
    import bpy
except ImportError:
    bpy = None
FAILS = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


def refused(fn, *words, error=ValueError):
    """the message of the error fn raises, checked for `words`"""
    try:
        fn()
    except error as ex:
        said = str(ex)
        check(all(w in said for w in words), f"refused: {said[:150]}")
        return
    check(False, f"not refused: expected {words}")


# ---------------- 1. the model alone ----------------

def model_tests(mod):
    print("1. the model alone")
    E, M, R, CU, W = (mod(f"core.{n}") for n in ("edit", "model", "revise", "curves", "walls"))
    V3 = mod("core.vec3").V3
    TOL = 1e-6

    def path(x, n=8, start=0., end=1.):
        return [V3(x + .02 * math.sin(5 * t), 1. - t, .3 * t * t) for t in (start + (end - start) * k / (n - 1) for k in range(n))]

    def drawn(P, g, pts):
        c = E.newCurveLook(E.makeCurve(P, g))
        c.anchors = [E.newAnchor(P, p) for p in pts]
        return c

    def scene(n=3):
        P = M.Project()
        g = E.addItem(P, "group", None, {"children": []}).id
        cs = [drawn(P, g, path(.2 * i)) for i in range(n)]
        CU.rebuild_dirty(P)
        walls, _msg = W.createSurfaces(P, cs, False)
        for w in walls:
            w.p.update(segs=2, bulge=.1)
        return P, cs, walls

    def places(c):
        return [a.pos.toArray() for a in c.anchors]

    def arrays(pts):
        return [p.toArray() for p in pts]

    def state(P):
        return [(c.id, c.name, places(c), [a.id for a in c.anchors], [s.p.toArray() for s in c.samples], c.round, c.fair, c.mirOf)
                for c in P.curves()] + [(s.id, s.a, s.b, dict(s.p)) for s in P.surfaces()]

    # another start, the same end; more and fewer points than before
    for count in (13, 5):
        P, cs, walls = scene()
        c = cs[1]
        c.name, c.round, c.fair, c.visible = "Mine", .25, .75, False
        mask = [k / 95 for k in range(96)]
        k = E.addItem(P, "even", c.parent, {"mask": {c.id: list(mask)}})
        end = [a.id for a in c.anchors[-2:]]
        new = path(.2, count, -.3, .7) + [a.pos.clone() for a in c.anchors[-2:]]
        rest = [x for x in state(P) if x[0] != c.id]
        uid = P.uid
        check(R.problems(P, c, new, TOL) == [] and R.reviseCurves(P, [(c, new)], TOL) == [c.id], f"{count + 2} points in place of 8")
        check(places(c) == arrays(new), "every new point is an anchor, at its place exactly")
        check([a.id for a in c.anchors[-2:]] == end and all(a.id >= uid for a in c.anchors[:-2]), "the end keeps its anchors, the others are new")
        check((c.name, c.round, c.fair, c.visible) == ("Mine", .25, .75, False) and k.mask[c.id] == mask, "name, look, eye and painted weights stay")
        check([x for x in state(P) if x[0] != c.id] == rest, "the other curves and the walls stay as they were")
        check(c.samples and c.samples[0].p.distanceTo(new[0]) < 1e-9 and not c.dirty, "the curve is computed from its new start")
        check(all(a.id in P.anchors for a in c.anchors) and len({a.id for a in c.anchors}) == len(c.anchors), "the new anchors are in the model")

    # points shared at the start, in the middle and at the end keep their anchors, in order
    P, cs, _w = scene()
    c = cs[0]
    was = list(c.anchors)
    new = arrays([a.pos for a in was])
    new = [V3(*new[0]), V3(.5, .9, 0.), *(V3(*p) for p in new[2:4]), V3(.4, .4, 0.), *(V3(*p) for p in new[5:])]
    was[3].smooth = .5
    c.ovr[was[3].id] = M.HandleOverride(out=V3(0., .1, 0.))
    check(R.problems(P, c, new, TOL) == [], "a handle and a Smoothness on a point that stays do not matter")
    R.reviseCurves(P, [(c, new)], TOL)
    check([a.id if a in was else None for a in c.anchors] == [was[0].id, None, was[2].id, was[3].id, None, was[5].id, was[6].id, was[7].id],
          "every point that stays keeps its anchor")
    check(c.anchors[3].smooth == .5 and was[3].id in c.ovr and c.anchors[1].smooth == 1, "with its handle and Smoothness")
    P, cs, _w = scene()
    for a in cs[0].anchors:
        a.smooth = .3
    R.reviseCurves(P, [(cs[0], path(.9))], TOL)
    check(all(a.smooth == .3 for a in cs[0].anchors), "one Smoothness for the whole curve goes to the new points")

    # the path it has: nothing changes
    P, cs, _w = scene()
    before, rev = state(P), (P.rev, P.gen, P.uid)
    check(R.reviseCurves(P, [(cs[0], path(0.))], TOL) == [] and state(P) == before and (P.rev, P.gen, P.uid) == rev, "its own path changes nothing")

    # refusals
    P, cs, _w = scene()
    other = path(.5, 6)
    why = lambda c=cs[0], pts=other: ", ".join(R.problems(P, c, pts, TOL))   # noqa: E731
    before = state(P)
    check(why() == "", "nothing against a plain curve")
    check("2 points" in why(pts=other[:1]) and "2 points" in why(pts=[]), "one point, no point")
    check("not a number" in why(pts=[*other, V3(math.nan, 0., 0.)]) and "not a number" in why(pts=[V3(math.inf, 0., 0.), *other]), "a point that is no number")
    check("one place" in why(pts=[other[0].clone() for _ in range(4)]), "all points in one place")
    for field, value, word in (("ring", 1, "disc"), ("conn", "part", "crown"), ("junc", True, "walls"), ("para", True, "modifier"),
                               ("path", [[cs[1].id, 1, 2]], "X junction"), ("rib", {"k": {}}, "widths")):
        keep = getattr(cs[0], field)
        setattr(cs[0], field, value)
        check(word in why(), f"points placed by something else: {why()}")
        if field == "path":
            check("runs along it" in why(cs[1]), "a curve that another one runs along")
        setattr(cs[0], field, keep)
    last = cs[0].anchors[-1]
    last.att = M.Attachment(c=cs[1].id, t=.5)
    check("attached end" in why() and f"an end of {cs[0].name}" in why(cs[1]), "an attached end, on both curves")
    check(why(pts=[*other, last.pos.clone()]) == "", "an attached end that stays is no matter")
    last.att = None
    cs[0].ovr[cs[0].anchors[2].id] = M.HandleOverride(out=V3(0., .1, 0.))
    check("handles" in why(), "a handle set by hand")
    cs[0].ovr.clear()
    cs[0].anchors[2].smooth = .4
    check("Smoothness" in why(), "a point with its own Smoothness")
    cs[0].anchors[2].smooth = 1
    own = cs[0].anchors[0]
    cs[0].anchors[0] = cs[1].anchors[0]; P.gen += 1
    check("welded to" in why() and "welded to" in why(cs[1]), "a weld, on both curves")
    cs[0].anchors[0] = own; P.gen += 1
    check(state(P) == before, "looking changes nothing")

    # a computation that fails: everything back, both curves
    P, cs, _w = scene()
    cs[2].mirOf = (cs[0].id, "x")
    before = state(P)
    real, seen = CU.rebuildCurve, []

    def fails(P_, c_):
        seen.append(c_.id)
        if len(seen) == 2:
            raise ZeroDivisionError("made up")
        return real(P_, c_)
    CU.rebuildCurve = fails
    try:
        refused(lambda: R.reviseCurves(P, [(cs[0], path(.5, 6)), (cs[1], path(.7, 9))], TOL), "made up", error=ZeroDivisionError)
    finally:
        CU.rebuildCurve = real
    CU.rebuild_dirty(P)
    check(state(P) == before, "after a failure every curve is as it was")
    R.reviseCurves(P, [(cs[0], path(.5, 6))], TOL)
    check(cs[2].mirOf is None, "a new start or end takes the mark of an Apply Symmetry copy, as cutting one does")


# ---------------- 2 to 4. in Blender ----------------

def blender_tests():
    import importlib

    import bmesh
    import numpy as np
    from mathutils import Matrix, Vector
    sys.path.insert(0, str(SCRIPTS))
    addon = importlib.import_module("scripts")
    addon.register()
    hs, st = addon.hs, importlib.import_module("scripts.shape_tools")
    mod = lambda n: importlib.import_module(f"{st.tools().__name__}.{n}")   # noqa: E731
    model_tests(mod)
    session, coords = mod("blender.session"), mod("blender.coords")
    centre, radius = Vector((0., 0., 1.5)), .09

    def at(r, up, around):
        return centre + Vector((r * math.cos(up) * math.cos(around), r * math.cos(up) * math.sin(around), r * math.sin(up)))

    def line(around, top=72., n=9, end=8.):
        return [at(radius + .004, math.radians(top + (end - top) * k / (n - 1)), around) for k in range(n)]

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=radius, matrix=Matrix.Translation(centre))
    data = bpy.data.meshes.new("Head")
    bm.to_mesh(data); bm.free()
    head = bpy.data.objects.new("Head", data)
    bpy.context.scene.collection.objects.link(head)
    root = st.project(head, "hair")
    bpy.context.view_layer.update()

    def section(name, around):
        with st.batch():
            gid = st.group(name)
            ids = [st.curve(gid, line(around + .2 * i)) for i in range(3)]
            walls = st.walls(ids, segs=2, bulge=.1)
        return gid, ids, walls

    def points(cid):
        P = st._current()[1]
        return [root.matrix_world @ Vector(coords.to_blender(a.pos)) for a in P.items[cid].anchors]

    def text():
        return bpy.data.texts[root["hairmesh_text"]].as_string()

    def off(a, b):
        return max((Vector(p) - Vector(q)).length for p, q in zip(a, b)) if len(a) == len(b) else math.inf

    print("2. in a project")
    side, ids, walls = section("Side", 0.)
    back, back_ids, _w = section("Back", math.pi)
    P = st._current()[1]
    names = [P.items[i].name for i in ids]
    before = {i: points(i) for i in ids + back_ids}
    keep = text()
    new = {ids[0]: line(0., 50., 14), ids[2]: line(.4, 50., 6)}
    refused(lambda: st.revise({ids[0]: new[ids[0]], ids[1]: line(.2)[:1]}), "Nothing was changed", "2 points")
    refused(lambda: st.revise({ids[0]: new[ids[0]], back_ids[0]: line(3.)}, group="Side"), "in that group", error=KeyError)
    refused(lambda: st.revise({ids[0]: new[ids[0]], 99999: line(3.)}), "no curve", error=KeyError)
    refused(lambda: st.revise({side: line(3.)}), "no curve", error=KeyError)
    refused(lambda: st.revise({walls[0]: line(3.)}), "no curve", error=KeyError)
    refused(lambda: st.revise({"nobody": line(3.)}), "no curve", error=KeyError)
    refused(lambda: st.revise({ids[0]: line(3.)}, group="nobody"), "no group", error=KeyError)
    refused(lambda: st.revise({ids[0]: new[ids[0]], names[0]: new[ids[0]]}), "twice")
    refused(lambda: st.revise(new, expected={ids[0]: before[ids[0]]}), "same curves")
    moved = [Vector(p) for p in before[ids[2]]]
    moved[3] += Vector((0., 0., 2e-5))
    refused(lambda: st.revise(new, expected={ids[0]: before[ids[0]], ids[2]: moved}), "edited since", "point 3")
    refused(lambda: st.revise(new, expected={ids[0]: before[ids[0]][1:], ids[2]: before[ids[2]]}), "edited since", "9 points, 8")
    check(text() == keep and all(off(points(i), before[i]) == 0. for i in before), "no refused call changed the project")

    old = st.revise(new, expected={i: before[i] for i in new})
    P = st._current()[1]
    check(all(off(points(i), new[i]) < 1e-6 for i in new), f"the paths as given, 14 and 6 points ({max(off(points(i), new[i]) for i in new):.1e} m off)")
    check(set(old) == set(new) and all(off(old[i], before[i]) == 0. for i in new), "returns the paths they had")
    check(all(off(points(i), before[i]) == 0. for i in before if i not in new), "the other curves did not move")
    check([P.items[i].name for i in ids] == names and all(P.items[i].parent == side for i in ids)
          and all(P.items[w].p["segs"] == 2 and P.items[w].p["bulge"] == .1 for w in walls), "names, group and walls stay")
    session.forget_model(root.name)
    check(all(off(points(i), new[i]) < 1e-6 for i in new), "saved: the same paths read back")
    now = {i: points(i) for i in new}
    keep = text()
    st.revise(now)
    check(text() == keep, "the paths they have change nothing")

    air = [at(radius + .03, math.radians(60.), .2), *line(.2, 50.)]
    st.revise({names[1]: air}, group="Side")
    check(off(points(ids[1]), air) < 1e-6, "by name; a root off the scalp stays where the path puts it")
    with st.batch():
        a = st.revise({ids[1]: before[ids[1]]}, expected={ids[1]: air})
        b = st.revise({ids[1]: air}, expected={ids[1]: before[ids[1]]})
        st.revise({ids[1]: before[ids[1]]})
    check(len(a[ids[1]]) == 10 and len(b[ids[1]]) == 9 and off(points(ids[1]), before[ids[1]]) < 1e-6, "in a batch, each call sees the one before")
    P = st._current()[1]
    P.items[back_ids[0]].name = P.items[back_ids[1]].name
    refused(lambda: st.revise({P.items[back_ids[0]].name: line(3.)}), "2 curves are named", error=KeyError)
    st.revise(old, expected=now)
    check(all(off(points(i), before[i]) < 1e-6 for i in ids), "the old paths put it all back")

    print("3. converted, with hair")

    def coords_of(ob):
        co = np.empty(len(ob.data.vertices) * 3, dtype=np.float32)
        ob.data.vertices.foreach_get("co", co)
        return co.reshape(-1, 3)

    def of(name):
        return next(o for o in bpy.data.objects if o.get("hairmesh_type") == "mesh" and o.get("hairmesh_group") == name)

    def settings(ob):
        out = []
        for m in ob.modifiers:
            vals = {}
            for it in (m.node_group.interface.items_tree if m.type == "NODES" and m.node_group else ()):
                v = getattr(getattr(m.properties.inputs, it.identifier, None), "value", None) if getattr(it, "in_out", "") == "INPUT" else None
                vals[it.name] = tuple(v) if hasattr(v, "__len__") and not isinstance(v, str) else v
            out.append((m.name, m.type, m.show_viewport, m.show_render, m.node_group and m.node_group.name, str(vals)))
        return out, [s.material and s.material.name for s in ob.material_slots], sorted((k, str(ob[k])) for k in ob.keys())

    def strands(ob):
        """the evaluated hair's points in the world"""
        bpy.context.view_layer.update()
        c = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        co = np.empty(len(c.points) * 3, dtype=np.float32)
        c.attributes["position"].data.foreach_get("vector", co)
        return co.reshape(-1, 3)

    st.convert(["Side", "Back"])
    mine = bpy.data.materials.new("Mine")
    hair = st.strands(["Side", "Back"], layers=False, density=0, points=12, material=mine)
    mesh, other = of("Side"), of("Back")
    mesh.name = "my side"
    mesh.data.materials.append(mine)
    mesh.modifiers.new("My Smooth", "SMOOTH").show_viewport = False
    ptr, hptr = mesh.as_pointer(), hair["Side"].as_pointer()
    objects = {o.name for o in bpy.data.objects}
    was, was_other = coords_of(mesh), coords_of(other)
    looks = {k: settings(o) for k, o in hair.items()}
    first, first_other = strands(hair["Side"]), strands(hair["Back"])
    check(len(first) > 0 and len(first_other) > 0, f"hair grows on both groups ({len(first)} and {len(first_other)} points)")
    token = other["hairmesh_token"]
    old = st.revise({i: line(.2 * k, 45., 12 + k) for k, i in enumerate(ids)}, expected={i: points(i) for i in ids})
    st.convert(["Side"])
    mesh = of("Side")
    check(mesh.as_pointer() == ptr and mesh.name == "my side" and "Mine" in [s.material and s.material.name for s in mesh.material_slots]
          and [m.name for m in mesh.modifiers] == ["My Smooth"], "the same mesh object, with the user's name, material and modifier")
    top = coords_of(mesh)[:, 2].max()
    check(top < was[:, 2].max() - .005, f"it starts lower on the head ({(was[:, 2].max() - top) * 1000:.1f} mm)")
    check(mesh.get("hs_roots", 0) == 4, f"rooted at its walls' columns ({mesh.get('hs_roots')})")
    check(bpy.data.objects["Hair Side"].as_pointer() == hptr and {k: settings(o) for k, o in hair.items()} == looks, "the same hair objects with the same settings")
    second = strands(hair["Side"])
    check(len(second) > 0 and second[:, 2].max() < first[:, 2].max() - .005, "the hair follows the new start, not grown again")
    check(of("Back").as_pointer() == other.as_pointer() and other["hairmesh_token"] == token and np.array_equal(coords_of(other), was_other)
          and np.array_equal(strands(hair["Back"]), first_other), "the other group's mesh and hair are untouched")
    check({o.name for o in bpy.data.objects} == objects, "no object was added or removed")
    st.revise(old)
    st.convert(["Side"])
    again = coords_of(of("Side"))
    check(again.shape == was.shape and np.abs(again - was).max() < 1e-5, "the old paths give the old mesh again")
    third = strands(hair["Side"])
    check(third.shape == first.shape and np.abs(third - first).max() < 1e-4, "and the old hair")

    print("4. undo")
    low = {ids[1]: line(.2, 40., 11)}
    bpy.context.preferences.edit.use_global_undo = True
    bpy.ops.ed.undo_push(message="before")
    st.revise(low)
    bpy.ops.ed.undo_push(message="Revise")
    bpy.ops.ed.undo()
    root = bpy.data.objects["Hair Shapes hair"]                     # (undo reads the file again: no pointer from before holds)
    check(len(points(ids[1])) == 9 and off(points(ids[1]), before[ids[1]]) < 1e-6, "one undo step takes it back")
    bpy.ops.ed.redo()
    root = bpy.data.objects["Hair Shapes hair"]
    check(len(points(ids[1])) == 11 and off(points(ids[1]), low[ids[1]]) < 1e-6, "one redo brings it again")


if bpy is None:
    import importlib
    sys.path.insert(0, str(SCRIPTS / "scripts"))
    model_tests(lambda n: importlib.import_module(f"hairmesh.{n}"))
    print("(no Blender here: parts 2 to 4 did not run)")
else:
    blender_tests()
if FAILS:
    raise AssertionError(f"{len(FAILS)} failed: " + "; ".join(FAILS))
print("revise: all checks passed")
