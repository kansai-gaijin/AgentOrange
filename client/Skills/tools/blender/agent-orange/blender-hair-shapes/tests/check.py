# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/check.py.

The Check panel (1.2.140): each button gives the same numbers as the Python call it stands on (Hair Inside Head? as
hs.report, Bare Scalp as hs.coverage, Count Strands as hs.strand_counts, Game Budget as hs.game_budget), Bare Scalp
leaves its red on the hair cap until Clear Bare Scalp, which puts the cap back as it was.

Which hair, and when it is green (1.2.161, scoped()): a scene of made-up leftovers (empty hair objects, some hidden,
one whose section is gone) gives no green "No hair inside the head", alone or beside real hair; This project only
checks the picked project's hair (in its Hair collection, hidden, and loose strays growing from its drawn group), not
the leftovers or an older HairShapes' hair, which the pop-up names; selected hair still comes first; with no project
picked it refuses; a blockout with no hair measures the sections; Bare Scalp's Measure only on a hidden, disabled cap
writes and shows nothing. Selection and visibility are the same after every check."""
import importlib
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
hs = addon.hs
check = importlib.import_module("scripts.check")

CENTRE = Vector((.1, -.05, 1.5))
HEAD = .09


def sphere(name, radius):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, location=CENTRE, segments=32, ring_count=16)
    ob = bpy.context.active_object
    ob.name = ob.data.name = name
    return ob


def at(up, around, r):
    import math
    a, u = math.radians(around), math.radians(up)
    return CENTRE + Vector((math.cos(u) * math.sin(a), -math.cos(u) * math.cos(a), math.sin(u))) * r


def build():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    head = sphere("Head", HEAD)
    cap = sphere("Cap", HEAD + .002)
    # one lock off the top, one rooted on the side that dives into the head
    hs.lock("Top", [at(80, 0, HEAD + .002 + .012 * k) for k in range(4)], radii=.004)
    hs.lock("Into", [at(10, 90, HEAD + .002), at(5, 80, HEAD + .01), at(0, 60, HEAD - .02), at(-5, 40, HEAD - .03)],
            radii=.003)
    hs.hair("Hair test", guides=4, children=6, viewport=0.5, trim=0, noise=0, frizz=0, clump=0)
    sc = bpy.context.scene
    sc.hs_surface, sc.hs_cap = head, cap
    cap.hide_set(True)
    bpy.context.view_layer.update()
    return head, cap, bpy.data.objects["Hair test"]


def same(a, b):
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return isinstance(b, (list, tuple)) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        return abs(a - b) < 1e-6
    return a == b


class Rec:
    """A stand-in for the panel's layout: records the labels and properties drawn."""
    def __init__(self, found):
        self.found = found

    def label(self, text="", icon="NONE", **_k):
        self.found.append(("label", text, icon))

    def prop(self, _data, name, **_k):
        self.found.append(("prop", name, None))

    def __getattr__(self, _name):
        return lambda *a, **k: self


def panel_lines():
    found = []
    panel = type("P", (), {"layout": Rec(found)})()
    check.HS_PT_check.draw(panel, bpy.context)
    return found


def state():
    """every object's selection and visibility, the active object, and the cap's and head's colour attributes"""
    vl = bpy.context.view_layer
    out = {o.name: (o.select_get(), o.hide_get(), o.hide_viewport) for o in vl.objects}
    out[None] = (vl.objects.active.name if vl.objects.active else None,)
    for o in vl.objects:
        if o.type == "MESH":
            ca = o.data.color_attributes
            out["attrs " + o.name] = ([a.name for a in ca], ca.active_color_name)
    return out


