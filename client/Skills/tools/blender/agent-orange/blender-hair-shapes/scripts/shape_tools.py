# SPDX-License-Identifier: GPL-3.0-or-later
"""Hair Shapes from code: the shape tools inside Hair from Shapes (the hairmesh package: HairMesh by Riel, a port of
Stylized HairMesh Creator by catarackta, GPL-3.0-or-later) driven by an agent, the same project a person draws in
with the Hair Shapes tool. Curves run over the head from root to tip, walls stretch between neighbouring curves (a
row of walls is a lock), Convert turns the locks into quad meshes, and strands() grows hair from them.

  project(head, name)                 a Hair Shapes project in the scene, `head` the surface the hair is drawn on
  group(name, parent=None)            a group: what converts to one mesh (a section of the hair)
  curve(group, points)                a curve from root to tip through world points (on or just off the head)
  walls(curves, closed, segs, bulge)  walls between neighbouring curves, in order; closed: a volume lock
  convert(groups=None)                the ticked groups (or these) converted to quad meshes and confirmed
  strands(groups=None, **hair_args)   hair() on each converted group: live, it follows every conversion
  mirror(group, on=True, axis='x')    the group's symmetry: its curves and walls mirrored across the head
  with batch(): ...                   many curves and walls, saved once at the end (one by one gets slower each call)

Everything goes through the registered shape tools (their own operators and core), so the project stays the one the
Hair Shapes tool and its menus show; a person can carry on by hand where the agent left off."""
import contextlib
import sys

import bpy
from mathutils import Vector

SECTION_KEY = "hs_hairmesh_group"                                   # on a strands section: "<root name>/<group id>"


def tools():
    """The registered shape-tools package (hairmesh), registering the one next to this file when none is."""
    cls = getattr(bpy.types, "HAIRMESH_OT_new_project", None)
    if cls is not None:
        return sys.modules[cls.__module__.rsplit(".blender", 1)[0]]
    try:
        from . import hairmesh as pkg                               # inside the add-on
    except ImportError:
        import os
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        import hairmesh as pkg
    pkg.register()
    return pkg


def _mods():
    pkg = tools()
    name = pkg.__name__
    import importlib
    get = lambda m: importlib.import_module(f"{name}.{m}")
    return pkg, get


def _current():
    _pkg, get = _mods()
    root, P, sel = get("blender.select").current(bpy.context)
    if root is None:
        raise RuntimeError("no Hair Shapes project in this scene: call project(head) first")
    return root, P


_batch = [0]


def _commit(root, P):
    if _batch[0]:
        return                                                      # inside batch(): saved once at its end
    _pkg, get = _mods()
    get("blender.select").commit(bpy.context, root, P, full=True)


@contextlib.contextmanager
def batch():
    """Many groups, curves and walls in one go: the project is saved and redrawn once at the end, not after every call.
    Every save writes and redraws the whole project, so each call was slower than the last: 330 curves and their walls
    took over nine minutes one by one. Convert after the batch.
        with st.batch():
            for pts in curves: ids.append(st.curve(g, pts))
            st.walls(ids)"""
    _batch[0] += 1
    try:
        yield
    finally:
        _batch[0] -= 1
        if not _batch[0]:
            root, P = _current()
            _commit(root, P)


def project(head, name="hair-project"):
    """A new Hair Shapes project in this scene with `head` (a mesh object) as the surface the hair is drawn on.
    Returns the project's root Empty."""
    tools()
    vl = bpy.context.view_layer
    for o in vl.objects:
        o.select_set(False)
    head.select_set(True)
    vl.objects.active = head
    r = bpy.ops.hairmesh.new_project(name=name, use_head=True)
    if r != {"FINISHED"}:
        raise RuntimeError(f"New Project: {r}")
    root, _P = _current()
    return root


def group(name, parent=None):
    """A group (converts to one mesh; ticked for conversion). parent: a group id or name for a sub-group. Returns its id."""
    _pkg, get = _mods()
    root, P = _current()
    if isinstance(parent, str):
        parent = _group_id(P, parent)
    g = get("core.groups").createGroup(P, parent, name)
    _commit(root, P)
    return g.id


def _group_id(P, g):
    if isinstance(g, int):
        return g
    for it in P.items.values():
        if it.type == "group" and it.name == g:
            return it.id
    raise KeyError(f"no group {g!r}")


def curve(grp, points, round=None, smoothing=None):
    """A curve through world `points`, root first, in group `grp` (id or name), with the look new curves get
    (Roundness 60%, Smoothing 50%; set round / smoothing 0..1 to change it). Returns its id."""
    _pkg, get = _mods()
    edit, coords, V3 = get("core.edit"), get("blender.coords"), get("core.vec3").V3
    root, P = _current()
    c = edit.newCurveLook(edit.makeCurve(P, _group_id(P, grp)))
    if round is not None:
        c.round = round
    if smoothing is not None:
        c.fair = smoothing
    inv = root.matrix_world.inverted()
    for p in points:
        q = inv @ Vector(p)
        c.anchors.append(edit.newAnchor(P, V3(*coords.from_blender(*q))))
    get("core.curves").rebuild_dirty(P)
    _commit(root, P)
    return c.id


def walls(curves, closed=False, segs=3, bulge=0.15, flip=False):
    """Walls between neighbouring curves (ids, in order across the lock): a row of walls is a lock. closed also joins
    the last back to the first, a lock with volume (3+ curves). segs: quads across each wall; bulge: how far it bows
    out, as a share of its width (0 flat). Returns the wall ids."""
    _pkg, get = _mods()
    root, P = _current()
    cs = [P.items[c] for c in curves]
    get("core.curves").rebuild_dirty(P)
    made, msg = get("core.walls").createSurfaces(P, cs, closed)
    if not made:
        raise RuntimeError(msg or "no walls made")
    for s in made:
        s.p.update({"segs": segs, "bulge": bulge, "flip": flip})
        s.dirty = True
    _commit(root, P)
    return [s.id for s in made]


