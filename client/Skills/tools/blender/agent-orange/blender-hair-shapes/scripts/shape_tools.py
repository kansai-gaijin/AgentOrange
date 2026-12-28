# SPDX-License-Identifier: GPL-3.0-or-later
"""Hair Shapes from code: the shape tools inside Hair from Shapes (the hairmesh package: HairMesh by Riel, a port of
Stylized HairMesh Creator by catarackta, GPL-3.0-or-later) driven by an agent, the same project a person draws in
with the Hair Shapes tool. Curves run over the head from root to tip, walls stretch between neighbouring curves (a
row of walls is a lock), Convert turns the locks into quad meshes, and strands() grows hair from them.

  project(head, name)                 a Hair Shapes project in the scene, `head` the surface the hair is drawn on
  projects() / use(name)              the projects in the scene / work on this one (a scene with several needs it)
  fit_reference(mesh, source, target) a linked copy aligned by pairs of world-space landmarks, for Project On Reference
  reference_path(mesh, rays, ...)     Project On Reference, with one point per ray and the viewport's depth and rise
  flow_lines(mesh, faces=None, ...)   lines along a reference mesh's hair (painted streaks, sculpted grooves): (lines, report)
  flow_field(mesh, faces=None, ...)   read a reference once and reuse it in flow_lines or flow_group
  place_flow(line, rise=..., ...)     Freehand's Root Rise, Depth and Deeper at Tip on an entire traced line
                                      (lead_in=r on these three: a root under the first point, bent up into the trace)
  flow_group(mesh, name, faces, ...)  one call from a region of a reference to a group: flow lines, roots, order, walls
  spread_roots(lines, gap, closed)    root-first lines in order across, roots that coincide spread along the root row
  spread_placed(lines, gap, cap)      the same after place_flow(): roots it brought together, apart again on the cap
  tie_lines(lines, tie)               lines of hair hanging from a tie, the end at the tie first; one passing it is cut
  through_tie(lines, tie, cap)        root them on the scalp under the tie and take them through its opening
  rest(groups, body=None, ...)        Rest On Body: curves that run into a shoulder pushed out of it or laid on it
  through_head(groups=None, ...)      Check Through Head: the curves and walls that run through the head, per group
  collision_proxy(head=None, ...)     Make Collision Proxy: a cut bust continued to the floor, the body for rest()
  group(name, parent=None)            a group: what converts to one mesh (a section of the hair)
  curve(group, points)                a curve from root to tip through world points (on or just off the head)
  revise({curve: points}, expected)   drawn curves take new full paths in place: ids, group, settings, walls and
                                      live hair stay; returns the old paths, which put them back
  walls(curves, closed, segs, bulge)  walls between neighbouring curves, in order; closed: a volume lock
  delete(groups)                      groups removed with their curves, walls, meshes and strands, to make them again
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


def projects():
    """The names of the Hair Shapes projects (their root Empties) in this scene."""
    _pkg, get = _mods()
    is_root = get("blender.session").is_root
    return [o.name for o in bpy.context.scene.objects if is_root(o)]


def use(project):
    """Work on this project from now on: its root Empty, or its name ("Hair Shapes bangs-hime" or just "bangs-hime").
    It becomes the active object, which is how the Hair Shapes tools pick a project when the scene has several.
    Returns the root."""
    names = projects()
    if not isinstance(project, str):
        project = project.name
    name = project if project in names else f"Hair Shapes {project}"
    if name not in names:
        raise KeyError(f"no Hair Shapes project {project!r}; this scene has {names}")
    root = bpy.data.objects[name]
    bpy.context.view_layer.objects.active = root
    _pkg, get = _mods()
    root2, _P, _sel = get("blender.select").current(bpy.context)
    if root2 != root:
        raise RuntimeError(f"{name} did not become the current project")
    return root


def _current():
    _pkg, get = _mods()
    root, P, sel = get("blender.select").current(bpy.context)
    if root is None:
        names = projects()
        if len(names) > 1:
            raise RuntimeError(f"several Hair Shapes projects and none active: call use(name) first, one of {names}")
        raise RuntimeError("no Hair Shapes project in this scene: call project(head) first")
    return root, P


_batch = [0, None]


def _commit(root, P, *, full=True):
    if _batch[0]:
        _batch[1] = _batch[1] or full
        return                                                      # inside batch(): saved once at its end
    _pkg, get = _mods()
    groups = get("blender.ops_groups")                              # each group's collection, as after a panel operator
    get("blender.select").commit(bpy.context, root, P, full=full,
                                 after_save=lambda: groups.sync_collections(bpy.context, root, P))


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
            # New curves and walls are already tracked by live.row_tables. A symmetry edit (or a
            # batch of untracked changes) still needs the full invalidation.
            full, _batch[1] = _batch[1] is not False, None
            root, P = _current()
            _commit(root, P, full=full)


def project(head, name="hair-project", *, attach_head=True):
    """A new Hair Shapes project in this scene with `head` (a mesh object) as the surface the hair is drawn on.
    Returns the project's root Empty. With attach_head=False the project's surface is read from the object
    without tagging or parenting it."""
    tools()
    vl = bpy.context.view_layer
    for o in vl.objects:
        o.select_set(False)
    head.select_set(True)
    vl.objects.active = head
    r = bpy.ops.hairmesh.new_project(name=name, use_head=True, attach_head=attach_head)
    if r != {"FINISHED"}:
        raise RuntimeError(f"New Project: {r}")
    root, _P = _current()
    return root


def fit_reference(mesh, source, target, name=None):
    """Fit a sculpt to the head by three or more pairs of world points, e.g. the two ears, nose and chin.
    Return a hidden, linked mesh object for Project On Reference and the fit's scale and RMS error in mm.
    Only the new object's transform changes. The source and its full mesh stay as they are."""
    import numpy as np
    from mathutils import Matrix
    if mesh.type != 'MESH' or not mesh.data.polygons:
        raise ValueError("Pick a reference mesh with faces")
    p, q = (np.asarray(list(points), dtype=float) for points in (source, target))
    if (p.shape != q.shape or p.ndim != 2 or p.shape[1] != 3 or len(p) < 3
            or not np.isfinite(p).all() or not np.isfinite(q).all()):
        raise ValueError("Pick at least three matching pairs of points")
    a, b = p.mean(axis=0), q.mean(axis=0)
    x, y = p - a, q - b
    # The best uniform scale and proper rotation. A reflection would put the part on the other side.
    u, d, vt = np.linalg.svd(y.T @ x)
    if d[1] <= 1e-6 * d[0]:
        raise ValueError("Spread the points out on both faces, away from a single line")
    sign = np.array([1., 1., np.linalg.det(u @ vt)])
    scale = float(d @ sign / (x * x).sum())
    linear = (u * sign) @ vt * scale
    rms = np.sqrt(((x @ linear.T - y) ** 2).sum() / len(p))
    move = Matrix(linear.tolist()).to_4x4()
    move.translation = Vector(b - linear @ a)
    _, get = _mods()
    transform = move @ get("blender.pick").reference_matrix(mesh)
    fitted = bpy.data.objects.new(name or f"Fitted {mesh.name}", mesh.data)
    bpy.context.scene.collection.objects.link(fitted)
    fitted.matrix_world = transform
    fitted.hide_render = True
    fitted["hs_made"] = "reference"                                 # (1.2.141: never guessed as a head)
    fitted.hide_set(True)
    return fitted, {"scale": scale, "rms_mm": float(rms * 1000)}


def _rise_stroke(get, root, P, unit, pts, normals, gaps, depth, rise, deeper):
    """ops_draw.RiseStroke for a stroke given in world units: its Root Rise can be lengthened to keep it out of the
    project's head"""
    return get("blender.ops_draw").RiseStroke(root, P, pts, normals, gaps, depth / unit, rise / unit, deeper / unit)


def _rise_report(stroke, unit, report, what):
    """what clearing did to a stroke, in world units, appended to `report`; a printed line when it could not be
    cleared"""
    did = stroke.did
    if did is None:
        did = {"asked": stroke.rise, "rise": stroke.rise, "through": 0., "left": 0.}
    did = {k: (v * unit if k != "wall" else v) for k, v in did.items()}
    if did["left"] > 0 and what:
        print(f"{what}: the stroke goes {did['left'] * 1000:.1f} mm under the head's skin, and no Root Rise up to "
              "half its length takes it out. It is placed as asked: check it with through_head()")
    if report is not None:
        report.append(did)
    return did


def _check_lead_in(lead_in, rise, root_on_cap):
    if not 0. <= lead_in <= 0.05:
        raise ValueError("Lead In must be from 0 to 0.05 (world units): the radius the root bends round into the trace")
    if lead_in and rise:
        raise ValueError("Lead In replaces Root Rise: pass rise=0 with lead_in")
    if lead_in and root_on_cap:
        raise ValueError("Lead In and Root On Cap root a stroke two ways: pass one of them")


def _lead_in(get, root, P, unit, pts, normals, gaps, depth, deeper, lead_in, report, what):
    """Lead In (1.2.171) on a stroke in model space, as freehand.leadInAnchors places it: (model points, the report
    dict in world units). left: how deep the course of the root's way up and its bend goes under the skin of the
    project's head past its first ops_draw.RISE_ROOT (0: clear; the traced part is not judged: it is as traced)"""
    F, D = get("core.freehand"), get("blender.ops_draw")
    out, info = F.leadInAnchors(pts, list(normals), depth / unit, list(gaps), deeper / unit, lead_in / unit)
    did = {k: (v * unit if isinstance(v, float) else v) for k, v in info.items() if k != "bend_end"}
    did["root"] = "lead_in"
    did["left"] = 0.
    depth_of = get("blender.pick").head_depth(P) if info["added"] else None
    if depth_of is not None:
        way = F.course(P, out[:info["bend_end"] + 2], F.COURSE_PER)
        did["left"] = max((s[2] for s in F.underSkin(way, depth_of, D.RISE_STEP / unit, D.RISE_ROOT / unit)),
                          default=0.) * unit
    if did["left"] > D.RISE_LIES and what:
        print(f"{what}: Lead In's way up goes {did['left'] * 1000:.1f} mm under the head's skin (an ear beside the "
              "root?): check it with through_head(), or trace from further off the ear")
    if report is not None:
        report.append(did)
    return out, did


