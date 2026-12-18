# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuilds hair_studio.blend, the Hair Studio workspace that Open Hair Studio appends (studio.py).

Splitting an editor needs a real window, so this runs in a windowed Blender, never with -b. From the add-on folder:

    blender --factory-startup --enable-event-simulate --python scripts/hair_studio_build.py

It registers the add-on from this folder, turns the factory Layout workspace into Hair Studio, writes the workspace
alone (no objects) next to this script and quits. --enable-event-simulate lets it click the sidebar over to the Hair
tab (Blender has no Python setting for a sidebar's tab); Blender takes no input from the mouse or keyboard meanwhile.
Save it with the oldest Blender the add-on supports (blender_manifest.toml), so every supported Blender opens it.

The screen (the design's section 3):
  - the main 3D view, the largest: the Hair Shapes tool active, Solid shading, the sidebar open on the Hair tab;
  - the reference view, a narrow 3D view right of it: its own (local) camera, which the buttons in its header aim at
    the reference cameras, no toolbar and no sidebar, its menus folded into one;
  - Blender's Outliner and Properties on the right, as in Layout.
The timeline of Layout is closed. The workspace carries the tag studio.TAG, by which the add-on knows it."""
import importlib
import os
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
addon = importlib.import_module(HERE.name)
studio = importlib.import_module(HERE.name + ".studio")
OUT = HERE / studio.FILE
REF_SHARE = 0.28            # the reference view's share of the width the two 3D views have together
_steps = []


def _win():
    return bpy.context.window_manager.windows[0]


def _areas(kind):
    return [a for a in _win().screen.areas if a.type == kind]


def _region(area, kind="WINDOW"):
    return next(r for r in area.regions if r.type == kind)


def step_layout():
    win = _win()
    ws = win.workspace
    ws.name = studio.NAME
    timeline = next(a for a in win.screen.areas if a.type in ("DOPESHEET_EDITOR", "TIMELINE"))
    with bpy.context.temp_override(window=win, screen=win.screen, area=timeline, region=_region(timeline)):
        bpy.ops.screen.area_close()
    view = _areas("VIEW_3D")[0]
    with bpy.context.temp_override(window=win, screen=win.screen, area=view, region=_region(view)):
        bpy.ops.screen.area_split(direction="VERTICAL", factor=1.0 - REF_SHARE)


def step_setup():
    win = _win()
    ws = win.workspace
    main, ref = studio.split_views(win.screen, by_size_only=True)
    assert main is not None and ref is not None, [a.type for a in win.screen.areas]
    for area in (main, ref):
        sp = area.spaces.active
        sp.shading.type = "SOLID"
        sp.overlay.show_overlays = True
    sp = main.spaces.active
    sp.show_region_ui = True
    sp.show_region_toolbar = True
    sp = ref.spaces.active
    sp.show_region_toolbar = False
    sp.show_region_ui = False
    sp.show_region_tool_header = False
    sp.use_local_camera = True                          # the mark of the reference view (studio.split_views)
    sp.lens = 85.0
    ref.show_menus = False
    with bpy.context.temp_override(window=win, screen=win.screen, area=main, region=_region(main)):
        bpy.ops.wm.tool_set_by_id(name=studio.TOOL_ID)
    ws[studio.TAG] = studio.VERSION
    ws.use_filter_by_owner = False                      # the person's other add-ons stay in this workspace too


_tries = [0]
TAB_STEP = 8                # px between clicks down the strip of tabs


def step_hair_tab():
    """Clicks down the strip of tabs at the main view's sidebar's edge (each edge in turn) until the Hair tab is the
    open one. Only tabs are clicked: the strip holds nothing else."""
    main, _ref = studio.split_views(_win().screen, by_size_only=True)
    ui = _region(main, "UI")
    if ui.active_panel_category == "Hair":
        return True
    n = _tries[0]
    _tries[0] += 1
    per_edge = ui.height // TAB_STEP
    if n >= 2 * per_edge:
        raise RuntimeError(f"The sidebar did not come to the Hair tab (it is on {ui.active_panel_category!r})")
    edge, k = divmod(n, per_edge)
    x = ui.x + ui.width - 6 if edge == 0 else ui.x + 6
    y = ui.y + ui.height - 4 - k * TAB_STEP
    win = _win()
    win.event_simulate(type="MOUSEMOVE", value="NOTHING", x=x, y=y)
    win.event_simulate(type="LEFTMOUSE", value="PRESS", x=x, y=y)
    win.event_simulate(type="LEFTMOUSE", value="RELEASE", x=x, y=y)
    return False


def step_save():
    win = _win()
    ws = win.workspace
    main, ref = studio.split_views(win.screen, by_size_only=True)
    print(f"Hair Studio: {[a.type for a in win.screen.areas]}; main view {main.width} px, reference view {ref.width} px;"
          f" tool {studio.active_tool(ws)}; sidebar on {_region(main, 'UI').active_panel_category}")
    if OUT.exists():
        os.remove(OUT)
    bpy.data.libraries.write(str(OUT), {ws}, path_remap="NONE", fake_user=True, compress=False)
    print(f"Hair Studio: wrote {OUT.name}, {OUT.stat().st_size // 1024} KB")


STEPS = [step_layout, step_setup, step_hair_tab, step_save]


def tick():
    try:
        while STEPS:
            done = STEPS[0]()
            if done is False:                           # (asks to be run again after the window has drawn)
                return 0.05
            STEPS.pop(0)
            return 0.5                                  # (each step after the window has drawn the last one's edits)
    except Exception:
        import traceback
        traceback.print_exc()
        _steps.append("failed")
    if "--keep-open" not in sys.argv:
        bpy.ops.wm.quit_blender()
    return None


addon.register()
bpy.app.timers.register(tick, first_interval=1.5)
