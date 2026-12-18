# SPDX-License-Identifier: GPL-3.0-or-later
"""Scalp braids: braids that lie on the head and take in new hair as they go: cornrows (flat, 1.2.144), French and
Dutch braids (raised, 1.2.145), as hair_shapes.py's hs.scalp_braid(); around() winds one round a point (a crown).

The person's own curve, drawn over the head where the braid's middle runs (from its start at the hairline to where it
leaves the scalp), is the braid's shape: it stays visible in its own section. From it, in Python, into the section's
"braid" collection (which its hair reads):
  - the weave: braid()'s three strands along the curve laid onto the scalp (the hair cap), lifted off it by Raised
    (0: a cornrow, its plaits half sunk, 0.55 x its width; 1: a French or Dutch braid standing on the scalp), its flat
    face along the scalp's normal, widening from Start Width to Full Width as it takes hair in. Under (Dutch braids and
    cornrows): the side strands cross under the middle, so the plaits stand out on top; Over (French): over it;
  - the pick-ups, one sheet a side (a mesh strip, its root edge creased, as strip()): at every crossing the outer
    strand on that side takes in the hair from the scalp beside the braid, between its edge and the parting line, the
    hair lying flat on the scalp and slanting forward into the braid's edge at that crossing, then on inside it. The
    parting line lies Pick-up Width from the braid's middle, or half-way to the next scalp braid (less half of Parting:
    a thin line of scalp shows between rows; 0: they touch), so two rows never root the same scalp. Every root is on the
    hair cap: a pick-up whose root would land past the cap's rim (the face, the neck, an ear) is left out.
    The braid's own path counts as a neighbour where it comes back beside itself (a spiral's next turn).
Where the curve leaves the cap the pick-ups stop and the braid hangs on along the curve as it is, gathered at its end
into a loose Tail that falls from there. The add-on draws it all again when the curve was changed and is left alone
(out of Edit Mode, no drag), as a bun's covering is (bun_braid: PENDING, SEEN, signature)."""
import math

import bpy
import numpy as np
from mathutils import Vector

try:
    from . import bun_braid as bb
except ImportError:  # imported as a plain script beside hair_shapes.py
    import bun_braid as bb

KIND = "scalp_braid"         # a scalp braid's section and curve (bun_braid.KIND)
DRAWN = "hs_drawn"           # on a scalp braid's curve: the collection its weave and pick-ups go in
PRESETS = (("CORNROW", "Cornrow", "Flat and thin, pressed onto the scalp, the plaits standing out on top"),
           ("FRENCH", "French", "Raised, the side strands crossing over the middle: the braid lies in the hair"),
           ("DUTCH", "Dutch", "Raised, the side strands crossing under the middle: the plaits stand out on top"))
# what a preset sets (only these: the rest stays as you set it)
PRESET_VALUES = {"CORNROW": {"raised": 0.0, "under": True, "width_start": 0.004, "width_full": 0.008, "pickup": 0.012},
                 "FRENCH": {"raised": 1.0, "under": False, "width_start": 0.008, "width_full": 0.016, "pickup": 0.03},
                 "DUTCH": {"raised": 1.0, "under": True, "width_start": 0.008, "width_full": 0.016, "pickup": 0.03}}
DEFAULTS = {"preset": "CORNROW", "width_start": 0.004, "width_full": 0.008, "raised": 0.0, "under": True,
            "pickup": 0.012, "parting": 0.0015, "plait": 5.0, "tail": 0.04, "tail_locks": 3, "seed": 0}
STEP = 0.002        # the curve is read every 2 mm
COLUMN = 0.0025     # a pick-up sheet's roots, along the parting line
ROWS = 8            # each pick-up column: points from its root to its end inside the braid
SINK = 0.001        # a root this far into the scalp


def _note_update(self, _context):
    bb.note(self.id_data)


