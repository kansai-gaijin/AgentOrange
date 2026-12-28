"""Hair from Shapes (GPL-3.0-or-later): block a hairstyle out as hair locks (curves with a radius per point, or meshes
with a creased root edge), check the blockout, then turn it into strand hair with Geometry Nodes.

Blockout (all in one collection, HairShapes by default):
  lock(name, points, radii)          a lock: a curve from root to tip, thick where the radius is
  braid(name, points, width, ...)    three locks woven along a path, plus an optional loose tail
  bun(name, base, axis, radius, ...) a bun: a braid (plaits facing out) or a twisted rope wound round a ball (bun_path: its path)
  bun_shape(name, preset or mesh, base, axis, scalp=...)  a bun as a shape you model: a preset mesh (Ball, Funnel,
                                     Donut, Chignon, Top knot) or your own, its root found live (the open edge nearest
                                     the scalp; Flip, mark_root, an Opening for a closed mesh, Swirl); hair() grows over it
  cover(shape, "BRAID" or "ROPE")    a braid or a rope wound round any bun shape (Smooth: none), as bun() round its
                                     ball; bun_braid.gather(shape): its gather point on the scalp, where its hair goes in
  scalp_braid(name, curve or points, cap, preset)  a braid lying on the scalp that takes hair in as it goes (a
                                     cornrow, a French or Dutch braid): the weave and a pick-up sheet a side, roots
                                     only on the cap; scalp_braids.around() winds one round a point (a crown)
  braid_live(name, curve, width, ...)  braid() kept live on your own curve (the AO Braid Weave modifier): move its
                                     points and the braid, its tail and its hair follow
  make_editable(section)             an old bun or braid (static strands from bun() / braid(), the Bun and Braid
                                     buttons) turned into today's shapes: a live braid on its rebuilt path, or a Ball
                                     bun shape with its Braid or Rope covering; its hair kept (old_sections.py)
  scalp_ring / scalp_spiral(cap, centre, ...)   paths round a centre over the scalp, for crown braids
  on_surface(points, surface, lift)  pulls points onto a surface (a scalp) and lifts them off it
  tie(name, center, axis, radius)    an elastic: a small torus
  strip(name, ...)                   a mesh strip with its root edge creased, for mesh-made hair
  cards_to_sections(objects)         hair cards from a card app: roots creased, a section each; a re-import
                                     replaces the old cards' mesh so the hair and its settings stay
  flip_card_roots(ob)                swaps root and tip on every card of an object (UVs running the other way)
  stack(order, surface)              layers the sections, each lifted clear of those under it
  preview(collection, on)            shows the locks as tubes for blockout renders; off before hair()
Hair:
  hair(name, collection, ...)        the strands: guides from every lock, then children, clumps,
                                     tapered tips, frizz and noise, each a live modifier
  strays(name, collection, ...)      a sparse second layer of loose hairs that leave the flow
  baby_hair(name, surface, hairline_points, ...)   short fine hairs along a hairline
  scalp_hairline(scalp)              a fitted scalp's hairline (its longest open edge), for baby_hair
  thin_tips(hair, amount, bias)      point-cut tips: random lengths, most near full, to soften a blunt edge
                                     (hair(thin=...) adds it too)
  tip_fade(hair, fade)               each strand eases to a point over the last `fade` share of its length
                                     (hair(fade=...))
  taper_roots(hair, length, root, variation, stagger)  a soft hairline: each strand eases in from its root, the
                                     starts staggered (hair(root_taper=...)); root_taper_points(hair) says how
                                     many points the taper covers
  big_clumps(hair, size, factor, shape)  clumps of many strands about `size` across; shape over 0.5 gathers them
                                     only over the strands' last part (thin_tips clump_amount: per-clump lengths)
  hair_material(name, colours, gradient, by_clump, ...)   Principled Hair: each strand (or clump) takes one of
                                     the strand colours, a root-to-tip gradient lies over it (on a tip_share of
                                     the strands, staggered), plus an EEVEE output; the Hair Material panel edits it
  use_material(hair, mat) / hair_material_of(hair)   a hair object's material: Shapes to Hair sets it inside the
                                     modifier stack, over the material slot, so set it with use_material
  strays_of(hair) / strays_follow(hair)   a hair object's strays, and its material put on them (1.2.158)
  strays_bare(objs)                  hair with a material whose strays have none (they render white-grey)
  make_controllable(mat)             an older hair material rebuilt in place as a hair_material(), same look
  update_hair_material(mat)          a hair_material() from before 1.2.27 rebuilt with the newer settings, same look
  update_keep_out(hair)              update existing Keep Out Of Head modifiers, keeping their inputs
  current_group(name, version=...)   this file's up-to-date add-on node group: the name or name.001 (1.2.166: an
                                     older one keeps its name; new_group() builds the new one beside it)
  eevee_branch(mat)                  gives an existing hair material its EEVEE output (EEVEE can't draw hair BSDFs)
Make the shapes (shape_tools.py, as hs.shapes; the Hair Shapes tool, HairMesh by Riel, does the same by hand):
  shapes.project(head)               a Hair Shapes project on the head
  shapes.group(name) / curve(group, points) / walls(curves, closed, segs, bulge) / mirror(group)
                                     curves over the head root to tip, walls between them: a row of walls is a lock
  shapes.convert() / strands(...)    the locks to quad meshes, then live hair() on every converted group
Match the references (hair_match.py):
  ref_camera(ref, head, az)          a camera fitted to a reference picture of this head, from the bare head
  measure(cam)                       the reference's hair in metres: edges, bang line, hairline, lowest points
  sections(cam, groups, out)         each section in its own colour beside the reference: which lies over which
  compare(cam, hair, out, render)    measures the hair or blockout against that reference, in millimetres
Check:
  look(cams, out, cap=cap)           the blockout as hair beside each reference: judge this, not the tubes
  coverage(cap, hair)                bare scalp: its share, each patch and where; the cap coloured red there (name=None: not coloured)
  report(hair_objects, surface)      guide and strand counts, root gaps, length range, strands inside the head,
                                     roots off the cap, strands backwards along their own lock (None: untested)
  strand_counts(hair_objects)        the strands each object renders (guides x children), without evaluating them
  render_density(hair_objects)       a with-block for a viewport picture with all the children, under max_strands
Hand it over:
  bake_guides(hair, head)            guides as real curves to comb; children, clumps and frizz stay live
  bake(hair, head)                   plain brushable strands; the source is kept, hidden
  unbake(baked)                      back to the source, to edit and bake again
  attach(curves, head) / follow(curves)   root UVs on the head; follow it as it deforms (cut-scenes)
  game_budget(objects, strands)      fewer, wider strands for a game (50,000: MetaHuman LOD0), still live
  hairline(head)                     a human hairline found from the head (its ears), for the cap
  hair_cap(head, hairline)           the scalp all hair grows from; make it first. Never rendered: strands must cover
  fit_cap(cap, head, from_head)      a cap made for another head (a MetaHuman groom scalp) lined up and shrinkwrapped on
  use_cap(cap, head)                 hair grown before the cap (or a cap made again) roots on it
  to_cap(cap, locks)                 every lock rooted on the cap (strays routed back along their lock)
  export_groom(objects, path)        an Alembic groom to Epic's schema: group ids, root UVs, guides, in cm
  (this folder is also the "Hair from Shapes" Blender extension: the same, as sidebar buttons)
Render:
  gpu(scene)                         Cycles on one GPU backend (OptiX first), so heavy hair fits in memory
  eevee_hair_settings(scene)         EEVEE: cylinder curves, raytracing, every hair material's EEVEE output

Usage (Blender 5.3):  blender -b f.blend -P hair_shapes.py -- --selftest out_dir
Or import it in your own script: sys.path.insert(0, <this folder>); import hair_shapes as hs
"""
import math
import os
import random
import re
import sys
from contextlib import contextmanager

import bpy
import numpy as np
from mathutils import Quaternion, Vector
from mathutils import noise as mnoise
from mathutils.bvhtree import BVHTree

try:  # inside the add-on (a package)
    from .hair_match import compare, measure, ref_camera, sections  # noqa: F401  (hs.ref_camera, hs.measure, ...)
    from .hair_match import _flat, _load, _save
    from . import shape_tools as shapes  # noqa: F401  (hs.shapes: the Hair Shapes tools from code)
    from . import bun_braid  # noqa: F401  (hs.bun_braid: buns as shapes, live braids)
    from .bun_braid import BUN_SHAPE, bun_shape, bun_shape_group, mark_root, preset_mesh  # noqa: F401
    from .bun_braid import BRAID_WEAVE, braid_live, braid_weave_group, weave_modifier  # noqa: F401
    from .bun_braid import cover  # noqa: F401
    from . import scalp_braids  # noqa: F401  (hs.scalp_braids: cornrows, French and Dutch braids)
    from .scalp_braids import scalp_braid  # noqa: F401
    from . import old_sections  # noqa: F401  (hs.old_sections: old buns and braids made editable)
    from .old_sections import make_editable  # noqa: F401
except ImportError:  # imported or run as a plain script
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from hair_match import compare, measure, ref_camera, sections  # noqa: E402,F401
    from hair_match import _flat, _load, _save  # noqa: E402
    import shape_tools as shapes  # noqa: E402,F401
    import bun_braid  # noqa: E402,F401
    from bun_braid import BUN_SHAPE, bun_shape, bun_shape_group, mark_root, preset_mesh  # noqa: E402,F401
    from bun_braid import BRAID_WEAVE, braid_live, braid_weave_group, weave_modifier  # noqa: E402,F401
    from bun_braid import cover  # noqa: E402,F401
    import scalp_braids  # noqa: E402,F401
    from scalp_braids import scalp_braid  # noqa: E402,F401
    import old_sections  # noqa: E402,F401
    from old_sections import make_editable  # noqa: E402,F401

SHAPES = "HairShapes"
# The add-on's node groups by their names: `base` itself, or `base` with Blender's number (base.001), which a group
# gets when it is made while an older one holds the name, or when it comes in with hair appended from another file.
_NUMBERED = re.compile(r"\.\d{3,}")


def is_group(ng, base):
    """`ng` (a node group) carries the add-on's name `base`: exactly, or with Blender's number after it (base.001).
    An older group kept under a name like "base (v4)" (up to 1.2.165) does not."""
    name = getattr(ng, "name", "")
    return name == base or (name.startswith(base) and _NUMBERED.fullmatch(name[len(base):]) is not None)


def current_group(base, tree_type="GeometryNodeTree", version=None, missing=1, test=None):
    """This file's up-to-date add-on node group `base`, or None: one of this file's own (not linked) `tree_type` groups
    named `base` or `base.001` and so on, whose hs_version (`missing` when it has none) is at least `version`, or
    that passes `test(group)`. `base` itself first, then the lowest number.
    Up to 1.2.165 a group was found by its exact name alone: when the group under that name was older, it was renamed
    "base (vN)" and a new one built under the name. Every modifier of the older hair in the file then showed the new
    name on its old group, scripts and add-ons that found the group by name got the new one, and a file with an
    older groom and a newer project needed hand work to sort out. Now an older group keeps its name and its contents,
    and new_group() builds the new one beside it."""
    found = []
    for ng in bpy.data.node_groups:
        if ng.bl_idname != tree_type or ng.library is not None or not is_group(ng, base):
            continue
        if test(ng) if test is not None else ng.get("hs_version", missing) >= version:
            found.append(ng)
    found.sort(key=lambda ng: (ng.name != base, len(ng.name), ng.name))
    return found[0] if found else None


def new_group(base, tree_type="GeometryNodeTree", version=None):
    """A new, empty add-on node group `base`. An older one keeps its name, contents and modifiers: when it holds
    `base`, Blender names the new one base.001 (current_group() finds it by that)."""
    ng = bpy.data.node_groups.new(base, tree_type)
    if version is not None:
        ng["hs_version"] = version
    return ng


CORE = "AO Shapes to Hair"
CORE_VERSION = 5  # 2: mesh shapes rooted by crease or UV seam, smoothed and made denser; 3: one whole strand per root;
#                   4: each guide's hs_streak (its index), which children made from it keep; 5: Even Roots
EVEN = "AO Even Roots"
ISLAND_GAP = 10.0  # m: Even Roots looks guides up island by island, each island this far above the last
EVEN_VERSION = 3  # 3: a root edge pairs only the guides of its own mesh island
STREAK_ATTR = "hs_streak"  # strands made together (a guide and its children, or a Strand Layers first-layer copy and its
#                            copies): the hair material's Streaks give them one colour
ASSETS = ("Duplicate Hair Curves", "Clump Hair Curves", "Trim Hair Curves", "Frizz Hair Curves", "Hair Curves Noise",
          "Curl Hair Curves", "Set Hair Curve Profile")


# ---------------------------------------------------------------- blockout

def project_collection(scene=None):
    """The collection of the Hair Shapes project new sections go under (1.2.129): the add-on's Project
    (Scene.hs_shapes) when it is a project's, else the only project in the scene; None without one, or with
    several and none picked. A project's collection is "Hair Shapes: <name>", tagged hairmesh_root."""
    scene = scene or bpy.context.scene

    def ours(c):
        root = bpy.data.objects.get(c.get("hairmesh_root") or "")
        return root is not None and root.get("hairmesh_text") and root.name in scene.objects

    picked = getattr(scene, "hs_shapes", None)
    if picked is not None and picked.get("hairmesh_root") and picked in scene.collection.children_recursive:
        return picked
    found = [c for c in scene.collection.children_recursive if c.get("hairmesh_root") and ours(c)]
    return found[0] if len(found) == 1 else None


def _shapes_parent(name):
    """Where a new collection `name` goes: HairShapes (SHAPES) under the scene's Hair Shapes project when there is one
    (1.2.129), anything else, and HairShapes without a project, at the top of the scene as before."""
    if name == SHAPES:
        return project_collection() or bpy.context.scene.collection
    return bpy.context.scene.collection


def _collection(name):
    """The collection `name`, made when missing (see _shapes_parent for where). One that exists stays where it is: it
    is found by name wherever it sits."""
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        _shapes_parent(name).children.link(coll)
    return coll


def _smooth(points, count):
    """A Catmull-Rom spline through the points, resampled to count points evenly by length."""
    pts = [Vector(p) for p in points]
    if len(pts) < 2:
        raise ValueError("a lock needs at least two points")
    dense = []
    ext = [pts[0] * 2 - pts[1]] + pts + [pts[-1] * 2 - pts[-2]]
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for s in range(16):
            t = s / 16
            dense.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    dense.append(pts[-1])
    cum = [0.0]
    for a, b in zip(dense, dense[1:]):
        cum.append(cum[-1] + (b - a).length)
    out, j = [], 0
    for k in range(count):
        target = cum[-1] * k / (count - 1)
        while j < len(cum) - 2 and cum[j + 1] < target:
            j += 1
        seg = cum[j + 1] - cum[j] or 1.0
        out.append(dense[j].lerp(dense[j + 1], (target - cum[j]) / seg))
    return out


def _radii(radii, count):
    """Radius per point: one number, (root, tip), (root, mid, tip) or a list, spread over count points."""
    if isinstance(radii, (int, float)):
        return [float(radii)] * count
    r = list(radii)
    if len(r) == count:
        return r
    out = []
    for k in range(count):
        x = k / (count - 1) * (len(r) - 1)
        i = min(int(x), len(r) - 2)
        f = x - i
        out.append(r[i] * (1 - f) + r[i + 1] * f)
    return out


def lock(name, points, radii=(0.006, 0.004, 0.0008), resolution=24, collection=SHAPES):
    """One lock of hair: points from the root (on or just inside the scalp) to the tip, smoothed and
    resampled to `resolution` points. radii sets its thickness: one value, (root, tip), (root, mid,
    tip) or one per point. Its strands fill this tube. Returns the curve object."""
    pts = _smooth(points, resolution)
    rad = _radii(radii, resolution)
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, co, r in zip(sp.points, pts, rad):
        p.co = (co.x, co.y, co.z, 1.0)
        p.radius = r
    ob = bpy.data.objects.new(name, cu)
    _collection(collection).objects.link(ob)
    return ob


def _frame(path, i, up):
    """(tangent, side, depth) at path[i]. up: a vector, or a function of the point giving one there (a braid round a
    bun or a crown, whose face turns with the surface)"""
    n = len(path)
    tan = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
    side = tan.cross(Vector(up(path[i]) if callable(up) else up))
    if side.length < 1e-6:
        side = tan.cross(Vector((1, 0, 0)))
    side.normalize()
    return tan, side, side.cross(tan).normalized()


def _nearest_on(ob, p):
    """The nearest point on a mesh object to p, in world space. The object can be hidden (a cap mostly is): one
    that was hidden when the file opened has no evaluated mesh and an identity matrix_world (pick.nearest_on())."""
    pick = shapes._mods()[1]("blender.pick")
    mw = pick.reference_matrix(ob)
    ok, loc, _n, _i = pick.nearest_on(ob, mw.inverted() @ Vector(p))
    return mw @ loc if ok else Vector(p)


def braid(name, points, width=0.012, turns=4.0, strand_radius=0.40, tail=None, tail_flare=1.6, tail_stagger=0.12,
          tail_locks=0, resolution=96, collection=SHAPES, up=(0, 0, 1), seed=0, root=None, depth=0.45, rope=0):
    """A three-strand braid along `points` (start at the tie or root, end at the bottom elastic), or a twisted rope.
    - width: across the weave. One number, or (top, bottom) for a braid that narrows towards the
      end as real ones do. The plaits shrink with it: the weave runs faster where it's narrower.
    - turns: full weave cycles. One cycle per 5 widths of length reads as a plait; per 8 the plaits
      stretch into a twisted rope.
    - strand_radius: each strand's radius as a share of the width there. depth: how far the strands
      pass over and under each other, the same way. The defaults (0.40, 0.45) are fat strands pressed
      into each other, as in a real braid or a sculpted one: the creases are where they meet, and every
      crossing is plainly over and under. Thin strands that never touch (0.235) read as cords tied in a
      knot, with gaps; a shallow weave (depth 0.22) merges the crossings into a rope.
      The braid is then 1.8 widths across and its plaits stand 0.85 widths off its path each side.
    - rope: 2 or more twists that many strands round each other instead of plaiting them: a rope braid, or the rope a
      twisted bun is wound from. Each strand circles the path `turns` times (negative: the other way round, a mirror
      image), half the width off it across and `depth` x width off it front to back (0.5: round; less: a rope
      pressed flat). With strand_radius 0.5 each strand presses into its neighbours and fills the middle, so the
      strands read as one rope, its hair running round it on the slant.
    - up: the braid's flat face looks along up x path, so point up across the plait's face. A function of the
      point gives an up for each point: a braid wound round a bun or a crown keeps its face to the outside
      (bun() passes the ball's outward direction).
    - tail: points for the loose tail below the bottom elastic, starting at the braid's end. Each
      strand carries on into it, as in a real braid: gathered at the elastic, fanning to
      tail_flare x the bottom width, then closing to a tapered brush. tail_stagger: each strand's
      share ends at its own length (0..1 of the tail), so the tip isn't one cut. tail_locks: extra
      thin locks in the tail, each its own length and lean, for an uneven, natural tip.
    - root: the hair cap. Hair only grows from the scalp, so each strand then starts on the cap, under
      the hair gathered into the tie, and runs to the tie; the tail locks start there too and run down
      inside the braid to the elastic.
    Returns the strand objects (the three strands, then any tail locks)."""
    rnd = random.Random(seed)
    cap = _ob(root) if root is not None else None
    start = _nearest_on(cap, points[0]) if cap is not None else None
    w0, w1 = (width, width) if isinstance(width, (int, float)) else (float(width[0]), float(width[-1]))
    wid = lambda t: w0 + (w1 - w0) * t ** 0.85
    path = _smooth(points, resolution)
    tpath = _smooth(tail, 40) if tail else []
    # weave phase by 1/width, so a narrowing braid gets shorter plaits towards the bottom
    inv = [1.0 / wid(i / (resolution - 1)) for i in range(resolution)]
    cum = [0.0]
    for a, b in zip(inv, inv[1:]):
        cum.append(cum[-1] + (a + b) / 2)
    n = rope or 3
    obs = []
    for k in range(n):
        pts, rad = [], []
        for i, c in enumerate(path):
            t = i / (resolution - 1)
            w = wid(t)
            _tan, side, dvec = _frame(path, i, up)
            th = 2 * math.pi * turns * cum[i] / cum[-1] + 2 * math.pi * k / n
            if rope:  # a twist: each strand circles the path
                off = side * (0.5 * w * math.cos(th)) + dvec * (depth * w * math.sin(th))
            else:  # the classic plait: side to side once per cycle, front to back twice, so strands pass over and under
                off = side * (0.5 * w * math.sin(th)) + dvec * (depth * w * math.sin(2 * th))
            ease = min(1.0, t / 0.04, ((1 - t) / 0.05 if tail else 1.0))  # gathered at the tie and at the elastic
            pts.append(c + off * ease)
            rad.append(strand_radius * w * (0.75 + 0.25 * ease))
        if tpath:
            sr = strand_radius * w1
            stop = 1.0 - tail_stagger * k * rnd.uniform(0.8, 1.0)
            a = 2 * math.pi * k / n + 0.6
            for j in range(1, len(tpath)):  # the tail: each strand a third of it, flaring, then closing to a point
                u = j / (len(tpath) - 1)
                if u > stop:
                    break
                v = u / stop
                _tan, side, dvec = _frame(tpath, j, up)
                spread = w1 * 0.5 * tail_flare * math.sin(math.pi * min(1.0, v * 2.2) * 0.5) * (1 - 0.7 * v * v)
                pts.append(tpath[j] + (side * math.cos(a) + dvec * math.sin(a)) * spread * 0.6)
                rad.append((sr * 0.75 + sr * 0.9 * math.sin(math.pi * min(v * 2.4, 1.0) * 0.5)) * (1 - v) ** 0.8 + 0.0006)
        if start is not None:  # from the scalp, under the gathered hair, to the tie
            _tan, side, _d = _frame(path, 0, up)
            r0 = strand_radius * w0 * 0.75
            pts = [start - (start - path[0]).normalized() * 0.0015 + side * (w0 * 0.25 * (k - (n - 1) / 2)),
                   start.lerp(path[0], 0.5)] + pts
            rad = [r0 * 0.8, r0] + rad
        obs.append(lock(f"{name}_strand{k}", pts, rad, resolution=len(pts), collection=collection))
    for m in range(tail_locks if tpath else 0):  # thin extra locks from inside the elastic
        ln = rnd.uniform(0.5, 1.05)
        a = 2 * math.pi * (m + rnd.uniform(-0.3, 0.3)) / tail_locks
        lean = w1 * rnd.uniform(0.3, 0.9)
        pts = []
        for j in range(0, len(tpath), 4):
            u = j / (len(tpath) - 1)
            if u > ln:
                break
            _tan, side, dvec = _frame(tpath, j, up)
            pts.append(tpath[j] + (side * math.cos(a) + dvec * math.sin(a)) * lean * math.sin(math.pi * min(1.0, u * 1.5) * 0.5))
        if len(pts) < 2:
            continue
        tip = (w1 * 0.17, w1 * 0.3 * rnd.uniform(0.7, 1.1), 0.0005)
        if start is None:
            obs.append(lock(f"{name}_tail{m}", pts, tip, resolution=24, collection=collection))
            continue
        # from the scalp, thin, down the middle of the braid (hidden in it), out through the elastic
        inside = [start - (start - path[0]).normalized() * 0.0015] + path[::max(1, resolution // 12)] + [path[-1]]
        r_in = [0.0008] * len(inside)
        r_out = _radii(tip, len(pts))
        obs.append(lock(f"{name}_tail{m}", inside + pts[1:], r_in + r_out[1:], resolution=len(inside) + len(pts) + 8,
                        collection=collection))
    return obs


def bun_path(base, axis, radius=0.0285, turns=2.4, lift=0.0085, start=0.0, low=160.0, high=10.0, squash=0.79,
             points_per_turn=40, clockwise=False, tuck=0.0):
    """The path of a braid wound into a round bun: a spiral over a ball standing on the head, from round its base
    up to its top. base: the middle of the bun's footprint on the scalp; axis: the way the bun stands out from the
    head; radius: the ball's, across; squash: its depth along the axis as a share of that (real buns are wider
    than deep: a measured braided bun was 0.6); lift: the gap between the scalp and the ball (the hair gathered
    under it). The spiral runs from `low` degrees off the axis (past the ball's equator, against the head) to
    `high` (near the top) in `turns` turns, starting `start` degrees round the axis from its lowest side (0:
    under the ball, towards the neck), so two buns with the same start and opposite `clockwise` are mirror
    images. Give it turns enough that each is about the braid's width, and they lie edge to edge with no gaps.
    The braid's plaits stand about half its width off the path, so the bun's outside is that much bigger.
    tuck: past the top, the end turns in and dives this far under the top along the axis, so the braid's end
    is hidden inside the bun (as it's pinned in a real one) instead of showing a cut end on top.
    Returns (points, the ball's centre)."""
    a = Vector(axis).normalized()
    c = Vector(base) + a * (lift + radius * squash)
    u = Vector((0.0, 0.0, -1.0))
    u = u - a * u.dot(a)
    u = u.normalized() if u.length > 1e-4 else a.orthogonal().normalized()
    v = a.cross(u).normalized()
    if clockwise:
        v = -v
    count = max(2, int(points_per_turn * turns) + 1)
    out = []
    for k in range(count):
        t = k / (count - 1)
        th = math.radians(start) + 2 * math.pi * turns * t
        ph = math.radians(low + (high - low) * t)
        out.append(c + (u * math.cos(th) + v * math.sin(th)) * (radius * math.sin(ph)) + a * (radius * squash * math.cos(ph)))
    # it starts where the hair is gathered, in the middle of the footprint, and runs out under the ball to the
    # first turn: hidden by the coils, so the braid's roots don't stick out of the scalp beside the bun
    tie = Vector(base) + a * (lift * 0.5)
    lead = [tie.lerp(out[0], f) - a * (math.sin(math.pi * f) * lift * 0.3) for f in (0.0, 0.35, 0.7)]
    if tuck > 0:
        end, top = out[-1], c + a * (radius * squash)
        dest = c + a * max(0.0, radius * squash - tuck)
        # on round over the top towards the axis, then down into the ball
        out += [end.lerp(top, 0.5) + a * (radius * 0.04), top.lerp(dest, 0.35), top.lerp(dest, 0.7), dest]
    return lead + out, c


def bun(name, base, axis, radius=0.030, turns=None, width=(0.022, 0.0165), weave=None, lift=0.0085, start=0.0,
        low=160.0, high=15.0, squash=0.75, strand_radius=None, depth=None, plait=None, clockwise=False,
        collection=SHAPES, root=None, seed=0, tuck=None, press=None, rope=0, gather=None, gather_width=None,
        gather_locks=7, head=None):
    """A bun: a three-strand braid wound into a ball (bun_path()), its plaits lying flat on the ball and facing out
    all the way round, or a twisted rope (`rope`). A fat braid wound about twice round reads like a real bun (a sculpted
    reference's plaits were 2.5-3 cm long); a thin one wound many times reads as knitting.
    weave: the braid's weave cycles (default: one per `plait` widths of its length; see braid() for
    strand_radius and depth). A bun's plaits are long, stretched round the coil: per 6.5 widths they matched a
    sculpted bun's; per 5 they came out as short round lumps (grapes, from a few steps away), per 8 the coil
    starts to read as rope. turns: round the ball; by default as many as fit with the coils `press` x the
    braid's width apart (they press into each other, as the strands do).
    The bun's outside is (depth + strand_radius) x width outside the ball: radius 3 cm and width 2.2 cm make
    a bun about 8 cm across.
    root: the hair cap, so the braid's strands start on the scalp under the bun. The hair that goes into the bun
    should end under it (its footprint, `lift` off the scalp). tuck: see bun_path(); by default the end dives
    just deeper than the braid stands off its path, so it's hidden.
    rope: a number of strands makes it a twisted bun: they're twisted into a rope (braid()'s rope) wound round the
    ball the same way, so the hair runs round the coil on the slant and swirls into the bun's middle. Four strands
    read as one twisted rope (matched to a reference's messy twisted buns, Cycles): from the side the hair swirls into the
    middle, from behind the coil shows soft loops. Two read as cords knotted round each other, three as plump
    segments like a braid's; five or more smooth the coil into a plain swirl with no loops. A rope's defaults:
    strand_radius 0.5 (pressed into each other, the middle filled), depth 0.5 (round), one twist per 6 widths
    (`plait`; longer, the hair runs more along the coil and the loops flatten), the coils `press` 0.6 of the rope's
    width apart. Round a bun that winds clockwise the rope twists the other way too, so two buns are mirror images.
    Left as None, a braid's: strand_radius 0.40, depth 0.40, plait 6.5, press 0.75.
    low: the coil winds from this far round the ball (degrees off the axis) up to `high`. Below about 150 the side
    against the head is left open: a bun standing out sideways showed its hollow inside from the front, and a gap
    between it and the head (hime twisted buns, 125, 2026-12-11). With root (the cap) the coils against the head are
    then pressed onto it: none sinks in, and those facing it are pulled down to it, so the bun sits flush.
    gather: a point on the scalp beside the bun: the hair gathered into it grows from there, `gather_locks` locks
    side by side across `gather_width` (default the rope's width, 2 x width), lying on the scalp and running in under
    the ball (the hime's buns took the hair over the ears).
    head: the head mesh, ears and all: no coil or gathered lock comes nearer it than the hair's reach, so a bun over an
    ear lies on it. The cap has no ears, and a bun pressed onto the cap alone ran through the hime's (2026-12-11).
    Returns braid()'s strand objects, then those locks."""
    if strand_radius is None:
        strand_radius = 0.5 if rope else 0.40
    if depth is None:
        depth = 0.5 if rope else 0.40
    if plait is None:
        plait = 6.0 if rope else 6.5
    if press is None:
        press = 0.6 if rope else 0.75
    w0, w1 = (width, width) if isinstance(width, (int, float)) else (float(width[0]), float(width[-1]))
    if tuck is None:
        tuck = (depth + strand_radius) * w1 * 1.2
    if turns is None:  # the climb over the ball, along a meridian, over the braid's width
        mer = [(radius * math.sin(math.radians(low + (high - low) * i / 200)),
                radius * squash * math.cos(math.radians(low + (high - low) * i / 200))) for i in range(201)]
        climb = sum(math.dist(p, q) for p, q in zip(mer, mer[1:]))
        turns = max(1.0, climb / (press * (1 + 2 * strand_radius) * (w0 + w1) / 2))
    path, c = bun_path(base, axis, radius, turns, lift, start, low, high, squash=squash, clockwise=clockwise, tuck=tuck)
    return _wind(name, path, lambda p: (p - c).normalized(), (w0, w1), strand_radius, depth, plait, weave, rope,
                 clockwise, collection, root, head, seed, gather, base, axis, gather_width, gather_locks)


def _wind(name, path, out, width, strand_radius, depth, plait, weave, rope, clockwise, collection, root, head, seed,
          gather=None, base=None, axis=None, gather_width=None, gather_locks=7):
    """A braid (or a `rope`) wound along `path` (bun_path(), or a coil over any bun shape, bun_braid.coil()), its
    first three points the lead from the tie: bun()'s strands from there on. out(p): the way out of the bun at p
    (its plaits face it; the coils facing the head are pressed onto `root`, the cap, and off `head`). Returns braid()'s
    strand objects, then the gathered locks (`gather`, a point on the scalp, running in to `base`)."""
    w0, w1 = width
    srf = _surface(root) if root is not None else None
    if srf is not None:  # the coils against the head pressed onto it (the lead under the ball stays: it's the tie)
        need = w0 * (strand_radius + max(0.5, depth))  # how far the braid reaches off its path
        for i in range(3, len(path)):
            p = path[i]
            q, nrm = _onto(srf, p)
            gap = (p - q).dot(nrm) - need
            facing = max(0.0, -out(p).dot(nrm))
            if gap < 0:
                path[i] = p - nrm * gap
            elif facing > 0:
                path[i] = p - nrm * (gap * facing * facing)
        if head is not None:  # then off the head where it stands out of the cap (the ears)
            hsrf = _surface(head)
            for _k in range(3):  # an ear's two sides: a step out can land nearer the other
                for i in range(3, len(path)):
                    q, nrm = _onto(hsrf, path[i])
                    gap = (path[i] - q).dot(nrm) - need
                    if gap < 0:
                        path[i] = path[i] - nrm * gap
    length = sum((q - p).length for p, q in zip(path, path[1:]))
    if weave is None:
        weave = max(2.0, length / (plait * (w0 + w1) / 2))
    if rope and clockwise:  # the mirror image twists the other way
        weave = -weave
    obs = braid(name, path, width=(w0, w1), turns=weave, strand_radius=strand_radius, depth=depth,
                resolution=max(96, int(length / 0.002)), collection=collection, up=out,
                seed=seed, root=root, rope=rope)
    if gather is not None and srf is not None:
        obs += _gathered(name, srf, gather, base, axis, gather_width or 2 * w0, max(2, int(gather_locks)), collection,
                         _surface(head) if head is not None else None)
    return obs


def _gathered(name, srf, at, base, axis, width, count, collection, hsrf=None):
    """Locks of hair lying on the scalp side by side across `width` at `at`, running together to the bun's base
    (under the ball, so their ends hide): the hair gathered into a bun, combed up to it from where it grows.
    `at` goes onto the scalp along the bun's axis, as the bun's side view shows it: the nearest point put a hime bun's,
    tilted 25 degrees off the scalp, 1.7 cm above the ear where it was asked for (2026-12-11)."""
    bvh, mw, mi, nm = srf
    a = Vector(axis).normalized()
    hit = bvh.ray_cast(mi @ (Vector(at) + a * 0.1), (mi.to_3x3() @ -a).normalized())
    g, gn = (mw @ hit[0], (nm @ hit[1]).normalized()) if hit[0] is not None else _onto(srf, at)
    end, _en = _onto(srf, base)
    way = (end - g) - gn * (end - g).dot(gn)
    side = gn.cross(way).normalized() if way.length > 1e-6 else gn.orthogonal().normalized()
    r = width / count * 0.65  # neighbours overlap: one sheet, no partings
    obs = []
    for k in range(count):
        s = (k / (count - 1) - 0.5) * width
        a, b = g + side * s, end + side * (s * 0.3)
        pts = []
        for j in range(13):
            q, n = _onto(srf, a.lerp(b, j / 12))
            p = q - n * 0.0015 if j == 0 else q + n * r
            if hsrf is not None and j > 0:  # over an ear, on it
                hq, hn = _onto(hsrf, p)
                if (p - hq).dot(hn) < r:
                    p = hq + hn * r
            pts.append(p)
        obs.append(lock(f"{name}_gather{k}", pts, (r * 0.8, r, r * 0.7), resolution=24, collection=collection))
    return obs


def to_cap(cap, locks, tol=0.002, along=SHAPES, far=0.02):
    """Hair only grows from the scalp: every lock whose root is more than `tol` m off the hair cap gets
    a root on the cap.
    - Near the cap (under `far` m): joined straight to the nearest point on it, under the hair.
    - Further out (a stray leaving a braid or a lock part-way down): routed back along the lock it
      leaves, the nearest one in `along` that is rooted on the cap, thin and inside it, so it shows only
      where it leaves. Run it on the main sections first, so they're rooted when strays follow them.
    - Prints any it could only join straight from further than `far` (route those by hand).
    locks: a collection's name, a collection, or lock objects. Returns how many got a new root."""
    c = _ob(cap)
    hosts = []  # (points world, radii) of locks rooted on the cap, to route far roots along
    for h in (_section(along) if along in bpy.data.collections or not isinstance(along, str) else []):
        if h.type != "CURVE":
            continue
        for sp in h.data.splines:
            if sp.type == "POLY" and len(sp.points) > 1:
                pts = [h.matrix_world @ Vector(p.co[:3]) for p in sp.points]
                if (_nearest_on(c, pts[0]) - pts[0]).length <= tol:
                    hosts.append((h.name, pts))
    moved = 0
    for ob in _section(locks):
        if ob.type != "CURVE":
            continue
        m, mi = ob.matrix_world, ob.matrix_world.inverted()
        for sp in ob.data.splines:
            if sp.type != "POLY" or not sp.points:
                continue
            root = m @ Vector(sp.points[0].co[:3])
            on = _nearest_on(c, root)
            gap = (on - root).length
            if gap <= tol:
                continue
            old = [(m @ Vector(p.co[:3]), p.radius) for p in sp.points]  # world space from here on
            new = [(on - (on - root).normalized() * 0.0015, old[0][1])]
            if gap > far:
                best = None
                for name, pts in hosts:
                    if name == ob.name:
                        continue
                    j = min(range(len(pts)), key=lambda i: (pts[i] - root).length)
                    d = (pts[j] - root).length
                    if best is None or d < best[0]:
                        best = (d, pts, j)
                if best is not None and best[0] < gap and best[2] > 0:
                    _d, pts, j = best
                    thin = min(0.0006, old[0][1])
                    new = [(p, thin) for p in pts[:j]]
                else:
                    print(f"TO CAP {ob.name}: root {gap * 1000:.0f} mm off the cap, joined straight; route it by hand")
            sp.points.add(len(new))
            for p, (co, r) in zip(sp.points, new + old):
                p.co, p.radius = (*(mi @ co), 1.0), r
            moved += 1
    return moved


def tie_material(name="Hair elastic", colour=(0.006, 0.005, 0.007), roughness=0.55, ribs=12):
    """A new fabric material for tie(). Linear RGB in the viewport and on the shader. Set ribs to 0 for smooth."""
    if not isinstance(ribs, int) or ribs < 0:
        raise ValueError("Ribs must be a nonnegative integer")
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*colour, 1.)
    mat.roughness = roughness
    nodes = mat.node_tree.nodes
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Sheen Weight"].default_value = .055
    if ribs:
        # Torus UV.y goes once around the cord. An integer number of turns keeps the height continuous at the seam.
        def node(kind, x):
            n = nodes.new(kind)
            n.location = (shader.location.x + x, shader.location.y)
            return n

        uv = node("ShaderNodeTexCoord", -1010)
        sep = node("ShaderNodeSeparateXYZ", -800)
        phase = node("ShaderNodeMath", -610)
        phase.operation = "MULTIPLY"
        phase.inputs[1].default_value = math.tau * ribs
        wave = node("ShaderNodeMath", -420)
        wave.operation = "SINE"
        bump = node("ShaderNodeBump", -220)
        bump.inputs["Strength"].default_value = .28
        bump.inputs["Distance"].default_value = .00011
        link = mat.node_tree.links.new
        link(uv.outputs["UV"], sep.inputs[0])
        link(sep.outputs["Y"], phase.inputs[0])
        link(phase.outputs[0], wave.inputs[0])
        link(wave.outputs[0], bump.inputs["Height"])
        link(bump.outputs["Normal"], shader.inputs["Normal"])
    return mat


def _torus(name, radius, thickness, major=48, minor=16):
    """Mesh data of a smooth torus about Z. UV x goes once round the ring and y once round the cord."""
    a = np.arange(major) * (math.tau / major)
    b = np.arange(minor) * (math.tau / minor)
    ring = radius + thickness * np.cos(b)
    co = np.stack([np.outer(np.cos(a), ring), np.outer(np.sin(a), ring),
                   np.tile(thickness * np.sin(b), (major, 1))], axis=-1)
    i, j = np.meshgrid(np.arange(major), np.arange(minor), indexing="ij")
    corners = [(0, 0), (1, 0), (1, 1), (0, 1)]                      # outward faces
    quads = np.stack([((i + di) % major) * minor + (j + dj) % minor for di, dj in corners], axis=-1).reshape(-1, 4)
    uvs = np.stack([np.stack([(i + di) / major, (j + dj) / minor], axis=-1) for di, dj in corners], axis=-2)
    me = bpy.data.meshes.new(name)
    me.from_pydata(co.reshape(-1, 3).tolist(), [], quads.tolist())
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", uvs.astype(np.float32).ravel())
    me.polygons.foreach_set("use_smooth", np.ones(len(quads), dtype=bool))
    me.update()
    return me


def tie(name, center, axis, radius=0.007, thickness=0.0016, material=None, parent=None):
    """An elastic at center, its hole along axis (the hair's direction there). Defaults to dark ribbed fabric.
    parent: the head. The tie follows it and sits beside its hair in the Outliner. Without one it joins the active
    collection, and a hidden reference collection would hide it too. The selection and the mode are left alone."""
    ob = bpy.data.objects.new(name, _torus(name, radius, thickness))
    ob.location = center
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector(axis).normalized())
    if parent is not None:
        ob.parent = parent
        ob.matrix_parent_inverse = parent.matrix_world.inverted()   # center and axis stay in world space
    for collection in (parent.users_collection if parent is not None else ()) or (bpy.context.collection,):
        collection.objects.link(ob)
    if material is None:
        material = next((m for m in bpy.data.materials if m.get("hs_default_elastic") and not m.library), None)
        if material is None:
            material = tie_material()
            material["hs_default_elastic"] = True
    ob.data.materials.append(material)
    ob.color = material.diffuse_color
    return ob


def on_surface(points, surface, lift=0.002):
    """Each point moved to the nearest place on surface, then lifted `lift` m along its normal: for
    the part of a lock that lies on the scalp. Lift at least the lock's radius there, or its tube
    (and so its strands) sinks into the head. The root point is best kept 1-2 mm inside instead."""
    ob = bpy.data.objects[surface] if isinstance(surface, str) else surface
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = _face_tree(ob, dg)
    mw, mi = ob.matrix_world, ob.matrix_world.inverted()
    out = []
    for p in points:
        loc, nor, _i, _d = bvh.find_nearest(mi @ Vector(p))
        n = (mw.to_3x3() @ nor).normalized()
        out.append(mw @ loc + n * lift)
    return out


def _surface(ob):
    ob = _ob(ob)
    bvh = _face_tree(ob, bpy.context.evaluated_depsgraph_get())
    mw = ob.matrix_world
    return bvh, mw, mw.inverted(), mw.inverted().transposed().to_3x3()


def _onto(srf, p):
    bvh, mw, mi, nm = srf
    loc, nor, _i, _d = bvh.find_nearest(mi @ Vector(p))
    return mw @ loc, (nm @ nor).normalized()


def _walk(srf, start, heading, dist, step=0.002):
    """From start, `dist` metres over the surface, setting off along heading: each step goes along the
    tangent plane and back onto the surface, so the distance follows the scalp's curve."""
    p, n = _onto(srf, start)
    d = Vector(heading)
    d = d - n * d.dot(n)
    left = dist
    while left > 1e-7 and d.length > 1e-9:
        d.normalize()
        s = min(step, left)
        q, n2 = _onto(srf, p + d * s)
        if (q - p).length < s * 0.2:  # stuck at the surface's edge
            break
        d = (q - p) - n2 * (q - p).dot(n2)
        p, n = q, n2
        left -= s
    return p, n


def _polar(surface, centre, zero):
    srf = _surface(surface)
    c, n = _onto(srf, centre)
    u = Vector(zero) - n * Vector(zero).dot(n)
    if u.length < 1e-6:
        u = n.orthogonal()
    u.normalize()
    return srf, c, u, n.cross(u).normalized()


def scalp_ring(surface, centre, radius, lift=0.0, start=0.0, sweep=360.0, points=48, zero=(0.0, -1.0, 1.0)):
    """Points round `centre` on the scalp, each `radius` m from it measured over the scalp, lifted `lift`
    m off it: a path for a braid that wraps round a crown, a bun's base or a halo.
    - surface: the hair cap (best: the scalp alone, so the path can't climb a horn or an ear), or the head.
    - Angles in degrees round the centre. 0 points towards `zero` (default up and to the face, so from
      a crown at the back of the head 0 is towards the top); 90 is a quarter turn towards the head's
      +X side. sweep 360 closes the ring (its last point is its first); less gives an arc.
    - For a braid, lift about 0.55 x its width, so its plaits lie on the scalp, not in it.
    - Rings of one crown: give them the same centre and radii one braid width apart, and they lie edge
      to edge with no scalp between them. Start each where something covers its ends (under the back
      braid, under the next ring)."""
    srf, c, u, v = _polar(surface, centre, zero)
    out = []
    for k in range(points):
        a = math.radians(start + sweep * k / (points - 1))
        p, n = _walk(srf, c, u * math.cos(a) + v * math.sin(a), radius)
        out.append(p + n * lift)
    return out


def scalp_spiral(surface, centre, r0, r1, turns, lift=0.0, start=0.0, points_per_turn=48, zero=(0.0, -1.0, 1.0),
                 clockwise=False):
    """A spiral over the scalp round `centre`, from `r0` to `r1` m out (measured over the scalp) in
    `turns` turns, lifted `lift` m: one braid wound round and round, as in a crown braid or a rosette.
    Set (r1 - r0) / turns to the braid's width and the turns lie edge to edge with no scalp between them.
    Angles and `zero` as in scalp_ring; `clockwise` as seen from outside the head."""
    srf, c, u, v = _polar(surface, centre, zero)
    if clockwise:
        v = -v
    count = max(2, int(points_per_turn * turns) + 1)
    out = []
    for k in range(count):
        t = k / (count - 1)
        a = math.radians(start) + 2 * math.pi * turns * t
        p, n = _walk(srf, c, u * math.cos(a) + v * math.sin(a), r0 + (r1 - r0) * t)
        out.append(p + n * lift)
    return out


def strip(name, root_points, tip_points, rows=20, collection=SHAPES):
    """A hair strip as a mesh: a grid from a row of root points to a row of tip points, `rows` loops
    along its length, its root edge creased (crease_edge = 1) so hair() grows from there. Model or
    sculpt it further as you like; keep the loops running across the hair and the root crease."""
    import bmesh
    a, b = [Vector(p) for p in root_points], [Vector(p) for p in tip_points]
    if len(a) != len(b):
        raise ValueError("root_points and tip_points need the same count")
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    grid = [[bm.verts.new(a[j].lerp(b[j], i / rows)) for j in range(len(a))] for i in range(rows + 1)]
    for i in range(rows):
        for j in range(len(a) - 1):
            bm.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]))
    bm.to_mesh(me)
    bm.free()
    crease = me.attributes.new("crease_edge", "FLOAT", "EDGE")
    root = set(range(len(a)))
    for e in me.edges:
        if e.vertices[0] in root and e.vertices[1] in root:
            crease.data[e.index].value = 1.0
    ob = bpy.data.objects.new(name, me)
    _collection(collection).objects.link(ob)
    return ob


def hairline(head, front=0.45, nape=0.012, sideburn=0.5, show=True):
    """A human hairline for `head` (face looking down -Y, up +Z), found from the head itself, to start
    the hair cap from instead of guessing. It finds the ears (thin flaps sticking out of the sides: a
    ray into the head from their surface comes out again within a centimetre) and builds the line
    round them the way hair grows:
      - the forehead at `front` of the way from the ears' tops to the top of the head;
      - the temples a little higher and further back;
      - a sideburn down in front of each ear to `sideburn` of the way down it;
      - over each ear just above where it joins the head;
      - behind each ear down to its lobe;
      - the nape `nape` m below the lobes.
    Adjust it against the references (the forehead line especially, which shows). Returns the
    points, a closed loop, for hair_cap() and baby_hair(); with `show`, prints the ears it found."""
    h = _ob(head)
    me, mw = h.data, h.matrix_world
    nm = mw.to_3x3().inverted().transposed()
    co = [mw @ v.co for v in me.vertices]
    no = [(nm @ v.normal).normalized() for v in me.vertices]
    bvh = BVHTree.FromPolygons(co, [p.vertices[:] for p in me.polygons])
    zt = max(v.z for v in co)
    band = [i for i, v in enumerate(co) if v.z > zt - 0.25]
    cx = sum(co[i].x for i in band) / len(band)
    ears = {}
    for s in (1, -1):
        found = []
        wide = max(s * (co[i].x - cx) for i in band)
        for i in band:
            v, n = co[i], no[i]
            if s * n.x < 0.35 or s * (v.x - cx) < 0.55 * wide:
                continue
            hit, _n, _f, d = bvh.ray_cast(v - n * 0.0004, -n, 0.02)
            if hit is not None and d < 0.012:
                found.append(i)
        if len(found) < 8:
            raise ValueError(f"no ear found on the {'left' if s > 0 else 'right'}: give hair_cap() your own hairline")
        zs = sorted(co[i].z for i in found)
        ys = sorted(co[i].y for i in found)
        q = lambda a, f: a[min(len(a) - 1, max(0, int(f * (len(a) - 1))))]
        ears[s] = dict(top=q(zs, 0.97), bottom=q(zs, 0.03), front=q(ys, 0.05), back=q(ys, 0.95), verts=set(found))
    ear_top = max(e["top"] for e in ears.values())
    ear_bot = min(e["bottom"] for e in ears.values())
    sk = [co[i] for i in band if abs(co[i].z - ear_top) < 0.01]
    cy = (min(v.y for v in sk) + max(v.y for v in sk)) / 2
    all_ears = set().union(*(e["verts"] for e in ears.values()))
    face_of = {}
    for f in me.polygons:
        face_of[f.index] = f.vertices[:]

    def onto(angle, z):
        """Where a ray from outside, at height z and `angle` degrees round from the front, meets the
        scalp (passing through an ear in the way)."""
        a = math.radians(angle)
        d = Vector((math.sin(a), -math.cos(a), 0.0))
        o = Vector((cx, cy, z)) + d * 0.5
        for _ in range(6):
            hit, _n, fi, _dd = bvh.ray_cast(o, -d, 1.0)
            if hit is None:
                return None
            if not any(v in all_ears for v in face_of[fi]):
                return hit
            o = hit - d * 0.0005
        return hit

    zf = ear_top + front * (zt - ear_top)
    side = []
    for s in (1,):
        e = ears[s]
        angs = sorted(math.degrees(math.atan2(s * (co[i].x - cx), -(co[i].y - cy))) for i in e["verts"])
        af, ab = angs[int(0.05 * (len(angs) - 1))], angs[int(0.95 * (len(angs) - 1))]  # round from the front
        mid = e["bottom"] + (1 - sideburn) * (e["top"] - e["bottom"])
        side = [(0, zf), (28, zf - 0.002), (52, zf + 0.002), (af - 14, e["top"] + 0.01), (af - 9, mid), (af - 3, mid + 0.004),
                (af + 2, e["top"] + 0.004), ((af + ab) / 2, e["top"] + 0.006), (ab - 2, e["top"] + 0.002),
                (ab + 5, (e["top"] + e["bottom"]) / 2), (ab + 9, e["bottom"]), (150, e["bottom"] - nape * 0.6),
                (180, ear_bot - nape)]
    loop = []
    for a, z in side:  # her left, front to back
        p = onto(a, z)
        if p is not None:
            loop.append(p)
    for a, z in reversed(side[1:-1]):  # her right, back to front, mirrored
        p = onto(-a, z)
        if p is not None:
            loop.append(p)
    if show:
        for s, e in ears.items():
            print(f"HAIRLINE ear {'left' if s > 0 else 'right'}: z {e['bottom']:.3f}..{e['top']:.3f}, "
                  f"y {e['front']:.3f}..{e['back']:.3f}; forehead line at z {zf:.3f}, nape at {ear_bot - nape:.3f}")
    return loop


def hair_cap(head, hairline_points, apex=None, offset=0.0003, fade=0.006, name="HairCap"):
    """The hair cap: the scalp, inside the hairline, as its own mesh just over the head. Make it
    first: all hair grows from it. It's never rendered, in Blender or in any engine (only the curves
    go there, and the head's skin shows wherever they don't cover), so it hides nothing: the strands
    must cover the scalp themselves. See _cap_helper().
    - hairline_points: the hairline all round (forehead, temples, round the ears, the nape), as for
      baby_hair(). The cap is everything on the head's crown side of it, reached from the top of the
      head (`apex`, the highest point by default) without crossing it, so an ear tip above the
      hairline stays bare.
    - Its edge reaches `fade`/2 m past the hairline (`hair_cover`, 0..1 across it); it sits `offset` m
      over the head and keeps its UVs.
    A cap made for a real hairline (a MetaHuman groom's scalp) beats this found one: fit_cap() puts it
    on the head. The curves' root UVs come from the cap (it keeps the head's UVs). Returns the cap."""
    import bmesh
    from mathutils.kdtree import KDTree
    h = _ob(head)
    me, mw = h.data, h.matrix_world
    nm = mw.to_3x3().inverted().transposed()
    co = [mw @ v.co for v in me.vertices]
    no = [(nm @ v.normal).normalized() for v in me.vertices]
    hl = [Vector(p) for p in hairline_points]
    on_head = BVHTree.FromPolygons(co, [p.vertices[:] for p in me.polygons])
    dense = []
    for a, b in zip(hl, hl[1:] + hl[:1]):  # a closed loop, every 2 mm, laid on the head (a straight
        steps = max(1, int((b - a).length / 0.002))  # chord between far points cuts under the skin)
        for s in range(steps):
            p = on_head.find_nearest(a.lerp(b, s / steps))[0]
            dense.append(p if p is not None else a.lerp(b, s / steps))
    kd = KDTree(len(dense))
    for i, p in enumerate(dense):
        kd.insert(p, i)
    kd.balance()
    top = Vector(apex) if apex is not None else max(co, key=lambda v: v.z)
    top_i = min(range(len(co)), key=lambda i: (co[i] - top).length)
    # the hairline cuts the mesh: every edge of a face it runs across is cut, and a flood from the top of
    # the head over the uncut edges is the crown side, however the line winds (down in front of the ear,
    # back up over it)
    cut = set()
    for p in dense:
        for _loc, _n, fi, _d in on_head.find_nearest_range(p, 0.0025):
            cut.update(me.polygons[fi].edge_keys)
    nbr = [[] for _ in co]
    for e in me.edges:
        if e.key in cut:
            continue
        a, b = e.vertices
        nbr[a].append(b)
        nbr[b].append(a)
    inside = [False] * len(co)
    inside[top_i] = True
    todo = [top_i]
    while todo:
        i = todo.pop()
        for j in nbr[i]:
            if not inside[j]:
                inside[j] = True
                todo.append(j)
    if sum(inside) > 0.9 * len(co):
        print("HAIR CAP: the hairline doesn't close (the flood got round it); check its points")
    near = [kd.find(v)[2] for v in co]
    side = [d if inside[i] else -d for i, d in enumerate(near)]  # distance from the hairline, + on the crown side
    keep = [s > -fade * 0.5 for s in side]
    bm = bmesh.new()
    vmap = {}
    uvl = bm.loops.layers.uv.new("UVMap")
    cover = bm.verts.layers.float.new("hair_cover")
    src_uv = me.uv_layers.active.data if me.uv_layers else None
    for poly in me.polygons:
        if not any(keep[v] for v in poly.vertices):  # every face touching the region; the fade trims it
            continue
        vs = []
        for v in poly.vertices:
            if v not in vmap:
                bv = bm.verts.new(co[v] + no[v] * offset)
                s = (side[v] + fade * 0.5) / fade
                s = max(0.0, min(1.0, s))
                bv[cover] = s * s * (3 - 2 * s)
                vmap[v] = bv
            vs.append(vmap[v])
        try:
            f = bm.faces.new(vs)
        except ValueError:
            continue
        f.smooth = True
        if src_uv:
            for loop, li in zip(f.loops, poly.loop_indices):
                loop[uvl].uv = src_uv[li].uv
    # finer than the head's faces, so the hairline is a smooth fade, not a staircase: subdivide, put the
    # new vertices back on the head, work out their cover again, and drop the faces wholly past the fade
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=2, use_grid_fill=True)
    from mathutils.interpolate import poly_3d_calc
    polys = [p.vertices[:] for p in me.polygons]
    bvh = BVHTree.FromPolygons(co, polys)
    for bv in bm.verts:
        loc, nrm, fi, _d = bvh.find_nearest(bv.co)
        if loc is None:
            continue
        w = poly_3d_calc([co[v] for v in polys[fi]], loc)  # the side across the face, smoothly
        s = (sum(side[v] * k for v, k in zip(polys[fi], w)) + fade * 0.5) / fade
        s = max(0.0, min(1.0, s))
        bv.co = loc + nrm.normalized() * offset
        bv[cover] = s * s * (3 - 2 * s)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(v[cover] <= 0.0 for v in f.verts)], context="FACES")
    cap_me = bpy.data.meshes.new(name)
    bm.to_mesh(cap_me)
    bm.free()
    cap = bpy.data.objects.new(name, cap_me)
    for col in h.users_collection:
        col.objects.link(cap)
    _cap_helper(cap, h)
    print(f"HAIR CAP {name}: {len(cap_me.polygons)} faces of {len(me.polygons)} on {h.name}")
    return cap


def _cap_helper(cap, head):
    """What every cap is: a helper on the head that's never rendered (engines get only the curves, so a
    cap that showed in Blender would hide bald patches an engine shows), drawn as a wire so the skin
    under it shows in the viewport too. Parented to the head; it follows the head however the head is
    deformed (armature, shape keys), and baked hair attached to it with follow() comes along."""
    cap.hide_render = True
    cap.display_type = "WIRE"
    cap.data.materials.clear()
    cap["hs_cap_of"] = head.name
    if cap.parent != head:
        mw = cap.matrix_world.copy()
        cap.parent = head
        cap.matrix_world = mw
    for md in [m for m in cap.modifiers if m.type == "SURFACE_DEFORM"]:
        cap.modifiers.remove(md)
    md = cap.modifiers.new("Follow Head", "SURFACE_DEFORM")
    md.target = head
    try:
        with bpy.context.temp_override(object=cap, active_object=cap, selected_objects=[cap]):
            bpy.ops.object.surfacedeform_bind(modifier=md.name)
    except RuntimeError as e:
        print(f"HAIR CAP: couldn't bind it to {head.name} ({e}); it moves with the head only by its parent")


def _world_verts(ob, dg):
    """The evaluated mesh's vertices in world space, as an (n, 3) array."""
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        mw = np.array(ob.matrix_world)
        return co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    finally:
        ev.to_mesh_clear()


def fit_head(from_head, head, iterations=40, sample=6000):
    """The move (rotation, one scale, translation) that lines `from_head` up with `head`: ICP on the head above
    the jaw, each point pulled to the nearest point of `head`'s surface, the worst 15% left out once it settles.
    Returns (4x4 Matrix in world space, {"mean_mm", "median_mm", "scale", "tilt_deg"})."""
    from mathutils import Matrix
    from_head, head = _ob(from_head), _ob(head)
    dg = bpy.context.evaluated_depsgraph_get()
    H = _world_verts(from_head, dg)
    top = H[:, 2].max()
    upper = H[H[:, 2] > top - 0.10]
    cx, cy = upper[:, 0].mean(), upper[:, 1].mean()
    sel = H[(H[:, 2] > top - 0.17) & (np.hypot(H[:, 0] - cx, H[:, 1] - cy) < 0.13)]  # above the jaw, no shoulders
    rng = np.random.default_rng(0)
    P = sel[rng.choice(len(sel), size=min(sample, len(sel)), replace=False)]
    hev = head.evaluated_get(dg)
    bvh = BVHTree.FromObject(hev, dg)
    hm = head.matrix_world.copy()
    hi = hm.inverted()

    def nearest(points):
        q = np.empty_like(points)
        for i, p in enumerate(points):
            loc = bvh.find_nearest(hi @ Vector(p))[0]
            w = hm @ loc
            q[i] = (w.x, w.y, w.z)
        return q, np.linalg.norm(q - points, axis=1)

    T = np.eye(4)
    d = np.zeros(1)
    for it in range(iterations):
        Q, d = nearest(P)
        keep = d < (np.percentile(d, 85) if it > 3 else np.inf)
        p, q = P[keep], Q[keep]
        mp, mq = p.mean(0), q.mean(0)
        pc, qc = p - mp, q - mq
        U, D, Vt = np.linalg.svd(qc.T @ pc / len(p))
        sgn = np.diag([1.0, 1.0, np.sign(np.linalg.det(U @ Vt))])
        R = U @ sgn @ Vt
        s = np.trace(np.diag(D) @ sgn) / (pc ** 2).sum(1).mean()
        step = np.eye(4)
        step[:3, :3] = s * R
        step[:3, 3] = mq - s * R @ mp
        T = step @ T
        P = P @ (s * R).T + step[:3, 3]
    M = Matrix(T.tolist())
    _loc, rot, scl = M.decompose()
    tilt = math.degrees(rot.angle)
    info = {"mean_mm": round(float(d.mean()) * 1000, 2), "median_mm": round(float(np.median(d)) * 1000, 2),
            "scale": round(scl.x, 4), "tilt_deg": round(tilt, 2)}
    return M, info


def fit_cap(cap, head, from_head=None, offset=0.0003, subdivide=2, name="HairCap"):
    """A cap made for another head, on this head: a MetaHuman groom's scalp (SKM_MH_Groom_Scalp) has a real
    hairline, which beats the one hairline() finds. Append the scalp and the head it was made for, then:
    - from_head: that head. The cap moves the way that head lines up with this one (fit_head()). Without it,
      place the cap by hand first (it only drops onto the head from where it is).
    - subdivide: simple subdivision levels first, so its faces follow the head's curve. A coarse cap's big faces
      cut through the head between its vertices, and skin shows through in dots.
    - Then it's shrinkwrapped onto the head, `offset` m out, and becomes a cap like hair_cap()'s: never
      rendered, a wire in the viewport, parented to the head and following it. Its UVs are kept.
    Returns (cap, fit info or None)."""
    from mathutils import Matrix
    cap, head = _ob(cap), _ob(head)
    info = None
    if from_head is not None:
        M, info = fit_head(from_head, head)
        cap.matrix_world = M @ cap.matrix_world
        print(f"FIT CAP: {_ob(from_head).name} onto {head.name}: mean {info['mean_mm']} mm, median "
              f"{info['median_mm']} mm, scale {info['scale']}, turned {info['tilt_deg']} deg")
    for md in list(cap.modifiers):
        cap.modifiers.remove(md)
    cap.parent = None
    if subdivide:
        sub = cap.modifiers.new("Subdivide", "SUBSURF")
        sub.subdivision_type = "SIMPLE"
        sub.levels = sub.render_levels = subdivide
    sw = cap.modifiers.new("Onto Head", "SHRINKWRAP")
    sw.target = head
    sw.wrap_method = "NEAREST_SURFACEPOINT"
    sw.wrap_mode = "OUTSIDE_SURFACE"
    sw.offset = offset
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(cap.evaluated_get(dg))
    me.transform(cap.matrix_world)
    old = cap.data
    cap.modifiers.clear()
    cap.data = me
    cap.matrix_world = Matrix.Identity(4)
    if old.users == 0:
        bpy.data.meshes.remove(old)
    cap.name = me.name = name
    _cap_helper(cap, head)
    print(f"FIT CAP {cap.name}: {len(me.polygons)} faces on {head.name}, {offset * 1000:.1f} mm out")
    return cap, info


def use_cap(cap, head):
    """Hair already grown from `head` roots on `cap` from now on (a cap made after the hair, or made again): every
    Keep Out Of Head modifier whose Head is `head` takes the cap. Returns the hair objects changed."""
    cap, head = _ob(cap), _ob(head)
    changed = []
    for ob in bpy.data.objects:
        for md in ob.modifiers:
            if md.type != "NODES" or md.node_group is None or not md.node_group.name.startswith(KEEP_OUT):
                continue
            ids = {i.name: i.identifier for i in md.node_group.interface.items_tree if getattr(i, "in_out", "") == "INPUT"}
            if "Head" not in ids or "Cap" not in ids or getattr(md.properties.inputs, ids["Head"]).value != head:
                continue
            getattr(md.properties.inputs, ids["Cap"]).value = cap
            ob.update_tag()
            changed.append(ob)
    return changed


def _section(item):
    if isinstance(item, str):
        return list(bpy.data.collections[item].all_objects) if item in bpy.data.collections else [bpy.data.objects[item]]
    if isinstance(item, bpy.types.Collection):
        return list(item.all_objects)
    return list(item) if isinstance(item, (list, tuple)) else [item]


def stack(order, surface, gap=0.001, ramp=0.015, reach=0.003, cap=0.008, spread=0.02, keep=()):
    """Layers the sections like shingles, so no two sections' strands cross through each other.
    order: the sections (collections, or lists of locks) from the one nearest the scalp to the top
    one, e.g. ["Nape", "Around ears", "Sides", "Crown", "Bangs"]. Wherever a lock of a later section
    passes into an earlier one, the later section is lifted along the scalp's normal until its
    underside clears the earlier one's top by `gap`. The lift is one smooth blanket over the section,
    falling off over `spread` m, so neighbouring locks rise together, and it comes in over `ramp` m
    from each root, so roots stay put. Locks in the same section aren't moved against each other:
    they're meant to overlap. `reach`: how far to the side (beyond both radii) a lock below counts.
    Crossings deeper than `cap` aren't lifted, as that would puff the hair out: they're printed with
    where they are, to fix in the blockout (usually two sections rooted on the same patch of scalp).
    Curves (lock, braid) and strips both work. Run it after the blockout, before preview and hair().
    keep: sections (names) in `order` that are never moved, and that the ones after them are lifted over,
    each mesh point as it is: a Hair Shapes group (1.2.130), which its project builds again from its curves.
    Returns, per section, the points lifted and the largest lift in metres."""
    from mathutils.kdtree import KDTree
    surf = bpy.data.objects[surface] if isinstance(surface, str) else surface
    dg = bpy.context.evaluated_depsgraph_get()
    ev = surf.evaluated_get(dg)
    me = ev.to_mesh()
    mw = surf.matrix_world
    bvh = BVHTree.FromPolygons([mw @ v.co for v in me.vertices], [p.vertices[:] for p in me.polygons])
    ev.to_mesh_clear()

    def height(p):  # (foot on the scalp, its normal, signed height above it)
        loc, nor, _i, _d = bvh.find_nearest(p)
        return loc, nor, (p - loc).dot(nor)

    def strands(ob):
        """Each lock as (points world, radii, root weights, writer)."""
        m = ob.matrix_world
        if ob.type == "CURVE":
            out = []
            for sp in ob.data.splines:
                pts = [m @ Vector(p.co[:3]) for p in sp.points] if sp.type != "BEZIER" else [m @ p.co for p in sp.bezier_points]
                rad = [p.radius for p in (sp.points if sp.type != "BEZIER" else sp.bezier_points)]
                s, w = 0.0, [0.0]
                for a, b in zip(pts, pts[1:]):
                    s += (b - a).length
                    w.append(min(1.0, s / ramp))

                def write(new, sp=sp, mi=m.inverted()):
                    for p, q in zip(sp.points if sp.type != "BEZIER" else sp.bezier_points, new):
                        if sp.type == "BEZIER":
                            d = mi @ q - p.co
                            p.co += d
                            p.handle_left += d
                            p.handle_right += d
                        else:
                            p.co = (*(mi @ q), 1.0)
                out.append((pts, rad, w, write))
            return out
        if ob.type == "MESH" and ob.data.vertices:  # (an empty mesh, a Hair Shapes group's walls before any: nothing)
            pts = [m @ v.co for v in ob.data.vertices]
            roots = set()
            cr = ob.data.attributes.get("crease_edge")
            if cr:
                for e in ob.data.edges:
                    if cr.data[e.index].value > 0.5:
                        roots.update(e.vertices)
            root_pts = [pts[i] for i in roots] or [pts[0]]
            w = [min(1.0, min((p - r).length for r in root_pts) / ramp) for p in pts]

            def write(new, ob=ob, mi=m.inverted()):
                for v, q in zip(ob.data.vertices, new):
                    v.co = mi @ q
                ob.data.update()
            return [(pts, [0.0] * len(pts), w, write)]
        return []

    feet, shell, below, result = [], [], None, {}
    kept = {k if isinstance(k, str) else getattr(k, "name", str(k)) for k in keep}
    for item in order:
        obs = _section(item)
        locks = [s for ob in obs for s in strands(ob)]
        moved, most, clash = 0, 0.0, []
        name = item if isinstance(item, str) else getattr(item, "name", str(item))
        if name in kept:  # never moved: its points join the layers below as they are (a mesh's vertices are not a line)
            for pts, rad, _w, _write in locks:
                for p, r in zip(pts, rad):
                    foot, _n, h = height(p)
                    feet.append(foot)
                    shell.append((h + r, r))
            if feet:
                below = KDTree(len(feet))
                for i, foot in enumerate(feet):
                    below.insert(foot, i)
                below.balance()
            result[name] = (0, 0.0)
            print(f"STACK {name}: kept as it is")
            continue
        if below is not None:
            # what each point needs, then one smooth blanket over the whole section (the largest need
            # nearby, falling off over `spread`), so neighbouring locks rise together: no lumps
            need_at, needs = [], []
            for li, (pts, rad, w, _write) in enumerate(locks):
                for k, (p, r) in enumerate(zip(pts, rad)):
                    foot, _nor, h = height(p)
                    need = 0.0
                    for _co, i, d in below.find_range(foot, r + reach + 0.01):
                        top, rr = shell[i]
                        if d < r + rr + reach:
                            need = max(need, top + gap + r - h)
                    if need > cap:  # not a small crossing: a blockout to fix, not a lift to make
                        clash.append((need, p))
                    elif need > 0:
                        need_at.append(foot)
                        needs.append(need)
            if needs:
                kd = KDTree(len(need_at))
                for i, f in enumerate(need_at):
                    kd.insert(f, i)
                kd.balance()
                for pts, rad, w, write in locks:
                    lift = []
                    for p, wt in zip(pts, w):
                        foot = height(p)[0]
                        env = max((needs[i] * math.exp(-(d / spread) ** 2) for _c, i, d in kd.find_range(foot, spread * 2)),
                                  default=0.0)
                        lift.append(env * wt)
                    if not any(v > 1e-5 for v in lift):
                        continue
                    new = [p + height(p)[1] * v for p, v in zip(pts, lift)]
                    moved += sum(v > 1e-5 for v in lift)
                    most = max(most, max(lift))
                    write(new)
                    pts[:] = new
        result[name] = (moved, round(most, 4))
        clash.sort(key=lambda c: -c[0])
        if clash:
            print(f"STACK {name}: {len(clash)} points go through a section under it by more than {cap * 1000:.0f} mm. The deepest:")
        for need, p in clash[:5]:
            print(f"STACK {name} goes {need * 1000:.0f} mm through a section under it at ({p.x:.3f}, {p.y:.3f}, {p.z:.3f}): "
                  f"too much to lift; move it in the blockout")
        # this section joins the layers below: its tops, every ~2 mm along each lock
        for pts, rad, _w, _write in locks:
            for (a, ra), (b, rb) in zip(zip(pts, rad), zip(pts[1:], rad[1:])):
                steps = max(1, int((b - a).length / 0.002))
                for k in range(steps):
                    p, r = a.lerp(b, k / steps), ra + (rb - ra) * k / steps
                    foot, _n, h = height(p)
                    feet.append(foot)
                    shell.append((h + r, r))
        if feet:
            below = KDTree(len(feet))
            for i, foot in enumerate(feet):
                below.insert(foot, i)
            below.balance()
        print(f"STACK {name}: {result[name][0]} points lifted, at most {result[name][1] * 1000:.1f} mm")
    return result


TUBE = "AO Lock Tube"
PREVIEW_ATTR = "hs_preview"  # marks a tube drawn only to show a lock; the conversion drops it


def tube_group():
    """A curve lock shown as a tube of its radius, the curve itself kept: Curve to Mesh beside the
    original curve, the tube marked hs_preview so the hair (which reads the locks live) ignores it.
    A bevel would turn the lock into a mesh, and live hair made from it would lose every strand."""
    ng = bpy.data.node_groups.get(TUBE)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(TUBE, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")
    circ = N("GeometryNodeCurvePrimitiveCircle")
    circ.mode = "RADIUS"
    _in(circ, "Resolution").default_value = 12
    _in(circ, "Radius").default_value = 1.0
    tube = N("GeometryNodeCurveToMesh")
    L(gin.outputs[0], _in(tube, "Curve"))
    L(_out(circ, "Curve"), _in(tube, "Profile Curve"))
    L(N("GeometryNodeInputRadius").outputs[0], _in(tube, "Scale"))
    _in(tube, "Fill Caps").default_value = True
    mark = N("GeometryNodeStoreNamedAttribute")
    mark.data_type, mark.domain = "BOOLEAN", "POINT"
    _in(mark, "Name").default_value = PREVIEW_ATTR
    _in(mark, "Value").default_value = True
    L(tube.outputs[0], _in(mark, "Geometry"))
    join = N("GeometryNodeJoinGeometry")
    L(gin.outputs[0], join.inputs[0])
    L(mark.outputs[0], join.inputs[0])
    L(join.outputs[0], gout.inputs[0])
    return ng


def _tubes_on(collection):
    return any(o.type == "CURVE" and ("Lock Tube" in o.modifiers or o.data.bevel_depth > 0)
               for o in bpy.data.collections[collection].all_objects)


def preview(collection=SHAPES, on=True, material=None):
    """Show curve locks as tubes of their radius (for blockout renders), or turn that off. The tube is
    a modifier beside the curve (see tube_group), so live hair keeps working with tubes on. Locks made
    as meshes (slabs) show as wireframe when off, so the hair inside them can be seen; that changes only
    how they're drawn."""
    for ob in bpy.data.collections[collection].all_objects:
        if ob.type == "MESH":
            ob.display_type = "TEXTURED" if on else "WIRE"
        if ob.type == "CURVE":
            ob.data.bevel_depth = 0.0  # tubes from a bevel (older files) made the lock a mesh
            ob.data.use_fill_caps = False
            md = ob.modifiers.get("Lock Tube")
            if on and md is None:
                md = ob.modifiers.new("Lock Tube", "NODES")
                md.node_group = tube_group()
            elif not on and md is not None:
                ob.modifiers.remove(md)
            if material and on and not ob.data.materials:
                ob.data.materials.append(material)
            if not on:
                ob.data.materials.clear()  # it would ride into the hair ahead of the hair's own material


# ---------------------------------------------------------------- the conversion node group

def _in(node, name, i=0):
    """A node's input by name, the i-th enabled one (nodes like Compare hide sockets per type)."""
    found = [s for s in node.inputs if s.name == name and s.enabled]
    return found[i]


def _out(node, name, i=0):
    found = [s for s in node.outputs if s.name == name and s.enabled]
    return found[i]


def _drop_previews(ng):
    """Between Separate Components' Mesh and the mesh-lock join: delete the preview tubes (hs_preview), so
    a lock shown as a tube still converts from its curve. Patches a group from an older file in place."""
    if "Drop Previews" in ng.nodes:
        return ng
    sep = next(n for n in ng.nodes if n.bl_idname == "GeometryNodeSeparateComponents")
    link = next(l for l in ng.links if l.from_node == sep and l.from_socket.name == "Mesh")
    to = link.to_socket
    ng.links.remove(link)
    attr = ng.nodes.new("GeometryNodeInputNamedAttribute")
    attr.data_type = "BOOLEAN"
    _in(attr, "Name").default_value = PREVIEW_ATTR
    drop = ng.nodes.new("GeometryNodeDeleteGeometry")
    drop.name = "Drop Previews"
    drop.domain = "POINT"
    ng.links.new(_out(sep, "Mesh"), _in(drop, "Geometry"))
    ng.links.new(_out(attr, "Attribute"), _in(drop, "Selection"))
    ng.links.new(drop.outputs[0], to)
    return ng


def even_roots_group():
    """Geometry Nodes: more guides where a mesh shape's neighbouring guides lie far apart. Every root edge of the mesh
    (crease_edge) joins two guides, whose roots are its ends. Where the pair is wider than the average pair (the widest
    of its gaps at the root, halfway and at the tip), it gets guides in between: each point a blend of the two guides'
    points with the same index, so the new guides follow the pair and converge where it does. Without them a wall
    drawn between two strokes far apart got as many guides as a narrow one and its strands showed as stripes with the
    scalp between them (the front hairline of hair combed into a bun, 6 cm wide beside walls of 2 cm, hair2
    2026-12-10). Takes the subdivided mesh and its guides (Points per Guide points each); returns only the new
    guides. Version 3: an edge's guides are looked up only among the guides of its own mesh island (a guide's island:
    the mesh's under its halfway point). A mirrored lock rooted on the mirror plane has its copy's roots on the very
    same points, and the nearest guide root could be the copy's: blended guides then ran from one side lock to the
    other, a curtain over the face (oni Hime side bangs, 2026-12-11)."""
    ng = current_group(EVEN, version=EVEN_VERSION)
    if ng is not None:
        return ng
    ng = new_group(EVEN, version=EVEN_VERSION)  # an older one in this file stays as it is, for the guides that use it
    io = ng.interface
    io.new_socket("Mesh", in_out="INPUT", socket_type="NodeSocketGeometry")
    io.new_socket("Guides", in_out="INPUT", socket_type="NodeSocketGeometry")
    s = io.new_socket("Points per Guide", in_out="INPUT", socket_type="NodeSocketInt")
    s.default_value, s.min_value = 24, 2
    s = io.new_socket("Even", in_out="INPUT", socket_type="NodeSocketBool")
    s.default_value = True
    io.new_socket("Guides", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")
    count = _out(gin, "Points per Guide")

    def math(op, a, b=None):
        m = N("ShaderNodeMath")
        m.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                L(v, m.inputs[i])
        return m.outputs[0]

    # the guides' points, in order: guide c's point i is c x count + i (every guide has count points)
    gpts = N("GeometryNodeCurveToPoints")
    gpts.mode = "EVALUATED"
    L(_out(gin, "Guides"), _in(gpts, "Curve"))
    guide_pts = _out(gpts, "Points")
    pos = N("GeometryNodeInputPosition").outputs[0]

    # each mesh island apart: its index captured on the mesh, and every guide point given its guide's island (the
    # island under the guide's halfway point, which lies on its own island even where two islands' roots coincide)
    isl = N("GeometryNodeCaptureAttribute")
    isl.domain = "POINT"
    isl.capture_items.new("FLOAT", "Island")
    L(_out(gin, "Mesh"), isl.inputs[0])
    L(_out(N("GeometryNodeInputMeshIsland"), "Island Index"), _in(isl, "Island"))
    gidx = N("GeometryNodeInputIndex").outputs[0]
    mid = N("GeometryNodeSampleIndex")
    mid.data_type, mid.domain = "FLOAT_VECTOR", "POINT"
    L(guide_pts, _in(mid, "Geometry"))
    L(pos, _in(mid, "Value"))
    L(math("ADD", math("MULTIPLY", math("FLOOR", math("DIVIDE", gidx, count)), count), math("FLOOR", math("DIVIDE", count, 2))),
      _in(mid, "Index"))
    under = N("GeometryNodeSampleNearestSurface")
    under.data_type = "FLOAT"
    L(isl.outputs[0], _in(under, "Mesh"))
    L(_out(isl, "Island"), _in(under, "Value"))
    L(_out(mid, "Value"), _in(under, "Sample Position"))

    def apart(island):
        """a position moved ISLAND_GAP m up per island, so a nearest lookup never crosses islands"""
        v = N("ShaderNodeCombineXYZ")
        L(math("MULTIPLY", math("ROUND", island), ISLAND_GAP), _in(v, "Z"))
        return v.outputs[0]

    def add(a, b):
        m = N("ShaderNodeVectorMath")
        m.operation = "ADD"
        L(a, m.inputs[0])
        L(b, m.inputs[1])
        return _out(m, "Vector")

    lookup = N("GeometryNodeSetPosition")                           # the guide points, island by island
    L(guide_pts, _in(lookup, "Geometry"))
    L(add(pos, apart(_out(under, "Value"))), _in(lookup, "Position"))

    def nearest(p, island):
        """the index of the guide point at p (a root: distance 0) among the guides of the mesh island `island`"""
        sn = N("GeometryNodeSampleNearest")
        sn.domain = "POINT"
        L(lookup.outputs[0], _in(sn, "Geometry"))
        L(add(p, apart(island)), _in(sn, "Sample Position"))
        return _out(sn, "Index")

    def point(root, off):
        """the position of the guide point off steps from a guide's root (root: its index)"""
        si = N("GeometryNodeSampleIndex")
        si.data_type, si.domain = "FLOAT_VECTOR", "POINT"
        L(guide_pts, _in(si, "Geometry"))
        L(pos, _in(si, "Value"))
        L(math("ADD", root, off), _in(si, "Index"))
        return _out(si, "Value")

    def gap(a, b):
        d = N("ShaderNodeVectorMath")
        d.operation = "DISTANCE"
        L(a, d.inputs[0])
        L(b, d.inputs[1])
        return _out(d, "Value")

    # one point per root edge, holding its ends
    ev = N("GeometryNodeInputMeshEdgeVertices")
    ends = N("GeometryNodeCaptureAttribute")
    ends.domain = "EDGE"
    ends.capture_items.new("VECTOR", "A")
    ends.capture_items.new("VECTOR", "B")
    ends.capture_items.new("FLOAT", "Island")
    L(isl.outputs[0], ends.inputs[0])
    L(_out(isl, "Island"), _in(ends, "Island"))
    L(_out(ev, "Position 1"), _in(ends, "A"))
    L(_out(ev, "Position 2"), _in(ends, "B"))
    crease = N("GeometryNodeInputNamedAttribute")
    crease.data_type = "FLOAT"
    _in(crease, "Name").default_value = "crease_edge"
    is_root = N("FunctionNodeCompare")
    is_root.data_type, is_root.operation = "FLOAT", "GREATER_THAN"
    L(_out(crease, "Attribute"), _in(is_root, "A"))
    _in(is_root, "B").default_value = 0.5
    pairs = N("GeometryNodeMeshToPoints")
    pairs.mode = "EDGES"
    L(ends.outputs[0], _in(pairs, "Mesh"))
    L(is_root.outputs[0], _in(pairs, "Selection"))

    # each pair's width: the widest of its gaps at the root, halfway and at the tip
    ia, ib = nearest(_out(ends, "A"), _out(ends, "Island")), nearest(_out(ends, "B"), _out(ends, "Island"))
    half = math("FLOOR", math("DIVIDE", count, 2))
    last = math("SUBTRACT", count, 1)
    width = math("MAXIMUM", math("MAXIMUM", gap(point(ia, 0), point(ib, 0)), gap(point(ia, half), point(ib, half))),
                 gap(point(ia, last), point(ib, last)))
    # a pair whose guides end far apart in length (one root to tip under half the other's) is no pair: one strand
    # died early where the wall pinched shut (two curves touching, welded into triangles), and guides blended between
    # it and its full-length neighbour fanned out of the hair as a comb of ever shorter teeth (Bang5, oni Hime
    # 2026-12-11). Such a pair gets no guides and stays out of the average.
    la, lb = gap(point(ia, 0), point(ia, last)), gap(point(ib, 0), point(ib, last))
    alike = N("FunctionNodeCompare")
    alike.data_type, alike.operation = "FLOAT", "GREATER_EQUAL"
    L(math("DIVIDE", math("MINIMUM", la, lb), math("MAXIMUM", math("MAXIMUM", la, lb), 1e-9)), _in(alike, "A"))
    _in(alike, "B").default_value = 0.5
    stat = N("GeometryNodeAttributeStatistic")
    stat.data_type, stat.domain = "FLOAT", "POINT"
    L(pairs.outputs[0], _in(stat, "Geometry"))
    L(alike.outputs[0], _in(stat, "Selection"))
    L(width, _in(stat, "Attribute"))
    # new guides: as many as make the pair about as wide as the average one (a pair under 1.5 x the average gets none)
    extra = math("MAXIMUM", math("SUBTRACT", math("ROUND", math("DIVIDE", width, math("MAXIMUM", _out(stat, "Mean"),
                                                                                         1e-9))), 1), 0)
    extra = math("MULTIPLY", math("MULTIPLY", math("MINIMUM", extra, 16), _out(gin, "Even")), alike.outputs[0])
    keep = N("GeometryNodeCaptureAttribute")
    keep.domain = "POINT"
    keep.capture_items.new("INT", "iA")
    keep.capture_items.new("INT", "iB")
    keep.capture_items.new("FLOAT", "Extra")
    L(pairs.outputs[0], keep.inputs[0])
    L(ia, _in(keep, "iA"))
    L(ib, _in(keep, "iB"))
    L(extra, _in(keep, "Extra"))

    # a point per new guide (t: where it lies between the pair), then count points per guide
    each = N("GeometryNodeDuplicateElements")
    each.domain = "POINT"
    L(keep.outputs[0], _in(each, "Geometry"))
    L(_out(keep, "Extra"), _in(each, "Amount"))
    share = math("DIVIDE", math("ADD", _out(each, "Duplicate Index"), 1), math("ADD", _out(keep, "Extra"), 1))
    which = N("GeometryNodeCaptureAttribute")
    which.domain = "POINT"
    which.capture_items.new("FLOAT", "t")
    which.capture_items.new("INT", "Guide")
    L(_out(each, "Geometry"), which.inputs[0])
    L(share, _in(which, "t"))
    L(N("GeometryNodeInputIndex").outputs[0], _in(which, "Guide"))
    along = N("GeometryNodeDuplicateElements")
    along.domain = "POINT"
    L(which.outputs[0], _in(along, "Geometry"))
    L(count, _in(along, "Amount"))
    step = _out(along, "Duplicate Index")
    mix = N("ShaderNodeMix")
    mix.data_type = "VECTOR"
    L(_out(which, "t"), _in(mix, "Factor"))
    L(point(_out(keep, "iA"), step), _in(mix, "A"))
    L(point(_out(keep, "iB"), step), _in(mix, "B"))
    place = N("GeometryNodeSetPosition")
    L(_out(along, "Geometry"), _in(place, "Geometry"))
    L(_out(mix, "Result"), _in(place, "Position"))
    curves = N("GeometryNodePointsToCurves")
    L(place.outputs[0], _in(curves, "Points"))
    L(_out(which, "Guide"), _in(curves, "Curve Group ID"))
    L(step, _in(curves, "Weight"))
    L(_out(curves, "Curves"), gout.inputs[0])
    return ng


def _core_current(ng):
    """A guides group of this version whose Even Roots (if it has one) is of this version too."""
    if ng.get("hs_version", 1) < CORE_VERSION:
        return False
    fill = next((n for n in ng.nodes if n.bl_idname == "GeometryNodeGroup" and n.node_tree
                 and n.node_tree.name.startswith(EVEN)), None)
    return fill is None or fill.node_tree.get("hs_version", 1) >= EVEN_VERSION


def core_group():
    """The node group that turns a collection of locks into guide hairs, built from scratch:
    curves -> resample -> mark the start ring -> tube mesh (Curve Circle profile, Scale = radius) ->
    crease_edge on the start ring; meshes come in with their own crease_edge. Then on the joined mesh:
    hops from the creased root (Shortest Edge Paths); edges whose ends are equally far run across the hair, and each
    root vertex's strand follows the edges that run along it down to a tip (Edge Paths to Curves).
    The lock centre lines join the result, so a lock is filled, not hollow.
    Mesh shapes (version 2): the root is the creased edge or the UV seam, and the shape is smoothed (Smoothness:
    Catmull-Clark levels) and made denser (Density: plain subdivision levels) before the guides are taken, so a
    few big low-poly shapes give guides that follow their surface, not one guide per original vertex.
    Version 3: a HairMesh lock's own loops (hs_row) stand in for the hops, which shortcut through tips that meet, and
    every root gets one whole strand where Mesh to Curve cut the strands into pieces where columns meet."""
    ng = current_group(CORE, test=_core_current)
    if ng is not None:
        return _drop_previews(ng)
    # an older one in this file (or one with an older Even Roots inside) stays as it is, for the hair that uses it:
    # up to 1.2.165 a newer Even Roots was put into it, which changed every older groom's guides in the file
    ng = new_group(CORE, version=CORE_VERSION)
    io = ng.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    s = io.new_socket("Shapes", in_out="INPUT", socket_type="NodeSocketCollection")
    s = io.new_socket("Guides per Lock", in_out="INPUT", socket_type="NodeSocketInt")
    s.default_value, s.min_value = 8, 3
    s = io.new_socket("Points per Guide", in_out="INPUT", socket_type="NodeSocketInt")
    s.default_value, s.min_value = 24, 4
    s = io.new_socket("Fill", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.min_value, s.max_value = 0.55, 0.0, 1.0
    s = io.new_socket("Smoothness", in_out="INPUT", socket_type="NodeSocketInt")
    s.default_value, s.min_value, s.max_value = 0, 0, 4
    s.description = "Mesh shapes: Catmull-Clark levels before the guides are taken (rounds a low-poly shape)"
    s = io.new_socket("Density", in_out="INPUT", socket_type="NodeSocketInt")
    s.default_value, s.min_value, s.max_value = 0, 0, 4
    s.description = "Mesh shapes: plain subdivision levels on top; each level doubles the guides across the shape"
    s = io.new_socket("Even Roots", in_out="INPUT", socket_type="NodeSocketBool")
    s.default_value = True
    s.description = ("Mesh shapes: guides in between where two neighbouring guides lie much farther apart than "
                     "the average two (a wall between strokes drawn far apart), so the hair is as thick there")
    io.new_socket("Material", in_out="INPUT", socket_type="NodeSocketMaterial")
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")

    coll = N("GeometryNodeCollectionInfo")
    coll.transform_space = "RELATIVE"
    _in(coll, "Separate Children").default_value = False
    L(_out(gin, "Shapes"), _in(coll, "Collection"))
    real = N("GeometryNodeRealizeInstances")
    L(coll.outputs[0], _in(real, "Geometry"))
    sep = N("GeometryNodeSeparateComponents")
    L(real.outputs[0], sep.inputs[0])

    # curves: even points, a start flag, then a tube around each
    res = N("GeometryNodeResampleCurve")
    _in(res, "Mode").default_value = "Count"
    L(_out(sep, "Curve"), _in(res, "Curve"))
    L(_out(gin, "Points per Guide"), _in(res, "Count"))
    start = N("GeometryNodeCurveEndpointSelection")
    _in(start, "Start Size").default_value, _in(start, "End Size").default_value = 1, 0
    cap = N("GeometryNodeCaptureAttribute")
    cap.domain = "POINT"
    cap.capture_items.new("BOOLEAN", "Root")
    L(res.outputs[0], cap.inputs[0])
    L(start.outputs[0], _in(cap, "Root"))
    # the profile: an outer ring of Guides per Lock, and two inner rings (Fill, Fill x 0.4 of the radius)
    # with fewer guides, so each lock is a filled bundle rather than a hollow sleeve
    profile = N("GeometryNodeJoinGeometry")
    half = N("ShaderNodeMath")
    half.operation = "DIVIDE"
    L(_out(gin, "Guides per Lock"), half.inputs[0])
    half.inputs[1].default_value = 2.0
    inner2 = N("ShaderNodeMath")
    inner2.operation = "MULTIPLY"
    L(_out(gin, "Fill"), inner2.inputs[0])
    inner2.inputs[1].default_value = 0.4
    for res_src, scale_src, turn in ((_out(gin, "Guides per Lock"), None, 0.0), (half.outputs[0], _out(gin, "Fill"), 0.4),
                                     (None, inner2.outputs[0], 1.1)):
        circ = N("GeometryNodeCurvePrimitiveCircle")
        circ.mode = "RADIUS"
        _in(circ, "Radius").default_value = 1.0
        if res_src is not None:
            L(res_src, _in(circ, "Resolution"))
        else:
            _in(circ, "Resolution").default_value = 3
        if scale_src is None:
            L(_out(circ, "Curve"), profile.inputs[0])
            continue
        xf = N("GeometryNodeTransform")
        L(_out(circ, "Curve"), _in(xf, "Geometry"))
        L(scale_src, _in(xf, "Scale"))
        _in(xf, "Rotation").default_value = (0.0, 0.0, turn)  # inner rings offset so guides don't line up
        L(xf.outputs[0], profile.inputs[0])
    rad = N("GeometryNodeInputRadius")
    tube = N("GeometryNodeCurveToMesh")
    L(cap.outputs[0], _in(tube, "Curve"))
    L(profile.outputs[0], _in(tube, "Profile Curve"))
    L(rad.outputs[0], _in(tube, "Scale"))
    crease = N("GeometryNodeStoreNamedAttribute")
    crease.data_type, crease.domain = "FLOAT", "EDGE"
    _in(crease, "Name").default_value = "crease_edge"
    L(tube.outputs[0], _in(crease, "Geometry"))
    L(_out(cap, "Root"), _in(crease, "Value"))  # read on edges: true only where both ends are on the start ring

    # mesh shapes: root = creased edge or UV seam (stored as the crease), then smoothed and made denser
    cr_in, seam_in = N("GeometryNodeInputNamedAttribute"), N("GeometryNodeInputNamedAttribute")
    cr_in.data_type, seam_in.data_type = "FLOAT", "FLOAT"
    _in(cr_in, "Name").default_value = "crease_edge"
    _in(seam_in, "Name").default_value = "uv_seam"
    either = N("ShaderNodeMath")
    either.operation = "MAXIMUM"
    L(_out(cr_in, "Attribute"), either.inputs[0])
    L(_out(seam_in, "Attribute"), either.inputs[1])
    root_mark = N("GeometryNodeStoreNamedAttribute")
    root_mark.data_type, root_mark.domain = "FLOAT", "EDGE"
    _in(root_mark, "Name").default_value = "crease_edge"
    L(_out(sep, "Mesh"), _in(root_mark, "Geometry"))
    L(either.outputs[0], _in(root_mark, "Value"))
    smooth = N("GeometryNodeSubdivisionSurface")
    L(root_mark.outputs[0], _in(smooth, "Mesh"))
    L(_out(gin, "Smoothness"), _in(smooth, "Level"))
    dense = N("GeometryNodeSubdivideMesh")
    L(smooth.outputs[0], _in(dense, "Mesh"))
    L(_out(gin, "Density"), _in(dense, "Level"))

    join_mesh = N("GeometryNodeJoinGeometry")
    L(crease.outputs[0], join_mesh.inputs[0])
    L(dense.outputs[0], join_mesh.inputs[0])
    _drop_previews(ng)

    # mesh -> strands: hops from the creased root, keep the edges that run along the hair
    ca = N("GeometryNodeInputNamedAttribute")
    ca.data_type = "FLOAT"
    _in(ca, "Name").default_value = "crease_edge"
    is_root = N("FunctionNodeCompare")
    is_root.data_type, is_root.operation = "FLOAT", "GREATER_THAN"
    L(_out(ca, "Attribute"), _in(is_root, "A"))
    _in(is_root, "B").default_value = 0.01  # read on points: >0 on any vertex of a creased edge
    paths = N("GeometryNodeInputShortestEdgePaths")
    L(is_root.outputs[0], _in(paths, "End Vertex"))
    # a HairMesh lock knows each vertex's loop from the root (hs_row: 1 on the root, hairmesh/blender/roots.py), and
    # the loop stands in for the hops: they shortcut through the tips where a lock's curves meet (a fan into a bun).
    # Each subdivision level splits a loop step in two (the values interpolate linearly), so x 2^levels.
    row = N("GeometryNodeInputNamedAttribute")
    row.data_type = "FLOAT"
    _in(row, "Name").default_value = "hs_row"
    has_row = N("FunctionNodeCompare")
    has_row.data_type, has_row.operation = "FLOAT", "GREATER_THAN"
    L(_out(row, "Attribute"), _in(has_row, "A"))
    _in(has_row, "B").default_value = 0.5
    levels = N("ShaderNodeMath")
    levels.operation = "ADD"
    L(_out(gin, "Smoothness"), levels.inputs[0])
    L(_out(gin, "Density"), levels.inputs[1])
    steps = N("ShaderNodeMath")
    steps.operation = "POWER"
    steps.inputs[0].default_value = 2.0
    L(levels.outputs[0], steps.inputs[1])
    loops = N("ShaderNodeMath")
    loops.operation = "MULTIPLY"
    L(_out(row, "Attribute"), loops.inputs[0])
    L(steps.outputs[0], loops.inputs[1])
    cost = N("GeometryNodeSwitch")
    cost.input_type = "FLOAT"
    L(has_row.outputs[0], _in(cost, "Switch"))
    L(_out(paths, "Total Cost"), _in(cost, "False"))
    L(loops.outputs[0], _in(cost, "True"))
    hops = N("GeometryNodeCaptureAttribute")
    hops.domain = "POINT"
    hops.capture_items.new("FLOAT", "Cost")
    L(join_mesh.outputs[0], hops.inputs[0])
    L(_out(cost, "Output"), _in(hops, "Cost"))
    ev = N("GeometryNodeInputMeshEdgeVertices")
    at1, at2 = N("GeometryNodeFieldAtIndex"), N("GeometryNodeFieldAtIndex")
    for at, idx in ((at1, "Vertex Index 1"), (at2, "Vertex Index 2")):
        at.data_type, at.domain = "FLOAT", "POINT"
        L(_out(hops, "Cost"), _in(at, "Value"))
        L(_out(ev, idx), _in(at, "Index"))
    across = N("FunctionNodeCompare")
    across.data_type, across.operation = "FLOAT", "EQUAL"
    L(at1.outputs[0], _in(across, "A"))
    L(at2.outputs[0], _in(across, "B"))
    _in(across, "Epsilon").default_value = 0.5  # whole steps: hops, or loops x 2^levels

    # each root vertex's own strand, followed down to a tip (Edge Paths to Curves), root first. Mesh to Curve on the
    # edges that run along cut the strands wherever two columns meet (where a lock's curves converge) into pieces
    # rooted halfway down the lock. A tip: no neighbour a step further from the root.
    farther = N("ShaderNodeMath")  # per edge: the cost of its far end
    farther.operation = "MAXIMUM"
    L(at1.outputs[0], farther.inputs[0])
    L(at2.outputs[0], farther.inputs[1])
    first_far = N("ShaderNodeMath")
    first_far.operation = "MULTIPLY"
    L(farther.outputs[0], first_far.inputs[0])
    first_far.inputs[1].default_value = -1.0
    eov = N("GeometryNodeEdgesOfVertex")  # sorted by weight: the edge to the farthest neighbour first
    L(first_far.outputs[0], _in(eov, "Weights"))
    top = N("GeometryNodeFieldAtIndex")
    top.data_type, top.domain = "FLOAT", "EDGE"
    L(farther.outputs[0], _in(top, "Value"))
    L(_out(eov, "Edge Index"), _in(top, "Index"))
    rise = N("ShaderNodeMath")
    rise.operation = "SUBTRACT"
    L(top.outputs[0], rise.inputs[0])
    L(_out(hops, "Cost"), rise.inputs[1])
    is_tip = N("FunctionNodeCompare")
    is_tip.data_type, is_tip.operation = "FLOAT", "LESS_THAN"
    L(rise.outputs[0], _in(is_tip, "A"))
    _in(is_tip, "B").default_value = 0.5
    step = N("ShaderNodeMath")  # along an edge that runs along the hair 1, across it 1000
    step.operation = "MULTIPLY_ADD"
    L(across.outputs[0], step.inputs[0])
    step.inputs[1].default_value = 999.0
    step.inputs[2].default_value = 1.0
    down = N("GeometryNodeInputShortestEdgePaths")
    L(is_tip.outputs[0], _in(down, "End Vertex"))
    L(step.outputs[0], _in(down, "Edge Cost"))
    trace = N("GeometryNodeEdgePathsToCurves")
    L(hops.outputs[0], _in(trace, "Mesh"))
    L(is_root.outputs[0], _in(trace, "Start Vertices"))
    L(_out(down, "Next Vertex Index"), _in(trace, "Next Vertex Index"))
    even = N("GeometryNodeResampleCurve")
    _in(even, "Mode").default_value = "Count"
    L(trace.outputs[0], _in(even, "Curve"))
    L(_out(gin, "Points per Guide"), _in(even, "Count"))

    # plus each lock's centre line as a guide
    centre = N("GeometryNodeResampleCurve")
    _in(centre, "Mode").default_value = "Count"
    L(res.outputs[0], _in(centre, "Curve"))
    L(_out(gin, "Points per Guide"), _in(centre, "Count"))
    join = N("GeometryNodeJoinGeometry")
    L(even.outputs[0], join.inputs[0])
    L(centre.outputs[0], join.inputs[0])
    # plus guides between neighbours far apart on the mesh shapes (Even Roots)
    fill = N("GeometryNodeGroup")
    fill.node_tree = even_roots_group()
    L(dense.outputs[0], _in(fill, "Mesh"))
    L(even.outputs[0], _in(fill, "Guides"))
    L(_out(gin, "Points per Guide"), _in(fill, "Points per Guide"))
    L(_out(gin, "Even Roots"), _in(fill, "Even"))
    L(fill.outputs[0], join.inputs[0])
    thin = N("GeometryNodeSetCurveRadius")
    _in(thin, "Radius").default_value = 0.00005
    L(join.outputs[0], _in(thin, "Curve"))
    clean = N("GeometryNodeRemoveAttribute")  # the shapes' own materials would otherwise come along
    _in(clean, "Name").default_value = "material_index"
    L(thin.outputs[0], _in(clean, "Geometry"))
    setmat = N("GeometryNodeSetMaterial")
    L(clean.outputs[0], _in(setmat, "Geometry"))
    L(_out(gin, "Material"), _in(setmat, "Material"))
    L(_store_streak(N, L, setmat.outputs[0]), gout.inputs[0])
    return ng


def _store_streak(N, L, geo):
    """Stores each curve's index as hs_streak: the copies made from it later keep it (Duplicate Elements and the
    bundled Duplicate Hair Curves copy a curve's attributes), so the hair material can colour them together."""
    store = N("GeometryNodeStoreNamedAttribute")
    store.data_type, store.domain = "INT", "CURVE"
    _in(store, "Name").default_value = STREAK_ATTR
    L(geo, _in(store, "Geometry"))
    L(N("GeometryNodeInputIndex").outputs[0], _in(store, "Value"))
    return store.outputs[0]


# ---------------------------------------------------------------- hair objects and detail

def _assets():
    path = os.path.join(bpy.utils.system_resource("DATAFILES"), "assets", "nodes", "procedural_hair_node_assets.blend")
    need = [n for n in ASSETS if n not in bpy.data.node_groups]
    if need:
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.node_groups = need
    return {n: bpy.data.node_groups[n] for n in ASSETS}


def _modifier(ob, group, vals, name=None):
    md = ob.modifiers.new(name or group.name, "NODES")
    md.node_group = group
    ids = {}
    for i in group.interface.items_tree:
        if getattr(i, "in_out", "") == "INPUT":
            ids.setdefault(i.name, i.identifier)
            ids[f"{i.name}:{i.socket_type[len('NodeSocket'):]}"] = i.identifier
    for k, v in vals.items():
        sock = getattr(md.properties.inputs, ids[k])
        if isinstance(v, tuple) and v and v[0] == "ATTR":
            sock.type, sock.attribute_name = "ATTRIBUTE", v[1]
        else:
            sock.value = v
    return md


def _curves_object(name, parent=None):
    cv = bpy.data.hair_curves.new(name)
    ob = bpy.data.objects.new(name, cv)
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent if not isinstance(parent, str) else bpy.data.objects[parent]
        ob.matrix_parent_inverse = ob.parent.matrix_world.inverted()
    return ob


KEEP_OUT = "AO Keep Out Of Head"
KEEP_OUT_VERSION = 5
RIM_DISTANCE = 0.002
UNDER_SKIN = 0.0005                                                 # report(): a point further under the skin than this may count as inside (the modifier's Margin)
OVER_SKIN = 0.0001                                                  # a point on the skin, or within that of it, is taken to stand this far over it when the next one goes under


def keep_out_group():
    """Geometry Nodes: every strand's root onto the cap (or the head), and every other point that
    has gone into the head (by up to Reach) back out to Margin over it. Hair grows only from the cap,
    and none of it goes through the model.
    A point counts as inside only when it's within Reach of the surface and mostly under it, along
    the normal. Hair hanging past a bust's open rim, or far off to the side of a horn, sits beside
    the nearest surface, not under it, and is left alone. Exclude hits on the cut edge itself even
    where the surface faces away and its normal points straight through the overhanging hair.
    From group version 5, on a mesh that has an open edge, a point deeper under the surface than Margin
    must also have got there through it (went_in() below): hair that passes an open edge and hangs on the
    inner side of the faces there has not, wherever its nearest point of the mesh lies, and stays where
    it is. report() counts by the same rule (_strand_depth)."""
    ng = current_group(KEEP_OUT, version=KEEP_OUT_VERSION)
    if ng is not None:
        return ng
    # an older one in this file keeps its name and contents for the hair that uses it (update_keep_out() moves hair on)
    ng = new_group(KEEP_OUT, version=KEEP_OUT_VERSION)
    ng.is_modifier = True
    io = ng.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    io.new_socket("Head", in_out="INPUT", socket_type="NodeSocketObject")
    io.new_socket("Cap", in_out="INPUT", socket_type="NodeSocketObject")
    io.new_socket("Avoid", in_out="INPUT", socket_type="NodeSocketCollection")
    s = io.new_socket("Margin", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.subtype = 0.0005, "DISTANCE"
    s = io.new_socket("Reach", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.subtype = 0.03, "DISTANCE"
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")

    def surface(sock_name):
        info = N.new("GeometryNodeObjectInfo")
        info.transform_space = "RELATIVE"
        L.new(gi.outputs[sock_name], info.inputs["Object"])
        return info.outputs["Geometry"]

    def nearest(geo):
        """(nearest position, its normal, signed height of the point above it, distance to it) on a mesh."""
        pos = N.new("GeometryNodeInputPosition").outputs[0]
        prox = N.new("GeometryNodeProximity")
        prox.target_element = "FACES"
        L.new(geo, prox.inputs["Geometry"])
        L.new(pos, prox.inputs["Sample Position"])
        sn = N.new("GeometryNodeSampleNearestSurface")
        sn.data_type = "FLOAT_VECTOR"
        L.new(geo, sn.inputs["Mesh"])
        L.new(N.new("GeometryNodeInputNormal").outputs["Normal"], sn.inputs["Value"])
        L.new(pos, sn.inputs["Sample Position"])
        d = N.new("ShaderNodeVectorMath")
        d.operation = "SUBTRACT"
        L.new(pos, d.inputs[0])
        L.new(prox.outputs["Position"], d.inputs[1])
        dot = N.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        L.new(d.outputs["Vector"], dot.inputs[0])
        L.new(sn.outputs["Value"], dot.inputs[1])
        return prox.outputs["Position"], sn.outputs["Value"], dot.outputs["Value"], prox.outputs["Distance"]

    def under_it(height, dist):
        """True where a point is really under the surface: within Reach of it, and its offset from the
        nearest point mostly against the normal (height <= -dist / 2, give or take Margin). A point off
        to the side of an open rim or a horn's base has a small height but a large distance."""
        within = N.new("FunctionNodeCompare")
        within.data_type, within.operation = "FLOAT", "LESS_THAN"
        L.new(dist, within.inputs["A"])
        L.new(gi.outputs["Reach"], within.inputs["B"])
        half = N.new("ShaderNodeMath")
        half.operation = "MULTIPLY_ADD"  # dist * 0.5 + height
        L.new(dist, half.inputs[0])
        half.inputs[1].default_value = 0.5
        L.new(height, half.inputs[2])
        along = N.new("FunctionNodeCompare")
        along.data_type, along.operation = "FLOAT", "LESS_EQUAL"
        L.new(half.outputs[0], along.inputs["A"])
        L.new(gi.outputs["Margin"], along.inputs["B"])
        both = N.new("FunctionNodeBooleanMath")
        both.operation = "AND"
        L.new(within.outputs[0], both.inputs[0])
        L.new(along.outputs[0], both.inputs[1])
        return both.outputs[0]

    def lifted(near, nor):
        sc = N.new("ShaderNodeVectorMath")
        sc.operation = "SCALE"
        L.new(nor, sc.inputs[0])
        L.new(gi.outputs["Margin"], sc.inputs["Scale"])
        add = N.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        L.new(near, add.inputs[0])
        L.new(sc.outputs["Vector"], add.inputs[1])
        return add.outputs["Vector"]

    def logic(operation, a, b=None):
        node = N.new("FunctionNodeBooleanMath")
        node.operation = operation
        L.new(a, node.inputs[0])
        if b is not None:
            L.new(b, node.inputs[1])
        return node.outputs[0]

    def went_in(solid, pos, nor, height, inner):
        """True where a point is no deeper under the surface than Margin, or got deeper through the surface.
        Each straight step of a strand, from one point to the next, is looked at for the last face it goes through:
        through a face's front the strand comes in, through its back it goes out. A deep point is under the skin when
        the strand has come in more often than it has gone out, or when it came in through the last face it met (it
        may have got behind the mesh round an open edge before, and gone out through the skin). A root deeper than
        Margin, and not by an open edge (`inner`), counts as having come in. The step to the first deep point after
        one that is not deep is taken from at least OVER_SKIN over that point's nearest face, so that a point lying in
        the skin, or just under it, still has the skin to go through. Hair that gets behind the faces round an open
        edge goes through no face: it is beside the mesh, however far behind the faces at the edge. One ray a point,
        back along the step: the first face it meets is the last one the strand came through."""
        low = N.new("ShaderNodeMath")
        low.operation = "MULTIPLY"
        L.new(gi.outputs["Margin"], low.inputs[0])
        low.inputs[1].default_value = -1.0
        deep = N.new("FunctionNodeCompare")
        deep.data_type, deep.operation = "FLOAT", "LESS_THAN"
        L.new(height, deep.inputs["A"])
        L.new(low.outputs[0], deep.inputs["B"])
        before = N.new("GeometryNodeOffsetPointInCurve")
        before.inputs["Offset"].default_value = -1
        follows = before.outputs["Is Valid Offset"]                 # (not the root)

        def last(value, data_type):
            """`value` at the point before this one on its strand"""
            at = N.new("GeometryNodeFieldAtIndex")
            at.domain, at.data_type = "POINT", data_type
            L.new(value, at.inputs["Value"])
            L.new(before.outputs["Point Index"], at.inputs["Index"])
            return at.outputs["Value"]

        def number(value):
            node = N.new("GeometryNodeAccumulateField")
            node.data_type, node.domain = "INT", "POINT"
            L.new(value, node.inputs["Value"])
            return node

        rise = N.new("ShaderNodeMath")
        rise.operation = "SUBTRACT"
        rise.inputs[0].default_value = OVER_SKIN
        L.new(height, rise.inputs[1])
        lift = N.new("ShaderNodeMath")
        lift.operation = "MAXIMUM"
        L.new(rise.outputs[0], lift.inputs[0])
        lift.inputs[1].default_value = 0.0
        up = N.new("ShaderNodeVectorMath")
        up.operation = "SCALE"
        L.new(nor, up.inputs[0])
        L.new(lift.outputs[0], up.inputs["Scale"])
        over = N.new("ShaderNodeVectorMath")
        over.operation = "ADD"
        L.new(pos, over.inputs[0])
        L.new(up.outputs["Vector"], over.inputs[1])
        start = N.new("GeometryNodeSwitch")                         # where the step to this point is taken from
        start.input_type = "VECTOR"
        L.new(logic("NIMPLY", deep.outputs[0], last(deep.outputs[0], "BOOLEAN")), start.inputs["Switch"])
        L.new(last(pos, "FLOAT_VECTOR"), start.inputs["False"])
        L.new(last(over.outputs["Vector"], "FLOAT_VECTOR"), start.inputs["True"])
        back = N.new("ShaderNodeVectorMath")
        back.operation = "SUBTRACT"
        L.new(start.outputs[0], back.inputs[0])
        L.new(pos, back.inputs[1])
        far = N.new("ShaderNodeVectorMath")
        far.operation = "LENGTH"
        L.new(back.outputs["Vector"], far.inputs[0])
        way = N.new("ShaderNodeVectorMath")
        way.operation = "NORMALIZE"
        L.new(back.outputs["Vector"], way.inputs[0])
        ray = N.new("GeometryNodeRaycast")
        L.new(solid, ray.inputs["Target Geometry"])
        L.new(pos, ray.inputs["Source Position"])
        L.new(way.outputs["Vector"], ray.inputs["Ray Direction"])
        L.new(far.outputs["Value"], ray.inputs["Ray Length"])
        facing = N.new("ShaderNodeVectorMath")
        facing.operation = "DOT_PRODUCT"
        L.new(ray.outputs["Hit Normal"], facing.inputs[0])
        L.new(back.outputs["Vector"], facing.inputs[1])
        front = N.new("FunctionNodeCompare")
        front.data_type, front.operation = "FLOAT", "GREATER_THAN"
        L.new(facing.outputs["Value"], front.inputs["A"])
        front.inputs["B"].default_value = 0.0
        met = logic("AND", follows, ray.outputs["Is Hit"])
        came_in = logic("OR", logic("AND", met, front.outputs[0]),
                        logic("AND", logic("NIMPLY", deep.outputs[0], follows), inner))     # (or it begins under the skin)
        went_out = logic("NIMPLY", met, front.outputs[0])
        change = N.new("ShaderNodeMath")                            # +1 in, -1 out, 0 where no face was met
        change.operation = "SUBTRACT"
        L.new(came_in, change.inputs[0])
        L.new(went_out, change.inputs[1])
        of_strand = N.new("GeometryNodeCurveOfPoint")
        tally = number(change.outputs[0])                           # in less out, along each strand
        L.new(of_strand.outputs["Curve Index"], tally.inputs["Group ID"])
        more_in = N.new("FunctionNodeCompare")
        more_in.data_type, more_in.operation = "INT", "GREATER_THAN"
        L.new(tally.outputs["Leading"], more_in.inputs["A"])
        more_in.inputs["B"].default_value = 0
        # the last face met: the points from one such step to the next are one group, and only its first changes anything
        since = number(logic("OR", met, logic("NOT", follows)))
        latest = number(change.outputs[0])
        L.new(since.outputs["Leading"], latest.inputs["Group ID"])
        last_in = N.new("FunctionNodeCompare")
        last_in.data_type, last_in.operation = "INT", "GREATER_THAN"
        L.new(latest.outputs["Total"], last_in.inputs["A"])
        last_in.inputs["B"].default_value = 0
        return logic("OR", logic("NOT", deep.outputs[0]), logic("OR", more_in.outputs[0], last_in.outputs[0]))

    def push(geo_in, solid):
        """Points of geo_in inside `solid` (by up to Reach) set back out to Margin over it."""
        near, nor, height, dist = nearest(solid)
        pos = N.new("GeometryNodeInputPosition").outputs[0]
        # not by an open edge (a bust's cut-off rim, an eye hole, a horn's buried base): there "under
        # the surface" means nothing, and a braid hanging past the rim would be pulled onto it
        en = N.new("GeometryNodeInputMeshEdgeNeighbors")
        one = N.new("FunctionNodeCompare")
        one.data_type, one.operation = "INT", "EQUAL"
        L.new(en.outputs["Face Count"], one.inputs["A"])
        one.inputs["B"].default_value = 1
        # Averaging an edge selection onto faces loses the boundary. Measure from the nearest
        # face hit to the actual open edges, as in report(). Closed solids have no valid rim.
        # Imported heads can have two vertex rows along a texture seam. Count faces after
        # joining coincident vertices only on the rim branch. Surface hits and normals
        # still use the original geometry, including its split normals.
        joined = N.new("GeometryNodeMergeByDistance")
        joined.inputs["Distance"].default_value = 0.0
        L.new(solid, joined.inputs["Geometry"])
        edges = N.new("GeometryNodeSeparateGeometry")
        edges.domain = "EDGE"
        L.new(joined.outputs["Geometry"], edges.inputs["Geometry"])
        L.new(one.outputs[0], edges.inputs["Selection"])
        rim = N.new("GeometryNodeProximity")
        rim.target_element = "EDGES"
        L.new(edges.outputs["Selection"], rim.inputs["Geometry"])
        L.new(near, rim.inputs["Sample Position"])
        close = N.new("FunctionNodeCompare")
        close.data_type, close.operation = "FLOAT", "LESS_THAN"
        L.new(rim.outputs["Distance"], close.inputs["A"])
        close.inputs["B"].default_value = RIM_DISTANCE
        inner = N.new("FunctionNodeBooleanMath")
        inner.operation = "NAND"
        L.new(rim.outputs["Is Valid"], inner.inputs[0])
        L.new(close.outputs[0], inner.inputs[1])
        # What was found for each point is kept on the hair for this pass: went_in() reads it for a point and
        # for the point before it, in fields of their own, and each would look the nearest face up again.
        held = N.new("GeometryNodeCaptureAttribute")
        held.domain = "POINT"
        L.new(geo_in, held.inputs["Geometry"])

        def keep(socket, kind, name):
            held.capture_items.new(kind, name)
            L.new(socket, held.inputs[name])
            return held.outputs[name]

        near, nor = keep(near, "VECTOR", "Near"), keep(nor, "VECTOR", "Normal")
        height, dist = keep(height, "FLOAT", "Height"), keep(dist, "FLOAT", "Distance")
        inner = keep(inner.outputs[0], "BOOLEAN", "Inner")
        under = N.new("FunctionNodeCompare")
        under.data_type, under.operation = "FLOAT", "LESS_THAN"
        L.new(height, under.inputs["A"])
        L.new(gi.outputs["Margin"], under.inputs["B"])
        taken = logic("AND", logic("AND", under.outputs[0], under_it(height, dist)), inner)
        # A mesh with no open edge has nothing to go round: each point by its nearest face, as before, and no rays.
        open_edges = N.new("GeometryNodeAttributeDomainSize")
        open_edges.component = "MESH"
        L.new(edges.outputs["Selection"], open_edges.inputs[0])
        has_open = N.new("FunctionNodeCompare")
        has_open.data_type, has_open.operation = "INT", "GREATER_THAN"
        L.new(open_edges.outputs["Edge Count"], has_open.inputs["A"])
        has_open.inputs["B"].default_value = 0
        through = N.new("GeometryNodeSwitch")
        through.input_type = "BOOLEAN"
        L.new(has_open.outputs[0], through.inputs["Switch"])
        through.inputs["False"].default_value = True
        L.new(went_in(solid, pos, nor, height, inner), through.inputs["True"])
        sp = N.new("GeometryNodeSetPosition")
        L.new(held.outputs["Geometry"], sp.inputs["Geometry"])
        L.new(logic("AND", taken, through.outputs[0]), sp.inputs["Selection"])
        L.new(lifted(near, nor), sp.inputs["Position"])
        return sp.outputs[0]

    head_only = surface("Head")
    # what else hair stays out of (horns, a helmet), in Avoid: its own pass, as where it sinks into the
    # head the nearest surface is the head's, and one test over both would miss the inside of a horn
    ci = N.new("GeometryNodeCollectionInfo")
    ci.transform_space = "RELATIVE"
    L.new(gi.outputs["Avoid"], ci.inputs["Collection"])
    real = N.new("GeometryNodeRealizeInstances")
    L.new(ci.outputs[0], real.inputs[0])
    has_avoid = N.new("GeometryNodeAttributeDomainSize")
    has_avoid.component = "MESH"
    L.new(real.outputs[0], has_avoid.inputs[0])
    any_avoid = N.new("FunctionNodeCompare")
    any_avoid.data_type, any_avoid.operation = "INT", "GREATER_THAN"
    L.new(has_avoid.outputs["Face Count"], any_avoid.inputs["A"])
    any_avoid.inputs["B"].default_value = 0
    first = push(gi.outputs["Geometry"], head_only)
    second = push(first, real.outputs[0])
    third = push(second, head_only)  # pushed out of a horn into the head: back out again
    skip = N.new("GeometryNodeSwitch")
    skip.input_type = "GEOMETRY"
    L.new(any_avoid.outputs[0], skip.inputs["Switch"])
    L.new(first, skip.inputs["False"])
    L.new(third, skip.inputs["True"])

    class _Out:  # the rest of the group takes its geometry from out.outputs[0]
        outputs = [skip.outputs[0]]
    out = _Out()
    # roots: onto the cap when there is one (else the head), whatever their height
    cap = surface("Cap")
    size = N.new("GeometryNodeAttributeDomainSize")
    size.component = "MESH"
    L.new(cap, size.inputs[0])
    has_cap = N.new("FunctionNodeCompare")
    has_cap.data_type, has_cap.operation = "INT", "GREATER_THAN"
    L.new(size.outputs["Face Count"], has_cap.inputs["A"])
    has_cap.inputs["B"].default_value = 0
    pick = N.new("GeometryNodeSwitch")
    pick.input_type = "GEOMETRY"
    L.new(has_cap.outputs[0], pick.inputs["Switch"])
    L.new(head_only, pick.inputs["False"])
    L.new(cap, pick.inputs["True"])
    rnear, rnor, _rh, rdist = nearest(pick.outputs[0])
    ends = N.new("GeometryNodeCurveEndpointSelection")
    ends.inputs["Start Size"].default_value = 1
    ends.inputs["End Size"].default_value = 0
    # only roots near it, by real distance: one far off (a braid started at its tie) is a blockout to fix
    close = N.new("FunctionNodeCompare")
    close.data_type, close.operation = "FLOAT", "LESS_THAN"
    L.new(rdist, close.inputs["A"])
    L.new(gi.outputs["Reach"], close.inputs["B"])
    root_sel = N.new("FunctionNodeBooleanMath")
    root_sel.operation = "AND"
    L.new(ends.outputs[0], root_sel.inputs[0])
    L.new(close.outputs[0], root_sel.inputs[1])
    roots = N.new("GeometryNodeSetPosition")
    L.new(out.outputs[0], roots.inputs["Geometry"])
    L.new(root_sel.outputs[0], roots.inputs["Selection"])
    L.new(lifted(rnear, rnor), roots.inputs["Position"])
    L.new(roots.outputs[0], go.inputs[0])
    return ng


def avoid_collection(objects, name="HairAvoid"):
    """A collection of the meshes hair must stay out of besides the head (horns, a helmet), for
    `avoid=`. Takes objects or names; returns the collection (not rendered, only referenced)."""
    coll = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    for o in objects:
        o = _ob(o)
        if o.name not in coll.objects:
            coll.objects.link(o)
    return coll


def _keep_out(ob, head, cap=None, avoid=None):
    if head is None:
        return None
    vals = {"Head": _ob(head), "Margin": 0.0005, "Reach": 0.03}
    if cap is not None:
        vals["Cap"] = _ob(cap)
    if avoid is not None:
        vals["Avoid"] = bpy.data.collections[avoid] if isinstance(avoid, str) else avoid
    return _modifier(ob, keep_out_group(), vals, name="Keep Out Of Head")


def update_keep_out(hair):
    """Upgrade only the given hair's older Keep Out Of Head modifiers, in place. Return the number updated."""
    changed = 0
    for ob in _expand(hair):
        for md in ob.modifiers:
            old = getattr(md, "node_group", None)
            if not old or not old.name.startswith(KEEP_OUT) or old.get("hs_version", 1) >= KEEP_OUT_VERSION:
                continue
            values = {i.name: getattr(md.properties.inputs, i.identifier).value for i in old.interface.items_tree
                      if getattr(i, "in_out", "") == "INPUT" and i.name in {"Head", "Cap", "Avoid", "Margin", "Reach"}}
            md.node_group = keep_out_group()
            for i in md.node_group.interface.items_tree:
                if getattr(i, "in_out", "") == "INPUT" and i.name in values:
                    getattr(md.properties.inputs, i.identifier).value = values[i.name]
            ob.update_tag()
            changed += 1
    return changed


def hair(name, collection=SHAPES, guides=10, points=24, fill=0.55, smoothness=0, density=0, children=60, spread=0.0025, clump=0.55, clump_shape=0.3,
         tip_spread=0.0, trim=0.02, frizz=0.0006, noise=0.0012, noise_scale=40.0, curl=0.0, strand_radius=0.00006,
         material=None, parent=None, viewport=0.1, seed=0, cumulative=False, cap=None, avoid=None, layers=None,
         taper=0.1, clumps=None, thin=None, fade=0.0, volume=0.0, even_roots=True, root_taper=0.0, root_radius=0.1,
         root_variation=0.5, root_stagger=0.0, light=False):
    """Strand hair from every lock in `collection`. Guides: `guides` per lock round its edge, two inner
    rings (at `fill` and fill x 0.4 of its radius) and the centre line, each `points` long. Mesh shapes (rooted
    by a creased edge or a UV seam) are first smoothed (`smoothness` Catmull-Clark levels) and made denser
    (`density` plain levels, each doubling the guides across the shape; 0 and 0 keep it as modelled), and with
    `even_roots` get guides in between where two neighbours lie much farther apart than the average two (see
    even_roots_group()). Then live
    modifiers, top to bottom:
      Duplicate (children per guide, spread m around it; `viewport`: the share of them shown in the
      viewport, 0.1 by default, as a full head in Material Preview can crash Blender; renders get all) -> Clump (factor, shape,
      tip spread) -> Trim (each strand shortened by a random 0..`trim` metres: tapered clump tips, no
      blunt ends; keep it under the shortest lock's length) ->
      Frizz (m) -> Noise (m, scale) -> Curl (m radius, 0 = none) -> Profile (strand radius; `taper`: how
      early the strand thins, 0.1 full down to the last few percent, 0.5 thinning evenly from the root) ->
      Tip Fade (`fade` > 0: each strand eases to a point over that last share of its length, see tip_fade()) ->
      Root Taper (`root_taper` > 0: soften the hairline over this distance in metres, from `root_radius` of the
      width at the root, each strand's fade shortened by a random share up to `root_variation`; `root_stagger` > 0:
      each strand starts its fade up to that far from its root, a feathered edge; see taper_roots()).
    Frizz and noise are plain offsets in metres (`cumulative` False), the same on a short bang and a
    long braid; True gives the bundled groups' default, where offsets add up along the strand.
    Last before the profile, Keep Out Of Head (with `parent`, the head): each strand's root onto the
    hair cap (`cap`, from hair_cap()), and any point that frizz, noise or clumping pushed into the head
    back out of it. Tune them on the modifiers afterwards.
    `layers` (True, or a dict of strand_layers() settings) makes the children the other way instead of
    Duplicate and Clump: copies of copies, each wandering on its own (see layers_group()). It breaks a
    big geometric shape up into clumps and strands like a groom; Duplicate and Clump suit thin locks,
    where a centimetre of wander would leave the lock.
    `light` (1.2.177): with `layers`, Strand Layers' Light Preview, off by default: at a `viewport` share under one
    second-layer copy per first-layer copy the viewport shows fewer first-layer copies too, one a guide at least;
    renders are unchanged (see layers_group()). A `layers` dict's own "light" wins.
    `clumps` (True, or a dict of big_clumps() settings: size, factor, shape, along, tip_spread) gathers the strands
    into clumps of many strands, right after the children: on dense guides (a converted mesh) the only clumps
    that show. `thin` (True, or a dict of thin_tips() settings: amount, bias, clump_amount) cuts each strand to its
    own length after the Trim: point-cut ends that fade out instead of one cut line, and with `clumps`, whole clumps
    ending at different lengths. `volume` (0..1) spreads the strands through the hair's thickness, each streak down
    toward the head by its own share of the gap (see fill_volume()): a shape drawn on the outside of the hair fills
    down to the scalp instead of reading as a hollow shell. Returns the hair object."""
    g = _assets()
    ob = _curves_object(name, parent)
    vals = {"Guides per Lock": guides, "Points per Guide": points, "Fill": fill, "Smoothness": smoothness, "Density": density,
            "Even Roots": even_roots}
    if material:
        vals["Material"] = material
    md = _modifier(ob, core_group(), vals, name="Shapes to Hair")
    ident = next(i.identifier for i in core_group().interface.items_tree if getattr(i, "name", "") == "Shapes")
    getattr(md.properties.inputs, ident).value = bpy.data.collections[collection]
    if layers:
        strand_layers(ob, **{"viewport": viewport, "seed": seed, "light": light,
                             **(layers if isinstance(layers, dict) else {})})
        children = clump = 0
    if children > 0:
        _modifier(ob, g["Duplicate Hair Curves"], {"Amount": children, "Viewport Amount": viewport, "Radius": spread,
                                                   "Even Thickness": True, "Seed": seed})
    if clump > 0:
        _modifier(ob, g["Clump Hair Curves"], {"Factor": clump, "Shape": clump_shape, "Tip Spread": tip_spread,
                                               "Guide Distance": spread * 2.5, "Seed": seed})
    if clumps:
        big_clumps(ob, **{"seed": seed, **(clumps if isinstance(clumps, dict) else {})})
    if volume > 0:
        fill_volume(ob, amount=volume, seed=seed)
    if trim > 0:  # Replace Length defaults on, which sets every strand to `Length` (1 m); Random Offset is in metres
        _modifier(ob, g["Trim Hair Curves"], {"Replace Length": False, "Scale Uniform": False, "Length Factor": 1.0,
                                              "Random Offset": trim, "Pin at Parameter": 0.0, "Seed": seed})
    if thin:
        thin_tips(ob, **{"seed": seed, **(thin if isinstance(thin, dict) else {})})
    # Cumulative Offset (on by default in the bundled groups) adds each point's offset onto the last
    # one's, so a long strand (a 170-point braid) drifts centimetres off its lock; off, the distances
    # are real offsets in metres whatever the strand's length or point count
    if frizz > 0:
        _modifier(ob, g["Frizz Hair Curves"], {"Factor": 1.0, "Distance": frizz, "Shape": 0.6, "Cumulative Offset": cumulative,
                                               "Seed": seed})
    if noise > 0:
        _modifier(ob, g["Hair Curves Noise"], {"Factor": 1.0, "Distance": noise, "Scale": noise_scale,
                                               "Cumulative Offset": cumulative, "Seed": seed})
    if curl > 0:
        _modifier(ob, g["Curl Hair Curves"], {"Factor": 1.0, "Radius": curl, "Frequency": 4.0, "Guide Distance": spread * 2.5,
                                              "Seed": seed})
    head = ob.parent if ob.parent is not None and ob.parent.type == "MESH" else None
    _keep_out(ob, head, cap, avoid)
    # `taper` is the profile's Shape. 0.5 (the node group's own default) thins each strand evenly from root to
    # tip: three quarters down it's a quarter as thick, so bangs over the forehead and the ends of long locks
    # rendered see-through (Cycles, measured on a hime cut against its sculpted reference). 0.1 keeps a strand
    # 60-100% thick down to the last few percent, then thins it to the tip. 0 = never thins.
    _modifier(ob, g["Set Hair Curve Profile"], {"Radius": strand_radius, "Shape": taper})
    if fade > 0:
        tip_fade(ob, fade=fade)
    if root_taper > 0:
        taper_roots(ob, length=root_taper, root=root_radius, variation=root_variation, stagger=root_stagger, seed=seed)
    if material:
        ob.data.materials.append(material)
    return ob


def _shape_collections(ob):
    """Read live collection pointers, which follow a section when it is renamed."""
    for md in ob.modifiers:
        ng = md.node_group if md.type == "NODES" else None
        it = ng and next((i for i in ng.interface.items_tree if getattr(i, "in_out", "") == "INPUT"
                          and i.name == "Shapes" and getattr(i, "socket_type", "") == "NodeSocketCollection"), None)
        if it is not None:
            coll = getattr(md.properties.inputs, it.identifier).value
            if coll is not None:
                yield coll


def grown_from(collection):
    """The live hair objects that grow from a section: their Shapes to Hair (hair()) reads the collection as its
    Shapes; strays too. A bake is a copy with that modifier applied: not one of them."""
    coll = bpy.data.collections[collection] if isinstance(collection, str) else collection
    return [ob for ob in bpy.data.objects if ob.type == "CURVES" and coll in _shape_collections(ob)]


KEEP = "HS Keep Share"


def keep_share_group():
    """Keeps a random share of the strands (Share 0..1), deleting the rest."""
    ng = bpy.data.node_groups.get(KEEP)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(KEEP, "GeometryNodeTree")
    io = ng.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    s = io.new_socket("Share", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.min_value, s.max_value = 0.07, 0.0, 1.0
    s.description = "The share of strands kept"
    io.new_socket("Seed", in_out="INPUT", socket_type="NodeSocketInt")
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")
    rnd = N("FunctionNodeRandomValue")
    rnd.data_type = "BOOLEAN"
    inv = N("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    L(_out(gin, "Share"), inv.inputs[1])
    L(inv.outputs[0], _in(rnd, "Probability"))
    L(_out(gin, "Seed"), _in(rnd, "Seed"))
    dele = N("GeometryNodeDeleteGeometry")
    dele.domain = "CURVE"
    L(_out(gin, "Geometry"), _in(dele, "Geometry"))
    L(_out(rnd, "Value"), _in(dele, "Selection"))
    L(dele.outputs[0], gout.inputs[0])
    return ng


CLEAR_OF = "HS Clear Of"


def clear_of_group():
    """Geometry Nodes: every strand with a point inside the Object (a closed mesh) or within Margin of it is deleted
    whole. Inside = a ray straight up first meets a face from behind: exact on thin shells, where the nearest face's
    normal flips at the edges and gives far points as inside. See clear_of()."""
    ng = current_group(CLEAR_OF, test=lambda g: any(n.bl_idname == "GeometryNodeRaycast" for n in g.nodes))
    if ng is not None:
        return ng
    # 1.2.64's nearest-normal test stays as it is for the hair that uses it (up to 1.2.165 it was rebuilt in place)
    ng = new_group(CLEAR_OF)
    ng.is_modifier = True
    io = ng.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    io.new_socket("Object", in_out="INPUT", socket_type="NodeSocketObject")
    s = io.new_socket("Margin", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.subtype = 0.0005, "DISTANCE"
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")
    info = N("GeometryNodeObjectInfo")
    info.transform_space = "RELATIVE"
    L(_out(gin, "Object"), info.inputs["Object"])
    pos = N("GeometryNodeInputPosition").outputs[0]
    prox = N("GeometryNodeProximity")
    prox.target_element = "FACES"
    L(info.outputs["Geometry"], prox.inputs[0])
    L(pos, prox.inputs["Sample Position"])
    near = N("FunctionNodeCompare")
    near.data_type, near.operation = "FLOAT", "LESS_THAN"
    L(prox.outputs["Distance"], near.inputs["A"])
    L(_out(gin, "Margin"), near.inputs["B"])
    ray = N("GeometryNodeRaycast")
    L(info.outputs["Geometry"], ray.inputs["Target Geometry"])
    L(pos, ray.inputs["Source Position"])
    ray.inputs["Ray Direction"].default_value = (0.0, 0.0, 1.0)
    ray.inputs["Ray Length"].default_value = 100.0
    up = N("ShaderNodeSeparateXYZ")
    L(ray.outputs["Hit Normal"], up.inputs[0])
    back = N("FunctionNodeCompare")
    back.data_type, back.operation = "FLOAT", "GREATER_THAN"
    L(up.outputs["Z"], back.inputs["A"])
    back.inputs["B"].default_value = 0.0
    inside = N("FunctionNodeBooleanMath")
    inside.operation = "AND"
    L(ray.outputs["Is Hit"], inside.inputs[0])
    L(back.outputs["Result"], inside.inputs[1])
    hit = N("FunctionNodeBooleanMath")
    hit.operation = "OR"
    L(inside.outputs[0], hit.inputs[0])
    L(near.outputs["Result"], hit.inputs[1])
    per = N("GeometryNodeFieldOnDomain")  # per POINT; the CURVE delete then means it: > 0 = any point in
    per.domain, per.data_type = "POINT", "FLOAT"
    L(hit.outputs[0], per.inputs[0])
    anyp = N("FunctionNodeCompare")
    anyp.data_type, anyp.operation = "FLOAT", "GREATER_THAN"
    L(per.outputs[0], anyp.inputs["A"])
    anyp.inputs["B"].default_value = 0.0
    dele = N("GeometryNodeDeleteGeometry")
    dele.domain = "CURVE"
    L(_out(gin, "Geometry"), _in(dele, "Geometry"))
    L(anyp.outputs["Result"], _in(dele, "Selection"))
    L(dele.outputs[0], gout.inputs[0])
    return ng


def clear_of(ob, target, margin=0.004):
    """Deletes every strand of `ob` that has a point inside `target` (a closed mesh object) or within `margin` of it,
    as a live modifier ("Clear Of") before the profile. For places no hair grows but a strand can drift into, loose
    hairs and baby hair: wrap each ear in its convex hull and nothing lies in the ear's bowl (hime: "nobody has baby
    hair in their ears", 2026-12-11). 4 mm keeps wisps out of the notch before the tragus too; 0.5 mm left them
    running into it. Returns the modifier."""
    md = _modifier(ob, clear_of_group(), {"Object": _ob(target), "Margin": margin}, name="Clear Of")
    names = [m.name for m in ob.modifiers]
    if "Set Hair Curve Profile" in names:
        ob.modifiers.move(names.index(md.name), names.index("Set Hair Curve Profile"))
    return md


def convex_hull(name, points, collection=None):
    """A closed convex mesh round world `points`, hidden from renders: a shell for clear_of() (an ear's vertices)."""
    import bmesh
    bm = bmesh.new()
    for p in points:
        bm.verts.new(Vector(p))
    res = bmesh.ops.convex_hull(bm, input=bm.verts[:])
    loose = {g for g in res["geom_interior"] + res["geom_unused"] if isinstance(g, bmesh.types.BMVert)}
    bmesh.ops.delete(bm, geom=list(loose), context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.get(name) or bpy.data.objects.new(name, me)
    ob.data = me
    if not ob.users_collection:
        (_collection(collection) if collection else bpy.context.scene.collection).objects.link(ob)
    ob.hide_render = True
    ob.display_type = "WIRE"
    return ob


def _mesh_guides(collection):
    """Guides the mesh locks in a collection give (one per creased root vertex)."""
    n = 0
    for o in bpy.data.collections[collection].all_objects:
        if o.type == "MESH" and "crease_edge" in o.data.attributes:
            cr = o.data.attributes["crease_edge"].data
            vs = set()
            for e, d in zip(o.data.edges, cr):
                if d.value > 0.5:
                    vs.update(e.vertices)
            n += len(vs)
    return n


def strays(name, collection=SHAPES, amount=2, spread=0.006, frizz=0.004, noise=0.006, curl=0.0015, trim=0.06, guides=6,
           points=24, strand_radius=0.000035, material=None, parent=None, seed=7, cap=None, avoid=None, share=None,
           viewport=0.1):
    """Loose hairs over the whole style: a sparse copy of the guides, pushed off the flow by strong
    frizz, noise and curl and cut to random lengths, so some strands leave their lock and end early.
    share: the share of them kept. By default all for curve locks (about 10 guides each); for mesh
    locks and hair cards, which give a guide per lengthwise edge (thousands), about one stray per 15
    guides, or they become a frizzy layer over the whole section.
    curl: 1.5 mm gives the gently waving flyaways of straight hair. 4 mm (the old default) coils each stray
    into a spring, and on straight hair combed back to a bun those read as a dark frizz over the ears (a hime
    wig, 2026-12-09). For curly hair pass the hair's own curl.
    viewport (1.2.182): the share of the `amount` copies the viewport shows, as hair()'s."""
    ob = hair(name, collection, guides=guides, points=points, fill=0.9, children=amount, spread=spread, clump=0.0, trim=trim,
              frizz=frizz, noise=noise, noise_scale=12.0, curl=curl, strand_radius=strand_radius, material=material,
              parent=parent, seed=seed, cap=cap, avoid=avoid, viewport=viewport)
    if share is None:
        share = 1.0 if _mesh_guides(collection) < 150 else 0.07
    if share < 1.0:
        md = _modifier(ob, keep_share_group(), {"Share": share, "Seed": seed}, name="Keep Share")
        names = [m.name for m in ob.modifiers]
        ob.modifiers.move(names.index("Keep Share"), 1)  # right after the guides, before the rest works on them
    ob[STRAYS_TAG] = True
    return ob


def baby_hair(name, surface, hairline_points, band=0.008, length=0.012, density=300000.0, flow=(0.0, 0.0, -1.0),
              fan=35.0, rise=0.25, frizz=None, curl=0.0, strand_radius=0.00003, material=None, seed=3, cap=None,
              avoid=None):
    """Short fine hairs along a hairline, lying along the skin, not standing out of it like stubble.
    Roots are scattered over `surface` near the hairline points (all within band/2 of the line, fewer
    out to band), `density` hairs per m². Each hair leaves the skin at a low angle, then lies down
    along it in the `flow` direction (down by default: down the forehead, the temples and the nape),
    each turned by up to `fan` degrees either way; `rise` is how high it arches, as a share of its
    length. Lengths vary from 60% to 120% of `length`.
    frizz and curl are capped at 10% of `length`: on a 1 cm hair, a couple of millimetres of either
    is a kink, and the hairline reads as bristles. frizz defaults to 6% of `length`.
    hairline_points: points along the forehead, temples, round the ears and the nape, where the
    scalp meets skin."""
    surf = bpy.data.objects[surface] if isinstance(surface, str) else surface
    mw = surf.matrix_world
    nm = mw.to_3x3().inverted().transposed()
    hl = [Vector(p) for p in hairline_points]
    dense = []
    for a, b in zip(hl, hl[1:]):  # treat the points as a polyline
        steps = max(1, int((b - a).length / (band * 0.25)))
        dense += [a.lerp(b, s / steps) for s in range(steps)]
    dense.append(hl[-1])
    from mathutils.kdtree import KDTree
    kd = KDTree(len(dense))
    for i, p in enumerate(dense):
        kd.insert(p, i)
    kd.balance()
    me = surf.data
    me.calc_loop_triangles()
    vco = [mw @ v.co for v in me.vertices]
    vno = [(nm @ v.normal).normalized() for v in me.vertices]
    rnd = random.Random(seed)
    down = Vector(flow).normalized()
    on_cap = _ob(cap) if cap is not None else None
    bvh = _face_tree(surf, bpy.context.evaluated_depsgraph_get())
    mwi = mw.inverted()
    curves = []
    for tri in me.loop_triangles:
        a, b, c = (vco[i] for i in tri.vertices)
        cen = (a + b + c) / 3
        d = kd.find(cen)[2]
        if d > band:
            continue
        w = 1.0 if d < band * 0.5 else 1 - (d - band * 0.5) / (band * 0.5)
        want = density * w * ((b - a).cross(c - a)).length * 0.5
        count = int(want) + (rnd.random() < want - int(want))
        na, nb, nc = (vno[i] for i in tri.vertices)
        for _ in range(count):
            u, v = rnd.random(), rnd.random()
            if u + v > 1:
                u, v = 1 - u, 1 - v
            root = a + (b - a) * u + (c - a) * v
            if on_cap is not None and (_nearest_on(on_cap, root) - root).length > 0.001:
                continue  # hair grows only from the cap: none on the bare skin past the hairline
            n = (na * (1 - u - v) + nb * u + nc * v).normalized()
            t = down - n * down.dot(n)
            if t.length < 1e-4:  # the flow runs straight into the skin here: any tangent
                t = n.orthogonal()
            t = t.normalized()
            # neighbours turn together (a smooth field about 3 cm across), plus a little of their own,
            # so the hairs flow in soft swirls rather than criss-crossing
            turn = fan * max(-1.0, min(1.0, 1.6 * mnoise.noise(root * 30.0 + Vector((seed, 0, 0))))) + rnd.uniform(-8, 8)
            t = Quaternion(n, math.radians(turn)) @ t
            L = length * rnd.uniform(0.6, 1.2)
            h = rise * rnd.uniform(0.6, 1.2)
            # 6 points: out of the skin at a low angle, over a low arch, the tip back near the skin
            pts = [root - n * 0.0003 + t * (L * s) + n * (L * h * math.sin(math.pi * min(1.0, s * 1.4)) * (1 - 0.6 * s))
                   for s in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)]
            if not _through(bvh, mwi, pts, n, slack=2.0 * min(0.06 * length if frizz is None else frizz, 0.1 * length)):
                curves.append(pts)
    ob = _curves_object(name, parent=surf)
    ob[BABY_TAG] = True  # (report(): it grows from no lock, so its direction is not measured against the shapes)
    if curves:
        ob.data.add_curves([6] * len(curves))
        ob.data.attributes["position"].data.foreach_set("vector", [x for cv in curves for p in cv for x in p])
    g = _assets()
    most = 0.1 * length
    frizz = 0.06 * length if frizz is None else min(frizz, most)
    if frizz > 0:
        _modifier(ob, g["Frizz Hair Curves"], {"Factor": 1.0, "Distance": frizz, "Shape": 0.8, "Cumulative Offset": False, "Seed": seed})
    if curl > 0:  # each hair curls on its own: a shared guide winds every hair nearby round one point (starbursts)
        _modifier(ob, g["Curl Hair Curves"], {"Factor": 1.0, "Radius": min(curl, most), "Frequency": 1.0, "Guide Distance": 0.0002,
                                              "Seed": seed})
    _keep_out(ob, surf, cap, avoid)
    _modifier(ob, g["Set Hair Curve Profile"], {"Radius": strand_radius, "Shape": 0.5})
    if material:
        ob.data.materials.append(material)
    return ob


def _through(bvh, mwi, pts, normal=None, slack=0.0):
    """Whether a baby hair would show through the surface (bvh in its object's space, mwi: world to it): lying down
    along the skin, hairs at the hairline round an ear ran into the ear (hime, 2026-12-11). Keep Out Of Head lifts the
    points that end up under the skin, but not the segments between them, so this lifts them the same way first and
    then looks for a segment still crossing: in a fold such as an ear's front it does, on the open scalp it does not.
    slack: the frizz to come, which moves each point up to that far: the path is tried again with every point that much
    nearer the skin (5 hairs still crossed the hime's ears without it). Also out: a hair rooted under an overhang, and
    one lying on a face turned well away from its root's (over the ear, it read as hair growing on the ear)."""
    loc = [mwi @ p for p in pts]
    loc[0] = loc[0].lerp(loc[1], 0.5)  # the root starts just under the skin

    def kept_out(path):  # as Keep Out Of Head leaves them: a point under the skin onto its nearest skin
        out = [path[0]]
        for q in path[1:]:
            co, no, _i, _d = bvh.find_nearest(q)
            out.append(co + no.normalized() * 0.0005 if co is not None and (q - co).dot(no) < 0.0005 else q)
        return out

    paths = [kept_out(loc)]
    if slack > 0:  # the frizz first (it runs before Keep Out): every point that much nearer the skin, or into it
        low = [loc[0]]
        for q in loc[1:]:
            co, no, _i, _d = bvh.find_nearest(q)
            low.append(q if co is None else q - no.normalized() * slack)
        paths.append(kept_out(low))
    loc = paths[0]
    for path in paths:
        for a, b in zip(path, path[1:]):
            d = b - a
            if d.length > 1e-9 and bvh.ray_cast(a, d.normalized(), d.length)[0] is not None:
                return True
    if normal is not None:
        nl = (mwi.to_3x3() @ Vector(normal)).normalized()
        if bvh.ray_cast(loc[0] + nl * 0.0003, nl, 0.006)[0] is not None:
            return True
        for q in loc[2:]:  # lying on another face of the head, turned well away from the root's: on the ear
            co, no, _i, d = bvh.find_nearest(q)
            if co is not None and d < 0.004 and no.normalized().dot(nl) < 0.8:
                return True
    return False


def scalp_hairline(scalp):
    """The hairline of a scalp mesh made to fit the head (a MetaHuman groom scalp, a hair cap): its
    longest open edge, as an ordered, closed list of world points, for baby_hair(). Shorter open
    edges are holes (round horns, say) and are left out. A scalp lying exactly on the head flickers
    against it in renders; lift it a fraction of a millimetre (a Displace modifier along the normal)."""
    import bmesh
    mw = scalp.matrix_world
    bm = bmesh.new()
    bm.from_mesh(scalp.data)
    adj = {}
    for e in bm.edges:
        if e.is_boundary:
            a, b = (v.index for v in e.verts)
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    co = {v.index: mw @ v.co for v in bm.verts}
    bm.free()
    loops, seen = [], set()
    for start in adj:
        if start in seen:
            continue
        loop, prev, cur = [start], None, start
        seen.add(start)
        while True:
            nxt = next((n for n in adj[cur] if n != prev and n not in seen), None)
            if nxt is None:
                break
            loop.append(nxt)
            seen.add(nxt)
            prev, cur = cur, nxt
        loops.append([co[i] for i in loop])
    if not loops:
        return []
    best = max(loops, key=lambda l: sum((l[i + 1] - l[i]).length for i in range(len(l) - 1)))
    return best + [best[0]]


# ---------------------------------------------------------------- hair cards from a card app

def _card_islands(bm):
    seen = set()
    for v in bm.verts:
        if v.index in seen:
            continue
        stack, isl = [v], []
        seen.add(v.index)
        while stack:
            x = stack.pop()
            isl.append(x)
            for e in x.link_edges:
                o = e.other_vert(x)
                if o.index not in seen:
                    seen.add(o.index)
                    stack.append(o)
        yield isl


def _card_sides(island):
    """A card's outline split at its four corners into four runs of boundary edges (None if not a grid)."""
    corners = [v for v in island if v.is_boundary and len(v.link_edges) == 2]
    if len(corners) != 4:
        return None
    start, cur, prev, run, sides = corners[0], corners[0], None, [], []
    while True:
        e = next(e for e in cur.link_edges if e.is_boundary and e.other_vert(cur) is not prev)
        run.append(e)
        prev, cur = cur, e.other_vert(cur)
        if cur.is_boundary and len(cur.link_edges) == 2:
            sides.append(run)
            run = []
            if cur is start:
                return sides


def _card_ends(sides, uv):
    """A card's two ends (indices into sides), root first. With UVs the ends are the sides along which
    V stays constant (V runs root to tip), the root the one with the higher V; without, the two shorter
    sides, the root the one with the lower vertex numbers. Shortest sides alone fail on square grids and
    on cards wider than they are long."""
    def vs(i):
        return {u for e in sides[i] for u in e.verts}
    if uv is not None:
        def vrange(i):
            v = [l[uv].uv[1] for u in vs(i) for l in u.link_loops]
            return max(v) - min(v), sum(v) / len(v)
        stats = {i: vrange(i) for i in range(4)}
        ends = sorted(range(4), key=lambda i: stats[i][0])[:2]
        return sorted(ends, key=lambda i: -stats[i][1])
    ends = sorted(range(4), key=lambda i: len(sides[i]))[:2]
    return sorted(ends, key=lambda i: min(u.index for u in vs(i)))


def crease_card_roots(ob):
    """Creases each card's root end (crease_edge = 1) so it converts with hair(). A card is a quad grid; its
    ends are the sides along which V stays constant, and the root is the end at the top of its UVs (V = 1),
    as card apps lay cards out (distance to the scalp can't tell: hair lying on the head has both ends
    near it). See _card_ends. Returns (cards, skipped)."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    layer = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    for e in bm.edges:
        e[layer] = 0.0
    uv = bm.loops.layers.uv.active
    cards = skipped = 0
    for isl in _card_islands(bm):
        sides = _card_sides(isl)
        if not sides:
            skipped += 1
            continue
        root = _card_ends(sides, uv)[0]
        for e in sides[root]:
            e[layer] = 1.0
        cards += 1
    bm.to_mesh(ob.data)
    ob.data.update()
    bm.free()
    return cards, skipped


def flip_card_roots(ob):
    """Swaps each card's root and tip (the creased end) on a card object, for cards whose UVs run the
    other way (crease_card_roots takes the end at the top of the UVs). Live hair follows. Returns the
    number of cards flipped."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    layer = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    uv = bm.loops.layers.uv.active
    n = 0
    for isl in _card_islands(bm):
        sides = _card_sides(isl)
        if not sides:
            continue
        ends = _card_ends(sides, uv)
        was = [i for i in ends if sides[i] and all(e[layer] > 0.5 for e in sides[i])]
        new = ends[1] if was == [ends[0]] else ends[0]   # the other end; from anything else, the usual root
        for i in range(4):
            for e in sides[i]:
                e[layer] = 1.0 if i == new else 0.0
        n += 1
    bm.to_mesh(ob.data)
    ob.data.update()
    bm.free()
    for h in bpy.data.objects:
        if h.type == "CURVES":
            h.update_tag()
    return n


def card_points(ob):
    """Points per guide for a card mesh: about one for every three rows along its cards (24 at least, 200
    at most), so woven braid cards keep their over-under and straight cards stay light."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    uv = bm.loops.layers.uv.active
    rows = 0
    for isl in _card_islands(bm):
        sides = _card_sides(isl)
        if sides:
            ends = set(_card_ends(sides, uv))
            rows = max(rows, max(len(s) for i, s in enumerate(sides) if i not in ends))   # along the card
    bm.free()
    return int(min(200, max(24, rows / 3)))


def _base_name(name):
    import re
    return re.sub(r"\.\d{3}$", "", name)


def cards_to_sections(objects, shapes=SHAPES, prefix="Cards "):
    """Hair cards made in a card app (each object a set of quad-grid cards), ready for hair():
    - Creases each card's root (crease_card_roots).
    - A card object brought in again (same name, or name.001) replaces the mesh of the one already in a
      section, so that section's live hair, and every setting on it, follows the new cards. The new copy
      is removed.
    - Any other gets its own section collection (prefix + name) under `shapes`: one hair object per
      card object, so each can be tuned on its own.
    Returns [(section collection name, "updated" | "new", points per guide)]."""
    root = _collection(shapes)  # (HairShapes: under the Hair Shapes project when there is one)
    out = []
    for ob in [o for o in objects if o.type == "MESH"]:
        base = _base_name(ob.name)
        old = next((o for c in root.children_recursive for o in c.objects  # (never a Hair Shapes group's own mesh)
                    if o.type == "MESH" and o is not ob and _base_name(o.name) == base and not o.get("hairmesh_type")),
                   None)
        crease_card_roots(ob)
        if old is not None:
            section = next(c for c in root.children_recursive if old.name in c.objects)
            old_mesh, old.data = old.data, ob.data
            old.matrix_world = ob.matrix_world.copy()
            bpy.data.objects.remove(ob)
            if old_mesh.users == 0:
                bpy.data.meshes.remove(old_mesh)
            for h in bpy.data.objects:
                if h.type == "CURVES":
                    h.update_tag()
            out.append((section.name, "updated", card_points(old)))
            continue
        name = prefix + base
        section = bpy.data.collections.get(name) or bpy.data.collections.new(name)
        if section.name not in root.children:
            root.children.link(section)
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        section.objects.link(ob)
        ob.display_type = "WIRE"
        out.append((section.name, "new", card_points(ob)))
    return out


THIN = "HS Thin Tips"
CLUMP_ATTR = "hs_clump"  # which clump a strand is in, written by big_clumps()
CLUMP_PULL_ATTR = "hs_clump_pull"  # how far each point is pulled into its clump, when big_clumps gathers near the tips


def thin_tips_group():
    """Point-cut tips: every strand is shortened by a random share of its length, skewed so most stay
    near full length and a few are cut a lot (Amount x random^Bias). It breaks up a blunt or stepped edge
    (the flat ends of cards, say) without thinning the whole lock like an even random trim. Clump Amount
    adds a cut shared by every strand of a clump (the hs_clump attribute big_clumps() writes), so whole
    clumps end at different lengths. An older copy in the file is left as it is (up to 1.2.165 it was rebuilt in
    place, its modifiers' settings lost); thin_tips() moves a hair on to this one."""
    ng = current_group(THIN, test=lambda g: any(getattr(i, "name", "") == "Clump Amount" for i in g.interface.items_tree))
    if ng is not None:
        return ng
    ng = new_group(THIN)  # an older one (no Clump Amount) stays as it is, for the hair that uses it
    io = ng.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    s = io.new_socket("Amount", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.min_value, s.max_value = 0.4, 0.0, 1.0
    s.description = "The most a strand is cut, as a share of its length"
    s = io.new_socket("Bias", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.min_value, s.max_value = 1.5, 1.0, 10.0
    s.description = "1 cuts strands by any amount evenly; higher keeps more of them near full length"
    s = io.new_socket("Clump Amount", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.min_value, s.max_value = 0.0, 0.0, 1.0
    s.description = "The most a whole clump is cut, as a share of its length (needs big_clumps' hs_clump)"
    io.new_socket("Seed", in_out="INPUT", socket_type="NodeSocketInt")
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")

    def math(op, a, b):
        n = N("ShaderNodeMath")
        n.operation = op
        for sock, v in zip(n.inputs, (a, b)):
            if isinstance(v, (int, float)):
                sock.default_value = v
            else:
                L(v, sock)
        return n.outputs[0]

    # per strand
    rnd = N("FunctionNodeRandomValue")
    rnd.data_type = "FLOAT"
    L(_out(gin, "Seed"), _in(rnd, "Seed"))
    strand_cut = math("MULTIPLY", math("POWER", _out(rnd, "Value"), _out(gin, "Bias")), _out(gin, "Amount"))
    # per clump: the random value seeded by the clump's number (each strand its own number without clumps)
    attr = N("GeometryNodeInputNamedAttribute")
    attr.data_type = "INT"
    _in(attr, "Name").default_value = CLUMP_ATTR
    idx = N("GeometryNodeInputIndex")
    pick = N("GeometryNodeSwitch")
    pick.input_type = "INT"
    L(_out(attr, "Exists"), _in(pick, "Switch"))
    L(idx.outputs[0], _in(pick, "False"))
    L(_out(attr, "Attribute"), _in(pick, "True"))
    crnd = N("FunctionNodeRandomValue")
    crnd.data_type = "FLOAT"
    L(pick.outputs[0], _in(crnd, "ID"))
    L(math("ADD", _out(gin, "Seed"), 101), _in(crnd, "Seed"))
    clump_cut = math("MULTIPLY", _out(crnd, "Value"), _out(gin, "Clump Amount"))
    # keep at least 5% of every strand
    end = math("MAXIMUM", math("SUBTRACT", 1.0, math("ADD", strand_cut, clump_cut)), 0.05)
    trim = N("GeometryNodeTrimCurve")
    L(_out(gin, "Geometry"), _in(trim, "Curve"))
    L(end, _in(trim, "End"))  # the factor End: a curve-domain field, one value per strand
    L(trim.outputs[0], gout.inputs[0])
    return ng


FADE = "HS Tip Fade"


def tip_fade_group():
    """Fades each strand out over the last Fade share of its length only: its radius stays as it is above that, then
    eases down to Tip (a share of it) at the end. The Profile's Shape (taper) thins the whole strand instead, so a
    whole lock gets thinner."""
    ng = bpy.data.node_groups.get(FADE)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(FADE, "GeometryNodeTree")
    ng.is_modifier = True
    io = ng.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    s = io.new_socket("Fade", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.min_value, s.max_value, s.subtype = 0.2, 0.0, 1.0, "FACTOR"
    s.description = "The share of each strand's length, at its end, that fades out"
    s = io.new_socket("Tip", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.min_value, s.max_value, s.subtype = 0.0, 0.0, 1.0, "FACTOR"
    s.description = "The radius at the very end, as a share of the radius above the fade"
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")
    par = N("GeometryNodeSplineParameter")
    left = N("ShaderNodeMath")                                       # what's left of the strand: 1 at the root, 0 at the tip
    left.operation = "SUBTRACT"
    left.inputs[0].default_value = 1.0
    L(_out(par, "Factor"), left.inputs[1])
    ease = N("ShaderNodeMapRange")
    ease.data_type, ease.interpolation_type, ease.clamp = "FLOAT", "SMOOTHSTEP", True
    L(left.outputs[0], _in(ease, "Value"))
    _in(ease, "From Min").default_value = 0.0
    L(_out(gin, "Fade"), _in(ease, "From Max"))
    L(_out(gin, "Tip"), _in(ease, "To Min"))
    _in(ease, "To Max").default_value = 1.0
    mul = N("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    L(N("GeometryNodeInputRadius").outputs[0], mul.inputs[0])
    L(_out(ease, "Result"), mul.inputs[1])
    setr = N("GeometryNodeSetCurveRadius")
    L(_out(gin, "Geometry"), _in(setr, "Curve"))
    L(mul.outputs[0], _in(setr, "Radius"))
    L(setr.outputs[0], gout.inputs[0])
    return ng


def tip_fade(ob, fade=0.2, tip=0.0):
    """Adds (or updates) a Tip Fade modifier on live hair, right after its Profile: each strand keeps its radius down
    to the last `fade` share of its length, then eases to `tip` of it at the end (see tip_fade_group()). With
    thin_tips' uneven lengths, the ends of a lock fade out into points while the lock stays full above them."""
    md = ob.modifiers.get("Tip Fade") or _modifier(ob, tip_fade_group(), {}, name="Tip Fade")
    _set_inputs(md, {"Fade": fade, "Tip": tip})
    names = [m.name for m in ob.modifiers]
    if "Set Hair Curve Profile" in names:
        i, j = names.index("Tip Fade"), names.index("Set Hair Curve Profile")
        ob.modifiers.move(i, j + 1 if i > j else j)
    return md


ROOT_TAPER = "HS Root Taper"
ROOT_TAPER_VERSION = 2  # 2 (1.2.172): Stagger and Stagger Limit; with Stagger 0 the same radii as the first
STAGGER_LIMIT = 0.25    # the most of a strand's own length its stagger takes, so short strands stay mostly full


def root_taper_group():
    """Soften the start of a strand by scaling its existing profile over a distance from the root. Each strand eases
    from Root (a share of its radius) to full width over Length, shortened by a random share up to Variation. With
    Stagger (version 2, 1.2.172) each strand first stays at Root for a random distance of 0 to Stagger along it, so
    the strands of an exposed hairline come in at different places and its edge is feathered, not ruler-sharp. The
    stagger is at most Stagger Limit of the strand's own length, so short hair stays mostly full. No point moves, and
    no strand is added, removed, lengthened or shortened. Length 0 changes nothing; Stagger 0 gives the radii of the
    first version. An older group in the file keeps its name and contents for the hair that uses it (1.2.166)."""
    ng = current_group(ROOT_TAPER, version=ROOT_TAPER_VERSION)
    if ng is not None:
        return ng
    ng = new_group(ROOT_TAPER, version=ROOT_TAPER_VERSION)  # an older one stays as it is, for the hair that uses it
    ng.is_modifier = True
    io = ng.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for name, default, subtype, desc in (
        ("Length", 0.005, "DISTANCE", "Distance from the root to full width. Zero leaves the profile unchanged"),
        ("Root", 0.1, "FACTOR", "Fraction of the strand radius at the root"),
        ("Variation", 0.5, "FACTOR", "Shorten the taper by up to this share, independently per strand"),
    ):
        socket = io.new_socket(name, in_out="INPUT", socket_type="NodeSocketFloat")
        socket.default_value, socket.min_value, socket.max_value = default, 0., 1.
        socket.subtype, socket.description = subtype, desc
    io.new_socket("Seed", in_out="INPUT", socket_type="NodeSocketInt")
    for name, default, subtype, desc in (
        ("Stagger", 0.0, "DISTANCE", "Each strand stays at Root width for a random distance up to this before its "
                                     "taper starts: a feathered edge instead of a sharp line. No root moves and no "
                                     "strand is added, cut or removed. 0: off"),
        ("Stagger Limit", STAGGER_LIMIT, "FACTOR", "The most of each strand's own length the stagger takes, so short "
                                                   "strands stay mostly full"),
    ):
        socket = io.new_socket(name, in_out="INPUT", socket_type="NodeSocketFloat")
        socket.default_value, socket.min_value, socket.max_value = default, 0., 1.
        socket.subtype, socket.description = subtype, desc
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")

    def math_node(op, a, b):
        node = N("ShaderNodeMath")
        node.operation = op
        for sock, v in zip(node.inputs, (a, b)):
            if isinstance(v, (int, float)):
                sock.default_value = v
            else:
                L(v, sock)
        return node.outputs[0]

    index = _out(N("GeometryNodeCurveOfPoint"), "Curve Index")
    # Sample a single distance for each strand. Varying this per point would give the strand a beaded profile.
    rnd = N("FunctionNodeRandomValue")
    rnd.data_type = "FLOAT"
    L(index, _in(rnd, "ID"))
    L(_out(gin, "Seed"), _in(rnd, "Seed"))
    L(_out(gin, "Variation"), _in(rnd, "Max"))
    length = math_node("MULTIPLY", math_node("SUBTRACT", 1., _out(rnd, "Value")), _out(gin, "Length"))
    # The stagger: a random number of its own per strand (another seed), at most Stagger Limit of the strand's own
    # length, and none while Length is 0 (which leaves the profile as it is). With Stagger 0 the start is exactly 0
    # and the end exactly the length above: the first version's radii.
    rnd2 = N("FunctionNodeRandomValue")
    rnd2.data_type = "FLOAT"
    L(index, _in(rnd2, "ID"))
    L(math_node("ADD", _out(gin, "Seed"), 7919.), _in(rnd2, "Seed"))
    most = math_node("MINIMUM", _out(gin, "Stagger"),
                     math_node("MULTIPLY", _out(N("GeometryNodeSplineLength"), "Length"), _out(gin, "Stagger Limit")))
    start = math_node("MULTIPLY", math_node("MULTIPLY", _out(rnd2, "Value"), most),
                      math_node("GREATER_THAN", _out(gin, "Length"), 0.))
    end = math_node("ADD", start, length)
    along = _out(N("GeometryNodeSplineParameter"), "Length")
    ease = N("ShaderNodeMapRange")
    ease.data_type, ease.interpolation_type, ease.clamp = "FLOAT", "SMOOTHSTEP", True
    L(along, _in(ease, "Value"))
    L(start, _in(ease, "From Min"))
    L(end, _in(ease, "From Max"))
    L(_out(gin, "Root"), _in(ease, "To Min"))
    _in(ease, "To Max").default_value = 1.
    setr = N("GeometryNodeSetCurveRadius")
    L(_out(gin, "Geometry"), _in(setr, "Curve"))
    L(math_node("LESS_THAN", along, end), _in(setr, "Selection"))
    L(math_node("MULTIPLY", N("GeometryNodeInputRadius").outputs[0], _out(ease, "Result")), _in(setr, "Radius"))
    L(setr.outputs[0], gout.inputs[0])
    return ng


def _has_input(group, name):
    return group is not None and any(getattr(i, "in_out", "") == "INPUT" and getattr(i, "name", "") == name
                                     for i in group.interface.items_tree)


def _held_value(md, name):
    """a node modifier's input value by name, or None when its group has no such input"""
    sock = next((i for i in md.node_group.interface.items_tree
                 if getattr(i, "in_out", "") == "INPUT" and getattr(i, "name", "") == name), None)
    held = getattr(md.properties.inputs, sock.identifier, None) if sock is not None else None
    return held.value if held is not None else None


def taper_roots(ob, length=0.005, root=0.1, variation=0.5, seed=0, stagger=0.0, stagger_limit=None):
    """Ease each strand from a fraction of its radius to full width over at most length metres.
    Update in place. The roots stay attached and the existing profile and tip fade still apply.
    stagger (1.2.172): each strand first stays at `root` width for a random 0 to `stagger` metres along it, so an
    exposed hairline feathers instead of starting on one line; never more than `stagger_limit` (0.25 by default) of
    the strand's own length. Roots, strand counts, lengths, tips and the shapes are not touched.
    A setting given as None keeps the modifier's value (on a new modifier, the group's default).
    Hair whose Root Taper has an older group (before 1.2.172, no Stagger) keeps it unless a stagger over 0 is asked
    for: then this hair's modifier alone moves to the current group, its Length, Root, Variation and Seed kept. The
    older group itself is never changed or renamed. Returns the modifier."""
    md = ob.modifiers.get("Root Taper")
    if md is None:
        md = _modifier(ob, root_taper_group(), {}, name="Root Taper")
    elif md.type == "NODES" and not _has_input(md.node_group, "Stagger") and (stagger or 0.0) > 0.0:
        kept = {k: _held_value(md, k) for k in ("Length", "Root", "Variation", "Seed")}
        md.node_group = root_taper_group()
        _set_inputs(md, {k: v for k, v in kept.items() if v is not None})
    vals = {"Length": length, "Root": root, "Variation": variation, "Seed": seed}
    if _has_input(md.node_group, "Stagger"):
        vals.update({"Stagger": stagger, "Stagger Limit": stagger_limit})
    _set_inputs(md, {k: v for k, v in vals.items() if v is not None})
    names = [m.name for m in ob.modifiers]
    after = max((names.index(n) for n in ("Set Hair Curve Profile", "Tip Fade") if n in names), default=-1)
    if after >= 0:
        i = names.index(md.name)
        ob.modifiers.move(i, after + 1 if i > after else after)
    return md


def root_taper_points(ob, share=0.5):
    """How many points of each strand of live hair `ob` its Root Taper covers (1.2.172), read off the strands as
    Blender evaluates them now (at the viewport share of the children). A taper with no point between the root and
    its Length fades in one step, from the root's thin width straight to full width at the next point, and reads as
    a hard edge whatever Root, Variation and Stagger say. Changes nothing. None when the hair has no Root Taper, its
    Length is 0, or it is not evaluated (disabled in viewports, or in an excluded collection).
    Returns {"length": the taper's Length, "stagger", "strands", "step": the median distance from a root to the next
    point, "strand": the median strand length, "points": the median points a strand, "inside": the median number of
    points strictly between the root and Length, "one_point": the strands with none there, "share": their share of
    all, "hint": '' or, when at least `share` of the strands have none there, the Points or Length that would give
    the taper about three points}. Length is the longest a fade is: Variation shortens some strands' fades."""
    md = ob.modifiers.get("Root Taper")
    if md is None or md.type != "NODES" or md.node_group is None:
        return None
    length = _held_value(md, "Length") or 0.0
    if length <= 0:
        return None
    stagger = _held_value(md, "Stagger") or 0.0
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    if not ev.is_evaluated:
        return None
    cv = ev.data
    n, m = len(cv.curves), len(cv.points)
    if n == 0 or m == 0:
        return None
    offs = np.zeros(n + 1, dtype=np.int32)
    cv.curve_offset_data.foreach_get("value", offs)
    pos = np.zeros(m * 3, dtype=np.float32)
    cv.attributes["position"].data.foreach_get("vector", pos)
    pos = pos.reshape(-1, 3).astype(np.float64)
    starts, counts = offs[:-1].astype(np.int64), np.diff(offs).astype(np.int64)
    seg = np.zeros(m)
    seg[1:] = np.linalg.norm(pos[1:] - pos[:-1], axis=1)
    seg[starts[counts > 0]] = 0.0                                   # (no step from one strand into the next)
    run = np.cumsum(seg)
    along = run - np.repeat(run[np.minimum(starts, m - 1)], counts)  # each point's distance from its own root
    inside = np.zeros(n, dtype=np.int64)
    np.add.at(inside, np.repeat(np.arange(n), counts), (along > 0.0) & (along < length))
    ok = counts >= 2
    first = seg[np.minimum(starts + 1, m - 1)]
    strand = along[np.maximum(starts + counts - 1, 0)]
    one = int(np.count_nonzero(ok & (inside == 0)))
    out = {"length": length, "stagger": stagger, "strands": n,
           "step": float(np.median(first[ok])) if ok.any() else 0.0,
           "strand": float(np.median(strand[ok])) if ok.any() else 0.0,
           "points": int(np.median(counts)), "inside": int(np.median(inside)),
           "one_point": one, "share": one / n, "hint": ""}
    if out["share"] >= share and out["step"] > 0:
        pts = out["points"]
        want = int(math.ceil((pts - 1) * out["step"] * 3.0 / length)) + 1

        def mm(v):
            return f"{v * 1000:.1f}".rstrip("0").rstrip(".")
        out["hint"] = (f"{ob.name}: Root taper {mm(length)} mm has no point inside it on "
                       f"{round(out['share'] * 100)}% of the strands (points {mm(out['step'])} mm apart), so it fades "
                       "in one step. " + (f"Points {want} (now {pts}), or " if want <= 100 else "")
                       + f"Root taper {mm(out['step'] * 3)} mm or more, would give it about 3 points")
    return out


TIP_MAP = "HS Lock Tip Map"
TIPS = "HS Lock Tips"
TIP_MAP_VERSION = TIPS_VERSION = 1
TIP_TO = "hs_tip_to"      # per point: where the middle of its lock is at this point, seen along the lock from its tip
TIP_LEFT = "hs_tip_left"  # per point: how far it is, along the lock, to the lock's tip (m)
TIP_PULL = "hs_tip_pull"  # per strand: 1 when it belongs to its lock's tip, 0 when it ends too far off to the side


class _GeoNodes:
    """Short forms for building a node group: math, vectors, a smooth step, a switch, captured fields."""

    def __init__(self, ng):
        self.new, self.link = ng.nodes.new, ng.links.new

    def feed(self, sock, v):
        if isinstance(v, (int, float)):
            sock.default_value = v
        elif v is not None:
            self.link(v, sock)

    def node(self, kind, _set=None, **inputs):
        n = self.new(kind)
        for k, v in (_set or {}).items():
            setattr(n, k, v)
        for k, v in inputs.items():
            self.feed(_in(n, k.replace("_", " ")), v)
        return n

    def math(self, op, a, b=None, clamp=False):
        n = self.new("ShaderNodeMath")
        n.operation, n.use_clamp = op, clamp
        self.feed(n.inputs[0], a)
        self.feed(n.inputs[1], b)
        return n.outputs[0]

    def imath(self, op, a, b):
        n = self.new("FunctionNodeIntegerMath")
        n.operation = op
        self.feed(n.inputs[0], a)
        self.feed(n.inputs[1], b)
        return n.outputs[0]

    def vec(self, op, a, b):
        n = self.new("ShaderNodeVectorMath")
        n.operation = op
        self.feed(n.inputs[0], a)
        self.feed(_in(n, "Scale") if op == "SCALE" else n.inputs[1], b)
        return _out(n, "Value" if op == "DISTANCE" else "Vector")

    def smooth(self, v, lo, hi):
        """0 at lo, 1 at hi, level at both"""
        n = self.new("ShaderNodeMapRange")
        n.data_type, n.interpolation_type, n.clamp = "FLOAT", "SMOOTHSTEP", True
        for name, x in (("Value", v), ("From Min", lo), ("From Max", hi)):
            self.feed(_in(n, name), x)
        return _out(n, "Result")

    def pick(self, kind, on, yes, no):
        n = self.new("GeometryNodeSwitch")
        n.input_type = kind
        self.feed(_in(n, "Switch"), on)
        self.feed(_in(n, "False"), no)
        self.feed(_in(n, "True"), yes)
        return n.outputs[0]

    def sums(self, v, group, domain, kind="FLOAT"):
        n = self.new("GeometryNodeAccumulateField")
        n.data_type, n.domain = kind, domain
        self.feed(_in(n, "Value"), v)
        self.feed(_in(n, "Group ID"), group)
        return n

    def lowest(self, v, group, domain, out="Min"):
        n = self.new("GeometryNodeFieldMinAndMax")
        n.data_type, n.domain = "FLOAT", domain
        self.feed(_in(n, "Value"), v)
        self.feed(_in(n, "Group ID"), group)
        return _out(n, out)

    def keep(self, geo, domain, **fields):
        """Captures fields (name=(type, field)). Returns the geometry and the kept fields in order."""
        n = self.new("GeometryNodeCaptureAttribute")
        n.domain = domain
        for name, (kind, _v) in fields.items():
            n.capture_items.new(kind, name)
        self.link(geo, n.inputs[0])
        for name, (_kind, v) in fields.items():
            self.feed(_in(n, name), v)
        return [n.outputs[0]] + [_out(n, name) for name in fields]

    def curve_point(self, sort, curve=None):
        """the index of the strand's point number `sort` (a field over its points; -1: its last)"""
        n = self.new("GeometryNodePointsOfCurve")
        if curve is not None:
            self.link(curve, _in(n, "Curve Index"))
        self.feed(_in(n, "Sort Index"), sort)
        return _out(n, "Point Index")

    def at(self, v, index, kind="FLOAT"):
        n = self.new("GeometryNodeFieldAtIndex")
        n.data_type, n.domain = kind, "POINT"
        self.link(v, _in(n, "Value"))
        self.link(index, _in(n, "Index"))
        return n.outputs[0]

    def along(self, curves, length, curve):
        """the position `length` m along curve number `curve`"""
        n = self.new("GeometryNodeSampleCurve")
        n.mode, n.use_all_curves = "LENGTH", False
        self.link(curves, _in(n, "Curves"))
        self.feed(_in(n, "Length"), length)
        self.link(curve, _in(n, "Curve Index"))
        return _out(n, "Position")


def _group_inputs(ng, rows):
    ng.is_modifier = True
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for name, kind, default, lo, hi, subtype, desc in rows:
        s = ng.interface.new_socket(name, in_out="INPUT", socket_type="NodeSocket" + kind)
        s.description = desc
        if default is not None:
            s.default_value = default
        if hi is not None:
            s.min_value, s.max_value = lo, hi
        if subtype:
            s.subtype = subtype
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")


def tip_map_group():
    """Geometry Nodes, on the guides straight out of Shapes to Hair: finds each lock's tip and its middle course, for
    Lock Tips (tips_group()) to gather the strands to, and carries guides that end early on to the tip.
    A lock is one connected piece of the shapes (a mesh island, or one curve): each guide belongs to the piece its
    halfway point is nearest to; with One Tip, all the hair is one lock. The tip is where most of its long guides end.
    The course is the average, point by point, of every guide that ends there too (within 5% of the longest one's
    length, fading out by 10%), so it keeps the lock's own arc.
    A guide that stops short on the side of the lock (its end within Gather of the course, over 5% of the course short
    of the tip) goes on along the course by the share Carry On of what is missing, its distance to the course easing
    away towards the tip. It bends off its own path only from 0.6 x the missing length before its old end. It keeps its root
    and its number of points, now spread over the greater length. Every other guide keeps its points exactly.
    A guide that ends farther than Gather from the course has another tip of its own: it is left alone, fading in
    up to 1.5 x Gather. Every guide needs the same number of points, as Shapes to Hair gives them."""
    ng = current_group(TIP_MAP, version=TIP_MAP_VERSION)
    if ng is not None:
        return ng
    ng = new_group(TIP_MAP, version=TIP_MAP_VERSION)
    _group_inputs(ng, (
        ("Shapes", "Collection", None, None, None, None, "The shapes the hair grows from: each connected piece is a lock"),
        ("One Tip", "Bool", False, None, None, None, "All of this hair is one lock with one tip"),
        ("Gather", "Float", 0.03, 0.0, 1.0, "DISTANCE", "Strands that end farther than this from the middle of their "
                                                        "lock keep their own ends"),
        ("Carry On", "Float", 1.0, 0.0, 1.0, "FACTOR", "How far strands that stop early on the side of the lock go on "
                                                       "to its tip. 0: they end where they ended"),
    ))
    T = _GeoNodes(ng)
    gin, gout = T.new("NodeGroupInput"), T.new("NodeGroupOutput")
    # the shapes as pieces: the meshes, and a thin tube round every curve
    coll = T.node("GeometryNodeCollectionInfo", {"transform_space": "RELATIVE"}, Collection=_out(gin, "Shapes"))
    _in(coll, "Separate Children").default_value = False
    real = T.node("GeometryNodeRealizeInstances", Geometry=coll.outputs[0])
    sep = T.new("GeometryNodeSeparateComponents")
    T.link(real.outputs[0], sep.inputs[0])
    ring = T.node("GeometryNodeCurvePrimitiveCircle", {"mode": "RADIUS"}, Radius=1.0)
    _in(ring, "Resolution").default_value = 6
    tube = T.node("GeometryNodeCurveToMesh", Curve=_out(sep, "Curve"), Profile_Curve=_out(ring, "Curve"),
                  Scale=T.new("GeometryNodeInputRadius").outputs[0])
    pieces = T.new("GeometryNodeJoinGeometry")
    T.link(tube.outputs[0], pieces.inputs[0])
    T.link(_out(sep, "Mesh"), pieces.inputs[0])
    _drop_previews(ng)                                              # a lock shown as a tube counts once, by its curve
    shapes, piece = T.keep(pieces.outputs[0], "POINT",
                           Piece=("FLOAT", _out(T.new("GeometryNodeInputMeshIsland"), "Island Index")))

    pos = T.new("GeometryNodeInputPosition").outputs[0]
    size = T.new("GeometryNodeSplineLength")
    count = _out(size, "Point Count")
    last = T.math("SUBTRACT", count, 1.0)
    near = T.node("GeometryNodeSampleNearestSurface", {"data_type": "FLOAT"}, Mesh=shapes, Value=piece,
                  Sample_Position=T.at(pos, T.curve_point(T.math("FLOOR", T.math("DIVIDE", count, 2.0))), "FLOAT_VECTOR"))
    lock = T.pick("INT", _out(gin, "One Tip"), 0, T.math("ROUND", _out(near, "Value")))
    geo, end, length, lock = T.keep(_out(gin, "Geometry"), "CURVE",
                                    End=("VECTOR", T.at(pos, T.curve_point(last), "FLOAT_VECTOR")),
                                    Length=("FLOAT", _out(size, "Length")), Lock=("INT", lock))
    # each lock's tip: where most of its long guides end. The guide that ends nearest the average of all the ends, the
    # long ones counting for most, gives it (the first of any tie; never one under 0.6 of the longest)
    geo, longest = T.keep(geo, "CURVE", Longest=("FLOAT", T.math("MAXIMUM", T.lowest(length, lock, "CURVE", "Max"), 1e-6)))
    part = T.math("DIVIDE", length, longest)
    weigh = T.math("POWER", part, 8.0)
    centre = T.vec("SCALE", _out(T.sums(T.vec("SCALE", end, weigh), lock, "CURVE", "FLOAT_VECTOR"), "Total"),
                   T.math("DIVIDE", 1.0, _out(T.sums(weigh, lock, "CURVE"), "Total")))
    far = T.math("ADD", T.vec("DISTANCE", end, centre), T.math("MULTIPLY", T.math("LESS_THAN", part, 0.6), 1000.0))
    geo, far = T.keep(geo, "CURVE", Far=("FLOAT", far))
    best = T.math("COMPARE", far, T.lowest(far, lock, "CURVE"))
    best.node.inputs[2].default_value = 0.0
    first = T.math("MULTIPLY", best, T.math("LESS_THAN", _out(T.sums(best, lock, "CURVE"), "Trailing"), 0.5))
    tip = _out(T.sums(T.vec("SCALE", end, first), lock, "CURVE", "FLOAT_VECTOR"), "Total")
    off = T.math("DIVIDE", T.vec("DISTANCE", end, tip), longest)
    geo, share = T.keep(geo, "CURVE", Share=("FLOAT", T.math("SUBTRACT", 1.0, T.smooth(off, 0.05, 0.10))))
    geo, total = T.keep(geo, "CURVE", Total=("FLOAT", _out(T.sums(share, lock, "CURVE"), "Total")))
    # the course: their average at each point number. Every guide of the lock is laid on it for the measuring
    of = T.new("GeometryNodeCurveOfPoint")
    mine, number = _out(of, "Curve Index"), _out(of, "Index in Curve")
    each = T.imath("ADD", T.imath("MULTIPLY", lock, 4096), number)
    mid = T.sums(T.vec("SCALE", pos, share), each, "POINT", "FLOAT_VECTOR")
    mid = T.vec("SCALE", _out(mid, "Total"), T.math("DIVIDE", 1.0, T.math("MAXIMUM", total, 1e-6)))
    grown, own, course = T.keep(geo, "POINT", Own=("VECTOR", pos), Course=("VECTOR", mid))
    laid = T.node("GeometryNodeSetPosition", Geometry=grown, Position=course).outputs[0]
    laid, there = T.keep(laid, "POINT", There=("FLOAT", _out(T.new("GeometryNodeSplineParameter"), "Length")))
    laid, whole = T.keep(laid, "CURVE", Whole=("FLOAT", _out(T.new("GeometryNodeSplineLength"), "Length")))
    # where along the course each guide ends: at the course's point nearest its end
    gap = T.vec("DISTANCE", end, course)
    side = T.lowest(gap, mine, "POINT")
    here = T.math("SUBTRACT", 1.0, T.math("GREATER_THAN", gap, side))
    stop = T.math("DIVIDE", _out(T.sums(T.math("MULTIPLY", there, here), mine, "POINT"), "Total"),
                  T.math("MAXIMUM", _out(T.sums(here, mine, "POINT"), "Total"), 1.0))
    laid, side, stop = T.keep(laid, "POINT", Side=("FLOAT", side), Stop=("FLOAT", stop))
    gather = _out(gin, "Gather")
    pull = T.math("SUBTRACT", 1.0, T.smooth(side, gather, T.math("ADD", T.math("MULTIPLY", gather, 1.5), 1e-6)))
    missing = T.math("SUBTRACT", whole, stop)
    more = T.math("MULTIPLY", T.math("MULTIPLY", missing, _out(gin, "Carry On")), pull)
    short = T.math("MULTIPLY", T.math("GREATER_THAN", missing, T.math("MULTIPLY", whole, 0.05)),
                   T.math("GREATER_THAN", more, 1e-6))
    laid, pull, missing, more, short = T.keep(laid, "POINT", Pull=("FLOAT", pull), Missing=("FLOAT", missing),
                                              More=("FLOAT", more), Short=("FLOAT", short))
    # a short guide's points, spread over its length and what it goes on for (all lengths from its root)
    t = T.math("DIVIDE", number, T.math("MAXIMUM", last, 1.0))
    run = T.math("MULTIPLY", t, T.math("ADD", length, more))
    full = T.math("ADD", length, missing)
    left = T.math("SUBTRACT", full, run)                            # to the tip
    mid = T.along(laid, T.math("SUBTRACT", whole, T.math("MINIMUM", left, whole)), mine)
    old = T.along(grown, T.math("MINIMUM", run, length), mine)
    aside = T.pick("VECTOR", T.math("GREATER_THAN", run, length), T.vec("SUBTRACT", end, T.along(laid, stop, mine)),
                   T.vec("SUBTRACT", old, mid))
    bend = T.math("MINIMUM", T.math("MULTIPLY", missing, 1.6), T.math("MULTIPLY", full, 0.75))
    moved = T.vec("ADD", mid, T.vec("SCALE", aside, T.smooth(left, 0.0, T.math("MAXIMUM", bend, 1e-6))))
    moved = T.pick("VECTOR", T.math("LESS_THAN", left, bend), moved, old)
    to = T.pick("VECTOR", short, mid, course)
    left = T.pick("FLOAT", short, left, T.math("SUBTRACT", whole, there))
    around = T.math("MAXIMUM", T.math("MULTIPLY", T.math("MINIMUM", length, more), 0.7), 1e-6)
    soft = T.math("SUBTRACT", 1.0, T.math("DIVIDE", T.math("ABSOLUTE", T.math("SUBTRACT", run, length)), around),
                  clamp=True)
    laid, to, left, soft = T.keep(laid, "POINT", To=("VECTOR", to), Left=("FLOAT", left),
                                  Soft=("FLOAT", T.math("MULTIPLY", soft, short)))
    geo = T.node("GeometryNodeSetPosition", Geometry=laid, Position=T.pick("VECTOR", short, moved, own)).outputs[0]
    # round the turn where the guide used to end
    blur = T.node("GeometryNodeBlurAttribute", {"data_type": "FLOAT_VECTOR"}, Value=pos, Weight=soft)
    _in(blur, "Iterations").default_value = 16
    geo = T.node("GeometryNodeSetPosition", Geometry=geo, Selection=T.math("GREATER_THAN", soft, 0.0),
                 Position=_out(blur, "Value")).outputs[0]
    for name, kind, domain, v in ((TIP_TO, "FLOAT_VECTOR", "POINT", to), (TIP_LEFT, "FLOAT", "POINT", left),
                                  (TIP_PULL, "FLOAT", "CURVE", pull)):
        store = T.node("GeometryNodeStoreNamedAttribute", {"data_type": kind, "domain": domain}, Geometry=geo, Value=v)
        _in(store, "Name").default_value = name
        geo = store.outputs[0]
    T.link(geo, gout.inputs[0])
    return ng


def tips_group():
    """Geometry Nodes, after the frizz and noise: gathers each lock to one tip over the last Length of it. Every point
    comes closer to the middle course of its own lock (from Lock Tip Map) at the same distance from the tip, so the
    lock narrows along its own arc; nothing is straightened, and the scatter of the children, clumps, frizz and noise
    narrows with it. Width is the share of the lock's width left at the very tip. Shape goes from a full end that comes
    to a point late (0) to a long thin one (1); both start without a corner. At most three quarters of a lock take part, so roots
    stay. Points before that, and strands the map leaves out, keep their positions exactly. No strand or point is
    added or removed; the Profile after it tapers each strand along its new course. Without a Lock Tip Map before it
    nothing changes."""
    ng = current_group(TIPS, version=TIPS_VERSION)
    if ng is not None:
        return ng
    ng = new_group(TIPS, version=TIPS_VERSION)
    _group_inputs(ng, (
        ("Length", "Float", 0.06, 0.0, 10.0, "DISTANCE", "The lock narrows over this last part of it. 0: off"),
        ("Width", "Float", 0.06, 0.0, 1.0, "FACTOR", "The share of the lock's own width left at its tip. 0: one point"),
        ("Shape", "Float", 0.5, 0.0, 1.0, "FACTOR", "0: full, coming to a point late. 1: a long, thin tip"),
        ("Amount", "Float", 1.0, 0.0, 1.0, "FACTOR", "How much of it applies. 0: the hair as it was"),
    ))
    T = _GeoNodes(ng)
    gin, gout = T.new("NodeGroupInput"), T.new("NodeGroupOutput")

    def named(name, kind):
        n = T.new("GeometryNodeInputNamedAttribute")
        n.data_type = kind
        _in(n, "Name").default_value = name
        return n

    to, left = named(TIP_TO, "FLOAT_VECTOR"), _out(named(TIP_LEFT, "FLOAT"), "Attribute")
    root = T.at(left, T.curve_point(0, _out(T.new("GeometryNodeCurveOfPoint"), "Curve Index")))
    reach = T.math("MINIMUM", _out(gin, "Length"), T.math("MULTIPLY", root, 0.75))
    x = T.math("DIVIDE", left, T.math("MAXIMUM", reach, 1e-6), clamp=True)
    rest = T.math("SUBTRACT", 1.0, x)
    shape = _out(gin, "Shape")
    wide = T.math("ADD", T.math("MULTIPLY", T.math("SUBTRACT", 1.0, T.math("MULTIPLY", rest, rest)),
                                T.math("SUBTRACT", 1.0, shape)), T.math("MULTIPLY", T.smooth(x, 0.0, 1.0), shape))
    k = T.math("MULTIPLY", T.math("SUBTRACT", 1.0, wide), T.math("SUBTRACT", 1.0, _out(gin, "Width")))
    k = T.math("MULTIPLY", k, T.math("MULTIPLY", _out(named(TIP_PULL, "FLOAT"), "Attribute"), _out(gin, "Amount")))
    on = T.math("MULTIPLY", T.math("MULTIPLY", _out(to, "Exists"), T.math("GREATER_THAN", _out(gin, "Length"), 0.0)),
                T.math("MULTIPLY", T.math("LESS_THAN", x, 1.0), T.math("GREATER_THAN", k, 0.0)))
    pos = T.new("GeometryNodeInputPosition").outputs[0]
    geo = T.node("GeometryNodeSetPosition", Geometry=_out(gin, "Geometry"), Selection=on,
                 Offset=T.vec("SCALE", T.vec("SUBTRACT", _out(to, "Attribute"), pos), k)).outputs[0]
    for name in (TIP_TO, TIP_LEFT, TIP_PULL):
        clean = T.node("GeometryNodeRemoveAttribute", Geometry=geo)
        _in(clean, "Name").default_value = name
        geo = clean.outputs[0]
    T.link(geo, gout.inputs[0])
    return ng


def _tip_modifiers(ob):
    """The hair's (Lock Tip Map, Lock Tips), None for one it lacks. Raises when a modifier of someone else's has the name."""
    out = []
    for name, base in (("Lock Tip Map", TIP_MAP), ("Lock Tips", TIPS)):
        md = ob.modifiers.get(name)
        if md is not None and not (md.type == "NODES" and md.node_group and is_group(md.node_group, base)):
            raise ValueError(f"{ob.name}: its modifier {name} is not the add-on's, rename it first")
        out.append(md)
    return out


def point_tips(ob, length=None, width=None, shape=None, amount=None, carry=None, gather=None, one_tip=None):
    """Brings each lock of live hair to one fine, curved tip (1.2.183), with two modifiers that come off again without
    a trace (remove_point_tips()). For hair whose lock stays as wide as a brush to its end, or whose side is ragged
    where strands stop early, whatever its strands' own taper: Tip Fade and the Profile thin each strand, Thin Tips
    shortens it, and the clumps gather it to one of many small points a few millimetres apart; none narrows the lock.
    length (0.06 m): the last part of the lock that narrows. width (0.06): the share of its width left at the tip.
    shape (0.5): 0 full, 1 long and thin. amount (1): how much of it applies. carry (1): how far strands that stop
    early on the side of the lock go on to the tip. gather (0.03 m): strands ending farther than this from the middle
    of the lock keep their own ends (a second tip). one_tip (False): all the hair is one lock, else each connected
    piece of the shapes. A setting given as None keeps the modifier's value (on new modifiers, the values above).
    See tip_map_group() and tips_group(). Only this hair changes; the shapes, the other modifiers and their settings
    do not. Call it again after clumps or noise are added, to put the two back in their places.
    Raises ValueError, changing nothing, on anything but live hair. Returns (Lock Tip Map, Lock Tips)."""
    ob = _ob(ob)
    if ob.type != "CURVES" or ob.library is not None or ob.override_library is not None:
        raise ValueError(f"{ob.name} is not hair of this file")
    core = ob.modifiers[0] if ob.modifiers else None
    if core is None or core.type != "NODES" or not core.node_group or not is_group(core.node_group, CORE):
        raise ValueError(f"{ob.name} is not live hair: its first modifier is not Shapes to Hair")
    tip_map, tips = _tip_modifiers(ob)
    if tip_map is None:
        tip_map = _modifier(ob, tip_map_group(), {"Shapes": _held_value(core, "Shapes")}, name="Lock Tip Map")
    if tips is None:
        tips = _modifier(ob, tips_group(), {}, name="Lock Tips")
    for md, vals in ((tip_map, {"One Tip": one_tip, "Gather": gather, "Carry On": carry}),
                     (tips, {"Length": length, "Width": width, "Shape": shape, "Amount": amount})):
        _set_inputs(md, {k: v for k, v in vals.items() if v is not None})
    # the map right after the guides; the tips after the last modifier that moves strands, before Keep Out Of Head
    names = [m.name for m in ob.modifiers]
    if names.index(tip_map.name) != 1:
        ob.modifiers.move(names.index(tip_map.name), 1)
    names = [m.name for m in ob.modifiers]
    i = names.index(tips.name)
    before = min((names.index(n) for n in ("Keep Out Of Head", "Set Hair Curve Profile", "Tip Fade", "Root Taper")
                  if n in names), default=None)
    if before is not None and i != before - 1:
        ob.modifiers.move(i, before if i > before else before - 1)
    ob.update_tag()
    return tip_map, tips


def remove_point_tips(ob):
    """Takes point_tips()' two modifiers off: the hair is as it was before. Returns True when it had any."""
    ob = _ob(ob)
    found = [md for md in _tip_modifiers(ob) if md is not None]
    for md in found:
        ob.modifiers.remove(md)
    return bool(found)


VOLUME = "HS Volume"
VOLUME_VERSION = 1


def volume_group():
    """Strands through the hair's thickness instead of all on the shape: each streak of strands (an hs_streak, else
    each strand) is moved toward the head by its own random share of the gap between it and the head (Volume x
    random^Bias of it: most stay near the shape, some go down to Margin over the head). A shape drawn on the outside
    of the hair (a reference sculpt) reads as a hollow shell without them: the scalp shows between the streaks and the
    sheet floats off the head at its edges. Roots on the scalp stay there (no gap, no move). Only within Reach of the
    head, fading out by 1.5 x Reach, so hair hanging free (a lock past the shoulder) is left alone; the move is
    smoothed along each strand (Smooth steps), so a strand over a dip of the head doesn't kink."""
    ng = current_group(VOLUME, version=VOLUME_VERSION)
    if ng is not None:
        return ng
    ng = new_group(VOLUME, version=VOLUME_VERSION)  # an older one stays as it is, for the hair that uses it
    ng.is_modifier = True
    io = ng.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    io.new_socket("Head", in_out="INPUT", socket_type="NodeSocketObject")

    def sock(name, kind, default, lo, hi, desc, subtype=None):
        s = io.new_socket(name, in_out="INPUT", socket_type=kind)
        s.default_value, s.min_value, s.max_value, s.description = default, lo, hi, desc
        if subtype:
            s.subtype = subtype

    sock("Volume", "NodeSocketFloat", 1.0, 0.0, 1.0, "How deep the strands go: 0 all on the shape, 1 down to the head",
         "FACTOR")
    sock("Bias", "NodeSocketFloat", 2.0, 1.0, 10.0, "1 spreads the strands evenly through the depth; higher keeps more "
         "of them near the shape (the outside you see)")
    sock("Margin", "NodeSocketFloat", 0.0008, 0.0, 0.05, "The deepest strands stay this far over the head", "DISTANCE")
    sock("Reach", "NodeSocketFloat", 0.04, 0.0, 1.0, "Only hair this close to the head fills down to it (it fades out "
         "by half as far again)", "DISTANCE")
    sock("Smooth", "NodeSocketInt", 4, 0, 100, "Steps of smoothing of the move along each strand")
    io.new_socket("Seed", in_out="INPUT", socket_type="NodeSocketInt")
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")

    def math(op, a, b=None, clamp=False):
        n = N("ShaderNodeMath")
        n.operation, n.use_clamp = op, clamp
        for s, v in zip(n.inputs, (a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                s.default_value = v
            else:
                L(v, s)
        return n.outputs[0]

    info = N("GeometryNodeObjectInfo")
    info.transform_space = "RELATIVE"
    L(_out(gin, "Head"), _in(info, "Object"))
    head = _out(info, "Geometry")
    pos = N("GeometryNodeInputPosition").outputs[0]
    prox = N("GeometryNodeProximity")
    prox.target_element = "FACES"
    L(head, _in(prox, "Geometry"))
    L(pos, _in(prox, "Sample Position"))
    nor = N("GeometryNodeSampleNearestSurface")
    nor.data_type = "FLOAT_VECTOR"
    L(head, _in(nor, "Mesh"))
    L(N("GeometryNodeInputNormal").outputs["Normal"], _in(nor, "Value"))
    L(pos, _in(nor, "Sample Position"))
    off = N("ShaderNodeVectorMath")
    off.operation = "SUBTRACT"
    L(pos, off.inputs[0])
    L(_out(prox, "Position"), off.inputs[1])
    height = N("ShaderNodeVectorMath")
    height.operation = "DOT_PRODUCT"
    L(off.outputs["Vector"], height.inputs[0])
    L(_out(nor, "Value"), height.inputs[1])
    dist = _out(prox, "Distance")
    # each streak's depth: its own random share (the strand's own without streaks)
    attr = N("GeometryNodeInputNamedAttribute")
    attr.data_type = "INT"
    _in(attr, "Name").default_value = STREAK_ATTR
    pick = N("GeometryNodeSwitch")
    pick.input_type = "INT"
    L(_out(attr, "Exists"), _in(pick, "Switch"))
    L(_out(N("GeometryNodeCurveOfPoint"), "Curve Index"), _in(pick, "False"))
    L(_out(attr, "Attribute"), _in(pick, "True"))
    rnd = N("FunctionNodeRandomValue")
    rnd.data_type = "FLOAT"
    L(pick.outputs[0], _in(rnd, "ID"))
    L(math("ADD", _out(gin, "Seed"), 211), _in(rnd, "Seed"))
    share = math("MULTIPLY", _out(gin, "Volume"), math("POWER", _out(rnd, "Value"), _out(gin, "Bias")))
    # within Reach of the head, fading out by 1.5 x Reach; only over it (a point under the surface is Keep Out's)
    reach = _out(gin, "Reach")
    near = math("DIVIDE", math("SUBTRACT", math("MULTIPLY", reach, 1.5), dist),
                math("MAXIMUM", math("MULTIPLY", reach, 0.5), 1e-6), clamp=True)
    over = math("GREATER_THAN", height.outputs["Value"], 0.0)
    gap = math("MAXIMUM", math("SUBTRACT", dist, _out(gin, "Margin")), 0.0)
    move = math("MULTIPLY", math("MULTIPLY", gap, share), math("MULTIPLY", near, over))
    down = N("ShaderNodeVectorMath")
    down.operation = "SCALE"
    L(_out(nor, "Value"), down.inputs[0])
    L(math("MULTIPLY", move, -1.0), down.inputs["Scale"])
    blur = N("GeometryNodeBlurAttribute")
    blur.data_type = "FLOAT_VECTOR"
    L(down.outputs["Vector"], _in(blur, "Value"))
    L(_out(gin, "Smooth"), _in(blur, "Iterations"))
    setp = N("GeometryNodeSetPosition")
    L(_out(gin, "Geometry"), _in(setp, "Geometry"))
    L(_out(blur, "Value"), _in(setp, "Offset"))
    L(setp.outputs[0], gout.inputs[0])
    return ng


def fill_volume(ob, amount=1.0, bias=2.0, margin=0.0008, reach=0.04, smooth=4, seed=0, head=None):
    """Adds (or updates) a Volume modifier on live hair (see volume_group()): right after the clumps (or the
    children), so each streak keeps its clumps and goes in by its own depth. head: the hair's parent by default.
    amount 0 removes it."""
    md = ob.modifiers.get("Volume")
    if amount <= 0:
        if md is not None:
            ob.modifiers.remove(md)
        return None
    if head is None and ob.parent is not None and ob.parent.type == "MESH":
        head = ob.parent
    if head is None:
        return None
    md = md or _modifier(ob, volume_group(), {}, name="Volume")
    md.node_group = volume_group()                                  # an older Volume is rebuilt
    _set_inputs(md, {"Head": head, "Volume": amount, "Bias": bias, "Margin": margin, "Reach": reach, "Smooth": smooth,
                     "Seed": seed})
    names = [m.name for m in ob.modifiers]
    after = next((n for n in ("Clump Hair Curves", "Strand Layers", "Duplicate Hair Curves", "Shapes to Hair")
                  if n in names), None)
    if after is not None:
        i, j = names.index("Volume"), names.index(after)
        ob.modifiers.move(i, j + 1 if i > j else j)
    return md


LAYERS = "HS Strand Layers"
LAYERS_VERSION = 4  # 2: hs_streak on first-layer copies. 3: flyaways among the second-layer copies. 4: Light Preview
LIGHT = "Light Preview"  # (1.2.177) a Strand Layers input, off unless asked for: see layers_group() and light_preview()


def layers_group():
    """Children in two layers, each strand wandering on its own: Layer 1 copies of every guide, each
    pushed off it by its own noise (up to Wander 1 m), then Layer 2 copies of each of those, pushed by
    their own smaller noise (Wander 2). Every copy reads a 4D noise at its points with its own W, so it
    waves on its own (about one wave per Wave Length m) while staying near the copy it came from: big
    wandering clumps of finer wandering strands, from noise alone. The push fades in over the first
    Root Fade m from the root (Root Share of it at the root itself), so roots stay near the scalp, and
    Clumping fades it out towards the tips (1: tips meet their parent). Viewport: the share of Layer 2
    copies shown in the viewport (renders get all). Each first-layer copy and its copies share an hs_streak,
    which the hair material's Streaks colour together. Flyaways gives a fraction of the second-layer strands
    more wander away from the root, without adding another object or changing the number of strands.
    Light Preview (version 4, 1.2.177, off by default): the viewport shows at least one second-layer copy of every
    first-layer copy, so at low shares it can't show fewer than Layer 1 strands a guide (11 guides x 4 at share 0.1
    show 11 of 44, not 4). With Light Preview on, where round(Layer 2 x Viewport) is under one, the viewport shows
    round(Layer 1 x Layer 2 x Viewport) first-layer copies of every guide instead, one at least and Layer 1 at most,
    each with one copy of its own. Every guide stays. Each copy then draws its noise by its place among all the
    copies the render makes, not by its place among those shown, so every strand the viewport shows is one the render
    makes, at any share. Renders are the same with it on or off, and so is the viewport with it off: version 3's."""
    ng = current_group(LAYERS, version=LAYERS_VERSION)
    if ng is not None:
        return ng
    # an older one stays as it is, for the hair that uses it
    return _layers_build(new_group(LAYERS, version=LAYERS_VERSION), light=True)


def _layers_build(ng, light=True):
    """Builds Strand Layers into the empty group `ng`: version 4 with `light`, else version 3 node for node (what
    light_preview() checks an older group against, LAYERS_V3_PRINT)."""
    ng.is_modifier = True
    io = ng.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")

    def sock(name, kind, default, lo, hi, desc, subtype=None):
        s = io.new_socket(name, in_out="INPUT", socket_type=kind)
        s.default_value, s.min_value, s.max_value, s.description = default, lo, hi, desc
        if subtype:
            s.subtype = subtype

    sock("Layer 1", "NodeSocketInt", 7, 1, 100, "Copies of every guide")
    sock("Wander 1", "NodeSocketFloat", 0.012, 0.0, 1.0, "How far each first-layer copy wanders off its guide", "DISTANCE")
    sock("Layer 2", "NodeSocketInt", 10, 1, 200, "Copies of every first-layer strand")
    sock("Wander 2", "NodeSocketFloat", 0.004, 0.0, 1.0, "How far each second-layer copy wanders off its parent", "DISTANCE")
    sock("Wave Length", "NodeSocketFloat", 0.07, 0.001, 10.0, "About how long one wave of the wander is", "DISTANCE")
    sock("Root Fade", "NodeSocketFloat", 0.03, 0.0, 1.0, "The wander grows to full over this far from the root", "DISTANCE")
    sock("Root Share", "NodeSocketFloat", 0.3, 0.0, 1.0, "The share of the wander at the root itself", "FACTOR")
    sock("Clumping", "NodeSocketFloat", 0.0, 0.0, 1.0, "1: the wander fades out towards the tip, so tips meet", "FACTOR")
    sock("Viewport", "NodeSocketFloat", 0.1, 0.0, 1.0, "The share of second-layer copies shown in the viewport", "FACTOR")
    io.new_socket("Seed", in_out="INPUT", socket_type="NodeSocketInt")
    sock("Flyaways", "NodeSocketFloat", 0.0, 0.0, 1.0, "Share of strands that wander further from their clump", "FACTOR")
    sock("Flyaway Wander", "NodeSocketFloat", 0.008, 0.0, 1.0,
         "Extra wander on those strands, starting at zero at the root", "DISTANCE")
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    if light:                                       # last, so every older input keeps its identifier (and drivers)
        s = io.new_socket(LIGHT, in_out="INPUT", socket_type="NodeSocketBool")
        s.default_value = False
        s.description = ("Below one second-layer copy per first-layer copy at this Viewport share, show fewer "
                         "first-layer copies too: Layer 1 x Layer 2 x Viewport a guide, one at least. Each strand "
                         "shown is one the render makes. Renders are unchanged")
    N, L = ng.nodes.new, ng.links.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")

    def math(op, a, b=None, c=None):
        n = N("ShaderNodeMath")
        n.operation = op
        for s, v in zip(n.inputs, (a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                s.default_value = v
            else:
                L(v, s)
        return n.outputs[0]

    # how much of the wander each point gets: fades in from the root, out to the tip by Clumping
    par = N("GeometryNodeSplineParameter")
    fade_in = math("MINIMUM", math("DIVIDE", _out(par, "Length"), math("MAXIMUM", _out(gin, "Root Fade"), 1e-6)), 1.0)
    root_share = _out(gin, "Root Share")
    grow = math("ADD", root_share, math("MULTIPLY", math("SUBTRACT", 1.0, root_share), fade_in))
    clump = math("SUBTRACT", 1.0, math("MULTIPLY", _out(gin, "Clumping"), _out(par, "Factor")))
    weight = math("MULTIPLY", grow, clump)
    freq = math("DIVIDE", 1.0, math("MAXIMUM", _out(gin, "Wave Length"), 1e-5))

    def layer(geo, amount, wander, salt, flyaways=False, before=None, ident=None):
        """before(dup): the geometry Set Position moves (the copies by default). ident(dup, curve index): the int
        each copy draws its noise by (its curve index by default)."""
        dup = N("GeometryNodeDuplicateElements")
        dup.domain = "SPLINE"
        L(geo, _in(dup, "Geometry"))
        L(amount, _in(dup, "Amount"))
        # one W per strand (its index, hashed), so neighbours don't share a noise
        idx = N("GeometryNodeCurveOfPoint")
        key = ident(dup, _out(idx, "Curve Index")) if ident else _out(idx, "Curve Index")
        rnd = N("FunctionNodeRandomValue")
        rnd.data_type = "FLOAT"
        _in(rnd, "Max").default_value = 1000.0
        L(key, _in(rnd, "ID"))
        L(math("ADD", _out(gin, "Seed"), salt), _in(rnd, "Seed"))
        noise = N("ShaderNodeTexNoise")
        noise.noise_dimensions = "4D"
        L(N("GeometryNodeInputPosition").outputs[0], _in(noise, "Vector"))
        L(_out(rnd, "Value"), _in(noise, "W"))
        L(freq, _in(noise, "Scale"))
        _in(noise, "Detail").default_value = 1.0
        centred = N("ShaderNodeVectorMath")
        centred.operation = "SUBTRACT"
        L(_out(noise, "Color"), centred.inputs[0])
        centred.inputs[1].default_value = (0.5, 0.5, 0.5)
        scaled = N("ShaderNodeVectorMath")
        scaled.operation = "SCALE"
        L(centred.outputs[0], scaled.inputs[0])
        distance = math("MULTIPLY", wander, weight)
        if flyaways:
            # Draw once per strand, independently of W. Keep its root exactly where the regular layer put it,
            # even with Root Share at 1 or Root Fade at 0. Reuse its smooth noise rather than shaking each point.
            pick = N("FunctionNodeRandomValue")
            pick.data_type = "FLOAT"
            L(key, _in(pick, "ID"))
            L(math("ADD", _out(gin, "Seed"), 53), _in(pick, "Seed"))
            loose = math("LESS_THAN", _out(pick, "Value"), _out(gin, "Flyaways"))
            ramp = math("MINIMUM", math("MULTIPLY", math("MULTIPLY", _out(par, "Length"), freq), 4.0), 1.0)
            extra = math("MULTIPLY", _out(gin, "Flyaway Wander"), math("MULTIPLY", loose, ramp))
            distance = math("ADD", distance, extra)
        L(math("MULTIPLY", distance, 2.0), _in(scaled, "Scale"))
        setp = N("GeometryNodeSetPosition")
        L(before(dup) if before else _out(dup, "Geometry"), _in(setp, "Geometry"))
        L(scaled.outputs[0], _in(setp, "Offset"))
        return setp.outputs[0]

    # Layer 2 in the viewport: a share of the copies, at least one
    isvp = N("GeometryNodeIsViewport")
    vp_amount = math("MAXIMUM", math("ROUND", math("MULTIPLY", _out(gin, "Layer 2"), _out(gin, "Viewport"))), 1.0)
    amount2 = N("GeometryNodeSwitch")
    amount2.input_type = "INT"
    L(isvp.outputs[0], _in(amount2, "Switch"))
    L(_out(gin, "Layer 2"), _in(amount2, "False"))
    L(vp_amount, _in(amount2, "True"))
    if not light:                                                   # version 3, node for node
        first = layer(_out(gin, "Geometry"), _out(gin, "Layer 1"), _out(gin, "Wander 1"), 0)
        # a streak: a first-layer copy and its Layer 2 copies, wandering together a few millimetres wide
        second = layer(_store_streak(N, L, first), amount2.outputs[0], _out(gin, "Wander 2"), 7, flyaways=True)
        L(second, gout.inputs[0])
        return ng

    def imath(op, a, b):
        n = N("FunctionNodeIntegerMath")
        n.operation = op
        L(a, n.inputs[0])
        L(b, n.inputs[1])
        return n.outputs[0]

    def pick_int(on, yes, no):
        n = N("GeometryNodeSwitch")
        n.input_type = "INT"
        L(on, _in(n, "Switch"))
        L(no, _in(n, "False"))
        L(yes, _in(n, "True"))
        return n.outputs[0]

    def streak():
        n = N("GeometryNodeInputNamedAttribute")
        n.data_type = "INT"
        _in(n, "Name").default_value = STREAK_ATTR
        return _out(n, "Attribute")

    on, layer1, layer2 = _out(gin, LIGHT), _out(gin, "Layer 1"), _out(gin, "Layer 2")
    # Light Preview, in the viewport, where round(Layer 2 x Viewport) is under one: round(Layer 1 x Layer 2 x Viewport)
    # first-layer copies of each guide, one at least and Layer 1 at most, each with one copy (amount2 is 1 there)
    under = math("LESS_THAN", math("ROUND", math("MULTIPLY", layer2, _out(gin, "Viewport"))), 0.5)
    thin = math("MULTIPLY", math("MULTIPLY", on, isvp.outputs[0]), under)
    few = math("MINIMUM", math("MAXIMUM", math("ROUND", math("MULTIPLY", math("MULTIPLY", layer1, layer2),
                                                               _out(gin, "Viewport"))), 1.0), layer1)
    amount1 = pick_int(thin, few, layer1)

    # With Light Preview each copy draws its noise by its place among all the copies the render makes: its parent's
    # place there x the copies each parent gets in the render + which copy of it this is. Duplicate Elements lays an
    # element's copies side by side, so in the render that place is the copy's own curve index, as in version 3. The
    # first-layer place is stored as its hs_streak (the curve index without Light Preview, as in version 3), so its
    # second-layer copies read their parent's place there.
    def first_before(dup):
        store = N("GeometryNodeStoreNamedAttribute")
        store.data_type, store.domain = "INT", "CURVE"
        _in(store, "Name").default_value = STREAK_ATTR
        L(_out(dup, "Geometry"), _in(store, "Geometry"))
        index = N("GeometryNodeInputIndex").outputs[0]
        place = imath("ADD", imath("MULTIPLY", imath("DIVIDE_FLOOR", index, amount1), layer1),
                      _out(dup, "Duplicate Index"))
        L(pick_int(on, place, index), _in(store, "Value"))
        return store.outputs[0]

    def second_ident(dup, curve):
        place = imath("ADD", imath("MULTIPLY", streak(), layer2), _out(dup, "Duplicate Index"))
        return pick_int(on, place, curve)

    first = layer(_out(gin, "Geometry"), amount1, _out(gin, "Wander 1"), 0, before=first_before,
                  ident=lambda dup, curve: pick_int(on, streak(), curve))
    # a streak: a first-layer copy and its Layer 2 copies, wandering together a few millimetres wide
    second = layer(first, amount2.outputs[0], _out(gin, "Wander 2"), 7, flyaways=True, ident=second_ident)
    L(second, gout.inputs[0])
    return ng


def strand_layers(ob, layer1=7, wander1=0.012, layer2=10, wander2=0.004, wave=0.07, root_fade=0.03,
                  root_share=0.3, clumping=0.0, viewport=0.1, seed=0, flyaways=0.0, flyaway_wander=0.008, light=None):
    """Adds (or updates) Strand Layers on live hair, right after Shapes to Hair (and point_tips()' Lock Tip Map,
    when the hair has it): the children made the way
    a groom breaks up, big wandering clumps of finer wandering strands (see layers_group()). It takes
    the place of Duplicate and Clump, which it turns off. Strands: guides x layer1 x layer2. A share `flyaways`
    of the second layer gets up to `flyaway_wander` m of extra wander, growing over a quarter wave.
    `light` (1.2.177): Light Preview on or off, None keeps what the modifier has (off on a new one). With it on, a
    share under one second-layer copy per first-layer copy also shows fewer first-layer copies in the viewport, at
    least one a guide; renders are unchanged (see layers_group()). An older Strand Layers is moved to the current
    group with the settings given here: to turn Light Preview on and keep every setting, use light_preview()."""
    md = ob.modifiers.get("Strand Layers") or _modifier(ob, layers_group(), {}, name="Strand Layers")
    md.node_group = layers_group()                                  # an older Strand Layers is rebuilt
    vals = {"Layer 1": layer1, "Wander 1": wander1, "Layer 2": layer2, "Wander 2": wander2, "Wave Length": wave,
            "Root Fade": root_fade, "Root Share": root_share, "Clumping": clumping, "Viewport": viewport,
            "Seed": seed, "Flyaways": flyaways, "Flyaway Wander": flyaway_wander}
    if light is not None:
        vals[LIGHT] = bool(light)
    _set_inputs(md, vals)
    # after point_tips()' map, which reads the guides; a modifier of someone else's with its name is passed over
    tip_map = ob.modifiers.get("Lock Tip Map")
    mapped = tip_map is not None and tip_map.type == "NODES" and is_group(tip_map.node_group, TIP_MAP)
    names = [m.name for m in ob.modifiers]
    i, after = names.index("Strand Layers"), names.index("Lock Tip Map" if mapped else "Shapes to Hair")
    ob.modifiers.move(i, after + 1 if i > after else after)
    # Duplicate's children are what the layers replace; its Clump (one clump per guide) goes too, but big_clumps'
    # (a Clump Map feeding it) works on the layers' strands, so it stays
    off = ("Duplicate Hair Curves",) if "Clump Map" in ob.modifiers else ("Duplicate Hair Curves", "Clump Hair Curves")
    for n in off:
        if n in ob.modifiers:
            ob.modifiers[n].show_viewport = ob.modifiers[n].show_render = False
    return md


def _set_inputs(md, vals):
    for k, v in vals.items():
        ident = next(i.identifier for i in md.node_group.interface.items_tree
                     if getattr(i, "in_out", "") == "INPUT" and i.name == k)
        getattr(md.properties.inputs, ident).value = v


def _layers_print(ng):
    """A fingerprint of a Strand Layers group: its inputs, and every node's kind, settings and unlinked input values
    in order, and its links. A group someone edited (a node added, a value changed) has another."""
    import hashlib
    nodes = list(ng.nodes)
    at = {n.as_pointer(): k for k, n in enumerate(nodes)}
    rows = [tuple((i.name, i.socket_type) for i in ng.interface.items_tree if getattr(i, "in_out", "") == "INPUT")]
    for n in nodes:
        row = [n.bl_idname] + [str(getattr(n, a)) for a in ("operation", "data_type", "domain", "input_type",
                                                            "noise_dimensions") if hasattr(n, a)]
        for k, sock in enumerate(n.inputs):
            if sock.is_linked or not hasattr(sock, "default_value"):
                continue
            v = sock.default_value
            v = tuple(v) if hasattr(v, "__len__") and not isinstance(v, str) else v
            row.append((k, repr(tuple(round(x, 6) for x in v) if isinstance(v, tuple) else
                                round(v, 6) if isinstance(v, float) else v)))
        rows.append(tuple(row))
    rows.append(tuple(sorted((at[l.from_node.as_pointer()], l.from_socket.identifier, at[l.to_node.as_pointer()],
                              l.to_socket.identifier) for l in ng.links)))
    return hashlib.sha1(repr(rows).encode()).hexdigest()[:16]


# The fingerprint of Strand Layers version 3 as the add-on built it (1.2.89 to 1.2.176). light_preview() moves only a
# version 3 group that has it to version 4: there the render is the same, input for input (tests/light_preview.py).
LAYERS_V3_PRINT = "047dc557701c232a"


def _layer_inputs(md):
    """{identifier: (name, socket type, {property: value})} of a node modifier's inputs: each value and how it is
    given (a value, or an attribute and its name), every writable property of its holder."""
    out = {}
    for i in md.node_group.interface.items_tree:
        if getattr(i, "in_out", "") != "INPUT" or i.socket_type == "NodeSocketGeometry":
            continue
        held = getattr(md.properties.inputs, i.identifier, None)
        if held is None:
            continue
        props = {p.identifier: _plain(getattr(held, p.identifier)) for p in held.bl_rna.properties
                 if not p.is_readonly and p.identifier != "rna_type"}
        out[i.identifier] = (i.name, i.socket_type, props)
    return out


def _plain(v):
    """A property's value to compare and set again: arrays as tuples."""
    return tuple(v) if hasattr(v, "__len__") and not isinstance(v, (str, bpy.types.ID)) else v


def _light_refusal(ob, force=False):
    """(modifier, '') when light_preview() can set Light Preview on `ob`, else (None, why)."""
    if getattr(ob, "type", None) != "CURVES":
        return None, "it is not hair (a curves object)"
    if ob.library is not None or ob.override_library is not None:
        return None, "it is linked from another file"
    mods = [m for m in ob.modifiers if m.type == "NODES" and m.node_group and m.node_group.name.startswith(LAYERS)]
    if not mods:
        return None, "it has no Strand Layers"
    if len(mods) > 1:
        return None, f"it has {len(mods)} Strand Layers modifiers"
    md = mods[0]
    ng = md.node_group
    if ng.library is not None:
        return None, f"its {ng.name} is linked from another file"
    version = ng.get("hs_version", 1)
    if version >= 4:
        if not any(getattr(i, "in_out", "") == "INPUT" and i.name == LIGHT for i in ng.interface.items_tree):
            return None, f"its {ng.name} (version {version}) has no {LIGHT} input"
        return md, ""
    if version != 3:
        return None, (f"its {ng.name} is version {version}: moving it on changes how it renders (strand_layers() "
                      "moves it on with the settings you give it)")
    if not force and _layers_print(ng) != LAYERS_V3_PRINT:
        return None, f"its {ng.name} (version 3) was edited, and an edit would be lost (force=True moves it anyway)"
    return md, ""


def light_preview(hair, on=True, force=False):
    """Turns Light Preview on (or off) on the Strand Layers of the given hair only, keeping everything else (1.2.177).
    With it on, a viewport share under one second-layer copy per first-layer copy shows round(Layer 1 x Layer 2 x
    share) strands a guide, one at least, instead of Layer 1; every guide stays, and every strand shown is one the
    render makes. Renders are unchanged. hair: hair objects, their names, or collections of them.
    Hair on Strand Layers version 3 (grown with 1.2.89 to 1.2.176) is moved to the current group (version 4) first: every input
    keeps its value, and its attribute if it reads one, under the same identifier, so keyframes and drivers on it
    still find it. The version 3 group stays in the file for other hair that uses it. Turning it off on version 3
    hair changes nothing.
    Refused, and nothing changed on any of the hair, when one of them is not curves, is linked from another file, has
    no Strand Layers or more than one, or has a Strand Layers that is linked, older than version 3 (strand_layers()
    moves those on, with the settings you give it), or a version 3 that was edited (its nodes differ from the
    add-on's: force=True moves it anyway, and the edit is lost). A forced group whose inputs differ from the current
    group's is refused too, after the current group is made.
    Returns {name: "on" | "off" | "unchanged"}."""
    obs = list(dict.fromkeys(_expand(hair)))
    plan, refused = [], []
    for ob in obs:
        md, why = _light_refusal(ob, force)
        if why:
            refused.append(f"{ob.name}: {why}")
        else:
            plan.append((ob, md))
    if refused:
        raise ValueError("Light Preview not set, nothing changed. " + "; ".join(refused))
    move = {ob: _layer_inputs(md) for ob, md in plan if on and md.node_group.get("hs_version", 1) < 4}
    if move:
        new = layers_group()
        ids = {i.identifier: (i.name, i.socket_type) for i in new.interface.items_tree
               if getattr(i, "in_out", "") == "INPUT"}
        refused = [f"{ob.name}: its inputs don't match {new.name}'s" for ob, kept in move.items()
                   if any(ids.get(k) != v[:2] for k, v in kept.items())]
        if refused:
            raise ValueError("Light Preview not set, no hair changed. " + "; ".join(refused))
    out = {}
    for ob, md in plan:
        if md.node_group.get("hs_version", 1) < 4:
            if not on:
                out[ob.name] = "unchanged"
                continue
            kept = move[ob]
            md.node_group = new
            for ident, (_name, _kind, props) in kept.items():
                held = getattr(md.properties.inputs, ident)
                for k, v in props.items():
                    if _plain(getattr(held, k)) != v:
                        setattr(held, k, v)
            ob.update_tag()
        if bool(_held_input(md, LIGHT).value) != bool(on):
            _held_input(md, LIGHT).value = bool(on)
            ob.update_tag()
        out[ob.name] = "on" if on else "off"
    return out


def _held_input(md, name):
    ident = next(i.identifier for i in md.node_group.interface.items_tree
                 if getattr(i, "in_out", "") == "INPUT" and i.name == name)
    return getattr(md.properties.inputs, ident)


def thin_tips(ob, amount=0.4, bias=1.5, clump_amount=0.0, seed=0):
    """Adds (or updates) a Thin Tips modifier on live hair, right after its Trim, so each strand ends at its own
    length: point-cut tips instead of a blunt or stepped edge. See thin_tips_group(). On a 12 cm fringe,
    amount 0.3 / bias 3 changed nothing you could see; 0.4 / 1.5 softens the edge; 0.6 / 1.2 is wispy.
    clump_amount (after big_clumps) gives each clump its own length too. With tip_fade() on a hime wig: 0.1 / 1.8,
    clump 0.02 (fade 0.15) kept a 13 cm fringe's hem straight with soft ends; 0.3 / 1.3, clump 0.12 (fade 0.2) ended
    32 cm side locks in fading points; a fringe at 0.15 / 1.6, clump 0.05 read as a choppy cut."""
    group = thin_tips_group()
    md = ob.modifiers.get("Thin Tips") or _modifier(ob, group, {}, name="Thin Tips")
    md.node_group = group
    _set_inputs(md, {"Amount": amount, "Bias": bias, "Clump Amount": clump_amount, "Seed": seed})
    # right after the last thing that sets the strands' lengths (the Trim, else the clumps or the children): before
    # frizz, noise and the Profile, which tapers each strand to its own new end. Cut after the Profile, a strand ends
    # blunt, part way down its taper
    names = [m.name for m in ob.modifiers]
    i = names.index("Thin Tips")
    after = next((n for n in ("Trim Hair Curves", "Clump Hair Curves", "Strand Layers", "Duplicate Hair Curves",
                              "Shapes to Hair") if n in names), None)
    if after is not None:
        j = names.index(after)
        ob.modifiers.move(i, j + 1 if i > j else j)
    return md


CLUMP_MAP = "HS Clump Map"
CLUMP_MAP_VERSION = 6               # 6: Pull and Start, the hs_clump_pull of each point (1.2.28)


def clump_map_group():
    """Which clump each strand is in, by where the strand is part way down (Along, 0 root .. 1 tip), not
    by its root: the bundled Clump picks clump centres by root distance, and a lock that grows from a
    narrow parting and fans out (a side lock from a card, say) then becomes one clump. Strands whose point
    at Along falls in the same cell share a clump: Voronoi cells about Size apart, uneven like real clumps.
    With a Surface (the head), a point's height off it counts only Depth of its distance, so a clump takes in
    every layer of hair over a spot, as real clumps do, instead of a thick sheet clumping in separate layers.
    Its centre is the strand nearest the middle of the clump's strands there; a strand whose root or tip is more
    than twice Size from the centre's stays out of it (strands of different lengths crossing part way down).
    Writes hs_clump (the centre's index) on each strand, for Clump's Guide Index and thin_tips, and hs_clump_pull on
    each point: Pull eased in (smoothstep) from Start along the strand to its tip, which big_clumps feeds to the Clump's
    Factor when the clumps gather only near the tips (version 6).
    Version 1 (cubes, centred on the lowest-numbered strand) left long straight slits: a cube's first strand
    can sit at its edge, so its clump pulled a whole cube's width sideways, away from the next one. Versions 2
    and 3 put every strand in a clump of its own (see the seed shift below). An older copy in the file is left as
    it is for the hair that uses it (up to 1.2.165 it was rebuilt in place); big_clumps() moves a hair on to this one,
    setting every input."""
    ng = current_group(CLUMP_MAP, version=CLUMP_MAP_VERSION)
    if ng is not None:
        return ng
    ng = new_group(CLUMP_MAP)  # an older one stays as it is, for the hair that uses it (big_clumps() moves hair on)
    io = ng.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    s = io.new_socket("Size", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.min_value, s.subtype = 0.012, 0.0005, "DISTANCE"
    s.description = "How big a clump is: strands within about this distance of each other clump together"
    s = io.new_socket("Along", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value, s.min_value, s.max_value = 0.6, 0.0, 1.0
    s.description = "Where along the strands (0 root, 1 tip) they are grouped"
    s = io.new_socket("Seed", in_out="INPUT", socket_type="NodeSocketInt")
    s.description = "Moves the cells, for different clumps"
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    io = ng.interface
    have = {getattr(i, "name", "") for i in io.items_tree if getattr(i, "in_out", "") == "INPUT"}
    if "Surface" not in have:
        s = io.new_socket("Surface", in_out="INPUT", socket_type="NodeSocketObject")
        s.description = "The head: a strand's height off it counts only Depth of its distance (none: plain 3D cells)"
    if "Depth" not in have:
        s = io.new_socket("Depth", in_out="INPUT", socket_type="NodeSocketFloat")
        s.default_value, s.min_value, s.max_value, s.subtype = 0.25, 0.0, 1.0, "FACTOR"
        s.description = ("How much a strand's height off the Surface counts: 0 clumps every layer over a spot "
                         "together, 1 groups in plain 3D (a thick sheet then clumps in separate layers)")
    if "Pull" not in have:
        s = io.new_socket("Pull", in_out="INPUT", socket_type="NodeSocketFloat")
        s.default_value, s.min_value, s.max_value, s.subtype = 0.7, 0.0, 1.0, "FACTOR"
        s.description = "How far the strands are pulled into their clump at the tip (hs_clump_pull)"
    if "Start" not in have:
        s = io.new_socket("Start", in_out="INPUT", socket_type="NodeSocketFloat")
        s.default_value, s.min_value, s.max_value, s.subtype = 0.6, 0.0, 0.95, "FACTOR"
        s.description = "Where along the strands (0 root, 1 tip) the pull starts, easing in to Pull at the tip"
    ng.nodes.clear()
    ng["hs_version"] = CLUMP_MAP_VERSION
    N, L = ng.nodes.new, ng.links.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")
    idx = N("GeometryNodeInputIndex")
    samp = N("GeometryNodeSampleCurve")
    L(_out(gin, "Geometry"), _in(samp, "Curves"))
    L(_out(gin, "Along"), _in(samp, "Factor"))
    L(idx.outputs[0], _in(samp, "Curve Index"))
    raw = _out(samp, "Position")
    # its height off the surface squashed to Depth of it: q + (p - q) x Depth, q the nearest point on the surface
    info = N("GeometryNodeObjectInfo")
    info.transform_space = "RELATIVE"
    L(_out(gin, "Surface"), _in(info, "Object"))
    prox = N("GeometryNodeProximity")
    prox.target_element = "FACES"
    L(_out(info, "Geometry"), _in(prox, "Geometry"))
    L(raw, _in(prox, "Sample Position"))
    off = N("ShaderNodeVectorMath")
    off.operation = "SUBTRACT"
    L(raw, off.inputs[0])
    L(_out(prox, "Position"), off.inputs[1])
    short = N("ShaderNodeVectorMath")
    short.operation = "SCALE"
    L(off.outputs[0], short.inputs[0])
    L(_out(gin, "Depth"), _in(short, "Scale"))
    flat = N("ShaderNodeVectorMath")
    flat.operation = "ADD"
    L(_out(prox, "Position"), flat.inputs[0])
    L(short.outputs[0], flat.inputs[1])
    use = N("GeometryNodeSwitch")
    use.input_type = "VECTOR"
    L(_out(prox, "Is Valid"), _in(use, "Switch"))
    L(raw, _in(use, "False"))
    L(flat.outputs[0], _in(use, "True"))
    pos = use.outputs[0]
    # the Voronoi cell of that point (cells about Size apart), all moved by one seeded shift of up to 10 cells.
    # The shift's ID is linked to a constant: left unlinked, Random Value uses each strand's own index whatever its
    # default says, so v2 and v3 shifted every strand to a far-off random cell of its own and made no clumps at all
    one = N("FunctionNodeInputInt")
    one.integer = 0
    shift = N("FunctionNodeRandomValue")
    shift.data_type = "FLOAT_VECTOR"
    _in(shift, "Min").default_value = (0.0, 0.0, 0.0)
    _in(shift, "Max").default_value = (10.0, 10.0, 10.0)
    L(one.outputs[0], _in(shift, "ID"))
    L(_out(gin, "Seed"), _in(shift, "Seed"))
    cells = N("ShaderNodeVectorMath")
    cells.operation = "SCALE"
    L(_out(shift, "Value"), cells.inputs[0])
    L(_out(gin, "Size"), _in(cells, "Scale"))
    moved = N("ShaderNodeVectorMath")
    moved.operation = "ADD"
    L(pos, moved.inputs[0])
    L(cells.outputs[0], moved.inputs[1])
    freq = N("ShaderNodeMath")
    freq.operation = "DIVIDE"
    freq.inputs[0].default_value = 1.0
    L(_out(gin, "Size"), freq.inputs[1])
    vor = N("ShaderNodeTexVoronoi")
    vor.voronoi_dimensions, vor.feature = "3D", "F1"
    L(moved.outputs[0], _in(vor, "Vector"))
    L(freq.outputs[0], _in(vor, "Scale"))
    _in(vor, "Randomness").default_value = 1.0
    cell = N("FunctionNodeHashValue")
    cell.data_type = "VECTOR"
    L(_out(vor, "Position"), _in(cell, "Value"))
    group = _out(cell, "Hash")
    # its centre: the strand nearest the middle of the cell's strands (the lowest-numbered of any tie)
    mean = N("GeometryNodeFieldAverage")
    mean.data_type, mean.domain = "FLOAT_VECTOR", "CURVE"
    L(pos, _in(mean, "Value"))
    L(group, _in(mean, "Group ID"))
    dist = N("ShaderNodeVectorMath")
    dist.operation = "DISTANCE"
    L(pos, dist.inputs[0])
    L(_out(mean, "Mean"), dist.inputs[1])
    nearest = N("GeometryNodeFieldMinAndMax")
    nearest.data_type, nearest.domain = "FLOAT", "CURVE"
    L(_out(dist, "Value"), _in(nearest, "Value"))
    L(group, _in(nearest, "Group ID"))
    is_it = N("FunctionNodeCompare")
    is_it.data_type, is_it.operation = "FLOAT", "LESS_EQUAL"
    L(_out(dist, "Value"), is_it.inputs[0])
    L(_out(nearest, "Min"), is_it.inputs[1])
    cand = N("GeometryNodeSwitch")
    cand.input_type = "INT"
    L(is_it.outputs[0], _in(cand, "Switch"))
    _in(cand, "False").default_value = 2 ** 31 - 1
    L(idx.outputs[0], _in(cand, "True"))
    first = N("GeometryNodeFieldMinAndMax")
    first.data_type, first.domain = "INT", "CURVE"
    L(cand.outputs[0], _in(first, "Value"))
    L(group, _in(first, "Group ID"))
    centre = _out(first, "Min")
    # a strand whose root or tip is more than twice Size from its centre's stays out of the clump (its own centre).
    # The Clump pulls each point towards the centre's point at the same share of the length, so a long strand
    # from the crown grouped with a short one from the side, where they cross part way down, had its tip dragged
    # 2-3 cm across (a hime's back, v21: 5% of a section's strands moved over 1 cm; with this, none, at most 9 mm)
    def end(factor, index):
        s = N("GeometryNodeSampleCurve")
        L(_out(gin, "Geometry"), _in(s, "Curves"))
        _in(s, "Factor").default_value = factor
        L(index, _in(s, "Curve Index"))
        return _out(s, "Position")

    reach = N("ShaderNodeMath")
    reach.operation = "MULTIPLY"
    L(_out(gin, "Size"), reach.inputs[0])
    reach.inputs[1].default_value = 2.0
    far = None
    for factor in (0.0, 1.0):
        gap = N("ShaderNodeVectorMath")
        gap.operation = "DISTANCE"
        L(end(factor, idx.outputs[0]), gap.inputs[0])
        L(end(factor, centre), gap.inputs[1])
        over = N("FunctionNodeCompare")
        over.data_type, over.operation = "FLOAT", "GREATER_THAN"
        L(_out(gap, "Value"), over.inputs[0])
        L(reach.outputs[0], over.inputs[1])
        if far is None:
            far = over.outputs[0]
        else:
            either = N("FunctionNodeBooleanMath")
            either.operation = "OR"
            L(far, either.inputs[0])
            L(over.outputs[0], either.inputs[1])
            far = either.outputs[0]
    pick = N("GeometryNodeSwitch")
    pick.input_type = "INT"
    L(far, _in(pick, "Switch"))
    L(centre, _in(pick, "False"))
    L(idx.outputs[0], _in(pick, "True"))
    store = N("GeometryNodeStoreNamedAttribute")
    store.data_type, store.domain = "INT", "CURVE"
    _in(store, "Name").default_value = CLUMP_ATTR
    L(_out(gin, "Geometry"), _in(store, "Geometry"))
    L(pick.outputs[0], _in(store, "Value"))
    # how far each point is pulled into its clump: none before Start, eased in (smoothstep) to Pull at the tip. The
    # bundled Clump's own Shape can't do that: over 0.5 it is 1 - (1 - t)^k, which still pulls a fifth of the way at
    # mid-length, so a fringe gathered to points at the hem opened slits most of its length (hair2, 2026-12-10)
    par = N("GeometryNodeSplineParameter")
    ease = N("ShaderNodeMapRange")
    ease.interpolation_type = "SMOOTHSTEP"
    L(_out(par, "Factor"), _in(ease, "Value"))
    L(_out(gin, "Start"), _in(ease, "From Min"))
    _in(ease, "From Max").default_value = 1.0
    pull = N("ShaderNodeMath")
    pull.operation = "MULTIPLY"
    L(_out(ease, "Result"), pull.inputs[0])
    L(_out(gin, "Pull"), pull.inputs[1])
    store2 = N("GeometryNodeStoreNamedAttribute")
    store2.data_type, store2.domain = "FLOAT", "POINT"
    _in(store2, "Name").default_value = CLUMP_PULL_ATTR
    L(store.outputs[0], _in(store2, "Geometry"))
    L(pull.outputs[0], _in(store2, "Value"))
    L(store2.outputs[0], gout.inputs[0])
    return ng


def big_clumps(ob, size=0.006, factor=0.7, shape=0.8, along=None, seed=0, tip_spread=None, surface=None, depth=0.25):
    """Clumps of many strands instead of one per guide (for a mesh lock the guides sit a millimetre or two
    apart, so the usual clumps are tiny): a Clump Map modifier groups strands about `size` apart by
    where they are part way down (`along`; see clump_map_group), and the Clump modifier pulls each group to its
    centre strand (factor: how far, at the tip). shape: where along the strands they gather. Up to 0.5 the bundled
    Clump's own curve (0 the same all along, 0.5 growing evenly from the root, lower grows sooner). Over 0.5 the
    hair stays whole and only its last 2 x (1 - shape) gathers, eased in (0.8: the last 40%, 0.85: the last 30%):
    the Clump Map writes that pull on each point and the Clump's Factor reads it. The groups are then taken where
    that stretch begins and ends, half way (`along` None: that, or 0.6 for shape 0.5 or under). The groups
    (hs_clump) also give thin_tips' Clump Amount a length per clump.
    Measured on a hime fringe (6 mm clumps, frizz 0.8 mm, noise 1.5 mm): shape 0.3 opened see-through gaps all
    the way up (long slits, 3-8% of the width from the hem to 4 cm above it, at factor 0.45); shape 0.8 at factor
    0.7 breaks the hem into points (9% open just above it) and leaves the fringe whole higher up (1-3%), like
    real bangs. Hair combed back into buns: 9 mm, factor 0.45, shape 0.5 (grooves, no scalp). Shape 0.3 there
    opened pinholes where that hair bridges air, such as the nape hair rising to a bun seen from the front:
    the backdrop showed through as bright dots under the ear (shape 0.5 cut them by 80%).
    Before 1.2.28 shape over 0.5 was the bundled Clump's too, 1 - (1 - t)^k: on hair2's swept fringe (14 mm clumps
    at factor 0.9, shape 0.86) its pull at mid-length (15-25% of the tip's) opened long slits from 2 cm under the
    part to the hem. Gathered over the last 30% only (30 mm clumps, factor 0.95, shape 0.85) the fringe stayed whole
    and its hem broke into a few big points, as in the pictures.
    surface (the hair's parent head by default) and depth: a strand's height off the head counts only `depth`
    of its distance, so each clump takes in every layer of hair over a spot (see clump_map_group).
    Strand Layers hair (layers mode) has no Clump modifier: it gets one, right after the layers. Its own Clumping
    only pulls each copy back to its own guide, which on a converted Hair Shapes mesh (guides 1-2 mm apart) never
    showed: the hair read as one clean plastic sheet.
    factor 0: the groups only, for colour (hair_material's Tip Share and Clumps pick whole groups: pink bands on
    the hime's side bangs, where 2-strand streaks blended into pale lilac). No Clump modifier then: even at
    factor 0 its tip spread moved strands up to 7 mm. Returns the Clump Map."""
    if factor == 0.0:
        old = ob.modifiers.get("Clump Hair Curves")
        if old is not None:
            ob.modifiers.remove(old)
        cm = ob.modifiers.get("Clump Map")
        if cm is None:
            cm = _modifier(ob, clump_map_group(), {}, name="Clump Map")
            names = [m.name for m in ob.modifiers]
            after = next((n for n in ("Strand Layers", "Duplicate Hair Curves", "Shapes to Hair") if n in names), None)
            if after is not None:
                ob.modifiers.move(names.index("Clump Map"), names.index(after) + 1)
        cm.node_group = clump_map_group()
        if surface is None and ob.parent is not None and ob.parent.type == "MESH":
            surface = ob.parent
        _set_inputs(cm, {"Size": size, "Along": 0.6 if along is None else along, "Seed": seed, "Depth": depth,
                         "Surface": surface, "Pull": 0.0, "Start": 0.0})
        cm.show_viewport = cm.show_render = True
        return cm
    md = ob.modifiers.get("Clump Hair Curves")
    if md is None:
        md = _modifier(ob, _assets()["Clump Hair Curves"], {}, name="Clump Hair Curves")
        names = [m.name for m in ob.modifiers]
        after = next((n for n in ("Strand Layers", "Duplicate Hair Curves", "Shapes to Hair") if n in names), None)
        if after is not None:
            ob.modifiers.move(names.index("Clump Hair Curves"), names.index(after) + 1)
    cm = ob.modifiers.get("Clump Map") or _modifier(ob, clump_map_group(), {}, name="Clump Map")
    cm.node_group = clump_map_group()                               # an older Clump Map is rebuilt
    if surface is None and ob.parent is not None and ob.parent.type == "MESH":
        surface = ob.parent
    tips = shape > 0.5                                              # gathers only near the tips: the eased pull
    start = min(max(2.0 * shape - 1.0, 0.0), 0.95)
    if along is None:
        along = (1.0 + start) / 2.0 if tips else 0.6
    _set_inputs(cm, {"Size": size, "Along": along, "Seed": seed, "Depth": depth, "Surface": surface,
                     "Pull": factor, "Start": start})
    names = [m.name for m in ob.modifiers]
    i, j = names.index("Clump Map"), names.index("Clump Hair Curves")
    if i > j:                                                       # the map goes right before the Clump
        ob.modifiers.move(i, j)
    elif i < j - 1:
        ob.modifiers.move(i, j - 1)
    # Shape 0 is the bundled Clump's "the same all along": the pull is then hs_clump_pull's alone
    vals = {"Factor": factor, "Shape": 0.0 if tips else shape, "Existing Guide Map": False}
    if tip_spread is not None:
        vals["Tip Spread"] = tip_spread
    _set_inputs(md, vals)
    for it in md.node_group.interface.items_tree:
        if getattr(it, "in_out", "") == "INPUT" and it.name == "Guide Index":
            sock = getattr(md.properties.inputs, it.identifier)
            sock.type, sock.attribute_name = "ATTRIBUTE", CLUMP_ATTR
        if getattr(it, "in_out", "") == "INPUT" and it.name == "Factor":
            sock = getattr(md.properties.inputs, it.identifier)
            if tips:
                sock.type, sock.attribute_name = "ATTRIBUTE", CLUMP_PULL_ATTR
            else:
                sock.type = "VALUE"
        if getattr(it, "in_out", "") == "OUTPUT" and it.name == "Guide Index":
            getattr(md.properties.outputs, it.identifier).attribute_name = ""
    md.show_viewport = md.show_render = cm.show_viewport = cm.show_render = True
    return md


# The Hair Material panel (the add-on) edits these nodes of a hair_material() material, found by name: two colour
# ramps, and the inputs of three node groups
MAT_COLOURS = "HS Strand Colours"
MAT_GRADIENT = "HS Root to Tip"
MAT_PICK = "HS Strand Pick"        # Seed, Streaks, Clumps -> which strand colour; Tip Share -> takes Root to Tip
MAT_ALONG = "HS Along Strand"      # Length, Stagger -> where on the Root to Tip ramp
MAT_SHADE = "HS Shade"             # Brightness
MAT_BSDF = "HS Hair BSDF"
MAT_TINT = "EEVEE Highlight Tint"  # Factor: EEVEE's highlights white (0) to the strand colour (1)
MAT_GROUPS_VERSION = 2             # 2: Tip Share and Stagger (1.2.27)
# what the panel's New makes: brown strands, some lighter, darker at the roots, Huang highlights
HAIR_LOOK = dict(colours=((0.0, (0.035, 0.016, 0.009)), (0.6, (0.06, 0.028, 0.015))),
                 gradient=((0.0, (0.003, 0.002, 0.002), 0.8), (0.35, (0.003, 0.002, 0.002), 0.0)),
                 by_streak=0.85, by_clump=0.1, vary=0.12, model="HUANG", roughness=0.2, reflection=0.4,
                 random_roughness=0.35)


def is_hair_material(mat):
    """A material made by hair_material(), with the nodes the Hair Material panel edits."""
    return mat is not None and mat.node_tree is not None and MAT_COLOURS in mat.node_tree.nodes


class _Nodes:
    """Builds shader nodes: n.math("ADD", a, 0.5, x, y) takes sockets or numbers for inputs."""
    def __init__(self, nt):
        self.nt = nt

    def node(self, kind, x, y, name=None, label=None):
        n = self.nt.nodes.new(kind)
        n.location = (x, y)
        if name:
            n.name = name
        if label:
            n.label = label
        return n

    def put(self, sock, v):
        if isinstance(v, (int, float)):
            sock.default_value = v
        else:
            self.nt.links.new(v, sock)

    def math(self, op, a, b, x, y, c=None):
        m = self.node("ShaderNodeMath", x, y)
        m.operation = op
        for sock, v in zip(m.inputs, (a, b) if c is None else (a, b, c)):
            self.put(sock, v)
        return m.outputs[0]

    def mix(self, data_type, fac, a, b, x, y, blend="MIX"):
        m = self.node("ShaderNodeMix", x, y)
        m.data_type = data_type
        if data_type == "RGBA":
            m.blend_type = blend
        for sock, v in ((_in(m, "Factor"), fac), (_in(m, "A"), a), (_in(m, "B"), b)):
            self.put(sock, v)
        return _out(m, "Result")


def _shader_group(name, inputs, outputs):
    """A shader node group (rebuilt when older than MAT_GROUPS_VERSION): inputs (name, kind, default, min, max,
    subtype, description), outputs (name, kind). Returns (group, _Nodes, group input node, group output node), or
    (group, None, None, None) when it is already there."""
    ng = current_group(name, "ShaderNodeTree", MAT_GROUPS_VERSION)
    if ng is not None:
        return ng, None, None, None
    ng = new_group(name, "ShaderNodeTree", MAT_GROUPS_VERSION)  # an older one stays, for the materials that use it
    for sname, kind, default, lo, hi, subtype, desc in inputs:
        s = ng.interface.new_socket(sname, in_out="INPUT", socket_type=kind)
        if kind == "NodeSocketFloat":
            s.default_value, s.min_value, s.max_value, s.subtype = default, lo, hi, subtype
        s.description = desc
    for sname, kind in outputs:
        ng.interface.new_socket(sname, in_out="OUTPUT", socket_type=kind)
    n = _Nodes(ng)
    return ng, n, n.node("NodeGroupInput", -1300, 0), n.node("NodeGroupOutput", 300, 0)


def strand_pick_group():
    """Which strand colour a strand takes, 0-1 (the Strand Colours ramp's input). Its own random draw; Streaks of
    the strands take their streak's draw (hs_streak) instead, and Clumps of them their clump's (hs_clump). Hair
    without the attribute reads 0 everywhere, and so does group 0: those strands keep their own draw.
    Tip: 1 on the Tip Share of the strands that take the Root to Tip ramp, 0 on the rest, drawn by whole big clumps
    (else streaks, else strands): dyed ends come in pieces a colourist would paint, not strand by strand, which
    blends into one muddy colour at a distance."""
    ng, n, gin, gout = _shader_group(MAT_PICK, (
        ("Seed", "NodeSocketFloat", 0.0, 0.0, 1e6, "NONE", "Another draw of which strand gets which colour"),
        ("Streaks", "NodeSocketFloat", 0.0, 0.0, 1.0, "FACTOR",
         "Share of the strands that take their streak's colour (strands made together, a few mm wide)"),
        ("Clumps", "NodeSocketFloat", 0.0, 0.0, 1.0, "FACTOR", "Share of the strands that take their big clump's colour"),
        ("Tip Share", "NodeSocketFloat", 1.0, 0.0, 1.0, "FACTOR",
         "Share of the big clumps that take the Root to Tip ramp; the rest keep their strand colour root to tip"),
    ), (("Pick", "NodeSocketFloat"), ("Tip", "NodeSocketFloat")))
    if n is None:
        return ng
    info = n.node("ShaderNodeHairInfo", -1300, 400)
    rnd = info.outputs["Random"]

    def draw(key, offset, y):
        """A random number 0-1 for each value of key (a strand's, a group's), a new one for each seed."""
        xy = n.node("ShaderNodeCombineXYZ", -700, y)
        n.put(xy.inputs[0], key)
        n.put(xy.inputs[1], n.math("ADD", _out(gin, "Seed"), offset, -900, y))
        wn = n.node("ShaderNodeTexWhiteNoise", -500, y)
        wn.noise_dimensions = "2D"
        n.put(wn.inputs["Vector"], xy.outputs[0])
        return wn.outputs["Value"]

    def group_key(attr, other, y):
        """The strand's group (attr), or other where it has none (group 0, or hair without the attribute)."""
        a = n.node("ShaderNodeAttribute", -1300, y)
        a.attribute_type, a.attribute_name = "GEOMETRY", attr
        return n.mix("FLOAT", n.math("LESS_THAN", a.outputs["Fac"], 0.5, -1100, y + 80), a.outputs["Fac"], other, -1100, y - 80)

    def take(pick, attr, offset, share, y):
        """The share of strands that take their group's draw instead of the one they have."""
        takes = n.math("LESS_THAN", draw(rnd, offset + 0.1, y - 220), share, -300, y - 220)
        return n.mix("FLOAT", takes, pick, draw(group_key(attr, rnd, y), offset, y), -100, y)

    pick = draw(rnd, 0.0, 300)
    pick = take(pick, STREAK_ATTR, 0.6, _out(gin, "Streaks"), 0)
    pick = take(pick, CLUMP_ATTR, 0.3, _out(gin, "Clumps"), -500)
    n.put(gout.inputs["Pick"], pick)
    piece = group_key(CLUMP_ATTR, group_key(STREAK_ATTR, rnd, -1300), -1100)
    # 0.0001-0.9999, so Tip Share 1 is every strand and 0 none
    tip = n.math("MULTIPLY_ADD", draw(piece, 10.0, -1100), 0.9998, -300, -1100, c=0.0001)
    n.put(gout.inputs["Tip"], n.math("LESS_THAN", tip, _out(gin, "Tip Share"), -100, -1100))
    return ng


def along_strand_group():
    """Where a point is on the Root to Tip ramp: its share of the strand (Intercept), or with Length above 0 its
    distance from the root over Length, so strands of any length change colour the same distance down. Stagger
    moves each strand's ramp up or down by up to that much (its own random draw): a ragged colour change."""
    ng, n, gin, gout = _shader_group(MAT_ALONG, (
        ("Length", "NodeSocketFloat", 0.0, 0.0, 10.0, "DISTANCE",
         "0: the ramp spans each whole strand. Above 0 it spans this distance from the root"),
        ("Stagger", "NodeSocketFloat", 0.0, 0.0, 1.0, "FACTOR",
         "Each strand's ramp moved up or down by up to this share: a ragged colour change, not a line"),
    ), (("Along", "NodeSocketFloat"),))
    if n is None:
        return ng
    info = n.node("ShaderNodeHairInfo", -1300, 200)
    length = _out(gin, "Length")
    down = n.math("MULTIPLY", info.outputs["Intercept"],
                  n.math("DIVIDE", info.outputs["Length"], n.math("MAXIMUM", length, 1e-5, -1100, -100), -900, 0), -700, 0)
    along = n.mix("FLOAT", n.math("GREATER_THAN", length, 0.0, -900, 200), info.outputs["Intercept"], down, -400, 100)
    xy = n.node("ShaderNodeCombineXYZ", -900, -300)
    n.put(xy.inputs[0], info.outputs["Random"])
    xy.inputs[1].default_value = 0.35
    wn = n.node("ShaderNodeTexWhiteNoise", -700, -300)
    wn.noise_dimensions = "2D"
    n.put(wn.inputs["Vector"], xy.outputs[0])
    shift = n.math("MULTIPLY", n.math("MULTIPLY_ADD", wn.outputs["Value"], 2.0, -500, -300, c=-1.0),
                   _out(gin, "Stagger"), -300, -300)
    n.put(gout.inputs["Along"], n.math("ADD", along, shift, -100, 0))
    return ng


def shade_group():
    """Each strand up to Brightness lighter or darker (its own random draw): one colour on every strand reads as a
    smooth surface."""
    ng, n, gin, gout = _shader_group(MAT_SHADE, (
        ("Color", "NodeSocketColor", None, None, None, None, "The strand's colour"),
        ("Brightness", "NodeSocketFloat", 0.0, 0.0, 1.0, "FACTOR", "Each strand up to this share lighter or darker"),
    ), (("Color", "NodeSocketColor"),))
    if n is None:
        return ng
    info = n.node("ShaderNodeHairInfo", -1300, 300)
    xy = n.node("ShaderNodeCombineXYZ", -1100, 300)
    n.put(xy.inputs[0], info.outputs["Random"])
    xy.inputs[1].default_value = 0.75
    wn = n.node("ShaderNodeTexWhiteNoise", -900, 300)
    wn.noise_dimensions = "2D"
    n.put(wn.inputs["Vector"], xy.outputs[0])
    shade = n.math("MULTIPLY_ADD", n.math("MULTIPLY_ADD", wn.outputs["Value"], 2.0, -700, 300, c=-1.0),
                   _out(gin, "Brightness"), -500, 200, c=1.0)
    n.put(gout.inputs["Color"], n.mix("RGBA", 1.0, _out(gin, "Color"), shade, -200, 100, blend="MULTIPLY"))
    return ng


def hair_material(name, stops=((0.0, (0.012, 0.010, 0.010)),), roughness=0.3, radial_roughness=0.3, coat=0.0,
                  vary=0.0, alt=None, alt_share=0.5, model="CHIANG", reflection=1.0, colours=None, gradient=None,
                  by_streak=0.0, by_clump=0.0, gradient_length=0.0, seed=0, random_roughness=0.0, tip_share=1.0,
                  stagger=0.0, highlight_tint=0.0):
    """Principled Hair BSDF coloured directly (linear RGB), built from the nodes the add-on's Hair Material
    panel edits. Each strand takes one of the strand colours, and a root-to-tip gradient lies over it.
      colours: ((start, rgb), ...). Each strand draws a random number 0-1 and takes the colour whose stretch
        it lands in: ((0.0, black), (0.55, violet)) makes 55% of the strands black and 45% violet. Strand by
        strand the colours blend into one at a distance, so a mix shows through groups:
      by_streak: the share of strands that take their streak's colour instead of their own: a streak is the
        strands made together (hs_streak: a Strand Layers first-layer copy and its copies, or a guide and its
        children), a few millimetres wide; 0.6 gives fine streaks of each colour, as in a wig of mixed fibres.
      by_clump: the share that take their big clump's colour (hs_clump) instead, over the streaks: 1 whole
        clumps one colour, 0.2 some clumps darker or lighter. Hair without streaks or clumps: each strand
        on its own.
      gradient: ((position, rgb, cover), ...) along each strand, 0 root to 1 tip. Cover (0-1, the stop's
        alpha) is how much the stop hides the strand colour: ((0.0, dark, 0.8), (0.3, dark, 0.0)) darkens
        the roots and fades out by 30% down; cover 1 on every stop gives every strand the same gradient.
      gradient_length (m): 0 spreads the gradient over each whole strand; above 0 it spans that distance
        from the root, so a short fringe and a long lock change colour the same distance down.
      tip_share: the share of the strands the gradient lies over, by whole big clumps (else streaks, else
        strands); the rest keep their strand colour root to tip. 0.6 with a pink tip stop gives pink ends on
        some pieces of a blue lock, the others blue to the tip.
      stagger: each strand's gradient moved up or down by up to that share (0.1: a tenth of the strand),
        so the colour changes along a ragged edge, not a line across the lock.
      vary: each strand up to that share lighter or darker. seed: another draw of which strand gets which
        colour.
    Without `colours`, `stops` and `alt` work as before: one stop is a flat colour, more make a
    root-to-tip gradient, and `alt` is a second colour about `alt_share` of the strands take instead of
    the last stop, still dark at the root from the earlier stops (mixed brown, a few lighter or redder
    strands through darker ones). Gloss: `roughness` along the strand (lower, sharper highlights); with
    model="HUANG", `reflection` sets the primary highlight, which controls how strongly it washes out dark
    dye; with the default CHIANG, radial_roughness and coat. `random_roughness`: each strand's roughness
    varies by up to that share, so some strands glint (0.35-0.5 on a glossy wig: crisp lines, not one sheet).
    `highlight_tint` (0-1, EEVEE only): its highlights from white to the strand's own colour (see eevee_branch())."""
    if model not in {"CHIANG", "HUANG"}:
        raise ValueError(f"Unknown Principled Hair model: {model}")
    if colours is None:
        colours = [(0.0, stops[-1][1])]
        if alt is not None:
            colours.append((min(max(1.0 - alt_share, 0.0), 1.0), alt))
    if gradient is None:
        # the earlier stops over the last one: cover 1, fading to none where the last stop is
        gradient = [(p, c, 1.0) for p, c in stops[:-1]]
        if gradient:
            gradient.append((stops[-1][0], stops[-2][1], 0.0))
    gradient = gradient or [(0.0, (0.0, 0.0, 0.0), 0.0)]
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    n = _Nodes(nt)

    def group(name, ng, x, y, vals):
        g = n.node("ShaderNodeGroup", x, y, name, name[3:])
        g.node_tree = ng
        for k, v in vals.items():
            g.inputs[k].default_value = v
        return g

    def ramp(name, pts, interpolation, x, y, label):
        r = n.node("ShaderNodeValToRGB", x, y, name, label)
        r.color_ramp.interpolation = interpolation
        els = r.color_ramp.elements
        els.remove(els[1])
        els[0].position, els[0].color = pts[0][0], (*pts[0][1], pts[0][2])
        for pos, rgb, a in pts[1:]:
            els.new(pos).color = (*rgb, a)
        return r

    pick = group(MAT_PICK, strand_pick_group(), -1000, 300, {"Seed": float(seed), "Streaks": by_streak, "Clumps": by_clump,
                                                             "Tip Share": tip_share})
    strand = ramp(MAT_COLOURS, [(p, c, 1.0) for p, c in colours], "CONSTANT", -750, 300, "Strand Colours")
    n.put(strand.inputs[0], pick.outputs["Pick"])
    along = group(MAT_ALONG, along_strand_group(), -1000, -50, {"Length": gradient_length, "Stagger": stagger})
    grad = ramp(MAT_GRADIENT, gradient, "LINEAR", -750, -50, "Root to Tip")
    n.put(grad.inputs[0], along.outputs["Along"])
    cover = n.math("MULTIPLY", grad.outputs["Alpha"], pick.outputs["Tip"], -500, -250)
    col = n.mix("RGBA", cover, strand.outputs["Color"], grad.outputs["Color"], -450, 150)
    shade = group(MAT_SHADE, shade_group(), -250, 150, {"Brightness": vary})
    n.put(shade.inputs["Color"], col)
    h = n.node("ShaderNodeBsdfHairPrincipled", 0, 150, MAT_BSDF, "Hair BSDF")
    h.model, h.parametrization = model, "COLOR"
    # all of them, so switching the model in the panel keeps the values passed here
    for sock, v in (("Roughness", roughness), ("Reflection", reflection), ("Radial Roughness", radial_roughness),
                    ("Coat", coat), ("Random Roughness", random_roughness)):
        hair_input(h, sock).default_value = v
    n.put(h.inputs["Color"], shade.outputs["Color"])
    out = n.node("ShaderNodeOutputMaterial", 300, 150)
    n.put(out.inputs["Surface"], h.outputs[0])
    eevee_branch(mat, highlight_tint=highlight_tint)
    return mat


def make_controllable(mat):
    """Rebuilds a hair material made another way (an add-on before 1.2.13, or by hand, with a Principled Hair BSDF)
    as a hair_material() in place, so every hair that has it keeps it: the same model and gloss, and its colour (a
    flat colour, or a colour ramp along the strand, the older alt colour and brightness variation as hair_material's
    own). Other nodes are replaced. Returns the material, or None when it has no Principled Hair BSDF."""
    nodes = mat.node_tree.nodes if mat is not None and mat.node_tree is not None else ()
    h = next((n for n in nodes if n.bl_idname == "ShaderNodeBsdfHairPrincipled"), None)
    if h is None:
        return None
    kw = {"model": h.model, "roughness": h.inputs["Roughness"].default_value,
          "reflection": hair_input(h, "Reflection").default_value, "coat": hair_input(h, "Coat").default_value,
          "radial_roughness": hair_input(h, "Radial Roughness").default_value}
    others = {s: hair_input(h, s).default_value for s in ("IOR", "Random Roughness", "Transmission", "Secondary Reflection",
                                                           "Aspect Ratio", "Offset")}
    # the colour, back from the BSDF: the older hair_material's multiply (brightness), alt mix, then its ramp
    stops, sock = None, h.inputs["Color"]
    while sock.is_linked:
        n = sock.links[0].from_node
        if n.bl_idname == "ShaderNodeValToRGB":
            stops = [(e.position, tuple(e.color[:3])) for e in n.color_ramp.elements]
            break
        if n.bl_idname != "ShaderNodeMix" or n.data_type != "RGBA":
            break
        b = _in(n, "B")
        if n.blend_type == "MULTIPLY" and b.is_linked and b.links[0].from_node.bl_idname == "ShaderNodeMapRange":
            kw["vary"] = b.links[0].from_node.inputs["To Max"].default_value - 1.0
        elif n.blend_type == "MIX" and not b.is_linked:
            kw["alt"] = tuple(b.default_value[:3])
            f = _in(n, "Factor")
            pick = f.links[0].from_node if f.is_linked else None
            if pick is not None and pick.bl_idname == "ShaderNodeMath" and pick.inputs[0].is_linked:
                pick = pick.inputs[0].links[0].from_node
            if pick is not None and pick.bl_idname == "ShaderNodeMapRange":
                kw["alt_share"] = 1.0 - pick.inputs["From Min"].default_value - 0.05
        a = _in(n, "A")
        if not a.is_linked:
            stops = [(0.0, tuple(a.default_value[:3]))]
            break
        sock = a
    if stops is None:
        stops = [(0.0, tuple(sock.default_value[:3]))]
    hair_material(mat.name, stops=stops, **kw)
    h = mat.node_tree.nodes[MAT_BSDF]
    for s, v in others.items():
        hair_input(h, s).default_value = v
    sync_eevee(mat)
    return mat


def hair_material_outdated(mat):
    """A hair_material() made with older node groups (before MAT_GROUPS_VERSION): it lacks the newer settings
    (Tip Share and Stagger, 1.2.27) until update_hair_material()."""
    if not is_hair_material(mat):
        return False
    nodes = mat.node_tree.nodes
    for name in (MAT_PICK, MAT_ALONG, MAT_SHADE):
        g = nodes.get(name)
        if g is None or g.node_tree is None or g.node_tree.get("hs_version", 1) < MAT_GROUPS_VERSION:
            return True
    return False


def update_hair_material(mat):
    """Rebuilds a hair_material() in place with the current node groups, keeping every setting: both ramps (stops,
    interpolation), the groups' inputs and the hair BSDF's. Every hair that has it keeps it."""
    nodes = mat.node_tree.nodes

    def ramp(name):
        n = nodes.get(name)
        if n is None:
            return None, None
        cr = n.color_ramp
        return ([(e.position, tuple(e.color[:3]), e.color[3]) for e in cr.elements],
                (cr.interpolation, cr.color_mode, cr.hue_interpolation))

    def inp(name, socket, default):
        g = nodes.get(name)
        s = g.inputs.get(socket) if g is not None else None
        return s.default_value if s is not None else default

    colours, colours_look = ramp(MAT_COLOURS)
    gradient, gradient_look = ramp(MAT_GRADIENT)
    h = nodes.get(MAT_BSDF)
    bsdf = {s.name: s.default_value for s in (h.inputs if h else ()) if s.type == "VALUE" and not s.is_linked}
    tint = highlight_tint_of(mat)
    model = h.model if h else "CHIANG"
    hair_material(mat.name, colours=[(p, c) for p, c, _a in colours], gradient=gradient, model=model,
                  by_streak=inp(MAT_PICK, "Streaks", 0.0), by_clump=inp(MAT_PICK, "Clumps", 0.0),
                  seed=int(round(inp(MAT_PICK, "Seed", 0.0))), tip_share=inp(MAT_PICK, "Tip Share", 1.0),
                  gradient_length=inp(MAT_ALONG, "Length", 0.0), stagger=inp(MAT_ALONG, "Stagger", 0.0),
                  vary=inp(MAT_SHADE, "Brightness", 0.0), highlight_tint=tint)
    nodes = mat.node_tree.nodes
    for name, look in ((MAT_COLOURS, colours_look), (MAT_GRADIENT, gradient_look)):
        if look is not None:
            cr = nodes[name].color_ramp
            cr.interpolation, cr.color_mode, cr.hue_interpolation = look
    h = nodes[MAT_BSDF]
    for s in h.inputs:
        if s.name in bsdf:
            s.default_value = bsdf[s.name]
    sync_eevee(mat)
    return mat


def material_inputs(ob):
    """The Material inputs of a hair object's modifiers (Shapes to Hair's)."""
    for md in ob.modifiers:
        if md.type == "NODES" and md.node_group is not None:
            for it in md.node_group.interface.items_tree:
                if getattr(it, "in_out", "") == "INPUT" and getattr(it, "socket_type", "") == "NodeSocketMaterial":
                    yield getattr(md.properties.inputs, it.identifier)


def hair_material_of(ob):
    """The material a hair object renders with: its Shapes to Hair's Material input, which sets the material inside
    the modifier stack, over the material slot; else its active slot's."""
    return next((m.value for m in material_inputs(ob) if m.value is not None), None) or ob.active_material


def use_material(ob, mat):
    """Puts a material on a hair object: in its Shapes to Hair (what renders) and its first material slot."""
    for m in material_inputs(ob):
        m.value = mat
    if ob.data.materials:
        ob.data.materials[0] = mat
    else:
        ob.data.materials.append(mat)


# A section's hair and its strays (strays()) are two objects. A material the add-on puts on the hair goes on the
# strays too (1.2.158): left without one they render white-grey over the hair. Strays keep a material of their own
# only when a person gave it to them on purpose (the Hair Material panel with the strays picked), noted as OWN.
STRAYS_TAG = "hs_strays"          # on a strays() object (older files: an object named "Strays ...")
OWN_MATERIAL = "hs_own_material"  # on strays: the material a person gave them on purpose; while they have it, they keep it


def is_strays(ob):
    """A strays() object: loose hairs beside a section's hair."""
    return ob is not None and ob.type == "CURVES" and (bool(ob.get(STRAYS_TAG)) or ob.name.startswith("Strays "))


def _sections_of_hair():
    """{curves object: the sections its Shapes to Hair reads}, every curves object in one pass."""
    return {o: set(_shape_collections(o)) for o in bpy.data.objects if o.type == "CURVES"}


def strays_of(hair, _sections=None):
    """The strays that go with a hair object: those growing from the same section, and "Strays X" beside "Hair X"."""
    if hair is None or hair.type != "CURVES" or is_strays(hair):
        return []
    sec = _sections if _sections is not None else _sections_of_hair()
    colls = sec.get(hair) or set()
    out = [o for o, c in sec.items() if o is not hair and is_strays(o) and colls & c]
    if hair.name.startswith("Hair "):
        named = bpy.data.objects.get("Strays " + hair.name[5:])
        if named is not None and is_strays(named) and named not in out:
            out.append(named)
    return out


def hair_of(strays_ob):
    """The hair objects the strays go with (the other way round from strays_of())."""
    if not is_strays(strays_ob):
        return []
    colls = set(_shape_collections(strays_ob))
    out = [o for o in bpy.data.objects if o.type == "CURVES" and not is_strays(o)
           and colls.intersection(_shape_collections(o))]
    if strays_ob.name.startswith("Strays "):
        named = bpy.data.objects.get("Hair " + strays_ob.name[7:])
        if named is not None and named.type == "CURVES" and named not in out:
            out.append(named)
    return out


def own_material(strays_ob):
    """The material a person gave these strays on purpose, while they still have it; else None."""
    mat = hair_material_of(strays_ob)
    return mat if mat is not None and strays_ob.get(OWN_MATERIAL) == mat else None


def set_own_material(strays_ob, mat):
    """Strays get `mat` and keep it when their hair's material changes (None: they follow their hair again)."""
    if mat is None:
        if OWN_MATERIAL in strays_ob:
            del strays_ob[OWN_MATERIAL]
        return
    use_material(strays_ob, mat)
    strays_ob[OWN_MATERIAL] = mat


def strays_follow(hair, mat=None):
    """Puts the hair object's material (or `mat`) on its strays, except strays with a material of their own (one a
    person gave them on purpose). Returns the strays changed."""
    mat = mat or hair_material_of(hair)
    if mat is None:
        return []
    out = []
    for s in strays_of(hair):
        if own_material(s) is None and hair_material_of(s) != mat:
            use_material(s, mat)
            out.append(s)
    return out


def strays_bare(objs=None):
    """[(hair, strays)] where the hair has a material and its strays have none: in a render the strays show as bright
    white-grey specks over the hair. objs: the hair objects to look at (default: all)."""
    objs = [o for o in (bpy.data.objects if objs is None else objs) if o.type == "CURVES" and not is_strays(o)
            and hair_material_of(o) is not None]
    if not objs:
        return []
    sec, out = _sections_of_hair(), []
    for h in objs:
        out += [(h, s) for s in strays_of(h, sec) if hair_material_of(s) is None]
    return out


def kept_materials(obs):
    """Before a section's hair is grown again: (the hair's material, the strays' own material) of its hair and
    strays objects (None where they have none), for give_materials() on the new ones."""
    hair_mat = next((m for o in obs if not is_strays(o) and (m := hair_material_of(o)) is not None), None)
    own = next((m for o in obs if is_strays(o) and (m := own_material(o)) is not None), None)
    return hair_mat, own


def give_materials(obs, hair_mat, own=None):
    """After a section's hair is grown again: the hair objects get hair_mat (when not None), the strays their own
    material (own) or else the hair's."""
    for o in obs:
        if is_strays(o):
            if own is not None:
                set_own_material(o, own)
            elif hair_mat is not None:
                use_material(o, hair_mat)
        elif hair_mat is not None:
            use_material(o, hair_mat)


def hair_input(node, name):
    """A Principled Hair BSDF input by name, also one the current model doesn't use (node.inputs[name] only finds
    those it does)."""
    return next(s for s in node.inputs if s.name == name)


def sync_eevee(mat):
    """The EEVEE surface (eevee_branch) takes the hair BSDF's gloss: roughness, IOR, coat (Chiang) and the
    primary highlight (Huang's Reflection as specular). The Hair Material panel calls it on every change."""
    nodes = mat.node_tree.nodes
    hair = next((n for n in nodes if n.bl_idname == "ShaderNodeBsdfHairPrincipled"), None)
    pb = nodes.get("EEVEE Surface")
    if hair is None or pb is None:
        return
    # the hair BSDF's roughness is along the strand; on a round strand a little more reads the same
    pb.inputs["Roughness"].default_value = min(1.0, hair.inputs["Roughness"].default_value + 0.12)
    pb.inputs["IOR"].default_value = hair.inputs["IOR"].default_value
    huang = hair.model == "HUANG"
    pb.inputs["Coat Weight"].default_value = 0.0 if huang else hair_input(hair, "Coat").default_value
    # a tinted highlight is a darker one (white times the strand colour): up to twice the level makes up for it
    pb.inputs["Specular IOR Level"].default_value = (0.5 * (hair_input(hair, "Reflection").default_value if huang else 1.0)
                                                     * (1.0 + highlight_tint_of(mat)))


def highlight_tint_of(mat):
    """A hair material's Highlight Tint (0-1; 0 when it has none)."""
    n = mat.node_tree.nodes.get(MAT_TINT) if mat is not None and mat.node_tree else None
    return _in(n, "Factor").default_value if n is not None else 0.0


def eevee_branch(mat, translucency=0.2, variation=None, highlight_tint=None):
    """EEVEE doesn't render the hair BSDFs (Principled Hair BSDF and Hair BSDF are Cycles only), so a hair
    material gets two outputs: the hair BSDF goes to a Cycles-only output, and an EEVEE-only output gets a
    Principled BSDF in the same colour (a 0.0-1.0 colour ramp along the strand carries over) mixed with a little
    Translucent BSDF for light through the strands, each strand a touch lighter or darker (Curves Info
    Random; `variation` 0.15, none on a hair_material(), whose Brightness does it for both engines), and the
    strand's own thickness as the material thickness so light passes through a hair, not the whole head.
    Its gloss follows the hair BSDF (sync_eevee). Works on an existing hair material too; running it again
    replaces its EEVEE nodes, keeping its Highlight Tint unless `highlight_tint` is given.
    Highlight Tint: the Principled BSDF's highlights are white, and on saturated dye they wash the colour out
    grey, where real hair's second highlight comes back through the strand in its colour. 0 keeps them white,
    1 tints them the strand's colour (Specular Tint). Matched to a royal blue reference in EEVEE: 1 kept the blue
    (median saturation 0.89 against 0.52 white), 2026-12-11."""
    if variation is None:
        variation = 0.0 if is_hair_material(mat) else 0.15
    if highlight_tint is None:
        highlight_tint = highlight_tint_of(mat)
    nt = mat.node_tree
    hair = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfHairPrincipled"), None)
    if hair is None:
        return mat
    for n in [n for n in nt.nodes if n.name.startswith("EEVEE ")]:
        nt.nodes.remove(n)
    for n in nt.nodes:
        if n.bl_idname == "ShaderNodeOutputMaterial":
            n.target = "CYCLES"
    N, L = nt.nodes.new, nt.links.new
    def node(kind, name):
        n = N(kind)
        n.name = n.label = "EEVEE " + name
        n.location = (hair.location.x, hair.location.y - 420 - 40 * len([x for x in nt.nodes if x.name.startswith("EEVEE ")]))
        return n
    info = node("ShaderNodeHairInfo", "Curves Info")
    vary = node("ShaderNodeMapRange", "Strand Variation")
    L(info.outputs["Random"], vary.inputs["Value"])
    vary.inputs["To Min"].default_value = 1.0 - variation
    vary.inputs["To Max"].default_value = 1.0 + variation
    col = node("ShaderNodeMix", "Strand Colour")
    col.data_type, col.blend_type = "RGBA", "MULTIPLY"
    _in(col, "Factor").default_value = 1.0
    src = hair.inputs["Color"]
    if src.is_linked:
        L(src.links[0].from_socket, _in(col, "A"))
    else:
        _in(col, "A").default_value = src.default_value
    L(vary.outputs["Result"], _in(col, "B"))
    pb = node("ShaderNodeBsdfPrincipled", "Surface")
    L(_out(col, "Result"), pb.inputs["Base Color"])
    tint = node("ShaderNodeMix", "Highlight Tint")
    tint.data_type, tint.blend_type = "RGBA", "MIX"
    _in(tint, "Factor").default_value = highlight_tint
    _in(tint, "A").default_value = (1.0, 1.0, 1.0, 1.0)
    L(_out(col, "Result"), _in(tint, "B"))
    L(_out(tint, "Result"), pb.inputs["Specular Tint"])
    tr = node("ShaderNodeBsdfTranslucent", "Through")
    L(_out(col, "Result"), tr.inputs["Color"])
    mix = node("ShaderNodeMixShader", "Mix")
    mix.inputs["Fac"].default_value = translucency
    L(pb.outputs[0], mix.inputs[1])
    L(tr.outputs[0], mix.inputs[2])
    out = node("ShaderNodeOutputMaterial", "Output")
    out.target = "EEVEE"
    L(mix.outputs[0], out.inputs["Surface"])
    L(info.outputs["Thickness"], out.inputs["Thickness"])
    mat.thickness_mode = "SPHERE"
    mat.surface_render_method = "DITHERED"
    sync_eevee(mat)
    return mat


def eevee_hair_settings(scene=None):
    """Scene settings for hair in EEVEE: curves drawn as Cylinders (round strands shade correctly; Strip is
    a flat ribbon), screen-space raytracing for the highlights, and every hair material given its EEVEE output."""
    scene = scene or bpy.context.scene
    scene.render.hair_type = "CYLINDER"
    scene.eevee.use_raytracing = True
    for m in bpy.data.materials:
        if m.use_nodes and any(n.bl_idname == "ShaderNodeBsdfHairPrincipled" for n in m.node_tree.nodes):
            eevee_branch(m)


# ---------------------------------------------------------------- checks

def _pick():
    """the add-on's mesh queries, which also read objects Blender has not evaluated"""
    if __package__:
        from .hairmesh.blender import pick
    else:
        from hairmesh.blender import pick
    return pick


@contextmanager
def _shown(objects):
    """Objects that are disabled in viewports, or in a collection that is, enabled for the length of the block
    (1.2.119). Blender does not evaluate such an object: evaluated_get() gives the object itself, a hair object's
    data then has no strands, a mesh gives BVHTree.FromObject nothing ("Cannot get a mesh from object"), and once
    the file has been reopened its matrix_world is identity. An object with only its eye off, or in a collection
    with its eye off, is evaluated as usual. On a weak machine the hair, the cap and the helper meshes are kept
    disabled, and the checks must read them all the same. Every switch is put back as it was afterwards, also on
    an error. A collection that is excluded from the view layer is left alone (including it again does not give
    back what it held as it was): what is in it stays unevaluated, and the caller says so."""
    objects = [o for o in dict.fromkeys(objects) if o is not None]
    off = [o for o in objects if o.hide_viewport]
    off += [c for c in bpy.data.collections if c.hide_viewport and any(c.all_objects.get(o.name) == o for o in objects)]
    try:
        for o in off:
            o.hide_viewport = False
        if off:
            bpy.context.view_layer.update()
        yield
    finally:
        for o in off:
            o.hide_viewport = True
        if off:
            bpy.context.view_layer.update()


def _evaluated(ob, dg):
    """Has Blender evaluated ob in this dependency graph? Not when it is disabled in viewports, or in a collection
    that is disabled or excluded from the view layer: evaluated_get() then hands back the object itself."""
    return ob.evaluated_get(dg).is_evaluated


def _world(ob, dg):
    """ob's world matrix: Blender's when it has evaluated the object, else from its saved transforms
    (pick.reference_matrix: an object that was not evaluated since the file opened has an identity matrix_world)"""
    return ob.matrix_world if _evaluated(ob, dg) else _pick().reference_matrix(ob)


def _face_tree(ob, dg):
    """a BVH tree of mesh object ob as it is evaluated, in its own space, that answers with each face's own normal
    (pick.face_tree(), 1.2.133). BVHTree.FromObject answers with the triangle's: on a bent face of many sides a
    triangle can face against its face, and a point in the air over it reads as behind the skin."""
    return _pick().mesh_tree(ob.evaluated_get(dg).data)


def _mesh_tree(ob, dg):
    """(BVH tree, the mesh it was made of, world matrix) of mesh object ob as it is evaluated. For an object Blender
    has not evaluated even when enabled in viewports (in a collection excluded from the view layer): its own mesh,
    without its modifiers, placed from its saved transforms, as Rest On Body reads such an object (pick.nearest_on).
    Both trees answer with each face's own normal (pick.face_tree(), 1.2.133), and are made the same way, so a mesh
    with no modifiers gives the same answers shown or hidden. Up to 1.2.132 the evaluated one was
    BVHTree.FromObject's, which answers with the triangle's normal: on a stand-in made by hand a point in the air
    beside the neck read as 62 mm under its skin."""
    pick = _pick()
    if _evaluated(ob, dg):
        evaluated = ob.evaluated_get(dg)
        return pick.mesh_tree(evaluated.data), evaluated.data, evaluated.matrix_world.copy()
    ob.data.calc_loop_triangles()
    return pick._own_tree(ob), ob.data, pick.reference_matrix(ob)


def _solid(ob, dg):
    """BVH, world-to-object matrix and open-edge test on the same evaluated surface."""
    bvh, me, mw = _mesh_tree(ob, dg)
    points = np.empty((len(me.vertices), 3), dtype=np.float32)
    tris = np.empty((len(me.loop_triangles), 3), dtype=np.int32)
    me.vertices.foreach_get("co", points.ravel())
    me.loop_triangles.foreach_get("vertices", tris.ravel())
    return bvh, mw.inverted(), _pick().rim_test(tris, points)


def _strand_depth(tree, rim, points, near=None):
    """How deep a strand goes into a solid, in metres; 0.0 when it does not go in. `points`: its points from the root,
    in the space of `tree` (the solid's BVH); `rim`: its open-edge test (pick.rim_test), None for a mesh with no open
    edge; `near`: what tree.find_nearest gave for each point after the root, when the caller has it.
    A point further behind its nearest face than UNDER_SKIN is deep. On a mesh with no open edge every deep point
    after the root counts, as before 1.2.122: there is nothing to go round. On a mesh with an open edge a deep point
    counts when the strand got there through the skin, by Keep Out Of Head's rule (keep_out_group, went_in), which
    Check Through Head and Rest On Body follow too: the rule is pick.came_in() from 1.2.126. Each
    straight step from one point to the next is looked at for the last face it goes through: through a face's front
    the strand comes in, through its back it goes out. A deep point is under the skin when the strand has come in
    more often than it has gone out, or came in through the last face it met. A deep root that is not by an open edge
    counts as having come in. The step to the first deep point after one that is not deep is taken from OVER_SKIN over
    that point's nearest face when it lies lower, so a point in the skin still has the skin to go through. Hair that
    passes an open edge (a bust's cut, an open neck, an arm hole) and then hangs behind the faces there went through
    no face: it is beside the model, not in it, whether its nearest point of the mesh is the edge or lies in from it.
    Before 1.2.122 each point was judged by its nearest face alone, and one whose nearest point lay more than
    RIM_DISTANCE in from the edge counted. The root and the points within RIM_DISTANCE of an open edge are not
    measured, as before."""
    if near is None:
        near = [tree.find_nearest(p) for p in points[1:]]
    if rim is None:
        return max((0.0, *(-h for h in ((p - at[0]).dot(at[1]) for p, at in zip(points[1:], near)) if h < -UNDER_SKIN)))
    near = [tree.find_nearest(points[0]), *near]
    got, height = _pick().came_in(tree, points, near, UNDER_SKIN, OVER_SKIN, lambda c: rim(c, RIM_DISTANCE))
    return max((0.0, *(-h for h, g, at in zip(height[1:], got[1:], near[1:])
                       if h < -UNDER_SKIN and g and not rim(at[0], RIM_DISTANCE))))


DIRECTION_REACH = 0.02     # report(): a strand is judged against the lock it lies along only when its points lie, on
                           # average, within the lock's radius and this of the lock's path (children, clumps, strays and
                           # Volume wander off it that far); further off, no lock of its section is its lock
DIRECTION_BEFORE = 0.004   # an end of a strand that lies further back than this (and half the lock's radius) past the
                           # lock's root is not on the lock (baby hair below a root row): the strand is not judged.
                           # Twice that along the lock is its root zone, where neighbouring rows' roots, baby hair and
                           # the children's wander meet: a strand that never gets past it is not judged either
DIRECTION_STEP = 0.002     # the locks' paths are sampled this finely
BABY_TAG = "hs_baby_hair"  # on a baby_hair() object (1.2.175): it grows from the hairline, from no lock


class _LockPaths:
    """The locks of a section as paths from their roots, for report()'s `backwards` (1.2.175). Each lock is sampled
    every DIRECTION_STEP with how far along it each sample lies from the root (s), the way it runs there (t) and its
    radius (r). A curve: every spline from its first point. A mesh with a creased root edge: every vertex reached from
    the root, by the shortest way along its edges; a converted Hair Shapes mesh (its loops along the lock, hs_row)
    only along edges that step to a later loop, so the shared tips of a fan are no shortcut.
    Up to 1.2.174 a strand ran backwards when its tip was nearer any root of the section than its root was. Hair whose
    tips end at another lock's roots (locks gathered into a tie where a braid starts on the cap; short hair beside a
    close root row) counted, and so did baby hair, which grows from no lock, against the fallback shapes. Now a strand is
    measured along the one lock it lies along. See judge()."""

    def __init__(self, collection, dg):
        from mathutils.kdtree import KDTree
        self._KDTree = KDTree
        self.locks = []                                              # (KDTree, s, t, r) per lock
        everything = []                                              # (point, lock)
        for ob in collection.all_objects:
            if ob.type == "CURVE":
                mw = _world(ob, dg)                                  # (the shapes are read as they are: hidden or not)
                scale = sum(abs(x) for x in mw.to_scale()) / 3
                for spline in ob.data.splines:
                    cps = spline.bezier_points if spline.type == "BEZIER" else spline.points
                    self._add(everything, self._curve([mw @ Vector(p.co[:3]) for p in cps],
                                                      [p.radius * scale for p in cps]))
            elif ob.type == "MESH" and "crease_edge" in ob.data.attributes:
                self._add(everything, self._mesh(ob, _world(ob, dg)))
        self.kd = KDTree(max(1, len(everything)))
        self.owner = [lock for _p, lock in everything]
        for i, (p, _lock) in enumerate(everything):
            self.kd.insert(p, i)
        self.kd.balance()

    def _add(self, everything, samples):
        if not samples:
            return
        pts, s, t, r = samples
        kd = self._KDTree(len(pts))
        for i, p in enumerate(pts):
            kd.insert(p, i)
            everything.append((p, len(self.locks)))
        kd.balance()
        self.locks.append((kd, s, t, r))

    @staticmethod
    def _curve(co, rad):
        pts, s, t, r, run = [], [], [], [], 0.0
        for i in range(len(co) - 1):
            seg = co[i + 1] - co[i]
            n = seg.length
            if n < 1e-9:
                continue
            way, k = seg / n, max(1, math.ceil(n / DIRECTION_STEP))
            for j in range(k):
                f = j / k
                pts.append(co[i] + seg * f)
                s.append(run + n * f)
                t.append(way)
                r.append(rad[i] * (1 - f) + rad[i + 1] * f)
            run += n
        if not pts:
            return None
        pts.append(co[-1].copy())
        s.append(run)
        t.append(t[-1])
        r.append(rad[-1])
        return pts, s, t, r

    @staticmethod
    def _mesh(ob, mw):
        import heapq
        me = ob.data
        V = [mw @ v.co for v in me.vertices]
        crease = me.attributes["crease_edge"].data
        roots = {v for e in me.edges if crease[e.index].value > 0.5 for v in e.vertices}
        if not roots:
            return None
        row = me.attributes.get("hs_row")
        row = [d.value for d in row.data] if row is not None and row.domain == "POINT" and len(row.data) == len(V) else None
        edges = [tuple(e.vertices) for e in me.edges]
        near = [[] for _v in V]
        for a, b in edges:
            n = (V[a] - V[b]).length
            near[a].append((b, n))
            near[b].append((a, n))
        s = [math.inf] * len(V)
        todo = [(0.0, v) for v in roots]
        for v in roots:
            s[v] = 0.0
        while todo:
            d, i = heapq.heappop(todo)
            if d > s[i]:
                continue
            for j, n in near[i]:
                if row is not None and not row[j] > row[i]:
                    continue
                if d + n < s[j]:
                    s[j] = d + n
                    heapq.heappush(todo, (d + n, j))
        way = []
        for i, p in enumerate(V):                                    # the way s grows at each vertex: its neighbours' pull
            g = Vector()
            if s[i] < math.inf:
                for j, n in near[i]:
                    if s[j] < math.inf and n > 1e-9:
                        g += (V[j] - p) * ((s[j] - s[i]) / (n * n))
            way.append(g.normalized() if g.length > 1e-9 else None)
        pts, ss, tt = [], [], []
        for i, p in enumerate(V):
            if way[i] is not None:
                pts.append(p)
                ss.append(s[i])
                tt.append(way[i])
        for a, b in edges:                                           # and along every edge, for coarse loops
            if way[a] is None or way[b] is None:
                continue
            k = math.ceil((V[a] - V[b]).length / DIRECTION_STEP)
            for j in range(1, k):
                f = j / k
                w = way[a].lerp(way[b], f)
                if w.length < 1e-9:
                    continue
                pts.append(V[a].lerp(V[b], f))
                ss.append(s[a] * (1 - f) + s[b] * f)
                tt.append(w.normalized())
        return (pts, ss, tt, [0.0] * len(pts)) if pts else None

    def judge(self, pts):
        """True: the strand runs backwards along its lock; False: it runs the way its lock runs; None: no lock of the
        section lies along it, so it is not judged.
        Its lock is the one its points lie nearest, on average, past the lock's radius: points at the root, the tip and
        every eighth of the way, mirrored, so a strand and the same strand reversed find the same lock. It is judged
        when that is within DIRECTION_REACH, when neither end lies further back past the lock's root than
        DIRECTION_BEFORE and half the lock's radius, when its further end gets past twice that (the root zone: baby
        hair under a lock swept up from the hairline lies there), and when its ends lie apart along the lock by at least
        half of how far apart they lie (1 mm at least): a strand across a lock says nothing of its way. Each end's place along
        the lock is that of its nearest sample, carried on along the lock's way there. Every condition reads the root
        and the tip alike, so a strand that is judged is judged reversed too, and then the other way."""
        n = len(pts)
        if n < 2 or not self.locks:
            return None
        some = {round((n - 1) * k / 8) for k in range(9)}
        some = sorted(some | {n - 1 - i for i in some})
        candidates = {self.owner[j] for i in some for _co, j, _d in self.kd.find_n(pts[i], 4)}
        best = None
        for lock in candidates:
            kd, _s, _t, r = self.locks[lock]
            near = [kd.find(pts[i]) for i in some]
            off = sum(d - r[j] for _co, j, d in near) / len(near)
            if best is None or off < best[0]:
                best = (off, lock, near)
        off, lock, near = best
        if off > DIRECTION_REACH:
            return None
        _kd, s, t, r = self.locks[lock]
        ends = [(s[j] + (p - co).dot(t[j]), DIRECTION_BEFORE + 0.5 * r[j])
                for p, (co, j, _d) in ((pts[0], near[0]), (pts[-1], near[-1]))]
        if any(along < -zone for along, zone in ends):
            return None
        if max(ends)[0] < 2 * min(ends)[1]:                          # (the zone at the end nearer the root)
            return None
        run = ends[1][0] - ends[0][0]
        if abs(run) < max(0.001, 0.5 * (pts[-1] - pts[0]).length):
            return None
        return run < 0


def _grows_from_hairline(ob):
    """baby_hair(), or a bake of it: hair that grows from the hairline, from no lock (BABY_TAG)"""
    seen = set()
    while ob is not None and ob not in seen:
        seen.add(ob)
        if ob.get(BABY_TAG):
            return True
        ob = bpy.data.objects.get(ob.get("hs_source", ""))
    return False


def _source_section(ob, fallback):
    """A bake can point to baked guides, which in turn point to live hair."""
    seen = set()
    while ob is not None and ob not in seen:
        seen.add(ob)
        section = next(_shape_collections(ob), None)
        if section is not None:
            return section
        ob = bpy.data.objects.get(ob.get("hs_source", ""))
    return fallback


def report(hair_objects, surface=None, shapes=SHAPES, cap=None, avoid=None, *, render_density=False):
    """Counts and checks on the evaluated hair: strands, length range, how far roots are from the
    surface, and `backwards`: strands that run from the tip of the lock they lie along towards its root (should be
    about 0), of the `direction_checked` strands that lie along a lock of their section (_LockPaths.judge, 1.2.175).
    `direction_unjudged`, when there are any: strands no lock of the section lies along (they lie across it or away
    from every lock), not counted either way. When no strand of an object can be judged, `backwards` is None and
    `direction` says why ("untested: ..."), and a line is printed: baby hair grows from no lock, and hair whose section
    has no lock or no lock along its strands has nothing to be measured against. With the head as `surface`, `inside`: strands that go into it, or into anything in
    `avoid` (horns...), by more than 0.5 mm (must be 0: no hair through the model). A strand goes in when it
    gets under the skin through the skin, or is under it from its root on (_strand_depth); one that passes an
    open edge of the mesh and hangs behind the faces there (below a bust's cut) is not inside (1.2.122). With `cap`,
    `off_cap`: strands whose root is more than 1 mm off the hair cap (must be 0: hair grows only
    from the cap). Check direction against each object's own section, using `shapes` as a fallback
    for hair without a live source. By default, sample the viewport hair: the counts are then of the
    viewport share of the children, not of what renders (strand_counts() gives that, without
    evaluating the children). With render_density=True,
    check every strand at render density, one object at a time, then restore its preview settings.
    Hair objects, the surface, the cap and what is in `avoid` may be disabled in viewports or hidden with the eye
    (1.2.119): what is disabled, or in a disabled collection, is enabled while it is read and put back as it was,
    also on an error. A hair object Blender still does not evaluate (it is in a collection that is excluded from
    the view layer) has no strands to read: its entry is {"strands": None, "checked": 0, "unread": why}, never a
    count of 0, and a line is printed."""
    hair_objects = [bpy.data.objects[ob] if isinstance(ob, str) else ob for ob in hair_objects]
    surf = (bpy.data.objects[surface] if isinstance(surface, str) else surface) if surface else None
    others = []
    if avoid is not None:
        coll = bpy.data.collections[avoid] if isinstance(avoid, str) else avoid
        objs = coll.all_objects if isinstance(coll, bpy.types.Collection) else [_ob(o) for o in coll]
        others = [o for o in objs if o.type == "MESH"]
    c = _ob(cap) if cap is not None else None
    with _shown([surf, c, *others, *hair_objects]):
        return _report(hair_objects, surf, shapes, c, others, render_density)


def _report(hair_objects, surf, shapes, c, others, render_density):
    """report() on objects that are enabled in viewports"""
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = mi = cap_bvh = cap_mi = None
    rim = None
    solids = []
    if surf is not None:
        bvh, mi, rim = _solid(surf, dg)
        solids.append((bvh, mi, rim))
    solids += [_solid(o, dg) for o in others]
    if c is not None:
        cap_bvh, _mesh, cap_mw = _mesh_tree(c, dg)
        cap_mi = cap_mw.inverted()
    fallback = bpy.data.collections.get(shapes) if isinstance(shapes, str) else shapes
    paths = {None: None}

    def inspect(ob, depsgraph):
        section = _source_section(ob, fallback)
        if _grows_from_hairline(ob):
            lock_paths, untested = None, ("baby hair grows from the hairline, from no lock, so no lock says which way "
                                          "it should run")
        else:
            if section not in paths:
                paths[section] = _LockPaths(section, dg)
            lock_paths = paths[section]
            untested = (None if lock_paths is not None and lock_paths.locks else
                        "no shapes to measure it against (pass shapes=, the collection it was grown from)"
                        if section is None else f"its section {section.name!r} has no lock (a curve, or a mesh with a "
                        "creased root edge)")
            if untested:
                lock_paths = None
        if not _evaluated(ob, depsgraph):
            why = ("Blender does not evaluate this object in this view layer (it is in a collection that is "
                   "excluded from it, or in no collection of this scene): its strands were not read")
            print(f"REPORT {ob.name}: {why}")
            return {"strands": None, "checked": 0, "unread": why}
        world = ob.evaluated_get(depsgraph).matrix_world.copy()
        ev = ob.evaluated_get(depsgraph).data
        n = len(ev.curves)
        info = {"strands": n, "checked": 0}
        if n:
            pos = ev.attributes["position"].data
            offs = [c.first_point_index for c in ev.curves] + [len(pos)]
            lengths, gaps, backwards, checked, inside, deepest, off_cap = [], [], 0, 0, 0, 0.0, 0
            judged = unjudged = 0
            step = 1 if render_density else max(1, n // 4000)
            for c in range(0, n, step):
                a, b = offs[c], offs[c + 1]
                pts = [world @ Vector(pos[i].vector) for i in range(a, b)]
                lengths.append(sum((q - p).length for p, q in zip(pts, pts[1:])))
                checked += 1
                if bvh:
                    gaps.append(bvh.find_nearest(mi @ pts[0])[3])
                if solids:
                    deep = 0.0
                    for sb, smi, srim in solids:
                        local = [smi @ p for p in pts]
                        near = [sb.find_nearest(p) for p in local[1:]]
                        # (only a strand with a point behind its nearest face is looked at further: _strand_depth)
                        if any((p - at[0]).dot(at[1]) < -UNDER_SKIN for p, at in zip(local[1:], near)):
                            deep = max(deep, _strand_depth(sb, srim, local, near))
                    if deep:
                        inside += 1
                        deepest = max(deepest, deep)
                if cap_bvh is not None and cap_bvh.find_nearest(cap_mi @ pts[0])[3] > 0.001:
                    off_cap += 1
                if lock_paths is not None:
                    verdict = lock_paths.judge(pts)
                    if verdict is None:
                        unjudged += 1
                    else:
                        judged += 1
                        backwards += verdict
            if solids:
                info.update(inside=inside, inside_deepest_mm=round(deepest * 1000, 1))
            if cap_bvh is not None:
                info["off_cap"] = off_cap
            lengths.sort()
            info.update(length_min_m=round(lengths[0], 4), length_median_m=round(lengths[len(lengths) // 2], 4),
                        length_max_m=round(lengths[-1], 4), checked=checked)
            if gaps:
                gaps.sort()
                info.update(root_gap_median_m=round(gaps[len(gaps) // 2], 4), root_gap_p95_m=round(gaps[int(len(gaps) * 0.95)], 4))
            if lock_paths is not None and not judged:
                untested = (f"no lock of {section.name!r} lies along its strands (they lie across the locks, or away "
                            f"from them by more than {DIRECTION_REACH * 1000:.0f} mm past a lock's radius)")
            if untested:
                info.update(backwards=None, direction_checked=0, direction=f"untested: {untested}")
                print(f"REPORT {ob.name}: direction untested: {untested}")
            else:
                info.update(backwards=backwards, direction_checked=judged)
                if unjudged:
                    info["direction_unjudged"] = unjudged
        return info

    out = {}
    for ob in hair_objects:
        if render_density:
            with _at_render_density(ob) as full:
                out[ob.name] = inspect(ob, full)
        else:
            out[ob.name] = inspect(ob, dg)
    return out


# ---------------------------------------------------------------- bake, brush, follow, export

def _expand(items):
    """Objects from collections, their names, object names or objects (one or a list)."""
    out = []
    for it in (items if isinstance(items, (list, tuple, set)) else [items]):
        if isinstance(it, str):
            it = bpy.data.collections.get(it) or bpy.data.objects[it]
        out += list(it.all_objects) if isinstance(it, bpy.types.Collection) else [it]
    return out


def _where(p, lo, hi):
    """Where p is on the head, in words (the face looks down -Y, up is +Z, her left is +X)."""
    c, h = (lo + hi) / 2, (hi - lo) / 2
    d = [(p[i] - c[i]) / max(h[i], 1e-6) for i in range(3)]
    words = ["top" if d[2] > 0.35 else "low" if d[2] < -0.35 else "middle height"]
    words.append("front" if d[1] < -0.3 else "back" if d[1] > 0.3 else "over the ear line")
    words.append("her left" if d[0] > 0.25 else "her right" if d[0] < -0.25 else "centre")
    return ", ".join(words)


def coverage(cap, hair=SHAPES, reach=0.03, gap=0.0015, name="hs_bare"):
    """How much of the hair cap no hair covers, seen from outside: from each point of the cap a line
    runs out along the scalp's normal for `reach` m, and the point is covered when that line passes
    through hair: a lock's or a braid's tube (centre line and radius), a mesh strip, or strands within
    `gap` m. Use it on the blockout, and again on the strands (thin hair counts low there).
    hair: collections or their names, or objects (hair objects count their evaluated strands).
    Writes a colour attribute `name` on the cap (red: bare) and makes it the active one, so a
    Workbench render coloured by Attribute shows where. name=None checks without writing an attribute or
    changing the active colour. Prints each bare patch over 1 cm2 and where it
    is on the head. Returns {"bare": share of the cap's area, "patches": [(cm2, centre, where)]}.
    Inside the hairline no scalp may show: aim for no patches at all.
    The cap and the hair may be disabled in viewports or hidden with the eye (1.2.119): a cap, a hair object or
    a mesh that is disabled, or in a disabled collection, is enabled while it is read and put back as it was, also
    on an error. A hair object Blender still does not evaluate (in a collection excluded from the view layer)
    covers nothing here: the result then has "unread": [their names], and a line is printed. The scalp under it
    counts as bare."""
    cap = _ob(cap)
    found = [ob for ob in _expand(hair) if ob != cap]
    with _shown([cap] + [ob for ob in found if ob.type in ("CURVES", "MESH")]):
        return _coverage(cap, found, reach, gap, name)


def _coverage(cap, found, reach, gap, name):
    """coverage() on objects that are enabled in viewports"""
    from mathutils.kdtree import KDTree
    dg = bpy.context.evaluated_depsgraph_get()
    tubes, trad, strands, meshes, unread = [], [], [], [], []
    for ob in found:
        mw = _world(ob, dg)
        if ob.type == "CURVE":
            for sp in ob.data.splines:
                pts = ([(mw @ Vector(p.co[:3]), p.radius) for p in sp.points] if sp.type == "POLY" else
                       [(mw @ p.co, p.radius) for p in sp.bezier_points])
                for (a, ra), (b, rb) in zip(pts, pts[1:]):
                    n = max(1, int((b - a).length / 0.002))
                    for i in range(n):
                        t = i / n
                        tubes.append(a.lerp(b, t))
                        trad.append(ra + (rb - ra) * t)
                if pts:
                    tubes.append(pts[-1][0])
                    trad.append(pts[-1][1])
        elif ob.type == "CURVES":
            if not _evaluated(ob, dg):
                unread.append(ob.name)
                continue
            ev = ob.evaluated_get(dg).data
            pos = ev.attributes.get("position")
            if pos is None or not len(pos.data):
                continue
            a = np.empty(len(pos.data) * 3, np.float32)
            pos.data.foreach_get("vector", a)
            a = a.reshape(-1, 3) @ np.array(mw.to_3x3()).T + np.array(mw.translation)
            strands.append(a)
        elif ob.type == "MESH":
            bvh, _mesh, mw = _mesh_tree(ob, dg)
            meshes.append((bvh, mw, mw.inverted()))
    kt = None
    if tubes:
        kt = KDTree(len(tubes))
        for i, p in enumerate(tubes):
            kt.insert(p, i)
        kt.balance()
    ks = None
    if strands:
        allp = np.concatenate(strands)
        ks = KDTree(len(allp))
        for i, p in enumerate(allp):
            ks.insert(p, i)
        ks.balance()
    ce = cap.evaluated_get(dg)
    me = ce.to_mesh()
    try:
        mw = _world(cap, dg)
        nm = mw.inverted().transposed().to_3x3()
        vs = [mw @ v.co for v in me.vertices]
        ns = [(nm @ v.normal).normalized() for v in me.vertices]
        area = [0.0] * len(vs)
        for poly in me.polygons:
            ids = list(poly.vertices)
            ar = sum(((vs[ids[k]] - vs[ids[0]]).cross(vs[ids[k + 1]] - vs[ids[0]])).length / 2
                     for k in range(1, len(ids) - 1))
            for i in ids:
                area[i] += ar / len(ids)
        steps = [0.0005 + reach * k / 20 for k in range(21)]
        bare = []
        for p, n in zip(vs, ns):
            hit = False
            for s in steps:
                q = p + n * s
                if kt is not None and any(d <= trad[j] for _c, j, d in kt.find_n(q, 6)):
                    hit = True
                elif ks is not None and ks.find(q)[2] <= gap:
                    hit = True
                if hit:
                    break
            for bvh, bw, bi in meshes:
                if hit:
                    break
                o, e = bi @ (p + n * 0.0005), bi @ (p + n * reach)
                hit = bvh.ray_cast(o, (e - o).normalized(), (e - o).length)[0] is not None
            bare.append(not hit)
        # bare patches: bare points joined by edges
        parent = list(range(len(vs)))

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for e in me.edges:
            a, b = e.vertices
            if bare[a] and bare[b]:
                parent[root(a)] = root(b)
        groups = {}
        for i, b in enumerate(bare):
            if b:
                groups.setdefault(root(i), []).append(i)
        lo = Vector([min(v[k] for v in vs) for k in range(3)])
        hi = Vector([max(v[k] for v in vs) for k in range(3)])
        patches = []
        for ids in groups.values():
            ar = sum(area[i] for i in ids)
            if ar < 1e-4:
                continue
            c = sum((vs[i] * area[i] for i in ids), Vector()) / max(ar, 1e-12)
            patches.append((round(ar * 1e4, 1), tuple(round(x, 4) for x in c), _where(c, lo, hi)))
        patches.sort(key=lambda t: -t[0])
        total = sum(area) or 1.0
        share = sum(a for a, b in zip(area, bare) if b) / total
        if name is not None and len(cap.data.vertices) == len(vs):  # colour the cap: red where bare
            ca = cap.data.color_attributes.get(name) or cap.data.color_attributes.new(name, "FLOAT_COLOR", "POINT")
            cols = np.array([(0.9, 0.08, 0.04, 1.0) if b else (0.18, 0.18, 0.2, 1.0) for b in bare], np.float32)
            ca.data.foreach_set("color", cols.ravel())
            cap.data.color_attributes.active_color = ca
    finally:
        ce.to_mesh_clear()
    print(f"COVERAGE {cap.name}: {share:.1%} of the scalp is bare, {len(patches)} patch(es) over 1 cm2")
    for ar, c, w in patches[:12]:
        print(f"  {ar:6.1f} cm2 at {c}: {w}")
    out = {"bare": round(share, 4), "patches": patches}
    if unread:
        print(f"COVERAGE {cap.name}: NOT READ, Blender does not evaluate them in this view layer (in a collection "
              f"that is excluded from it, or in none of this scene): {', '.join(unread)}. "
              f"The scalp under them counts as bare")
        out["unread"] = unread
    return out


def look(cams, out, collection=SHAPES, hair_objects=None, cap=None, head=None, color=(0.16, 0.12, 0.1), **hair_args):
    """What the blockout will look like as hair, beside the references. Tubes don't show it: a groove
    between two tubes, a ring of scalp, a crown in two halves all look fine as tubes and only show once
    they're strands. So look at this after every change to the blockout, and judge it, not the tubes.
    - Converts `collection` to strands with hair() (pass its settings as keywords, e.g. children=30),
      or takes `hair_objects` you've already converted.
    - Renders them from each ref_camera() camera in `cams` beside its reference picture: writes
      out/look_<camera>.png (reference | hair).
    - Runs coverage() on `cap`, if given, and adds it to the result.
    The pictures are renders (Workbench), not viewport drawings: hair shows every child, whatever its
    viewport share, and so does all other hair that renders. It prints how many strands the pictured
    hair has (strand_counts()); on a small machine look at that number first, and hide from renders
    what the picture doesn't need.
    The temporary hair is removed again, and the tubes' preview is left as it was.
    Returns {"pictures": {camera: path}, "coverage": ..., "strands": the pictured hair's strands,
    None where they can't be counted without evaluating}."""
    os.makedirs(out, exist_ok=True)
    shown = _tubes_on(collection)
    tmp = None
    if hair_objects is None:
        if shown:
            preview(collection, on=False)
        hair_args.setdefault("viewport", 1.0)
        tmp = hair("_hs_look", collection, cap=cap, parent=head, **hair_args)
        objs = [tmp]
    else:
        objs = _expand(hair_objects)
    pics = {}
    try:
        count = strand_counts(objs, quiet=True)
        strands = None if count["uncounted"] else count["strands"]
        print("LOOK: renders, so every child shows whatever the viewport share: " +
              (f"{strands:,} strands" if strands is not None else
               f"strands not counted ({', '.join(count['uncounted'])}: strand_counts() says why)"))
        for cam in (cams if isinstance(cams, (list, tuple)) else [cams]):
            cam = _ob(cam)
            res = tuple(cam["hs_res"]) if "hs_res" in cam else (900, 900)
            shot = _flat(cam, {o.name: color for o in objs}, res, light="STUDIO", rest=(0.72, 0.7, 0.68))
            pic = shot[..., :3] * shot[..., 3:4] + (1.0 - shot[..., 3:4])
            panels = [pic]
            if "hs_ref" in cam and os.path.exists(cam["hs_ref"]):
                r = _load(cam["hs_ref"])[..., :3]
                if r.shape[:2] == pic.shape[:2]:
                    panels = [r, np.ones((pic.shape[0], 8, 3), np.float32), pic]
            s = max(1, math.ceil(pic.shape[0] / 900))
            path = os.path.join(out, f"look_{cam.name}.png")
            _save(np.concatenate([p[::s, ::s] for p in panels], 1), path)
            pics[cam.name] = path
        cov = coverage(cap, objs) if cap is not None else None
    finally:
        if tmp is not None:
            data = tmp.data
            bpy.data.objects.remove(tmp)
            bpy.data.hair_curves.remove(data)
        if shown:
            preview(collection, on=True)
    print("LOOK: " + ", ".join(pics.values()))
    return {"pictures": pics, "coverage": cov, "strands": strands}


def _ob(x):
    return bpy.data.objects[x] if isinstance(x, str) else x


def _copy(ob, name):
    c = ob.copy()
    c.data = ob.data.copy()
    c.name = c.data.name = name
    for col in ob.users_collection:
        col.objects.link(c)
    return c


def _apply(ob, names):
    for n in names:
        with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob], selected_editable_objects=[ob]):
            bpy.ops.object.modifier_apply(modifier=n)


def _hide(ob, hidden):
    ob.hide_viewport = ob.hide_render = hidden


def attach(curves, surface):
    """Ties hair curves to a surface for Blender's hair tools and for follow(): sets the surface and
    its UV map, and gives each curve its root's place on it (surface_uv_coordinate). The surface
    needs a UV map. bake() and bake_guides() call it when given a surface."""
    ob, surf = _ob(curves), _ob(surface)
    if not surf.data.uv_layers:
        raise ValueError(f"{surf.name} needs a UV map")
    cv = ob.data
    cv.surface = surf
    cv.surface_uv_map = surf.data.uv_layers.active.name
    n = len(cv.curves)
    offs = [0] * (n + 1)
    cv.curve_offset_data.foreach_get("value", offs)
    pos = [0.0] * (len(cv.points) * 3)
    cv.attributes["position"].data.foreach_get("vector", pos)
    m = ob.matrix_world
    out = _root_uvs([m @ Vector(pos[offs[c] * 3:offs[c] * 3 + 3]) for c in range(n)], surf)
    attr = cv.attributes.get("surface_uv_coordinate") or cv.attributes.new("surface_uv_coordinate", "FLOAT2", "CURVE")
    attr.data.foreach_set("vector", [x for u in out for x in u])
    return ob


def _root_uvs(roots, surface):
    """Each world-space root's UV on the surface, from the nearest point on it."""
    from mathutils.interpolate import poly_3d_calc
    me = surface.data
    me.calc_loop_triangles()
    uv = me.uv_layers.active.data
    sw = surface.matrix_world
    verts = [sw @ v.co for v in me.vertices]
    tris = list(me.loop_triangles)
    bvh = BVHTree.FromPolygons(verts, [t.vertices[:] for t in tris])
    out = []
    for p in roots:
        loc, _nor, t, _d = bvh.find_nearest(p)
        tri = tris[t]
        w = poly_3d_calc([verts[v] for v in tri.vertices], loc)
        u = sum((uv[l].uv * k for l, k in zip(tri.loops, w)), Vector((0, 0)))
        out.append((u.x, u.y))
    return out


def bake_guides(hair, surface=None):
    """The first step of baking, for brushing: a copy of the hair object whose guides (one per lock
    edge, ring and centre line) are real curves you can comb, grow and smooth with Blender's hair
    sculpt brushes, while the children, clumps, trim, frizz, noise and profile stay live modifiers on
    top of them. The live object is hidden, not removed: unbake() brings it back. Returns the copy."""
    src = _ob(hair)
    if not src.modifiers or src.modifiers[0].name != "Shapes to Hair":
        raise ValueError(f"{src.name} isn't a live hair() object")
    g = _copy(src, src.name + " (guides)")
    _apply(g, [g.modifiers[0].name])
    g["hs_source"], g["hs_stage"] = src.name, "guides"
    if surface is not None:
        attach(g, surface)
    _hide(src, True)
    return g


def bake(hair, surface=None):
    """Bakes hair to plain strands at render density: a copy with the render modifiers applied, to
    brush by hand, export or render without the shapes. Works on a live hair() object or on its
    bake_guides() copy (after brushing the guides). The source is hidden, not removed: unbake()
    brings it back, so you can change the shapes or the guides and bake again. Returns the copy."""
    src = _ob(hair)
    b = _copy(src, src.get("hs_source", src.name).replace(" (guides)", "") + " (baked)")
    # Applying a modifier uses its viewport branch. Only change the disposable copy.
    for md in list(b.modifiers):
        if md.show_render:
            md.show_viewport = True
        else:
            b.modifiers.remove(md)
    for _md, inputs in _children(b):
        inputs["viewport"].value = 1.0
    b.update_tag()
    _apply(b, [m.name for m in b.modifiers])
    b["hs_source"], b["hs_stage"] = src.name, "strands"
    if surface is not None:
        attach(b, surface)
    _hide(src, True)
    return b


def unbake(baked):
    """Removes a bake and shows what it was baked from again. Returns that object."""
    b = _ob(baked)
    src = bpy.data.objects.get(b.get("hs_source", ""))
    if src is None:
        raise ValueError(f"{b.name} wasn't made by bake() or bake_guides(), or its source is gone")
    data = b.data
    bpy.data.objects.remove(b)
    if data.users == 0:
        bpy.data.hair_curves.remove(data)
    _hide(src, False)
    return src


def follow(curves, surface=None):
    """Makes baked hair (or brushed guides) follow its surface as it deforms: an armature, shape keys
    or any modifier on the head, for cut-scenes rendered in Blender. Adds a Deform Curves on Surface
    modifier, last, and turns on the surface's rest position. The curves need attach() first."""
    ob = _ob(curves)
    surf = _ob(surface) if surface is not None else ob.data.surface
    if surf is None or "surface_uv_coordinate" not in ob.data.attributes:
        raise ValueError(f"attach({ob.name}, head) first")
    surf.add_rest_position_attribute = True
    ng = bpy.data.node_groups.get(FOLLOW)
    if ng is None:
        ng = bpy.data.node_groups.new(FOLLOW, "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        gi, go = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
        de = ng.nodes.new("GeometryNodeDeformCurvesOnSurface")
        ng.links.new(gi.outputs[0], de.inputs[0])
        ng.links.new(de.outputs[0], go.inputs[0])
        ng.is_modifier = True
    md = ob.modifiers.get("Follow Surface") or ob.modifiers.new("Follow Surface", "NODES")
    md.node_group = ng
    return md


GAME_STRANDS = 50000  # Epic's MetaHuman head hair at LOD0 (25,000 at LOD1); Unreal cuts curves past 255 points


def _children(ob):
    """Active child generators and their sockets. Switching to layers leaves a disabled Duplicate."""
    for md in ob.modifiers:
        if not md.show_render or md.type != "NODES" or not md.node_group:
            continue
        if md.node_group.name.startswith(LAYERS):
            wanted = {"Viewport": "viewport", "Layer 1": "first", "Layer 2": "second"}
            maybe = {LIGHT: "light"}                                # version 4 on (1.2.177)
        elif md.node_group.name.startswith("Duplicate Hair Curves"):
            wanted, maybe = {"Viewport Amount": "viewport", "Amount": "amount"}, {}
        else:
            continue
        sockets = {{**wanted, **maybe}[i.name]: getattr(md.properties.inputs, i.identifier)
                   for i in md.node_group.interface.items_tree
                   if getattr(i, "in_out", "") == "INPUT" and i.name in wanted.keys() | maybe.keys()}
        if all(v in sockets for v in wanted.values()):
            yield md, sockets


@contextmanager
def _at_render_density(ob, guides=False):
    """Evaluate one section at a time. Restore the preview even if reading the geometry fails."""
    visibility, shares = [], []
    try:
        for i, md in enumerate(ob.modifiers):
            show = md.show_render and (not guides or i == 0 or md.name == "Keep Out Of Head")
            if md.show_viewport != show:
                visibility.append((md, md.show_viewport))
                md.show_viewport = show
        if not guides:
            for _md, inputs in _children(ob):
                sock = inputs["viewport"]
                if sock.value != 1.0:
                    shares.append((sock, sock.value))
                    sock.value = 1.0
        if shares:
            ob.update_tag()
        yield bpy.context.evaluated_depsgraph_get()
    finally:
        for sock, share in shares:
            sock.value = share
        for md, show in visibility:
            md.show_viewport = show
        if shares:
            ob.update_tag()


def _render_strands(ob):
    """Count evaluated strands with all the children that reach the render."""
    with _at_render_density(ob) as dg:
        return len(ob.evaluated_get(dg).data.curves)


# render_density() shows no more strands at once than this unless told to. Seen on one head of hair (hair15, 63
# sections, about 1,000,000 strands) with a 4 GB graphics card and 16 GB of RAM: 64,000 to 77,000 strands at full
# density drew in about 20 s a view. About 400,000 at once took Blender to 8.4 GB and crashed the graphics driver.
# A background Cycles render of the whole head passed 6.3 GB while still evaluating and was stopped. Nothing between
# 77,000 and 400,000 was measured: 100,000 is a round number near the end that worked.
RENDER_DENSITY_STRANDS = 100000
# Modifiers that give back a strand for every strand they get, and those that only take strands away.
FOLLOW = "AO Follow Surface"
KEEPS_COUNT = (CLUMP_MAP, VOLUME, THIN, FADE, ROOT_TAPER, TIP_MAP, TIPS, KEEP_OUT, FOLLOW, "Clump Hair Curves",
               "Trim Hair Curves", "Frizz Hair Curves", "Hair Curves Noise", "Curl Hair Curves", "Set Hair Curve Profile")
REMOVES_STRANDS = (KEEP, CLEAR_OF)


def _shown_per_guide(inputs, share):
    """Strands per guide a child generator shows in the viewport at `share`, as its nodes round it (in single
    precision): Strand Layers shows every first-layer copy with round(Layer 2 x share) copies each, one at least,
    and Duplicate shows the guide with floor(Amount x share) children. With Light Preview on (1.2.177), where
    round(Layer 2 x share) is 0, Strand Layers shows round(Layer 1 x Layer 2 x share) first-layer copies, one at least
    and Layer 1 at most, with one copy each."""
    share = np.float32(share)
    if "amount" in inputs:
        return 1 + int(np.floor(np.float32(inputs["amount"].value) * share))
    first = inputs["first"].value
    second = int(np.floor(np.float32(inputs["second"].value) * share + np.float32(0.5)))
    if second < 1 and "light" in inputs and inputs["light"].value:
        few = int(np.floor(np.float32(first * inputs["second"].value) * share + np.float32(0.5)))
        return min(max(few, 1), first)
    return first * max(second, 1)


def _stand_in_counts(obs, guides=True):
    """The curves each object evaluates to, read off a stand-in: a copy that shares its data, linked to the scene
    for the count and removed again. With `guides`, only its first modifier that renders runs (Shapes to Hair: the
    guides); otherwise every modifier that renders, with all the children. The object itself is not touched, so
    it keeps every visibility flag and setting, and hair that is disabled in viewports, or in a collection left
    out of the view layer, is counted too (evaluated in place it has no strands)."""
    temps = {}
    try:
        for ob in obs:
            t = ob.copy()
            first = True
            for md in list(t.modifiers):
                if not md.show_render or (guides and not first):
                    t.modifiers.remove(md)
                    continue
                md.show_viewport, first = True, False
            if not guides:
                for _md, inputs in _children(t):
                    inputs["viewport"].value = 1.0
            if t.hide_viewport:                                     # (1.2.170: only when it is set, as any hide flag
                t.hide_viewport = False                             # set, even to its own value, re-evaluates all hair)
            bpy.context.scene.collection.objects.link(t)
            temps[ob] = t
        dg = bpy.context.evaluated_depsgraph_get()
        return {ob: len(t.evaluated_get(dg).data.curves) for ob, t in temps.items()}
    finally:
        for t in temps.values():
            bpy.data.objects.remove(t)


# Strand Layers versions whose viewport share _shown_per_guide() rounds as their nodes do (checked in tests/density.py
# and tests/grow_speed.py). A new version is read off a stand-in until it has been checked the same way.
SHOWN_LAYERS_VERSIONS = (3, 4)


def _in_place_ready(ob, plan):
    """Why the guides of `ob` can't be read off its own evaluated strands, '' when they can (1.2.173). They can when
    the viewport runs exactly the stack that renders, so the strands it evaluates are guides x _shown_per_guide(): Shapes
    to Hair first, at most one child generator of a known kind, and nothing else but modifiers that keep every strand;
    every modifier shown in viewports exactly when it renders; the object in Object Mode and not disabled in viewports."""
    if plan is None or not plan["core"]:
        return "its guides are its own curves"
    if plan["inputs"] is None or plan["why"]:
        return plan["why"] or "it has more than one child generator"
    if ob.mode != "OBJECT":
        return f"it is in {ob.mode} mode"
    if ob.hide_viewport:
        return "it is disabled in viewports"
    differ = [m.name for m in ob.modifiers if m.show_viewport != m.show_render]
    if differ:
        return f"{', '.join(differ)} shows in viewports and renders differently"
    for md, _inputs in _children(ob):
        ng = md.node_group
        if is_group(ng, LAYERS) and ng.get("hs_version", 1) not in SHOWN_LAYERS_VERSIONS:
            return f"its {ng.name} is version {ng.get('hs_version', 1)}"
    return ""


def _in_place_guides(obs, plans):
    """The guides of each object that _in_place_ready() passes, read off the object itself: the strands its viewport
    evaluates, divided by the strands each guide shows there (1.2.173). Each object is first tagged for update, so its
    strands are evaluated again from its settings and section as they are now, never left from an earlier evaluation;
    that evaluates the object itself once, and no other hair. An object that is not evaluated (in a collection that is
    disabled or left out of the view layer), whose depsgraph is not the viewport's, or whose strands don't divide
    evenly, is left out: strand_counts() counts it on a stand-in. Returns {object: guides}."""
    ready = [ob for ob in obs if not _in_place_ready(ob, plans[ob])]
    if not ready:
        return {}
    for ob in ready:
        ob.update_tag()
    dg = bpy.context.evaluated_depsgraph_get()
    if dg.mode != "VIEWPORT":
        return {}
    out = {}
    for ob in ready:
        ev = ob.evaluated_get(dg)
        if not ev.is_evaluated:
            continue
        inputs = plans[ob]["inputs"]
        per = _shown_per_guide(inputs, inputs["viewport"].value) if inputs else 1
        n = len(ev.data.curves)
        if per > 0 and n % per == 0:
            out[ob] = n // per
    return out


def _count_plan(ob):
    """How an object's strands can be counted, from its modifiers that render. None: plain curves with no modifier
    (a bake). Else a dict: core (Shapes to Hair comes first and makes the guides, so they are counted on a stand-in;
    without it the guides are the object's own curves: bake_guides(), flyaways, imported curves), inputs (its child
    generator's sockets, {} without one, None with more than one), why ('' when the count is guides x children,
    else what stands in the way) and bound (guides x children is still the most it can be)."""
    stack = [m for m in ob.modifiers if m.show_render]
    if not stack:
        return None
    group = lambda m: m.node_group.name if m.type == "NODES" and m.node_group else ""
    among = lambda m, names: bool(group(m)) and any(group(m).startswith(n) for n in names)
    core = group(stack[0]).startswith(CORE)
    makers = list(_children(ob))
    if len(makers) > 1:
        return dict(core=core, inputs=None, why="it has more than one child generator", bound=False)
    rest = [m for m in (stack[1:] if core else stack) if not makers or m != makers[0][0]]
    plan = dict(core=core, inputs=makers[0][1] if makers else {}, why="", bound=True)
    other = [m.name for m in rest if not among(m, KEEPS_COUNT + REMOVES_STRANDS)]
    removes = [m.name for m in rest if among(m, REMOVES_STRANDS)]
    if other:
        plan.update(why=f"{', '.join(other)} can change the strand count", bound=False)
    elif removes:
        plan["why"] = f"{', '.join(removes)} removes strands"
    return plan


def strand_counts(objects, evaluate=False, quiet=False, in_place=True):
    """How many strands hair renders, without evaluating its children at render density: each object's guides (its
    Shapes to Hair alone, read off a stand-in copy) times the children per guide its Strand Layers (Layer 1 x Layer 2) or
    Duplicate (1 + Amount) makes. Viewport pictures show only the viewport share of the children, so count here
    before judging how thick hair is, and before showing or rendering it at full density.
    in_place (1.2.173): hair shown in viewports whose viewport runs the very stack that renders (Shapes to Hair, one
    Strand Layers or Duplicate, modifiers that keep every strand, each shown in viewports exactly when it renders,
    the object in Object Mode) has its guides read off its own strands instead: the strands its viewport evaluates,
    divided by what each guide shows at its share. The object is evaluated again first, so nothing is read from an
    earlier evaluation. The numbers are the stand-in's. Removing a stand-in makes Blender evaluate all the hair of the
    file again, so this is what keeps counting each new section of a large groom fast. Any other object, or all with
    in_place=False, is counted on a stand-in as before.
    objects: hair objects, their names, or collections of them (objects that are not curves are skipped). Hair
    that is disabled in viewports or hidden is counted too, and every visibility flag and setting stays as it is.
    An object that is disabled in renders is counted like any other: leave it out if it won't render.
    Hair without Shapes to Hair first (a bake_guides() copy, flyaways, a bake that follows its surface) has its own
    curves as guides, with the children per guide on top; plain curves count their curves.
    A stack that can change the count can't be counted this way: Keep Share and Clear Of remove strands (then
    `at_most` is guides x children), and a modifier this add-on doesn't know may do anything. Such an object gets
    strands None and `why`, and is left out of the total. evaluate=True counts those the slow way: all their
    children at render density, one object at a time (as report(render_density=True) evaluates them), again on a
    stand-in.
    Prints a table, biggest first, unless quiet. Returns {"strands": the total, "shown": what viewports show of
    it at the shares set now, "objects": {name: {"guides", "per_guide", "strands", "share" (the viewport share
    now, None without children), "shown" (the strands a viewport shows at that share where the object is
    visible; None where the strands were not counted from guides), "light" (True where Strand Layers' Light Preview
    is on, 1.2.177; left out otherwise), and "why" and "at_most" where it could not be counted from guides}},
    "uncounted": [names]}."""
    obs = [ob for ob in dict.fromkeys(_expand(objects)) if ob.type == "CURVES"]
    plans = {ob: _count_plan(ob) for ob in obs}
    core = [ob for ob in obs if plans[ob] is not None and plans[ob]["core"]]
    guides = _in_place_guides(core, plans) if in_place else {}
    guides.update(_stand_in_counts([ob for ob in core if ob not in guides]))
    guides.update({ob: len(ob.data.curves) for ob in obs if plans[ob] is not None and not plans[ob]["core"]})
    out = {}
    for ob in obs:
        plan = plans[ob]
        if plan is None:                                            # plain curves
            n = len(ob.data.curves)
            out[ob.name] = {"guides": None, "per_guide": None, "strands": n, "share": None, "shown": n}
            continue
        info = {"guides": guides.get(ob), "per_guide": None, "strands": None, "share": None, "shown": None}
        inputs = plan["inputs"]
        if ob in guides and inputs is not None:
            maker = next((md for md, _i in _children(ob)), None)
            per = (inputs["first"].value * inputs["second"].value if "second" in inputs
                   else 1 + inputs["amount"].value if inputs else 1)
            info["per_guide"] = per
            if inputs:
                info["share"] = round(inputs["viewport"].value, 4)
                if "light" in inputs and inputs["light"].value:
                    info["light"] = True                            # (1.2.177) Light Preview on
            if not plan["why"]:
                now = _shown_per_guide(inputs, inputs["viewport"].value) if maker and maker.show_viewport else 1
                info.update(strands=guides[ob] * per, shown=guides[ob] * now)
            elif plan["bound"]:
                info["at_most"] = guides[ob] * per
        if plan["why"]:
            info["why"] = plan["why"]
            if evaluate:
                info["strands"] = _stand_in_counts([ob], guides=False)[ob]
        out[ob.name] = info
    uncounted = [name for name, info in out.items() if info["strands"] is None]
    total = sum(info["strands"] or 0 for info in out.values())
    shown = sum(info["shown"] or 0 for info in out.values())
    if not quiet:
        print("STRAND COUNTS at render density (shown: what a viewport shows of them at the share set now)")
        print(f"  {'strands':>10} {'guides':>7} {'x':>5} {'shown':>9} {'share':>6}  object")
        cell = lambda v, spec: format(v, spec) if v is not None else "-"
        for name, info in sorted(out.items(), key=lambda kv: -(kv[1]["strands"] or kv[1].get("at_most") or 0)):
            note = ""
            if "why" in info:
                most = f", at most {info['at_most']:,}" if "at_most" in info else ""
                note = (f"  (evaluated: {info['why']})" if info["strands"] is not None
                        else f"  (not counted: {info['why']}{most}; evaluate=True counts it)")
            if info.get("light"):
                note = "  (Light Preview)" + note
            print(f"  {cell(info['strands'], ','):>10} {cell(info['guides'], ','):>7} {cell(info['per_guide'], ','):>5} "
                  f"{cell(info['shown'], ','):>9} {cell(info['share'], '.3f'):>6}  {name}{note}")
        print(f"  {total:,} strands in {len(out) - len(uncounted)} object(s)" +
              (f", {len(uncounted)} not counted" if uncounted else "") +
              f"; viewports show {shown:,} of them where the hair is visible")
    return {"strands": total, "shown": shown, "objects": out, "uncounted": uncounted}


@contextmanager
def render_density(objects, max_strands=RENDER_DENSITY_STRANDS):
    """For a viewport picture at render density: within the block the given hair shows the modifiers that render,
    and its children at viewport share 1, not the working share (0.1 by default). Afterwards every share and
    modifier is as it was, also when the block fails.
        with hs.render_density(section_objects) as shown:
            ...take the picture; shown["share"] is the share it shows...
    max_strands guards the machine: when the hair would show more strands than that, the share is lowered for the
    block to the highest one that fits (one share for all the objects), so the picture is NOT full density then.
    The share used is printed and returned: {"share", "strands" (shown in the block), "render_strands" (at share
    1), "full" (True when the share is 1)}. Raise max_strands, or pass fewer objects, for full density; None is no
    guard (the two counts are then None where an object can't be counted). The default is RENDER_DENSITY_STRANDS:
    on a 4 GB card about 400,000 strands at once crashed Blender.
    A share cannot go under one strand per guide (per first-layer copy with Strand Layers, unless its Light Preview is
    on: see light_preview()): if even that is over max_strands, or an object's strands can't be counted (strand_counts() says why), it raises ValueError and
    changes nothing. Hair with Keep Share or Clear Of is counted as if they removed nothing.
    Strands are counted with strand_counts(), not evaluated, and only those of the objects given, hidden or not:
    other hair in view keeps its own share. Objects stay hidden or shown as they are: show the ones you want in
    the picture, and only those. Renders (F12, compare(), look(), sections()) show every child whatever the
    share, so this is for viewport pictures only."""
    obs = [ob for ob in dict.fromkeys(_expand(objects)) if ob.type == "CURVES"]
    counts = strand_counts(obs, quiet=True)["objects"]
    live = {ob: next(_children(ob))[1] for ob in obs if counts[ob.name]["share"] is not None}
    unknown = [ob.name for ob in obs if counts[ob.name]["strands"] is None and "at_most" not in counts[ob.name]]

    def shown(share):
        if unknown:
            return None
        fixed = lambda info: info["strands"] if info["strands"] is not None else info["at_most"]
        return sum(counts[ob.name]["guides"] * _shown_per_guide(live[ob], share) if ob in live
                   else fixed(counts[ob.name]) for ob in obs)

    share = np.float32(1.0)
    if max_strands is not None:
        if unknown:
            raise ValueError(f"Can't tell how many strands {', '.join(unknown)} would show (strand_counts() says why): "
                             "leave them out, or pass max_strands=None")
        if shown(0.0) > max_strands:
            raise ValueError(f"Even at the lowest share {shown(0.0):,} strands show, over max_strands={max_strands:,}: "
                             "pass fewer objects, or a higher max_strands")
        if shown(share) > max_strands:                              # the highest share that fits, in single precision
            low = np.float32(0.0)
            while True:
                mid = np.float32((low + share) / 2)
                if mid == low or mid == share:
                    break
                if shown(mid) > max_strands:
                    share = mid
                else:
                    low = mid
            share = low
    info = {"share": float(share), "strands": shown(share), "render_strands": shown(1.0), "full": bool(share == 1.0)}
    visibility, shares = [], []
    try:
        for ob in obs:
            for md in ob.modifiers:
                if md.show_viewport != md.show_render:
                    visibility.append((md, md.show_viewport))
                    md.show_viewport = md.show_render
            for _md, inputs in _children(ob):
                sock = inputs["viewport"]
                shares.append((sock, sock.value))
                sock.value = info["share"]
            ob.update_tag()
        if unknown:
            print(f"RENDER DENSITY: share 1, strands not counted ({', '.join(unknown)}: strand_counts() says why)")
        elif info["full"]:
            print(f"RENDER DENSITY: share 1, all {info['strands']:,} strands of {len(obs)} object(s)")
        else:
            print(f"RENDER DENSITY: share {info['share']:.3f}, NOT full density: {info['strands']:,} of "
                  f"{info['render_strands']:,} strands of {len(obs)} object(s) (max_strands {max_strands:,})")
        yield info
    finally:
        for sock, value in shares:
            sock.value = value
        for md, show in visibility:
            md.show_viewport = show
        for ob in obs:
            ob.update_tag()


def _reduce_children(inputs, ratio):
    """Keep first-layer streaks while there is room. Return the actual fraction after rounding."""
    if "amount" in inputs:
        amount = inputs["amount"]
        before = 1 + amount.value
        amount.value = max(0, round(before * ratio) - 1)
        return (1 + amount.value) / before
    first, second = inputs["first"], inputs["second"]
    before = first.value * second.value
    second.value = max(1, round(second.value * ratio))
    first.value = min(first.value, max(1, round(before * ratio)))
    return first.value * second.value / before


def game_budget(objects, strands=GAME_STRANDS, widen=True):
    """Fits live hair to a game's strand budget, non-destructively: each object's children (Duplicate
    or Strand Layers) are scaled down together so all of them render about `strands`
    strands, keeping their proportions. With `widen`, each strand gets wider by the square root of
    the cut (at most 2x) so the hair keeps its cover. Edit, bake and export as before. Measure the
    result with compare() (solid and detail) against the full hair: fewer strands, if too few, read
    as see-through or stringy. Returns (strands before, after).
    The strands are counted with strand_counts(): from the guides and the children per guide, also for hair that
    is disabled in viewports (1.2.110; before, that counted as nothing), and at render density on a stand-in copy
    where Keep Share, Clear Of or a custom modifier can change the count.
    The cut is proportional: a section with ten times the strands of another still has ten times as many
    afterwards. Look at strand_counts() first and balance the sections, by their guides or their Layer counts."""
    obs = [_ob(o) for o in (objects if isinstance(objects, (list, tuple)) else [objects])]
    live = {ob: inputs for ob in obs for _md, inputs in _children(ob)}

    def count(some):
        got = strand_counts(some, evaluate=True, quiet=True)["objects"]
        return {ob: got[ob.name]["strands"] if ob.name in got else 0 for ob in some}

    counts = count(obs)
    before = sum(counts.values())
    fixed = sum(n for ob, n in counts.items() if ob not in live)
    ratio = min(1.0, max(0, strands - fixed) / max(1, before - fixed))
    for ob, inputs in live.items():
        if ratio == 1 or not counts[ob]:
            continue
        kept = _reduce_children(inputs, ratio)
        if widen and kept < 1:
            for m in ob.modifiers:
                if m.type == "NODES" and m.node_group and m.node_group.name.startswith("Set Hair Curve Profile"):
                    pid = {i.name: i.identifier for i in m.node_group.interface.items_tree if getattr(i, "in_out", "") == "INPUT"}
                    sock = getattr(m.properties.inputs, pid["Radius"])
                    base = ob.get("hs_radius", sock.value)
                    ob["hs_radius"] = base
                    sock.value = min(base * 2, sock.value / kept ** 0.5)
        ob.update_tag()
    bpy.context.view_layer.update()
    after = before if ratio == 1 else fixed + sum(count(list(live)).values())
    print(f"GAME BUDGET {before} -> {after} strands (target {strands})")
    return before, after


def _simplify(p, tol):
    """Indices of the points to keep on one polyline (n x 3 array) so it stays within tol of itself."""
    n = len(p)
    if n <= 2:
        return list(range(n))
    keep = np.zeros(n, bool)
    keep[0] = keep[-1] = True
    todo = [(0, n - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        seg = p[b] - p[a]
        ln = np.linalg.norm(seg)
        mid = p[a + 1:b] - p[a]
        if ln < 1e-12:
            d = np.linalg.norm(mid, axis=1)
        else:
            d = np.linalg.norm(np.cross(mid, seg / ln), axis=1)
        i = int(np.argmax(d))
        if d[i] > tol:
            k = a + 1 + i
            keep[k] = True
            todo += [(a, k), (k, b)]
    return np.nonzero(keep)[0]


def _curves_of(ob, dg, scale, tolerance, max_points, surface):
    """One object's evaluated curves for export: world positions x scale, thinned points, radii x
    scale, and each curve's root UV on `surface` (or from its own surface_uv_coordinate)."""
    cv = ob.evaluated_get(dg).data
    n, npts = len(cv.curves), len(cv.points)
    if not n:
        return [], [], [], []
    offs = np.zeros(n + 1, np.int32)
    cv.curve_offset_data.foreach_get("value", offs)
    pos = np.zeros(npts * 3, np.float32)
    cv.attributes["position"].data.foreach_get("vector", pos)
    pos = pos.reshape(-1, 3).astype(np.float64)
    m = np.array(ob.matrix_world, np.float64)
    world = pos @ m[:3, :3].T + m[:3, 3]
    pos = world * scale
    rad = np.zeros(npts, np.float32)
    if "radius" in cv.attributes:
        cv.attributes["radius"].data.foreach_get("value", rad)
    if "surface_uv_coordinate" in cv.attributes:
        uv = np.zeros(n * 2, np.float32)
        cv.attributes["surface_uv_coordinate"].data.foreach_get("vector", uv)
        uvs = uv.reshape(-1, 2).tolist()
    elif surface is not None and surface.data.uv_layers:
        uvs = _root_uvs([Vector(world[offs[c]]) for c in range(n)], surface)
    else:
        uvs = [(0.0, 0.0)] * n
    sizes, flat, rads = [], [], []
    for c in range(n):
        a, b = offs[c], offs[c + 1]
        k = _simplify(pos[a:b], tolerance * scale)
        if len(k) > max_points:  # evenly along it, ends kept
            k = np.asarray(k)[np.round(np.linspace(0, len(k) - 1, max_points)).astype(int)]
        sizes.append(len(k))
        flat.append(pos[a:b][k])
        rads.append(rad[a:b][k] * scale)
    return sizes, flat, rads, uvs


def export_groom(objects, path, scale=100.0, frame=None, tolerance=0.0002, max_points=64, merge=True, guides=True,
                 surface=None, max_guides=2000):
    """Exports hair as an Alembic groom for Unreal, to Epic's "Alembic for Grooms" schema:
      - one curves object, every strand tagged with `groom_group_id` (int, per curve): a group per
        material with `merge` (Unreal gives each group its own material slot, at most 15, and every
        group costs its own passes), else per object;
      - `groom_root_uv` (float2, per curve): each root's UV on the head, from the hair's
        surface_uv_coordinate (after attach or bake) or else from `surface`, its parent head or its
        own surface. Without it Unreal invents a spherical projection, and materials that fade root to
        tip or vary across the scalp come out wrong;
      - `groom_width` (per point, the diameter) besides the native widths, and `groom_version_major`/
        `groom_version_minor` 1/5 and `groom_tool` on the object;
      - with `guides`, the live objects' guides (one per lock edge, ring and centre line) go in too,
        thinned evenly to `max_guides` in all, tagged `groom_guide` = 1, for Unreal's hair simulation;
        without them it picks some itself;
      - each strand keeps only the points it needs to stay within `tolerance` m of its shape (0.2 mm: a
        straight strand drops to a few points, a braid keeps its weave), at most `max_points` (Unreal cuts
        curves past 255). Roots first, all in centimetres (`scale` 100 from metres), transforms baked in,
        so the character needn't be at the origin.
    Takes baked objects or live ones (their evaluated hair, at render density; nothing unapplied reaches
    the file). Only curves are exported: the hair cap stays in Blender. Unreal: import the .abc as a
    Groom with its default conversion settings, then bind it to the head's skeletal mesh and set up
    LODs and physics there. Prints what it wrote, per group, against Epic's MetaHuman budget."""
    obs = [_ob(o) for o in (objects if isinstance(objects, (list, tuple)) else [objects])]
    clean = [ob.name.replace(" (baked)", "").replace(" (guides)", "") for ob in obs]
    groups = {}
    for ob, name in zip(obs, clean):
        key = (ob.data.materials[0].name if ob.data.materials and ob.data.materials[0] else name) if merge else name
        groups.setdefault(key, []).append((ob, name))
    if len(groups) > 15:
        print(f"GROOM: {len(groups)} groups; Unreal takes at most 15 per groom. Merge sections that share a look.")
    vl = bpy.context.view_layer
    vl.update()  # an earlier export's removed temp object can linger as None until the view layer updates
    picked, active = [o for o in vl.objects if o is not None and o.select_get()], vl.objects.active
    stats, temp = [], None

    def surf_of(ob):
        s = surface or getattr(ob.data, "surface", None) or (ob.parent if ob.parent and ob.parent.type == "MESH" else None)
        return _ob(s) if s is not None else None

    try:
        sizes, flat, rads, uvs, gid, guide, mats, guide_parts = [], [], [], [], [], [], [], []
        for g, (key, members) in enumerate(groups.items()):
            n0, p0 = len(sizes), sum(sizes)
            for ob, _name in members:
                with _at_render_density(ob) as dg:
                    s, f, r, u = _curves_of(ob, dg, scale, tolerance, max_points, surf_of(ob))
                sizes += s
                flat += f
                rads += r
                uvs += u
                gid += [g] * len(s)
                guide += [0] * len(s)
                if guides and ob.modifiers and ob.modifiers[0].name == "Shapes to Hair" and any(_children(ob)):
                    with _at_render_density(ob, guides=True) as dg:
                        s, f, _r, u = _curves_of(ob, dg, scale, tolerance, max_points, surf_of(ob))
                    guide_parts.append((g, s, f, u))
                for mat in ob.data.materials:
                    if mat and mat not in mats:
                        mats.append(mat)
            stats.append([g, key, len(sizes) - n0, 0, sum(sizes) - p0, max(sizes[n0:]) if len(sizes) > n0 else 0,
                          [o.name for o, _n in members]])
        # the guides, thinned evenly to at most max_guides in all: they only drive the simulation
        total = sum(len(s) for _g, s, _f, _u in guide_parts)
        step = max(1, -(-total // max_guides))
        for g, s, f, u in guide_parts:
            keep = range(0, len(s), step)
            sizes += [s[i] for i in keep]
            flat += [f[i] for i in keep]
            rads += [np.full(len(f[i]), 0.00006 * scale, np.float32) for i in keep]
            uvs += [u[i] for i in keep]
            gid += [g] * len(keep)
            guide += [1] * len(keep)
            stats[g][3] += len(keep)
        data = bpy.data.hair_curves.new("Groom")
        data.add_curves(sizes)
        # poly: Blender writes Catmull-Rom curves with a basis and knots that Unreal's importer miscounts
        # ("Computed number of knots would exceed the number available"); Unreal draws straight segments anyway
        data.set_types(type="POLY", indices=range(len(sizes)))  # not a raw curve_type attribute: that crashed the export
        # Blender (x, y, z) written as (x, -z, -y): measured with Unreal 5.9's default groom conversion, plain
        # Blender points arrive as (x, z, -y), lying down and mirrored; these arrive as (x, -y, z), as FBX does
        pts = np.concatenate(flat).astype(np.float32).reshape(-1, 3)
        data.attributes["position"].data.foreach_set("vector", np.stack([pts[:, 0], -pts[:, 2], -pts[:, 1]], 1).ravel())
        radius = np.concatenate(rads).astype(np.float32)
        (data.attributes.get("radius") or data.attributes.new("radius", "FLOAT", "POINT")).data.foreach_set("value", radius)
        data.attributes.new("groom_width", "FLOAT", "POINT").data.foreach_set("value", radius * 2)
        data.attributes.new("groom_group_id", "INT", "CURVE").data.foreach_set("value", gid)
        data.attributes.new("groom_guide", "INT", "CURVE").data.foreach_set("value", guide)
        data.attributes.new("groom_root_uv", "FLOAT2", "CURVE").data.foreach_set("vector", [x for u in uvs for x in u])
        for mat in mats:
            data.materials.append(mat)
        temp = bpy.data.objects.new("Groom", data)
        temp["groom_version_major"], temp["groom_version_minor"] = 1, 5
        temp["groom_tool"] = "Agent Orange hair_shapes"
        bpy.context.scene.collection.objects.link(temp)
        vl.update()  # a just-linked object isn't in vl.objects until this: unselected, the export came out empty
        for o in vl.objects:
            if o is not None:
                o.select_set(o == temp)
        temp.select_set(True)
        vl.objects.active = temp
        f = bpy.context.scene.frame_current if frame is None else frame
        bpy.ops.wm.alembic_export(filepath=os.path.abspath(path), selected=True, global_scale=1.0, start=f, end=f,
                                  uvs=False, normals=False, export_hair=False, export_particles=False,
                                  export_custom_properties=True)
    finally:
        if temp is not None:
            data = temp.data
            bpy.data.objects.remove(temp)
            bpy.data.hair_curves.remove(data)
        for o in picked:
            o.select_set(True)
        vl.objects.active = active
    strands = sum(s[2] for s in stats)
    points = sum(s[4] for s in stats)
    print(f"GROOM {path}: {len(stats)} groups, {strands} strands (+{sum(s[3] for s in stats)} guides), "
          f"{points} points ({points / max(1, strands):.1f} a strand)")
    for g, key, n, ng, p, most, members in stats:
        print(f"  group {g} ({key}): {n} strands, {ng} guides, {p} points, at most {most} on one; {', '.join(members)}")
    if strands > GAME_STRANDS * 1.2:
        print(f"  Over a game budget: Epic's MetaHuman head hair is {GAME_STRANDS} strands at LOD0. game_budget() cuts it.")
    return {"path": path, "groups": len(stats), "strands": strands, "guides": sum(s[3] for s in stats), "points": points,
            "group_names": {g: key for g, key, *_r in stats}}


# ---------------------------------------------------------------- self test

def _selftest(out_dir):
    """A sphere head with bangs, side locks, a pigtail into a braid with a tail and a tie, and a
    creased mesh strip; converts it, reports, and renders the blockout and the hair."""
    os.makedirs(out_dir, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.1, segments=64, ring_count=32, location=(0, 0, 0))
    head = bpy.context.active_object
    head.name = "Head"
    bpy.ops.object.shade_smooth()
    R = 0.1
    sph = lambda th, ph, r=R: Vector((r * math.sin(th) * math.cos(ph), r * math.sin(th) * math.sin(ph), r * math.cos(th)))
    # the hair cap first: a hairline all round, high over the face (-Y), low at the back (+Y)
    ring = [sph(0.45 + 1.45 * (0.5 + 0.5 * math.sin(a)), a, R) for a in [k * 2 * math.pi / 48 for k in range(48)]]
    cap = hair_cap(head, ring)
    # bangs: roots on the front of the crown, falling over the forehead (face looks down -Y)
    for i in range(7):
        ph = -math.pi / 2 + (i - 3) * 0.16
        root = sph(0.25, ph, R * 0.985)
        top = sph(0.55, ph, R * 1.03)
        mid = sph(0.95, ph, R * 1.06)
        tip = sph(1.25, ph, R * 1.07)
        lock(f"Bang{i}", [root, top, mid, tip], (0.006, 0.008, 0.002))
    # side locks
    for s in (-1, 1):
        ph = -math.pi / 2 + s * 0.75
        lock(f"Side{s}", [sph(0.3, ph, R * 0.985), sph(0.8, ph, R * 1.04), sph(1.4, ph, R * 1.05), sph(1.9, ph, R * 1.02)],
             (0.006, 0.007, 0.0015))
    # one pigtail: locks from the crown down the back to a tie, then a braid and its tail
    tie_pt = sph(2.0, math.pi / 2 + 0.6, R * 1.05)
    for i in range(6):
        ph = math.pi / 2 + 0.05 + i * 0.12
        root = sph(0.2, ph, R * 0.985)
        lock(f"Pig{i}", [root] + on_surface([sph(0.9, ph), sph(1.5, ph * 0.9 + 0.06)], head, 0.0075) + [tie_pt],
             (0.006, 0.007, 0.006))
    down = tie_pt + Vector((0.0, -0.01, -0.05))  # down past the head, not into it
    end = tie_pt + Vector((0.0, -0.06, -0.15))
    braid("Braid", [tie_pt, down, end], width=(0.022, 0.013), turns=4, tail_locks=6,
          tail=[end, end + Vector((0, -0.005, -0.03)), end + Vector((0, -0.006, -0.06))], root=cap)
    tie("Tie2", end, (0, -0.15, -1), radius=0.006)
    tie("Tie", tie_pt, (0, -0.4, -1), radius=0.008)
    # a mesh strip with its root creased, behind the other ear
    strip("Strip", [sph(0.5, -0.4 + k * 0.08, R * 0.985) for k in range(5)],
          [sph(1.5, -0.4 + k * 0.08, R * 1.05) + Vector((0, 0, -0.03)) for k in range(5)], rows=20)

    print("TO CAP", to_cap(cap, SHAPES))
    preview(on=True, material=hair_material("M_Blockout", ((0.0, (0.2, 0.2, 0.25)),)))
    _render(out_dir, "blockout")
    preview(on=False)
    bpy.data.collections[SHAPES].hide_render = True

    mat = hair_material("M_Hair", ((0.0, (0.01, 0.008, 0.008)), (0.55, (0.012, 0.009, 0.010)), (1.0, (0.18, 0.03, 0.30))))
    main = hair("Hair", material=mat, parent=head, cap=cap)
    loose = strays("Strays", material=mat, parent=head, cap=cap)
    baby = baby_hair("BabyHair", head, ring[:25], material=mat, cap=cap)
    rep = report([main, loose, baby], head, cap=cap)
    for k, v in rep.items():
        print("REPORT", k, v)
    _render(out_dir, "hair")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, "selftest.blend"))
    return rep


def gpu(scene=None):
    """Cycles on the GPU with one backend only: OptiX, else CUDA, else HIP or Metal; CPU if none.
    Saved preferences often tick several backends and the CPU at once, and with hundreds of
    thousands of strands a 6 GB card then runs out of memory. Returns the device used."""
    sc = scene or bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                prefs.compute_device_type = kind
            except TypeError:
                continue
            prefs.get_devices()
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == kind
                sc.cycles.device = "GPU"
                return kind
    except Exception as e:
        print("GPU setup failed, rendering on the CPU:", e)
    return "CPU"


def _render(out_dir, tag):
    sc = bpy.context.scene
    gpu(sc)
    sc.cycles.samples = 64
    sc.render.resolution_x, sc.render.resolution_y = 900, 900
    if not sc.world:
        sc.world = bpy.data.worlds.new("W")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.8, 0.8, 0.8, 1)
    if "Key" not in bpy.data.objects:
        lt = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "AREA"))
        lt.data.energy, lt.data.size = 60, 0.4
        lt.location = (0.3, -0.4, 0.4)
        lt.rotation_euler = (math.radians(50), 0, math.radians(35))
        sc.collection.objects.link(lt)
    cam = bpy.data.objects.get("Cam") or bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    if cam.name not in sc.collection.objects:
        sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.lens = 60
    for view, d in (("front", Vector((0, -1, 0.1))), ("side", Vector((1, 0, 0.05))), ("back", Vector((-0.3, 1, 0.1)))):
        cam.location = d.normalized() * 0.75 + Vector((0, 0, -0.04))
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(out_dir, f"{tag}_{view}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if argv[:1] == ["--selftest"]:
        _selftest(argv[1] if len(argv) > 1 else os.path.join(os.getcwd(), "hair_shapes_selftest"))