def reference_path(mesh, rays, *, depth=0., rise=0., deeper=0., max_height=0., cap=None, through=0., smooth_depth=0,
                   clearance=0., depth_slope=0., clear_head=True, report=None, root_on_cap=False, off_skin=0.001,
                   bridge="AUTO", lean=0., lead_in=0.):
    """Freehand > Project On Reference with Keep All, in world units. Each (origin, direction) ray must hit.
    The rays can change direction through a turn, for instance round the back of the head. Return world points
    for curve(). A miss is reported by index, never silently replaced by a point on the view plane.
    through is a fraction from the nearest (0) to the farthest (1) hit along each ray. smooth_depth eases
    jumps along those rays before Depth and Root Rise, without dropping points or moving the ends.
    clearance keeps a hanging lock this far in front of the visible head or bust along the rays.
    depth_slope limits recession per unit across the view before smoothing, including at the ends.
    clear_head (1.2.114, on by default): a stroke that `rise` takes through the project's head stays down longer.
    Measured from the cap an ear does not exist, and a stroke rooted in the crease behind one rises sideways
    through it. Its rise is lengthened to the least that takes the course of its curve out of the head's skin, half
    the stroke's length at most (ops_draw.cleared_rise); the head is the project's whatever cap= is. A stroke that
    is clear, or has no rise, comes out exactly as before, and one that no rise clears is placed as asked, with a
    printed line. report=[]: gets a dict a call, {"asked", "rise", "through", "left"}: the rise asked for and the
    one used, how deep the course went under the skin as asked, and how deep it still goes (0: clear).
    root_on_cap=True (1.2.163, needs cap=): the root on the cap, the length off the project's head. Max Height,
    Depth, Deeper at Tip and Smooth Depth are measured from the head (which has the ear and the face), every point
    stays at least off_skin off its skin, and the root goes on the cap: drawn down onto it over Root Rise where the
    first point lies over the cap, bridged from the cap along the skin where it lies past it (place_flow()).
    clear_head is not used then; report= gets place_flow()'s Root On Cap dict.
    lead_in=r (1.2.171, world units, 0 off; with rise=0): Lead In. Root Rise draws the stroke's start down to the
    root along the stroke: a trace that lies 25 mm over the cap beside a part fell to its root within 3-4 mm, and the
    two sides made a slot 8 mm wide and 25 mm deep with a bank either side. With Lead In the trace stays up: the root
    goes on the surface right under the first point (the cap's closest point with cap=, else the head's), the curve
    runs straight up from it and bends round over radius r into the trace, arriving along it. Points within r of the trace's
    start go down onto the bend (r at most); every other point is as traced, with Depth, Deeper at Tip, Max Height
    and Smooth Depth. r is also held to half the trace's height at its start and a quarter of its length. Points
    are added on the way up and on the bend. clear_head is not used; report= gets a dict: root "lead_in", radius,
    lead (the straight way up), added, lowered, lowered_max, root_from, skipped (why no lead was made, or None) and
    left (how deep the way up and the bend go under the head's skin; 0 is clear)."""
    _check_lead_in(lead_in, rise, root_on_cap)
    if root_on_cap:
        _check_on_cap(cap, off_skin, bridge, lean)
    if not 0. <= through <= 1.:
        raise ValueError("Through Reference must be between 0 and 1")
    if not isinstance(smooth_depth, int) or not 0 <= smooth_depth <= 64:
        raise ValueError("Smooth Depth must be an integer from 0 to 64")
    if not 0. <= depth_slope <= 100.:
        raise ValueError("Depth Slope must be between 0 and 100")
    if clearance < 0. or (clearance and max_height > 0.):
        raise ValueError("View Clearance needs a nonnegative distance and Max Height off")
    _pkg, get = _mods()
    root, P = _current()
    coords, pick = get("blender.coords"), get("blender.pick")
    Ray, V3 = get("core.raycast").Ray, get("core.vec3").V3
    under = pick.reference_under(P, root, None if root_on_cap else cap)
    if under is None:
        raise ValueError("Set the project's head before tracing a reference")
    scale = root.matrix_world.to_scale()
    if min(scale) <= 0 or max(scale) > min(scale) * 1.00001:
        raise ValueError("The project root needs a uniform, nonzero scale")
    unit = scale.x
    ceiling = (max_height + depth) / unit if max_height > 0 else 0.
    draw = get("blender.ops_draw")
    hit = draw.reference_projection(root, P, mesh, under, ceiling, through)
    inv = root.matrix_world.inverted()
    points, normals, gaps, directions = [], [], [], []
    for i, (origin, direction) in enumerate(rays):
        o = inv @ Vector(origin)
        d = inv.to_3x3() @ Vector(direction)
        if d.length_squared == 0:
            raise ValueError(f"Ray {i} has no direction")
        direction = V3(*coords.from_blender(*d.normalized()))
        sample = hit(Ray(V3(*coords.from_blender(*o)), direction))
        if sample is None:
            raise ValueError(f"Ray {i} missed {mesh.name} or went beyond Max Height")
        p, normal = sample
        points.append(p)
        directions.append(direction)
        normals.append(normal)
        gaps.append(under(p)[1])
    draw.adjust_reference(P, points, normals, gaps, directions, under, smooth_depth, ceiling, clearance / unit, depth_slope)
    freehand = get("core.freehand")
    if not points or not freehand.isLine(points):
        raise ValueError("Trace at least two distinct points")
    if root_on_cap:
        traced = [root.matrix_world @ Vector(coords.to_blender(p)) for p in points]
        out, info = _on_cap([traced], depth=depth, rise=rise, deeper=deeper, cap=cap, off_skin=off_skin,
                            bridge=bridge, lean=lean)
        if report is not None:
            report.append(info["lines"][0])
        return out[0]
    if lead_in:
        out, _did = _lead_in(get, root, P, unit, points, normals, gaps, depth, deeper, lead_in, report,
                             "reference_path")
        return [root.matrix_world @ Vector(coords.to_blender(p)) for p in out]
    rise /= unit
    if clear_head:
        stroke = _rise_stroke(get, root, P, unit, points, normals, gaps, depth, rise * unit, deeper)
        rise = stroke.clear()
        _rise_report(stroke, unit, report, "reference_path")
    lifted = freehand.liftedAnchors(points, normals, [(p, False) for p in points],
                                    depth / unit, rise, gaps, deeper / unit)
    return [root.matrix_world @ Vector(coords.to_blender(p)) for p in lifted]


def reference_trees():
    """The reference meshes whose trees reference_path() and Project On Reference keep (1.2.176), least recently used
    first: [(mesh name, triangles, "large" or "small")]. One large tree is kept, and beside it small ones (a tie, a
    ring) up to 8 trees and 262,144 triangles together."""
    _pkg, get = _mods()
    return get("blender.pick").reference_trees()


def forget_references(mesh=None):
    """Drop the kept reference trees (1.2.176): all, or those of `mesh` (a mesh object or its Mesh). Returns how many
    went. Not needed after an edit: each stroke checks the tree against the mesh's positions and vertex normals, and a
    change of its counts is seen on every ray. Use it to free the memory, or after changing faces from Python without
    mesh.update() while keeping every count and every position."""
    _pkg, get = _mods()
    return get("blender.pick").forget_references(mesh)


def flow_field(mesh, faces=None, **kw):
    """Freeze a region and its direction field for repeated flow_lines() or flow_group() calls. Pass selection,
    mask, outside, head, texture, groove and smooth settings here. Prepare again if the reference moves or changes."""
    _pkg, get = _mods()
    field, info = get("blender.flow").prepare(mesh, faces, **kw)
    if field is None:
        raise ValueError(info["why"])
    return field


def flow_lines(mesh, faces=None, **kw):
    """Hair Flow Curves from code: lines along the hair of a reference mesh, from its painted streaks and sculpted
    grooves, spaced evenly over the region. Returns (lines, info): lists of world Vectors, and a report (lines,
    lengths_cm, covered, texture, faces, why). faces: polygon indices or a vertex group name; box=((x,y,z),(x,y,z))
    world corners; selected=True its selected faces; outside=True only faces turned away from head= (sheets, not
    locks); spacing (0.008), step (0.002), texture (True), groove (0.5), smooth (4), max_turn (60 degrees),
    min_length (0.01), anchor_gap (0.01), max_lines (300). keep_all=True skips resampling. With Hair Only,
    hair_samples=[face_index, ...] adds colours within color_tolerance (0.1 per channel) to the streak mask.
    include_streaks=False uses just the sampled colours. guides=[points, ...] pins each trace to world points
    in order from root to tip. follow=1 uses local hair directions, follow=0 projects straight spans. reach=.01
    limits the snap distance. Lower conform from 1 to ease across overlapping ridges between pins. All steps
    stay. Draws nothing and needs no project."""
    _pkg, get = _mods()
    return get("blender.flow").trace(mesh, faces, **kw)


def _flow_stroke(line, depth, rise, deeper, cap, relax):
    """a root-first flow line read for placement: (ops_draw.RiseStroke, to world, unit)"""
    if not isinstance(relax, int) or not 0 <= relax <= 64:
        raise ValueError("Relax must be an integer from 0 to 64")
    _pkg, get = _mods()
    root, P = _current()
    under = get("blender.pick").reference_under(P, root, cap)
    if under is None:
        raise ValueError("Set the project's head before placing a flow line")
    scale = root.matrix_world.to_scale()
    if min(scale) <= 0 or max(scale) > min(scale) * 1.00001:
        raise ValueError("The project root needs a uniform, nonzero scale")
    unit = scale.x
    inv = root.matrix_world.inverted()
    coords, V3 = get("blender.coords"), get("core.vec3").V3
    path = [inv @ Vector(p) for p in line]
    if len(path) < 2:
        raise ValueError("Place a line with at least two points")
    for _ in range(relax):
        path = [path[0], *[(a + 2 * b + c) * .25 for a, b, c in zip(path, path[1:], path[2:])], path[-1]]
    pts = [V3(*coords.from_blender(*p)) for p in path]
    normals, gaps = zip(*(under(p) for p in pts))
    stroke = _rise_stroke(get, root, P, unit, pts, list(normals), list(gaps), depth, rise, deeper)
    return stroke, (lambda placed: [root.matrix_world @ Vector(coords.to_blender(p)) for p in placed]), unit


