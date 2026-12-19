# SPDX-License-Identifier: GPL-3.0-or-later
"""Hair Studio in a real window (1.2.165): what background Blender can't show. Run it in a windowed Blender on the
factory scene, from the skill folder (it opens its own window, takes no input, and quits; exit code 1 on a failure):

    blender --factory-startup --no-window-focus -p 40 40 1360 760 -P tests/studio_window.py

A test head and a plain red picture loaded as the Front reference view, then Open Hair Studio from Layout:
  - the main view's sidebar comes to the Hair tab once Blender has drawn it, and the Hair Shapes tool is on;
  - the reference view looks through Ref Front with the tidy overlays (studio.REFERENCE_OVERLAY), and its picture
    still shows: red covers part of a screenshot of that view, as it does with the overlays as they were;
  - Layout's 3D view is as it was, and so are the selection and the scene's camera;
  - Open Hair Studio again from Layout switches back with no copy and no change to the studio's views.
The screenshots go to a temporary folder that is removed afterwards."""
import importlib
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
studio = importlib.import_module("scripts.studio")
TMP = tempfile.mkdtemp()
S = {}


def views(screen):
    out = []
    for a in (a for a in screen.areas if a.type == "VIEW_3D"):
        sp = a.spaces.active
        out.append(({p.identifier: getattr(sp.overlay, p.identifier) for p in sp.overlay.bl_rna.properties
                     if p.identifier.startswith("show_")},
                    sp.show_region_ui, sp.camera, sp.use_local_camera, sp.region_3d.view_perspective,
                    [tuple(c) for c in sp.region_3d.view_matrix]))
    return out


def red_share(path):
    im = bpy.data.images.load(path)
    px = im.pixels[:]
    bpy.data.images.remove(im)
    n = len(px) // 4
    return sum(1 for i in range(n) if px[4 * i] > 0.6 and px[4 * i + 1] < 0.35 and px[4 * i + 2] < 0.35) / n


def shot(win, area, name):
    path = os.path.join(TMP, name + ".png")
    region = next(r for r in area.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=win, screen=win.screen, area=area, region=region):
        bpy.ops.screen.screenshot_area(filepath=path)
    return red_share(path)


def setup(win):
    bpy.data.objects.remove(bpy.data.objects["Cube"])
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.1)
    bpy.context.scene.hs_surface = bpy.context.active_object
    im = bpy.data.images.new("front.png", 64, 64)
    im.pixels = [1.0, 0.0, 0.0, 1.0] * (64 * 64)
    im.filepath_raw, im.file_format = os.path.join(TMP, "front.png"), "PNG"
    im.save()
    bpy.data.images.remove(im)
    assert bpy.ops.hair_shapes.reference_views(directory=TMP, files=[{"name": "front.png"}]) == {"FINISHED"}
    S["layout"] = win.screen
    S["layout_views"] = views(win.screen)
    S["selected"] = {o.name for o in bpy.context.scene.objects if o.select_get()}
    S["camera"] = bpy.context.scene.camera
    with bpy.context.temp_override(window=win, screen=win.screen):
        assert bpy.ops.hair_shapes.open_studio() == {"FINISHED"}


def steps():
    win = bpy.context.window_manager.windows[0]
    yield setup(win)
    for _ in range(40):                                         # the studio's timer: the tool and the Hair tab
        if not studio._pending and win.workspace.get(studio.TAG):
            break
        yield
    ws = win.workspace
    assert ws.get(studio.TAG), ws.name
    main, ref = studio.split_views(win.screen)
    ui = next(r for r in main.regions if r.type == "UI")
    assert ui.active_panel_category == studio.HAIR_TAB, ui.active_panel_category
    assert studio.active_tool(ws) == studio.TOOL_ID, studio.active_tool(ws)
    rsp = ref.spaces.active
    assert rsp.camera == bpy.data.objects["Ref Front"] and rsp.region_3d.view_perspective == "CAMERA"
    for name, value in studio.REFERENCE_OVERLAY.items():
        assert getattr(rsp.overlay, name) == value, name
    tidy = shot(win, ref, "tidy")
    for name in studio.REFERENCE_OVERLAY:                       # the overlays as they were, for the same picture
        setattr(rsp.overlay, name, True)
    yield
    plain = shot(win, ref, "plain")
    for name, value in studio.REFERENCE_OVERLAY.items():
        setattr(rsp.overlay, name, value)
    assert tidy > 0.05 and tidy > 0.8 * plain, (tidy, plain)    # the picture shows as much as with them on
    print(f"studio_window: picture {tidy:.3f} of the reference view tidy, {plain:.3f} with every overlay on")
    assert views(S["layout"]) == S["layout_views"], "Layout's view changed"
    assert {o.name for o in bpy.context.scene.objects if o.select_get()} == S["selected"]
    assert bpy.context.scene.camera == S["camera"]
    studio_views = views(win.screen)
    win.workspace = bpy.data.workspaces["Layout"]
    yield
    with bpy.context.temp_override(window=win, screen=win.screen):
        assert bpy.ops.hair_shapes.open_studio() == {"FINISHED"}
    yield
    assert win.workspace == ws and len([w for w in bpy.data.workspaces if w.get(studio.TAG)]) == 1
    assert views(win.screen) == studio_views, "a second Open Hair Studio changed the studio's views"
    assert not studio._pending
    print("studio_window: all passed")


RUN = steps()


def tick():
    try:
        next(RUN)
        return 0.25
    except StopIteration:
        code = 0
    except Exception:
        traceback.print_exc()
        code = 1
    shutil.rmtree(TMP, ignore_errors=True)
    addon.unregister()
    if code:
        os._exit(1)                                             # (quit_blender has no exit code)
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(tick, first_interval=1.5)
