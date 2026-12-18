# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/by_hand.py.

What a person does by hand with the Hair Shapes tool, on a made-up ball head:
- 1.2.150, no Weld Ends or Attach Ends: a dragged anchor lights no anchor, its release opens no weld pie and attaches
  nothing; a drawn curve's ends join nothing and nothing is lit under the cursor; an end attached in an older file
  still slides along its curve; the Viewport tab has no Attach Ends or Weld Ends checkbox; the properties stay
  registered; the Draw's scripted ends_json still joins what it names.
- 1.2.151, curves always in a group: Draw (points and a Freehand stroke), Curve Through, Curve Between and Average
  put a new curve into the selected group, else the group of the curve drawn last, and make Group 1 in a project
  with none; never the root level. A drawing of one point leaves no group; two projects switched keep apart.
- 1.2.152, Average keeps the wall: the wall between the two curves becomes two walls through the middle curve, the
  built mesh passes through it, Grow Hair sees the change, a Second Surface stays whole, the text from before (what
  Ctrl+Z restores) has the single wall."""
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


ops_groups = mod("blender.ops_groups")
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
    assert "weld_ends" not in rows and "attach_ends" not in rows and "live_preview" in rows, rows[:400]   # (1.2.156: Drag on Head gone too)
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


# ---------------- 1.2.151: curves made by hand always go into a group ----------------

def draw_points(root, pts, **kw):
    return bpy.ops.hairmesh.draw_curve(points_json=json.dumps([list(model(root, p).toArray()) for p in pts]), **kw)


def newest():
    return max(project().curves(), key=lambda c: c.id)


def counting_saves(fn):
    saves = []
    real = session.save_project
    session.save_project = lambda *a, **kw: (saves.append(1), real(*a, **kw))[1]
    try:
        return fn(), len(saves)
    finally:
        session.save_project = real


def test_always_in_group():
    """a project with no group (made from Python, before 1.2.137, or with Start with a Group unticked): the first curve
    drawn makes Group 1; nothing selected, the group of the curve drawn last; a selected group, that one; never the
    root level, whatever made the curve (Draw, Freehand, Curve Through, Curve Between, Average)"""
    root = fresh()
    pick([])
    P = project()
    assert ops_draw.home_group(bpy.context, P, create=False) is None
    rows = json.dumps(ops_draw.draw_tool_rows(bpy.context, P, tool.ROOM), default=str)
    assert "Group 1 (made with the first curve)" in rows and "(root level)" not in rows, rows[:300]
    r, saves = counting_saves(lambda: draw_points(root, line(-.3)))
    assert r == {"FINISHED"} and saves == 1, (r, saves)              # (one undo step: Group 1 and the curve together)
    P = project()
    gs = G.groupsOf(P)
    assert [g.name for g in gs] == ["Group 1"] and gs[0].id in P.settings.convChecked, [g.name for g in gs]
    gid = gs[0].id
    assert newest().parent == gid
    col = ops_groups.collection_of(ops_groups.root_collection(bpy.context, root), gid)
    assert col is not None and col.name == "Group 1", col
    # nothing selected again (Alt+A, a click on nothing): the group of the curve drawn last
    pick([])
    assert draw_points(root, line(-.1)) == {"FINISHED"} and newest().parent == gid
    assert not any("(root level)" in str(it) for it in ops_draw.target_menu_items(bpy.context))
    # another group, not selected: still the group of the curve drawn last; selected: that one, and then it is the last
    back = shapes.group("Back")
    pick([])
    assert draw_points(root, line(.1)) == {"FINISHED"} and newest().parent == gid
    pick([back])
    assert draw_points(root, line(2.9)) == {"FINISHED"} and newest().parent == back
    pick([])
    assert draw_points(root, line(3.1)) == {"FINISHED"} and newest().parent == back
    # a curve in no group (from Python, or an older file) stays there; selected, a new curve still goes into a group
    loose = shapes.curve(None, line(1.5))
    loose2 = shapes.curve(None, line(1.2))
    assert project().items[loose].parent is None and project().items[loose2].parent is None
    pick([loose])
    assert draw_points(root, line(1.7)) == {"FINISHED"} and newest().parent == back
    # Freehand (the stroke's scripted form)
    pick([])
    pts = [model(root, p) for p in line(3.3)]
    normals = [p.clone().sub(model(root, CENTRE)).normalize() for p in pts]
    stroke = json.dumps({"pts": [[p.x, p.y, p.z] for p in pts], "normals": [[n.x, n.y, n.z] for n in normals]})
    assert bpy.ops.hairmesh.draw_curve(stroke_json=stroke) == {"FINISHED"} and newest().parent == back
    # Curve Through and Curve Between, from the anchors of curves in no group
    P = project()
    A, B = P.items[loose], P.items[loose2]
    pick([], [A.anchors[0].id, A.anchors[3].id, B.anchors[5].id])
    assert bpy.ops.hairmesh.curve_through() == {"FINISHED"} and newest().parent == back
    P = project()
    A, B = P.items[loose], P.items[loose2]
    assert bpy.ops.hairmesh.curve_between(a=A.anchors[-1].id, b=B.anchors[-1].id) == {"FINISHED"} and newest().parent == back
    # Average of two curves in no group (no wall between them)
    pick([loose, loose2])
    assert bpy.ops.hairmesh.average_curve() == {"FINISHED"} and newest().parent == back
    P = project()
    assert P.items[loose].parent is None and P.items[loose2].parent is None   # (the curves in no group stay there)
    assert set(G.ungroupedIds(P)) == {loose, loose2}                 # (Group Them still gathers them)
    # from Python: S.curve(None, ...) in no group, draw_curve(group=...) in that group, as before
    assert project().items[shapes.curve(None, line(.5))].parent is None
    assert draw_points(root, line(.7), group=gid) == {"FINISHED"} and newest().parent == gid
    print("always in a group: Group 1 made, then", project().items[back].name, "by the selection and the last curve")


def test_cancelled_and_new_project():
    """a drawing that makes no curve leaves no Group 1 behind; New Project by hand still starts with Group 1 and the
    curves go into it"""
    root = fresh("cancel")
    pick([])
    assert draw_points(root, line(0.)[:1]) == {"CANCELLED"}
    assert not G.groupsOf(project())
    clear()
    head = ball("Head", HEAD)
    bpy.context.view_layer.objects.active = head
    assert bpy.ops.hairmesh.new_project(name="by hand", use_head=True, first_group=True) == {"FINISHED"}
    root, P = shapes._current()
    gid = G.groupsOf(P)[0].id
    pick([])                                                        # (the Group 1 selection lost: a click on nothing)
    assert draw_points(root, line(0.)) == {"FINISHED"} and newest().parent == gid
    assert [g.name for g in G.groupsOf(project())] == ["Group 1"]


def test_switched_project():
    """the selection is the scene's: after the Project dropdown switches to another project, the old ids name nothing
    there (or something else) and a new curve still goes into one of this project's groups"""
    root1 = fresh("one")
    pick([])
    assert draw_points(root1, line(0.)) == {"FINISHED"}
    g1 = G.groupsOf(project())[0].id
    pick([g1, newest().id])
    head2 = ball("Head 2", HEAD)
    root2 = shapes.project(head2, "two")
    assert session.find_root(bpy.context) == root2
    assert draw_points(root2, line(.4)) == {"FINISHED"}
    P2 = project()
    assert [g.name for g in G.groupsOf(P2)] == ["Group 1"] and newest().parent == G.groupsOf(P2)[0].id
    coll1 = next(c for c in bpy.data.collections if c.get("hairmesh_root") == root1.name)
    assert bpy.ops.hair_shapes.use_project(project=coll1.name) == {"FINISHED"}
    assert session.find_root(bpy.context) == root1
    assert draw_points(root1, line(.2)) == {"FINISHED"}
    assert newest().parent == g1 and len(G.groupsOf(project())) == 1
    print("switched projects: each new curve in its own project's group")