def place_flow(line, *, depth=0., rise=0., deeper=0., cap=None, relax=0, clear_head=True, report=None,
               root_on_cap=False, off_skin=0.001, bridge="AUTO", lean=0., lead_in=0.):
    """Apply Project On Reference's depth and root rise to a root-first flow line. Keep every step.
    Measure to the project's head, or just the cap to avoid ears. All distances in world units.
    relax smooths the path before placement, preserving both ends and the number of points.
    clear_head and report: as reference_path()'s (1.2.114). A line that `rise` takes through the project's head
    gets the least longer rise that keeps its curve out of it; a line that is clear comes out as before. For
    lines in order across a sheet use place_sheet(), which looks at the walls between them too.
    root_on_cap=True (1.2.163; needs cap=): Root On Cap, Length Off Head, for a lock that hangs past the hairline
    (a blade on the cheek, a sideburn, a fringe's hem) or runs by an ear. Measured from the cap, the first Root
    Rise flew sideways to the cap's rim and the rest stayed where the sculpt lay, inside the head where the
    sculpt's face is smaller than the head's; measured from the head, the root was on the face. Now:
      - Depth and Deeper at Tip are measured from the project's head, and every point is kept at least off_skin
        (world units, default 1 mm) off its skin: a point under it or nearer goes out along the skin's normal, its
        neighbours easing out with it. No point is dropped, added or reordered, and points that stand clear
        stay, but for that easing.
      - The root goes on the cap. bridge="AUTO": a line whose first point lies over the cap (within 45 degrees of
        the cap's normal at its closest point, or within 2 mm of the cap) is drawn down onto it over Root Rise (0:
        over twice its height), the start of the line moving straight towards the root and the rest staying. A
        line whose first point lies past the cap (beside it, below the hairline) gets a bridge: points from its
        root on the cap's closest point up to its first point, at most 2 mm apart, off_skin off the skin and
        drawn taut over the head, turning over their last 12 mm (0.4 of the bridge at most) to arrive the way
        the line runs. "ALWAYS" bridges every line, "NEVER" draws every line down. lean (0..1) moves the root
        from the cap's closest point towards where the line points back to: the closest cap point to the first
        point less lean x its distance from the cap along the line's first direction.
    report= gets a dict a line: root ("rise" or "bridge"), root_from (how far the first point lay from the root),
    side (degrees off the cap's normal), rise (the rise used), bridge (its length, 0 for none), bridge_points,
    straight (no way round the head was found: a straight bridge kept off the skin), pushed (the furthest move
    off the skin), left (how deep the curve's course still goes under the skin past its first 2 mm: 0 is clear).
    All lengths in world units. clear_head is not used. The head is the project's (the copy Check Through Head
    judges). Limits: a bridge follows the skin and goes nowhere else, so it can cross where the head's surface
    has hair over it or cut under an overhang the head has no faces for; a line through a thin part of the head
    between two of its points (an ear's flap) is reported in left, not mended; walls between lines are only
    reported (place_sheet()).
    lead_in=r (1.2.171, with rise=0): Lead In, as reference_path() makes it: the line kept at its height, a root
    under its first point and a bend of radius r from that root up into it. A line traced off a sculpt (its points on
    the sculpt's surface, as flow_lines() gives them, with Depth) is placed so; report= gets reference_path()'s Lead
    In dict."""
    _check_lead_in(lead_in, rise, root_on_cap)
    if root_on_cap:
        out, info = _on_cap([line], depth=depth, rise=rise, deeper=deeper, cap=cap, relax=relax, off_skin=off_skin,
                            bridge=bridge, lean=lean)
        if report is not None:
            report.append(info["lines"][0])
        return out[0]
    stroke, world, unit = _flow_stroke(line, depth, rise, deeper, cap, relax)
    if lead_in:
        _pkg, get = _mods()
        root, P = _current()
        out, _did = _lead_in(get, root, P, unit, stroke.pts, stroke.normals, stroke.gaps, depth, deeper, lead_in,
                             report, "place_flow")
        return world(out)
    if clear_head:
        stroke.clear()
        _rise_report(stroke, unit, report, "place_flow")
    return world(stroke.place(stroke.used)[0])


def place_sheet(lines, *, closed=False, segs=3, clear_head=True, **placement):
    """place_flow() for root-first lines in order across one sheet (closed=True: round a lock), with the walls
    between them kept out of the head too (1.2.114). Returns (lines, report).
    Each line is placed as place_flow(line, **placement) places it (depth, rise, deeper, cap, relax), and one that
    its rise takes through the project's head gets a longer rise. A line that stays down beside one that rises at
    once leaves the wall between them standing on edge, and that wall can cut the ear the first line goes round.
    So beside each line that got a longer rise, a wall that goes under the skin has the line with the shorter rise
    of its two lengthened, as far as the other's rise at most; walls between lines that kept their rise are not
    looked at, and a sheet with no line through the head comes out exactly as place_flow() gives it. segs: the
    walls' segments, as walls() takes them (the lines across a wall that are looked at).
    report: {"rises": how many lines got a longer rise, "rises_walls": how many of them for a wall, "rise_max": the
    longest rise used, "moved_max": how far a point was moved by it at most, "through": how many lines still go
    under the skin (no rise up to half their length takes them out; they are placed as asked), "walls_through":
    how many walls still do, "lines": a dict a line as reference_path()'s report gives, with "wall": True where
    the rise was lengthened for a wall}. World units. For strokes of your own that are already placed (traced
    with reference_path()), place them again with depth=0 and their rise: that moves a placed stroke only where
    it has to. Check the result with through_head() once the curves and walls are made.
    root_on_cap=True (1.2.163; with off_skin, bridge, lean and root_gap): each line placed as place_flow() places
    it with them, the bridged roots set out along the cap's rim as one row in the lines' order, root_gap apart
    (default 0.5 mm; the cap's closest points of lines that begin below a corner of its rim are about one spot),
    and the walls between neighbours looked at (segs - 1 lines across each) but not mended. The report then has
    rises 0, rises_walls 0, rise_max (the longest rise used), moved_max (the furthest a point was pushed off the
    skin), through (lines whose curve still goes under the skin), walls_through (walls that do), bridged (lines
    given a bridge), bridge_max (the longest bridge), root_from_max (the furthest a first point lay from the cap),
    roots_row (bridged roots moved along the rim for that row), walls_mended (walls that went under the skin
    between two clear lines, both lines eased out there: cap_root.mend_walls), and lines (place_flow()'s dict for each, with
    root_row: how far the root was moved along the rim).
    lead_in=r (1.2.171, with rise=0): each line placed as place_flow(lead_in=r) places it, nothing lengthened; the
    report has rises 0, rises_walls 0, rise_max 0, moved_max (the furthest a traced point went down onto a bend),
    through (lines whose way up goes under the skin), walls_through 0 (not looked at: through_head()), lead_in
    (lines given a lead) and lines (place_flow()'s Lead In dict for each)."""
    unknown = set(placement) - {"depth", "rise", "deeper", "cap", "relax", "lead_in"} - set(ON_CAP_KEYS)
    if unknown:
        raise TypeError(f"place_sheet() got unexpected placement settings {sorted(unknown)}")
    if placement.get("lead_in"):
        _check_lead_in(placement["lead_in"], placement.get("rise", 0.), placement.get("root_on_cap", False))
        for key in ON_CAP_KEYS[1:]:
            if key in placement:
                raise TypeError(f"place_sheet(): {key} is a Root On Cap setting, not Lead In's")
        _pkg, get = _mods()
        lies = get("blender.ops_draw").RISE_LIES
        info = {"rises": 0, "rises_walls": 0, "rise_max": 0., "moved_max": 0., "through": 0, "walls_through": 0,
                "lead_in": 0, "lines": []}
        out = []
        for line in lines:
            out.append(place_flow(line, report=info["lines"], **placement))
            did = info["lines"][-1]
            info["moved_max"] = max(info["moved_max"], did["lowered_max"])
            info["through"] += did["left"] > lies
            info["lead_in"] += did["added"] > 0
        return out, info
    if placement.get("root_on_cap"):
        return _on_cap(lines, closed=closed, segs=segs, **{k: v for k, v in placement.items() if k != "root_on_cap"})
    for key in ON_CAP_KEYS[1:]:
        if key in placement:
            raise TypeError(f"place_sheet(): {key} is a Root On Cap setting: pass root_on_cap=True with it")
    _pkg, get = _mods()
    made = [_flow_stroke(line, placement.get("depth", 0.), placement.get("rise", 0.), placement.get("deeper", 0.),
                         placement.get("cap"), placement.get("relax", 0)) for line in lines]
    strokes = [m[0] for m in made]
    info = {"rises": 0, "rises_walls": 0, "rise_max": 0., "moved_max": 0., "through": 0, "walls_through": 0, "lines": []}
    if clear_head:
        info["rises_walls"], info["walls_through"] = get("blender.ops_draw").clear_sheet(
            strokes, closed, max(1, segs - 1))
    out = []
    for stroke, world, unit in made:
        placed = world(stroke.place(stroke.used)[0])
        if clear_head:
            did = _rise_report(stroke, unit, info["lines"], None)
            if did["rise"] > did["asked"]:
                asked = world(stroke.place(stroke.rise)[0])
                info["rises"] += 1
                info["rise_max"] = max(info["rise_max"], did["rise"])
                info["moved_max"] = max(info["moved_max"], max((a - b).length for a, b in zip(placed, asked)))
            info["through"] += did["left"] > 0
        out.append(placed)
    return out, info


ON_CAP_KEYS = ("root_on_cap", "off_skin", "bridge", "lean", "root_gap")


def _check_on_cap(cap, off_skin, bridge, lean):
    if cap is None or getattr(cap, "type", None) != "MESH":
        raise ValueError("Root On Cap needs cap=: the mesh hair grows from (the hair cap)")
    if not 0. <= off_skin <= 0.05:
        raise ValueError("Off Skin must be from 0 to 0.05 (world units)")
    if bridge not in ("AUTO", "ALWAYS", "NEVER"):
        raise ValueError("Bridge must be AUTO, ALWAYS or NEVER")
    if not 0. <= lean <= 1.:
        raise ValueError("Lean must be from 0 to 1")


def _on_cap(lines, *, depth=0., rise=0., deeper=0., cap=None, relax=0, off_skin=0.001, bridge="AUTO", lean=0.,
            closed=False, segs=3, clear_head=None, root_gap=0.0005, runs=None):
    """Root On Cap for root-first world lines: (lines, report), as place_sheet() reports it (1.2.163,
    blender/cap_root.py). runs: the lines' indices sheet by sheet, each in order across (default: one sheet of all,
    closed: round a lock); the bridged roots of all of them are set out along the cap's rim as one row, root_gap
    apart (cap_root.root_row), and the walls of each sheet are looked at. clear_head is taken and not used: keeping
    the length off the skin does its work"""
    _check_on_cap(cap, off_skin, bridge, lean)
    if rise < 0. or root_gap < 0.:
        raise ValueError("Root Rise and Root Gap must be 0 or more")
    _pkg, get = _mods()
    CR = get("blender.cap_root")
    RISE_ROOT, RISE_LIES = (getattr(get("blender.ops_draw"), k) for k in ("RISE_ROOT", "RISE_LIES"))
    root, P = _current()
    scale = root.matrix_world.to_scale()
    if min(scale) <= 0 or max(scale) > min(scale) * 1.00001:
        raise ValueError("The project root needs a uniform, nonzero scale")
    unit = scale.x
    coords = get("blender.coords")
    skin = CR.Skin(P, max(off_skin, 1e-7) / unit)
    surface = CR.Cap(root, cap, skin)
    runs = [list(range(len(lines)))] if runs is None else [list(r) for r in runs]
    made = []
    for line in lines:
        stroke, _world, _unit = _flow_stroke(line, depth, 0., deeper, None, relax)   # (Depth from the head)
        made.append(CR.Line(root, [Vector((p.x, p.y, p.z)) for p in stroke.place(0.)[0]], surface, skin, bridge, lean,
                            P))
    info = {"rises": 0, "rises_walls": 0, "rise_max": 0., "moved_max": 0., "through": 0, "walls_through": 0,
            "bridged": 0, "bridge_max": 0., "root_from_max": 0., "roots_row": 0, "walls_mended": 0, "lines": []}
    if sum(m.way == "bridge" for m in made) > 1:
        info["roots_row"] = CR.root_row(CR.Rim(root, cap), made, runs, root_gap / unit)
    placed = []
    for m in made:
        pts, did = m.place(P, skin, rise / unit)
        placed.append(pts)
        info["lines"].append(did)
        info["rise_max"] = max(info["rise_max"], did["rise"])
        info["moved_max"] = max(info["moved_max"], did["pushed"])
        info["through"] += did["left"] > RISE_LIES
        info["bridged"] += did["root"] == "bridge"
        info["bridge_max"] = max(info["bridge_max"], did["bridge"])
        info["root_from_max"] = max(info["root_from_max"], did["root_from"])
    pairs = []
    for run in runs:
        pairs += list(zip(run, run[1:]))
        if closed and len(run) >= 3:
            pairs.append((run[-1], run[0]))
    # the walls between neighbours off the skin too: both lines out where the wall between them would cut it
    placed, info["walls_mended"] = CR.mend_walls(skin, placed, pairs, max(1, segs - 1), RISE_ROOT / unit, P)
    if info["walls_mended"]:                                        # (what is left under the skin, once the walls are out)
        info["through"] = 0
        for pts, did in zip(placed, info["lines"]):
            did["left"] = CR._course_depth(P, skin, pts, RISE_ROOT / unit) * unit
            info["through"] += did["left"] > RISE_LIES
    info["walls_through"] = sum(CR.walls_depth(P, skin, placed[a], placed[b], RISE_ROOT / unit, max(1, segs - 1))
                                > RISE_LIES / unit for a, b in pairs)
    world = root.matrix_world
    return [[world @ Vector(coords.to_blender(p)) for p in pts] for pts in placed], info


