# SPDX-License-Identifier: GPL-3.0-or-later
"""Flow Lines (1.2.82): lines that follow the hair over a hair reference mesh (a sculpt or a generated model), traced
from the way its painted streaks and sculpted grooves run (core/flowfield.py). They are the curves for Curves to Hair
Shapes, so a reference without a retopo still gives its sections: no edge loops to pick, no strokes to draw.

trace(mesh, ...) is the whole job, for code: the region (faces, a box, or all; only the outside, facing away from
the head, if asked), the field, then lines seeded the way mesh-2-hair seeds its locks: first from the lowest point
(the tip of the longest hanging lock), then always from the spot farthest from every line so far, until every part
of the region lies within half the spacing of a line. Each seed is traced both ways along the field until it runs
off the region, turns back sharply, or circles.
HAIRMESH_OT_flow_curves wraps it as Object > Convert > Hair Flow Curves (or Mesh > Hair Flow Curves in Edit mode,
for the selected faces), and makes a curve object of the lines."""
import math

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from ..core import flowfield as FF

_TENSORS = {}                                                       # image tensors by (image name, size, sigma)
_HAIR = {}                                                          # hair masks by (mesh name, vertex count, image name)


def base_image(ob):
    """the colour map of the mesh's first material: the image behind Base Color, else the first sRGB image"""
    for slot in ob.material_slots:
        m = slot.material
        if not (m and m.use_nodes and m.node_tree):
            continue
        nodes = m.node_tree.nodes
        for n in nodes:
            if n.type == 'BSDF_PRINCIPLED':
                s = n.inputs.get('Base Color')
                if s and s.is_linked:
                    src = s.links[0].from_node
                    if src.type == 'TEX_IMAGE' and src.image:
                        return src.image
        for n in nodes:
            if n.type == 'TEX_IMAGE' and n.image and n.image.colorspace_settings.name != 'Non-Color':
                return n.image
    return None


def image_tensor(img, sigma=3.0):
    key = (img.name, tuple(img.size), sigma)
    if key not in _TENSORS:
        w, h = img.size
        px = np.empty(w * h * img.channels, np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(h, w, img.channels)
        luma = px[..., 0] * 0.299 + px[..., 1] * 0.587 + px[..., 2] * 0.114 if img.channels >= 3 else px[..., 0]
        _TENSORS.clear()                                            # one image at a time: they are 200 MB at 4k
        _TENSORS[key] = FF.image_tensor(luma, sigma)
    return _TENSORS[key]


def _mesh_arrays(ob):
    from .pick import reference_matrix
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        me.calc_loop_triangles()
        nv, nt = len(me.vertices), len(me.loop_triangles)
        co = np.empty(nv * 3)
        me.vertices.foreach_get('co', co)
        vn = np.empty(nv * 3)
        me.vertices.foreach_get('normal', vn)
        tv = np.empty(nt * 3, np.int64)
        me.loop_triangles.foreach_get('vertices', tv)
        tl = np.empty(nt * 3, np.int64)
        me.loop_triangles.foreach_get('loops', tl)
        tp = np.empty(nt, np.int64)
        me.loop_triangles.foreach_get('polygon_index', tp)
        uv = None
        if me.uv_layers.active:
            u = np.empty(len(me.loops) * 2)
            me.uv_layers.active.data.foreach_get('uv', u)
            uv = u.reshape(-1, 2)
        ps = np.zeros(len(me.polygons), bool)
        me.polygons.foreach_get('select', ps)
    finally:
        ev.to_mesh_clear()
    # As with Project On Reference, a hidden static sculpt may not have an evaluated transform.
    world = reference_matrix(ob)
    M = np.array(world)
    P = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    Nm = np.array(world.inverted_safe().transposed().to_3x3())
    N = vn.reshape(-1, 3) @ Nm.T
    N /= np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]
    return P, N, tv.reshape(-1, 3), tl.reshape(-1, 3), tp, uv, ps


