# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/studio.py.

Hair Studio (studio.py): Open Hair Studio appends the shipped workspace once, with its editors, its tag, the Hair
Shapes tool and Solid shading, and no objects; a second click adds no copy; the file keeps it. Reference views loaded
before it: its reference view starts on Front, nothing else moves, new pictures' paths are relative (1.2.162)."""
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


try:
    main()
    test_reference_loaded_before()
finally:
    addon.unregister()
