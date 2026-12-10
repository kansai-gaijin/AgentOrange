# SPDX-License-Identifier: GPL-3.0-or-later
"""Curves to Shapes (1.2.39): ordinary Blender curve objects become Hair Shapes curves. Each selected curve object
becomes a group named after it; each spline becomes one curve, root first (the end nearer the head); with walls, the
curves are put in order across the lock and walls join neighbours. The way in from a hair reference mesh: pick edge
loops along its locks, separate them, Object > Convert > Curve, then this.

Anchors are the spline's own points (Bezier: its control points); Anchors > 0 resamples each curve to that many,
evenly along it. The order across is the Fiedler vector of how near the curves lie to each other, so a row of
curves that bends around the head (a fringe, a back) keeps its order where a straight axis would fold it."""
import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from mathutils import Vector

from ..core import curves as CU, edit, groups as G, walls as W
from ..core.selection import Selection
from ..core.vec3 import V3
from . import coords, select, session

NO_CURVES = 'Select one or more curve objects (Object > Convert > Curve turns mesh edges into one)'
NO_PROJECT = ('No Hair Shapes project to add to: make one (New Project), or with several in the scene, '
              'select its root with the curves')


def curve_objects(context):
    return [o for o in context.selected_objects if o.type == 'CURVE' and o.data.splines]


def spline_points(ob, sp):
    """the spline's points in world space, in its own order"""
    M = ob.matrix_world
    if sp.type == 'BEZIER':
        return [M @ p.co for p in sp.bezier_points]
    return [M @ Vector(p.co[:3]) for p in sp.points]


def resample(pts, n):
    """n points evenly along the polyline"""
    P = np.array([tuple(p) for p in pts], float)
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    s = np.concatenate(([0.0], np.cumsum(seg)))
    if s[-1] <= 0:
        return P[:1].repeat(n, 0)
    t = np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, P[:, k]) for k in range(3)], 1)


SURE = 0.003                                                        # ends this much nearer the head than each other: a clear root


def head_gap(head, p):
    """how far world point p lies from the head's surface"""
    ok, q, _n, _i = head.closest_point_on_mesh(head.matrix_world.inverted() @ p)
    return (head.matrix_world @ q - p).length if ok else 0.0


def roots_first(lines, head):
    """each curve with its root first: the end nearer the head's surface. Where both ends lie on it (a tip resting on
    the nape) that says nothing, so such a curve runs the way of its nearest curve whose root is clear; with none
    clear (or no head), the higher end is the root."""
    lines = [[Vector(p) for p in l] for l in lines]
    sure = {}
    for i, l in enumerate(lines):
        if head is not None:
            d0, d1 = head_gap(head, l[0]), head_gap(head, l[-1])
            if abs(d0 - d1) > SURE:
                sure[i] = d1 < d0                                   # True: tip first
    R = np.stack([resample(l, 12) for l in lines])
    out = []
    for i, l in enumerate(lines):
        if i in sure:
            flip = sure[i]
        elif sure:
            j = min(sure, key=lambda k: min(np.linalg.norm(R[k] - R[i], axis=1).mean(),
                                            np.linalg.norm(R[k][::-1] - R[i], axis=1).mean()))
            r, t = (R[j][-1], R[j][0]) if sure[j] else (R[j][0], R[j][-1])   # that curve's root, tip
            as_is = np.linalg.norm(R[i][0] - r) + np.linalg.norm(R[i][-1] - t)
            flip = np.linalg.norm(R[i][-1] - r) + np.linalg.norm(R[i][0] - t) < as_is
        else:
            flip = l[-1].z > l[0].z
        out.append(l[::-1] if flip else l)
    return out


def order_across(lines):
    """the order of the curves across the lock: the Fiedler vector of their nearness (mean distance between them,
    each resampled root to tip), so a row that bends around the head keeps its order; then 2-opt makes the sum of
    the distances between neighbours as small as it gets, which settles curves the Fiedler vector puts side by side
    (roots shared at a whorl). Two curves: as they are."""
    n = len(lines)
    if n < 3:
        return list(range(n))
    R = np.stack([resample(l, 24) for l in lines])                 # (n, 24, 3)
    D = np.linalg.norm(R[:, None] - R[None], axis=3).mean(2)
    nn = np.sort(D, 1)[:, 1]
    sig = 1.5 * max(np.median(nn), 1e-6)
    Wt = np.exp(-(D / sig) ** 2)
    np.fill_diagonal(Wt, 0)
    L = np.diag(Wt.sum(1)) - Wt
    _w, v = np.linalg.eigh(L)
    o = list(np.argsort(v[:, 1]))
    better = True
    while better:                                                   # 2-opt on an open path
        better = False
        for i in range(n - 1):
            for j in range(i + 2, n + 1):
                a, b = o[i - 1] if i else None, o[i]
                c, d = o[j - 1], o[j] if j < n else None
                old = (D[a, b] if a is not None else 0) + (D[c, d] if d is not None else 0)
                new = (D[a, c] if a is not None else 0) + (D[b, d] if d is not None else 0)
                if new < old - 1e-9:
                    o[i:j] = o[i:j][::-1]
                    better = True
    return o