def _outside(P, N, T, head):
    """triangles that face away from the head: the outside of the hair, not its underside"""
    C = P[T].mean(1)
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    from .pick import nearest_on, reference_matrix
    mw = reference_matrix(head)                                     # (a head that was hidden when the file opened)
    inv = mw.inverted()
    keep = np.zeros(len(T), bool)
    for k, c in enumerate(C):
        ok, q, _hn, _i = nearest_on(head, inv @ Vector(c))
        if ok:
            keep[k] = np.dot(n[k], c - np.array(mw @ q)) > 0
    return keep


def _sample(P, T, count, rng):
    """count points spread over the triangles by area"""
    a = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1) * 0.5
    k = rng.choice(len(T), count, p=a / a.sum())
    r1, r2 = rng.random(count), rng.random(count)
    s = np.sqrt(r1)
    return (1 - s)[:, None] * P[T[k, 0]] + (s * (1 - r2))[:, None] * P[T[k, 1]] + (s * r2)[:, None] * P[T[k, 2]], a.sum()


class Field:
    """the axis field on the region, and steps along it on the surface"""

    def __init__(self, P, T, A):
        self.P, self.T, self.A = P, T, A
        self.info = {"texture": None, "faces": len(T), "why": ""}
        self.bvh = BVHTree.FromPolygons(P.tolist(), T.tolist(), all_triangles=True)

    def at(self, p, d):
        """the surface point nearest p, the axis there turned to agree with d, and the distance to it"""
        loc, _n, i, dist = self.bvh.find_nearest(p)
        if loc is None:
            return None, None, None
        t = self.T[i]
        a, b, c = (Vector(self.P[j]) for j in t)
        w = _bary(loc, a, b, c)
        v = Vector((0.0, 0.0, 0.0))
        for wk, j in zip(w, t):
            x = Vector(self.A[j])
            v += wk * (x if x.dot(d) >= 0 else -x)
        n = (b - a).cross(c - a)
        if n.length > 1e-12:
            n.normalize()
            v -= v.dot(n) * n
        if v.length < 1e-9:
            return loc, None, dist
        return loc, v.normalized(), dist

    def trace(self, seed, d0, h, max_turn, max_len):
        """points from seed along d0 (RK2), until the line runs off the region, turns back or circles"""
        cos_turn = math.cos(max_turn)
        p, d = Vector(seed), Vector(d0)
        pts = [p.copy()]
        n = int(max_len / h)
        for k in range(n):
            _l, k1, _ = self.at(p, d)
            if k1 is None:
                break
            _l, k2, _ = self.at(p + k1 * (h * 0.5), k1)
            if k2 is None:
                break
            if k2.dot(d) < cos_turn and k:
                break
            target = p + k2 * h
            q, _a, dist = self.at(target, k2)
            if q is None or dist > 0.6 * h:                         # stepped off the region's edge
                break
            step = q - p
            if step.length < 0.25 * h:
                break
            d = step.normalized()
            p = q
            pts.append(p.copy())
            if len(pts) > 40 and (pts[-1] - pts[-41]).length < 8 * h:   # circling (a whorl, a bun's coil)
                break
        return pts

    def guided(self, pins, step, follow, reach, conform=1.):
        """A bounded trace through all picked points, in order. Subdivide each span on the actual surface,
        using the field as the Hermite tangent at each end. Never continue round the back of the last pin."""
        if not 0 <= follow <= 1 or not 0 <= conform <= 1 or reach <= 0 or step <= 0:
            raise ValueError("Follow and Conform must be 0 to 1, Step and Snap Distance must be positive")

        def snap(p, label):
            q, _, _, gap = self.bvh.find_nearest(p, reach)
            if q is None:
                raise ValueError(f"{label} is beyond Snap Distance from the selected surface")
            return q

        def tangent(p, chord):
            _, axis, _ = self.at(p, chord)
            if axis is None:
                return chord
            # A transverse groove is usually on a different lock, especially at a part or an overlap.
            weight = follow * max(0., min(1., axis.dot(chord)))
            return chord.lerp(axis, weight).normalized()

        pts = [snap(Vector(p), f"Pin {i + 1}") for i, p in enumerate(pins)]
        if len(pts) < 2:
            raise ValueError("A guided line needs at least two pins")
        out = [pts[0]]

        def span(a, b, count, index):
            if count == 1:
                if (b - a).length < 1e-7:
                    raise ValueError(f"Coincident samples between pins {index} and {index + 1}")
                out.append(b)
                return
            d = b - a
            n = d.normalized()
            left = count // 2
            t = left / count
            # Subtract the chord so zero steering gives the projected straight span at any t.
            bend = (tangent(a, n) - n) * (1 - t) - (tangent(b, n) - n) * t
            mid = a.lerp(b, t) + bend * (d.length * t * (1 - t))
            q = snap(mid, f"Span between pins {index} and {index + 1}")
            # Across an overlapping edge, two consecutive nearest points can hit opposite faces of a
            # ridge or collapse to the same vertex. Limit the pull, never the pins or the field itself.
            if conform < 1.:
                q = mid.lerp(q, conform)
            span(a, q, left, index)
            span(q, b, count - left, index)

        for i, (a, b) in enumerate(zip(pts, pts[1:]), start=1):
            span(a, b, max(1, math.ceil((b - a).length / step)), i)
        return out


