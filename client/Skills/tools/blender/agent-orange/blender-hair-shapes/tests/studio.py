# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/studio.py.

Hair Studio (studio.py): Open Hair Studio appends the shipped workspace once, with its editors, its tag, the Hair
Shapes tool and Solid shading, and no objects; a second click adds no copy; the file keeps it."""
import importlib
import os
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


try:
    main()
finally:
    addon.unregister()
