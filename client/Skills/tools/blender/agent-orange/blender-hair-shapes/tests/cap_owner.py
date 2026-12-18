# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/cap_owner.py.

Which head a hair cap belongs to (1.2.160, hairmesh/blender/heads.cap_of). The Draw (ops_draw.draw_rules) and the roots
held at a save (hold.scalp_ground) use the scene's Hair cap only when it belongs to the project's head; Make Hair Cap
and Fit Hair Cap replace only a cap they can tell this head's. Up to 1.2.159 all of them read the cap's `hs_cap_of`
tag, the head's name when the cap was made, and nothing else.

Made-up geometry: a ball head 9 cm across the middle, moved 30 cm off the world's middle, and a cap over its top above
a hairline 3 cm over the middle, made the add-on's way (hair_shapes._cap_helper, as Make Hair Cap and Fit Hair Cap end:
tagged, parented to the head, Surface Deform bound to it).

1. The head is renamed after the cap was made, the cap is disabled in viewports, and a new project is made on the head
   with attach_head=False, the scene's Hair cap and Head set. A root aimed at the forehead goes on the cap's edge, from
   the ground, from the Draw's rules, from the Draw operator, and after a moved root is saved; again after a save and
   reload. 1.2.159 used the head: the root stayed on the forehead. Nothing of the cap or the head is written.
2. A different head takes the old name. The first head's cap, set as the Hair cap, is not used for it (1.2.159 took it
   by the name and put the roots on the other head's cap, 60 cm away), and Fit Hair Cap leaves it alone (1.2.159 hid and
   renamed it as its own old cap; Make Hair Cap would have deleted it). A cap tagged with the head's name and tied to it
   but also to another mesh (parent, Surface Deform, Shrinkwrap) is never replaced: the first 1.2.160 change deleted
   or hid one when any tie was the head.
