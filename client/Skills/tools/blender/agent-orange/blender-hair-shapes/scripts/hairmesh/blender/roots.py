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


def _tree(A):
    from mathutils.kdtree import KDTree
    kd = KDTree(len(A))
    for i, p in enumerate(A):
        kd.insert(p, i)
    kd.balance()
    return kd


def row_index(root, P, m, V, up=4, E=None):
    """each vertex's loop along its lock (0 on the root row), read off the nearest point of its walls' grids; None
    when the mesh has no walls (a profile lock: the strands then count hops from the root). E (the mesh's edges, as
    vertex pairs): a piece of the mesh that is one lock's own grid (a lock that stands alone, convert._standsAlone)
    reads that lock's loops only. Where a sheet begins on another sheet's tip, or two sheets share a root (sheets
    traced off a sculpt do, flow_group), the nearest point of all the grids is as often the other sheet's: the root
    vertex then had the other sheet's last loop and grew no hair, or a tip was taken for a root."""
    from .meshes import tables
    T = tables(root, P)
    g = P.items.get(m.parent)
    sym = CV.symOf(P, g) if g is not None else None
    pts, rows, owner = [], [], []
    surfs = [sf for sf in (P.items.get(sid) for sid in m.srcSurfs or []) if sf is not None and sf.type == 'surface']
    lock = {}                                                       # wall id -> its lock (walls joined by shared curves)
    if E is not None:
        for li, walls in enumerate(CV.lockGroups(P, surfs)):
            for sf in walls:
                lock[sf.id] = li
    for sf in surfs:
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
        for side, half in enumerate(halves):
            G = np.array([to_blender(p) for p in half], dtype=float).reshape(nr, w, 3)
            p, r = _densify(G, up)
            pts.append(p)
            rows.append(r)
            owner.append(np.full(len(p), 2 * lock.get(sf.id, 0) + side))   # (a mirrored half is a lock of its own)
    if not pts:
        return None
    A = np.vstack(pts)
    R = np.concatenate(rows)
    kd = _tree(A)
    found = [kd.find(v) for v in V]
    out = np.array([R[i] for _co, i, _d in found])
    K = np.concatenate(owner)
    if E is None or len(E) == 0 or K.min() == K.max():
        return out
    mine = K[[i for _co, i, _d in found]]                           # the lock each vertex was read from
    piece = np.arange(len(V))                                       # the mesh's connected pieces
    while True:
        low = np.minimum(piece[E[:, 0]], piece[E[:, 1]])
        if (low == piece[E[:, 0]]).all() and (low == piece[E[:, 1]]).all():
            break
        np.minimum.at(piece, E[:, 0], low)
        np.minimum.at(piece, E[:, 1], low)
        piece = piece[piece]
    span = float(np.linalg.norm(V.max(axis=0) - V.min(axis=0)))
    tol = 1e-5 * span + 1e-9
    mixed = np.unique(piece[mine != mine[piece]])                   # (a piece is named by its first vertex)
    for first in mixed:
        vs = np.flatnonzero(piece == first)
        locks, counts = np.unique(mine[vs], return_counts=True)
        sel = np.flatnonzero(K == locks[np.argmax(counts)])
        own = _tree(A[sel])
        near = [own.find(V[v]) for v in vs]
        if all(d <= tol for _co, _i, d in near):                    # this lock's own grid, vertex for vertex
            out[vs] = [R[sel[i]] for _co, i, _d in near]
    return out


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
    try:
        r = row_index(root, P, m, V, E=E) if rows else None
    except Exception as e:                                          # (the strands fall back to hops from the root)
        print(f'Hair from Shapes: no loops for {m.name!r}: {e!r}')
        r = None
    on = np.zeros(len(me.edges), dtype=np.float32)
    if rows:
        lengths = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
        tol = 0.25 * float(np.median(lengths))                      # well under a loop step: the second loop stays off
        near = _dist_to_rows(V, rows) < tol
        if r is not None:                                           # a folded or tightly spaced next loop can also lie within tol
            near &= r < 0.5
        on[near[E[:, 0]] & near[E[:, 1]]] = 1.0
    a = me.attributes.get(ATTR)
    if a is None or a.domain != 'EDGE' or a.data_type != 'FLOAT':
        if a is not None:
            me.attributes.remove(a)
        a = me.attributes.new(ATTR, 'FLOAT', 'EDGE')
    a.data.foreach_set('value', on)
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


def _section_gid(tag, root):
    """the group id in a strands section's tag "<root name>/<group id>" when it is this root's, else None"""
    pre = root.name + '/'
    if not isinstance(tag, str) or not tag.startswith(pre):
        return None
    try:
        return int(tag[len(pre):])
    except ValueError:
        return None


def section_hair(coll):
    """the live hair objects that grow from a strands section: a modifier of theirs (hair_shapes.hair()'s Shapes to
    Hair) reads the collection as its Shapes. A bake is a copy with that modifier applied: not one of them"""
    import bpy
    out = []
    for ob in bpy.data.objects:
        if ob.type != 'CURVES':
            continue
        for md in ob.modifiers:
            ng = md.node_group if md.type == 'NODES' else None
            if ng is None:
                continue
            it = next((i for i in ng.interface.items_tree if getattr(i, 'in_out', '') == 'INPUT' and i.name == 'Shapes'
                       and getattr(i, 'socket_type', '') == 'NodeSocketCollection'), None)
            if it is not None and getattr(md.properties.inputs, it.identifier).value == coll:
                out.append(ob)
                break
    return out


def strands_of(root, gids):
    """the hair objects that grow from the strands sections of these groups"""
    import bpy
    gids = set(gids)
    return [ob for coll in bpy.data.collections if _section_gid(coll.get(SECTION_KEY), root) in gids
            for ob in section_hair(coll)]


def drop_sections(root, P):
    """the strands sections of groups the model no longer has (Delete Group, X in the Outliner) go, with the hair that
    grows from them: their meshes went with the group and left the hair empty (hair2, 2026-12-10: "Hair Fringe" and
    "Strays Fringe" with no strands, and an empty "Strands Fringe" in the way of a new Fringe group's own). A hair
    object a bake was made from stays (unbake() brings it back), and so does a section with anything in it besides the
    group's converted meshes (they go with the group). Returns the names of the hair objects removed."""
    import bpy
    gone = []
    for coll in list(bpy.data.collections):
        gid = _section_gid(coll.get(SECTION_KEY), root)
        if gid is None or gid == -1:
            continue
        g = P.items.get(gid)
        if g is not None and g.type == 'group':
            continue
        baked_from = {o.get('hs_source') for o in bpy.data.objects if o.get('hs_source')}
        for ob in section_hair(coll):
            if ob.name in baked_from:
                continue
            data = ob.data
            gone.append(ob.name)
            bpy.data.objects.remove(ob)
            if data is not None and data.users == 0:
                bpy.data.hair_curves.remove(data)
        if not coll.children and all(o.get('hairmesh_type') == 'mesh' for o in coll.objects):
            bpy.data.collections.remove(coll)
    return gone