def _bary(p, a, b, c):
    v0, v1, v2 = b - a, c - a, p - a
    d00, d01, d11 = v0.dot(v0), v0.dot(v1), v1.dot(v1)
    d20, d21 = v2.dot(v0), v2.dot(v1)
    den = d00 * d11 - d01 * d01
    if abs(den) < 1e-20:
        return (1 / 3, 1 / 3, 1 / 3)
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    v, w = max(0.0, v), max(0.0, w)
    u = max(0.0, 1 - v - w)
    s = u + v + w or 1.0
    return (u / s, v / s, w / s)


def _resample(pts, gap):
    """anchors about `gap` apart along the line, ends kept"""
    L = np.array([tuple(p) for p in pts])
    seg = np.linalg.norm(np.diff(L, axis=0), axis=1)
    s = np.concatenate(([0.0], np.cumsum(seg)))
    n = max(3, int(round(s[-1] / gap)) + 1)
    t = np.linspace(0, s[-1], n)
    return [Vector(tuple(np.interp(t[i], s, L[:, k]) for k in range(3))) for i in range(n)]


def _edges(T):
    return np.unique(np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1), axis=0)


def hair_mask(mesh, P, T, TL, UV, img):
    """per vertex: hair (painted streaks) or not (skin), over the whole mesh, kept until the mesh changes"""
    key = (mesh.name, len(P), len(T), img.name)
    if key not in _HAIR:
        _HAIR.clear()
        _HAIR[key] = FF.hair_vertices(image_tensor(img), P, T, UV[TL], _edges(T))
    return _HAIR[key]


def _colour_faces(img, UV, TL, TP, samples, tolerance):
    """Include triangle centres close to any picked face's base colour, even where there are no bright streaks.
    Sample either side of a UV seam independently. Use the median on a polygon split into several triangles."""
    if not 0 <= tolerance <= 1:
        raise ValueError("Colour Tolerance must be between 0 and 1")
    if not samples or any(i < 0 or not np.any(TP == i) for i in samples):
        raise ValueError("Pick a hair face on the reference to sample its colour")
    w, h = img.size
    pixels = np.empty(w * h * img.channels, np.float32)
    img.pixels.foreach_get(pixels)
    pixels = pixels.reshape(h, w, -1)
    uv = (UV[TL].mean(axis=1) % 1.0) * (w, h)
    x, y = uv.astype(np.int64).T
    rgb = pixels[y, x, :min(3, img.channels)]
    match = np.zeros(len(TP), bool)
    for index in samples:
        swatch = np.median(rgb[TP == index], axis=0)
        match |= (np.abs(rgb - swatch) <= tolerance).all(axis=1)
    return match


