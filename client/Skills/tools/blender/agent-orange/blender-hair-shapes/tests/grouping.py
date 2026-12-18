# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/grouping.py.

Grouping by hand (1.2.137), on a made-up ball head:
- Group Selection (Ctrl+G, "New Group from Selection" at the top of Move to Group): a new group, inside the group the
  selection shares (else at the root level), holding the selected curves and the walls between them, ticked for Build
  Meshes and selected; one undo step takes it back.
- The Hair Shapes Outliner's +: with curves or walls selected it groups them; with nothing, or groups alone, an empty
  group as before.
- Build Meshes on curves drawn outside any group says what to do (Ctrl+G, or Group Them), and Group Them builds.
- New Project by hand starts with "Group 1", selected, so the curves drawn next go into it; from Python it does not.
- Shift and Ctrl on an outliner row, read as the operator reads them (the event state Blender hands a button).
- A file made before: its curves in no group stay there, its groups are the same, after a save and reload."""
import importlib
import json
import math
import os
import sys
import tempfile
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


session, select, outliner, ops_groups = mod("blender.session"), mod("blender.select"), mod("blender.ops_outliner"), mod("blender.ops_groups")
tool, convert_op, keymaps, G = mod("blender.tool"), mod("blender.convert_op"), mod("blender.keymaps"), mod("core.groups")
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


def line(around):
    return [at(HEAD + .004, math.radians(70 - 8 * k), around) for k in range(8)]


def clear():
    for kind in (bpy.data.objects, bpy.data.collections, bpy.data.meshes, bpy.data.curves, bpy.data.hair_curves, bpy.data.texts):
        for d in list(kind):
            kind.remove(d)
    bpy.context.scene.hs_shapes = bpy.context.scene.hs_surface = None
    bpy.context.view_layer.update()
    select.store(bpy.context.scene.hairmesh, Selection([], []))


def fresh(name="hair"):
    """a project made from Python on a new ball head: no group (as before 1.2.137)"""
    clear()
    head = ball("Head", HEAD)
    root = shapes.project(head, name)
    _r, P = shapes._current()
    assert not G.groupsOf(P), [g.name for g in G.groupsOf(P)]
    return root


def project():
    return shapes._current()[1]


def pick(ids, anchors=()):
    select.store(bpy.context.scene.hairmesh, Selection(list(ids), list(anchors)))


def parent_of(i):
    return project().items[i].parent


def loose(around=(-.3, -.1, .1, .3)):
    """four curves drawn in no group, three walls between them"""
    with shapes.batch():
        cs = [shapes.curve(None, line(a)) for a in around]
        ws = shapes.walls(cs, segs=2, bulge=0.)
    return cs, ws


def state():
    """what an undo must bring back: every item's parent, the ticks, the selection"""
    P = project()
    hm = bpy.context.scene.hairmesh
    return ({i: (it.type, it.parent) for i, it in P.items.items()}, list(P.settings.convChecked), hm.sel_curves, hm.sel_anchors)


# ---------------- Group Selection ----------------

