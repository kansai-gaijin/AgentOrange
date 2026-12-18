# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""The N panel (sidebar tab "Hair Shapes"), the same tabs as the Hair Shapes Menu (U5 / U6, 15/10/2026): Outliner (the
Hair Shapes Outliner, ops_outliner), Selection (the properties of the selection: anchors first, else the last selected
item — curve, wall, group — as the original's renderProps, 12548; sub-panels Anchors / Curve / Wall / Group), Conversion,
Project (with the tool switch), Options, Shortcuts. The rows come from the same descriptions as the pop-up (tool.py)."""
import bpy

from . import fit, icons, prefs, select, session, tool
from ..core.hairmesh_io import ProjectFormatError
from .props import SUBTOOLS


def room(context, sub=True):
    """the units the rows of a panel get: the sidebar's width less its margins, scroll bar and tabs (a sub-panel a
    little less); the pop-up's width without a region (-b). Part 2b of the lot ux7: the rows wrap and stack by it."""
    region = getattr(context, 'region', None)
    if region is None or region.width <= 0:
        return tool.ROOM
    from .ops_outliner import SIDEBAR_PAD
    return max(6.0, region.width / (fit.UNIT_PX * fit.scale()) - SIDEBAR_PAD - (0.6 if sub else 0.0))


def _rows(layout, context, rows, sub=True):
    tool.draw_rows(layout, context.scene.hairmesh, rows, room(context, sub))


class HAIRMESH_PT_selection(bpy.types.Panel):
    """The Selection tab: what is selected, in one line; the sub-panels hold the properties."""
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Hair'
    bl_label = '3 Draw: Selection'
    bl_order = 22

    @classmethod
    def poll(cls, context):
        return prefs.panels_here(context) and session.find_root(context) is not None

    def draw(self, context):
        layout = self.layout
        root, P, sel = select.current(context)
        if P is None:
            layout.label(text='Project text unreadable', icon='ERROR')
            return
        anchors = select.anchors_of(P, sel)
        it = select.last_item(P, sel)
        if anchors:
            layout.label(text=f'Anchors: {len(anchors)}', icon='DECORATE_KEYFRAME')
        elif it is not None:
            icon = {'curve': 'CURVE_DATA', 'surface': 'MOD_LATTICE', 'group': 'OUTLINER_COLLECTION'}.get(it.type, 'DOT')
            n = len(sel.items)
            _rows(layout, context, [[tool.text(it.name + (f'  (+{n - 1} more)' if n > 1 else ''), icon)]], sub=False)
        else:
            _rows(layout, context, tool.group_rows(context, P, room(context, sub=False))[0], sub=False)   # Nothing selected, New Group, the curves hidden by Auto (U2)


class HAIRMESH_PT_scissors(bpy.types.Panel):
    """The Scissors panel: its three modes, what is cut, Cut / Cancel while a wall is
    being cut — shown with the Scissors sub-tool"""
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Hair'
    bl_label = 'Scissors'
    bl_parent_id = 'HAIRMESH_PT_selection'
    bl_order = 0

    @classmethod
    def poll(cls, context):
        return session.find_root(context) is not None and context.scene.hairmesh.subtool == 'SCISSORS'

    def draw_header(self, context):
        """the How To of the mode as a "?" (item 9 of the lot after 4.8: its block left the rows; tool.how_to)"""
        self.layout.operator(tool.HAIRMESH_OT_how_to.bl_idname, text='', icon='QUESTION', emboss=False)

    def draw(self, context):
        from .ops_scissors import scissors_rows
        _rows(self.layout, context, scissors_rows(context))


class HAIRMESH_PT_anchors(bpy.types.Panel):
    """The anchor panel: shown while anchors are selected."""
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Hair'
    bl_label = 'Anchors'
    bl_parent_id = 'HAIRMESH_PT_selection'

    @classmethod
    def poll(cls, context):
        hm = context.scene.hairmesh
        return hm.sel_anchors not in ('', '[]') and session.find_root(context) is not None

    def draw(self, context):
        layout = self.layout
        root, P, sel = select.current(context)
        anchors = select.anchors_of(P, sel) if P is not None else []
        if not anchors:
            layout.label(text='The selected anchors are gone', icon='INFO')
            return
        _rows(layout, context, tool.anchor_rows(context, P, anchors))   # the same sheet as the HairMesh Menu (part 2 of the lot of 16/10/2026)