def _keep_off(lines, off_skin, rise):
    """root-first world lines kept off_skin off the project's head past their roots (Root On Cap's keep_out(), the
    root staying where it is): after spread_placed() has moved roots along the cap"""
    _pkg, get = _mods()
    CR, coords = get("blender.cap_root"), get("blender.coords")
    root, P = _current()
    unit = root.matrix_world.to_scale().x
    skin = CR.Skin(P, max(off_skin, 1e-7) / unit)
    inv, world = root.matrix_world.inverted(), root.matrix_world
    out = []
    for line in lines:
        pts = [Vector(coords.from_blender(*(inv @ Vector(p)))) for p in line]
        pts, _far = CR.keep_out(skin, pts, max(rise / unit, CR.ROOT_EASE * skin.off), P=P)
        out.append([world @ Vector(coords.to_blender(p)) for p in pts])
    return out


def _under(cap=None):
    """under(world point) -> (the unit direction to the closest point of the cap, or of the project's head, and how
    far it is; negative inside, with the direction on into it), as place_flow() measures"""
    _pkg, get = _mods()
    root, P = _current()
    under = get("blender.pick").reference_under(P, root, cap)
    if under is None:
        raise ValueError("Set the project's head, or pass the cap")
    scale = root.matrix_world.to_scale()
    if min(scale) <= 0 or max(scale) > min(scale) * 1.00001:
        raise ValueError("The project root needs a uniform, nonzero scale")
    coords, V3 = get("blender.coords"), get("core.vec3").V3
    inv, turn, unit = root.matrix_world.inverted(), root.matrix_world.to_3x3(), scale.x

    def world(p):
        got = under(V3(*coords.from_blender(*(inv @ Vector(p)))))
        if got is None:
            return None
        way, far = got
        return (turn @ Vector(coords.to_blender(way))).normalized(), far * unit
    return world


def spread_placed(lines, gap, cap=None, closed=False):
    """spread_roots() for lines that place_flow() has put on the cap (or on the project's head): neighbouring roots
    that placement brought together are set `gap` apart again along the placed root row, each at the height over
    the cap it had. Placement takes every root to the cap's closest point, so roots that lie past the cap's rim
    land on the rim, and those nearest one corner of it on that corner. Neighbours no more than 5 % short of the
    gap have kept their room: they stay exactly where they are, and so does every tip. Where the row runs off a
    corner of the cap, the roots are set apart back along its rim. flow_group() does this after placement=.
    `lines`: root first, in order across one sheet (closed=True: round a lock). Returns (lines, how many roots
    moved)."""
    if gap < 0.:
        raise ValueError("Gap must be 0 or more")
    _pkg, get = _mods()
    return get("blender.ops_curves").spread_placed([[Vector(p) for p in l] for l in lines], gap, _under(cap), closed)


def tie_lines(lines, tie, report=None):
    """Hair that hangs from a tie (a ponytail, a pigtail, the plume above one): each line with its end at the tie
    first. `tie` is the elastic's object. A trace over a whole plume can run up one lock, past the tie and on down
    the next: a line that comes much nearer the tie between its ends than at either is cut there into two. One that
    rounds a lock's tip and comes back up its other side is cut at the tip. Returns the lines, possibly more than
    came in.
    A line's end at the tie is its nearer end, unless the lines beside it say otherwise (1.2.115): a short piece
    along a flick that turns back towards the tie has its tip nearer the tie than its other end, and is turned to
    end where the lines that run past it end (the lines that begin by the tie tell the rest, the clearer line the
    less clear: ops_curves._tie_ways). So give all the lines of the tail at once, not a few at a time. Pass a dict
    as `report` to learn which: report["turned"] lists the lines (indices into the result) that begin at their
    further end for that reason, report["unsure"] those whose ends are about as far from the tie as each other
    with no line of a clear direction alongside. Those go by the distance, the same way as each other where they
    lie together, and which end is the root is a guess: trace them together with the lines of their lock."""
    _pkg, get = _mods()
    return get("blender.ops_curves").tie_lines(lines, tie, report)


def through_tie(lines, tie, cap=None, fill=0.7, clearance=0.005, report=None, gap=0., closed=False, rows=None,
                keep_points=False):
    """Root hair that hangs from a tie on the scalp: each root-first line gets a root on the cap (or the project's
    head) under the tie and a point inside the tie's opening, ahead of its own points. A lock traced off a reference
    starts where it comes out of the elastic, in mid-air, and hair grows only from the cap. The lines keep their
    places round the lock, scaled to fill `fill` of the opening, so neighbours don't cross and no two roots coincide.
    From the opening each line leaves along the hole, then goes to its first point round the head, `clearance` off
    the skin. Where there is room, it bends to meet the direction of the first traced segment. A line that begins
    part-way down its lock, beside a line that began before it, goes down the lock with that line (1.2.116,
    ops_curves._tie_guides): the guide's course from the opening, shifted from the line's own place there to its
    own beginning. Its root and its place in the opening stay its own. The head is the
    project's, or the one in Hair from Shapes' Head field when the project was made with attach_head=False.
    A way keeps off the head only where the head stands in it (1.2.120, ops_curves._in_the_way): skin it comes
    nearer than `clearance`, or would go in through. Past a bust's open edge there is no skin, and a line that
    begins below the cut is gone down to as it is. A line that begins under the skin, or nearer it than
    `clearance`, is come down to over the last of the way down its lock. Where the way down the lock would have
    a kink its guide has not, the line goes from the opening straight to its beginning, as before 1.2.116.
    A way arrives running the way its line runs on (1.2.124). A trace often begins with a step across its lock,
    and a way that eased into that step turned back with the line at its second point: an S that no single turn
    showed. For a line that begins further from the tie than five radii of its opening: first points that lie
    more than 22.5 degrees off the way the line runs on are a hook and are left out of the curve (two points and
    0.3 of the line's length at most, no more than two radii, and only where the line runs on after them: a line that goes on turning,
    a curl, stays whole, and nothing is taken from a tip). The way arrives along the line's first segment, or,
    where that segment lies more than 15 degrees off the way the line runs on after it and is no hook, along
    the line's run over two radii from its first point, which lies between the two. A line that follows
    another and begins running more than 15 degrees another way than that one runs there has its run continued
    backwards by two radii, and its way goes down the lock to there. A line nearer the tie stays as traced.
    Pass a dict as `report` to learn what was done: report["kinks"] lists the lines (indices) whose curve has
    a doubled point or a sharp turn on its way from the tie to its own first point (more than 60 degrees within
    a step either side of a point, further than five radii of the opening from it), or an S there (one way and
    back by more than 60 degrees in all within four radii, directions read over one radius; a line that follows
    another is listed only when it swings 15 degrees more than that one's curve does up to there),
    report["straight"] the lines that have a line to follow and went straight, report["hooks"] the lines whose
    first points were left out as a hook (the lines returned for them end in the rest of the line).
    The cross-section is measured where the last line begins, or, where the lock has tapered there to under half
    its widest (a trace that begins beside its point), back where it is still half as wide; where the lines begin
    together and fan out after, on down the lock where they have come apart (1.2.159, ops_curves._tie_places).
    gap (world units, default 0: off) sets places in the opening, and so the roots, that still lie nearer each
    other than that apart along the lines' order (a ring with closed=True), the way the lines lie apart along the
    lock: traces that run together where the section is taken. Places with room stay, unless the places set apart
    reach past fill of the opening: then all are drawn in by one share. report["apart"] then lists the lines whose
    places moved (set apart, or drawn in), report["drawn_in"] that share (1.0: none), report["section"] how far
    from the tie the cross-section was taken and report["last"] how far the last line begins.
    rows (1.2.164): the lines of each lock, lists of indices in order across (each a ring with closed=True), when
    one call roots several locks through one tie, as it should for a tail cut into locks (a line that begins
    part-way down follows a line of the tail that began before it). Without it every line is one row, and with
    closed=True one ring round the whole tail. Where lines end before the last one begins (each lock traced to its
    own tip), no one cross-section holds them all: the places are relayed along the tail from where most lines are
    under way, each line read where it is (report["relayed"] lists those read away from there), the gap is kept
    within the room each line has in the opening, and places of different locks still nearer than it are set
    apart too (ops_curves._tie_relay, _tie_apart). Before, a line that had ended gave its tip as its place, and
    the lines of a lock, which end in one tip, shared one root: 312 of 367 on a sculpted tail lay within 0.3 mm
    of another root of their lock, none now. A line that begins within 3.5 radii of the opening gets one even
    curve from the hole into its own way, clear of the band and the head (1.2.164); its join is read for
    report["kinks"] however near the tie.
    What is taken out of a line is reported (1.2.168): report["opening"] lists the lines with traced points inside
    the opening's radius (left out, the way goes through there) and report["dropped"] [(line, points left out),
    ...] for every line that lost a point to the opening or a hook.
    keep_points=True (1.2.168, off by default) keeps every traced point: each curve ends in its whole line, exactly
    as given, its points inside the opening and a hook included. The places in the opening and the roots are the
    default's; only the way from the opening to each line's first point changes. report["hooks"] is then [],
    report["hooks_kept"] lists the lines whose first points are a hook the default would have left out,
    report["opening"] the lines whose points inside the opening stay, report["dropped"] is [], and
    report["band"] lists the lines with a traced point in the band of a mesh tie. A join into a kept hook or into a
    point beside the band can be sharp: report["kinks"] lists it when it turns more than 60 degrees. Use it for a
    trace made with keep_all=True that is to stay whole (dedupe it first: a doubled point is no step), and read
    those lists before growing. With keep_points a way that has such a kink is rounded (1.2.178): only its made
    points move, those further than two radii of the opening along it, by half a radius at most, and never nearer
    the head. report["eased"] lists the lines whose way then passes the same checks; report["kinks"] those that
    still do not, their ways as they were. Every other line is as before.
    `tie`: the elastic, its hole along its local Z (hair_shapes.tie() makes one; an Empty's display size is its
    opening). Give the lines in order across for walls, as for curve(). Returns the new lines."""
    if not 0. < fill <= 1.:
        raise ValueError("Fill must be over 0 and at most 1")
    if clearance < 0.:
        raise ValueError("Clearance must be nonnegative")
    if gap < 0.:
        raise ValueError("Gap must be 0 or more")
    _pkg, get = _mods()
    oc = get("blender.ops_curves")
    try:
        head = oc.hair_head(bpy.context, _current()[0])
    except RuntimeError:                                            # no project: a cap alone still roots the lines
        head = None
    if cap is None:
        cap = head
        if cap is None:
            raise ValueError("Set the project's head, or pass the cap")
    if rows is not None:
        rows = [list(row) for row in rows]
        if sorted(i for row in rows for i in row) != list(range(len(lines))):
            raise ValueError("Rows must hold every line once")
    if keep_points:                                                 # (no point is dropped here, a doubled one included)
        for n, l in enumerate(lines):
            if any((Vector(q) - Vector(p)).length <= oc.DUP for p, q in zip(l, l[1:])):
                raise ValueError(f"Line {n} has two points within {oc.DUP * 1000:g} mm of each other: with keep_points "
                                 "every point is kept, and a step of no length makes no curve. Drop the doubled points "
                                 "first")
    return oc.through_tie(lines, tie, cap, fill, head=head, clearance=clearance, report=report, gap=gap, closed=closed,
                          rows=rows, keep_points=bool(keep_points))


