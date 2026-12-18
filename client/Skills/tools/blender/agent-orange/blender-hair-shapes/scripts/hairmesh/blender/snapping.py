# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Agent Orange
"""Blender's snapping for Hair Shapes anchors (ours, Hair from Shapes 1.2.150; the original has none).

A move of anchors by hand (the drag in Select, G, the gizmo's move) snaps as Blender's own move of mesh vertices does,
from the scene's snapping settings (the header's magnet, Shift+Tab, Snap To, Snap Base):

  - on when the magnet is on, Ctrl held during the move turns it the other way (on while held with the magnet off);
    Snap To's Affect > Move must be on (it is by default);
  - Vertex: the vertices of the meshes shown in the viewport (the head, a reference mesh, any other) and the other Hair
    Shapes anchors; Edge: the meshes' edges; Edge Center / Face Center: their middles; Face Project ("Face" in Snap
    To's list): the surface under the cursor; Face Nearest: the surface point nearest to where the move puts the
    anchor; Origin: the objects' origins; Increment: steps of the view's grid (about 20 px), from where the move began;
    Grid: the world's grid at that step. Volume and Edge Perpendicular are not followed;
  - a vertex or an edge is found within SNAP_PX of the cursor, one hidden behind a mesh is passed over (unless
    Blender's X-Ray is on); a point wins over an edge, an edge over the face under the cursor; Increment and Grid
    apply when nothing else was found;
  - Snap Base: Closest (the moved anchor nearest to the target), Active (the anchor clicked or selected last), Median
    and Center (the middle of the moved anchors);
  - an axis or a plane the move is locked to keeps the snapped move on it, as Blender does.

The meshes the add-on builds itself (the live walls, the converted locks) are not snapped to. The viewport draws a
small circle on the target (draw.snap_mark). Pure geometry over numpy; the 3D View gives the projection matrix and the
region's size, so a test can give its own."""
import math

import numpy as np
from mathutils import Matrix, Vector

from ..core.vec3 import V3
from .coords import from_blender, to_blender

SNAP_PX = 30                                                        # Blender's own snapping distance (SNAP_MIN_DISTANCE), in pixels at UI scale 1
POINTS = {'VERTEX', 'EDGE_MIDPOINT', 'FACE_MIDPOINT', 'ORIGIN'}
FACE = {'FACE', 'FACE_PROJECT'}                                     # (Snap To's "Face Project": the base set's FACE, the individual set's FACE_PROJECT)
HIDDEN_BY = 0.002                                                   # a point is hidden when a mesh comes before it by more than this share of its distance
OWN_TYPES = ('live', 'mesh')                                        # the add-on's own meshes (hairmesh_type): never snapped to
SEEN_TRIES = 8                                                      # the candidates tried before giving up when the nearest ones are hidden


def settings(scene):
    """(magnet on, Snap To elements, Snap Base, Affect Move) of the scene; Increment with Absolute Grid Snap is Grid"""
    ts = scene.tool_settings
    els = set(ts.snap_elements_base) | set(ts.snap_elements_individual)
    if 'INCREMENT' in els and getattr(ts, 'use_snap_grid_absolute', False):
        els = (els - {'INCREMENT'}) | {'GRID'}
    return bool(ts.use_snap), els, ts.snap_target, bool(ts.use_snap_translate)


def is_on(scene, ctrl):
    """whether a move snaps now: the magnet, turned the other way while Ctrl is held; never with Affect > Move off"""
    on, _els, _base, move = settings(scene)
    return move and (on != bool(ctrl))


def ray_at(persp, w, h, x, y):
    """the ray through region pixel (x, y) in world space: (origin, unit direction), from the view's projection matrix
    (perspective or orthographic)"""
    inv = persp.inverted()
    nx, ny = 2.0 * x / w - 1.0, 2.0 * y / h - 1.0
    a = inv @ Vector((nx, ny, -1.0, 1.0)); b = inv @ Vector((nx, ny, 1.0, 1.0))
    a = a.xyz / a.w; b = b.xyz / b.w
    return a, (b - a).normalized()


def _screen(persp, w, h, pts):
    """world points (N, 3) -> region pixels (N, 2) and whether each is in front of the view"""
    M = np.asarray(persp, dtype=np.float64)
    hom = pts @ M[:3, :3].T + M[:3, 3]
    cw = pts @ M[3, :3] + M[3, 3]
    ok = cw > 1e-9
    cw = np.where(ok, cw, 1.0)
    return np.stack(((hom[:, 0] / cw + 1.0) * 0.5 * w, (hom[:, 1] / cw + 1.0) * 0.5 * h), axis=1), ok