def lines_cases():
    """inside_lines() on made-up report() dicts: green only when every object gave strands and nothing is wrong"""
    ok = {"strands": 10, "checked": 10, "inside": 0, "inside_deepest_mm": 0.0, "off_cap": 0, "backwards": 0}
    empty, unread = {"strands": 0, "checked": 0}, {"strands": None, "checked": 0, "unread": "excluded"}
    head = lambda r, *a: check.inside_lines(r, *a)[0]               # noqa: E731
    assert head({"A": ok}) == ("No hair inside the head", "CHECKMARK")
    assert head({"A": empty, "B": empty})[1] == "ERROR" and "Nothing checked" in head({"A": empty})[0]
    assert head({"A": unread})[1] == "ERROR" and "Nothing checked" in head({"A": unread})[0]
    got = check.inside_lines({"A": ok, "B": empty, "C": unread})
    assert got[0][1] == "ERROR" and "2 of 3 hair objects gave none" in got[0][0], got
    assert ("No strands in 1: B", "ERROR") in got and any(t.startswith("Not read") and "C" in t for t, _i in got), got
    assert head({"A": {**ok, "off_cap": 3}})[1] == "ERROR"
    got = check.inside_lines({"A": {**ok, "backwards": 2}})
    assert got[0][1] == "ERROR" and any("2 strands run backwards" in t for t, _i in got), got
    assert "go into the head" in head({"A": {**ok, "inside": 4, "inside_deepest_mm": 2.0}, "B": empty})[0]
    many = {f"Old {k}": empty for k in range(30)}
    got = check.inside_lines({"A": ok, **many})
    assert ("No strands in 30: Old 0, Old 1, Old 2 and 27 more", "ERROR") in got and len(got) == 3, got
    got = check.inside_lines({"A": ok}, ["Hair X"])
    assert got[0][1] == "CHECKMARK" and got[1][1] == "INFO" and "Hair X" in got[1][0], got
    # 1.2.175: direction not measured is said, and never read as 0 backwards
    untested = {**ok, "backwards": None, "direction_checked": 0, "direction": "untested: baby hair"}
    got = check.inside_lines({"A": ok, "Baby": untested})
    assert got[0] == ("No hair inside the head", "CHECKMARK"), got
    assert any(i == "INFO" and t.startswith("Direction untested in 1") and t.endswith(": Baby") for t, i in got), got
    assert any(t.startswith("Baby: ") and "direction untested" in t and i == "CHECKMARK" for t, i in got), got
    assert not any("run backwards" in t for t, _i in got), got
    got = check.inside_lines({"A": {**ok, "direction_checked": 7, "direction_unjudged": 3}})
    assert any(t.startswith("A: ") and "direction measured on 7" in t for t, _i in got), got