def _preset_update(self, context):
    for k, v in PRESET_VALUES[self.preset].items():
        if getattr(self, k) != v:
            setattr(self, k, v)
    _note_update(self, context)


def settings_class():
    """The ScalpBraidSettings property group (the add-on registers it as Object.hs_scalp)."""
    from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

    class ScalpBraidSettings(bpy.types.PropertyGroup):
        """A scalp braid's settings: kept on its curve, shown in its panel."""
        preset: EnumProperty(name="Preset", default="CORNROW", items=PRESETS, update=_preset_update,
                             description="Sets Raised, Over / Under, the widths and Pick-up Width for that braid")
        width_start: FloatProperty(name="Start width", default=0.004, min=0.001, unit="LENGTH", precision=4,
                                   update=_note_update,
                                   description="The braid's width where it starts (each strand's swing): it widens as it "
                                               "takes hair in")
        width_full: FloatProperty(name="Full width", default=0.008, min=0.001, unit="LENGTH", precision=4,
                                  update=_note_update, description="Its width at its end")
        raised: FloatProperty(name="Raised", default=0.0, min=0.0, max=1.0, subtype="FACTOR", update=_note_update,
                              description="0: a cornrow, pressed onto the scalp with its plaits half sunk; 1: a French or "
                                          "Dutch braid standing on the scalp, its pick-ups rising to it")
        under: BoolProperty(name="Cross under", default=True, update=_note_update,
                            description="On: the side strands cross under the middle, so the plaits stand out on top "
                                        "(Dutch, cornrows). Off: over it, the braid lying in the hair (French)")
        pickup: FloatProperty(name="Pick-up width", default=0.012, min=0.002, unit="LENGTH", precision=4,
                              update=_note_update,
                              description="How far from the braid's middle it takes hair from (to the parting line); "
                                          "a neighbouring scalp braid nearer than twice this: half-way to it")
        parting: FloatProperty(name="Parting", default=0.0015, min=0.0, unit="LENGTH", precision=4,
                               update=_note_update,
                               description="The thin line of bare scalp between two rows; 0: the rows touch")
        plait: FloatProperty(name="Plait length", default=5.0, min=1.0, max=20.0, update=_note_update,
                             description="Each weave cycle (three plaits a side) along the braid, in its widths")
        tail: FloatProperty(name="Tail", default=0.04, min=0.0, unit="LENGTH", precision=3, update=_note_update,
                            description="Where the curve leaves the scalp: the braid is gathered at the curve's end and "
                                        "loose hair falls this far past it; 0: none")
        tail_locks: IntProperty(name="Tail locks", default=3, min=0, max=12, update=_note_update,
                                description="Thin extra locks in the tail, each its own length, for an uneven tip")
        seed: IntProperty(name="Seed", default=0, min=0, update=_note_update)
    return ScalpBraidSettings


def settings(ob):
    """A scalp braid's settings as a dict (the defaults where the add-on is not registered)."""
    out = dict(DEFAULTS)
    held = getattr(ob, "hs_scalp", None)
    if held is not None:
        for k in out:
            v = getattr(held, k)
            out[k] = round(v, 7) if isinstance(v, float) else v
    return out


def _store(ob, values):
    held = getattr(ob, "hs_scalp", None)
    if held is None:
        return
    if "preset" in values and held.preset != values["preset"]:
        held.preset = values["preset"]  # (sets its values first; those given below win)
    for k, v in values.items():
        if k in DEFAULTS and k != "preset" and getattr(held, k) != v:
            setattr(held, k, v)


def is_scalp_braid(ob):
    return ob is not None and ob.type == "CURVE" and ob.get(bb.KIND) == KIND


