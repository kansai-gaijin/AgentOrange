# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Agent Orange
"""Hair from Shapes: the root of every converted lock, for its strands. A converted mesh is quads only; Hair from
Shapes grows strands from a mesh's creased edges (crease_edge = 1). The root of a lock is its walls' first row (the
curves' first anchors, bulged like the wall, on a crown's connector when the lock is rooted there): surfaceData
(core/surfaces.py) gives that row, and the mesh's vertices on it become the root. Called by meshes.sync each time a
mesh is refilled, so the root follows every conversion."""
import numpy as np

from ..core import convert as CV
from ..core import surfaces as SF
from .coords import to_blender

ATTR = 'crease_edge'


def root_rows(root, P, m):
    """[[(x, y, z), ...], ...]: the first row of every wall the mesh item was converted from, in the mesh's space"""
    from .meshes import tables
    T = tables(root, P)
    g = P.items.get(m.parent)
    sym = CV.symOf(P, g) if g is not None else None                 # a symmetric group: its mirrored half has roots too (buildConvMesh)
    rows = []
    for sid in m.srcSurfs or []:
        sf = P.items.get(sid)
        if sf is None or sf.type != 'surface':
            continue
        d = SF.surfaceData(P, sf, T)
        if d is None or not d.pos:
            continue
        segs = max(1, int(sf.p.get('segs') or 0))
        row = d.pos[:segs + 1]
        rows.append([to_blender(p) for p in row])
        if sym:
            rows.append([to_blender(CV.mirrorPt(P, p, sym['axis'])) for p in row])
    return rows


def _dist_to_rows(V, rows):
    """each point's distance to the nearest segment of any row"""
    best = np.full(len(V), np.inf)
    for row in rows:
        R = np.asarray(row, dtype=float)
        for a, b in zip(R[:-1], R[1:]):
            ab = b - a
            t = np.clip(((V - a) @ ab) / max(float(ab @ ab), 1e-18), 0.0, 1.0)
            best = np.minimum(best, np.linalg.norm(V - (a + t[:, None] * ab), axis=1))
    return best


def mark(me, root, P, m):
    """crease_edge = 1 on the mesh's edges along its walls' first rows (both ends on a row); the count marked"""
    if not len(me.edges):
        return 0
    try:
        rows = root_rows(root, P, m)
    except Exception as e:                                          # (a root is never worth a failed sync)
        print(f'Hair from Shapes: no root for {m.name!r}: {e!r}')
        return 0
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', V)
    V = V.reshape(-1, 3)
    E = np.empty(len(me.edges) * 2, dtype=np.int64)
    me.edges.foreach_get('vertices', E)
    E = E.reshape(-1, 2)
    on = np.zeros(len(me.edges), dtype=np.float32)
    if rows:
        lengths = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
        tol = 0.25 * float(np.median(lengths))                      # well under a loop step: the second loop stays off
        near = _dist_to_rows(V, rows) < tol
        on[near[E[:, 0]] & near[E[:, 1]]] = 1.0
    a = me.attributes.get(ATTR)
    if a is None or a.domain != 'EDGE' or a.data_type != 'FLOAT':
        if a is not None:
            me.attributes.remove(a)
        a = me.attributes.new(ATTR, 'FLOAT', 'EDGE')
    a.data.foreach_set('value', on)
    return int(on.sum())


SECTION_KEY = 'hs_hairmesh_group'                                   # (shape_tools.py: a group's strands section)


def link_section(ob, root, gid):
    """a converted mesh in its group's strands section, when the group has one (shape_tools.sections): the strands
    follow the group's meshes as they are made, refilled or moved to another group"""
    import bpy
    key = f'{root.name}/{gid}'
    for coll in bpy.data.collections:
        tag = coll.get(SECTION_KEY)
        if tag is None or not tag.startswith(root.name + '/'):
            continue
        if tag == key and ob.name not in coll.objects:
            coll.objects.link(ob)
        elif tag != key and ob.name in coll.objects:
            coll.objects.unlink(ob)