def scoped():
    shapes = importlib.import_module("scripts.shape_tools")
    grow = importlib.import_module("scripts.grow")
    shapes.tools()
    for kind in (bpy.data.objects, bpy.data.collections, bpy.data.meshes, bpy.data.curves, bpy.data.hair_curves,
                 bpy.data.texts):
        for d in list(kind):
            kind.remove(d)
    sc = bpy.context.scene
    sc.hs_shapes = sc.hs_surface = sc.hs_cap = None
    head, cap = sphere("Head", HEAD), sphere("Cap", HEAD + .002)
    sc.hs_surface, sc.hs_cap = head, cap
    # leftovers of a project that is gone: empty hair objects (every other one hidden) and hair whose section went
    for k in range(24):
        ob = bpy.data.objects.new(f"Old Hair {k}", bpy.data.hair_curves.new(f"Old Hair {k}"))
        sc.collection.objects.link(ob)
        ob.hide_set(k % 2 == 0)
    hs.lock("Gone 0", [at(60, 180, HEAD + .002 + .012 * k) for k in range(4)], radii=.004, collection="Gone")
    hs.hair("Old Hair Gone", "Gone", guides=4, children=2, viewport=.5)
    gone = bpy.data.collections["Gone"]
    for o in list(gone.objects):
        bpy.data.objects.remove(o)
    bpy.data.collections.remove(gone)
    bpy.ops.object.select_all(action="DESELECT")
    assert bpy.ops.hair_shapes.check_inside() == {"FINISHED"}
    assert check.LAST["scope"] == "scene" and len(check.LAST["inside"]) == 25
    lines = check.inside_lines(check.LAST["inside"])
    assert lines[0][1] == "ERROR" and lines[0][0].startswith("Nothing checked"), lines

    # an older file's hair: HairShapes at the top of the scene, its hair beside the leftovers
    hs.lock("Loose", [at(80, 0, HEAD + .002 + .012 * k) for k in range(4)], radii=.004)
    hs.hair("Hair Loose", guides=4, children=6, viewport=.5, trim=0, noise=0, frizz=0, clump=0, cap=cap, parent=head)
    assert bpy.ops.hair_shapes.check_inside() == {"FINISHED"}
    lines = check.inside_lines(check.LAST["inside"])
    assert check.LAST["inside"]["Hair Loose"]["strands"] > 0
    assert lines[0][1] == "ERROR" and "25 of 26 hair objects gave none" in lines[0][0], lines

    # a new project on the head, picked; This project only
    root = shapes.project(head, "hair")
    project = sc.hs_shapes
    assert project is not None and addon._project_root(project) == root
    sc.hs_check_project = True
    bpy.ops.object.select_all(action="DESELECT")
    assert check.project_hair(sc) == []
    assert ("label", "Checks this project's hair (0)", "INFO") in panel_lines()
    assert ("prop", check.SCOPE, None) in panel_lines()
    assert bpy.ops.hair_shapes.check_inside() == {"CANCELLED"}       # no hair yet: says so, never the whole scene
    # the blockout, no hair: Bare Scalp measures the sections; Measure only on a hidden, disabled cap
    lines3 = [[at(70 - 8 * j, a, HEAD + .004) for j in range(9)] for a in (-15, 0, 15)]
    with shapes.batch():
        gid = shapes.group("G")
        shapes.walls([shapes.curve(gid, ln) for ln in lines3], segs=2, bulge=0.)
    shapes.convert(["G"])
    bpy.ops.object.select_all(action="DESELECT")
    cap.hide_set(True)
    cap.hide_viewport = True
    before = state()
    assert bpy.ops.hair_shapes.check_bare(measure_only=True) == {"FINISHED"}
    assert state() == before and check.BARE not in cap.data.color_attributes and check.BARE_KEY not in sc
    called = hs.coverage(cap, hair=[project], name=None)
    assert check.LAST["scope"] == "project" and same(check.LAST["bare"], called), (check.LAST["bare"], called)
    assert called["bare"] < 1
    assert check.bare_lines(called, False)[-1] == ("Measured only: nothing written or shown", "INFO")
    cap.hide_viewport = False

    # its hair: the group's hair in the project's Hair collection, hidden; its strays loose at the top of the scene
    hair = shapes.strands(["G"], cap=cap, parent=head, layers={"layer1": 2, "layer2": 2}, density=0, points=8,
                          strays=True)["G"]
    grow.move_to(grow.hair_collection(project), [hair])
    hair.hide_set(True)
    strays = bpy.data.objects["Strays G"]
    assert strays.users_collection[0] == sc.collection
    bpy.ops.object.select_all(action="DESELECT")
    assert {o.name for o in check.project_hair(sc)} == {"Hair G", "Strays G"}
    assert ("label", "Checks this project's hair (2)", "INFO") in panel_lines()
    before = state()
    assert bpy.ops.hair_shapes.check_inside() == {"FINISHED"}
    assert state() == before
    got = check.LAST["inside"]
    called = hs.report(check.project_hair(sc), surface=head, shapes=project, cap=cap)
    assert check.LAST["scope"] == "project" and same(got, called), (got, called)
    assert all(v["strands"] for v in got.values()), got
    left_out = check._outside(bpy.context)
    assert left_out == ["Hair Loose"], left_out
    lines = check.inside_lines(got, left_out)
    print("check, this project only:", lines[:3])
    assert lines[0] == ("No hair inside the head", "CHECKMARK"), lines
    assert lines[1] == ("Not checked, outside this project: Hair Loose (1 Setup > Gather into Project)", "INFO")
    assert bpy.ops.hair_shapes.check_bare(measure_only=True) == {"FINISHED"} and state() == before
    assert same(check.LAST["bare"], hs.coverage(cap, hair=check.project_hair(sc), name=None))

    # selected hair still comes first
    old = bpy.data.objects["Old Hair 3"]
    old.select_set(True)
    assert bpy.ops.hair_shapes.check_inside() == {"FINISHED"}
    assert check.LAST["scope"] == "selected" and list(check.LAST["inside"]) == ["Old Hair 3"]
    assert check.inside_lines(check.LAST["inside"])[0][1] == "ERROR"
    old.select_set(False)

    # the whole scene, as before
    sc.hs_check_project = False
    assert bpy.ops.hair_shapes.check_inside() == {"FINISHED"}
    assert check.LAST["scope"] == "scene" and len(check.LAST["inside"]) == 28
    assert check.inside_lines(check.LAST["inside"])[0][1] == "ERROR"

    # no project picked: refused, never the whole scene
    sc.hs_check_project = True
    sc.hs_shapes = None
    assert bpy.ops.hair_shapes.check_inside() == {"CANCELLED"}
    assert bpy.ops.hair_shapes.check_bare(measure_only=True) == {"CANCELLED"}
    assert ("label", "No project picked (1 Setup)", "ERROR") in panel_lines()
    try:
        check.hair_to_check(bpy.context)
        raise AssertionError("no project: hair_to_check should refuse")
    except ValueError:
        pass
    assert len(check.hair_to_check(bpy.context, project=False)) == 28
    # the HairShapes collection picked instead (no project): its hair
    sc.hs_shapes = bpy.data.collections[hs.SHAPES]
    assert [o.name for o in check.project_hair(sc)] == ["Hair Loose"]
    sc.hs_shapes = project
    assert state() == before
    print("check: scoped passed")