class Target:
    """a snap target: `model` (V3, the project's space), `world` (Vector), `kind` (the Snap To element)"""
    __slots__ = ('model', 'world', 'kind')

    def __init__(self, model, world, kind):
        self.model, self.world, self.kind = model, world, kind


class _Mesh:
    """one mesh object shown in the view, in world space: its vertices, edges, face middles and (made when asked) a
    BVH tree of its faces"""

    def __init__(self, ob, depsgraph):
        ev = ob.evaluated_get(depsgraph) if depsgraph is not None else ob
        me = ev.data
        mw = np.asarray(ob.matrix_world, dtype=np.float64)
        n = len(me.vertices)
        co = np.empty(n * 3, dtype=np.float64); me.vertices.foreach_get('co', co)
        co = co.reshape(n, 3)
        self.verts = co @ mw[:3, :3].T + mw[:3, 3]
        ne = len(me.edges)
        ed = np.empty(ne * 2, dtype=np.int64); me.edges.foreach_get('vertices', ed)
        self.edges = ed.reshape(ne, 2)
        self.polys = [tuple(p.vertices) for p in me.polygons]
        self.origin = np.asarray(ob.matrix_world.translation, dtype=np.float64)
        self._bvh = None

    def bvh(self):
        if self._bvh is None:
            from mathutils.bvhtree import BVHTree
            self._bvh = BVHTree.FromPolygons([tuple(v) for v in self.verts], self.polys) if self.polys else False
        return self._bvh or None

    def face_middles(self):
        return np.array([self.verts[list(p)].mean(axis=0) for p in self.polys]) if self.polys else np.empty((0, 3))


