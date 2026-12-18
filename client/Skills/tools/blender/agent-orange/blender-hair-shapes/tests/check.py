# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/check.py.

The Check panel (1.2.140): each button gives the same numbers as the Python call it stands on (Hair Inside Head? as
hs.report, Bare Scalp as hs.coverage, Count Strands as hs.strand_counts, Game Budget as hs.game_budget), Bare Scalp
leaves its red on the hair cap until Clear Bare Scalp, which puts the cap back as it was."""
import importlib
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
    print("check: all passed")


try:
    main()
finally:
    addon.unregister()
