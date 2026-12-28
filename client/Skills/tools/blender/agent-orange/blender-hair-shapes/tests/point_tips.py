# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender --factory-startup -b --offline-mode -t 1 --python-exit-code 1 -P tests/point_tips.py.

Lock tips (1.2.183): point_tips() narrows each lock to one curved tip and carries strands that stop early on its side
on to it.

Made-up hair: a closed wall round a hook that turns 100 degrees, its columns meeting at the tip, and two of them
stopping half way along the inner side, as a trace that ends on the side of a lock makes them.

1. Amount 0 with Carry On 0 is the hair without it, point for point. So is the hair after remove_point_tips(), with
   the same modifiers and settings.
2. On hair with children, clumps, frizz and noise: the tip narrows to a few percent, points farther from the tip than
   Length keep their positions exactly, roots, strand and point counts stay, and the lock keeps its arc.
3. Guides that stop early reach the tip without a corner; every other guide keeps every point; Carry On 0.5 goes half
   way; Carry On 0 leaves them.
4. Two pieces keep two tips, One Tip makes one. A piece's second tip farther than Gather is left alone. Locks drawn
   as curves work too.
5. The two modifiers count as strand-keeping: strand_counts() reads the hair in place and gives the same numbers, and
   bake() gives them too. Their attributes do not reach the evaluated hair.
6. Settings given as None are kept, the modifiers go back to their places, a group from another version is left as it
   is, a modifier of someone else's with the name and hair that is not live are refused with nothing changed.
7. The operator adds and removes them, and Hair Settings has a row for each input.
8. hair() with its default modifiers and a head: the same, with Lock Tips right before Keep Out Of Head.
9. strand_layers() called again on hair with lock tips keeps the map before the layers, at a light share and in full.

Every check is run and the failures listed together at the end."""
import importlib
import math
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
hs = addon.hs

FAILS = []
POINTS = 40
BARE = dict(points=POINTS, trim=0, noise=0, frizz=0, children=0, clump=0, even_roots=False)
FULL = dict(points=POINTS, viewport=1.0, layers=dict(layer1=3, wander1=.004, layer2=2, wander2=.0015),
            clumps=dict(size=.006, factor=.7), trim=.002, thin=dict(amount=.05, bias=1.8, clump_amount=.03),
            frizz=.0008, noise=.0015, fade=.1, root_taper=.003)


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


def strands(ob):
    """each evaluated strand's points, and the evaluated data"""
    cv = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    offs = np.zeros(len(cv.curves) + 1, dtype=np.int32)
    cv.curve_offset_data.foreach_get("value", offs)
    pos = np.zeros(len(cv.points) * 3, dtype=np.float32)
    cv.attributes["position"].data.foreach_get("vector", pos)
    pos = pos.reshape(-1, 3)
    return [pos[a:b].copy() for a, b in zip(offs[:-1], offs[1:])], cv


def same(a, b):
    return len(a) == len(b) and all(np.array_equal(x, y) for x, y in zip(a, b))


def arc(p):
    return np.r_[0., np.cumsum(np.linalg.norm(np.diff(p.astype(float), axis=0), axis=1))]


def resample(p, n):
    a = arc(p)
    s = np.linspace(0, a[-1], n)
    return np.stack([np.interp(s, a, p[:, k]) for k in range(3)], -1)


def off_path(points, path):
    """how far each point lies from the line through `path` (from its segments, not from its samples: those are
    millimetres apart, and a point half way between two is on the path)"""
    a, b, p = path[:-1].astype(float), path[1:].astype(float), points.astype(float)[:, None]
    d = b - a
    t = np.clip(((p - a) * d).sum(2) / np.maximum((d * d).sum(1), 1e-18), 0, 1)
    return np.linalg.norm(p - (a + t[..., None] * d), axis=2).min(1)


def hook(n=60):
    """a course 16 cm long: straight, then a turn of 100 degrees"""
    turn = np.clip((np.linspace(0, 1, n) - .35) / .65, 0, 1) * math.radians(100)
    step = np.stack([np.cos(turn), 0 * turn, np.sin(turn)], -1) * (.16 / (n - 1))
    return np.r_[[[0., 0., 0.]], np.cumsum(step[:-1], axis=0)]