def _distances(points, samples):
    """Nearest trace sample for each surface probe, without allocating a probes x steps x 3 array."""
    tree = KDTree(len(points))
    for i, p in enumerate(points):
        tree.insert(p, i)
    tree.balance()
    return np.fromiter((tree.find(q)[2] for q in samples), float, count=len(samples))


def trace(mesh, faces=None, *, box=None, selected=False, outside=False, head=None, hair_only=True, spacing=0.008,
          step=0.002, texture=True, groove=0.5, smooth=4, max_turn=60.0, max_lines=300, min_length=0.01,
          anchor_gap=0.01, seed=0, keep_all=False, hair_samples=None, color_tolerance=0.1, include_streaks=True,
          guides=None, follow=1., reach=0.01, conform=1.):
    """Lines along the hair of `mesh`, in world space, and a report.
    faces: polygon indices of the region (or a vertex group name: its faces); box: ((x,y,z), (x,y,z)) world corners, faces
    whose centre lies inside; selected: the mesh's selected faces; none of these: the whole mesh. outside: only faces
    that face away from `head` (the outside of a sheet; leave it off for a lock, which needs every side).
    spacing: how far apart the lines lie; step: the tracing step; texture: read the colour map's painted streaks;
    groove: the weight of the sculpted grooves (0 off); max_turn: degrees one step may turn before a line stops;
    min_length: shorter lines are left out; anchor_gap: the lines' points, about this far apart. keep_all: retain
    every integration step instead. With Hair Only, hair_samples (polygon indices) includes colours picked on the
    reference within color_tolerance per channel. Set include_streaks=False to use those colours alone.
    guides: ordered lists of world points, root first. The field fills each span at step resolution, with no
    resampling. follow is how strongly grooves steer the line. reach limits snapping to the selected surface.
    conform controls the surface pull between pins. The picked pins always snap completely.
    Returns (lines, info): lines a list of lists of world Vectors (unordered ends: Curves to Hair Shapes or
    flow_group() set the roots), info a dict: lines, lengths_cm, covered (share of the region within spacing of a
    line), texture (image name or None), faces, why (set when there are no lines)."""
    if spacing <= 0 or step <= 0 or (guides is None and not keep_all and anchor_gap <= 0):
        raise ValueError("Spacing, Step and Point Spacing must be positive")
    if isinstance(mesh, Field):
        if faces is not None or box is not None or selected or outside or hair_samples is not None:
            raise ValueError("Choose the region when preparing the field")
        fld, info = mesh, dict(mesh.info)
    else:
        fld, info = prepare(mesh, faces, box=box, selected=selected, outside=outside, head=head,
                            hair_only=hair_only, texture=texture, groove=groove, smooth=smooth,
                            hair_samples=hair_samples, color_tolerance=color_tolerance, include_streaks=include_streaks)
    info.update(lines=0, lengths_cm=[], covered=0.0)
    if fld is None:
        return [], info
    if guides is not None:
        lines = []
        for i, pins in enumerate(guides, start=1):
            try:
                line = fld.guided(pins, step, follow, reach, conform)
            except ValueError as exc:
                raise ValueError(f"Guide {i}: {exc}") from exc
            lines.append(line)
            info["lengths_cm"].append(round(100 * sum((b - a).length for a, b in zip(line, line[1:])), 1))
        info.update(lines=len(lines), covered=None, guided=True)
        if not lines:
            info["why"] = "no guides supplied"
        return lines, info
    return _automatic(fld, info, spacing, step, max_turn, max_lines, min_length, anchor_gap, seed, keep_all)