class HAIRMESH_OT_curves_to_shapes(bpy.types.Operator):
    """Turn the selected curve objects into Hair Shapes curves: a group per object, a curve per spline, root first (the end nearer the head), with walls between neighbours if asked"""
    bl_idname = 'hairmesh.curves_to_shapes'
    bl_label = 'Curves to Hair Shapes'
    bl_options = {'REGISTER', 'UNDO'}

    walls: EnumProperty(name='Walls', default='OPEN',
                        items=(('NONE', 'None', 'Only the curves'),
                               ('OPEN', 'Open', 'Walls between neighbouring curves: a sheet'),
                               ('CLOSED', 'Closed', 'Also the last to the first: a lock with volume (3+ curves)')))
    segs: IntProperty(name='Segments', default=3, min=1, max=32, description='Quads across each wall')
    bulge: FloatProperty(name='Bulge', default=0.15, min=-1.0, max=1.0, subtype='FACTOR',
                         description='How far a wall bows out, as a share of its width (0 flat)')
    anchors: IntProperty(name='Anchors', default=0, min=0, max=200,
                         description="Anchors per curve, evenly along it (0: the spline's own points)")
    hide_source: BoolProperty(name='Hide the Curve Objects', default=True)

    @classmethod
    def poll(cls, context):
        if context.mode != 'OBJECT' or not curve_objects(context):
            cls.poll_message_set(NO_CURVES)
            return False
        if session.find_root(context) is None:
            cls.poll_message_set(NO_PROJECT)
            return False
        return True

    def draw(self, context):
        lay = self.layout
        lay.use_property_split = True
        lay.prop(self, 'anchors')
        lay.prop(self, 'walls')
        col = lay.column()
        col.active = self.walls != 'NONE'
        col.prop(self, 'segs')
        col.prop(self, 'bulge')
        lay.prop(self, 'hide_source')

    def execute(self, context):
        from . import ops_groups
        obs = curve_objects(context)
        root, P, _sel = select.current(context)
        if P is None:
            self.report({'WARNING'}, NO_PROJECT)
            return {'CANCELLED'}
        head = session.head_object(root)
        inv = root.matrix_world.inverted()
        made, nwalls, short = [], 0, 0
        for ob in sorted(obs, key=lambda o: o.name):
            lines = []
            for sp in ob.data.splines:
                pts = spline_points(ob, sp)
                if len(pts) < 2:
                    short += 1
                    continue
                if self.anchors >= 2:
                    pts = [Vector(p) for p in resample(pts, self.anchors)]
                lines.append(pts)
            if not lines:
                continue
            lines = roots_first(lines, head)
            g = G.createGroup(P, None, ob.name)
            cs = []
            for i in order_across(lines):
                c = edit.newCurveLook(edit.makeCurve(P, g.id))
                for p in lines[i]:
                    q = inv @ Vector(p)
                    c.anchors.append(edit.newAnchor(P, V3(*coords.from_blender(*q))))
                cs.append(c)
            CU.rebuild_dirty(P)
            if self.walls != 'NONE' and len(cs) >= 2:
                ws, _msg = W.createSurfaces(P, cs, self.walls == 'CLOSED', exact=True)
                for s in ws:
                    s.p.update({'segs': self.segs, 'bulge': self.bulge})
                    s.dirty = True
                nwalls += len(ws)
            made += cs
            if self.hide_source:
                ob.hide_set(True)
        if not made:
            self.report({'WARNING'}, 'No spline with two points or more')
            return {'CANCELLED'}
        msg = f'{len(made)} curve{"s" if len(made) != 1 else ""}' + (f', {nwalls} walls' if nwalls else '')
        if short:
            msg += f' ({short} spline{"s" if short != 1 else ""} of one point left out)'
        G.panelsRendered(P, made[-1].id)
        return select.commit(context, root, P, sel=Selection([c.id for c in made], []), report=self.report, msg=msg,
                             full=True, after_save=lambda: ops_groups.sync_collections(context, root, P))


def menu_func_convert(self, context):
    """Object > Convert > Hair Shapes Curves"""
    self.layout.operator(HAIRMESH_OT_curves_to_shapes.bl_idname, text='Hair Shapes Curves', icon='CURVE_DATA')


def register():
    bpy.utils.register_class(HAIRMESH_OT_curves_to_shapes)
    bpy.types.VIEW3D_MT_object_convert.append(menu_func_convert)


def unregister():
    bpy.types.VIEW3D_MT_object_convert.remove(menu_func_convert)
    bpy.utils.unregister_class(HAIRMESH_OT_curves_to_shapes)