def main():
    head, cap, hair = build()
    sc = bpy.context.scene
    bpy.ops.object.select_all(action="DESELECT")
    assert check.hair_to_check(bpy.context) == [hair]               # none selected: all the hair

    assert bpy.ops.hair_shapes.check_inside() == {"FINISHED"}
    called = hs.report([hair], surface=head, shapes=hs.SHAPES, cap=cap)
    assert same(check.LAST["inside"], called), (check.LAST["inside"], called)
    info = called["Hair test"]
    assert info["inside"] > 0, info                                 # the lock that dives in is found
    lines = check.inside_lines(called)
    assert lines[0][1] == "ERROR" and "go into the head" in lines[0][0], lines

    hidden = cap.hide_get()
    assert bpy.ops.hair_shapes.check_bare() == {"FINISHED"}
    called = hs.coverage(cap, hair=[hair], name=None)
    got = check.LAST["bare"]
    assert same(got["bare"], called["bare"]) and same(got["patches"], called["patches"]), (got, called)
    assert 0 < called["bare"] < 1
    assert check.BARE in cap.data.color_attributes and check.BARE_KEY in sc
    assert not cap.hide_get()                                       # shown, so the red can be seen
    assert bpy.ops.hair_shapes.clear_bare() == {"FINISHED"}
    assert check.BARE not in cap.data.color_attributes and check.BARE_KEY not in sc
    assert cap.hide_get() == hidden

    hair.select_set(True)
    bpy.context.view_layer.objects.active = hair
    assert bpy.ops.hair_shapes.strand_counts() == {"FINISHED"}
    called = hs.strand_counts([hair], quiet=True)
    assert same(check.LAST["counts"], called), (check.LAST["counts"], called)
    assert called["strands"] > 0

    before = called["strands"]
    target = max(1000, before // 2)
    assert bpy.ops.hair_shapes.game_budget(strands=target) == {"FINISHED"}
    got = check.LAST["budget"]
    assert got[0] == before, (got, before)
    again = hs.game_budget([hair], target)                          # the call on the fitted hair starts where the button ended
    assert again[0] == got[1], (again, got)

    assert hasattr(bpy.ops.hairmesh, "through_head")                # Check Through Head: the Hair Shapes' own button
    assert bpy.types.HS_PT_check.bl_category == "Hair"
    lines_cases()
    scoped()
    print("check: all passed")


try:
    main()
finally:
    addon.unregister()