def test_group_selection():
    fresh()
    cs, ws = loose()
    P = project()
    assert set(G.ungroupedIds(P)) == set(cs + ws)
    assert not bpy.ops.hairmesh.group_selection.poll()                # nothing selected: Ctrl+G is Blender's
    pick(cs[:3])
    assert bpy.ops.hairmesh.group_selection.poll()
    # one undo step: Blender's undo needs a window, which background Blender has not, so what is checked is what the
    # undo step holds: the operator is an undo step (UNDO), and it saves the project (a text datablock, as the
    # selection is a scene property: both restored by Blender's undo) once
    assert "UNDO" in bpy.types.HAIRMESH_OT_group_selection.bl_options
    root = session.find_root(bpy.context)
    text = bpy.data.texts[root["hairmesh_text"]].as_string()
    saves = []
    real = session.save_project
    session.save_project = lambda *a, **kw: (saves.append(1), real(*a, **kw))[1]
    try:
        assert bpy.ops.hairmesh.group_selection() == {"FINISHED"}
    finally:
        session.save_project = real
    assert len(saves) == 1, saves
    assert bpy.data.texts[root["hairmesh_text"]].as_string() != text
    P = project()
    g = next(g for g in G.groupsOf(P))
    # the three curves and the two walls between them, not the fourth curve nor the wall to it
    assert {i for i in P.items if P.items[i].parent == g.id} == set(cs[:3] + ws[:2]), [P.items[i].name for i in g.children]
    assert parent_of(cs[3]) is None and parent_of(ws[2]) is None
    assert g.parent is None and g.id in P.settings.convChecked     # at the root level, ticked for Build Meshes
    assert json.loads(bpy.context.scene.hairmesh.sel_curves) == [g.id]   # the group is the selection
    root = session.find_root(bpy.context)
    col = ops_groups.collection_of(ops_groups.root_collection(bpy.context, root), g.id)
    assert col is not None and col.name == g.name, col
    print("group selection:", g.name, "holds", len(g.children), "items")
    # a selection inside a group: the new group is made inside it, beside the curve left out
    P = project()
    g = G.groupsOf(P)[0]
    pick(cs[:2])
    assert bpy.ops.hairmesh.group_selection(name="Inner") == {"FINISHED"}
    P = project()
    inner = next(x for x in G.groupsOf(P) if x.name == "Inner")
    assert inner.parent == g.id and parent_of(cs[0]) == inner.id and parent_of(cs[1]) == inner.id
    assert parent_of(ws[0]) == inner.id and parent_of(ws[1]) == g.id and parent_of(cs[2]) == g.id
    assert inner.id in P.settings.convChecked
    # anchors stand for their curves; a selection over two groups goes to the root level
    pick([], [P.items[cs[3]].anchors[0].id])
    assert bpy.ops.hairmesh.group_selection(name="From anchors") == {"FINISHED"}
    P = project()
    fa = next(x for x in G.groupsOf(P) if x.name == "From anchors")
    assert fa.parent is None and parent_of(cs[3]) == fa.id
    pick([cs[2], cs[3]])
    assert bpy.ops.hairmesh.group_selection(name="Across") == {"FINISHED"}
    P = project()
    across = next(x for x in G.groupsOf(P) if x.name == "Across")
    assert across.parent is None and parent_of(cs[2]) == across.id and parent_of(cs[3]) == across.id
    assert parent_of(ws[2]) == across.id                            # the wall between them came along
    # a group selected alone: Ctrl+G puts it in a new group
    pick([inner.id])
    assert bpy.ops.hairmesh.group_selection(name="Outer") == {"FINISHED"}
    P = project()
    outer = next(x for x in G.groupsOf(P) if x.name == "Outer")
    assert parent_of(inner.id) == outer.id and outer.parent == g.id


def test_menu_and_keys():
    """New Group from Selection tops Move to Group; Ctrl+G is the tool's, on no other item of it"""
    fresh()
    cs, _ws = loose()
    pick(cs[:1])
    items = tool.move_to_group_menu_items(bpy.context)
    assert items[0][1] == "hairmesh.group_selection" and items[0][2] == "New Group from Selection (Ctrl+G)", items[0]
    keys = [(i, e) for i, e, _p in keymaps.TOOL_ITEMS if e["type"] == "G" and e.get("ctrl")]
    assert keys == [("hairmesh.group_selection", {"type": "G", "value": "PRESS", "ctrl": True})], keys
    assert not any(e.get("any") and e["type"] == "G" for _i, e, _p in keymaps.TOOL_ITEMS)
    pick([])
    assert tool.move_to_group_menu_items(bpy.context)[0][1].endswith("(then Ctrl+G groups them)")


# ---------------- the Outliner's + ----------------

class Layout:
    """a stand-in for a UI layout: every call makes another; operator() records its id"""
    ops = []

    def __init__(self):
        self.__dict__["_props"] = {}

    def __getattr__(self, name):
        if name == "operator":
            def operator(idname, **kw):
                Layout.ops.append(idname)
                return Layout()
            return operator
        return lambda *a, **kw: Layout()

    def __setattr__(self, name, value):
        self._props[name] = value


def plus_button():
    Layout.ops = []
    outliner.draw_outliner(Layout(), bpy.context, outliner.UNITS_X)
    got = [i for i in Layout.ops if i in ("hairmesh.group_selection", "hairmesh.add_group")]
    assert len(got) == 1, Layout.ops
    return got[0]


def test_plus():
    fresh()
    cs, _ws = loose()
    pick([])
    assert plus_button() == "hairmesh.add_group"                    # nothing selected: an empty group, as before
    assert bpy.ops.hairmesh.add_group() == {"FINISHED"}
    P = project()
    empty = G.groupsOf(P)[0]
    assert not empty.children and all(parent_of(c) is None for c in cs)
    pick([empty.id])
    assert plus_button() == "hairmesh.add_group"                    # a group alone: a sub-group in it, as before
    pick(cs[:2])
    assert plus_button() == "hairmesh.group_selection"              # curves: + groups them (Ctrl+G)
    pick([], [project().items[cs[0]].anchors[1].id])
    assert plus_button() == "hairmesh.group_selection"


# ---------------- Build Meshes with curves in no group ----------------

