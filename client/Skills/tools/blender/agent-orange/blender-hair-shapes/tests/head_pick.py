# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/head_pick.py.

Which mesh the add-on proposes as the head (1.2.141, hairmesh/blender/heads.py). The rule: a guessed head is never a
hair cap, a mesh the add-on made, or hair; and a mesh parented to a mesh it lies on (a cap on its head) gives way to that
parent.

Made-up geometry: a ball head 9 cm across the middle, a hair cap of the person's own (no tag) over its top, 0.3 mm off
it and parented to it, made the active object, as when the cap is clicked in the viewport. New Project's guess, the
reference views' head and the Head field's list must take the head; New Project run from Python, with no Head given,
keeps the active mesh as before."""
import importlib
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
shapes = importlib.import_module("scripts.shape_tools")
_pkg = shapes.tools()
heads = importlib.import_module(_pkg.__name__ + ".blender.heads")
project_ops = importlib.import_module(_pkg.__name__ + ".blender.project_ops")
session = importlib.import_module(_pkg.__name__ + ".blender.session")
ref_views = importlib.import_module("scripts.ref_views")

CENTRE = Vector((0., 0., 1.5))
HEAD = .09


def ball(name, radius, above=None, centre=CENTRE):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=radius, matrix=Matrix.Translation(centre))
    if above is not None:
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < centre.z + above], context='VERTS')
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def parent(child, par):
    mw = child.matrix_world.copy()
    child.parent = par
    child.matrix_world = mw


def activate(ob):
    vl = bpy.context.view_layer
    vl.update()
    for o in bpy.context.scene.objects:
        o.select_set(False)
    ob.select_set(True)
    vl.objects.active = ob


def main():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    sc = bpy.context.scene
    head = ball("Head", HEAD)
    head.location.x = .3                                            # (the head off the world's middle: the cap goes with it)
    bpy.context.view_layer.update()
    cap = ball("My Cap", HEAD + .0003, above=.02, centre=CENTRE + Vector((.3, 0., 0.)))
    parent(cap, head)
    hat = ball("Hat", .05, centre=CENTRE + Vector((.3, 0., .4)))  # (parented to the head, but 40 cm over it: not on it)
    parent(hat, head)

    # the cap lies on the head; the hat, far above, does not; the head on the hat neither
    assert heads.lies_on(cap, head) and not heads.lies_on(hat, head) and not heads.lies_on(head, cap)
    # nothing tagged yet: every one of them can be a head
    assert not any(heads.made(o) for o in (head, cap, hat))

    # New Project's guess with the cap active: the head (the cap lies on its parent)
    activate(cap)
    assert project_ops._head_candidate(bpy.context) == head
    assert heads.guess(cap) == head and heads.guess(head) == head and heads.guess(hat) == hat
    # the reference views aim at the same head when the Head field is empty
    assert sc.hs_surface is None and ref_views.head_of(bpy.context) == head

    # a cap the add-on made or set (its tag, or any scene's Hair cap) is never a head, even unparented
    loose = ball("Loose Cap", HEAD + .0003, above=.02, centre=CENTRE + Vector((.3, 0., 0.)))
    assert not heads.made(loose)
    sc.hs_cap = loose
    assert heads.made(loose) and heads.guess(loose) is None
    sc.hs_cap = None
    loose["hs_cap_of"] = head.name
    assert heads.made(loose) and heads.guess(loose) is None
    activate(loose)
    assert project_ops._head_candidate(bpy.context) is None        # (nothing to propose: the dialog asks for the head)
    sc.hs_surface = head                                            # (no project yet: the field just holds the head)
    assert project_ops._head_candidate(bpy.context) == head         # (the Hair tab's Head, as before)
    sc.hs_surface = None

    # the Head field's list (and its eyedropper) leaves out caps, proxies, references and the add-on's meshes
    proxy = ball("Head Collision Proxy", HEAD, centre=CENTRE + Vector((.3, 0., 0.)))   # (a proxy made before 1.2.141: its name only)
    tagged = ball("Proxy", HEAD, centre=CENTRE + Vector((.3, 0., 0.)))
    tagged["hs_made"] = "proxy"
    ref = ball("Sculpt", HEAD + .01, centre=CENTRE + Vector((.3, 0., 0.)))
    sc.hairmesh.draw_reference = ref
    built = ball("Group 1 mesh", .02, centre=CENTRE + Vector((.3, 0., .1)))
    built["hairmesh_type"] = "mesh"
    for ob, ok in ((head, True), (cap, True), (hat, True), (loose, False), (proxy, False), (tagged, False), (ref, False),
                   (built, False)):
        assert addon._head_poll(sc, ob) is ok, (ob.name, ok)
    sc.hairmesh.draw_reference = None

    # hair parented to the head, active: its head (an object that is no mesh gives way to its mesh parent)
    curves = bpy.data.objects.new("Hair", bpy.data.hair_curves.new("Hair"))
    sc.collection.objects.link(curves)
    parent(curves, head)
    activate(curves)
    assert project_ops._head_candidate(bpy.context) == head

    # New Project from Python with the cap active and no Head given: the cap, as before 1.2.141
    activate(cap)
    assert bpy.ops.hairmesh.new_project(name="as before") == {'FINISHED'}
    root = session.find_root(bpy.context)
    assert session.head_object(root) == cap, session.head_object(root)
    # the same with the Head given (what the dialog proposes and sends): the head
    activate(cap)
    assert bpy.ops.hairmesh.new_project(name="from the dialog", head=project_ops._head_candidate(bpy.context).name) == {'FINISHED'}
    root = session.find_root(bpy.context)
    assert session.head_object(root) == head, session.head_object(root)
    assert sc.hs_surface == head
    print("head_pick: all passed")


try:
    main()
finally:
    addon.unregister()
