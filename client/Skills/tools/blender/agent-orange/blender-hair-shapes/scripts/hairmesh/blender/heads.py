# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Riel
"""Which mesh is the head when the add-on has to guess it (ours, Hair from Shapes 1.2.141).

The rule: a guessed head is never a hair cap, a mesh the add-on made, or hair; and a mesh parented to a mesh it lies on
(a cap on its head) gives way to that parent.

New Project proposes the active mesh as the head. With a hair cap, a hat or a scalp parented to the head and lying over
it, a click on the head in the viewport takes the cap (it is in front), so the dialog proposed the cap. guess() takes the
object the person points at (the active one) and walks up to the head: an object that cannot be a head gives way to its
mesh parent, and a mesh that lies on its mesh parent gives way to it. The Head field of the Hair tab lists no mesh that
cannot be a head (head_poll), so its eyedropper and its list skip the cap and the add-on's meshes too."""
import bpy

OWN_KINDS = ('curve', 'mesh', 'live')                               # hairmesh_type of the Hair Shapes curves, built meshes and their previews
PROXY_SUFFIX = ' Collision Proxy'                                   # (ops_curves.collision_proxy's name: proxies made before 1.2.141 carry no tag)
LIES_NEAR = 0.05                                                    # a vertex within this share of the child's size of the parent's skin lies on it
LIES_SHARE = 0.8                                                    # and a child lies on its parent when this share of its vertices do
LIES_SAMPLE = 400                                                   # vertices read of a big child
_lies = {}                                                          # (child, parent) -> (what it read, the answer)


def made(ob):
    """True for a mesh that is no head: a hair cap (made by Make Hair Cap or Fit Hair Cap, or set as any scene's Hair
    cap), a mesh the add-on made (Hair Shapes curves, built meshes and their previews, a collision proxy, a fitted
    reference), any scene's Reference (Project On Reference: the hairstyle, not the head), or hair; and for any object
    that is not a mesh"""
    if ob is None or ob.type != 'MESH':
        return True
    if 'hs_cap_of' in ob or ob.get('hs_made') or ob.get('hairmesh_type') in OWN_KINDS:
        return True
    if 'hs_section' in ob or 'hs_stage' in ob or ob.name.endswith(PROXY_SUFFIX):
        return True
    for sc in bpy.data.scenes:
        if getattr(sc, 'hs_cap', None) == ob:
            return True
        hm = getattr(sc, 'hairmesh', None)
        if hm is not None and getattr(hm, 'draw_reference', None) == ob:
            return True
    return False


CAP_TIES = ('SURFACE_DEFORM', 'SHRINKWRAP')                         # modifiers whose target is the head a cap lies on (Make and Fit Hair Cap bind one)


def cap_ties(cap):
    """the meshes hair cap `cap` is tied to: its parent, and the targets of its Surface Deform and Shrinkwrap
    modifiers (an armature or an empty is no tie)"""
    ties = []
    for t in (cap.parent, *(getattr(m, 'target', None) for m in cap.modifiers if m.type in CAP_TIES)):
        if t is not None and t.type == 'MESH' and all(t != u for u in ties):
            ties.append(t)
    return ties


def cap_of(cap, head):
    """(ours, Hair from Shapes 1.2.160) whether hair cap `cap` is `head`'s scalp, so roots may go on it. A cap the
    add-on made is tagged `hs_cap_of` with its head's name when made, parented to the head and bound to it (Surface
    Deform); a name changes and can be taken by another object, a tie does not. So: never the head itself; yes when
    the cap is tied to `head` (cap_ties), whatever its tag says (the head renamed); no when it is tied only to other
    meshes and tagged (made for another head, whatever its tag says); else the tag, as up to 1.2.159: untagged (the
    person's own cap, set as the Hair cap) yes, tagged with `head`'s name yes. With no head: untagged only. Reads
    the objects alone: nothing is written, and a cap disabled in viewports is judged the same"""
    if cap is None or (head is not None and cap == head):
        return False
    tag = cap.get('hs_cap_of')
    if head is None:
        return tag is None
    ties = cap_ties(cap)
    if any(t == head for t in ties):
        return True
    if tag is None:
        return True
    return not ties and tag == head.name


def scene_cap(scene, root):
    """the scene's Hair cap (Scene.hs_cap) when it is the scalp of project `root`'s head (cap_of), else None. The head
    is the project's (session.head_object), else the Hair tab's Head (Scene.hs_surface: a project made without
    attaching its head), as ops_curves.hair_head finds it"""
    from . import session
    cap = getattr(scene, 'hs_cap', None)
    if cap is None:
        return None
    head = session.head_object(root)
    if head is None:
        head = getattr(scene, 'hs_surface', None)
        head = head if head is not None and head.type == 'MESH' else None
    return cap if cap_of(cap, head) else None


def head_poll(_owner, ob):
    """the Head field's poll: a mesh that can be a head (made() is False)"""
    return ob is not None and ob.type == 'MESH' and not made(ob)


def lies_on(child, parent):
    """True when mesh `child` lies on mesh `parent`'s skin (a cap, a hat or a scalp on its head): at least LIES_SHARE of
    its vertices (a sample of LIES_SAMPLE) are within LIES_NEAR of the child's size of the parent's surface, both as
    stored (no modifiers), in world space. Kept by what it reads"""
    import numpy as np
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree
    me, pm = child.data, parent.data
    n = len(me.vertices)
    if not n or not len(pm.polygons):
        return False
    key = (tuple(map(tuple, child.matrix_world)), tuple(map(tuple, parent.matrix_world)), n, len(pm.vertices),
           len(pm.polygons), tuple(me.vertices[0].co), tuple(pm.vertices[0].co))
    c = _lies.get((child.name, parent.name))
    if c is not None and c[0] == key:
        return c[1]
    co = np.empty(n * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(n, 3)[::max(1, n // LIES_SAMPLE)]
    M = np.array(child.matrix_world)
    w = co @ M[:3, :3].T + M[:3, 3]
    size = float(np.linalg.norm(w.max(axis=0) - w.min(axis=0)))
    pco = np.empty(len(pm.vertices) * 3)
    pm.vertices.foreach_get('co', pco)
    bvh = BVHTree.FromPolygons([tuple(v) for v in pco.reshape(-1, 3)], [tuple(p.vertices) for p in pm.polygons])
    PW = parent.matrix_world
    try:
        inv = PW.inverted()
    except ValueError:                                              # (a parent scaled to nothing)
        inv = Matrix.Identity(4)
    near = 0
    for p in w:
        q = Vector(p)
        got = bvh.find_nearest(inv @ q)
        if got[0] is not None and ((PW @ got[0]) - q).length <= LIES_NEAR * size:
            near += 1
    out = size > 0 and near >= LIES_SHARE * len(w)
    _lies[(child.name, parent.name)] = (key, out)
    return out


def guess(ob):
    """the head to propose for `ob` (the object pointed at: the active one), or None: `ob` itself when it can be a
    head and does not lie on a mesh it is parented to; else, up its parents, the first mesh that is"""
    seen = set()
    while ob is not None and ob.name not in seen:
        seen.add(ob.name)
        par = ob.parent if ob.parent is not None and ob.parent.type == 'MESH' else None
        if not made(ob):
            if par is not None and not made(par) and lies_on(ob, par):
                ob = par
                continue
            return ob
        ob = par
    return None
