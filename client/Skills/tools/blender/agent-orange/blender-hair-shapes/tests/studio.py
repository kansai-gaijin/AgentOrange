# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/studio.py.

Hair Studio (studio.py): Open Hair Studio appends the shipped workspace once, with its editors, its tag, the Hair
Shapes tool and Solid shading, and no objects; a second click adds no copy; the file keeps it. Reference views loaded
before it: its reference view starts on Front, nothing else moves, new pictures' paths are relative (1.2.162). A new
studio's views are tidy, the person's later settings stay, the sidebar's tab is put on Hair once drawn (1.2.165;
tests/studio_window.py checks it in a window)."""
import importlib
import os
import shutil
import sys
import tempfile
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
studio = importlib.import_module("scripts.studio")

EDITORS = ["OUTLINER", "PROPERTIES", "VIEW_3D", "VIEW_3D"]     # the design's screen; the status bar is the window's


def check_layout(ws):
    screen = studio.studio_screen(ws)
    assert sorted(a.type for a in screen.areas) == sorted(EDITORS), [a.type for a in screen.areas]
    main, ref = studio.split_views(screen)
    assert main is not None and ref is not None and main != ref
    assert ref.spaces.active.use_local_camera and not main.spaces.active.use_local_camera
    assert main.spaces.active.shading.type == "SOLID" and main.spaces.active.show_region_ui
    assert not ref.spaces.active.show_region_ui and not ref.spaces.active.show_region_toolbar
    assert ws.get(studio.TAG) == studio.VERSION
    assert not ws.use_filter_by_owner                  # the person's other add-ons stay


def main():
    assert os.path.exists(studio.template())
    assert studio.find() is None
    objects, workspaces = len(bpy.data.objects), len(bpy.data.workspaces)
    assert bpy.ops.hair_shapes.open_studio() == {"FINISHED"}
    ws = studio.find()
    assert ws is not None and ws.name == studio.NAME, [w.name for w in bpy.data.workspaces]
    assert len(bpy.data.workspaces) == workspaces + 1
    assert len(bpy.data.objects) == objects, "the template brought objects"
    check_layout(ws)
    assert bpy.ops.hair_shapes.open_studio() == {"FINISHED"}
    assert len(bpy.data.workspaces) == workspaces + 1, "a second click added a copy"
    assert [w for w in bpy.data.workspaces if w.get(studio.TAG)] == [ws]
    # the workspace tab's right-click menu offers it
    assert studio.workspace_menu in bpy.types.TOPBAR_MT_workspace_menu._dyn_ui_initialize()
    path = os.path.join(tempfile.mkdtemp(), "studio.blend")
    bpy.ops.wm.save_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    ws = studio.find()
    assert ws is not None, "the file lost the studio"
    check_layout(ws)
    assert bpy.ops.hair_shapes.open_studio() == {"FINISHED"}
    assert len([w for w in bpy.data.workspaces if w.get(studio.TAG)]) == 1
    print("studio: all passed")


def pictures(folder, names):
    """Small PNGs, made for the test in its own temporary folder."""
    for n in names:
        im = bpy.data.images.new(n, 8, 8)
        im.filepath_raw, im.file_format = os.path.join(folder, n), "PNG"
        im.save()
        bpy.data.images.remove(im)


def fresh_file(folder=None):
    """An empty file with a head (the Head field set), saved in `folder` when one is given."""
    bpy.ops.wm.read_homefile(use_factory_startup=True)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.1)
    bpy.context.scene.hs_surface = bpy.context.active_object
    if folder is not None:
        bpy.ops.wm.save_mainfile(filepath=os.path.join(folder, "scene.blend"))


def load_views(folder, names):
    return bpy.ops.hair_shapes.reference_views(directory=folder, files=[{"name": n} for n in names])


def views_3d():
    """Every 3D view's look in every screen: (screen, local camera, camera, perspective, view matrix)."""
    out = {}
    for screen in bpy.data.screens:
        for i, a in enumerate(a for a in screen.areas if a.type == "VIEW_3D"):
            sp = a.spaces.active
            out[screen.name, i] = (sp.use_local_camera, sp.camera, sp.region_3d.view_perspective,
                                   [tuple(c) for c in sp.region_3d.view_matrix])
    return out