def spread_roots(lines, gap, closed=False):
    """Spread neighbouring roots that coincide: `lines` are root first and in order across one sheet (closed=True:
    round a lock), `gap` is how far apart neighbouring roots are to lie, in world units. Roots nearer than that
    move apart along the root row, as little as will do and in the same order; a root with room on both sides
    stays exactly where it is, and no tip moves. A moved line bends near its root and keeps the rest of its way.
    A row that is one point (a fan from an apex) spreads across the way its lines fan out. A row that doubles
    back (the roots to either side of one root nearer than `gap`) is spread too (1.2.113). flow_group() does this
    for traced lines (root_gap=). Returns (lines, how many roots moved). Needs no project."""
    if gap < 0.:
        raise ValueError("Gap must be 0 or more")
    _pkg, get = _mods()
    return get("blender.ops_curves").spread_roots([[Vector(p) for p in l] for l in lines], gap, closed)


def flow_group(mesh, name, faces=None, *, walls="OPEN", segs=3, bulge=0.15, root_end="AUTO", tips_at=None,
               fit_from=None, outside=None, bridge=2.5, placement=None, loop_step=None, tie=None, cap=None,
               stubs=0., root_gap=None, fill=0.7, keep_points=False, **kw):
    """One call from a region of a reference mesh to a Hair Shapes group: flow_lines() over the region, each line
    with its root first (Curves to Hair Shapes' rule: the higher end, or the end on the head where the other hangs
    free; root_end HIGHER, LOWER or TIPS_AT with tips_at=<mesh>), in order across, then walls: "OPEN" a sheet,
    "CLOSED" a lock with volume, None only curves. Walls join only neighbours that run alongside each other (on
    average within bridge x spacing); where they don't, the sheet ends and the next begins, so a group can hold
    several sheets (sheets in the report: the curve count of each). fit_from: the bust the reference was made on, so each point
    moves onto this project's head at the same height over the skin. outside: default True for OPEN walls (the
    sheet's outer face), False otherwise. Returns a dict: group (id), curves (ids), walls (count) and flow_lines'
    report. guides= keeps the given order across and from root to tip, one sheet. placement= passes a dict of
    settings to place_flow() after rooting. loop_step sets the converted mesh's loop spacing in world units,
    independently of the tracing step. tie=<the elastic's object> is for hair that hangs from a tie (a ponytail, a
    pigtail, a plume): every line's root is its end at the tie (tie_lines()), then a root on cap= (or the head) under
    the tie and a point inside its opening go ahead of it (through_tie()). Pieces shorter than min_length that a cut
    at the tie leaves are dropped. A line whose ends are about as far from the tie as each other (a piece along a
    flick) is turned to run the way the lines beside it run (1.2.115, tie_lines()): the report's tie_turned says
    how many lines begin at their further end for that, and tie_unsure how many had no line of a clear direction
    alongside and went by the distance, a guess. Rooted from its tip such a piece runs from the tie straight to
    the lock's tip and back up the flick. Where tie_unsure is not 0, give this call the faces of the lock those
    pieces lie on as well. tie_kinks lists the curves made (indices into the report's curves) that have a
    doubled point or a sharp turn on their way from the tie to where their line begins (1.2.120,
    through_tie()), or an S there: a way that turns one way and back by more than 60 degrees in all, though no
    single turn is sharp (1.2.124, the same key: it is one list to check). [] is what a sound lock gives, and a
    curve listed there is one to look at before it is grown. tie_straight lists the curves whose line begins
    part-way down the lock beside another and yet went from the tie straight to its beginning, because the way
    down the lock had a kink. tie_hooks lists the curves whose traced line lost its first point or two (1.2.124,
    through_tie()): they lay off the way the line runs on, the trace's first step across the lock, and the
    curve would have swung out to them. tie_section is (how far from the tie the lock's cross-section was taken,
    how far its last line begins); they differ where the lock tapers before its last line begins or its lines
    fan out from one point (1.2.159, through_tie()). tie_roots_moved counts the curves whose place in the opening,
    and so root, was set apart (root_gap, on the lock, shrunk into the opening with the cross-section) or drawn in
    with the rest, and tie_root_gap is the least distance between neighbouring roots in a sheet's order (round a
    closed lock's ring). tie_relayed counts the lines whose places were read away from that section, because
    some line of the lock ends before its last line begins (1.2.164, through_tie(rows=)). A line that begins
    within 3.5 radii of the opening is joined to it by one even curve, and tie_kinks reads its join too (1.2.164):
    a plume can be traced from right beside its elastic.
    stubs (0..1, as Curves to Hair Shapes' Leave Out Stubs; 0 off) leaves out lines that don't end where the lines
    beside them end: on a closed lock the walls from such a line to its neighbours
    stretch into a fin, and the strands on them run across the lock (why, with figures: ops_curves.leave_out_stubs).
    A line is judged by where it ends, not by how long it is (1.2.109; ops_curves.judge_ends). It goes as a stub
    when the lock runs on past its end by more than 1 - stubs of the length of the lines beside it, and as a
    stray when it runs on that far past where they end, runs against them, or ends away from every other line.
    Beside a line's end are the lines that pass within a fifth of the length there (within 1 - stubs of it where
    that is more), and its two nearest lines however far off: all the lines of a closed lock, and across a wide
    sheet the lines near each other. Where the lock ends there is read off the half of them that runs on
    furthest, so half of them can be stubs and one overlong line does not count. Lines that all meet in a lock's
    tip stay whatever their lengths (a wedge on a slanted hairline), and so does a sheet with a slanted hem, while
    the lines beside each other end less than that way apart. Lines that hang side by side from one height are judged as before: there a
    line ends short by the length it lacks. Before 1.2.109 a line went when it was shorter than stubs x the
    lock's full length (the median of the longer half of its lines, 1.2.102): that took the short lines of a
    wedge that reach its tip, and kept a long line that ended somewhere else.
    Use 0.8 on a closed lock (1.2.103): at 0.4 three pigtail locks of hair15 kept a curve at 49, 66 and 70 % of the
    rest and grew such strands, and a lock of them rebuilt at 0.8 was clean. A test lock through a tie, eight lines
    of 26 cm with one of 16 and one of 9 cm, had mesh edges up to 90 mm with both kept, 57 mm without the 9 cm
    line and 14 mm without both. With tie= a line is judged by the length its curve will
    have (1.2.106; ops_curves.tie_lengths): from its root under the tie, through the opening and along the way to
    where its trace begins, to its tip, measured by taking every line through the tie as traced. Every line of the
    call is then beside every other, and the share is of the whole curve. A line that begins
    low on the lock and reaches its end is full length however short its trace, and a piece near the tie that ends
    well above the others goes however long its trace.
    A line's beginning is judged too (1.2.111), against the surface hair grows from: cap=, else placement's cap,
    else the project's head. A line that begins in the air (more than 8 mm from that surface, past its open rim)
    where the lines beside its beginning have already run more than 1 - stubs of their length is left out as
    late: a trace that started part-way down a lock and reached its tip. Rooted on the cap it would cross open
    air to where it begins. A line that begins over the cap stays however late it begins, hair can root there;
    so does a lock whose lines all begin in the air at about the same place, where it comes out from under the
    hair above. Pass the cap: the head has skin where no hair grows, a line beside the cheek begins over it, and
    is not judged. Without any of the three, and with tie=, no beginning is judged. Two short lines that end
    beside each other and away from every other line go as strays when both are shorter than stubs x the full
    length (ops_curves.judge_ends).
    A line that rounds its lock's tip and runs back along the lock, against the lines that lie there, is cut
    where it turns and the part up to the turn is kept (1.2.112, ops_curves.cut_turned_back): that part begins
    at its own root and ends where the lock ends, and the part past the turn lies along lines that are already
    there. Left whole it ended beside those lines' roots, and the walls beside it stretched from the tip down
    the lock. It counts as turned back when it runs back along more than half the lines beside its end by more
    than 1 - stubs of their length (a fifth at most); lines that all hook together (a curl, a flick) are not
    cut. With tie= tie_lines() does the cutting. The
    placement= places each sheet with place_sheet() (1.2.114): a line that its rise takes through the project's
    head (rooted behind an ear, measured from the cap) gets a longer rise, and so does the line beside it where
    the wall between them would go through. The report then has rises, rises_walls, rise_max, moved_max, through
    and walls_through (place_sheet()); "clear_head": False in placement turns it off. The
    report's stubs says how many went, stubs_short how many of them as stubs, stubs_off how many as strays and
    stubs_late how many as late starters; stubs_cut says how many were cut at a turn (they stay, and are not in
    stubs). If
    fewer than two lines would stay, none goes.
    ends_short (1.2.125) names the lines that STAYED and end short of the lines beside them: [(n, share), ...],
    n an index into curves, share how far the lock runs on past that line's end as a share of the length of the
    lines beside it, to three places (ops_curves.ends_short(): the figure Leave Out Stubs holds against
    1 - stubs; with tie= it is 1 - the curve's length / the lock's full curve length, the way up from the root
    under the tie in both). Every line that stays with a share over 0.1 is listed, whatever stubs is, 0
    included; [] is what a lock whose lines end together gives, a wedge whose lines meet in its tip and a sheet
    with a slanted hem among them. A line listed with share s is left out by any stubs over 1 - s: call again
    with stubs = 1 - s + 0.01 (0.69 for a share of 0.32) to leave out that line and every line listed with a
    larger share, and no line with a smaller one. That is exact with tie=, and without it for a stubs of 0.8
    and over, and at any stubs on a lock narrower than a fifth of its length; on a wider sheet a stubs under
    0.8 reads where the lock ends off more lines to either side, so read the report of the new call. Read
    ends_short after every call on a closed lock: a curve that ends short stretches the walls beside it along
    the lock and the strands there run across it (ops_curves.leave_out_stubs), and stubs=0.4 keeps a curve that
    ends up to 60 % short without a word in stubs. Not given with guides=. A closed lock
    left with two lines gets one wall between them, a ribbon (before 1.2.94 it got none and converted to nothing).
    root_gap (world units; default a quarter of spacing, 0 off) spreads neighbouring roots that coincide (1.2.107,
    ops_curves.spread_roots): hair grows from a sheet's root row, between neighbouring curves' roots, and where
    two share a root nothing grows between them. Lines traced off a sculpt often do, where a clump tapers to a
    point at the hairline or a part. In each sheet, roots nearer than root_gap are set that far apart along the
    root row, about their own place; roots that have their room stay where they are, and so do the tips. It runs
    before placement=, which puts the moved roots back at their height over the cap. The report's roots_moved says
    how many moved. Through a tie the lines' ends are not moved: their places in the opening, and so their roots,
    are set apart there instead (1.2.159, through_tie(gap=); tie_roots_moved). guides= are left alone unless
    root_gap is given.
    Placement can bring roots together again (1.2.108): it takes every root to the cap's closest point, and roots
    that lie past the cap's rim land on the rim, those nearest one corner of it on that corner. After placement=
    the roots of each sheet that it left under 95 % of root_gap apart are set root_gap apart again along the
    placed root row, at their height over the cap (spread_placed()); the others and all tips stay. The report's
    roots_moved_placed says how many moved then.
    A group of several sheets converts sheet by sheet (1.2.108, convert.buildGroupMesh): each sheet that shares no
    anchor with another and lies along none keeps its whole root row, as in a group of its own. The mesh's hs_roots
    is then walls x segs. Sheets that meet in two points, a root corner and a tip corner, lie along no stretch of
    each other and are built apart too (1.2.113); before, they were sewn as locks along a seam and lost root
    columns. And a root row that doubles back is spread (1.2.113, ops_curves.spread_roots): where the lines to
    either side of one line begin on one point, the two walls beside that line had the same root row, and the mesh
    had it once. Sheets that do lie along each other still fall short: compare hs_roots with walls x segs.
    placement=dict(cap=cap, root_on_cap=True, rise=..., depth=..., off_skin=..., bridge=..., lean=...) (1.2.163):
    Root On Cap, Length Off Head (place_flow()): every root on the cap, the length off the head's skin, a lock that
    begins below the hairline bridged up to the cap along the skin. The report then has place_sheet()'s Root On Cap
    keys too (bridged, bridge_max, root_from_max; moved_max is the furthest push off the skin), and roots that
    spread_placed() moves along the cap leave their lines off the skin as well.
    With tie= (1.2.168): fill is through_tie()'s, the share of the opening the lock's cross-section fills (0.7).
    keep_points=True keeps every traced point and every traced line: with keep_all=True the curves are the trace
    as it was traced. The lines' doubled points (within 0.1 mm of the point before: no step) still go, and the
    report's doubled says how many points went for that, with or without keep_points. Otherwise nothing is taken
    out after the trace: a piece shorter than min_length that a cut at the tie leaves stays (tie_short lists those
    curves; without keep_points they go, and tie_dropped counts them), and through_tie() keeps the points inside
    the opening and a hook (through_tie(keep_points=True)). tie_hooks is then [] and tie_hooks_kept lists the
    curves whose first points are a hook the default would have left out, tie_opening the curves with traced
    points inside the opening (kept, or without keep_points left out), tie_points_dropped how many traced points
    the routing left out (0 with keep_points), tie_band the curves with a traced point
    in the band of a mesh tie, and tie_kinks, as always, the joins that turn more than 60 degrees. tie_eased
    (1.2.178) lists the curves whose way from the tie had such a kink and was rounded, the trace untouched. stubs and
    ends_short measure the curves as they will be made, kept points included. Lines a stubs share leaves out
    still go: that is asked for (keep_points with stubs=0 leaves out no line). Read those lists before growing.
    placement=dict(cap=cap, depth=..., lead_in=r) (1.2.171): Lead In (place_flow()), each line rooted under its first
    point and bent up into it over r; the report has place_sheet()'s Lead In keys (lead_in, moved_max, through).
    Convert afterwards, as for any group. With several projects use() one first."""
    if placement and placement.get("root_on_cap"):
        if tie is not None:
            raise ValueError("Root On Cap is for hair that hangs from the cap, not from a tie: leave out tie= or root_on_cap")
        _check_on_cap(placement.get("cap"), placement.get("off_skin", 0.001), placement.get("bridge", "AUTO"),
                      placement.get("lean", 0.))
    if not 0. <= stubs <= 1.:
        raise ValueError("Stubs must be between 0 and 1")
    if root_gap is not None and root_gap < 0.:
        raise ValueError("Root gap must be 0 or more")
    if not 0. < fill <= 1.:
        raise ValueError("Fill must be over 0 and at most 1")
    keep_points = bool(keep_points)
    if keep_points and tie is None:
        raise ValueError("keep_points keeps the points a tie's routing would leave out: pass tie= with it")
    _pkg, get = _mods()
    oc = get("blender.ops_curves")
    root, P = _current()
    head = get("blender.session").head_object(root)
    guided = kw.get("guides") is not None
    if outside is None:
        outside = walls == "OPEN" and not guided and not isinstance(mesh, get("blender.flow").Field)
    lines, info = get("blender.flow").trace(mesh, faces, outside=outside, head=head, **kw)
    if not lines:
        raise ValueError(f"No flow lines on {getattr(mesh, 'name', 'field')}: {info['why']}")
    if fit_from is not None:
        fit = oc.HeadFit(fit_from, head)
        lines = [fit(l) for l in lines]
    short = [False] * len(lines)                                    # (1.2.168: kept pieces under min_length, keep_points)
    if guided:
        order = list(range(len(lines)))
    else:
        deduped = [oc.dedupe(l) for l in lines]
        info["doubled"] = sum(len(a) - len(b) for a, b in zip(lines, deduped))     # (points within 0.1 mm: no step)
        lines = [l for l in deduped if len(l) >= 2]
        if tie is not None:
            least = kw.get("min_length", 0.01)
            ways = {}
            lines = oc.tie_lines(lines, tie, ways)
            own = [sum((q - p).length for p, q in zip(l, l[1:])) for l in lines]
            keep = [i for i, l in enumerate(lines) if len(l) >= 2 and (keep_points or own[i] >= least)]
            if not keep:
                raise ValueError(f"No flow line reaches min_length from {tie.name}")
            info["tie_dropped"] = len(lines) - len(keep)
            short = [own[i] < least for i in keep]
            lines = [lines[i] for i in keep]
            info["tie_turned"] = len(set(ways["turned"]) & set(keep))
            info["tie_unsure"] = len(set(ways["unsure"]) & set(keep))
        else:
            lines = oc.roots_first(lines, head, root_end, tips_at)
            short = [False] * len(lines)
        lacks = [0.] * len(lines)                                   # how far each line's lock runs on past its end
        lengths = None
        if tie is not None and len(lines) > 2:                      # judged and measured by the curves they will be
            skull = oc.hair_head(bpy.context, root)
            if (cap or skull) is None:
                raise ValueError("Set the project's head, or pass cap=, before rooting hair through a tie")
            lengths = oc.tie_lengths(lines, tie, cap or skull, skull, fill=fill, keep_points=keep_points)
        if stubs > 0 and len(lines) > 2:
            free = None
            info["stubs_cut"] = 0
            if tie is None:
                lines, info["stubs_cut"] = oc.cut_turned_back(lines, stubs)     # (tie_lines cut those of hair from a tie)
                # where hair grows: beginnings in the air are judged
                grows = cap or (placement or {}).get("cap") or oc.hair_head(bpy.context, root)
                if grows is not None:
                    free = oc.begins_in_air(lines, grows)
            verdict = oc.judge_ends(lines, stubs, lengths, free)
            lacks = [s for s, v in zip(oc.ends_short(lines, lengths), verdict) if not v]
            short = [s for s, v in zip(short, verdict) if not v]
            lines = [l for l, v in zip(lines, verdict) if not v]
            info["stubs_short"], info["stubs_off"] = verdict.count('short'), verdict.count('off')
            info["stubs_late"] = verdict.count('late')
            info["stubs"] = info["stubs_short"] + info["stubs_off"] + info["stubs_late"]
        else:                                                       # Leave Out Stubs off: measured all the same
            lacks = oc.ends_short(lines, lengths)
        order = oc.order_across(lines)
    flow = get("blender.flow")
    spacing = kw.get("spacing", 0.008)
    sheets = flow.runs(lines, order, spacing, bridge) if walls != "CLOSED" and not guided else [order]
    gap_default = root_gap is None                                  # (through a tie: on the lock, shrunk into the opening)
    if root_gap is None:
        root_gap = 0. if guided else spacing / 4
    if root_gap > 0 and tie is None:
        lines, info["roots_moved"] = list(lines), 0
        for run in sheets:
            spread, moved = oc.spread_roots([lines[i] for i in run], root_gap, walls == "CLOSED")
            for i, line in zip(run, spread):
                lines[i] = line
            info["roots_moved"] += moved
    on_cap = bool(placement and placement.get("root_on_cap"))
    if placement:
        # each sheet by itself: a line its rise takes through the head stays down longer, and the walls beside it too
        # (Root On Cap, 1.2.163: the root on the cap, the length off the head's skin, bridged up from below the
        # hairline)
        lines, placed = list(lines), {"rises": 0, "rises_walls": 0, "rise_max": 0., "moved_max": 0., "through": 0,
                                      "walls_through": 0}
        if placement.get("lead_in"):
            placed["lead_in"] = 0                                   # (Lead In, 1.2.171: lines given a lead)
        if on_cap:                                                  # (the whole group at once: one root row on the rim)
            got, did = _on_cap(lines, runs=sheets, closed=walls == "CLOSED", segs=segs,
                               **{"root_gap": root_gap, **{k: v for k, v in placement.items() if k != "root_on_cap"}})
            lines = got
            placed = {k: v for k, v in did.items() if k != "lines"}
        for run in ([] if on_cap else sheets):
            got, did = place_sheet([lines[i] for i in run], closed=walls == "CLOSED" and len(run) >= 3, segs=segs,
                                   **placement)
            for i, line in zip(run, got):
                lines[i] = line
            for key in placed:
                placed[key] = max(placed[key], did[key]) if key.endswith("_max") else placed[key] + did[key]
        if placement.get("clear_head", True) or on_cap:
            info.update(placed)
        if root_gap > 0 and tie is None:                            # roots it brought together: apart again, on the cap
            under = _under(placement.get("cap"))
            info["roots_moved_placed"] = 0
            for run in sheets:
                spread, moved = oc.spread_placed([lines[i] for i in run], root_gap, under, walls == "CLOSED")
                if moved and on_cap:                                # (a root moved along the cap: its line still off the skin)
                    spread = _keep_off(spread, placement.get("off_skin", 0.001), placement.get("rise", 0.))
                for i, line in zip(run, spread):
                    lines[i] = line
                info["roots_moved_placed"] += moved
    if tie is not None:
        skull = oc.hair_head(bpy.context, root)                     # (a project that keeps only a copy of its head: the panel's)
        surface = cap or skull
        if surface is None:
            raise ValueError("Set the project's head, or pass cap=, before rooting hair through a tie")
        ways = {}
        if keep_points and guided:                                  # (guides are not deduped above)
            deduped = [oc.dedupe(l) for l in lines]
            info["doubled"] = sum(len(a) - len(b) for a, b in zip(lines, deduped))
            lines = deduped
        traced = [len(l) for l in lines]
        routed = oc.through_tie(lines, tie, surface, fill, head=skull, report=ways, gap=root_gap, rows=sheets,
                                closed=walls == "CLOSED", gap_on_lock=gap_default, keep_points=keep_points)
        if keep_points:                                             # (the way merged, every traced point as it is)
            lines = [oc.dedupe_ahead(l, n) for l, n in zip(routed, traced)]
        else:
            lines = [oc.dedupe(l) for l in routed]
        made = [i for run in sheets for i in run]                   # the curves in the order they are made
        info["tie_roots_moved"] = len(ways["apart"])
        info["tie_relayed"] = len(ways["relayed"])
        info["tie_section"] = (round(ways["section"], 4), round(ways["last"], 4))
        near = [(lines[run[k]][0] - lines[run[(k + 1) % len(run)]][0]).length for run in sheets
                for k in range(len(run) if walls == "CLOSED" and len(run) >= 3 else len(run) - 1)]
        info["tie_root_gap"] = round(min(near), 5) if near else None
        info["tie_kinks"] = [n for n, i in enumerate(made) if i in ways["kinks"]]
        info["tie_eased"] = [n for n, i in enumerate(made) if i in ways["eased"]]
        info["tie_straight"] = [n for n, i in enumerate(made) if i in ways["straight"]]
        info["tie_hooks"] = [n for n, i in enumerate(made) if i in ways["hooks"]]
        info["tie_hooks_kept"] = [n for n, i in enumerate(made) if i in ways["hooks_kept"]]
        info["tie_opening"] = [n for n, i in enumerate(made) if i in ways["opening"]]
        info["tie_band"] = [n for n, i in enumerate(made) if i in ways["band"]]
        info["tie_short"] = [n for n, i in enumerate(made) if short[i]] if len(short) == len(lines) else []
        info["tie_points_dropped"] = sum(k for _i, k in ways["dropped"])
    make_walls = globals()["walls"]                                 # `walls` here is the argument
    ids, nwalls = [], 0
    with batch():
        g = group(name, loop_step=loop_step)
        for run in sheets:
            cs = [curve(g, lines[i]) for i in run]
            ids += cs
            if walls and len(cs) >= 2:                              # two curves can't close: one wall, a ribbon
                nwalls += len(make_walls(cs, closed=walls == "CLOSED" and len(cs) >= 3, segs=segs, bulge=bulge))
    info.update(group=g, curves=ids, walls=nwalls, sheets=[len(r) for r in sheets])
    if not guided:                                                  # (the curves in the order they are made)
        info["ends_short"] = [(n, round(lacks[i], 3)) for n, i in enumerate(i for run in sheets for i in run)
                              if lacks[i] > oc.ENDS_SHORT]
    return info