def columns(count=16, short=(), at=.55, shift=(0, 0, 0)):
    """the wall's columns: `count` lines round the hook, 9 mm out in the middle, meeting at its tip; the ones in
    `short` stop at `at` of the way"""
    mid = hook()
    t = np.linspace(0, 1, len(mid))
    wide = .009 * np.minimum(1, .5 + 2 * t) * np.sqrt(np.clip(1 - t, 0, 1))
    tan = np.gradient(mid, axis=0)
    tan /= np.linalg.norm(tan, axis=1)[:, None]
    inner = np.stack([-tan[:, 2], 0 * t, tan[:, 0]], -1)             # towards the hook's inside
    out = []
    for c in range(count):
        a = 2 * math.pi * c / count
        p = mid + wide[:, None] * (math.cos(a) * inner + math.sin(a) * np.array([0, 1, 0]))
        if c in short:
            p = p[:int(len(p) * at)]
        out.append(resample(p, 25) + np.array(shift))
    return out


def wall(name, coll, cols):
    """a closed wall through the columns, rooted on its first ring, as Convert makes them (hs_row, crease)"""
    m, k = len(cols), len(cols[0])
    me = bpy.data.meshes.new(name)
    verts = np.concatenate(cols)
    faces = [(c * k + r, ((c + 1) % m) * k + r, ((c + 1) % m) * k + r + 1, c * k + r + 1)
             for c in range(m) for r in range(k - 1)]
    me.from_pydata([tuple(map(float, v)) for v in verts], [], faces)
    row = me.attributes.new("hs_row", "FLOAT", "POINT")
    row.data.foreach_set("value", np.tile(np.arange(1, k + 1, dtype=np.float32), m))
    crease = me.attributes.new("crease_edge", "FLOAT", "EDGE")
    crease.data.foreach_set("value", [float(all(v % k == 0 for v in e.vertices)) for e in me.edges])
    ob = bpy.data.objects.new(name, me)
    if coll not in bpy.data.collections:
        bpy.context.scene.collection.children.link(bpy.data.collections.new(coll))
    bpy.data.collections[coll].objects.link(ob)
    return ob


def stack(ob):
    return [(m.name, m.node_group.name, m.show_viewport, m.show_render, sorted(hs._layer_inputs(m).items(), key=str))
            for m in ob.modifiers]


def ends(s):
    return np.array([p[-1] for p in s])


def spread(points):
    return float(np.sqrt(((points - points.mean(0)) ** 2).sum(1).mean()))


def sharpest(p):
    d = np.diff(p.astype(float), axis=0)
    d /= np.maximum(np.linalg.norm(d, axis=1), 1e-12)[:, None]
    return math.degrees(np.arccos(np.clip((d[1:] * d[:-1]).sum(1), -1, 1)).max())