def prepare(mesh, faces=None, *, box=None, selected=False, outside=False, head=None, hair_only=True,
            texture=True, groove=0.5, smooth=4, hair_samples=None, color_tolerance=0.1, include_streaks=True):
    """Read a region once for several traces. The returned snapshot owns no Blender objects."""
    info = {"texture": None, "faces": 0, "why": ""}
    if mesh is None or mesh.type != 'MESH':
        info["why"] = "not a mesh"
        return None, info
    P, N, T, TL, TP, UV, PS = _mesh_arrays(mesh)
    if not len(T):
        info["why"] = "the mesh has no faces"
        return None, info
    keep = np.ones(len(T), bool)
    if isinstance(faces, str):
        vg = mesh.vertex_groups.get(faces)
        if vg is None:
            info["why"] = f"no vertex group {faces!r} on {mesh.name}"
            return None, info
        inv = np.zeros(len(P), bool)
        for v in mesh.data.vertices:
            for g in v.groups:
                if g.group == vg.index and g.weight > 0:
                    inv[v.index] = True
        keep &= inv[T].all(1)
    elif faces is not None:
        fm = np.zeros(max(int(TP.max()) + 1, 1), bool)
        fm[np.asarray(list(faces), np.int64)] = True
        keep &= fm[TP]
    if selected:
        keep &= PS[TP]
    if box is not None:
        lo, hi = np.minimum(*map(np.asarray, box)), np.maximum(*map(np.asarray, box))
        C = P[T].mean(1)
        keep &= ((C >= lo) & (C <= hi)).all(1)
    img = base_image(mesh) if (texture or hair_only) and UV is not None else None
    if img is not None and img.size[0] == 0:
        img = None
    if hair_only and (hair_samples is not None or not include_streaks) and img is None:
        info["why"] = "sampling a hair colour needs UVs and a base colour image"
        return None, info
    if hair_only and img is not None:
        mask = np.zeros(len(T), bool)
        if hair_samples is not None or not include_streaks:
            samples = [] if hair_samples is None else list(hair_samples)
            mask |= _colour_faces(img, UV, TL, TP, samples, color_tolerance)
            info["sampled_faces"] = int(np.count_nonzero(mask & keep))
        if include_streaks:
            hm = hair_mask(mesh, P, T, TL, UV, img)
            mask |= hm[T].all(1)
        keep &= mask
        info["hair_only"] = True
    if outside:
        if head is None:
            info["why"] = "outside needs the head"
            return None, info
        idx = np.nonzero(keep)[0]
        keep[idx] = _outside(P, N, T[idx], head)
    if not keep.any():
        info["why"] = "the region has no faces"
        return None, info
    T, TL = T[keep], TL[keep]
    info["faces"] = int(len(np.unique(TP[keep])))
    used = np.unique(T)
    remap = np.full(len(P), -1, np.int64)
    remap[used] = np.arange(len(used))
    P, N, T = P[used], N[used], remap[T]
    E = _edges(T)
    tex = None
    if texture and img is not None:
        J = image_tensor(img)
        tex = FF.texture_tensors(J, P, T, UV[TL])
        info["texture"] = img.name
    A, _sure = FF.field(P, N, E, tex, groove, smooth)
    fld = Field(P, T, A)
    fld.info = info
    return fld, dict(info)