def rest(groups, body=None, *, clearance=0.005, stack=0.6, step=0.01, push=0.04):
    """Rest On Body from code: the curves of `groups` (ids or names, sub-groups included) brought to rest on `body`
    where they run into it. A lock traced off a reference with lower shoulders ends inside this head's, and long
    hair drawn straight down goes through them.
    Hair that only dips into the body (a curled end that meets a shoulder) is pushed out of it, the way the skin
    faces where it went in, and keeps its shape: the hair next to it bends along, and the curve stays as long as
    it was. A point is pushed when it has to move no further than `push` (0: nothing is pushed); a lock that ends
    deeper in the body goes out that far, and what is still in the body is laid from there.
    Hair that meets the skin end-on (drawn straight down through a shoulder) is not pushed but laid: it comes to
    rest on the skin where it meets it and runs on along it, `clearance` off, as long as it was (the way its own
    end leads, else downhill). Past the body it hangs on as it was drawn. Laid curves are taken together, and
    where they lie down they pile up, keeping `stack` of the lock's thickness (a curve lands on the curves that
    pass under it; 0 puts every curve on the skin, a sheet): give the groups of one lock that lies down on a
    shoulder in ONE call. Curves that are only pushed don't depend on each other.
    body: a mesh with the shoulders; default the project's head (or the one in Hair from Shapes' Head field). A
    cut bust has no body under its open edge, and hair past a shoulder's end can turn in under it: pass
    body=collision_proxy(), the bust continued to the floor. Hair is in the body only where it got there
    through the skin, or is under it from its root on, as through_head() and report() judge it (1.2.127): on a
    body with an open edge, hair that only hangs past the edge, behind the faces there, is not moved, and no wall
    is lifted for it. Hair that goes in through the skin and runs on down past a cut has not come out: it is
    taken out of the skin it went in through. Rest on the proxy first and then on the bust, then check against
    both (through_head(groups, head=proxy), through_head(groups)). From where a curve first meets the body it gets an
    anchor every `step` (0: none added), so a curve drawn with few anchors can follow the skin. A span of any
    length gets three anchors when the curve dips into the body within it (1.2.118): the sampled curve runs into
    the body there, nearer the skin or deeper under it than both of the span's anchors by more than a quarter of
    the clearance; the spans next to it get three too. A dip under the skin near a root is only followed when it
    is deeper than `clearance` (hair no deeper than that lies on the head from its root, and stays): pass a
    clearance smaller than through_head()'s "deepest" for it. Roots, and hair that lies on the head from its
    root, stay. Convert the groups afterwards (again, if they were converted).
    Then the walls between the curves taken are brought out of `body` (1.2.117). Curves that each stand clear of
    the skin can have the wall between them run through it: the wall is drawn straight from one curve to the other
    (and bows by its bulge), so two curves that lie apart on skin that curves between them, or either side of a
    corner of the body, have it between them. Where such a wall hangs and then runs under the skin, as
    through_head(head=body) judges it, its two curves are lifted off the skin together, by how deep the wall is
    and a fifth of the clearance, the hair either side along them bending along and each curve as long as it was.
    No anchor is lifted further than `push` for it. Where a lift would take one of the wall's curves into skin or
    nearer it than it may lie, the two curves lie either side of something thin (an ear's flap, a collar, a strap):
    one of them is then brought over to the side the other is on (1.2.121, ops_curves._walls_out). Where the
    straight line between the two goes through skin, the curve is set 1.15 x clearance off the skin on the other
    curve's side, the hair above and below along it moving along, and it stays as long as it was. That is done
    only when it is sound: no moved anchor in skin or nearer it than hair may lie, no step of the curve in through
    skin, no anchor further than `push` in all. Of the two curves the one that can is brought, of two that can the
    one with less far to go; the next wall then wants the next curve over, until the lock passes the thin part on
    one side. A wall stays as it is when neither curve can be brought over, or when `push` is not enough.
    Returns a report: curves, moved, added (anchors), cut (curves the skin held, shortened), changed (ids), and
    for the walls between the curves taken: walls (looked at), walls_mended (brought out), walls_left (still under
    the skin) with walls_deepest (metres), walls_lift (how far the furthest anchor was moved for a wall, metres),
    walls_root (walls that go into the body on their way up from the root: not moved, see place_sheet()),
    walls_over (the ids of the curves brought over a thin part).
    walls_left 0 and walls_root 0: no wall between these curves runs through `body`. A wall that is left stays
    left when rest() is run again."""
    if not clearance > 0. or not 0. <= stack <= 1. or step < 0. or push < 0.:
        raise ValueError("Use a positive clearance, a stack from 0 to 1, and a step and a push of 0 or more")
    _pkg, get = _mods()
    oc = get("blender.ops_curves")
    root, P = _current()
    if isinstance(groups, (int, str)):
        groups = [groups]
    cs = []
    for gid in [_group_id(P, g) for g in groups]:
        if gid not in P.items or P.items[gid].type != "group":
            raise KeyError(f"no group {gid!r}")
        cs += get("core.groups").curvesIn(P, P.items[gid])
    if body is None:
        body = oc.hair_head(bpy.context, root)
    if body is None or body.type != 'MESH':
        raise ValueError("Set the project's head, or pass the body the hair rests on")
    info = oc.rest_curves(root, P, cs, body, clearance, stack, step, push)
    if info["moved"] or info["added"]:
        # rest_curves resamples the affected curves, including those with extra anchors.
        # row_tables sees the new sample lists and follows shared anchors to linked locks.
        _commit(root, P, full=False)
    return info