def test_full():
    print("1, 2, 5. Hair with children, clumps, frizz and noise")
    wall("Hook", "Hooks", columns())
    ob = hs.hair("Full", "Hooks", **FULL)
    before, was = strands(ob)[0], stack(ob)
    count = hs.strand_counts([ob], quiet=True)["objects"][ob.name]
    hs.point_tips(ob, amount=0., carry=0.)
    check(same(before, strands(ob)[0]), "amount 0 and carry 0: every point as before")
    names = [m.name for m in ob.modifiers]
    check(names[1] == "Lock Tip Map" and names.index("Lock Tips") > names.index("Hair Curves Noise")
          and names.index("Lock Tips") < names.index("Set Hair Curve Profile"), "their places: " + ", ".join(names))
    length = .06
    hs.point_tips(ob, length=length, width=.06, amount=1.)
    after, data = strands(ob)
    check(len(after) == len(before) and all(len(a) == len(b) for a, b in zip(after, before)),
          f"{len(after)} strands, the same points each")
    check(all(np.array_equal(a[0], b[0]) for a, b in zip(after, before)), "every root exactly where it was")
    tip = hook()[-1]
    a, b = spread(ends(before)), spread(ends(after))
    print(f"         ends spread {a * 1000:.2f} mm, now {b * 1000:.2f} mm")
    check(a > .002 and np.linalg.norm(ends(after).mean(0) - tip) < .006, "the ends are at the lock's tip")
    # across the lock at the same place along it: the strands' distance from the hook, 2 to 5 mm before the tip
    mid = resample(hook(), 800)

    def aside(s, lo, hi):
        p = np.concatenate(s)
        d = np.linalg.norm(p[:, None] - mid[None], axis=2)
        left = (1 - d.argmin(1) / 799) * .16
        on = (left > lo) & (left < hi)
        return float(np.sqrt((d.min(1)[on] ** 2).mean()))

    w0, w1 = aside(before, .002, .006), aside(after, .002, .006)
    check(w1 < .35 * w0, f"2 to 6 mm before the tip the lock is {w1 / w0:.0%} as wide "
                         f"({w0 * 1000:.2f} to {w1 * 1000:.2f} mm)")
    kept = moved = 0
    for x, y in zip(before, after):
        left = arc(x)[-1] - arc(x)
        far = left > length + .012                                  # (the strands' own lengths differ by a few mm)
        kept += int((x[far] != y[far]).any())
        moved += int((x[~far] != y[~far]).any())
    check(kept == 0 and moved == len(before), "points farther from the tip than Length are exactly as before")
    # its arc: the middle of the strands, 10 to 60 mm before the tip, stays on the hook; no strand gets a corner
    off = [np.linalg.norm(mid - np.mean([resample(p, 60)[k] for p in after], axis=0), axis=1).min()
           for k in range(36, 58)]
    check(max(off) < .002, f"the lock keeps its arc (its middle at most {max(off) * 1000:.2f} mm off it)")
    turn = lambda s: float(np.median([sharpest(p) for p in s]))
    check(turn(after) < turn(before) + 3,
          f"no corners: median sharpest turn {turn(before):.1f} deg, now {turn(after):.1f}")
    check(not [n.name for n in data.attributes if n.name.startswith("hs_tip")],
          "no hs_tip attribute is left on the hair")

    plan = hs._count_plan(ob)
    check(plan["core"] and not plan["why"] and not hs._in_place_ready(ob, plan), "the strands can be counted in place")
    now = hs.strand_counts([ob], quiet=True)["objects"][ob.name]
    check(now["strands"] == count["strands"] == len(after), f"strand_counts(): {now['strands']}, as before")
    baked = hs.bake(ob)
    check(len(baked.data.curves) == len(after), "bake() gives the same strands")
    hs.unbake(baked)

    hs.point_tips(ob, width=.3)
    vals = [hs._held_value(ob.modifiers["Lock Tips"], k) for k in ("Length", "Width", "Shape", "Amount")]
    check(np.allclose(vals, (length, .3, .5, 1.)), f"settings not given are kept: {vals}")
    ob.modifiers.move(1, 4)
    hs.point_tips(ob)
    check([m.name for m in ob.modifiers] == names, "called again it puts them back in their places")
    check(hs.remove_point_tips(ob) and stack(ob) == was and same(before, strands(ob)[0]),
          "taken off: the same modifiers, settings and points as before")
    check(not hs.remove_point_tips(ob), "nothing left to take off")


def test_default():
    print("8. hair() with its default modifiers (Duplicate children), kept out of a head")
    wall("Plain", "Plains", columns())
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.05, location=(-.055, 0, 0))
    head = bpy.context.object
    ob = hs.hair("Plain hair", "Plains", parent=head)
    before, was = strands(ob)[0], stack(ob)
    hs.point_tips(ob, amount=0., carry=0.)
    check(same(before, strands(ob)[0]), "amount 0 and carry 0: every point as before")
    hs.point_tips(ob, amount=1., carry=1.)
    names = [m.name for m in ob.modifiers]
    check(names[1] == "Lock Tip Map" and names.index("Lock Tips") == names.index("Keep Out Of Head") - 1,
          "their places: " + ", ".join(names))
    after = strands(ob)[0]
    a, b = spread(ends(before)), spread(ends(after))
    check(len(after) == len(before) and b < .5 * a, f"{len(after)} strands, their ends {a * 1000:.2f} mm apart, "
                                                    f"now {b * 1000:.2f}")
    check(hs.remove_point_tips(ob) and stack(ob) == was and same(before, strands(ob)[0]), "taken off: as before")