def _automatic(fld, info, spacing, step, max_turn, max_lines, min_length, anchor_gap, seed, keep_all):
    P, T = fld.P, fld.T
    rng = np.random.default_rng(seed)
    _S, area = _sample(P, T, 1, rng)
    count = int(min(40000, max(2000, area / (spacing / 3) ** 2)))
    S, _a = _sample(P, T, count, rng)
    probes = S.tolist()
    dist = np.full(len(S), np.inf)
    covered = np.zeros(len(S), bool)
    lines, why_stop = [], ""
    order_first = int(np.argmin(S[:, 2]))                           # the lowest point: a hanging tip
    max_len = 2.0
    for _ in range(max_lines):
        i = order_first if not lines and np.isinf(dist).all() else int(np.argmax(dist))
        if dist[i] < spacing * 0.5:
            break
        s = Vector(S[i])
        loc, a, _d = fld.at(s, Vector((0, 0, -1)))
        if loc is None or a is None:
            dist[np.linalg.norm(S - S[i], axis=1) < spacing * 0.5] = 0
            continue
        fw = fld.trace(loc, a, step, math.radians(max_turn), max_len)
        bw = fld.trace(loc, -a, step, math.radians(max_turn), max_len)
        pts = bw[::-1] + fw[1:]
        dd = _distances(pts, probes)
        np.minimum(dist, dd, out=dist)
        dist[i] = 0
        length = sum((q - p).length for p, q in zip(pts, pts[1:]))
        if length > 0 and length >= min_length:
            lines.append(pts if keep_all else _resample(pts, anchor_gap))
            # Rejected seeds can stop reseeding but must never count towards coverage.
            covered |= dd < spacing
            info["lengths_cm"].append(round(length * 100, 1))
    else:
        why_stop = f"stopped at max_lines={max_lines}"
    info["lines"] = len(lines)
    info["covered"] = round(float(covered.mean()), 3)
    if why_stop:
        info["note"] = why_stop
    if not lines:
        info["why"] = "no line reached min_length: the region is smaller than that, or the field turns too sharply"
    return lines, info


def alongside(a, b, k=12):
    """how far apart two root-first lines run: the mean distance between their points at the same share of their
    length (a long and a short line side by side come out far apart: the short one's tip faces the long one's middle)"""
    A, B = (np.array([tuple(p) for p in l]) for l in (a, b))
    def at(L):
        seg = np.linalg.norm(np.diff(L, axis=0), axis=1)
        s = np.concatenate(([0.0], np.cumsum(seg)))
        t = np.linspace(0, s[-1], k)
        return np.stack([np.interp(t, s, L[:, i]) for i in range(3)], 1)
    return float(np.linalg.norm(at(A) - at(B), axis=1).mean())


def runs(lines, order, spacing, bridge=2.5):
    """the ordered lines cut into runs of neighbours that lie alongside each other (within bridge x spacing): each
    run is one sheet of walls; a cut is a gap a wall would bridge (a fringe line beside a side lock, the two sides of
    a part)"""
    out = [[order[0]]]
    for i, j in zip(order, order[1:]):
        if alongside(lines[i], lines[j]) > bridge * spacing:
            out.append([j])
        else:
            out[-1].append(j)
    return out


def curve_object(lines, name, collection=None):
    """a curve object with one poly spline per line"""
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    for l in lines:
        sp = cu.splines.new('POLY')
        sp.points.add(len(l) - 1)
        for p, q in zip(sp.points, l):
            p.co = (q.x, q.y, q.z, 1.0)
    ob = bpy.data.objects.new(name, cu)
    (collection or bpy.context.scene.collection).objects.link(ob)
    return ob


def _project_head(context):
    try:
        from . import session
        root = session.find_root(context)
        return session.head_object(root) if root is not None else None
    except Exception:
        return None


