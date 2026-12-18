# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""Project operators (phase 3.1): a new project in the current scene, the head mesh, and the .hairmesh export."""
import os

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

from ..core import edit, groups
from ..core.hairmesh_io import ProjectFormatError, write_project
from ..core.headobj import obj_text
from . import owner, session, tool
from .coords import from_blender
from .scene_build import make_root


def head_obj_text(root, ob, depsgraph):
    """The evaluated mesh of `ob` in the root's local space (the model's space, axis-swapped to the original's), as
    the OBJ text the original would have imported. Vertices are Blender floats (float32), written in their shortest
    form so both parsers read back the same doubles."""
    ob_eval = ob.evaluated_get(depsgraph)
    me = ob_eval.to_mesh()
    try:
        M = root.matrix_world.inverted() @ ob.matrix_world
        v = []
        for vert in me.vertices:
            x, y, z = M @ vert.co
            v.extend(from_blender(x, y, z))
        faces = [list(p.vertices) for p in me.polygons]
    finally:
        ob_eval.to_mesh_clear()
    return obj_text(v, faces)


def parent_to_root(root, ob):
    """ours: the head mesh becomes a child of the root where it stays on screen (the parent inverse of Blender's
    Ctrl+P, Object): moving, turning or scaling the root then takes it along, as it does the head an import makes.
    Left as it is, returning False, when it has a parent already (a rig, another object: the tool header warns when
    the two heads part, head_off), when it comes from a library, or when the root hangs below it (a loop)."""
    if ob.parent is not None or ob.library is not None or ob.override_library is not None:
        return False
    up = root
    while up is not None:
        if up == ob:
            return False
        up = up.parent
    try:
        inv = root.matrix_world.inverted()
    except ValueError:                                              # (a root scaled to nothing)
        return False
    ob.parent = root
    ob.matrix_parent_inverse = inv
    return True


HEAD_APART = 0.002                                                  # x the head's size: the click's own tolerance (pick.HEAD_TOL)
HEAD_APART_TEXT = "The head on screen is off the project's: Set Head, or move it back"
HEAD_APART_WHY = ("The head on screen is away from the project's head, where strokes land and clicks stop. Set Head when the "
                  'hair sits on the head as shown; otherwise move the head (or the root) back until this notice goes')
_apart = {}                                                         # root name -> (what it read, the answer, the model's array it compared)
_model_head = {}                                                    # 'head' -> (Head, its src text, its ext, (n, 3) array)


def drawn_head_points(root, ob, depsgraph):
    """the vertices of `ob` as Blender draws it (evaluated: its modifiers on) in the model's space with the original's
    axes, what head_obj_text writes: an (n, 3) float array"""
    import numpy as np
    me = ob.evaluated_get(depsgraph).data
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get('co', co)
    M = np.array(root.matrix_world.inverted() @ ob.matrix_world, dtype=np.float64)
    p = co.reshape(n, 3).astype(np.float64) @ M[:3, :3].T + M[:3, 3]
    return np.stack((p[:, 0], p[:, 2], -p[:, 1]), axis=1)           # (from_blender: (x, y, z) -> (x, z, -y))


def model_head_points(P):
    """the project's head vertices (the model's space) as an (n, 3) array, kept by what the head's text says (undo
    and redo parse the project again: another Head, the same text — compared once, then kept by identity); None for
    a head format not read (headobj.head_geometry)"""
    import numpy as np
    from ..core import headobj
    h = P.head
    text = h.src.get('text') if h.src else None
    ext = h.src.get('ext') if h.src else None
    c = _model_head.get('head')
    if c is not None and c[0] is h and c[1] is text and c[2] == ext:
        return c[3]
    if c is not None and c[2] == ext and c[1] == text:
        _model_head['head'] = (h, text, ext, c[3])                  # (the same head: no OBJ read again)
        return c[3]
    geo = headobj.head_geometry(h)
    arr = np.array(geo[0], dtype=np.float64).reshape(-1, 3) if geo else None
    _model_head['head'] = (h, text, ext, arr)
    return arr