def _last_is(context, type_):
    """the panels' poll: no anchors selected and the last selected item of this type (renderProps shows the last)"""
    hm = context.scene.hairmesh
    if hm.sel_anchors not in ('', '[]') or hm.sel_curves in ('', '[]') or session.find_root(context) is None:
        return False
    root, P, sel = select.current(context)
    it = select.last_item(P, sel) if P is not None else None
    return it is not None and it.type == type_


class HAIRMESH_PT_curve(bpy.types.Panel):
    """The curve panel: the last selected curve, while curves and no anchors are selected."""
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Hair'
    bl_label = 'Curve'
    bl_parent_id = 'HAIRMESH_PT_selection'

    @classmethod
    def poll(cls, context):
        return _last_is(context, 'curve')

    def draw(self, context):
        layout = self.layout
        root, P, sel = select.current(context)
        cs = select.curves_of(P, sel) if P is not None else []
        if not cs:
            layout.label(text='The selected curves are gone', icon='INFO')
            return
        _rows(layout, context, tool.curve_rows(context, P, cs, room(context)))    # the same sheet as the HairMesh Menu


class HAIRMESH_PT_wall(bpy.types.Panel):
    """The wall panel: the last selected wall, while no anchors are selected."""
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Hair'
    bl_label = 'Wall'
    bl_parent_id = 'HAIRMESH_PT_selection'

    @classmethod
    def poll(cls, context):
        return _last_is(context, 'surface')

    def draw(self, context):
        layout = self.layout
        root, P, sel = select.current(context)
        sf = select.last_wall(P, sel) if P is not None else None
        if sf is None:
            layout.label(text='The selected wall is gone', icon='INFO')
            return
        _rows(layout, context, tool.wall_rows(context, P, sf, room(context)))     # the same sheet as the HairMesh Menu


class HAIRMESH_PT_group(bpy.types.Panel):
    """The group panel of the selected group (the last selected item when it is a
    group, chosen in the Hair Shapes Outliner)."""
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Hair'
    bl_label = 'Group'
    bl_parent_id = 'HAIRMESH_PT_selection'

    @classmethod
    def poll(cls, context):
        return _last_is(context, 'group')

    def draw(self, context):
        layout = self.layout
        root, P, sel = select.current(context)
        if P is None:
            layout.label(text='Project text unreadable', icon='ERROR')
            return
        rows, title = tool.group_rows(context, P, room(context))
        _rows(layout, context, rows)


class HAIRMESH_PT_conversion(bpy.types.Panel):
    """The Build Meshes tab: the ticked groups, the sliders over them, the loop step, Convert."""
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Hair'
    bl_label = '4 Grow: Build Meshes'
    bl_order = 31
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return prefs.panels_here(context) and session.find_root(context) is not None

    def draw(self, context):
        layout = self.layout
        root, P, sel = select.current(context)
        if P is None:
            layout.label(text='Project text unreadable', icon='ERROR')
            return
        _rows(layout, context, tool.conversion_rows(context, P, room(context, sub=False)), sub=False)