class HAIRMESH_OT_flow_curves(bpy.types.Operator):
    """Trace lines along the hair of the active mesh (a hair sculpt or a generated model): from its painted streaks and sculpted grooves, spaced evenly over it, or over its selected faces in Edit mode. The lines become a curve object for Curves to Hair Shapes"""
    bl_idname = 'hairmesh.flow_curves'
    bl_label = 'Hair Flow Curves'
    bl_options = {'REGISTER', 'UNDO'}

    spacing: FloatProperty(name='Spacing', default=0.008, min=0.001, max=0.1, subtype='DISTANCE', unit='LENGTH',
                           description='How far apart the lines lie')
    step: FloatProperty(name='Step', default=0.002, min=0.0002, max=0.02, subtype='DISTANCE', unit='LENGTH',
                        description='How far each tracing step goes along the hair')
    outside: BoolProperty(name='Outside Only', default=False,
                          description="Only the faces that face away from the project's head: the outside of a sheet of hair, not its underside (off for a lock: it needs every side)")
    hair_only: BoolProperty(name='Hair Only', default=True,
                            description="Leave out what the colour map shows as skin: no painted streaks there (a face, a bust)")
    mask_source: EnumProperty(name='Identify Hair', items=(
        ('STREAKS', 'Painted Streaks', 'Find hair by the contrast of streaks in its colour map'),
        ('BOTH', 'Streaks + Active Colour', 'Also include the colour of the last active face, for low-contrast locks'),
        ('COLOR', 'Active Colour', 'Use only the colour picked on the last active face in Edit Mode')),
        default='STREAKS')
    color_tolerance: FloatProperty(name='Colour Tolerance', default=0.1, min=0., max=1.,
                                   description='How far a colour can be from the sampled face in each image channel')
    texture: BoolProperty(name='Painted Streaks', default=True,
                          description="Read the way the hair runs from the strokes painted in the mesh's colour map")
    groove: FloatProperty(name='Sculpted Grooves', default=0.5, min=0.0, max=4.0,
                          description='How much the grooves sculpted in the surface count beside the painted streaks (0: off)')
    smooth: IntProperty(name='Smoothing', default=4, min=0, max=40, description='Passes that even out the way the hair runs')
    max_turn: FloatProperty(name='Max Turn', default=60.0, min=5.0, max=170.0,
                            description='A line stops where one step turns more than this many degrees')
    min_length: FloatProperty(name='Shortest Line', default=0.01, min=0.0, max=0.5, subtype='DISTANCE', unit='LENGTH')
    anchor_gap: FloatProperty(name='Point Spacing', default=0.01, min=0.001, max=0.1, subtype='DISTANCE', unit='LENGTH',
                              description='The lines get a point about this far apart')
    keep_all: BoolProperty(name='Keep All', default=False,
                           description='Keep every traced step as a point and ignore Point Spacing')
    max_lines: IntProperty(name='Most Lines', default=300, min=1, max=5000)
    guided: BoolProperty(name='Follow Selected Curves', default=False,
                         description='Use the control points of selected open splines as pins on the reference. '
                                     'Trace only between the pins and keep every step')
    follow: FloatProperty(name='Follow Flow', default=1., min=0., max=1.,
                          description='How much the local hair direction steers a trace between its pins')
    conform: FloatProperty(name='Conform to Surface', default=1., min=0., max=1., subtype='FACTOR',
                           description='Surface pull between guide points. Lower across ridges or overlapping locks. '
                                       'Guide points themselves always snap fully')
    reach: FloatProperty(name='Snap Distance', default=.01, min=.0001, soft_max=.1, subtype='DISTANCE', unit='LENGTH',
                         description='Maximum distance from a guide or a span to the reference surface')

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        if ob is None or ob.type != 'MESH':
            cls.poll_message_set('Make a hair reference mesh active')
            return False
        return True

    def invoke(self, context, event):
        # A mask that found no locks has no Adjust Last Operation panel.
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, 'outside')
        layout.prop(self, 'hair_only')
        if self.hair_only:
            layout.prop(self, 'mask_source')
            if self.mask_source != 'STREAKS':
                layout.prop(self, 'color_tolerance')
        layout.separator()
        for key in ('texture', 'groove', 'smooth', 'step', 'guided'):
            layout.prop(self, key)
        if self.guided:
            layout.prop(self, 'follow')
            layout.prop(self, 'conform')
            layout.prop(self, 'reach')
            return
        for key in ('max_turn', 'spacing', 'min_length', 'keep_all'):
            layout.prop(self, key)
        if not self.keep_all:
            layout.prop(self, 'anchor_gap')
        layout.prop(self, 'max_lines')

    def execute(self, context):
        ob = context.active_object
        guides = None
        if self.guided:
            from .ops_curves import curve_objects
            guides = []
            for obj in curve_objects(context):
                for sp in obj.data.splines:
                    if sp.use_cyclic_u:
                        self.report({'WARNING'}, "Use open splines from root to tip")
                        return {'CANCELLED'}
                    pts = sp.bezier_points if sp.type == 'BEZIER' else sp.points
                    guides.append([obj.matrix_world @ p.co.to_3d() for p in pts])
            if not guides:
                self.report({'WARNING'}, "Select guide curves first, then the reference mesh last")
                return {'CANCELLED'}
        selected = False
        if ob.mode == 'EDIT':
            ob.update_from_editmode()
            selected = any(p.select for p in ob.data.polygons)
        head = _project_head(context) if self.outside else None
        if self.outside and head is None:
            self.report({'WARNING'}, "Outside Only needs a Hair Shapes project with a head")
            return {'CANCELLED'}
        samples = None
        if self.hair_only and self.mask_source != 'STREAKS':
            index = ob.data.polygons.active
            if index < 0:
                self.report({'WARNING'}, "Make a hair face active in Edit Mode to sample its colour")
                return {'CANCELLED'}
            samples = [index]
        try:
            lines, info = trace(ob, selected=selected, outside=self.outside, head=head, hair_only=self.hair_only,
                                hair_samples=samples, color_tolerance=self.color_tolerance,
                                include_streaks=self.mask_source != 'COLOR', keep_all=self.keep_all,
                                spacing=self.spacing, step=self.step, texture=self.texture, groove=self.groove,
                                smooth=self.smooth, max_turn=self.max_turn, max_lines=self.max_lines,
                                min_length=self.min_length, anchor_gap=self.anchor_gap,
                                guides=guides, follow=self.follow, reach=self.reach, conform=self.conform)
        except ValueError as e:
            self.report({'WARNING'}, str(e))
            return {'CANCELLED'}
        if not lines:
            self.report({'WARNING'}, f'No lines: {info["why"]}')
            return {'CANCELLED'}
        if ob.mode == 'EDIT':
            bpy.ops.object.mode_set(mode='OBJECT')
        cob = curve_object(lines, f'{ob.name} Flow', context.collection)
        for o in context.selected_objects:
            o.select_set(False)
        cob.select_set(True)
        context.view_layer.objects.active = cob
        L = info["lengths_cm"]
        coverage = 'guided' if info.get('guided') else f'{info["covered"] * 100:.0f}% covered'
        self.report({'INFO'}, f'{len(lines)} lines over {info["faces"]} faces, median {np.median(L):.1f} cm, '
                              f'{coverage}' +
                              (f', streaks from {info["texture"]}' if info["texture"] else ', no colour map'))
        return {'FINISHED'}


def menu_convert(self, context):
    self.layout.operator(HAIRMESH_OT_flow_curves.bl_idname, text='Hair Flow Curves', icon='FORCE_MAGNETIC')


def menu_edit(self, context):
    self.layout.separator()
    self.layout.operator(HAIRMESH_OT_flow_curves.bl_idname, text='Hair Flow Curves (Selected Faces)',
                         icon='FORCE_MAGNETIC')


def register():
    bpy.utils.register_class(HAIRMESH_OT_flow_curves)
    bpy.types.VIEW3D_MT_object_convert.append(menu_convert)
    bpy.types.VIEW3D_MT_edit_mesh.append(menu_edit)


def unregister():
    bpy.types.VIEW3D_MT_edit_mesh.remove(menu_edit)
    bpy.types.VIEW3D_MT_object_convert.remove(menu_convert)
    bpy.utils.unregister_class(HAIRMESH_OT_flow_curves)