def scalp_braid(name, path, cap=None, preset="CORNROW", collection=None, **values):
    """A scalp braid (cornrow, French or Dutch) along `path`: a curve object (it keeps its points and moves into the
    section) or points over the head (a new curve). It is drawn (draw()) at once and again whenever the curve changes.
    cap: the hair cap (default the scene's, else its Head: then hair may root on skin). preset: CORNROW, FRENCH or DUTCH
    sets Raised, Under, the widths and Pick-up Width; values (DEFAULTS' names) then set any of them. The scalp braids
    beside it are drawn again (their partings move to half-way). Returns the curve."""
    coll = bpy.data.collections.get(collection or name)
    if coll is None:
        coll = bpy.data.collections.new(collection or name)
        bb._sections_parent().children.link(coll)
    coll[bb.KIND] = KIND
    if isinstance(path, bpy.types.Object):
        ob = path
        if ob.type != "CURVE":
            raise ValueError(f"{ob.name} is not a curve")
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
    else:
        cu = bpy.data.curves.new(name, "CURVE")
        cu.dimensions = "3D"
        sp = cu.splines.new("POLY")
        sp.points.add(len(path) - 1)
        for p, co in zip(sp.points, path):
            p.co = (*Vector(co), 1.0)
        ob = bpy.data.objects.new(name, cu)
    coll.objects.link(ob)
    ob[bb.KIND] = KIND
    sc = bpy.context.scene
    if cap is None:
        cap = getattr(sc, "hs_cap", None) or getattr(sc, "hs_surface", None)
    if cap is not None:
        ob["hs_scalp_cap"] = cap
    preset = (preset or "CORNROW").upper()
    vals = {**PRESET_VALUES[preset], **values, "preset": preset}
    _store(ob, vals)
    draw(ob, **vals)
    for o in _others(ob):  # the rows beside it now share their partings with it: drawn again at once
        if o.name in bb.PENDING and stale(o):
            draw(o)
    return ob


def drawn_collection(ob, make=True):
    c = ob.get(DRAWN)
    if c is None and make:
        sec = bb._section_of(ob)
        c = bpy.data.collections.new(f"{sec.name} braid")
        sec.children.link(c)
        c.hide_render = False
        ob[DRAWN] = c
    return c


def hair_of(ob):
    c = ob.get(DRAWN)
    return bb._hs().grown_from(c) if c is not None else []


def _stroke(ob):
    """the curve's first spline as points in the world, evenly every STEP (Bezier splines along their handles)"""
    from mathutils import geometry
    sp = ob.data.splines[0]
    mw = ob.matrix_world
    if sp.type == "BEZIER":
        bp = sp.bezier_points
        segs = list(zip(bp, bp[1:]))
        pts = []
        for a, b in segs:
            pts += geometry.interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, 12)[:-1]
        pts.append(bp[-1].co)
    else:
        pts = [Vector(p.co[:3]) for p in sp.points]
    pts = [mw @ Vector(p) for p in pts]
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + (b - a).length)
    n = max(2, int(cum[-1] / STEP) + 1)
    out, j = [], 0
    for k in range(n):
        t = cum[-1] * k / (n - 1)
        while j < len(cum) - 2 and cum[j + 1] < t:
            j += 1
        f = (t - cum[j]) / ((cum[j + 1] - cum[j]) or 1.0)
        out.append(pts[j].lerp(pts[j + 1], f))
    return out


def _cap(ob):
    sc = bpy.context.scene
    cap = ob.get("hs_scalp_cap")
    if cap is None:
        cap = getattr(sc, "hs_cap", None) or getattr(sc, "hs_surface", None)
    return cap if cap is not None and cap.type == "MESH" else None


def _on_scalp(srf, pts, tol):
    """(each point's foot on the scalp and its normal, how many of the first points lie on it: the rest hang past its
    rim). A point lies on it when it is near it and over it (not out past its edge)."""
    hs = bb._hs()
    feet = [hs._onto(srf, p) for p in pts]
    on = 0
    for p, (q, n) in zip(pts, feet):
        d = p - q
        lateral = (d - n * d.dot(n)).length
        if d.length > tol or lateral > 0.0015:
            break
        on += 1
    return feet, on