def test_build_meshes():
    fresh()
    cs, ws = loose()
    P = project()
    why = convert_op.nothing_to_convert(P)
    assert why == ops_groups.UNGROUPED_WHY and "Ctrl+G" in why, why
    assert bpy.ops.hairmesh.convert() == {"CANCELLED"}
    rows = tool.conversion_rows(bpy.context, P)
    flat = json.dumps(rows, default=str)
    assert "4 curves and 3 walls in no group: no mesh" in flat and "hairmesh.group_ungrouped" in flat, flat[:600]
    assert "No groups yet: Ctrl+G groups the selected curves" in flat
    assert bpy.ops.hairmesh.group_ungrouped() == {"FINISHED"}
    P = project()
    g = G.groupsOf(P)[0]
    assert {i for i in P.items if P.items[i].parent == g.id} == set(cs + ws) and not G.ungroupedIds(P)
    assert convert_op.nothing_to_convert(P) is None
    assert "in no group" not in json.dumps(tool.conversion_rows(bpy.context, P), default=str)
    made = shapes.convert()
    assert len(made) == 1, made
    print("build meshes after Group Them:", [o.name for o in made])
    # a project from Python with no curve yet says how to start
    fresh("empty")
    assert convert_op.nothing_to_convert(project()).startswith("No groups yet"), convert_op.nothing_to_convert(project())


# ---------------- New Project by hand ----------------

def test_new_project_by_hand():
    """New Project as its button runs it (first_group, which invoke turns on): Group 1, selected; a curve drawn and its
    neighbour go into it, F's walls too, and Build Meshes makes its mesh"""
    clear()
    head = ball("Head", HEAD)
    vl = bpy.context.view_layer
    for o in vl.objects:
        o.select_set(False)
    head.select_set(True)
    vl.objects.active = head
    assert bpy.ops.hairmesh.new_project(name="by hand", use_head=True, first_group=True) == {"FINISHED"}
    root, P = shapes._current()
    gs = G.groupsOf(P)
    assert [g.name for g in gs] == ["Group 1"] and gs[0].id in P.settings.convChecked, [g.name for g in gs]
    gid = gs[0].id
    assert json.loads(bpy.context.scene.hairmesh.sel_curves) == [gid]
    m_inv = root.matrix_world.inverted()
    coords, V3 = mod("blender.coords"), mod("core.vec3").V3
    model = lambda p: V3(*coords.from_blender(*(m_inv @ Vector(p))))
    drawn = []
    for a in (-.2, 0., .2):                                         # the Draw's non-modal form, into the group of the selection
        pts = json.dumps([list(model(p).toArray()) for p in line(a)])
        assert bpy.ops.hairmesh.draw_curve(points_json=pts) == {"FINISHED"}
        P = project()
        drawn.append(max(c.id for c in P.curves()))
    assert all(parent_of(c) == gid for c in drawn), [parent_of(c) for c in drawn]
    pick(drawn)
    assert bpy.ops.hairmesh.create_walls() == {"FINISHED"}
    P = project()
    assert all(s.parent == gid for s in P.surfaces()) and len(P.surfaces()) == 2
    assert convert_op.nothing_to_convert(P) is None
    assert len(shapes.convert()) == 1
    # the button's invoke turns it on; Python (S.project, bpy.ops) leaves it off
    assert outliner_prop_default("first_group") is False


def outliner_prop_default(name):
    return bpy.ops.hairmesh.new_project.get_rna_type().properties[name].default


# ---------------- Shift and Ctrl on a row ----------------

class Event(SimpleNamespace):
    def __init__(self, shift=False, ctrl=False, type="LEFTMOUSE", value="RELEASE", type_prev="LEFTMOUSE", value_prev="PRESS"):
        super().__init__(shift=shift, ctrl=ctrl, type=type, value=value, type_prev=type_prev, value_prev=value_prev)


def click(item, event):
    """the row's name button: select_item's own invoke, on a stand-in for the operator with its properties"""
    op = SimpleNamespace(item=item, extend=False, contents=False, rename=False, reports=[])
    op.report = lambda kind, msg: op.reports.append(msg)
    op.execute = lambda ctx: outliner.HAIRMESH_OT_select_item.execute(op, ctx)
    assert outliner.HAIRMESH_OT_select_item.invoke(op, bpy.context, event) == {"FINISHED"}
    outliner._last_click = None                                     # (no double click between the tests' clicks)
    return json.loads(bpy.context.scene.hairmesh.sel_curves)


