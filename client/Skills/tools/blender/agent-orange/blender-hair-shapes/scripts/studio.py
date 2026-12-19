# SPDX-License-Identifier: GPL-3.0-or-later
"""Hair Studio: a workspace (a tab along the top of Blender's window, like Layout or UV Editing) laid out for hair.

An extension can't add a workspace from nothing: Python has no bpy.data.workspaces.new(), and splitting an editor in
two needs a window. So the workspace ships ready made in hair_studio.blend, next to this file (rebuilt with
hair_studio_build.py), and Open Hair Studio appends it into the open file with workspace.append_activate. It brings
no objects. Once added it is saved with the .blend like any other workspace, and the button then switches to it.

The screen: the main 3D view (the Hair Shapes tool, Solid shading, the sidebar on the Hair tab), the reference view
(a narrow 3D view through a reference camera of its own: a local camera), Blender's Outliner and Properties. The
workspace carries the custom property TAG, by which the panels know they are in the studio."""
import os

import bpy

NAME = "Hair Studio"
FILE = "hair_studio.blend"
TAG = "hs_studio"
VERSION = 1                 # the template's layout, stored in TAG
TOOL_ID = "hairmesh.tool"   # the Hair Shapes tool (hairmesh/blender/keymaps.TOOL_ID)
HAIR_TAB = "Hair"           # the sidebar tab of the add-on's panels

# What a new studio leaves out of its views (1.2.165), set once when it is added to the file and never again: a studio
# already in the file keeps what the person made of it. The reference view keeps its overlays on (the camera's picture
# is one), its shading and its picture; it loses what Blender draws over the picture: the floor grid and its axes,
# the 3D cursor, relationship lines, object origins, lights, cameras and empties (Extras: the camera looked through
# still shows its picture), the view's name and the navigation buttons (their camera button would leave the picture).
# The main view loses only relationship lines; its grid and 3D cursor stay (Scalp Braid around a Point and the bun
# buttons place things at the cursor). Never hidden: the camera object type (that hides the picture too).
REFERENCE_OVERLAY = {"show_floor": False, "show_axis_x": False, "show_axis_y": False, "show_axis_z": False,
                     "show_cursor": False, "show_relationship_lines": False, "show_object_origins": False,
                     "show_extras": False, "show_text": False}
REFERENCE_SPACE = {"show_gizmo_navigate": False}
MAIN_OVERLAY = {"show_relationship_lines": False}