class Snapper:
    """what a move of anchors snaps to, made at its start: the scene's settings, the view (its projection matrix
    `persp`, world -> clip, and the region's size), the root (the project's space under its matrix), the anchors that
    do not move (Vertex targets too) and the objects to leave out. The meshes are read at the first snap"""

    def __init__(self, scene, root, persp, size, anchors=(), exclude=(), xray=False, ui=1.0, depsgraph=None, view_layer=None):
        self.scene = scene; self.root = root
        self.persp = Matrix(persp); self.w, self.h = size
        self.mw = root.matrix_world.copy(); self.mwi = self.mw.inverted()
        self.anchors = list(anchors)
        self.exclude = set(exclude)
        self.xray = xray
        self.r = SNAP_PX * ui
        self.depsgraph = depsgraph; self.view_layer = view_layer
        self._meshes = None
        self._kept = {}
        self.mark = None                                            # (the last target, for the viewport's circle)

    @classmethod
    def of(cls, context, view, moving=(), exclude=()):
        """for a move in `view` (ops_select.View): the anchors it shows that do not move are targets too"""
        from . import pick, select
        mov = set(id(a) for a in moving)
        try:
            sel = select.load(context.scene.hairmesh).prune(view.P)
            shown = [a for a in view.anchors(sel) if id(a) not in mov]
        except Exception:
            shown = []
        dg = getattr(context, 'evaluated_depsgraph_get', None)
        return cls(context.scene, view.root, view.rv3d.perspective_matrix, (view.region.width, view.region.height), shown, exclude,
                   xray=pick.blender_xray(context), ui=pick.ui_scale(context), depsgraph=dg() if dg is not None else None,
                   view_layer=getattr(context, 'view_layer', None))

    # ---- the scene ----
    def elements(self):
        return settings(self.scene)[1]

    def on(self, ctrl):
        return is_on(self.scene, ctrl)

    def meshes(self):
        if self._meshes is None:
            out = []
            for ob in self.scene.objects:
                if ob.type != 'MESH' or ob.name in self.exclude or ob.get('hairmesh_type') in OWN_TYPES:
                    continue
                try:
                    shown = ob.visible_get(view_layer=self.view_layer) if self.view_layer is not None else ob.visible_get()
                except (RuntimeError, TypeError):
                    shown = not ob.hide_get()
                if not shown:
                    continue
                try:
                    out.append(_Mesh(ob, self.depsgraph))
                except (AttributeError, RuntimeError, ValueError):
                    continue
            self._meshes = out
        return self._meshes

    # ---- conversions ----
    def to_model(self, p):
        q = self.mwi @ Vector(p)
        return V3(*from_blender(q.x, q.y, q.z))

    def to_world(self, v):
        return self.mw @ Vector(to_blender(v))

    def ray(self, x, y):
        return ray_at(self.persp, self.w, self.h, x, y)

    def screen(self, p):
        s, ok = _screen(self.persp, self.w, self.h, np.asarray([tuple(p)], dtype=np.float64))
        return (float(s[0, 0]), float(s[0, 1])) if ok[0] else None

    def pixel_size(self, p):
        """the model's units per region pixel at world point p (the Increment's step is a power of ten of ~20 of them)"""
        s = self.screen(p)
        if s is None:
            return None
        p = Vector(p)
        _o0, d0 = self.ray(s[0], s[1])
        o, d = self.ray(s[0] + 20.0, s[1])
        q = o + d * ((p - o).dot(d0) / max(d.dot(d0), 1e-9))       # (20 px aside, at p's depth)
        w = (q - p).length / 20.0
        sc = self.mw.to_scale().x or 1.0
        return w / sc if w > 0 else None

    def step(self, p):
        ps = self.pixel_size(p)
        return 10 ** math.ceil(math.log10(20 * ps)) if ps else None

    # ---- what is hidden ----
    def hidden(self, p):
        """whether a mesh of the view hides world point p (never with X-Ray)"""
        if self.xray:
            return False
        s = self.screen(p)
        if s is None:
            return True
        o, d = self.ray(*s)
        far = (Vector(p) - o).length
        for m in self.meshes():
            t = m.bvh()
            if t is None:
                continue
            hit = t.ray_cast(o, d, far)
            if hit[0] is not None and hit[3] < far * (1.0 - HIDDEN_BY):
                return True
        return False

    # ---- the targets ----
    def _points(self, els):
        """(world points (N, 3), their kinds) the Snap To elements give (kept for the move: nothing they come from moves)"""
        key = frozenset(els & POINTS)
        kept = self._kept.get(key)
        if kept is None:
            kept = self._kept[key] = self._make_points(els)
        return kept

    def _make_points(self, els):
        pts, kinds = [], []
        if 'VERTEX' in els:
            for m in self.meshes():
                pts.append(m.verts); kinds += ['VERTEX'] * len(m.verts)
            if self.anchors:
                pts.append(np.asarray([tuple(self.to_world(a.pos)) for a in self.anchors], dtype=np.float64)); kinds += ['VERTEX'] * len(self.anchors)
        if 'EDGE_MIDPOINT' in els:
            for m in self.meshes():
                if len(m.edges):
                    pts.append((m.verts[m.edges[:, 0]] + m.verts[m.edges[:, 1]]) * 0.5); kinds += ['EDGE_MIDPOINT'] * len(m.edges)
        if 'FACE_MIDPOINT' in els:
            for m in self.meshes():
                f = m.face_middles()
                if len(f):
                    pts.append(f); kinds += ['FACE_MIDPOINT'] * len(f)
        if 'ORIGIN' in els:
            for m in self.meshes():
                pts.append(m.origin.reshape(1, 3)); kinds.append('ORIGIN')
        if not pts:
            return np.empty((0, 3)), []
        return np.concatenate(pts, axis=0), kinds

    def _nearest_point(self, x, y, els):
        pts, kinds = self._points(els)
        if not len(pts):
            return None
        s, ok = _screen(self.persp, self.w, self.h, pts)
        d = np.hypot(s[:, 0] - x, s[:, 1] - y)
        d[~ok] = np.inf
        near = np.nonzero(d <= self.r)[0]
        for i in near[np.argsort(d[near])][:SEEN_TRIES]:
            p = Vector(pts[i])
            if not self.hidden(p):
                return Target(self.to_model(p), p, kinds[i])
        return None

    def _nearest_edge(self, x, y):
        best = None
        o, dr = self.ray(x, y)
        for m in self.meshes():
            if not len(m.edges):
                continue
            s, ok = _screen(self.persp, self.w, self.h, m.verts)
            a = s[m.edges[:, 0]]; b = s[m.edges[:, 1]]
            ab = b - a; L2 = (ab * ab).sum(axis=1)
            t = np.clip(((x - a[:, 0]) * ab[:, 0] + (y - a[:, 1]) * ab[:, 1]) / np.where(L2 > 1e-12, L2, 1.0), 0.0, 1.0)
            q = a + ab * t[:, None]
            dist = np.hypot(q[:, 0] - x, q[:, 1] - y)
            dist[~(ok[m.edges[:, 0]] & ok[m.edges[:, 1]])] = np.inf
            near = np.nonzero(dist <= self.r)[0]
            for i in near[np.argsort(dist[near])][:SEEN_TRIES]:
                if best is not None and dist[i] >= best[0]:
                    break
                p = _ray_segment(o, dr, Vector(m.verts[m.edges[i, 0]]), Vector(m.verts[m.edges[i, 1]]))
                if not self.hidden(p):
                    best = (dist[i], p)
                    break
        return Target(self.to_model(best[1]), best[1], 'EDGE') if best is not None else None

    def _face_under(self, x, y):
        o, d = self.ray(x, y)
        best = None
        for m in self.meshes():
            t = m.bvh()
            if t is None:
                continue
            hit = t.ray_cast(o, d)
            if hit[0] is not None and (best is None or hit[3] < best[3]):
                best = hit
        return Target(self.to_model(best[0]), best[0].copy(), 'FACE') if best is not None else None

    def _face_nearest(self, p):
        best = None
        for m in self.meshes():
            t = m.bvh()
            if t is None:
                continue
            hit = t.find_nearest(p)
            if hit[0] is not None and (best is None or hit[3] < best[3]):
                best = hit
        return Target(self.to_model(best[0]), best[0].copy(), 'FACE_NEAREST') if best is not None else None

    def find(self, x, y, src=None):
        """the target for the cursor at region pixel (x, y) (`src`: the model point the move puts the snapped anchor at,
        for Face Nearest), or None: a point, else an edge, else the face under the cursor, else the face nearest"""
        els = self.elements()
        t = self._nearest_point(x, y, els) if els & POINTS else None
        if t is None and 'EDGE' in els:
            t = self._nearest_edge(x, y)
        if t is None and els & FACE:
            t = self._face_under(x, y)
        if t is None and 'FACE_NEAREST' in els and src is not None:
            t = self._face_nearest(self.to_world(src))
        return t