def test_reference_loaded_before():
    """1.2.162: reference views loaded in Layout, then Hair Studio opened for the first time: its reference view starts
    on Front, and nothing else moves. Newly loaded pictures get a path relative to the saved file."""
    rv = importlib.import_module("scripts.ref_views")
    tmp = tempfile.mkdtemp()
    try:
        saved, unsaved = os.path.join(tmp, "saved"), os.path.join(tmp, "unsaved")
        os.makedirs(saved), os.makedirs(unsaved)
        pictures(saved, ("front.png", "left.png", "back.png"))
        pictures(unsaved, ("front.png",))

        fresh_file(saved)
        mine = bpy.data.images.load(os.path.join(saved, "back.png"))       # the person's own image of that file
        mine_path = mine.filepath
        scene_cam = bpy.data.objects.new("Scene Camera", bpy.data.cameras.new("Scene Camera"))
        bpy.context.scene.collection.objects.link(scene_cam)
        bpy.context.scene.camera = scene_cam
        assert load_views(saved, ("left.png", "front.png", "back.png")) == {"FINISHED"}
        by_angle = {o[rv.ANGLE_KEY]: o for o in rv.views(bpy.context.scene)}
        img = {a: o.data.background_images[0].image for a, o in by_angle.items()}
        assert img[0].filepath == "//front.png" and img[90].filepath == "//left.png", [i.filepath for i in img.values()]
        assert img[180] == mine and mine.filepath == mine_path, "a reused image's path changed"
        assert img[0].size[0] == 8, "the relative path does not reach the picture"
        active = bpy.context.view_layer.objects.active
        selected = {o.name for o in bpy.context.scene.objects if o.select_get()}
        before = views_3d()
        ws, appended = studio.open_studio(bpy.context)
        assert appended
        main, ref = studio.split_views(studio.studio_screen(ws))
        sp = ref.spaces.active
        assert sp.use_local_camera and sp.camera == by_angle[0] and sp.region_3d.view_perspective == "CAMERA"
        assert not main.spaces.active.use_local_camera and main.spaces.active.camera in (None, scene_cam)
        after = views_3d()
        assert {k: v for k, v in after.items() if k in before} == before, "another view moved"
        assert bpy.context.scene.camera == scene_cam and bpy.context.view_layer.objects.active == active
        assert {o.name for o in bpy.context.scene.objects if o.select_get()} == selected

        rv.look_through(ref, by_angle[90])                                  # the person's choice stays
        bpy.ops.wm.save_mainfile()
        bpy.ops.wm.open_mainfile(filepath=bpy.data.filepath)
        ws, appended = studio.open_studio(bpy.context)
        assert not appended and studio.split_views(studio.studio_screen(ws))[1].spaces.active.camera.name == "Ref Left"
        assert bpy.data.objects["Ref Front"].data.background_images[0].image.filepath == "//front.png"

        known = set(bpy.data.images)                                        # another drive, or the preference off
        fresh = bpy.data.images.load(os.path.join(unsaved, "front.png"), check_existing=True)
        assert fresh not in known
        relpath, bpy.path.relpath = bpy.path.relpath, lambda *_a, **_k: (_ for _ in ()).throw(ValueError("drive"))
        try:
            rv.portable(fresh)
        finally:
            bpy.path.relpath = relpath
        assert fresh.filepath == os.path.join(unsaved, "front.png")
        prefs = bpy.context.preferences.filepaths
        prefs.use_relative_paths = False
        try:
            rv.portable(fresh)
        finally:
            prefs.use_relative_paths = True
        assert fresh.filepath == os.path.join(unsaved, "front.png")

        fresh_file()                                                        # no cameras: the view stays empty
        ws, appended = studio.open_studio(bpy.context)
        assert appended and studio.split_views(studio.studio_screen(ws))[1].spaces.active.camera is None

        fresh_file()                                                        # unsaved: the path stays absolute
        assert load_views(unsaved, ("front.png",)) == {"FINISHED"}
        assert bpy.data.objects["Ref Front"].data.background_images[0].image.filepath == os.path.join(unsaved, "front.png")
        other = bpy.data.scenes.new("Other")                                # another scene's cameras are not used
        with bpy.context.temp_override(scene=other):
            ws, appended = studio.open_studio(bpy.context)
        assert appended and studio.split_views(studio.studio_screen(ws))[1].spaces.active.camera is None
        print("studio: reference views loaded before passed")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def overlays():
    """Every 3D view's overlay and space switches in every screen: {(screen, i): {name: value}}."""
    out = {}
    for screen in bpy.data.screens:
        for i, a in enumerate(a for a in screen.areas if a.type == "VIEW_3D"):
            sp = a.spaces.active
            d = {"overlay." + p.identifier: getattr(sp.overlay, p.identifier)
                 for p in sp.overlay.bl_rna.properties if p.identifier.startswith("show_")}
            d.update({p.identifier: getattr(sp, p.identifier) for p in sp.bl_rna.properties
                      if p.identifier.startswith("show_")})
            d["color_type"], d["shading"] = sp.shading.color_type, sp.shading.type
            out[screen.name, i] = d
    return out


def check_tidy(main, ref):
    """A new studio's views as tidy_views leaves them."""
    rsp, msp = ref.spaces.active, main.spaces.active
    for name, value in studio.REFERENCE_OVERLAY.items():
        assert getattr(rsp.overlay, name) == value, name
    for name, value in studio.REFERENCE_SPACE.items():
        assert getattr(rsp, name) == value, name
    assert rsp.overlay.show_overlays, "the picture is an overlay: overlays stay on"
    assert rsp.show_object_viewport_camera, "hiding cameras hides the picture too"
    assert rsp.overlay.show_outline_selected and rsp.overlay.show_wireframes is not None
    for name, value in studio.MAIN_OVERLAY.items():
        assert getattr(msp.overlay, name) == value, name
    assert msp.overlay.show_floor and msp.overlay.show_cursor, "the main view keeps its grid and 3D cursor"
    assert msp.show_gizmo_navigate and msp.show_region_ui and msp.overlay.show_overlays