def _others(ob):
    """the other scalp braids' curves (to share partings with)"""
    return [o for o in bpy.data.objects if o is not ob and is_scalp_braid(o) and len(o.data.splines)]


def _near_paths(ob, pts, reach):
    out = []
    a = np.array([tuple(p) for p in pts])
    for o in _others(ob):
        b = np.array([tuple(p) for p in _stroke(o)])
        if not len(b):
            continue
        d = np.linalg.norm(a[::8, None, :] - b[None, ::8, :], axis=2).min()
        if d < reach:
            out.append((o, b))
    return out


def path_of(ob, st=None):
    """(the braid's path, the number of its points on the scalp, the feet and normals there, the widths along it) for a
    scalp braid's curve: on the scalp, the curve laid onto the cap and lifted by Raised; past its rim, the curve as
    it is."""
    hs = bb._hs()
    st = {**DEFAULTS, **(st or settings(ob))}
    cap = _cap(ob)
    pts = _stroke(ob)
    if cap is None:
        raise ValueError(f"{ob.name}: no hair cap (or Head) to lay the braid on")
    srf = hs._surface(cap)
    w0, w1 = st["width_start"], st["width_full"]
    feet, on = _on_scalp(srf, pts, max(0.012, 3 * w1))
    n = len(pts)
    wid = [w0 + (w1 - w0) * (i / max(n - 1, 1)) ** 0.85 for i in range(n)]
    k = 0.55 + 0.35 * st["raised"]
    path = [feet[i][0] + feet[i][1] * (wid[i] * k) if i < on else pts[i] for i in range(n)]
    return path, on, feet, wid, srf


def _phase(path, wid, turns):
    """braid()'s weave phase at each point of `path` (its widths `wid`): 2 pi turns of it over the whole braid"""
    inv = [1.0 / w for w in wid]
    cum = [0.0]
    for a, b in zip(inv, inv[1:]):
        cum.append(cum[-1] + (a + b) / 2)
    return [2 * math.pi * turns * c / cum[-1] for c in cum]


def _sheet(name, cols, coll):
    """A pick-up sheet: columns of points (root first), neighbours joined by quads, the root edges creased; a gap in
    the columns (None) splits it."""
    import bmesh
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    prev = None
    roots = []
    for col in cols:
        if col is None:
            prev = None
            continue
        vs = [bm.verts.new(p) for p in col]
        if prev is not None:
            for i in range(len(vs) - 1):
                bm.faces.new((prev[i], vs[i], vs[i + 1], prev[i + 1]))
            roots.append((prev[0], vs[0]))
        prev = vs
    bm.verts.index_update()
    pairs = {(a.index, b.index) for a, b in roots}
    bm.to_mesh(me)
    bm.free()
    cr = me.attributes.new("crease_edge", "FLOAT", "EDGE")
    for e in me.edges:
        a, b = e.vertices
        if (a, b) in pairs or (b, a) in pairs:
            cr.data[e.index].value = 1.0
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def draw(ob, depsgraph=None, **values):
    """Draw a scalp braid again from its curve as it is: the weave, a pick-up sheet a side (and past the scalp the
    hanging braid and its tail). values set its settings first. Returns the objects made (its hair, held while this
    runs, grows from them)."""
    hs = bb._hs()
    _store(ob, values)
    held = [m for h in hair_of(ob) for m in h.modifiers[:1] if m.show_viewport]
    for m in held:
        m.show_viewport = False
    try:
        return _draw(hs, ob, {**settings(ob), **values})
    finally:
        for m in held:
            m.show_viewport = True


