# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Agent Orange
"""Hair from Shapes: the root of every converted lock, for its strands. A converted mesh is quads only; Hair from
Shapes grows strands from a mesh's creased edges (crease_edge = 1). The root of a lock is its walls' first row (the
curves' first anchors, bulged like the wall, on a crown's connector when the lock is rooted there): surfaceData
(core/surfaces.py) gives that row, and the mesh's vertices on it become the root. Called by meshes.sync each time a
mesh is refilled, so the root follows every conversion.
Each vertex also gets its loop along the lock (hs_row: 1 on the root row, counting up to the tip). The strands follow
the edges that change loop. Hop counts from the root can't tell them apart when a lock's curves meet at their tips (a
fan into a bun or a ponytail): the shared tips are a shortcut, and the strands came out in short pieces."""
import numpy as np

from ..core import convert as CV
from ..core import surfaces as SF
from .coords import to_blender

ATTR = 'crease_edge'
ROW = 'hs_row'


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


def _densify(G, up):
    """a wall's grid (rows, cols, 3) with up - 1 rows between each two, and each point's row (fractional)"""
    f = np.arange(up) / up
    D = (G[:-1, None] * (1 - f)[None, :, None, None] + G[1:, None] * f[None, :, None, None]).reshape(-1, G.shape[1], 3)
    D = np.concatenate([D, G[-1:]], axis=0)
    return D.reshape(-1, 3), np.repeat(np.arange(len(D)) / up, G.shape[1])


def row_index(root, P, m, V, up=4):
    """each vertex's loop along its lock (0 on the root row), read off the nearest point of its walls' grids; None
    when the mesh has no walls (a profile lock: the strands then count hops from the root)"""
    from mathutils.kdtree import KDTree
    from .meshes import tables
    T = tables(root, P)
    g = P.items.get(m.parent)
    sym = CV.symOf(P, g) if g is not None else None
    pts, rows = [], []
    for sid in m.srcSurfs or []:
        sf = P.items.get(sid)
        if sf is None or sf.type != 'surface':
            continue
        d = SF.surfaceData(P, sf, T)
        if d is None or not d.pos:
            continue
        w = max(1, int(sf.p.get('segs') or 0)) + 1
        nr = len(d.pos) // w
        if nr < 2:
            continue
        halves = [d.pos[:nr * w]]
        if sym:
            halves.append([CV.mirrorPt(P, p, sym['axis']) for p in d.pos[:nr * w]])
        for half in halves:
            G = np.array([to_blender(p) for p in half], dtype=float).reshape(nr, w, 3)
            p, r = _densify(G, up)
            pts.append(p)
            rows.append(r)
    if not pts:
        return None
    A = np.vstack(pts)
    R = np.concatenate(rows)
    kd = KDTree(len(A))
    for i, p in enumerate(A):
        kd.insert(p, i)
    kd.balance()
    return np.array([R[kd.find(v)[1]] for v in V])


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
    try:
        r = row_index(root, P, m, V) if rows else None
    except Exception as e:                                          # (the strands fall back to hops from the root)
        print(f'Hair from Shapes: no loops for {m.name!r}: {e!r}')
        r = None
    b = me.attributes.get(ROW)
    if b is not None and (r is None or b.domain != 'POINT' or b.data_type != 'FLOAT'):
        me.attributes.remove(b)
        b = None
    if r is not None:
        if b is None:
            b = me.attributes.new(ROW, 'FLOAT', 'POINT')
        b.data.foreach_set('value', (r + 1.0).astype(np.float32))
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