class StandInRegion:
    """A sidebar as Blender has it before (drawn False) and after it has drawn its tabs."""
    type = "UI"

    def __init__(self, tab="Item", drawn=False, tabs=("Item", "Tool", "View", "Hair")):
        self._tab, self.drawn, self.tabs = tab, drawn, tabs

    @property
    def active_panel_category(self):
        return self._tab if self.drawn else "UNSUPPORTED"

    @active_panel_category.setter
    def active_panel_category(self, value):
        if not self.drawn:
            raise AttributeError('bpy_struct: attribute "active_panel_category" from "Region" is read-only')
        if value not in self.tabs:
            raise TypeError(f"enum {value!r} not found")
        self._tab = value


class StandInArea:
    def __init__(self, region, open_=True):
        self.regions = [region]
        self.spaces = type("Spaces", (), {"active": type("Space", (), {"show_region_ui": open_})()})()


def test_tidy_views():
    """1.2.165: a new studio's reference view leaves out what Blender draws over the picture, its main view the
    relationship lines; no other view changes; a studio already in the file keeps what the person made of it."""
    fresh_file()
    before = overlays()
    selected = {o.name for o in bpy.context.scene.objects if o.select_get()}
    ws, appended = studio.open_studio(bpy.context)
    assert appended
    main, ref = studio.split_views(studio.studio_screen(ws))
    check_tidy(main, ref)
    after = overlays()
    assert {k: v for k, v in after.items() if k in before} == before, "another workspace's view changed"
    assert {o.name for o in bpy.context.scene.objects if o.select_get()} == selected
    again = studio.tidy_views(main, ref)
    assert again == {"main": [], "reference": []}, again                  # nothing left to turn off
    assert studio.tidy_views(None, None) == {"main": [], "reference": []}

    # the person's own settings in the studio stay, on a reopen and after a save and reload
    rsp, msp = ref.spaces.active, main.spaces.active
    rsp.overlay.show_floor, rsp.show_gizmo_navigate, rsp.overlay.show_text = True, True, True
    msp.overlay.show_relationship_lines, msp.overlay.show_cursor, msp.show_region_ui = True, False, False
    msp.shading.color_type = "TEXTURE"
    mine = overlays()
    ws2, appended = studio.open_studio(bpy.context)
    assert ws2 == ws and not appended
    assert overlays() == mine, "a second Open Hair Studio changed the person's settings"
    tmp = tempfile.mkdtemp()
    try:
        bpy.ops.wm.save_mainfile(filepath=os.path.join(tmp, "tidy.blend"))
        bpy.ops.wm.open_mainfile(filepath=os.path.join(tmp, "tidy.blend"))
        mine = overlays()
        ws, appended = studio.open_studio(bpy.context)
        assert not appended and overlays() == mine
        main, ref = studio.split_views(studio.studio_screen(ws))
        assert ref.spaces.active.overlay.show_floor and not main.spaces.active.show_region_ui
        assert main.spaces.active.shading.color_type == "TEXTURE"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # with reference views loaded before it: the picture and its camera are as loaded, the view tidy
    tmp = tempfile.mkdtemp()
    try:
        pictures(tmp, ("front.png",))
        fresh_file(tmp)
        assert load_views(tmp, ("front.png",)) == {"FINISHED"}
        cam = bpy.data.objects["Ref Front"]
        bg = cam.data.background_images[0]
        picture = (bg.image, bg.alpha, bg.display_depth, bg.show_background_image, tuple(cam.matrix_world.col[3]),
                   cam.data.lens)
        ws, appended = studio.open_studio(bpy.context)
        main, ref = studio.split_views(studio.studio_screen(ws))
        assert appended and ref.spaces.active.camera == cam
        check_tidy(main, ref)
        bg = cam.data.background_images[0]
        assert (bg.image, bg.alpha, bg.display_depth, bg.show_background_image, tuple(cam.matrix_world.col[3]),
                cam.data.lens) == picture
        assert bpy.context.scene.camera is None or bpy.context.scene.camera.name != "Ref Front"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # the sidebar's tab: refused until Blender has drawn the sidebar, then Hair; a closed sidebar is left alone
    assert studio.sidebar_tab(main) in (True, False)                      # (background: no tabs listed, no error)
    region = StandInRegion()
    area = StandInArea(region)
    assert studio.sidebar_tab(area) is False and region._tab == "Item"
    region.drawn = True
    assert studio.sidebar_tab(area) is True and region.active_panel_category == "Hair"
    assert studio.sidebar_tab(area) is True
    region = StandInRegion(drawn=True, tabs=("Item", "Tool"))             # (the Hair panels not there yet)
    assert studio.sidebar_tab(StandInArea(region)) is False and region._tab == "Item"
    region = StandInRegion(drawn=True)
    assert studio.sidebar_tab(StandInArea(region, open_=False)) is True and region._tab == "Item"
    assert studio.sidebar_tab(None) is True
    print("studio: tidy views passed")


try:
    main()
    test_reference_loaded_before()
    test_tidy_views()
finally:
    addon.unregister()
