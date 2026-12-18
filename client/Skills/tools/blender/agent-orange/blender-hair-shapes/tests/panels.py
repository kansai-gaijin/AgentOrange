# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/panels.py.

One Hair tab in stage order (1.2.146): the Hair and Hair Shapes sidebar tabs are one Hair tab whose panels run
1 Setup to 7 Finish, every operator, menu and pop-over a panel offered before the merge is still offered by one,
the hidden-workspace notice is still there, the preference "Hair panels outside Hair Studio" hides the tab outside
the studio, and the Hair Shapes panels' rows still measure the sidebar. Removed on purpose since: Drag on Head
(1.2.156), from the Viewport tab and the pie, its property still registered.

The panels are drawn into a stand-in layout that records what they offer (Blender draws nothing in background
mode). With -- --record it prints what the panels offer now, for OFFERED."""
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
shapes = importlib.import_module("scripts.shape_tools")

CENTRE = Vector((0., 0., 1.5))
HEAD = .09

# What the Hair and Hair Shapes tabs offered just before the merge (1.2.145), with the scene of build(), as --record
# printed it: every one must still be offered by a panel of the Hair tab.
OFFERED = [
    'HAIRMESH_PT_popup',
    'hair_shapes.add_bun',
    'hair_shapes.bake',
    'hair_shapes.bake_guides',
    'hair_shapes.braid',
    'hair_shapes.braid_live',
    'hair_shapes.bun',
    'hair_shapes.cards',
    'hair_shapes.check_bare',
    'hair_shapes.check_inside',
    'hair_shapes.delete_section',
    'hair_shapes.export_groom',
    'hair_shapes.fit_cap',
    'hair_shapes.fit_reference',
    'hair_shapes.flip_roots',
    'hair_shapes.follow',
    'hair_shapes.game_budget',
    'hair_shapes.grow_hair',                   # (1.2.147: in place of Convert Section and Strands from Hair Shapes)
    'hair_shapes.hide_shapes',
    'hair_shapes.make_cap',
    'hair_shapes.new_material',
    'hair_shapes.open_studio',
    'hair_shapes.reference_views',
    'hair_shapes.scalp_braid',
    'hair_shapes.scalp_braid_around',
    'hair_shapes.stack',
    'hair_shapes.strand_counts',
    'hair_shapes.tubes',
    'hair_shapes.unbake',
    'hair_shapes.use_project',
    'hairmesh.add_group',
    'hairmesh.cancel_conversion',
    'hairmesh.confirm_conversion',
    'hairmesh.conversion_view',
    'hairmesh.convert',
    'hairmesh.cycle_guides_mode',
    'hairmesh.delete_selected',
    'hairmesh.expand_all',
    'hairmesh.export_project',
    'hairmesh.import_project',
    'hairmesh.isolate',
    'hairmesh.isolate_group',
    'hairmesh.isolate_head',
    'hairmesh.live_rebuild',
    'hairmesh.merge_dist_auto',
    'hairmesh.merge_dist_pick',
    'hairmesh.migrate_project',
    'hairmesh.new_project',
    'hairmesh.outliner_cut',
    'hairmesh.outliner_expand',
    'hairmesh.outliner_move',
    'hairmesh.outliner_paste',
    'hairmesh.outliner_reveal',
    'hairmesh.save_project',
    'hairmesh.select_group',
    'hairmesh.select_item',
    'hairmesh.set_head',
    'hairmesh.set_subtool',
    'hairmesh.solo',
    'hairmesh.step_from_object',
    'hairmesh.through_head',
    'hairmesh.tick_all',
    'hairmesh.tick_group',
    'hairmesh.tick_top',
    'hairmesh.toggle_tool',
    'hairmesh.toggle_visible',
    'hairmesh.why',
    'preferences.addon_show',
]


class Props:
    """stands for the properties an operator button returns"""
    def __setattr__(self, name, value):
        pass

    def __getattr__(self, name):
        return None


class Rec:
    """A stand-in for UILayout: records the operators, menus and pop-overs drawn into it, takes everything else."""
    def __init__(self, found):
        object.__setattr__(self, "_found", found)

    def operator(self, idname, *a, **k):
        self._found.add(idname)
        return Props()

    def operator_menu_enum(self, idname, *a, **k):
        self._found.add(idname)
        return Props()

    def menu(self, name, *a, **k):
        self._found.add(name)

    def popover(self, panel=None, *a, **k):
        self._found.add(panel)

    def panel(self, *a, **k):
        return Rec(self._found), Rec(self._found)

    panel_prop = panel

    def __setattr__(self, name, value):
        pass

    def __getattr__(self, name):
        return lambda *a, **k: Rec(self._found)


class PropRec(Rec):
    """Rec that also records the properties drawn, as prop:<name>"""
    def prop(self, _data, name, *a, **k):
        self._found.add("prop:" + name)
        return Props()

    def panel(self, *a, **k):
        return PropRec(self._found), PropRec(self._found)

    panel_prop = panel

    def __getattr__(self, name):
        return lambda *a, **k: PropRec(self._found)


def hair_panels(categories):
    """the registered sidebar panels of these tabs, sub-panels included"""
    out = []
    for c in bpy.types.Panel.__subclasses__():
        if getattr(bpy.types, c.__name__, None) is not c:
            continue
        if c.bl_space_type == "VIEW_3D" and c.bl_region_type == "UI" and getattr(c, "bl_category", "") in categories:
            out.append(c)
    return out


def offered(categories):
    """what the panels that show now offer; a panel whose draw fails fails the test"""
    found = set()
    ctx = bpy.context
    for c in hair_panels(categories):
        if hasattr(c, "poll") and not c.poll(ctx):
            continue
        me = type("Me", (), {})()
        me.layout = Rec(found)
        me.bl_label = c.bl_label
        for fn in ("draw_header", "draw"):
            if hasattr(c, fn):
                getattr(c, fn)(me, ctx)
    return found


def at(radius, up, around):
    return CENTRE + Vector((radius * math.cos(up) * math.cos(around), radius * math.cos(up) * math.sin(around),
                            radius * math.sin(up)))


def build():
    """a head, a Hair Shapes project with a drawn section and its hair, a lock section with hair, the hair selected"""
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=HEAD, location=CENTRE, segments=32, ring_count=16)
    head = bpy.context.active_object
    head.name = "Head"
    assert bpy.ops.hairmesh.new_project(name="hair", use_head=True) == {"FINISHED"}
    lines = [[at(HEAD + .004, math.radians(70 - 8 * k), d) for k in range(9)] for d in (-.25, 0., .25)]
    with shapes.batch():
        gid = shapes.group("Bangs")
        ids = [shapes.curve(gid, line) for line in lines]
        shapes.walls(ids, segs=2, bulge=0.)
    shapes.convert(["Bangs"])
    shapes.strands(["Bangs"], layers={"layer1": 2, "layer2": 2}, density=0, points=8)
    hs.lock("Coded", [at(HEAD + .002 + .01 * k, math.radians(40), math.pi) for k in range(4)], radii=.004)
    hs.hair("Hair coded", guides=4, children=4, trim=0, noise=0, frizz=0, clump=0)
    bpy.ops.object.select_all(action="DESELECT")
    hair = bpy.data.objects["Hair coded"]
    hair.select_set(True)
    bpy.context.view_layer.objects.active = hair
    bpy.context.view_layer.update()


ORDER = ["1 Setup", "2 References", "3 Draw", "3 Draw: Outliner", "3 Draw: Selection", "3 Draw: Viewport",
         "3 Draw: Braids, Buns, Cards", "4 Grow Hair", "4 Grow: Build Meshes", "5 Style", "5 Style: Hair Settings",
         "5 Style: Hair Material", "6 Check", "7 Bake & Export", "Hair Shapes Shortcuts"]
NOTICE = "HAIRMESH_PT_hidden"


def top_level():
    return sorted((c for c in hair_panels({"Hair"}) if not getattr(c, "bl_parent_id", "") and c.__name__ != NOTICE),
                  key=lambda c: c.bl_order)


def test_order():
    labels = [c.bl_label for c in top_level()]
    assert labels == ORDER, labels
    assert not hair_panels({"Hair Shapes"}), [c.__name__ for c in hair_panels({"Hair Shapes"})]
    stages = [int(lab.split()[0]) for lab in labels if lab[0].isdigit()]
    assert stages == sorted(stages) and sorted(set(stages)) == list(range(1, 8)), stages
    # the ids people's files and SKILL.md name are the same
    for name in ("HS_PT_project", "HS_PT_references", "HS_PT_panel", "HS_PT_settings", "HS_PT_material", "HS_PT_bun",
                 "HS_PT_braid", "HS_PT_check", "HAIRMESH_PT_project", "HAIRMESH_PT_outliner_dock",
                 "HAIRMESH_PT_selection", "HAIRMESH_PT_anchors", "HAIRMESH_PT_curve", "HAIRMESH_PT_wall",
                 "HAIRMESH_PT_group", "HAIRMESH_PT_scissors", "HAIRMESH_PT_conversion", "HAIRMESH_PT_options",
                 "HAIRMESH_PT_shortcuts", NOTICE):
        assert getattr(bpy.types, name, None) is not None, name
    assert bpy.types.HS_PT_bun.bl_parent_id == bpy.types.HS_PT_braid.bl_parent_id == "HS_PT_panel"
    assert bpy.types.HAIRMESH_PT_curve.bl_parent_id == "HAIRMESH_PT_selection"


def test_stages_wait():
    """on an empty scene the later stages say what comes first instead of offering their buttons"""
    found = offered({"Hair"})
    for op in ("hair_shapes.grow_hair", "hair_shapes.stack", "hair_shapes.bake", "hair_shapes.export_groom",
               "hair_shapes.check_inside"):
        assert op not in found, op
    for op in ("hair_shapes.use_project", "hair_shapes.reference_views", "hairmesh.toggle_tool", "hair_shapes.braid"):
        assert op in found, op


def test_offered():
    found = offered({"Hair"})
    lost = [op for op in OFFERED if op not in found]
    assert not lost, f"no panel offers these any more: {lost}"
    for name in OFFERED:
        mod, _, op = name.partition(".")
        assert (hasattr(getattr(bpy.ops, mod), op) if op else getattr(bpy.types, name, None) is not None), name


def test_notice():
    """the hidden-workspace notice: still in the Hair tab, registered without the owner id, shown while the tool is
    active in a workspace that filters the add-on out"""
    pkg = importlib.import_module("scripts.hairmesh.blender")
    owner, tool = pkg.owner, pkg.tool
    cls = getattr(bpy.types, NOTICE)
    assert cls.bl_category == "Hair" and not getattr(cls, "bl_owner_id", "")
    ws = bpy.context.workspace
    was = ws.use_filter_by_owner, tool.is_active
    try:
        ws.use_filter_by_owner = True
        tool.is_active = lambda _c: True
        assert not owner.visible(bpy.context) and cls.poll(bpy.context)
        ws.use_filter_by_owner = False
        assert not cls.poll(bpy.context)
    finally:
        ws.use_filter_by_owner, tool.is_active = was


def test_preference():
    """"Hair panels outside Hair Studio" off: every panel of the Hair tab hides, but in Hair Studio"""
    pkg = importlib.import_module("scripts.hairmesh.blender")
    prefs = pkg.prefs
    studio = importlib.import_module("scripts.studio")
    assert "hair_panels_outside" in prefs.HairMeshPreferences.__annotations__
    ws, _ = studio.open_studio(bpy.context)
    other = next(w for w in bpy.data.workspaces if not w.get(studio.TAG))
    get = prefs.get
    try:
        for outside, where, shown in ((True, other, True), (False, other, False), (False, ws, True)):
            prefs.get = lambda _c=None, o=outside: type("P", (), {"hair_panels_outside": o})()
            with bpy.context.temp_override(workspace=where):
                assert bpy.context.workspace == where
                polls = {c.__name__: c.poll(bpy.context) for c in top_level()}
                if shown:
                    assert polls["HS_PT_project"] and polls["HAIRMESH_PT_project"] and polls["HS_PT_check"], polls
                else:
                    assert not any(polls.values()), polls
    finally:
        prefs.get = get


def test_room():
    """the Hair Shapes panels' rows still measure the sidebar: a top-level panel gets the region's width less the
    margins, a sub-panel a little less"""
    ui = importlib.import_module("scripts.hairmesh.blender.ui")
    fit = importlib.import_module("scripts.hairmesh.blender.fit")
    ops_outliner = importlib.import_module("scripts.hairmesh.blender.ops_outliner")
    ctx = type("C", (), {"region": type("R", (), {"width": 420})()})()
    units = 420 / (fit.UNIT_PX * fit.scale()) - ops_outliner.SIDEBAR_PAD
    assert abs(ui.room(ctx, sub=False) - units) < 1e-6 and abs(ui.room(ctx) - (units - .6)) < 1e-6
    for name in ("HAIRMESH_PT_project", "HAIRMESH_PT_selection", "HAIRMESH_PT_conversion", "HAIRMESH_PT_options"):
        assert not getattr(getattr(bpy.types, name), "bl_parent_id", ""), name   # drawn with sub=False: top level


def test_no_drag_on_head():
    """1.2.156: Drag on Head is gone from the Viewport tab and from the pie with nothing selected; its property stays
    registered (older files and scripts set it)"""
    tool = importlib.import_module("scripts.hairmesh.blender.tool")
    found = set()
    me = type("Me", (), {})()
    me.layout = PropRec(found)
    bpy.types.HAIRMESH_PT_options.draw(me, bpy.context)
    assert "prop:live_preview" in found and "prop:drag_on_head" not in found, sorted(found)
    pie = repr(tool.pie_items(bpy.context))
    assert "hairmesh.add_group" in pie and "drag_on_head" not in pie, pie
    hm = bpy.context.scene.hairmesh
    hm.drag_on_head = True
    assert hm.drag_on_head
    hm.drag_on_head = False


def main():
    test_order()
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    test_stages_wait()
    build()
    test_offered()
    test_notice()
    test_preference()
    test_room()
    test_no_drag_on_head()
    print("panels: all passed")


def record():
    build()
    found = offered({"Hair", "Hair Shapes"})
    print("OFFERED = [")
    for name in sorted(found):
        print(f"    {name!r},")
    print("]")


if __name__ == "__main__":
    try:
        if "--record" in sys.argv:
            record()
        else:
            main()
    finally:
        addon.unregister()