def _ray_segment(o, d, a, b):
    """the point of segment ab nearest to the ray (o, unit d)"""
    u = b - a; w = a - o
    uu = u.dot(u); ud = u.dot(d); uw = u.dot(w); dw = d.dot(w)
    den = uu - ud * ud
    t = (ud * dw - uw) / den if abs(den) > 1e-15 else 0.0
    return a + u * min(max(t, 0.0), 1.0)


def source(base, starts, moved, lead, target):
    """the index of the anchor the move snaps (Snap Base): Active the lead, Closest the moved one nearest the target,
    Median / Center the middle of them (-1)"""
    if base == 'ACTIVE' or len(moved) == 1:
        return lead
    if base == 'CLOSEST':
        return min(range(len(moved)), key=lambda i: moved[i].distanceTo(target))
    return -1


def middle(points):
    c = V3()
    for p in points:
        c.add(p)
    return c.multiplyScalar(1.0 / max(len(points), 1))


def kept_on(d, axes=None, normal=None):
    """the move `d` kept on the line of unit `axes[0]` (one axis), or on the plane of unit `normal` (Shift + axis)"""
    if axes is not None:
        u = axes[0]
        return u.clone().multiplyScalar(d.dot(u))
    if normal is not None:
        return d.clone().addScaledVector(normal, -d.dot(normal))
    return d


def snapped(snapper, x, y, starts, d, lead, axes=None, normal=None, ctrl=False, increment=True):
    """the move of anchors that start at `starts` (model V3) by `d` (model V3), snapped: (the new move, the target or
    None). With nothing to snap (snapping off, nothing in reach) the move as given (the very object `d`). `lead`: the
    index of the anchor the cursor holds (Active); `axes` / `normal`: a constraint (kept_on); `increment` False: the
    caller takes the Increment steps itself (G's own steps along its axes)"""
    if snapper is None:
        return d, None
    if not snapper.on(ctrl):
        snapper.mark = None
        return d, None
    els = snapper.elements()
    moved = [s.clone().add(d) for s in starts]
    base = settings(snapper.scene)[2]
    li = lead if 0 <= lead < len(starts) else len(starts) - 1
    t = snapper.find(x, y, moved[li])
    if t is not None:
        i = source(base, starts, moved, li, t.model)
        s0 = starts[i] if i >= 0 else middle(starts)
        out = kept_on(t.model.clone().sub(s0), axes, normal)
        snapper.mark = t.world
        return out, t
    snapper.mark = None
    step = snapper.step(snapper.to_world(moved[li])) if 'GRID' in els or (increment and 'INCREMENT' in els) else None
    if not step:
        return d, None
    if 'GRID' in els:
        p = moved[li]
        g = V3(*(round(c / step) * step for c in (p.x, p.y, p.z)))
        return kept_on(g.sub(starts[li]), axes, normal), None
    if axes is not None:
        u = axes[0]; k = d.dot(u)
        return u.clone().multiplyScalar(round(k / step) * step), None
    return kept_on(V3(*(round(c / step) * step for c in (d.x, d.y, d.z))), axes, normal), None
