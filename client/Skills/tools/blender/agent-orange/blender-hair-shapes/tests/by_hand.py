# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/by_hand.py.

What a person does by hand with the Hair Shapes tool, on a made-up ball head:
- 1.2.150, no Weld Ends or Attach Ends: a dragged anchor lights no anchor, its release opens no weld pie and attaches
  nothing; a drawn curve's ends join nothing and nothing is lit under the cursor; an end attached in an older file
  still slides along its curve; the Viewport tab has no Attach Ends or Weld Ends checkbox; the properties stay
  registered; the Draw's scripted ends_json still joins what it names."""
import importlib
import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
shapes = importlib.import_module("scripts.shape_tools")
_pkg = shapes.tools()


def mod(name):
    return importlib.import_module(f"{_pkg.__name__}.{name}")


session, select, tool, ops_gizmo, ops_draw, ops_weld = (mod("blender.session"), mod("blender.select"), mod("blender.tool"),
                                                         mod("blender.ops_gizmo"), mod("blender.ops_draw"), mod("blender.ops_weld"))
coords, V3, AT, CM, G = mod("blender.coords"), mod("core.vec3").V3, mod("core.attach"), mod("core.curves"), mod("core.groups")
Selection = mod("core.selection").Selection

CENTRE = Vector((0., 0., 1.5))
HEAD = .09


def ball(name, radius):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=radius, matrix=Matrix.Translation(CENTRE))
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def at(radius, up, around):
    return CENTRE + Vector((radius * math.cos(up) * math.sin(around), -radius * math.cos(up) * math.cos(around), radius * math.sin(up)))


def line(around, top=70):
    return [at(HEAD + .004, math.radians(top - 8 * k), around) for k in range(8)]


def clear():
    for kind in (bpy.data.objects, bpy.data.collections, bpy.data.meshes, bpy.data.curves, bpy.data.hair_curves, bpy.data.texts):
        for d in list(kind):
            kind.remove(d)
    bpy.context.scene.hs_shapes = bpy.context.scene.hs_surface = None
    bpy.context.view_layer.update()
    select.store(bpy.context.scene.hairmesh, Selection([], []))


def fresh(name="hair"):
    """a project made from Python on a new ball head: no group"""
    clear()
    head = ball("Head", HEAD)
    return shapes.project(head, name)


def project():
    return shapes._current()[1]


def pick(ids, anchors=()):
    select.store(bpy.context.scene.hairmesh, Selection(list(ids), list(anchors)))


def model(root, p):
    return V3(*coords.from_blender(*(root.matrix_world.inverted() @ Vector(p))))


def flat_view(c):
    """a stand-in for the drag's view: the model seen straight along the axis the curve spreads least on, 4000 px a unit"""
    pts = [s.p for s in c.samples]
    span = [max(getattr(p, k) for p in pts) - min(getattr(p, k) for p in pts) for k in "xyz"]
    keep = [k for k, _s in sorted(zip("xyz", span), key=lambda x: -x[1])[:2]]
    return SimpleNamespace(project=lambda p: (getattr(p, keep[0]) * 4000., getattr(p, keep[1]) * 4000., 0.5), px=lambda r: r,
                           context=bpy.context)


# ---------------- 1.2.150: no Weld Ends or Attach Ends ----------------