# ---------------- 1.2.152: Average keeps the wall ----------------

def mesh_distance(obs, points):
    """the largest of the points' distances (world) to the nearest of the meshes' surfaces"""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    trees = []
    for ob in obs:
        me = ob.evaluated_get(dg).to_mesh()
        trees.append(BVHTree.FromPolygons([ob.matrix_world @ v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons]))
        ob.evaluated_get(dg).to_mesh_clear()
    return max(min(t.find_nearest(p)[3] for t in trees) for p in points)


def test_average_keeps_wall():
    """two curves and the wall between them; Average makes the middle curve part of the wall (A-M, M-B, in the same
    group); Build Meshes then passes through M, and Grow Hair sees the walls changed; the project's text from before
    (what one undo puts back) has the single wall"""
    root = fresh()
    gid = shapes.group("Lock")
    with shapes.batch():
        a = shapes.curve(gid, line(-.25))
        b = shapes.curve(gid, line(.25))
        shapes.walls([a, b], segs=2, bulge=.15)
    before = shapes.convert()
    assert len(before) == 1
    P = project()
    wall = next(s for s in P.surfaces() if {s.a, s.b} == {a, b})
    text = bpy.data.texts[root["hairmesh_text"]].as_string()
    pick([a, b])
    assert "UNDO" in bpy.types.HAIRMESH_OT_average_curve.bl_options
    r, saves = counting_saves(lambda: bpy.ops.hairmesh.average_curve())
    assert r == {"FINISHED"} and saves == 1, (r, saves)
    P = project()
    m = newest()
    assert m.parent == gid and m.name == "Average curve"
    pairs = sorted((s.a, s.b) for s in P.surfaces())
    assert pairs == sorted([(a, m.id), (m.id, b)]) or pairs == sorted([(b, m.id), (m.id, a)]), pairs
    assert wall.id not in P.items and all(s.parent == gid for s in P.surfaces())
    assert all(s.p["segs"] == 1 and s.p["bulge"] == .15 for s in P.surfaces()), [s.p for s in P.surfaces()]
    assert json.loads(bpy.context.scene.hairmesh.sel_curves) == [m.id]
    world_m = [root.matrix_world @ Vector(coords.to_blender(x.pos)) for x in m.anchors]
    off_before = mesh_distance(before, world_m)
    grow = importlib.import_module("scripts.grow")
    plan = grow.build_plan(root, P, gid)
    assert plan[0] == [gid] and plan[1] in ("new walls", "changed"), plan
    after = shapes.convert()
    off_after = mesh_distance(after, world_m)
    assert off_before > .002 and off_after < .0005, (off_before, off_after)
    print(f"average keeps the wall: M was {off_before * 1000:.1f} mm off the mesh, now {off_after * 1000:.2f} mm")
    # one undo: Blender puts the project's text back (undo needs a window: the text is put back by hand here)
    bpy.data.texts[root["hairmesh_text"]].from_string(text)
    session.forget_model(root.name)
    P = project()
    assert [(s.a, s.b) for s in P.surfaces()] == [(wall.a, wall.b)] and m.id not in P.items
    # a wall with a second surface: its back stays one wall from B to A, the front runs through M
    P = project()
    w = P.surfaces()[0]
    w.p.update({"b2on": True, "b2bulge": .1, "b2segs": 1})
    session.save_project(root, P)
    pick([a, b])
    assert bpy.ops.hairmesh.average_curve() == {"FINISHED"}
    P = project()
    m = newest()
    pairs = sorted(tuple(sorted((s.a, s.b))) for s in P.surfaces())
    assert pairs == sorted([tuple(sorted((a, m.id))), tuple(sorted((m.id, b))), tuple(sorted((a, b)))]), pairs
    back = next(s for s in P.surfaces() if {s.a, s.b} == {a, b})
    assert back.p["bulge"] == .1 and not back.p.get("b2on") and not any(s.p.get("b2on") for s in P.surfaces())
    # with no wall between them, the middle curve is made as before: no wall changes
    root = fresh("plain")
    gid = shapes.group("Plain")
    with shapes.batch():
        a = shapes.curve(gid, line(-.25))
        b = shapes.curve(gid, line(.25))
    pick([a, b])
    assert bpy.ops.hairmesh.average_curve() == {"FINISHED"}
    P = project()
    assert not P.surfaces() and newest().parent == gid


def main():
    test_no_weld_attach()
    test_attached_before_slides()
    test_always_in_group()
    test_cancelled_and_new_project()
    test_switched_project()
    test_average_keeps_wall()
    print("by_hand: all passed")


main()
