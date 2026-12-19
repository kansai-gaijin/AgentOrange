# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/banner.py.

The line the Hair Shapes tool draws at the top of the viewport about the converted meshes (meshes.banner, drawn by
draw._draw_banner), 1.2.167:
- a confirmed Baked or Live view counts what is on screen: a mesh whose group's eye is closed (or whose collection
  Blender hides) is not "shown", and with every converted group hidden there is no banner at all;
- a pending conversion preview always says so, hidden groups or not;
- Hair Studio's reference (photo) view draws no banner; its main view, and the 3D views of other workspaces, still do;
- the banner moves right of Blender's text at the top left of the view, or under it when there is no room.
Small and deterministic: a project made in memory (two groups, a wall and a mesh each), the Hair Studio template's
screen for the reference view, no drawing."""
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
shapes = importlib.import_module("scripts.shape_tools")
studio = importlib.import_module("scripts.studio")
_pkg = shapes.tools()


def mod(name):
    return importlib.import_module(f"{_pkg.__name__}.{name}")


M, meshes, draw, prefs = mod("core.model"), mod("blender.meshes"), mod("blender.draw"), mod("blender.prefs")


def project():
    """two groups, each with a wall and its converted mesh, in the Baked view (meshes shown, walls hidden)"""
    P = M.Project(name="banner")
    for gid in (1, 4):
        P.items[gid] = M.Group(id=gid, type="group", name=f"Group {gid}", children=[gid + 1, gid + 2])
        P.items[gid + 1] = M.Surface(id=gid + 1, type="surface", name=f"Wall {gid}", parent=gid, visible=False)
        P.items[gid + 2] = M.MeshItem(id=gid + 2, type="mesh", name=f"Group {gid} mesh", parent=gid)
        P.roots.append(gid)
    return P


def text(P):
    b = meshes.banner(P)
    return None if b is None else b[0]


def live(P):
    for i in (2, 5):
        P.items[i].visible = True
    for i in (3, 6):
        P.items[i].visible = False


def test_baked():
    P = project()
    assert text(P) == "BAKED · 2 converted meshes shown, walls and curves hidden · Live: D > Build Meshes", text(P)
    P.items[4].visible = False                                      # one group's eye closed
    assert text(P) == "BAKED · 1 of 2 converted meshes shown, walls and curves hidden · Live: D > Build Meshes", text(P)
    P.items[1].visible = False                                      # every group hidden: nothing to say
    assert text(P) is None, text(P)
    P.items[1].visible = P.items[4].visible = True
    P.colHidden = frozenset({1, 4})                                 # Blender hides both groups' collections
    assert text(P) is None, text(P)


def test_live():
    P = project()
    live(P)
    assert text(P) == "LIVE · 2 converted meshes hidden · Baked: D > Build Meshes", text(P)
    P.items[1].visible = False
    assert text(P) == "LIVE · 2 converted meshes hidden · Baked: D > Build Meshes", text(P)   # Group 4's wall still shows
    P.items[4].visible = False
    assert text(P) is None, text(P)


def test_mixed():
    P = project()
    P.items[5].visible = True; P.items[6].visible = False           # Group 4 live, Group 1 baked
    assert text(P) == "2 converted meshes, 1 shown · Live / Baked: D > Build Meshes", text(P)
    P.items[1].visible = False
    assert text(P) == "2 converted meshes, none shown · Live / Baked: D > Build Meshes", text(P)
    P.items[4].visible = False
    assert text(P) is None, text(P)


def test_preview():
    P = project()
    P.items[1].visible = P.items[4].visible = False
    P.conv = {"entries": [3, 6], "hidden": [], "replaced": [], "shown": []}
    b = meshes.banner(P)
    assert b == ("CONVERSION PREVIEW · 2 meshes (orange) · Confirm or Cancel: D > Build Meshes", "preview"), b
    assert meshes.banner(None) is None and meshes.banner(M.Project()) is None


def test_reference_pane():
    a, b, c = object(), object(), object()
    assert draw.reference_pane([]) is None
    assert draw.reference_pane([(a, False, 100)]) is None           # one plain view: no reference view
    assert draw.reference_pane([(a, False, 100), (b, True, 900)]) is b   # the one through its own camera
    assert draw.reference_pane([(a, False, 100), (b, False, 900), (c, False, 50)]) is c   # else the smallest
    assert prefs.STUDIO_TAG == studio.TAG
    assert bpy.ops.hair_shapes.open_studio() == {"FINISHED"}
    ws = studio.find()
    screen = studio.studio_screen(ws)
    main, ref = studio.split_views(screen)
    assert main is not None and ref is not None
    assert draw.in_reference_pane(SimpleNamespace(workspace=ws, screen=screen, area=ref))
    assert not draw.in_reference_pane(SimpleNamespace(workspace=ws, screen=screen, area=main))
    # another workspace keeps its banner, even in a 3D view through a camera of its own
    other = next(w for w in bpy.data.workspaces if not w.get(studio.TAG) and w.screens and
                 any(x.type == "VIEW_3D" for x in w.screens[0].areas))
    view = next(x for x in other.screens[0].areas if x.type == "VIEW_3D")
    was = view.spaces.active.use_local_camera
    view.spaces.active.use_local_camera = True
    try:
        assert not draw.in_reference_pane(SimpleNamespace(workspace=other, screen=other.screens[0], area=view))
    finally:
        view.spaces.active.use_local_camera = was
    assert not draw.in_reference_pane(SimpleNamespace(workspace=None, screen=screen, area=ref))


def test_place():
    # room in the middle: centred
    assert draw.banner_place(1000, 400, 8, 150, 96) == (300, False)
    # centred would cover the text at the top left: moved right of it, before the gizmo
    assert draw.banner_place(800, 500, 8, 170, 96) == (178, False)
    # no room beside it: centred again, under the text
    assert draw.banner_place(800, 560, 8, 170, 96) == (120, True)
    # no text (overlays off): centred, or at the pad in a narrow view
    assert draw.banner_place(300, 400, 8, 0, 0) == (8, False)


if __name__ == "__main__":
    test_baked()
    test_live()
    test_mixed()
    test_preview()
    test_place()
    test_reference_pane()
    print("banner: all passed")