def template():
    """The shipped template's path (read only: the add-on never writes into its own folder)."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), FILE)


def find():
    """The Hair Studio workspace already in this file, or None."""
    return next((ws for ws in bpy.data.workspaces if ws.get(TAG)), None)


def is_studio(context):
    ws = getattr(context, "workspace", None)
    return ws is not None and bool(ws.get(TAG))


def active_tool(ws, mode="OBJECT"):
    """The id of the tool active in the 3D views of this workspace in that mode, or None."""
    t = ws.tools.from_space_view3d_mode(mode, create=False)
    return t.idname if t is not None else None


def split_views(screen, by_size_only=False):
    """(main view, reference view) of a Hair Studio screen: the reference view is the 3D view that looks through a
    camera of its own (use_local_camera, set in the template), else the narrower of two; the main view the widest
    other 3D view. None for either that is missing."""
    views = [a for a in screen.areas if a.type == "VIEW_3D"]
    if not views:
        return None, None
    ref = None if by_size_only else next((a for a in views if a.spaces.active.use_local_camera), None)
    if ref is None and len(views) > 1:
        ref = min(views, key=lambda a: a.width * a.height)
    rest = [a for a in views if a != ref]
    main = max(rest, key=lambda a: a.width * a.height) if rest else None
    return main, ref


def panels_here(context):
    """Whether the Hair tab's panels show here: always, unless the add-on preference "Hair panels outside Hair Studio"
    is off, and then only in Hair Studio."""
    from .hairmesh.blender import prefs
    return prefs.panels_here(context)


def studio_screen(ws):
    return ws.screens[0] if ws is not None and len(ws.screens) else None


def reference_view(context):
    """The reference view of the studio the context is in (an area), or None outside the studio."""
    if not is_studio(context) or context.screen is None:
        return None
    return split_views(context.screen)[1]


def open_studio(context):
    """Switches the window to Hair Studio, appending it from the template the first time. Returns (workspace,
    appended). Without a window (background mode) the workspace is appended but no window shows it."""
    ws = find()
    if ws is not None:
        if context.window is not None and context.window.workspace != ws:
            context.window.workspace = ws
        return ws, False
    path = template()
    if not os.path.exists(path):
        raise RuntimeError(f"The Hair Studio template is missing from the add-on ({FILE}): reinstall the add-on")
    before = set(bpy.data.workspaces)
    objects = len(bpy.data.objects)
    bpy.ops.workspace.append_activate(idname=NAME, filepath=path)
    new = [w for w in bpy.data.workspaces if w not in before]
    ws = next((w for w in new if w.get(TAG)), new[0] if new else None)
    if ws is None:
        raise RuntimeError(f"Could not add the Hair Studio workspace from {FILE}")
    ws[TAG] = ws.get(TAG) or VERSION
    assert len(bpy.data.objects) == objects, "the template brought objects"
    screen = studio_screen(ws)
    if screen is not None:
        main, ref = split_views(screen)
        if main is not None:                            # (the template has them so; said again, cheaply)
            sp = main.spaces.active
            sp.shading.type = "SOLID"                   # a full head of hair in Material Preview can crash Blender
            sp.show_region_ui = True
        tidy_views(main, ref)
        if ref is not None and ref.spaces.active.camera is None:
            aim_reference(ref, context.scene)
    if context.window is not None:
        _pending[ws.as_pointer()] = {"tries": _TRIES, "tool": False, "tab": False}
        if not bpy.app.timers.is_registered(_finish):
            bpy.app.timers.register(_finish, first_interval=0.1)
    return ws, True


def tidy_views(main, ref):
    """A new studio's views without what clutters them (1.2.165; REFERENCE_OVERLAY, REFERENCE_SPACE, MAIN_OVERLAY).
    Only these two areas of the studio just added are written to; None for either is passed over. Returns
    {"main": [...], "reference": [...]}, the settings it turned off."""
    out = {"main": [], "reference": []}
    for key, area, overlay, space in (("main", main, MAIN_OVERLAY, {}),
                                      ("reference", ref, REFERENCE_OVERLAY, REFERENCE_SPACE)):
        if area is None:
            continue
        sp = area.spaces.active
        for target, values in ((sp.overlay, overlay), (sp, space)):
            for name, value in values.items():
                if hasattr(target, name) and getattr(target, name) != value:
                    setattr(target, name, value)
                    out[key].append(name)
    return out


def sidebar_tab(area):
    """Puts the sidebar of this 3D view on the Hair tab (1.2.165): True when that is done or nothing is to be done
    (no sidebar, or it is closed), False while Blender has not drawn the sidebar yet. Blender lists a sidebar's tabs
    only once it has drawn it, and only then takes Region.active_panel_category; before (and in background mode) the
    setting is refused, so this is tried again on the next tick."""
    if area is None or not area.spaces.active.show_region_ui:
        return True
    ui = next((r for r in area.regions if r.type == "UI"), None)
    if ui is None:
        return True
    try:
        if ui.active_panel_category == HAIR_TAB:
            return True
        ui.active_panel_category = HAIR_TAB
    except (AttributeError, TypeError, ValueError):     # (not drawn yet: read only, or no Hair among its tabs yet)
        return False
    return ui.active_panel_category == HAIR_TAB


def aim_reference(area, scene):
    """The new studio's reference view on the scene's reference views loaded before it (1.2.162): Front first, as
    after Load Reference Views. Only this view changes; nothing when the scene has none."""
    try:
        from . import ref_views
    except ImportError:                                 # (the tests import this file on its own)
        import ref_views
    cam = ref_views.first_view(scene) if scene is not None else None
    if cam is not None:
        ref_views.look_through(area, cam)


# Blender brings no tools in with an appended workspace (its tool list is the tool system's, per file), and the
# window shows the new workspace only after the operator has returned. So the Hair Shapes tool is switched on by a
# timer, once a window shows the studio: through wm.tool_set_by_id in its main view, as a click in the toolbar would.
# The same timer puts the main view's sidebar on the Hair tab once Blender has drawn it (1.2.165: the template's tab
# does not survive the append, and the sidebar opened on Item). Both happen once, for a studio just added.
_pending = {}               # workspace pointer -> {"tries": ticks left, "tool": done, "tab": done}
_TRIES = 30                 # ticks of 0.1 s


def _finish():
    for key in list(_pending):
        job = _pending[key]
        job["tries"] -= 1
        for win in bpy.context.window_manager.windows:
            ws = win.workspace
            if ws.as_pointer() != key:
                continue
            main, ref = split_views(win.screen)
            region = next((r for r in main.regions if r.type == "WINDOW"), None) if main is not None else None
            if not job["tool"] and region is not None:
                if ref is not None:                     # (the tool's header row: Blender shows it again with the tool)
                    ref.spaces.active.show_region_tool_header = False
                    _fit_camera(win, ref)
                try:
                    with bpy.context.temp_override(window=win, screen=win.screen, area=main, region=region):
                        if bpy.context.mode == "OBJECT" and active_tool(ws) != TOOL_ID:
                            bpy.ops.wm.tool_set_by_id(name=TOOL_ID)
                except (RuntimeError, TypeError) as e:  # (the Hair Shapes tool is off: the separate HairMesh add-on)
                    print(f"Hair Studio: the Hair Shapes tool could not be switched on: {e}")
                job["tool"] = True
            if not job["tab"]:
                job["tab"] = sidebar_tab(main)
        if (job["tool"] and job["tab"]) or job["tries"] <= 0:
            if not job["tab"]:
                print("Hair Studio: the sidebar could not be put on the Hair tab: click Hair on the sidebar's edge")
            _pending.pop(key, None)
    return 0.1 if _pending else None


def _fit_camera(win, area):
    """Fits the camera's frame to the reference view, once a window shows it (aim_reference can't before)."""
    sp = area.spaces.active
    region = next((r for r in area.regions if r.type == "WINDOW"), None)
    if region is None or sp.camera is None or sp.region_3d.view_perspective != "CAMERA":
        return
    try:
        with bpy.context.temp_override(window=win, screen=win.screen, area=area, region=region):
            bpy.ops.view3d.view_center_camera()
    except (RuntimeError, TypeError):
        pass


class HS_OT_open_studio(bpy.types.Operator):
    """Open the Hair Studio workspace: the 3D view with the Hair Shapes tool and the Hair tab, a reference view that
    looks through the reference cameras, the Outliner and the Properties. The first time it is added to this file
    (no objects come with it); after that this switches to it"""
    bl_idname = "hair_shapes.open_studio"
    bl_label = "Open Hair Studio"
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            ws, appended = open_studio(context)
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        if appended:
            self.report({"INFO"}, f'Added the "{ws.name}" workspace to this file (a tab along the top, saved with '
                                  "the file). Its sidebar opens on the Hair tab; N hides it for more room")
        return {"FINISHED"}


def workspace_menu(self, _context):
    """The right-click menu of the workspace tabs (Blender's own + menu can't take add-on entries)."""
    lay = self.layout
    lay.separator()
    lay.operator(HS_OT_open_studio.bl_idname, icon="OUTLINER_DATA_CURVES")


CLASSES = (HS_OT_open_studio,)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.TOPBAR_MT_workspace_menu.append(workspace_menu)


def unregister():
    _pending.clear()
    if bpy.app.timers.is_registered(_finish):
        bpy.app.timers.unregister(_finish)
    bpy.types.TOPBAR_MT_workspace_menu.remove(workspace_menu)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