def test_short():
    print("3. Guides that stop early on the side")
    short = (0, 1)
    wall("Stub", "Stubs", columns(short=short))
    ob = hs.hair("Stubs hair", "Stubs", **BARE)
    before = strands(ob)[0]
    tip = hook()[-1]
    stub = [k for k, p in enumerate(before) if np.linalg.norm(p[-1] - tip) > .03]
    check(len(stub) == 2, f"{len(stub)} of {len(before)} guides stop early")
    hs.point_tips(ob, amount=0.)
    after = strands(ob)[0]
    check(all(np.array_equal(a, b) for k, (a, b) in enumerate(zip(before, after)) if k not in stub),
          "every other guide keeps every point")
    gone = [float(np.linalg.norm(after[k][-1] - tip)) for k in stub]
    check(max(gone) < .003, f"the short ones end {max(gone) * 1000:.2f} mm from the tip")
    check(all(np.array_equal(after[k][0], before[k][0]) and len(after[k]) == POINTS for k in stub),
          "with their own roots and as many points")
    bent = max(sharpest(after[k]) for k in stub)
    check(bent < 20, f"without a corner (sharpest turn {bent:.1f} deg)")
    whole = resample(hook(), 400)
    out = max(np.linalg.norm(after[k][:, None] - whole[None], axis=2).min(1).max() for k in stub)
    check(out < .0105, f"inside the lock's own width ({out * 1000:.1f} mm from its middle)")
    early = [off_path(after[k][:6], before[k]).max() for k in stub]
    check(max(early) < 5e-5, f"on their own path near the root ({max(early) * 1000:.4f} mm off)")
    hs.point_tips(ob, carry=.5)
    half = strands(ob)[0]
    share = [(arc(half[k])[-1] - arc(before[k])[-1]) / (arc(after[k])[-1] - arc(before[k])[-1]) for k in stub]
    check(all(.35 < s < .65 for s in share), "carry 0.5 goes about half way: " + ", ".join(f"{s:.2f}" for s in share))
    hs.point_tips(ob, carry=0.)
    check(same(before, strands(ob)[0]), "carry 0 leaves them")


def test_locks():
    print("4. Several locks, a second tip, curve locks")
    wall("Two A", "Two", columns())
    wall("Two B", "Two", columns(shift=(0, .03, 0)))
    ob = hs.hair("Two hair", "Two", **BARE)
    away = lambda s: sorted({round(float(p[-1][1]), 3) for p in s})
    hs.point_tips(ob, width=0.)
    s = strands(ob)[0]
    check(away(s) == [0., .03], f"two pieces, two tips: {away(s)}")
    hs.point_tips(ob, one_tip=True, gather=.05)
    s = strands(ob)[0]
    check(spread(ends(s)) < .001, f"One Tip: one ({spread(ends(s)) * 1000:.2f} mm apart)")

    cols = columns()
    fork = np.linspace(0, 1, 25)[:, None] ** 3 * np.array([[0, .07, 0]])
    cols = [c + (fork * .8 if k in (4, 5) else 0) for k, c in enumerate(cols)]
    wall("Fork", "Forks", cols)
    ob = hs.hair("Fork hair", "Forks", **BARE)
    before = strands(ob)[0]
    side = [k for k, p in enumerate(before) if p[-1][1] > .05]
    hs.point_tips(ob, length=.05, gather=.03)
    after = strands(ob)[0]
    check(len(side) == 2 and all(np.array_equal(before[k], after[k]) for k in side)
          and not same(before, after), "a second tip farther than Gather is left as it is")

    for k in range(2):
        hs.lock(f"Curve {k}", [(0, k * .05, 0), (.03, k * .05, -.05), (.08, k * .05, -.06)], radii=(.006, .005, .004),
                collection="Curves")
    ob = hs.hair("Curve hair", "Curves", guides=8, **BARE)
    before = strands(ob)[0]
    hs.point_tips(ob, width=.02, length=.04)
    after = strands(ob)[0]
    groups = [[np.linalg.norm(p[-1] - (.08, k * .05, -.06)) for p in after if abs(p[0][1] - k * .05) < .02]
              for k in range(2)]
    check(min(map(len, groups)) > 0 and max(map(max, groups)) < .0015 and spread(ends(before)[:8]) > .002,
          f"curve locks come to their own tips ({max(map(max, groups)) * 1000:.2f} mm)")