def test_no_weld_attach():
    root = fresh()
    gid = shapes.group("Side")
    a_id, b_id = shapes.curve(gid, line(-.2)), shapes.curve(gid, line(.2))
    P = project()
    CM.rebuild_dirty(P)
    A, B = P.items[a_id], P.items[b_id]
    assert ops_gizmo.weld_by_hand() is False and ops_gizmo.attach_by_hand() is False
    # the properties stay registered (older files and scripts), and the Viewport tab shows neither
    hm = bpy.context.scene.hairmesh
    assert hasattr(hm, "weld_ends") and hasattr(hm, "attach_ends")
    hm.weld_ends = True; hm.attach_ends = True                      # (an older file's values: read by nothing)
    rows = json.dumps(tool.options_rows(bpy.context), default=str)
    assert "weld_ends" not in rows and "attach_ends" not in rows and "Drag on Head" in rows, rows[:400]
    # a dragged anchor let go on another one: nothing lit, no weld pie, no attachment
    a = A.anchors[-1]
    a.pos.copy(B.anchors[-1].pos)
    sel = Selection([], [a.id])
    assert ops_gizmo.find_weld(None, P, a, [B.anchors[-1]]) is None
    ops_weld.pending = {"a": 1}
    assert ops_gizmo.check_weld(None, P, sel, a) is False and ops_weld.pending is None
    assert ops_gizmo.attach_on_release(None, P, sel, [a]) is None and a.att is None
    assert ops_gizmo.release_one(None, P, sel, [a]) is None
    ops_gizmo.attach_preview(None, P, [a])
    assert ops_gizmo.drawmod.attach_dot is None and ops_gizmo.drawmod.attach_curve is None
    # the Draw: an end on an anchor or a curve joins nothing, and nothing is lit under the cursor
    assert ops_draw.end_pick(bpy.context, P, B.anchors[0], a_id, False) == (None, None)
    ops_gizmo.drawmod.weld_cand = 5
    ops_draw.end_hover(bpy.context, P, B.anchors[0].pos.clone(), None, False)
    assert ops_gizmo.drawmod.weld_cand is None
    hm.subtool = "DRAW"; hm.draw_mode = "ANCHORS"
    assert not bpy.ops.hairmesh.draw_hover.poll()
    hm.subtool = "SELECT"
    doc = bpy.types.HAIRMESH_OT_draw_curve.__doc__
    assert "welds" not in doc and "Its ends join no other curve" in doc, doc
    assert "Ctrl while drawing" not in ops_draw.FREEHAND_HELP
    # the scripted ends_json still joins what it names (Python keeps its output)
    session.forget_model(root.name)
    P = project()
    start = P.items[b_id].anchors[0]
    pts = json.dumps([list(start.pos.toArray())] + [list(model(root, p).toArray()) for p in line(0.)[1:]])
    assert bpy.ops.hairmesh.draw_curve(points_json=pts, group=gid, ends_json=json.dumps({"first": ["weld", start.id]})) == {"FINISHED"}
    P = project()
    new = max(P.curves(), key=lambda c: c.id)
    assert new.anchors[0].id == start.id, (new.anchors[0].id, start.id)
    print("no weld / attach by hand: checked; ends_json still welds")


def test_attached_before_slides():
    """an end attached in an older file stays attached, and its plain drag slides it along the curve that holds it"""
    root = fresh()
    gid = shapes.group("Side")
    host_id = shapes.curve(gid, line(0.))
    end_id = shapes.curve(gid, line(.35, top=40))
    P = project()
    CM.rebuild_dirty(P)
    host, c = P.items[host_id], P.items[end_id]
    a = c.anchors[-1]
    AT.attachTip(P, a, host, 0.6)
    session.save_project(root, P)
    session.forget_model(root.name)
    P = project()
    CM.rebuild_dirty(P)
    host, a = P.items[host_id], P.items[end_id].anchors[-1]
    assert a.att is not None and a.att.c == host_id
    t0 = a.att.t
    pointOnCurve = mod("core.geom").pointOnCurve
    nudge = pointOnCurve(host, 0.7)
    a.pos.copy(nudge.clone().addScaledVector(V3(1., 0., 0.), 1e-5))   # (the drag puts it a hair beside the curve)
    assert ops_gizmo.slide_held(flat_view(host), P, [a]) is True
    assert a.att is not None and a.att.c == host_id and a.att.t > t0, a.att
    assert a.pos.distanceTo(pointOnCurve(host, a.att.t)) < 1e-6
    print("an end attached before slides along its curve:", round(t0, 3), "->", round(a.att.t, 3))


def main():
    test_no_weld_attach()
    test_attached_before_slides()
    print("by_hand: all passed")


main()
