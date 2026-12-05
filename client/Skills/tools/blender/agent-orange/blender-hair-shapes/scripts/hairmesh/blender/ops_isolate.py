# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""Isolate and Solo (lot 1.3b, F3; the original's toggleIsolate, toggleIsolateGroup and Solo, 11994-12056 of 1.0.3,
core/isolate.py): a state of the view, never an eye and never an undo step, as in the original (S.iso). The keys:
Ctrl+H keeps the selection, Ctrl+Shift+H the working group, Ctrl+Alt+H the selection and the head (the original's
Shift+H, which Blender's Hide Unselected and ours hold); the same key ends it. Solo (◎ in the Viewport tab) follows the
selection from group to group; any of the three keys switches it off.

The state lives in session (session.keep_iso), outside the project's text and the undo history, and is put back on
every model read again. What it shows is the objects' (the live meshes, the converted meshes, the head's object):
switched inside these operators, which push no undo step — the one exception to "bpy.data only inside an undo step"
the add-on takes, as the original's view state is no step either. The root carries the mark of the isolation its
objects show (session.ISO_MARK). A Ctrl+Z / Ctrl+Shift+Z brings the objects of that step back with the isolation they
had then, and a file opens with the objects it was saved with but no isolation (the original never saves S.iso): the
handlers below only read the marks, and when one differs from the isolation of now a timer starts
HAIRMESH_OT_isolate_sync (no undo step), which makes those roots' objects follow it."""
import bpy

from ..core import isolate as ISO
from . import errorlog, live, owner, prefs, select, session

_SOLO = {'on': False}                                               # S.solo (the original keeps it in localStorage: here the add-on's preferences)
_SYNC = {'queued': False, 'asked': 0}                             # (asked: how many times a handler asked for the sync — the tests read it, -b has no timer)


def solo_on(context=None):
    p = prefs.get(None)                                             # (bpy.context: the draw code passes contexts of its own)
    return bool(getattr(p, 'solo', _SOLO['on'])) if p is not None else _SOLO['on']


def _set_solo(context, on):
    _SOLO['on'] = bool(on)
    p = prefs.get(None)
    if p is not None and hasattr(p, 'solo') and p.solo != bool(on):
        p.solo = bool(on)


def apply(context, root, P):
    """the objects follow P.iso now (inside an operator): the live meshes, the converted meshes, the head's object"""
    from .ops_outliner import _redraw_all, head_eye
    session.keep_iso(root, P)
    P.rev += 1                                                      # (the overlay's caches key on it: the curves and anchors drawn)
    try:
        live.update(context, root, commit=False)
    except Exception:
        errorlog.record('isolate: the objects')
    head_eye(root, P)
    key = session.iso_key(P.iso)
    if root.get(session.ISO_MARK, '') != key:                       # (what the objects show now: an undo, a redo or a load compares it)
        if key:
            root[session.ISO_MARK] = key
        else:
            del root[session.ISO_MARK]
    _redraw_all(context)


def stale_roots():
    """the roots whose objects show another isolation than this session's (a step brought back by an undo or a redo,
    a file opened while it was isolated) — read only"""
    return [r for r in bpy.data.objects if session.is_root(r) and r.get(session.ISO_MARK, '') != session.iso_key(session.iso_now(r))]


def _poll_key(cls, context, need):
    """contextual like H: the tool on, in Object Mode, and something to act on (a selection, an isolation or Solo to
    end); else the key stays Blender's (Ctrl+H: Hide Collection)"""
    from .ops_outliner import _poll_keys
    if not _poll_keys(cls, context):
        return False
    root = session.find_root(context)
    if root is None:
        cls.poll_message_set('No Hair Shapes project in the scene')
        return False
    try:
        P = session.get_project(root)
    except Exception:
        return False
    if P.iso is not None or solo_on(context):
        return True
    if need and select.has_any(context.scene.hairmesh):
        _r, _P, sel = select.current(context)
        if sel.items or sel.anchors:
            return True
    cls.poll_message_set('Nothing of the Hair Shapes is selected or isolated')
    return False


class _Isolate(bpy.types.Operator):                                 # (never registered itself: the three below are)
    bl_options = {'REGISTER'}                                       # (a state of the view: no undo step, as in the original)
    with_head = False
    group = False

    @classmethod
    def poll(cls, context):
        return owner.visible(context) and _poll_key(cls, context, True)

    def execute(self, context):
        root, P, sel = select.current(context)
        if root is None or P is None:
            return {'CANCELLED'}
        solo = solo_on(context)
        if self.group:
            solo, msg = ISO.toggleIsolateGroup(P, list(sel.items), list(sel.anchors), solo)
        else:
            solo, msg = ISO.toggleIsolate(P, list(sel.items), list(sel.anchors), self.with_head, solo)
        _set_solo(context, solo)
        apply(context, root, P)
        self.report({'INFO'}, msg or ('Isolated' + (' (+ head)' if self.with_head else '') + ' — the same key shows everything' if P.iso is not None else 'Everything is shown'))
        return {'FINISHED'}


class HAIRMESH_OT_isolate(_Isolate):
    """Show only the selection (anchors: the curves holding them; a wall: its two curves), the eyes left as they are; again to show everything"""
    bl_idname = 'hairmesh.isolate'
    bl_label = 'Isolate Selected'