def mirror(grp, on=True, axis="x"):
    """The group's symmetry (the original's Symmetry): its curves and walls are mirrored across the head's middle
    when converted."""
    _pkg, get = _mods()
    root, P = _current()
    get("core.groups").setSym(P, P.items[_group_id(P, grp)], on, axis)
    _commit(root, P)


def convert(groups=None):
    """Converts the ticked groups (or only `groups`, ids or names) to quad meshes and confirms them. Returns the
    converted mesh objects."""
    _pkg, get = _mods()
    root, P = _current()
    ticked = None
    if groups is not None:
        GR = get("core.groups")
        ids = [_group_id(P, g) for g in groups]
        ticked = list(P.settings.convChecked)                       # (put back after: the user's own ticks of the list)
        GR.tickAll(P, False)
        for g in ids:
            GR.tickGroup(P, P.items[g], True)
        _commit(root, P)
    with bpy.context.temp_override(active_object=root, object=root):
        r = bpy.ops.hairmesh.convert()
        if r != {"FINISHED"}:
            raise RuntimeError(f"Convert: {r}")
        bpy.ops.hairmesh.confirm_conversion()
    if ticked is not None:
        root, P = _current()
        P.settings.convChecked[:] = [i for i in ticked if i in P.items]
        _commit(root, P)
    return [o for o in bpy.data.objects if o.get("hairmesh_type") == "mesh" and o.get("hairmesh_root") == root.name]


def sections(root=None):
    """One strands section per converted group: a collection (not in the scene, so nothing draws twice) holding the
    group's meshes; the shape tools keep it filled as they convert. Returns {group name: collection}."""
    if root is None:
        root, _P = _current()
    out = {}
    for ob in [o for o in bpy.data.objects if o.get("hairmesh_type") == "mesh" and o.get("hairmesh_root") == root.name]:
        gid, gname = ob.get("hairmesh_group_id", -1), ob.get("hairmesh_group") or "Hair"
        coll = section(root.name, gid, gname)
        if ob.name not in coll.objects:
            coll.objects.link(ob)
        out[gname] = coll
    return out


def section(root_name, gid, gname):
    """The strands section of a group, made when missing."""
    key = f"{root_name}/{gid}"
    coll = next((c for c in bpy.data.collections if c.get(SECTION_KEY) == key), None)
    if coll is None:
        coll = bpy.data.collections.new(f"Strands {gname}")
        coll[SECTION_KEY] = key
    return coll


def _loops(root, P):
    """a mesh converted before 1.2.2 has no loops along its lock (hs_row, roots.py), so its strands would fall back to
    hops from the root: it gets them now, as a conversion gives them"""
    _pkg, get = _mods()
    roots = get("blender.roots")
    for ob in bpy.data.objects:
        if ob.get("hairmesh_type") != "mesh" or ob.get("hairmesh_root") != root.name or ob.data is None:
            continue
        m = P.items.get(ob.get("hairmesh_id"))
        if m is not None and roots.ROW not in ob.data.attributes:
            ob["hs_roots"] = roots.mark(ob.data, root, P, m)


# strays() keeps 7% of the guides of a mesh with 150+ guides (hair cards: one per lengthwise edge); a converted
# Hair Shapes mesh gives one per wall column, so that left 10-30 loose hairs per section, which never showed
# (a hime wig, 2026-12-08). Half of them, four each, reads as the flyaways of a real head of hair.
STRAYS = {"share": 0.5, "amount": 4}


def strands(groups=None, material=None, parent=None, cap=None, layers=True, density=1, strays=False, **hair_args):
    """hair() on each converted group (or the groups named), from its section: live, so it follows every
    conversion of the group. The meshes are rooted at their walls' first row. Defaults: the wandering layers, one
    density level. strays: also a "Strays <group>" object of loose hairs per group (hair_shapes.strays(); True,
    or a dict of its settings over STRAYS). clumps= (in hair_args) gathers the strands into real clumps; thin= cuts
    each strand (and with clumps each clump) to its own length, so the ends fade out (hair_shapes.thin_tips()).
    Returns {group name: hair object}; a group that already has strands keeps them. A group's meshes leave the render
    once it has strands (they stay in the viewport, the strands' source)."""
    try:
        from . import hair_shapes as hs
    except ImportError:
        import hair_shapes as hs
    root, P = _current()
    _loops(root, P)
    out = {}
    for gname, coll in sections(root).items():
        if groups is not None and gname not in groups:
            continue
        name = f"Hair {gname}"
        ob = bpy.data.objects.get(name)
        if ob is None or ob.get("hs_section") != coll.name:
            ob = hs.hair(name, collection=coll.name, material=material, parent=parent, cap=cap, layers=layers,
                         density=density, **hair_args)
            ob["hs_section"] = coll.name
        out[gname] = ob
        for src in coll.objects:                                    # (1.2.18: the strands are what renders now; the mesh
            if src.get("hairmesh_type") == "mesh" and not src.hide_render:   # they grow from stays in the viewport only)
                src.hide_render = True
        if strays and bpy.data.objects.get(f"Strays {gname}") is None:
            # the strays curl like the hair, or a little (straight hair's flyaways) when it doesn't curl
            kw = {**STRAYS, "strand_radius": hair_args.get("strand_radius", 0.00005),
                  "curl": max(hair_args.get("curl", 0.0), 0.0015), **(strays if isinstance(strays, dict) else {})}
            hs.strays(f"Strays {gname}", collection=coll.name, material=material, parent=parent, cap=cap, **kw)
    return out