def _draw(hs, ob, st):
    bb._clear_made(ob)
    coll = drawn_collection(ob)
    path, on, feet, wid, srf = path_of(ob, st)
    cap = _cap(ob)
    w0, w1 = st["width_start"], st["width_full"]
    wm = (w0 + w1) / 2
    length = sum((b - a).length for a, b in zip(path, path[1:]))
    turns = max(2.0, length / (st["plait"] * wm))
    depth = 0.45 if st["under"] else -0.45  # under: the outer strands pass under the middle (see braid())
    up_tree = srf

    def up(p):
        return hs._onto(up_tree, p)[1]
    tail = None
    if on < len(path) and st["tail"] > 0:  # past the scalp: gathered at the curve's end, a loose tail falling on
        d, down = (path[-1] - path[-3]).normalized(), Vector((0.0, 0.0, -1.0))
        tail, q = [path[-1]], path[-1]
        for k in range(1, 9):
            q = q + d.lerp(down, min(1.0, 0.15 * k)).normalized() * (st["tail"] / 8)
            tail.append(q)
    made = hs.braid(f"{ob.name} weave", path, width=(w0, w1), turns=turns, strand_radius=0.40, depth=depth,
                    tail=tail, tail_locks=st["tail_locks"] if tail else 0, resolution=max(96, int(length / 0.002)),
                    collection=coll.name, up=up, seed=st["seed"], root=cap)
    made += _pickups(hs, ob, st, path, on, feet, wid, srf, turns, coll)
    tube = hs.tube_group()
    for o in made:
        o[bb.MADE_FOR] = ob
        o.hide_select = True
        if o.type == "CURVE" and o.modifiers.get("Lock Tube") is None:
            o.modifiers.new("Lock Tube", "NODES").node_group = tube
    bb.SEEN[ob.name] = signature(ob)
    bb.PENDING.discard(ob.name)
    for o in _near_paths(ob, path, 4 * st["pickup"]):  # neighbours share partings: they are looked at again
        bb.note(o[0])
    return made


def _pickups(hs, ob, st, path, on, feet, wid, srf, turns, coll):
    """the two pick-up sheets over the scalp part of the braid (see the module's notes)"""
    if on < 4:
        return []
    th = _phase(path, wid, turns)
    raised = st["raised"]
    full = st["pickup"] * (1 + 0.5 * raised)
    near = _near_paths(ob, path[:on], 2 * full + 0.01)
    others = np.concatenate([b for _o, b in near]) if near else np.zeros((0, 3))
    own = np.array([tuple(feet[j][0]) for j in range(on)])  # its own path, where it comes back beside itself
    sep = 3 * full
    cum = [0.0]
    for a, b in zip(path, path[1:]):
        cum.append(cum[-1] + (b - a).length)
    own_cum = np.array(cum[:on])
    made = []
    for sgn, label in ((1, "left"), (-1, "right")):
        # where a strand reaches this side's edge: its pick-ups (every third of a weave cycle a side)
        edge = math.pi / 2 if sgn > 0 else 3 * math.pi / 2
        crossings = [i for i in range(1, on) if any(
            math.floor((th[i - 1] + 2 * math.pi * k / 3 - edge) / (2 * math.pi)) !=
            math.floor((th[i] + 2 * math.pi * k / 3 - edge) / (2 * math.pi)) for k in range(3))]
        if not crossings:
            continue
        cols = []
        s = 0.0
        last_root = None
        while s <= cum[on - 1]:
            i = min(range(on), key=lambda j: abs(cum[j] - s))
            c = next((c for c in crossings if cum[c] >= s + 0.003), crossings[-1])
            foot, nrm = feet[i]
            tan = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
            side = tan.cross(nrm).normalized() * sgn
            reach = full
            beside = np.concatenate([others, own[np.abs(own_cum - cum[i]) > sep]])
            if len(beside):  # half-way to a neighbouring row on this side (or its own next turn)
                d = beside - np.array(tuple(foot))
                dist = np.linalg.norm(d, axis=1)
                facing = (d @ np.array(tuple(side))) > 0.3 * dist
                if facing.any():
                    reach = min(reach, float(dist[facing].min()) / 2)
            reach -= st["parting"] / 2
            col = None
            if reach > 0.5 * wid[i] + 0.001:
                root, rn = hs._walk(srf, foot, side, reach)
                ok = abs((root - foot).length - reach) < 0.35 * reach  # (a walk stuck at the cap's rim falls short)
                if ok:
                    cfoot, cn = feet[c]
                    ctan = (path[min(c + 1, len(path) - 1)] - path[max(c - 1, 0)]).normalized()
                    cside = ctan.cross(cn).normalized() * sgn
                    edge_pt = cfoot + cside * (0.5 * wid[c])
                    lift = wid[c] * (0.55 + 0.35 * raised)
                    col = [root - rn * SINK]
                    for r in range(1, ROWS):
                        f = r / ROWS
                        q, qn = hs._onto(srf, root.lerp(edge_pt, f))
                        col.append(q + qn * (0.0006 + lift * 0.8 * f ** 3))
                    col.append(path[c] + ctan * (0.3 * wid[c]))  # on inside the strand
                    last_root = root
            if col is None and cols and cols[-1] is not None:
                cols.append(None)
            elif col is not None:
                cols.append(col)
            s += COLUMN
        if sum(c is not None for c in cols) >= 2:
            made.append(_sheet(f"{ob.name} pick-ups {label}", cols, coll))
    return made