def through_head(groups=None, head=None, *, deep=0.0003, root=0.002):
    """Check Through Head from code (1.2.114): which curves, and which walls between them, run through the head.
    Run it on the shapes, before converting: report() can't see this. A stroke rooted in the crease behind an ear
    rises out through the ear (measured from the cap the ear does not exist); Keep Out Of Head then sets every
    strand point inside the ear back onto its skin, so the grown hair has no strand inside the head and lies on
    the ear all the same.
    groups: ids or names, sub-groups included; None: every group that holds curves, each by itself. A line is a
    curve as sampled, or a line along a wall (each inner column of its mesh; with segs=1 the line half way between
    its curves). A stretch counts when it lies under the skin and at its deepest more than `deep` under it (hair
    lying on the skin is not through it); the first `root` of each line lies at the cap and is not judged. World
    units. head: a mesh to check against in place of the project's head.
    Under the skin means got there through the skin, or under it from the root on, as report() counts strands
    (1.2.126). On a mesh with an open edge (a bust cut off under the shoulders, an arm hole) a line that passes the
    edge and hangs behind the faces there is beside the model and is not listed, however deep behind them it lies.
    Hair that hangs under a bust's cut, where the body would be, is found only against a body under it: check
    with head=collision_proxy() as well. A mesh with no open edge is judged as before.
    Returns {group name: {"curves": checked, "walls": checked, "through": [...], "rest": [...]}}. Each entry is
    one stretch: {"curve": id, "index": its place among the group's curves} or {"wall": id, "between": (curve id,
    curve id), "index": (their places), "line": which column}, with "from" and "to" along the line from its root,
    "length", "deepest" and "where" (the deepest point, world), all in metres. "through": the line goes in on its
    way up from its root (the stretch begins in the first half of the line, before the line has been 3 cm from the
    skin): it wants a longer Root Rise, which place_flow() and place_sheet() give it. Rest On Body leaves hair that
    lies on the head from its root as it is. "rest": the others, hair that hangs and then runs into the body (a
    tail drawn through a shoulder): no rise mends that, it is for rest(), which takes the curves out of the body
    and then the walls between them, and reports the walls it could not bring out (walls_left). Such a wall stays
    in "rest" however often rest() is run: its two curves have to be changed. A group is clear when both lists are
    empty."""
    if deep < 0. or root < 0.:
        raise ValueError("Use a depth and a root length of 0 or more")
    _pkg, get = _mods()
    oc, G = get("blender.ops_curves"), get("core.groups")
    project_root, P = _current()
    if groups is None:
        ids = [g.id for g in P.groups() if any(P.items[i].type == "curve" for i in g.children if i in P.items)]
        inside = lambda g: [P.items[i] for i in g.children if i in P.items and P.items[i].type == "curve"]   # noqa: E731
    else:
        if isinstance(groups, (int, str)):
            groups = [groups]
        ids = [_group_id(P, g) for g in groups]
        inside = lambda g: G.curvesIn(P, g)                         # noqa: E731
    out = {}
    for gid in ids:
        if gid not in P.items or P.items[gid].type != "group":
            raise KeyError(f"no group {gid!r}")
        cs = inside(P.items[gid])
        info = oc.through_head(project_root, P, cs, head, deep, root)
        place = {c.id: i for i, c in enumerate(cs)}
        for entry in info["through"] + info["rest"]:
            entry["index"] = place[entry["curve"]] if "curve" in entry else tuple(place[i] for i in entry["between"])
        out[P.items[gid].name] = info
    return out