def test_shift_ctrl():
    held = outliner.held_at_click
    # the event state as Blender hands it to a button: the latest input received
    assert held(True, outliner.SHIFT_KEYS, "LEFTMOUSE", "RELEASE")
    assert not held(False, outliner.SHIFT_KEYS, "LEFTMOUSE", "RELEASE")
    assert held(False, outliner.SHIFT_KEYS, "LEFT_SHIFT", "RELEASE", "LEFTMOUSE", "RELEASE")       # let go before the click was handled
    assert not held(False, outliner.SHIFT_KEYS, "LEFT_SHIFT", "PRESS", "LEFTMOUSE", "RELEASE")
    assert held(False, outliner.CTRL_KEYS, "LEFT_SHIFT", "RELEASE", "RIGHT_CTRL", "RELEASE")        # Ctrl let go, then Shift
    assert not held(False, outliner.CTRL_KEYS, "A", "RELEASE", "LEFT_CTRL", "RELEASE")
    assert outliner.click_mods(Event(type="LEFT_CTRL", type_prev="LEFT_SHIFT", value_prev="RELEASE")) == (True, True)
    assert outliner.row_click(False, True, False) == (True, False)
    assert outliner.row_click(False, False, True) == (True, True)   # Ctrl on a curve adds, as in Blender's Outliner
    assert outliner.row_click(True, False, True) == (False, True)   # Ctrl on a group: what is inside it
    fresh()
    cs, ws = loose()
    pick(cs[:2])
    assert bpy.ops.hairmesh.group_selection(name="Pair") == {"FINISHED"}
    gid = next(g.id for g in G.groupsOf(project()))
    assert click(cs[2], Event()) == [cs[2]]                         # a plain click replaces
    assert click(cs[3], Event(shift=True)) == [cs[2], cs[3]]        # Shift adds
    assert click(cs[3], Event(type="LEFT_SHIFT")) == [cs[2]]        # Shift let go before Blender handled the click: still takes out
    assert click(ws[2], Event(ctrl=True)) == [cs[2], ws[2]]         # Ctrl on a wall adds
    assert click(ws[2], Event(type="RIGHT_CTRL")) == [cs[2]]
    got = click(gid, Event(ctrl=True))                              # Ctrl on a group: everything inside it
    assert set(got) == set(cs[:2] + ws[:1]), got
    assert click(gid, Event(type="LEFT_CTRL")) == got
    assert click(gid, Event()) == [gid]
    # Shift on the arrow opens or closes every group (the same reading of the keys)
    calls = []
    real = outliner.expand_all
    outliner.expand_all = lambda ctx: calls.append(1)
    try:
        op = SimpleNamespace(group=gid, execute=lambda ctx: {"FINISHED"})
        outliner.HAIRMESH_OT_outliner_expand.invoke(op, bpy.context, Event(type="RIGHT_SHIFT"))
    finally:
        outliner.expand_all = real
    assert calls == [1]
    doc = outliner.HAIRMESH_OT_select_item.__doc__
    assert "Shift or Ctrl adds or takes out" in doc and "Ctrl on a group selects everything inside it" in doc
    assert "drag" not in bpy.types.HAIRMESH_OT_move_to_group.__doc__.split("(")[0]


# ---------------- an older file ----------------

def test_old_file():
    """a project made the old way (from Python: no Group 1), with a converted group and curves left in no group: after
    a save and reload nothing moved, the groups and ticks are the same, and Build Meshes still makes the group's mesh"""
    fresh("old")
    with shapes.batch():
        gid = shapes.group("Back")
        ids = [shapes.curve(gid, line(a)) for a in (2.9, 3.1, 3.3)]
        shapes.walls(ids, segs=2, bulge=0.)
    stray, stray_walls = loose((-.3, -.1))
    shapes.convert()
    before = state()[:2]
    path = os.path.join(tempfile.mkdtemp(), "old.blend")
    bpy.ops.wm.save_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    assert state()[:2] == before
    P = project()
    assert set(G.ungroupedIds(P)) == set(stray + stray_walls)
    assert convert_op.nothing_to_convert(P) is None                 # the group still converts; the strays stay put
    assert len(shapes.convert()) == 1
    shapes_only = lambda items: {i: v for i, v in items.items() if v[0] != "mesh"}   # (a mesh built again is a new item)
    assert shapes_only(state()[0]) == shapes_only(before[0])
    assert shapes.ungrouped() == G.ungroupedIds(project())
    g = shapes.group_items(stray, name="Strays")
    P = project()
    assert {i for i in P.items if P.items[i].parent == g} == set(stray + stray_walls) and g in P.settings.convChecked


def main():
    test_shift_ctrl()
    test_menu_and_keys()
    test_plus()
    test_group_selection()
    test_build_meshes()
    test_new_project_by_hand()
    test_old_file()
    print("grouping: all passed")


try:
    main()
finally:
    addon.unregister()
