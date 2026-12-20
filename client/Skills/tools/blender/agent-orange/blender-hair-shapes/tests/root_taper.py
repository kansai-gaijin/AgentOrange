# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender --factory-startup -b --offline-mode -t 1 --python-exit-code 1 -P tests/root_taper.py.

A feathered start for an exposed hairline (1.2.172): Root Taper's Root and Variation in Grow Hair, and Stagger.

Made-up hair: straight locks hanging from z = 0, no children, no frizz or noise, so every strand's radii can be read
off the evaluated curves and compared point for point.

1. Stagger 0 gives the radii of the 1.2.171 group exactly (a copy of its builder is kept below), at Variation 0 and
   0.6. Length 0 with a stagger changes nothing.
2. Stagger, measured: each strand keeps Root width for its own distance, then eases to full; the starts spread over
   the stagger (most strands full at 1.6 x it, few at the taper's length alone). Positions, strand and point counts,
   lengths and the tips' radii are exactly those of the hair without a taper.
3. Short hair: the stagger is at most Stagger Limit (a quarter) of each strand's own length.
4. Older groups: hair grown before 1.2.172 keeps its "HS Root Taper" (no hs_version) untouched, name, nodes, links and
   settings, when new hair is grown and when taper_roots() is called without a stagger. A stagger moves only that
   hair's modifier to the current group (HS Root Taper.001), its Length, Root, Variation and Seed kept. A third hair
   reuses .001. The Hair Settings rows read Stagger only where the group has it.
5. root_taper_points(): a taper with no point inside it on most strands gets a hint naming Points or Root taper; a
   taper with points inside it gets none.
6. Grow Hair passes Root radius, Taper variation and Root stagger to the modifier, grows no Root Taper at 0 as before,
   shows the three settings in its redo panel only while Root taper is on, and warns (changing nothing) when the
   taper has no point inside it.

Every check is run and the failures listed together at the end."""
import importlib
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
hs = addon.hs
grow = importlib.import_module("scripts.grow")

FAILS = []
PLAIN = dict(guides=4, trim=0, noise=0, frizz=0, children=0, clump=0, strand_radius=.00006, fade=.2)


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


def older_group(name=hs.ROOT_TAPER):
    """HS Root Taper as 1.2.90 to 1.2.171 built it (no hs_version, no Stagger)"""
    _in, _out = hs._in, hs._out
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.is_modifier = True
    io = ng.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for nm, default, subtype, desc in (
        ("Length", 0.005, "DISTANCE", "Distance from the root to full width. Zero leaves the profile unchanged"),
        ("Root", 0.1, "FACTOR", "Fraction of the strand radius at the root"),
        ("Variation", 0.5, "FACTOR", "Shorten the taper by up to this share, independently per strand"),
    ):
        socket = io.new_socket(nm, in_out="INPUT", socket_type="NodeSocketFloat")
        socket.default_value, socket.min_value, socket.max_value = default, 0., 1.
        socket.subtype, socket.description = subtype, desc
    io.new_socket("Seed", in_out="INPUT", socket_type="NodeSocketInt")
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")
    rnd = N("FunctionNodeRandomValue")
    rnd.data_type = "FLOAT"
    L(_out(N("GeometryNodeCurveOfPoint"), "Curve Index"), _in(rnd, "ID"))
    L(_out(gin, "Seed"), _in(rnd, "Seed"))
    L(_out(gin, "Variation"), _in(rnd, "Max"))
    share = N("ShaderNodeMath")
    share.operation = "SUBTRACT"
    share.inputs[0].default_value = 1.
    L(_out(rnd, "Value"), share.inputs[1])
    length = N("ShaderNodeMath")
    length.operation = "MULTIPLY"
    L(share.outputs[0], length.inputs[0])
    L(_out(gin, "Length"), length.inputs[1])
    along = _out(N("GeometryNodeSplineParameter"), "Length")
    ease = N("ShaderNodeMapRange")
    ease.data_type, ease.interpolation_type, ease.clamp = "FLOAT", "SMOOTHSTEP", True
    L(along, _in(ease, "Value"))
    L(length.outputs[0], _in(ease, "From Max"))
    L(_out(gin, "Root"), _in(ease, "To Min"))
    _in(ease, "To Max").default_value = 1.
    mul = N("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    L(N("GeometryNodeInputRadius").outputs[0], mul.inputs[0])
    L(_out(ease, "Result"), mul.inputs[1])
    sel = N("ShaderNodeMath")
    sel.operation = "LESS_THAN"
    L(along, sel.inputs[0])
    L(length.outputs[0], sel.inputs[1])
    setr = N("GeometryNodeSetCurveRadius")
    L(_out(gin, "Geometry"), _in(setr, "Curve"))
    L(sel.outputs[0], _in(setr, "Selection"))
    L(mul.outputs[0], _in(setr, "Radius"))
    L(setr.outputs[0], gout.inputs[0])
    return ng


def tree_print(ng):
    items = [(i.item_type, getattr(i, "name", ""), getattr(i, "in_out", ""), getattr(i, "socket_type", ""),
              repr(getattr(i, "default_value", None))) for i in ng.interface.items_tree]
    nodes = sorted((n.name, n.bl_idname, tuple(repr(getattr(s, "default_value", None)) for s in n.inputs))
                   for n in ng.nodes)
    links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier)
                   for l in ng.links)
    return (ng.name, ng.get("hs_version"), tuple(items), tuple(nodes), tuple(links))


def values(md):
    return {i.name: hs._held_value(md, i.name) for i in md.node_group.interface.items_tree
            if getattr(i, "in_out", "") == "INPUT" and i.socket_type != "NodeSocketGeometry"}


def strands(ob):
    """(positions (m x 3), radii (m), curve offsets (n + 1)) as Blender evaluates ob now"""
    cv = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    n, m = len(cv.curves), len(cv.points)
    offs = np.zeros(n + 1, dtype=np.int32)
    cv.curve_offset_data.foreach_get("value", offs)
    pos = np.zeros(m * 3, dtype=np.float32)
    cv.attributes["position"].data.foreach_get("vector", pos)
    rad = np.zeros(m, dtype=np.float32)
    cv.attributes["radius"].data.foreach_get("value", rad)
    return pos.reshape(-1, 3), rad, offs


def ratio_of(rad, full):
    """each point's radius as a share of its radius without the taper (1 where both are 0, at a faded tip)"""
    return np.where(full > 0, rad / np.where(full > 0, full, 1), np.where(rad == full, 1., 0.))


def per_strand(pos, offs):
    """each point's distance along its strand from its root"""
    along = np.zeros(len(pos))
    for a, b in zip(offs[:-1], offs[1:]):
        steps = np.linalg.norm(np.diff(pos[a:b].astype(np.float64), axis=0), axis=1)
        along[a + 1:b] = np.cumsum(steps)
    return along


def fresh_lock(name, length, collection):
    """a straight lock `length` long hanging from z = 0, in its own collection"""
    if collection not in bpy.data.collections:
        bpy.context.scene.collection.children.link(bpy.data.collections.new(collection))
    return hs.lock(name, [(0, 0, 0), (0, .002, -length / 2), (0, 0, -length)], radii=(.006, .004), collection=collection)


def test_same_as_before():
    print("1. Stagger 0 is the 1.2.171 taper")
    fresh_lock("Lock A", .1, "Locks A")
    ob = hs.hair("Same", "Locks A", points=41, root_taper=.009, **PLAIN)
    md = ob.modifiers["Root Taper"]
    new = md.node_group
    check(new.get("hs_version") == hs.ROOT_TAPER_VERSION and hs._has_input(new, "Stagger"),
          f"new hair gets the current group ({new.name}, version {new.get('hs_version')})")
    old = older_group("HS Root Taper old copy")
    for variation in (0., .6):
        for seed in (0, 3):
            hs.taper_roots(ob, .009, root=.2, variation=variation, seed=seed)
            md.node_group = old
            hs.taper_roots(ob, .009, root=.2, variation=variation, seed=seed)
            p0, r0, o0 = strands(ob)
            md.node_group = new
            hs.taper_roots(ob, .009, root=.2, variation=variation, seed=seed, stagger=0.)
            p1, r1, o1 = strands(ob)
            check(np.array_equal(r0, r1) and np.array_equal(p0, p1) and np.array_equal(o0, o1),
                  f"variation {variation}, seed {seed}: radii identical to 1.2.171's group "
                  f"(largest difference {float(np.abs(r0 - r1).max()):.3g} m)")
    md.show_viewport = False
    p_off, r_off, _ = strands(ob)
    md.show_viewport = True
    hs.taper_roots(ob, 0., stagger=.01)
    _p, r_zero, _o = strands(ob)
    check(np.array_equal(r_zero, r_off), "Length 0 with Stagger 10 mm leaves every radius as it is")
    bpy.data.node_groups.remove(old)
    return ob


def test_stagger():
    print("2. Stagger, measured")
    fresh_lock("Lock B", .1, "Locks B")
    ob = hs.hair("Stagger", "Locks B", points=201, root_taper=.004, guides=40, trim=0, noise=0, frizz=0, children=0,
                 clump=0, strand_radius=.00006, fade=.2)
    md = ob.modifiers["Root Taper"]
    md.show_viewport = False
    p_off, r_off, o_off = strands(ob)
    md.show_viewport = True
    L, S, root = .004, .012, .1
    hs.taper_roots(ob, L, root=root, variation=0., stagger=S)
    pos, rad, offs = strands(ob)
    along = per_strand(pos, offs)
    n = len(offs) - 1
    check(np.array_equal(pos, p_off) and np.array_equal(offs, o_off),
          f"{n} strands: every point where it was, every strand as long, as many points")
    ratio = ratio_of(rad, r_off)
    starts, ends, bad = [], [], []
    for c, (a, b) in enumerate(zip(offs[:-1], offs[1:])):
        q, d = ratio[a:b], along[a:b]
        thin = np.nonzero(np.abs(q - root) < 1e-5)[0]
        full = np.nonzero(np.abs(q - 1.) < 1e-6)[0]
        start = d[thin.max()] if len(thin) else -1.            # the last point still at Root width
        end = d[full.min()] if len(full) else 99.             # the first point at full width
        starts.append(start)
        ends.append(end)
        if abs(q[0] - root) > 1e-5 or np.any(np.diff(q[: full.min() + 1 if len(full) else None]) < -1e-6):
            bad.append(c)
        if len(full) and not np.allclose(q[full.min():], 1., atol=1e-6):
            bad.append(c)
    starts, ends = np.array(starts), np.array(ends)
    step = float(np.median(np.diff(along[offs[0]:offs[1]])))
    print(f"     {n} strands, points {step * 1000:.2f} mm apart; last Root-width point from {starts.min() * 1000:.2f} "
          f"to {starts.max() * 1000:.2f} mm, first full-width point from {ends.min() * 1000:.2f} to "
          f"{ends.max() * 1000:.2f} mm")
    check(not bad, f"each strand starts at Root width, never thins on its way up, and stays full past its taper {bad}")
    check(starts.min() >= 0 and starts.max() <= S + step, "nothing stays at Root width past the stagger")
    check(np.all(ends <= starts + L + 2 * step), "every strand is full within the taper's length of its start")
    check(starts.max() - starts.min() > .6 * S, "the starts spread over the stagger "
          f"({(starts.max() - starts.min()) * 1000:.1f} of {S * 1000:.0f} mm)")
    check(len(np.unique(np.round(starts / step))) > n // 3, "the strands start at many different places")
    for d in (L + step, (L + S) / 2, 1.6 * S):
        share = float(np.mean(ends <= d))
        print(f"     full width at {d * 1000:.1f} mm from the root: {share:.0%} of the strands")
    check(np.mean(ends <= L + step) < .3 and np.mean(ends <= 1.6 * S) == 1., "the edge feathers in: few strands "
          "full at the taper's length, all at 1.6 x the stagger")
    tips = np.array([b - 1 for b in offs[1:]])
    check(np.array_equal(rad[tips], r_off[tips]) and np.array_equal(rad[tips - 10], r_off[tips - 10]),
          "the tips' radii (the Tip Fade) are untouched")
    other = ob.modifiers["Root Taper"]
    hs.taper_roots(ob, L, root=root, variation=0., stagger=S, seed=5)
    _p, rad5, _o = strands(ob)
    check(not np.array_equal(rad5, rad) and other.node_group == md.node_group, "another Seed staggers otherwise")
    return ob


def test_short():
    print("3. Short hair")
    fresh_lock("Lock C", .012, "Locks C")
    ob = hs.hair("Short", "Locks C", points=49, root_taper=.002, guides=30, trim=0, noise=0, frizz=0, children=0,
                 clump=0, strand_radius=.00006, fade=0.)
    md = ob.modifiers["Root Taper"]
    md.show_viewport = False
    p_off, r_off, o_off = strands(ob)
    md.show_viewport = True
    hs.taper_roots(ob, .002, root=.1, variation=0., stagger=.02)
    pos, rad, offs = strands(ob)
    along = per_strand(pos, offs)
    ratio = ratio_of(rad, r_off)
    lens, worst = [], 0.
    for a, b in zip(offs[:-1], offs[1:]):
        lens.append(along[b - 1])
        thin = np.nonzero(np.abs(ratio[a:b] - .1) < 1e-5)[0]
        worst = max(worst, along[a + thin.max()] / along[b - 1])
    print(f"     strands {min(lens) * 1000:.1f} to {max(lens) * 1000:.1f} mm long; Root width reaches at most "
          f"{worst:.0%} of a strand's length with a 20 mm stagger")
    check(np.array_equal(pos, p_off) and np.array_equal(offs, o_off), "short strands keep every point and length")
    check(worst <= hs.STAGGER_LIMIT + .03, f"the stagger takes at most a quarter of a short strand ({worst:.0%})")
    full = np.mean([np.mean(np.abs(ratio[a:b] - 1.) < 1e-6) for a, b in zip(offs[:-1], offs[1:])])
    check(full > .5, f"most of each short strand is full width ({full:.0%} of points on average)")
    hs.taper_roots(ob, None, None, None, None, stagger=.02, stagger_limit=.5)
    _p, rad2, _o = strands(ob)
    check(not np.array_equal(rad2, rad), "Stagger Limit 0.5 lets the stagger reach further")


def test_older_groups():
    print("4. Older groups")
    for o in [o for o in bpy.data.objects if o.type == "CURVES"]:
        bpy.data.objects.remove(o)
    for ng in [g for g in bpy.data.node_groups if g.name.startswith(hs.ROOT_TAPER)]:
        bpy.data.node_groups.remove(ng)
    old = older_group()
    fresh_lock("Lock D", .1, "Locks D")
    a = hs.hair("Old groom", "Locks D", points=41, **PLAIN)
    md = a.modifiers.new("Root Taper", "NODES")
    md.node_group = old
    hs._set_inputs(md, {"Length": .006, "Root": .2, "Variation": .3, "Seed": 4})
    before, vals, radii = tree_print(old), values(md), strands(a)[1]
    b = hs.hair("New groom", "Locks D", points=41, root_taper=.005, root_radius=.05, root_variation=.25,
                root_stagger=.003, **PLAIN)
    nb = b.modifiers["Root Taper"].node_group
    check(nb != old and nb.name == hs.ROOT_TAPER + ".001" and nb.get("hs_version") == hs.ROOT_TAPER_VERSION,
          f"new hair gets {nb.name}, version {nb.get('hs_version')}")
    check(all(abs(values(b.modifiers["Root Taper"])[k] - v) < 1e-7 for k, v in
              {"Length": .005, "Root": .05, "Variation": .25, "Stagger": .003,
               "Stagger Limit": hs.STAGGER_LIMIT}.items()),
          f"hair()'s root_radius, root_variation and root_stagger reach it {values(b.modifiers['Root Taper'])}")
    check(tree_print(old) == before and md.node_group == old and values(md) == vals
          and np.array_equal(strands(a)[1], radii), "the older group and the older hair are untouched")
    hs.taper_roots(a, None, None, None, None)
    hs.taper_roots(a, .007, root=None, variation=None, seed=None, stagger=0.)
    check(md.node_group == old and tree_print(old) == before and abs(values(md)["Length"] - .007) < 1e-7
          and abs(values(md)["Root"] - .2) < 1e-7, "taper_roots() without a stagger keeps the older group")
    hs.taper_roots(a, None, None, None, None, stagger=.004)
    got = values(md)
    check(md.node_group == nb and tree_print(old) == before and abs(got["Length"] - .007) < 1e-7
          and abs(got["Root"] - .2) < 1e-7 and abs(got["Variation"] - .3) < 1e-7 and got["Seed"] == 4
          and abs(got["Stagger"] - .004) < 1e-7, f"a stagger moves only this hair to {nb.name}, its settings kept "
                                                 f"{got}")
    check(old.name == hs.ROOT_TAPER and old.get("hs_version") is None, "the older group keeps its name")
    c = hs.hair("Third groom", "Locks D", points=41, root_taper=.005, **PLAIN)
    check(c.modifiers["Root Taper"].node_group == nb and bpy.data.node_groups.get(hs.ROOT_TAPER + ".002") is None,
          "a third hair reuses it (no .002)")
    check(addon._base(nb) == hs.ROOT_TAPER and "Stagger" in [r[0] for r in addon.SETTINGS[hs.ROOT_TAPER]]
          and hs._has_input(nb, "Stagger") and not hs._has_input(old, "Stagger"),
          "Hair Settings reads .001 as HS Root Taper, and Stagger only where the group has it")
    prop = addon._mm_prop(hs.ROOT_TAPER, "Stagger")
    setattr(c, prop, 6.0)
    check(abs(values(c.modifiers["Root Taper"])["Stagger"] - .006) < 1e-7 and abs(getattr(c, prop) - 6.) < 1e-4,
          "the Hair Settings millimetre slider sets Stagger")


def test_points():
    print("5. Points in the taper")
    fresh_lock("Lock E", .1, "Locks E")
    coarse = hs.hair("Coarse", "Locks E", points=8, root_taper=.005, **PLAIN)
    info = hs.root_taper_points(coarse)
    print(f"     {info}")
    check(info["share"] == 1. and info["inside"] == 0 and info["hint"] and "Points" in info["hint"],
          "8 points on 10 cm with a 5 mm taper: one step on every strand, and a hint naming Points")
    check(info["hint"].startswith("Coarse: Root taper 5 mm") and abs(info["step"] - .1 / 7) < .002,
          f"the hint names the hair, the taper and the spacing: {info['hint']}")
    fine = hs.hair("Fine", "Locks E", points=101, root_taper=.005, **PLAIN)
    info = hs.root_taper_points(fine)
    check(info["share"] == 0. and info["inside"] >= 3 and info["hint"] == "",
          f"101 points: {info['inside']} points inside the taper, no hint")
    check(hs.root_taper_points(hs.hair("None", "Locks E", points=8, **PLAIN)) is None, "no Root Taper: None")
    check(grow.taper_hints([coarse, fine]) == [hs.root_taper_points(coarse)["hint"]], "Grow Hair's hint lines")


class Recorder:
    """a stand-in layout that records the properties drawn"""
    def __init__(self, seen):
        self.seen, self.enabled, self.active = seen, True, True

    def column(self, **_kw):
        return Recorder(self.seen)

    row = column

    def label(self, **_kw):
        pass

    def prop(self, _data, name, **_kw):
        self.seen.append(name)


def test_grow_hair():
    print("6. Grow Hair")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.register() if not hasattr(bpy.types.Scene, "hs_shapes") else None
    centre, head_r = Vector((0., 0., 1.5)), .09
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=head_r, matrix=Matrix.Translation(centre))
    data = bpy.data.meshes.new("Head")
    bm.to_mesh(data)
    bm.free()
    head = bpy.data.objects.new("Head", data)
    bpy.context.scene.collection.objects.link(head)
    vl = bpy.context.view_layer
    vl.update()
    head.select_set(True)
    vl.objects.active = head
    check(bpy.ops.hairmesh.new_project(name="hair", use_head=True) == {"FINISHED"}, "a project")
    project = bpy.data.collections["Hair Shapes: hair"]
    coll = bpy.data.collections.new("Side")
    project.children.link(coll)

    def at(up, around):
        return centre + Vector((math.cos(up) * math.cos(around), math.cos(up) * math.sin(around),
                                math.sin(up))) * (head_r + .003)
    for k, d in enumerate((-.12, .12)):
        hs.lock(f"Side {k}", [at(math.radians(20 - 12 * j), math.pi / 2 + d) for j in range(6)], radii=(.006, .003),
                collection="Side")
    small = dict(guides=3, children=2, strays=False)
    check(bpy.ops.hair_shapes.grow_hair(section="Side", **small) == {"FINISHED"}, "Grow Hair with the defaults")
    check(bpy.data.objects["Hair Side"].modifiers.get("Root Taper") is None, "Root taper 0: no Root Taper, as before")
    check(bpy.ops.hair_shapes.grow_hair(section="Side", root_taper=.006, root_radius=.05, root_variation=.2,
                                        root_stagger=.008, **small) == {"FINISHED"}, "Grow Hair with a stagger")
    ob = bpy.data.objects["Hair Side"]
    got = values(ob.modifiers["Root Taper"])
    want = {"Length": .006, "Root": .05, "Variation": .2, "Stagger": .008, "Stagger Limit": hs.STAGGER_LIMIT}
    check(all(abs(got[k] - v) < 1e-6 for k, v in want.items()), f"its settings reach the modifier {got}")
    check(bpy.ops.hair_shapes.grow_hair(section="Side", root_taper=.006, **small) == {"FINISHED"}
          and abs(values(bpy.data.objects["Hair Side"].modifiers["Root Taper"])["Root"] - .1) < 1e-7
          and abs(values(bpy.data.objects["Hair Side"].modifiers["Root Taper"])["Variation"] - .5) < 1e-7
          and values(bpy.data.objects["Hair Side"].modifiers["Root Taper"])["Stagger"] == 0.,
          "Root taper alone: Root 0.1, Variation 0.5, no stagger, as hair() always gave it")
    check(bpy.ops.hair_shapes.grow_hair(section="Side", root_taper=.005, points=8, **small) == {"FINISHED"}
          and grow.taper_hints([bpy.data.objects["Hair Side"]]), "8 points and a 5 mm taper: grown, with a hint "
          "(the warning above), the settings as given")
    check(bpy.data.objects["Hair Side"].modifiers["Shapes to Hair"] is not None
          and abs(values(bpy.data.objects["Hair Side"].modifiers["Root Taper"])["Length"] - .005) < 1e-7,
          "the hint changes no setting")
    op = type("Op", (), {})()
    for k in grow.HS_OT_grow_hair.__annotations__:
        p = grow.HS_OT_grow_hair.__annotations__[k]
        setattr(op, k, p.keywords.get("default", 0) if hasattr(p, "keywords") else 0)
    op.section, op.look, op.style = "Side", "KEEP", "AUTO"
    seen = []
    op.root_taper = 0.
    grow.draw_operator(Recorder(seen), op, bpy.context)
    check("root_taper" in seen and "root_stagger" not in seen, "redo panel, Root taper 0: no taper settings")
    seen.clear()
    op.root_taper = .006
    grow.draw_operator(Recorder(seen), op, bpy.context)
    i = seen.index("root_taper")
    check(seen[i + 1:i + 4] == ["root_radius", "root_variation", "root_stagger"],
          "redo panel, Root taper on: Root radius, Taper variation and Root stagger under it")


test_same_as_before()
test_stagger()
test_short()
test_older_groups()
test_points()
test_grow_hair()
if FAILS:
    print(f"root_taper: {len(FAILS)} FAILED")
    for f in FAILS:
        print("  - " + f)
    sys.exit(1)
print("root_taper: all passed")