def test_layers():
    print("9. strand_layers() called again on hair that has its lock tips")
    wall("Dense", "Denses", columns())
    lay = dict(layer1=3, wander1=.004, layer2=5, wander2=.0015)
    ob = hs.hair("Dense hair", "Denses", **{**FULL, "layers": lay})
    other = hs.hair("Other hair", "Denses", **{**FULL, "layers": lay})
    mid = resample(hook(), 800)

    def across(s):                                                  # the lock's width 2 to 6 mm before its tip
        p = np.concatenate(s)
        d = np.linalg.norm(p[:, None] - mid[None], axis=2)
        left = (1 - d.argmin(1) / 799) * .16
        return float(np.sqrt((d.min(1)[(left > .002) & (left < .006)] ** 2).mean()))

    blunt = across(strands(ob)[0])
    hs.point_tips(ob)
    tipped, names, others = strands(ob)[0], [m.name for m in ob.modifiers], stack(other)
    check(names[1:3] == ["Lock Tip Map", "Strand Layers"], "the map, then the layers")
    for share, count in ((.4, 16 * 3 * 2), (1., 16 * 3 * 5)):
        hs.strand_layers(ob, **lay, viewport=share)
        s = strands(ob)[0]
        check([m.name for m in ob.modifiers] == names, f"share {share}: every modifier in its place")
        check(len(s) == count, f"share {share}: {len(s)} strands of {count}")
        check(across(s) < .35 * blunt, f"share {share}: near the tip the lock is {across(s) * 1000:.2f} mm wide, "
                                       f"{blunt * 1000:.2f} without lock tips")
    check(same(s, tipped), "in full again: every point as point_tips() left it")
    check(stack(other) == others, "the other hair is as it was")
    other.modifiers.new("Lock Tip Map", "NODES")
    names = [m.name for m in other.modifiers]
    hs.strand_layers(other, **lay)
    check([m.name for m in other.modifiers] == names and names[1] == "Strand Layers",
          "a modifier of someone else's named Lock Tip Map moves nothing")


def refuses(ob, what):
    was = [m.name for m in ob.modifiers]
    try:
        hs.point_tips(ob)
    except ValueError as ex:
        check([m.name for m in ob.modifiers] == was, f"{what}: refused, nothing changed ({ex})")
    else:
        check(False, f"{what}: refused")


def test_rest():
    print("6, 7. Refusals, versions, the operator")
    ob = bpy.data.objects["Stubs hair"]
    hs.remove_point_tips(ob)
    fake = ob.modifiers.new("Lock Tips", "NODES")
    refuses(ob, "a modifier of someone else's with the name")
    ob.modifiers.remove(fake)
    bare = hs._curves_object("Plain curves")
    refuses(bare, "curves that are not live hair")
    refuses(bpy.data.objects["Hook"], "a mesh")
    group = hs.tips_group()
    check(hs.tips_group() == group and hs.tip_map_group() == hs.tip_map_group(), "one group for all hair")
    group["hs_version"] = 0
    old = bpy.data.objects["Two hair"].modifiers["Lock Tips"].node_group
    hs.point_tips(ob)
    check(old == group and ob.modifiers["Lock Tips"].node_group != group and group.name == hs.TIPS,
          "a group of another version keeps its name and its hair; new hair gets " +
          ob.modifiers["Lock Tips"].node_group.name)
    hs.remove_point_tips(ob)

    for o in bpy.context.selected_objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    was = stack(ob)
    check(bpy.ops.hair_shapes.point_tips() == {"FINISHED"} and "Lock Tips" in ob.modifiers, "Point Lock Tips adds them")
    for name in ("Lock Tip Map", "Lock Tips"):
        md = ob.modifiers[name]
        rows = {r[0] for r in addon.SETTINGS[addon._base(md.node_group)]}
        have = {i.name for i in md.node_group.interface.items_tree
                if getattr(i, "in_out", "") == "INPUT" and i.socket_type in addon.PLAIN}
        check(rows == have, f"{name}: a Hair Settings row for each of {', '.join(sorted(have))}")
    check(bpy.ops.hair_shapes.point_tips(remove=True) == {"FINISHED"} and stack(ob) == was, "and takes them off")


for test in (test_full, test_short, test_locks, test_rest, test_default, test_layers):
    test()
if FAILS:
    print(f"\n{len(FAILS)} FAILED:\n  " + "\n  ".join(FAILS))
    sys.exit(1)
print("\npoint_tips: all passed")