def head_apart(context, root, P):
    """ours: how far the head on screen is from the project's head (where the strokes land and the click stops), as a
    fraction of the head's size (S.scale): 0 when they match; None with nothing to compare (no head, a hidden one, a
    head format not read). Vertex by vertex when the counts agree (Set Head writes them in Blender's order, the import
    in the file's), by the two boxes otherwise. Kept by what it reads (the two matrices, the drawn head's vertex
    count and a sample of its vertices, the project's head): the tool header asks at every redraw. Reads the view
    layer's depsgraph as it is, never updating it (safe in a draw)."""
    from . import pick
    ob = session.head_object(root)
    if ob is None or P is None or P.head is None or not P.head.visible or not pick.head_visible(root) or not P.S.scale:
        return None
    try:
        depsgraph = context.view_layer.depsgraph
        me = ob.evaluated_get(depsgraph).data
        n = len(me.vertices)
        sample = tuple(tuple(me.vertices[i].co) for i in range(0, n, max(1, n // 64)))
        key = (tuple(map(tuple, root.matrix_world)), tuple(map(tuple, ob.matrix_world)), n, sample, P.S.scale)
        mine = model_head_points(P)
        c = _apart.get(root.name)
        if c is not None and c[0] == key and c[2] is mine:
            return c[1]
        if mine is None or not len(mine) or not n:
            out = None
        else:
            drawn = drawn_head_points(root, ob, depsgraph)
            if len(drawn) == len(mine):
                d = float(((drawn - mine) ** 2).sum(axis=1).max() ** 0.5)
            else:
                d = float(max(abs(drawn.min(axis=0) - mine.min(axis=0)).max(), abs(drawn.max(axis=0) - mine.max(axis=0)).max()))
            out = d / P.S.scale
        _apart[root.name] = (key, out, mine)
        return out
    except Exception:                                               # (a draw never raises)
        from . import errorlog
        errorlog.record("the head on screen against the project's")
        return None


def head_off(context, root, P):
    """the head on screen is off the project's head by more than HEAD_APART (the tool header's notice)"""
    d = head_apart(context, root, P)
    return d is not None and d > HEAD_APART


def set_head_object(context, root, proj, ob, *, attach=True):
    """Makes `ob` the project's head: its geometry goes into the model (setHead, 3217) and the head datablock, the
    object is tagged, the previous head object untagged. The object stays where it is on screen and becomes a child
    of the root when it has no parent (parent_to_root); a previous head keeps its parent. On screen it follows the
    head's eye, which setHead turns on (lot 1.1e: with the eye off, the head object was left out of the viewport),
    and a previous head the eye had taken off the screen comes back (it is no longer the head: no eye hides it)."""
    from .ops_outliner import head_eye
    eye_off = proj.head is not None and not proj.head.visible
    text = head_obj_text(root, ob, context.evaluated_depsgraph_get())
    head = edit.set_head(proj, ob.name + '.obj', {'ext': 'obj', 'text': text})
    prev = session.head_object(root)
    if prev is not None and prev != ob:
        for k in ('hairmesh_type', 'hairmesh_id'):
            if k in prev:
                del prev[k]
        if eye_off and prev.hide_viewport:
            prev.hide_viewport = False
    if attach:
        ob['hairmesh_type'] = 'head'
        ob['hairmesh_id'] = head.id
        parent_to_root(root, ob)
    root['hairmesh_head'] = ob.name
    root['hairmesh_model_scale'] = proj.S.scale
    root.empty_display_size = proj.S.scale * 0.25
    if attach:
        head_eye(root, proj)
    session.save_project(root, proj, head=True)
    return head


def hair_tab_follows(context, root, head=None):
    """ours (Hair from Shapes 1.2.129): the Hair tab works on this project. Its Project (Scene.hs_shapes) becomes the
    project's collection and its Head (Scene.hs_surface) the project's head, so the two tabs share one head. Nothing
    when the add-on's fields are not there (the shape tools registered on their own)."""
    sc = context.scene
    col = next((c for c in bpy.data.collections if c.get('hairmesh_root') == root.name), None)
    if col is not None and hasattr(sc, 'hs_shapes') and sc.hs_shapes != col:
        sc.hs_shapes = col
    head = head if head is not None else session.head_object(root)
    if head is not None and hasattr(sc, 'hs_surface') and sc.hs_surface != head:
        sc.hs_surface = head                                        # (its update sees the project's own head: nothing more)


def use_as_head(context, root, ob):
    """Set Head's work: `ob` becomes the project's head, the locks are rebuilt on it, and the Hair tab follows.
    Returns (the head, the project). ValueError for a Hair Shapes object or a head that cannot be read."""
    if session.is_root(ob) or (ob.parent is not None and ob.get('hairmesh_type') in ('curve', 'mesh')):
        raise ValueError('Pick the head mesh, not a Hair Shapes object')
    try:
        proj = session.get_project(root)
        head = set_head_object(context, root, proj, ob)
    except (ValueError, ProjectFormatError) as e:
        raise ValueError(f'Could not set the head: {e}') from e
    from . import live
    live.invalidate_rows(root)                                      # S.headH is the default loop step: every lock from scratch
    live.update(context, root)
    hair_tab_follows(context, root, ob)
    return head, proj


def _head_given(context):
    """New Project's head when it is run without its dialog (from Python): the active mesh, else the Hair tab's Head
    (Scene.hs_surface) when one is set, as before 1.2.141"""
    ob = context.view_layer.objects.active
    if ob is not None and ob.type == 'MESH':
        return ob
    ob = getattr(context.scene, 'hs_surface', None)
    return ob if ob is not None and ob.type == 'MESH' and ob.name in context.scene.objects else None


def _head_candidate(context):
    """New Project's guess for the head (1.2.141, heads.guess): from the active object, never a hair cap, a mesh the
    add-on made or hair, and a mesh lying on the mesh it is parented to (a cap on its head) gives way to that parent;
    else from the Hair tab's Head (Scene.hs_surface) the same way"""
    from . import heads
    for ob in (context.view_layer.objects.active, getattr(context.scene, 'hs_surface', None)):
        got = heads.guess(ob) if ob is not None else None
        if got is not None and got.name in context.scene.objects:
            return got
    return None


def first_group(context, P):
    """the group a project with none gets ("Group 1" in a new project), at the root level and ticked for Build Meshes,
    in memory: the caller saves the project and syncs the collections (ops_groups.sync_collections). Its id. New Project
    makes it (start_group), and since 1.2.151 the first curve made by hand in a project with no group
    (ops_draw.home_group)"""
    from . import ops_groups
    g = groups.createGroup(P, None, None)
    mode = ops_groups.new_group_guides(context)
    if mode != 'auto':
        groups.setGuidesMode(P, g, mode)
    return g.id


def start_group(context, root):
    """1.2.137: the first group of a project made by hand ("Group 1"), ticked for Build Meshes and selected: the curves
    drawn next go into it (they follow the selection's group), so Build Meshes has a mesh to make. Returns its id"""
    from ..core.selection import Selection
    from . import ops_groups, select
    P = session.get_project(root)
    gid = first_group(context, P)
    select.store(context.scene.hairmesh, Selection([gid], []))
    session.save_project(root, P)
    ops_groups.sync_collections(context, root, P)
    return gid


class HAIRMESH_OT_new_project(bpy.types.Operator):
    """Start a Hair Shapes project in this scene: a root Empty with the project kept as text inside the .blend. Its head (where the hair is drawn) is proposed from the active object, never a hair cap: check it in the dialog"""
    bl_idname = 'hairmesh.new_project'
    bl_label = 'New Hair Shapes Project'
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name='Name', description='Project name (also the name of the text datablocks and of the .hairmesh file on export)', default='hair-project')
    use_head: BoolProperty(name='Use a Head', description="The head mesh's geometry becomes the project's head (the surface the hair is drawn on), in the root's local space", default=True)
    head: StringProperty(name='Head', options={'SKIP_SAVE'},
                         description='The mesh the hair is drawn on. Proposed from the active object: never a hair cap or a mesh the add-on made, '
                                     'and a mesh lying on the mesh it is parented to (a cap on its head) gives way to that parent. Pick another here if it is wrong. '
                                     'Empty (from Python): the active mesh')
    attach_head: BoolProperty(name='Attach Head to Project', default=True,
                              description="Tag the head and parent it to the project when possible. Turn off to read the head without changing the object or its hierarchy")
    first_group: BoolProperty(name='Start with a Group', default=False, options={'SKIP_SAVE'},
                              description='Make "Group 1", ticked for Build Meshes and selected, so the first curves drawn go into it. '
                                          'Off: Group 1 is made with the first curve drawn. On when New Project is clicked; off from Python, which makes its own groups')

    @classmethod
    def poll(cls, context):
        return owner.visible(context)

    def invoke(self, context, event):
        ob = _head_candidate(context)
        self.use_head = ob is not None
        self.head = ob.name if ob is not None else ''
        if not self.properties.is_property_set('first_group'):
            self.first_group = True                                 # (1.2.137: by hand a project starts with a group, so Build Meshes has one)
        return context.window_manager.invoke_props_dialog(self)

    def _head(self, context):
        """the head this run uses: the Head picked in the dialog, else (from Python) the active mesh"""
        if self.head:
            ob = context.scene.objects.get(self.head)
            return ob if ob is not None and ob.type == 'MESH' else None
        return _head_given(context)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'name')
        ob = self._head(context)
        row = layout.row()
        row.prop(self, 'use_head', text='')
        sub = row.row(); sub.enabled = self.use_head
        sub.prop_search(self, 'head', context.scene, 'objects', text='Head', icon='MESH_DATA')
        active = context.view_layer.objects.active
        if self.use_head and ob is None:
            layout.label(text='Pick the head mesh (the face and scalp), or untick to start without one', icon='INFO')
        elif self.use_head and active is not None and active != ob and active.type == 'MESH' and _head_candidate(context) == ob:
            layout.label(text=f'{active.name} (active) is a cap or lies on the head, so {ob.name} is proposed', icon='INFO')
        if self.use_head and ob is not None:
            layout.prop(self, 'attach_head')
        layout.prop(self, 'first_group')

    def execute(self, context):
        name = self.name.strip() or 'hair-project'
        if name.lower().endswith('.hairmesh'):
            name = name[:-len('.hairmesh')]
        from . import live
        live.drop_orphans()                                         # (the previews Blender's delete left: the natural step after it, inside this undo step — the review of lot 1.2c; before the active object is read, which may be one of them)
        ob = self._head(context)
        head_ob = ob if self.use_head and ob is not None else None
        proj = edit.new_project(name + '.hairmesh')
        root, root_col = make_root(context, name, proj, scale=1.0)
        if head_ob is not None:
            try:
                set_head_object(context, root, proj, head_ob, attach=self.attach_head)
            except ValueError as e:
                self.report({'WARNING'}, f'Head not set: {e}')
        for o in context.view_layer.objects:
            o.select_set(False)
        root.select_set(True)
        context.view_layer.objects.active = root
        if self.first_group:
            start_group(context, root)
        hair_tab_follows(context, root, head_ob if head_ob is not None and proj.head else None)
        self.report({'INFO'}, f'Hair Shapes: new project "{name}"{" with head " + head_ob.name if head_ob is not None and proj.head else ""}; kept in text "{root["hairmesh_text"]}"')
        tool.activate(context, self.report)                         # the tool switches on (in the screen's 3D View when called from elsewhere; nothing in -b)
        return {'FINISHED'}


class HAIRMESH_OT_set_head(bpy.types.Operator):
    """Make the active Mesh object the head of the Hair Shapes project (the surface the hair is drawn on). Run it again after moving or editing the head"""
    bl_idname = 'hairmesh.set_head'
    bl_label = 'Set Hair Shapes Head'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        root = session.find_root(context)
        try:
            off = root is not None and head_off(context, root, session.get_project(root))
        except Exception:
            off = False
        doc = cls.__doc__ or ''
        return f'{doc}. {HEAD_APART_WHY}' if off else doc

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return owner.visible(context) and ob is not None and ob.type == 'MESH' and session.find_root(context) is not None

    def execute(self, context):
        root = session.find_root(context)
        ob = context.active_object
        try:
            head, proj = use_as_head(context, root, ob)
        except ValueError as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        self.report({'INFO'}, f'Hair Shapes: head "{ob.name}" (id {head.id}), height {proj.S.headH:g}; loop step {groups.projectStep(proj):g}')
        return {'FINISHED'}


def write_file(op, root, path):
    """Writes the project of `root` to `path` as the original's Save does (projectData 14284), keeping the thumbnail
    and the reference images of the file it was opened from / last saved to (the port never holds them: in the example
    10 MB of references a plain write would lose); `path` becomes the remembered one. Returns the FINISHED / CANCELLED
    set, reporting through `op`."""
    from ..core.hairmesh_io import kept_fields
    src, _dirty = session.file_state(root)
    kept = kept_fields(src) if src else {}
    if kept is None and os.path.exists(path) and os.path.abspath(path) == os.path.abspath(src):
        op.report({'ERROR'}, f'{os.path.basename(path)} cannot be read: not written over, its reference images would be lost (use Save As)')
        return {'CANCELLED'}
    try:
        proj = session.get_project(root)
        write_project(path, proj, kept or {})
    except (OSError, ValueError, ProjectFormatError) as e:
        op.report({'ERROR'}, f'Could not write the project: {e}')
        return {'CANCELLED'}
    session.mark_saved(root, os.path.abspath(path))
    if kept is None:
        op.report({'WARNING'}, f'Saved to {os.path.basename(path)}, but {os.path.basename(src)} could not be read: its thumbnail and reference images are not in the new file')
        return {'FINISHED'}
    op.report({'INFO'}, f'Hair Shapes: {len(proj.curves())} curves, {len(proj.surfaces())} walls, {len(proj.groups())} groups'
                        f'{", head" if proj.head else ""} saved to {os.path.basename(path)}'
                        f'{" (thumbnail and reference images kept)" if kept else ""}')
    return {'FINISHED'}


class HAIRMESH_OT_export_project(bpy.types.Operator, ExportHelper):
    """Save the HairMesh project of this scene as a new .hairmesh file; that file becomes the one Save writes to"""
    bl_idname = 'hairmesh.export_project'                           # Save As (1c of the manual test of the lot ux5): the export, which now remembers its path
    bl_label = 'Save Hair Shapes Project As'
    bl_options = {'REGISTER'}

    filename_ext = '.hairmesh'
    filter_glob: StringProperty(default='*.hairmesh', options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return owner.visible(context) and session.find_root(context) is not None

    def invoke(self, context, event):
        root = session.find_root(context)
        if not self.filepath and root is not None:
            path, _dirty = session.file_state(root)
            if path:
                self.filepath = path                                # the dialog starts on the remembered file
            else:
                base = os.path.dirname(bpy.data.filepath) if bpy.data.filepath else ''
                self.filepath = os.path.join(base, f'{root.get("hairmesh_project", "hair-project")}.hairmesh')
        return ExportHelper.invoke(self, context, event)

    def execute(self, context):
        return write_file(self, session.find_root(context), self.filepath)


SAVE_DONE = 'Nothing to save: the .hairmesh holds this project already'


class HAIRMESH_OT_save_project(bpy.types.Operator):
    """Save the HairMesh project back into the .hairmesh it was opened from or last saved to (no dialog); a project never saved asks where, as Save As"""
    bl_idname = 'hairmesh.save_project'
    bl_label = 'Save Hair Shapes Project'
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return owner.visible(context) and session.find_root(context) is not None

    @classmethod
    def description(cls, context, properties):
        try:
            if not session.save_needed(session.find_root(context)):
                return SAVE_DONE
        except Exception:                                           # (a tooltip must never raise)
            pass
        return cls.__doc__

    def invoke(self, context, event):
        path, _dirty = session.file_state(session.find_root(context))
        if not path:
            bpy.ops.hairmesh.export_project('INVOKE_DEFAULT')       # no file yet (a new project): the original opens the picker too (!proj.handle, 10096)
            return {'FINISHED'}
        if session.disk_changed(path):                              # edited elsewhere (the app) since it was opened / saved here: ask before writing over it
            return context.window_manager.invoke_confirm(self, event, title='Overwrite the .hairmesh?',
                                                         message=f'{os.path.basename(path)} changed on disk since it was opened or saved here', confirm_text='Save', icon='WARNING')
        return self.execute(context)

    def execute(self, context):
        root = session.find_root(context)
        path, _dirty = session.file_state(root)
        if not path:
            self.report({'ERROR'}, 'This project was never saved to a file: use Save As')
            return {'CANCELLED'}
        if not session.save_needed(root):                           # part 1 of the lot ux7: the button is dimmed then
            self.report({'INFO'}, SAVE_DONE)
            return {'CANCELLED'}
        return write_file(self, root, path)


def menu_func_export(self, context):
    if owner.visible(context):                                      # File > Export is not filtered by Blender (bl_owner_use_filter = False)
        self.layout.operator(HAIRMESH_OT_export_project.bl_idname, text='HairMesh Project (.hairmesh)')


def menu_func_object(self, context):
    """Object > Hair Shapes: the actions as a submenu (tool.menu_items: the sub-tools, Convert, the views, Visibility, the D and the Outliner)"""
    self.layout.separator()
    self.layout.menu('HAIRMESH_MT_menu', text='Hair Shapes', icon='OUTLINER_OB_EMPTY')