class HAIRMESH_PT_project(bpy.types.Panel):
    """The Project tab: the tool switch, the sub-tools, the project of the scene, its head and counts, export /
    import / new."""
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Hair'
    bl_label = '3 Draw'
    bl_order = 20                                                   # (Hair from Shapes 1.2.146: the tool and its sub-tools open stage 3; the project's head and file are in 1 Setup)

    @classmethod
    def poll(cls, context):
        return prefs.panels_here(context)

    def draw_header(self, context):
        self.layout.label(text='', **icons.icon_kw(tool.LOGO))     # the hair-in-a-ring logo

    def draw(self, context):
        layout = self.layout
        root = session.find_root(context)
        active = tool.is_active(context)
        row = layout.row()
        row.alignment = 'LEFT'                                      # (G12: the switch at the width of its text, the D's icon beside it)
        row.operator('hairmesh.toggle_tool', text='Tool: on' if active else 'Tool: off', icon='TOOL_SETTINGS', depress=active)
        row.popover(panel=tool.POPUP_ID, text='', **icons.icon_kw(tool.LOGO))   # the HairMesh Menu pop-up (D)
        if root is None:
            n = len(session.roots_in(context.scene))
            _rows(layout, context, [[tool.text('Select a project root' if n > 1 else 'No Hair Shapes project in this scene', 'INFO')]], sub=False)
            _rows(layout, context, tool.project_rows(context, None, None), sub=False)
            return
        hm = context.scene.hairmesh
        col = layout.column()
        row = col.row()
        row.alignment = 'LEFT'                                      # (as the D's top row: the sub-tools as icons joined, each named by its tooltip, the active one's name beside them)
        bar = row.row(align=True)
        for key, _label, _desc, icon, _n in SUBTOOLS:               # buttons, not the expanded prop: they also switch the tool on
            op = bar.operator('hairmesh.set_subtool', text='', icon=icon, depress=active and hm.subtool == key)
            op.subtool = key
            op.activate = True
        name = tool.subtool_name(hm)
        if len(SUBTOOLS) * fit.ICON + fit.label_need(name, False) > room(context, sub=False):
            row = col.row()                                         # (a narrow sidebar: the name under the icons, never cut)
        row.label(text=name)
        try:
            P = session.get_project(root)
        except (ValueError, ProjectFormatError) as e:
            _rows(layout, context, [[tool.text(f'Project text unreadable: {e}', 'ERROR')]], sub=False)
            return
        later = tool.E.laterToolsText(P) if P is not None else None   # (the project's name, counts, file and head: 1 Setup > Hair Shapes File, draw_project_file)
        if later:
            _rows(layout, context, [[('label', later[0], 'ERROR'), tool.why_item(later[1])]], sub=False)


def draw_project_file(layout, context):
    """The Hair Shapes project's name, counts, file, head, Save / Export / Import / New and Migrate (tool.project_rows),
    for the Hair Shapes File sub-panel of 1 Setup (Hair from Shapes 1.2.146: they were the Project tab's)."""
    root = session.find_root(context)
    if root is None:
        _rows(layout, context, tool.project_rows(context, None, None))
        return
    try:
        P = session.get_project(root)
    except (ValueError, ProjectFormatError) as e:
        _rows(layout, context, [[tool.text(f'Project text unreadable: {e}', 'ERROR')]])
        return
    _rows(layout, context, tool.project_rows(context, root, P))


class HAIRMESH_PT_options(bpy.types.Panel):
    """The Viewport tab: the live preview, Drag on Head, the X-Ray, the guide lines' opacity."""
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Hair'
    bl_label = '3 Draw: Viewport'
    bl_order = 23

    @classmethod
    def poll(cls, context):
        return prefs.panels_here(context) and session.find_root(context) is not None

    def draw(self, context):
        _rows(self.layout, context, tool.options_rows(context))


class HAIRMESH_PT_shortcuts(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Hair'
    bl_label = 'Hair Shapes Shortcuts'
    bl_order = 70
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return prefs.panels_here(context)

    def draw(self, context):
        # (lot 1.2c, item 9.4.7, the owner's call: the list of keys was read-only, with "Edit them in the add-on
        # preferences" under it; the button opens the add-on's own page of the preferences, where they are edited)
        from . import prefs
        _rows(self.layout, context, [[tool.buttons(context, ('op', 'preferences.addon_show', 'Edit Shortcuts in Preferences...', 'PREFERENCES', {'module': prefs.PACKAGE}))]], sub=False)


_CLASSES = (HAIRMESH_PT_selection, HAIRMESH_PT_scissors, HAIRMESH_PT_anchors, HAIRMESH_PT_curve, HAIRMESH_PT_wall, HAIRMESH_PT_group, HAIRMESH_PT_conversion,
            HAIRMESH_PT_options, HAIRMESH_PT_project, HAIRMESH_PT_shortcuts)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