def collision_proxy(head=None, *, angle=5., floor=0.):
    """Make Collision Proxy from code: a stand-in for the whole body, to give rest() as body. A copy of `head` as a
    mesh object of its own named "<head> Collision Proxy" (the head is not changed): seams welded, faces within
    `angle` degrees of each other made one (Decimate's Planar: fewer faces, the same silhouette; 0 keeps every face),
    and its open bottom edge (of several openings the one that reaches lowest) continued straight down to the
    floor, world height `floor`. Hair past the end of a cut bust's shoulder then hangs beside the body instead of
    turning in under the bust. It is shown as wire and left out of renders, and it is an ordinary mesh: edit it
    (wider for the arms, a chest) and hair rests on what it is then. head: default the project's head (or the one
    in Hair from Shapes' Head field). Returns the object."""
    import math
    if not 0. <= angle <= 30.:
        raise ValueError("Use an angle from 0 to 30 degrees")
    _pkg, get = _mods()
    oc = get("blender.ops_curves")
    if head is None:
        head = oc.hair_head(bpy.context, _current()[0])
    if getattr(head, "type", None) != 'MESH':
        raise ValueError("Set the project's head, or pass the head to copy")
    return oc.collision_proxy(bpy.context, head, math.radians(angle), floor)


def group(name, parent=None, *, loop_step=None):
    """A group (converts to one mesh; ticked for conversion). parent: id or name for a sub-group. loop_step:
    override Loop Step for only this group, in world units. Returns its id."""
    _pkg, get = _mods()
    root, P = _current()
    if isinstance(parent, str):
        parent = _group_id(P, parent)
    groups = get("core.groups")
    if loop_step is not None:
        scale = root.matrix_world.to_scale()
        if not loop_step > 0 or min(scale) <= 0 or max(scale) > min(scale) * 1.00001:
            raise ValueError("Use a positive loop step and a uniform, nonzero project scale")
    g = groups.createGroup(P, parent, name)
    if loop_step is not None:
        groups.setGroupConv(P, g, "step", loop_step / scale.x)
    _commit(root, P, full=False)
    return g.id


def _group_id(P, g):
    if g is None or isinstance(g, int):                             # (None: the root level, in no group)
        return g
    for it in P.items.values():
        if it.type == "group" and it.name == g:
            return it.id
    raise KeyError(f"no group {g!r}")


def curve(grp, points, round=None, smoothing=None):
    """A curve through world `points`, root first, in group `grp` (id or name; None: in no group, as the tool draws
    with nothing selected), with the look new curves get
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
    _commit(root, P, full=False)
    return c.id


def revise(curves, expected=None, group=None):
    """Curves that are there already take new paths in place: {curve id or name: world points, root first}. To move
    where strokes start, or to put a new trace into a curve, without making its group again: the curve keeps its id,
    name, group, settings (Roundness, Smoothing, painted weights), its walls keep theirs, and after convert() of its
    groups the same mesh objects are refilled and the hair grown on them follows. Nothing is grown again.

    Each path is the whole curve, not the changed stretch, and every point of it becomes an anchor: none is left
    out, moved or put on the scalp. It may have more or fewer points than before. A point that stays where one was
    keeps that anchor; the others are new anchors with new ids.

    expected: the paths you believe the curves have now ({the same curves: world points}), read before you traced.
    When one was edited since, the call is refused.
    group: look the names up in this group (id or name) and refuse a curve outside it.

    Everything is checked first and one problem refuses the whole call with no curve changed. A curve is refused when
    a new path would lose something or move another curve: points placed by a crown, disc, X junction or widths; a
    weld; an end of another curve attached to it; and an attached end, a handle set by hand or a Smoothness of its
    own on a point that is not in the new path.

    Returns {curve id: the world points it had}: revise(that) puts the curves back, and it fits as `expected` too.
    Saved once, so one bpy.ops.ed.undo_push() after it is one undo step; inside batch() it is saved with the rest.
        old = st.revise({c: new[c] for c in ids}, expected=read)
        st.convert(["Side"])"""
    _pkg, get = _mods()
    coords, V3, R = get("blender.coords"), get("core.vec3").V3, get("core.revise")
    root, P = _current()
    inside = None
    if group is not None:
        gid = _group_id(P, group)
        if gid not in P.items or P.items[gid].type != "group":
            raise KeyError(f"no group {group!r}")
        inside = {c.id for c in get("core.groups").curvesIn(P, P.items[gid])}
    mw = root.matrix_world
    inv = mw.inverted()

    def paths(given):
        out = {}
        for key, points in given.items():
            c = _curve(P, key, inside)
            if c.id in out:
                raise ValueError(f"{c.name} ({c.id}) is given twice")
            out[c.id] = [V3(*coords.from_blender(*(inv @ Vector(p)))) for p in points]
        return out
    new = paths(curves)
    was = paths(expected) if expected is not None else None
    if was is not None and set(was) != set(new):
        raise ValueError("expected has to give the same curves as the new paths")
    old = {cid: [mw @ Vector(coords.to_blender(a.pos)) for a in P.items[cid].anchors] for cid in new}
    # (Blender's vectors are single precision: a place read, sent and turned back is off by a few parts in ten million)
    far = max(abs(v) for p in [mw.translation, *(p for ps in old.values() for p in ps)] for v in p)
    tol = 1e-6 * far / min(abs(v) for v in mw.to_scale())
    wrong = []
    for cid, pts in new.items():
        c = P.items[cid]
        edited = R.differs(c, was[cid], tol) if was is not None else ""
        why = [f"edited since: {edited}"] if edited else R.problems(P, c, pts, tol)
        if why:
            wrong.append(f"{c.name} ({cid}): " + ", ".join(why))
    if wrong:
        raise ValueError("Nothing was changed. " + "; ".join(wrong))
    if R.reviseCurves(P, [(P.items[cid], pts) for cid, pts in new.items()], tol):
        _commit(root, P, full=False)
    return old


def _curve(P, key, inside=None):
    """the curve with this id or name (`inside`: the ids it may have)"""
    if isinstance(key, str):
        found = [c for c in P.curves() if c.name == key and (inside is None or c.id in inside)]
        if len(found) > 1:
            raise KeyError(f"{len(found)} curves are named {key!r}: use an id, one of {[c.id for c in found]}")
    else:
        found = [c for c in (P.items.get(key),) if c is not None and c.type == "curve" and (inside is None or c.id in inside)]
    if not found:
        raise KeyError(f"no curve {key!r}" + ("" if inside is None else " in that group"))
    return found[0]


def group_items(items, name=None, with_walls=True):
    """A new group holding `items` (ids of curves, walls or groups; group names too), as Group Selection (Ctrl+G) does:
    made inside the group they all lie in, else at the root level, ticked for conversion. With `with_walls` the walls
    between the given curves and the curves of the given walls go along. Returns the new group's id."""
    _pkg, get = _mods()
    root, P = _current()
    ids = [i if isinstance(i, int) else _group_id(P, i) for i in items]
    g, _moved, msg = get("core.groups").groupItems(P, ids, name, with_walls)
    if g is None or msg:
        raise ValueError(msg or "nothing to group")
    _commit(root, P)
    return g.id


def ungrouped():
    """The ids of the curves, walls and crowns in no group (at the root level): Build Meshes makes no mesh of them.
    Group them with group_items(ungrouped())."""
    _pkg, get = _mods()
    _root, P = _current()
    return get("core.groups").ungroupedIds(P)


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
    _commit(root, P, full=False)
    return [s.id for s in made]


def delete(groups):
    """Delete groups (ids or names) with everything inside them: their curves, walls and sub-groups, their converted
    meshes, their strands sections and the hair grown on them, as Delete Group in the Hair Shapes Outliner does. For
    making a section again from scratch. Not inside batch()."""
    if _batch[0]:
        raise RuntimeError("Delete groups outside batch()")
    root, P = _current()
    _delete(root, P, groups)


def _delete(root, P, groups):
    """delete() on this project (the Hair tab's Delete Section names the project it works on)"""
    _pkg, get = _mods()
    edit = get("core.edit")
    if isinstance(groups, (int, str)):
        groups = [groups]
    for gid in [_group_id(P, g) for g in groups]:
        if gid not in P.items or P.items[gid].type != "group":
            raise KeyError(f"no group {gid!r}")
        edit.deleteItem(P, gid)
    edit.dropOrphanServiceCurves(P)
    get("core.groups").panelsRendered(P, None)
    _commit(root, P)                                                # (its sync_collections takes the sections and the hair)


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
    try:
        # A temporary change of checkboxes affects neither the wall grids nor the row tables. Avoid rebuilding every
        # lock twice just to tick and untick.
        with bpy.context.temp_override(active_object=root, object=root):
            _build_and_confirm(root)
    finally:
        if ticked is not None:
            session = get("blender.session")
            P = session.get_project(root)
            restore = [i for i in ticked if i in P.items]
            if P.settings.convChecked != restore:
                P.settings.convChecked[:] = restore
                session.save_project(root, P)
    return [o for o in bpy.data.objects if o.get("hairmesh_type") == "mesh" and o.get("hairmesh_root") == root.name]


def _build_and_confirm(root):
    """Build Meshes, then Confirm (the operators hairmesh.convert and hairmesh.confirm_conversion), in one pass: the
    same steps on the model in the same order, and the mesh objects made once, as confirmed meshes (1.2.170).
    Run as two operators from here, Blender evaluated the scene before and after each of them, and the orange preview
    the first one made was set unselectable, recoloured and its material removed by the second. In Blender 5.3.1 an
    object's hide flags, set to any value, and the removal of any datablock mark every collection changed, so every
    hair object of the file, each reading its section's collection, was evaluated again three times for one section's
    Grow Hair. Raises RuntimeError where the operators were cancelled."""
    _pkg, get = _mods()
    session, meshes, live = get("blender.session"), get("blender.meshes"), get("blender.live")
    owner, convert_op = get("blender.owner"), get("blender.convert_op")
    CONV, CR = get("core.conversion"), get("core.crown")
    context = bpy.context
    if not owner.visible(context):                                  # (the operators' poll)
        raise RuntimeError("Convert: Hair Shapes is filtered out of this workspace (Filter Add-ons)")
    P = session.get_project(root)
    why = convert_op.nothing_to_convert(P)
    if why:
        raise RuntimeError(f"Convert: {why}")
    reuse, _stats = meshes.reuser(root, P)                          # (convert: before startConversion cancels a pending one)
    steps = CONV.startConversionSteps(P, lambda: meshes.tables(root, P), CR.crownData, reuse, replace=True)
    while True:
        try:
            next(steps)
        except StopIteration as e:
            msg = e.value
            break
    if msg:
        session.forget_model(root.name)
        raise RuntimeError(f"Convert: {msg}")
    made = [P.items[i] for i in P.conv["entries"]]
    meshes.remember(root, P, made)
    session.save_project(root, P)
    meshes.just_built(root, P, made)
    pairs = CONV.adoptions(P)                                       # (confirm: before Confirm forgets what each replaces)
    CONV.confirmConversion(P)
    meshes.adopt(context, root, P, pairs)                           # (the user's object of a replaced mesh stays, refilled)
    session.save_project(root, P)
    live.update(context, root)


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
            # (1.2.158) the material of the group's hair when it has one: kept strands with strays added later
            hs.strays(f"Strays {gname}", collection=coll.name, material=hs.hair_material_of(ob) or material,
                      parent=parent, cap=cap, **kw)
    return out