def signature(ob):
    """What a scalp braid is drawn from: its curve in the world, its settings, its cap and its neighbours' curves."""
    import hashlib
    h = hashlib.md5()
    try:
        pts = _stroke(ob)
    except (IndexError, AttributeError):
        pts = []
    h.update(np.round(np.array([tuple(p) for p in pts]), 6).tobytes())
    st = settings(ob)
    h.update(repr(sorted(st.items())).encode())
    cap = _cap(ob)
    h.update((cap.name if cap is not None else "").encode())
    if pts:
        for o, b in _near_paths(ob, pts, 4 * st["pickup"]):
            h.update(o.name.encode())
            h.update(np.round(b, 6).tobytes())
    return h.hexdigest()


def stale(ob):
    return bb.SEEN.get(ob.name) != signature(ob)


def braid_rows(cap, starts, ends, name="Cornrow", **values):
    """Rows of scalp braids, one from each start to its end over the scalp (straight on it, points every 5 mm): a quick
    way to lay cornrows from Python. Returns the curves."""
    hs = bb._hs()
    srf = hs._surface(cap)
    out = []
    for k, (a, b) in enumerate(zip(starts, ends)):
        a, b = Vector(a), Vector(b)
        n = max(2, int((b - a).length / 0.005) + 1)
        pts = [hs._onto(srf, a.lerp(b, i / (n - 1)))[0] for i in range(n)]
        out.append(scalp_braid(f"{name}" if k == 0 else f"{name}.{k:03d}", pts, cap=cap, **values))
    return out


def around(name, cap, centre, radius=0.06, turns=1.0, preset="FRENCH", start=0.0, clockwise=False, collection=None,
           **values):
    """A scalp braid wound round a point on the scalp (a crown braid, a halo): a spiral over the scalp round `centre`,
    out to `radius` (measured over the scalp) in `turns` turns, its turns two Pick-up widths apart (1.5 x that when
    raised), so each takes hair in up to half-way to the next. It starts no nearer the centre than one Pick-up width.
    start, clockwise: as hs.scalp_spiral (0 towards the top of the head). Returns its curve, a scalp braid like any."""
    hs = bb._hs()
    preset = (preset or "FRENCH").upper()
    vals = {**DEFAULTS, **PRESET_VALUES[preset], **values}
    full = vals["pickup"] * (1 + 0.5 * vals["raised"])
    r0 = max(radius - 2 * full * turns, full)
    pts = hs.scalp_spiral(cap, centre, r0, radius, turns, start=start, clockwise=clockwise,
                          points_per_turn=max(48, int(2 * math.pi * radius / 0.004)))
    return scalp_braid(name, pts, cap=cap, preset=preset, collection=collection, **values)
