# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""The modal a tool runs while the left button drags a line or a box over the viewport (the Guides' line, the Scissors'
cut, the Edges' box): the overlay follows the pointer, letting go hands the two ends to the tool, Esc or the right
button cancels, the navigation stays Blender's. What each event does is decided in core/gestures.drag_step (pure,
tested without Blender); this only turns the event into that call and applies it.

A mixin, listed before bpy.types.Operator: a subclass of a registered operator would break the parent's poll. The
operator sets what it needs in invoke, returns self.drag_begin(...), and gives _release(context, x, y); _follows
says when the overlay follows the pointer (the Guides draw their line only in the Line mode). An exception inside the
modal (the tool's _release included) takes the overlay and the header away, goes to the error log and cancels; what
the release had written by then (the project saved, a selection stored) is put back, as the Esc leaves the scene (lot
1.4c, the owner's decision of 27/11: a cancelled operator gets no undo step, so a change kept would have none)."""
import traceback

from ..core.gestures import drag_step
from . import draw as drawmod, errorlog, live, select, session
from .ops_draw import NAV_EVENTS

NAV = NAV_EVENTS                                                    # (the viewport's navigation, the numpad's views too; Hair from Shapes: the set itself, so the keymap's buttons join it)
SEL_KEYS = ('sel_curves', 'sel_anchors', 'edge_sel')                # (the selections a release stores in Scene.hairmesh)


class DragModal:
    OVERLAY = 'line'                                                # the kind of draw.overlay the drag shows

    def drag_begin(self, context, event, title, keys):
        """the press: the drag starts at the pointer, the header says the tool and the status bar its keys"""
        self.x0, self.y0 = event.mouse_region_x, event.mouse_region_y
        drawmod.overlay = (self.OVERLAY, self.x0, self.y0, self.x0, self.y0)
        context.window_manager.modal_handler_add(self)
        live.header(context.area, title, keys)
        return {'RUNNING_MODAL'}

    def _follows(self, context):
        return True

    def _release(self, context, x, y):
        """the button let go at (x, y), the drag started at (self.x0, self.y0): the tool's own; returns the operator's result"""
        raise NotImplementedError

    def _end(self, context):
        drawmod.overlay = None
        live.header(context.area, None)
        if context.area is not None:
            context.area.tag_redraw()

    def cancel(self, context):
        self._end(context)                                          # (Blender ends the modal itself: a window closed, a file loaded)

    def _keep(self, context):
        """what the release may write, taken before it: the root's stored model (the tool's view's root) and the
        selections in Scene.hairmesh"""
        root = getattr(getattr(self, 'view', None), 'root', None)
        hm = getattr(getattr(context, 'scene', None), 'hairmesh', None)
        sel = {k: getattr(hm, k) for k in SEL_KEYS if hasattr(hm, k)} if hm is not None else {}
        self._kept = (root, session.snapshot(root) if root is not None else None, hm, sel)

    def _put_back(self, context):
        """an error after the release wrote: what it wrote goes back (the live meshes follow the model put back)"""
        kept = getattr(self, '_kept', None)
        self._kept = None
        if kept is None:
            return
        root, snap, hm, sel = kept
        try:
            back = session.restore(root, snap) if root is not None else False
            if any(getattr(hm, k) != v for k, v in sel.items()):
                for k, v in sel.items():
                    setattr(hm, k, v)
                select.store(hm, select.load(hm))                   # (what follows the selection: the outliner's rows)
            if back:
                live.update(context, root)
        except Exception:
            errorlog.record('drag: putting the scene back')
            traceback.print_exc()

    def modal(self, context, event):
        try:
            return self._drag(context, event)
        except Exception:
            errorlog.record('drag: the modal')
            traceback.print_exc()
            self._end(context)
            self._put_back(context)
            return {'CANCELLED'}

    def _drag(self, context, event):
        x, y = event.mouse_region_x, event.mouse_region_y
        step = drag_step(event.type, event.value, NAV)
        if step == 'move':
            if self._follows(context):
                drawmod.overlay = (self.OVERLAY, self.x0, self.y0, x, y)
                if context.area is not None:
                    context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if step == 'release':
            self._end(context)
            self._keep(context)
            got = self._release(context, x, y)
            self._kept = None
            return got
        if step == 'cancel':
            self._end(context)
            return {'CANCELLED'}
        return {'PASS_THROUGH'} if step == 'pass' else {'RUNNING_MODAL'}