3. The rule on its own: untagged caps (the person's own) are used as before, a tagged cap with nothing tying it to a
   mesh goes by its tag as before, an armature parent is no tie.

Every check is run and the failures listed together at the end, so a run on an older version shows all it gets wrong."""
import importlib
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


def _m(name):
    return importlib.import_module(_pkg.__name__ + "." + name)


heads, hold, ops_draw, session, coords = (_m("blender.heads"), _m("blender.hold"), _m("blender.ops_draw"),
                                          _m("blender.session"), _m("blender.coords"))
V3 = _m("core.vec3").V3

CENTRE = Vector((0., 0., 1.5))
HEAD = .09
HAIRLINE = .03
SHIFT = Vector((.3, 0., 0.))
RIM = [HAIRLINE]                                                    # how far over the middle the cap's edge is (its lowest ring), measured when it is made
FAILED = []


def check(ok, what, detail=""):
    print(("ok    " if ok else "FAIL  ") + what + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILED.append(what)
    return ok


def ball(name, radius, centre, above=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=radius, matrix=Matrix.Translation(centre))
    if above is not None:
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().z < centre.z + above], context='FACES')
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def head_at(name, where):
    """a ball head whose mesh is at CENTRE and whose object stands at `where` off it"""
    ob = ball(name, HEAD, CENTRE)
    ob.location = where
    bpy.context.view_layer.update()
    return ob


def model(root, p):
    return V3(*coords.from_blender(*(root.matrix_world.inverted() @ Vector(p))))


def world(root, v):
    return root.matrix_world @ Vector(coords.to_blender(v))


def snapshot(ob):
    """what the test must leave as it was: name, tags, parent, modifiers, visibility, place, mesh"""
    return (ob.name, sorted((k, repr(ob[k])) for k in ob.keys()), ob.parent.name if ob.parent else None,
            [(m.type, m.name, getattr(getattr(m, 'target', None), 'name', None)) for m in ob.modifiers],
            ob.hide_viewport, ob.hide_get(), ob.hide_render, tuple(map(tuple, ob.matrix_basis)), ob.data.name,
            len(ob.data.vertices), tuple(ob.data.vertices[0].co))


def forehead(centre):
    """a point on the ball's skin over the forehead, 1 cm under its middle: below the hairline, outside the cap"""
    d = Vector((0., -1., -.11)).normalized()
    return centre + d * HEAD


def on_rim(p, centre):
    """whether world point p is on the cap's edge (its lowest ring, at the hairline) over the forehead"""
    return abs(p.z - (centre.z + RIM[0])) < 1.5e-3 and p.y < 0 and abs((p - centre).length - HEAD) < 2e-3


def project_on(head, name):
    shapes.project(head, name, attach_head=False)
    root, P = shapes._current()
    sc = bpy.context.scene
    if sc.hs_surface != head:
        sc.hs_surface = head
    return root, P


def drawn_root(root, centre, group):
    """a curve given to the Draw operator with its root on the forehead: its root, in world space"""
    import json
    hm = bpy.context.scene.hairmesh
    hm.draw_distance, hm.draw_rise, hm.draw_simplify_mode = 0., 0., 'ALL'
    bpy.context.view_layer.objects.active = root
    f = forehead(centre)
    gid = shapes.group(group)
    pts = [f, f + Vector((0., -.02, -.05))]
    r = bpy.ops.hairmesh.draw_curve(points_json=json.dumps([list(model(root, p).toArray()) for p in pts]), group=gid)
    assert r == {'FINISHED'}, r
    root, P = shapes._current()
    c = next(c for c in P.curves() if c.parent == gid)
    return root, P, c


def renamed_checks(when, cap_name, head_name):
    """part 1, `when` before or after the save and reload"""
    sc = bpy.context.scene
    cap, head = bpy.data.objects[cap_name], bpy.data.objects[head_name]
    root, P = shapes._current()
    wc = CENTRE + SHIFT
    f = forehead(wc)
    check(sc.hs_cap == cap and sc.hs_surface == head and session.head_object(root) == head,
          f"{when}: the scene's Hair cap and Head and the project's head are set")
    check(cap.hide_viewport and cap.get('hs_cap_of') == 'Head' and head.name == 'Head Renamed',
          f"{when}: the cap is disabled in viewports, tagged with the head's old name")

    g = hold.scalp_ground(sc, root, P)
    p = world(root, g.nearest(model(root, f))[0]) if g is not None else None
    check(p is not None and on_rim(p, wc), f"{when}: hold.scalp_ground puts a root aimed at the forehead on the cap's edge",
          None if p is None else f"{(p - f).length * 1000:.1f} mm from the forehead, z {p.z - wc.z:+.4f} m")
    g = ops_draw.draw_rules(bpy.context, root, P).ground
    p = world(root, g.nearest(model(root, f))[0]) if g is not None else None
    check(p is not None and on_rim(p, wc), f"{when}: ops_draw.draw_rules puts a root aimed at the forehead on the cap's edge",
          None if p is None else f"{(p - f).length * 1000:.1f} mm from the forehead, z {p.z - wc.z:+.4f} m")

    root, P, c = drawn_root(root, wc, f"Drawn {when}")
    p = world(root, c.anchors[0].pos)
    check(on_rim(p, wc), f"{when}: the Draw operator's root, given on the forehead, is on the cap's edge",
          f"{(p - f).length * 1000:.1f} mm from the forehead, z {p.z - wc.z:+.4f} m")

    a = c.anchors[0]
    low = wc + Vector((0., -1., -.3)).normalized() * (HEAD + .0005)  # (moved by hand onto the face, under the hairline)
    a.pos = model(root, low)
    moved = hold.hold_moved(root, P)
    session.save_project(root, P)
    root, P = shapes._current()
    p = world(root, P.anchors[a.id].pos)
    check(bool(moved) and on_rim(p, wc), f"{when}: a root moved onto the face goes back on the cap's edge at the save",
          f"held {len(moved)}, {(p - low).length * 1000:.1f} mm from where it was put, z {p.z - wc.z:+.4f} m")


def main():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    sc = bpy.context.scene

    # ---- 1. a cap made for the head, the head renamed, the cap disabled, a new project without attaching the head
    head = head_at("Head", SHIFT)
    cap = ball("Hair Cap", HEAD + .0003, CENTRE + SHIFT, above=HAIRLINE)
    RIM[0] = min(v.co.z for v in cap.data.vertices) - CENTRE.z       # (the faces whose middles are over the hairline: a ring a little above it)
    hs._cap_helper(cap, head)                                       # (the add-on's cap: tag, parent, Surface Deform)
    check(cap.get('hs_cap_of') == 'Head' and cap.parent == head
          and any(m.type == 'SURFACE_DEFORM' and m.target == head and m.is_bound for m in cap.modifiers),
          "the cap is tagged, parented and bound to its head")
    head.name = "Head Renamed"
    cap.hide_viewport = True
    root, P = project_on(head, "Cap test")
    sc.hs_cap = cap
    before = {o.name: snapshot(o) for o in (cap, head)}
    renamed_checks("as made", cap.name, head.name)

    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "cap_owner.blend")
        bpy.ops.wm.save_as_mainfile(filepath=f)
        bpy.ops.wm.open_mainfile(filepath=f)
    sc = bpy.context.scene
    renamed_checks("reloaded", "Hair Cap", "Head Renamed")
    for name, s in before.items():
        check(snapshot(bpy.data.objects[name]) == s, f"nothing of {name} was written")

    # ---- 2. another head takes the old name: the first head's cap is not its cap
    cap, first = bpy.data.objects["Hair Cap"], bpy.data.objects["Head Renamed"]
    other = head_at("Other", -SHIFT)
    other.name = "Head"
    check(other.name == "Head" and cap.get('hs_cap_of') == other.name, "a different head now has the name the cap names")
    root, P = project_on(other, "Reuse test")
    sc.hs_cap = cap
    wc = CENTRE - SHIFT
    f = forehead(wc)
    kept = snapshot(cap)
    for how, g in (("hold.scalp_ground", hold.scalp_ground(sc, root, P)),
                   ("ops_draw.draw_rules", ops_draw.draw_rules(bpy.context, root, P).ground)):
        p = world(root, g.nearest(model(root, f))[0]) if g is not None else None
        check(p is not None and (p - f).length < 1e-3,
              f"name reused: {how} keeps a root aimed at the other head's forehead on that head",
              None if p is None else f"{(p - f).length * 1000:.1f} mm from it")
    root, P, c = drawn_root(root, wc, "Drawn reused")
    p = world(root, c.anchors[0].pos)
    check((p - f).length < 2e-3, "name reused: the Draw operator's root stays on the other head",
          f"{(p - f).length * 1000:.1f} mm from the forehead")

    scalp = ball("Scalp", HEAD + .002, wc, above=HAIRLINE)
    vl = bpy.context.view_layer
    for o in sc.objects:
        o.select_set(False)
    scalp.select_set(True)
    vl.objects.active = scalp
    r = bpy.ops.hair_shapes.fit_cap(subdivide=0)
    new = sc.hs_cap
    check(r == {'FINISHED'} and new is not None and new != cap and new.get('hs_cap_of') == "Head" and new.parent == other,
          "name reused: Fit Hair Cap makes the other head's cap", f"{r}, {getattr(new, 'name', None)}")
    check(snapshot(cap) == kept and cap.name == "Hair Cap" and not cap.hide_get(),
          "name reused: Fit Hair Cap leaves the first head's cap as it was", cap.name)
    replaced = getattr(addon, "_replaced_cap", None)
    if check(replaced is not None, "Make and Fit Hair Cap share one test of the cap they replace"):
        sc.hs_cap = cap
        check(replaced(sc, other) is None, "name reused: Make Hair Cap would not delete the first head's cap")
        check(replaced(sc, first) is None,
              "renamed: Make Hair Cap does not delete a cap whose tag names another (only ever narrower than 1.2.159)")
        sc.hs_cap = new
        check(replaced(sc, other) == new, "Make Hair Cap replaces the cap made for this head, as before")
        check(replaced(sc, other, new) is None, "Fit Hair Cap does not replace the cap it is fitting")

        # tagged with this head's name and tied to it, but tied to another mesh too: never deleted or hidden
        mixed = []
        for name, parent, kind, target in (("Mixed Wrap", other, "SHRINKWRAP", first),
                                           ("Mixed Deform", other, "SURFACE_DEFORM", first),
                                           ("Mixed Parent", first, "SURFACE_DEFORM", other)):
            m = ball(name, HEAD + .0003, wc, above=.02)
            m['hs_cap_of'] = "Head"
            m.parent = parent
            m.modifiers.new("Tie", kind).target = target
            mixed.append(m)
            sc.hs_cap = m
            check(heads.cap_of(m, other), f"mixed ties: {name} still counts as the head's for roots (cap_of unchanged)")
            check(replaced(sc, other) is None and replaced(sc, first) is None,
                  f"mixed ties: Make Hair Cap would not delete {name} (tied to the head and to another mesh)")
        loose_own = ball("Own Untagged", HEAD + .0003, wc, above=.02)
        loose_own.parent = other
        sc.hs_cap = loose_own
        check(replaced(sc, other) is None, "an untagged cap (the person's own) is never replaced, as before")

        m = mixed[0]
        sc.hs_cap = m
        kept_m = snapshot(m)
        scalp2 = ball("Scalp 2", HEAD + .002, wc, above=HAIRLINE)
        for o in sc.objects:
            o.select_set(False)
        scalp2.select_set(True)
        vl.objects.active = scalp2
        r = bpy.ops.hair_shapes.fit_cap(subdivide=0)
        check(r == {'FINISHED'} and sc.hs_cap == scalp2 and snapshot(m) == kept_m and not m.hide_get()
              and m.name == "Mixed Wrap", "mixed ties: Fit Hair Cap leaves the old cap as it was (not hidden or renamed)",
              f"{r}, {m.name}, hidden {m.hide_get()}")

    # ---- 3. the rule on its own
    cap_of = getattr(heads, "cap_of", None)
    if check(cap_of is not None, "heads.cap_of exists"):
        own = ball("My Cap", HEAD + .0003, CENTRE + SHIFT, above=.02)
        tied = ball("My Tied Cap", HEAD + .0003, CENTRE - SHIFT, above=.02)
        tied.parent = first
        loose = ball("Loose Tagged", HEAD + .0003, CENTRE - SHIFT, above=.02)
        loose['hs_cap_of'] = "Head"
        arm = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
        sc.collection.objects.link(arm)
        rigged = ball("Rigged Cap", HEAD + .0003, CENTRE - SHIFT, above=.02)
        rigged['hs_cap_of'] = "Head"
        rigged.parent = arm
        wrapped = ball("Wrapped Cap", HEAD + .0003, CENTRE + SHIFT, above=.02)
        wrapped['hs_cap_of'] = "Someone"
        wrapped.modifiers.new("Onto Head", "SHRINKWRAP").target = first
        table = [
            (cap, first, True, "the add-on's cap, its head renamed (parent and Surface Deform)"),
            (cap, other, False, "the add-on's cap, for a different head that has its old name"),
            (new, other, True, "a cap fitted to the head"),
            (own, other, True, "the person's own cap, untagged and loose"),
            (tied, other, True, "the person's own cap, untagged, parented to another mesh (set by hand: used as before)"),
            (loose, other, True, "a tagged cap tied to nothing, its tag the head's name (as before)"),
            (loose, first, False, "a tagged cap tied to nothing, its tag another name (as before)"),
            (rigged, other, True, "a tagged cap parented to an armature, its tag the head's name (no mesh tie)"),
            (wrapped, first, True, "a cap shrinkwrapped onto the head, its tag another name"),
            (wrapped, other, False, "a cap shrinkwrapped onto another head"),
            (other, other, False, "the head itself"),
            (None, other, False, "no cap"),
            (own, None, True, "no head: an untagged cap is used (as before)"),
            (loose, None, False, "no head: a tagged cap is not (as before)"),
        ]
        for c, h, want, what in table:
            check(cap_of(c, h) == want, f"cap_of: {what}")

    print(f"{len(FAILED)} of the checks failed" if FAILED else "Cap owner checks passed")
    if FAILED:
        raise AssertionError("; ".join(FAILED))


main()
addon.unregister()