class HAIRMESH_OT_isolate_head(_Isolate):
    """Show only the selection and the head, the eyes left as they are; again to show everything"""
    bl_idname = 'hairmesh.isolate_head'
    bl_label = 'Isolate Selected with Head'
    with_head = True


class HAIRMESH_OT_isolate_group(_Isolate):
    """Show only the group of the selection (or the selected group), the eyes left as they are; new curves go into it; again to show everything"""
    bl_idname = 'hairmesh.isolate_group'
    bl_label = 'Isolate Group'
    group = True


class HAIRMESH_OT_solo(bpy.types.Operator):
    """Show only the working group, switching to another group when something in it is selected"""
    bl_idname = 'hairmesh.solo'
    bl_label = 'Solo'
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return owner.visible(context) and session.find_root(context) is not None

    def execute(self, context):
        root, P, sel = select.current(context)
        if root is None or P is None:
            return {'CANCELLED'}
        solo, msg = ISO.setSolo(P, not solo_on(context), list(sel.items), list(sel.anchors))
        _set_solo(context, solo)
        apply(context, root, P)
        self.report({'INFO'}, msg or ('Solo on' if solo else 'Solo off — everything is shown'))
        return {'FINISHED'}


def follow(context, sel):
    """soloFollow (11492: at every change of the selection), from select.store, inside the operator that selected"""
    if not solo_on(context):
        return
    root = session.find_root(context)
    if root is None:
        return
    try:
        P = session.get_project(root)
        before = P.iso
        ISO.soloFollow(P, list(sel.items), list(sel.anchors), True)
        if P.iso is not before:
            apply(context, root, P)
    except Exception:
        errorlog.record('isolate: Solo follows the selection')


class HAIRMESH_OT_isolate_sync(bpy.types.Operator):
    """Make the objects follow the isolation after an undo or a redo"""
    bl_idname = 'hairmesh.isolate_sync'
    bl_label = 'Hair Shapes Isolate Sync'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return owner.visible(context)

    def execute(self, context):
        stale = {r.name for r in stale_roots()}
        for root in session.roots_in(context.scene):
            if root.name not in stale:
                continue
            try:
                P = session.get_project(root)
            except Exception:
                continue
            apply(context, root, P)
        return {'FINISHED'}


def _sync_later():
    """each window whose scene holds a stale root runs the sync there (its context: the scene's roots); one whose
    workspace hides the add-on (its poll fails) is left as it is"""
    _SYNC['queued'] = False
    try:
        stale = {r.name for r in stale_roots()}
        if not stale:
            return None
        wins = list(bpy.context.window_manager.windows)
        done = set()
        for win in wins or [None]:
            scene = win.scene if win is not None else bpy.context.scene
            if scene is None or scene.name in done or not stale & {o.name for o in session.roots_in(scene)}:
                continue
            done.add(scene.name)
            area = next((a for a in win.screen.areas if a.type == 'VIEW_3D'), None) if win is not None else None
            over = {'window': win, 'screen': win.screen} if win is not None else {}
            if area is not None:
                over.update(area=area, region=next((r for r in area.regions if r.type == 'WINDOW'), None))
            op = bpy.ops.hairmesh.isolate_sync
            with bpy.context.temp_override(**over):
                if op.poll():
                    op('EXEC_DEFAULT')
    except Exception:                                               # a timer must never raise
        errorlog.record('timer: isolate sync')
    return None


def _queue():
    _SYNC['asked'] += 1
    if _SYNC['queued'] or bpy.app.background:                      # (no event loop in -b: the tests call _sync_later)
        return
    _SYNC['queued'] = True
    bpy.app.timers.register(_sync_later, first_interval=0.0)


@bpy.app.handlers.persistent
def _on_undo(*_args):
    """only reads (no bpy.data here): the objects of the step came back with the isolation they had then"""
    if stale_roots():
        _queue()


@bpy.app.handlers.persistent
def _on_load(*_args):
    """a file saved while isolated, opened or appended: its objects show an isolation no session holds (read only;
    after a load the sessions were forgotten or are about to be: any mark at all asks; after an append, stale_roots
    in the sync tells the appended roots from the rest)"""
    if any(session.is_root(r) and r.get(session.ISO_MARK) for r in bpy.data.objects):
        _queue()


_CLASSES = (HAIRMESH_OT_isolate, HAIRMESH_OT_isolate_head, HAIRMESH_OT_isolate_group, HAIRMESH_OT_solo, HAIRMESH_OT_isolate_sync)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    for lst in (bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        if _on_undo not in lst:
            lst.append(_on_undo)
    for lst in (bpy.app.handlers.load_post, bpy.app.handlers.blend_import_post):
        if _on_load not in lst:
            lst.append(_on_load)
    select.FOLLOW.append(follow)


def unregister():
    if follow in select.FOLLOW:
        select.FOLLOW.remove(follow)
    for lst in (bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        if _on_undo in lst:
            lst.remove(_on_undo)
    for lst in (bpy.app.handlers.load_post, bpy.app.handlers.blend_import_post):
        if _on_load in lst:
            lst.remove(_on_load)
    if bpy.app.timers.is_registered(_sync_later):
        bpy.app.timers.unregister(_sync_later)
    _SYNC['queued'] = False
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
