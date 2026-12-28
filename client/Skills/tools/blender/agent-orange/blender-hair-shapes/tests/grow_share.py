# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --offline-mode -t 1 --python-exit-code 1 -P tests/grow_share.py.
Parts of it, in a process of their own (less memory): add -- and their names, as in: -- covered braid. The parts are
sections, covered, braid, ends, all, editing, waiting, panel, cost.

Grow Hair's Own Viewport Share (1.2.182). New hair is made at the scene's Viewport share and evaluated at it when the
operator ends, whatever share a script sets on it afterwards. Moving the scene's slider first is no way out: it
writes to all the hair of the file. With own_viewport on, Grow Hair makes the new hair with its own share.

Made-up file: a ball head, drawn sections, curve locks, a roped bun and a hanging braid; few guides and points. A
depsgraph handler records every evaluation of every hair object: its strands, the Viewport share they were made at and
which object it was (session_uid: hair grown again has the name of the hair it replaces).

1. Off (the default): the same stacks, points and evaluations as with the argument left out, at the scene's share,
   whatever `viewport` says.
2. On, for a drawn section (Layer 1 x 2 = 12 x 24, Light Preview on, share 0.018), curve locks (Clumps, and Layers)
   and their strays: the first evaluation, and every later one, is at the own share, with guides x _shown_per_guide()
   strands. At share 1 (what the render evaluates) the points are those of the hair grown without it, and
   strand_counts gives the same render count.
3. The scene's share and all the older hair (stacks and points) stay as they were.
4. A covered bun and a live braid, through Grow Hair and through their own Grow Hair button (cover_hair).
5. Shares 0 and 1, and Light Preview off. The old hair's own last evaluation is told apart from the new hair's first,
   and a share set only after the first evaluation is caught (a control).
6. All sections: hair kept as it is, the new hair at the own share.
7. Editing afterwards: a moved lock is followed at the own share; grown again without the option it is back at the
   scene's; the scene's slider still sets all hair.
8. A waiting Build Meshes preview is refused with nothing changed; Confirm, and it grows at the own share.
9. The panel's setting reaches the buttons before the operator runs; the redo panel shows it; no operator keeps it.
Prints the strands and the time of growing one section with it off and on.

Every check is run and the failures listed together at the end."""
import contextlib
import hashlib
import importlib
import math
import sys
import time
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
shapes = importlib.import_module("scripts.shape_tools")
_pkg = shapes.tools()
session = importlib.import_module(_pkg.__name__ + ".blender.session")

CENTRE = Vector((0., 0., 1.5))
HEAD = .09
OWN = .018
SCENE = .1
SET = dict(look="KEEP", style="LAYERS", clumping_auto=False, layer1=12, layer2=24, density=0, points=6, strays=True)
CLUMPS = dict(look="KEEP", style="CLUMPS", clumping_auto=False, guides=4, children=60, points=6, strays=True)
ON = dict(own_viewport=True, viewport=OWN)
FAILS = []
SEEN = []                                                           # (object, strands, share, session_uid) per evaluation
OLD = {}                                                            # hair there before watched(): session_uid -> share


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        FAILS.append(what)


def child_md(ob):
    return next(m for m in ob.modifiers if m.type == "NODES" and m.node_group
                and m.node_group.name.startswith(("Duplicate Hair Curves", hs.LAYERS)))


def inputs(ob):
    md = child_md(ob)
    return {i.name: getattr(md.properties.inputs, i.identifier) for i in md.node_group.interface.items_tree
            if getattr(i, "in_out", "") == "INPUT" and i.socket_type != "NodeSocketGeometry"}


def share_of(ob):
    vals = inputs(ob)
    return (vals.get("Viewport") or vals["Viewport Amount"]).value


def shown(ob, share):
    """what each guide shows at this share, as hair_shapes counts it"""
    vals = inputs(ob)
    if "Layer 1" in vals:
        return hs._shown_per_guide({"first": vals["Layer 1"], "second": vals["Layer 2"], "light": vals[hs.LIGHT]}, share)
    return hs._shown_per_guide({"amount": vals["Amount"]}, share)


def on_update(_scene, dg):
    for u in dg.updates:
        ob = u.id
        if u.is_updated_geometry and isinstance(ob, bpy.types.Object) and ob.type == "CURVES":
            real = ob.original
            SEEN.append((ob.name, len(ob.evaluated_get(dg).data.curves), f32(share_of(real)), real.session_uid))


@contextlib.contextmanager
def watched():
    SEEN.clear()
    OLD.clear()
    OLD.update((o.session_uid, f32(share_of(o))) for o in bpy.data.objects if o.type == "CURVES")
    bpy.app.handlers.depsgraph_update_post.append(on_update)
    try:
        yield
        bpy.context.view_layer.update()
    finally:
        bpy.app.handlers.depsgraph_update_post.remove(on_update)


def seen(name):
    return [(n, s) for ob, n, s, _uid in SEEN if ob == name]


def seen_new(name):
    """The evaluations of the hair made since watched() began: under this name, or by the object that has it now under
    any name. Grown again, a section's old hair has the same name, and Blender may still evaluate it before it is
    removed (a change waiting from before, as the scene's slider leaves on all hair). That is not the new hair's first
    evaluation, so objects are told apart by session_uid. Hair made and thrown away on the way does count."""
    uid = bpy.data.objects[name].session_uid
    return [(n, s) for ob, n, s, u in SEEN if u not in OLD and (ob == name or u == uid)]


def all_at(name, share):
    """the new hair was evaluated, every time at `share`, and has it now; the old one only at the share it had"""
    got = seen_new(name)
    return (bool(got) and all(s == f32(share) for _n, s in got) and f32(share_of(bpy.data.objects[name])) == f32(share)
            and all(s == OLD[u] for ob, _n, s, u in SEEN if ob == name and u in OLD))


def points(ob):
    data = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    co = np.zeros(len(data.points) * 3, np.float32)
    data.attributes["position"].data.foreach_get("vector", co)
    return len(data.curves), hashlib.sha256(co.tobytes()).hexdigest()


def full(ob):
    """its points at share 1, what the render evaluates; its share is put back"""
    sock = inputs(ob).get("Viewport") or inputs(ob)["Viewport Amount"]
    was = sock.value
    sock.value = 1.
    ob.update_tag()
    out = points(ob)
    sock.value = was
    ob.update_tag()
    return out


def stack(ob, share=True):
    """each modifier's name, group and inputs, visibility flags too; share=False leaves the viewport share out"""
    out = [ob.hide_viewport, ob.hide_render, ob.hide_get(), tuple(m.name for m in ob.data.materials if m)]
    for md in ob.modifiers:
        vals = []
        if md.type == "NODES" and md.node_group:
            for it in md.node_group.interface.items_tree:
                if getattr(it, "in_out", "") != "INPUT" or it.socket_type == "NodeSocketGeometry":
                    continue
                if not share and it.name in ("Viewport", "Viewport Amount"):
                    continue
                v = getattr(getattr(md.properties.inputs, it.identifier), "value", None)
                if hasattr(v, "name"):
                    v = v.name
                elif hasattr(v, "__len__") and not isinstance(v, str):
                    v = tuple(v)
                vals.append((it.name, v))
        out.append((md.name, md.show_viewport, md.show_render, md.node_group.name if md.type == "NODES" else "", vals))
    return out


def state(names):
    return {n: (bpy.data.objects[n].as_pointer(), stack(bpy.data.objects[n]), points(bpy.data.objects[n])) for n in names}


def hair_names():
    return sorted(o.name for o in bpy.data.objects if o.type == "CURVES")


def f32(x):
    return round(float(np.float32(x)), 6)


def run(section, op=None, **kw):
    with watched():
        r = (op or bpy.ops.hair_shapes.grow_hair)(section=section, **kw)
    assert r == {"FINISHED"}, (section, r)


def at(radius, up, around):
    return CENTRE + Vector((radius * math.cos(up) * math.cos(around), radius * math.cos(up) * math.sin(around),
                            radius * math.sin(up)))


def group(name, around, across=(-.15, 0., .15)):
    with shapes.batch():
        gid = shapes.group(name)
        ids = [shapes.curve(gid, [at(HEAD + .004, math.radians(70 - 8 * k), around + d) for k in range(9)])
               for d in across]
        shapes.walls(ids, segs=2, bulge=0.)
    return gid


def locks(name, around):
    coll = bpy.data.collections.new(name)
    bpy.data.collections["Hair Shapes: hair"].children.link(coll)
    return [hs.lock(f"{name} {k}", [at(HEAD + .003, math.radians(20 - 12 * j), around + d) for j in range(6)],
                    radii=(.006, .003), collection=name) for k, d in enumerate((-.12, .12))]


def setup():
    sc = bpy.context.scene
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=HEAD, matrix=Matrix.Translation(CENTRE))
    data = bpy.data.meshes.new("Head")
    bm.to_mesh(data)
    bm.free()
    head = bpy.data.objects.new("Head", data)
    sc.collection.objects.link(head)
    bpy.context.view_layer.update()
    for o in sc.objects:
        o.select_set(o is head)
    bpy.context.view_layer.objects.active = head
    assert bpy.ops.hairmesh.new_project(name="hair", use_head=True) == {"FINISHED"}
    sc.hs_material = hs.hair_material("M_Hair")
    sc.hs_viewport = SCENE
    sc.hs_light_preview = True
    group("Older", math.pi)
    locks("Older Locks", -math.pi / 2)
    run("Older", **SET)
    run("Older Locks", **CLUMPS)
    group("Drawn", 0.)
    locks("Locks", math.pi / 2)


def at_share(name, share, what):
    """every evaluation of the hair made since watched() began was at `share`, with the strands that share shows"""
    ob = bpy.data.objects[name]
    got = seen_new(name)
    check(all_at(name, share),
          f"{what}: {name}, evaluated {len(got)}x, the first and all at share {share:g} ({got[:1]})")
    if name.startswith("Hair") and got:
        guides = hs.strand_counts([ob], quiet=True)["objects"][name]["guides"]
        check(got[0][0] == guides * shown(ob, share) and guides > 0,
              f"{what}: its first evaluation made {guides} guides x {shown(ob, share)} = {got[0][0]} strands")
    return got


def compare(section, kw, what, own=OWN):
    """grown with the argument left out, off, and on"""
    names = [f"Hair {section}", f"Strays {section}"]
    older = [n for n in hair_names() if n not in names]
    before = state(older)
    run(section, **kw)
    left = state(names)
    left_seen = [seen(n) for n in names]
    renders = [full(bpy.data.objects[n]) for n in names]
    count = hs.strand_counts([names[0]], quiet=True)
    run(section, **kw, own_viewport=False, viewport=.7)
    off = state(names)
    check(all(off[n][1:] == left[n][1:] for n in names) and [seen(n) for n in names] == left_seen,
          f"{what}, off: the stacks, points and evaluations of the argument left out")
    at_share(names[0], SCENE, f"{what}, off")
    run(section, **kw, own_viewport=True, viewport=own)
    for n in names:
        at_share(n, own, f"{what}, on")
    obs = [bpy.data.objects[n] for n in names]
    check([full(o) for o in obs] == renders, f"{what}: at share 1 the same points ({renders[0][0]} strands, strays "
                                             f"{renders[1][0]})")
    a, b = stack(obs[0], share=False), stack(obs[1], share=False)
    run(section, **kw)
    check([a, b] == [stack(bpy.data.objects[n], share=False) for n in names], f"{what}: only the share differs")
    run(section, **kw, own_viewport=True, viewport=own)
    now = hs.strand_counts([names[0]], quiet=True)
    check(now["strands"] == count["strands"] == renders[0][0] and now["shown"] < count["shown"],
          f"{what}: strand_counts {now['strands']} rendered both ways; shown {count['shown']} -> {now['shown']}")
    check(state(older) == before and f32(bpy.context.scene.hs_viewport) == f32(SCENE),
          f"{what}: the scene's share and the older hair ({len(older)} objects) as they were")


def test_sections():
    print("1-3. Drawn section and locks, off and on")
    compare("Drawn", SET, "drawn, 12 x 24")
    compare("Locks", CLUMPS, "locks, Clumps")
    compare("Locks", {**SET, "guides": 4}, "locks, Layers")
    first = shown(bpy.data.objects["Hair Drawn"], OWN), shown(bpy.data.objects["Hair Drawn"], SCENE)
    check(first == (5, 24), f"12 x 24 with Light Preview shows 5 strands a guide at .018 and 24 at .1 {first}")


def follows(section, what):
    """a section whose hair cover_hair grows: off and on through Grow Hair, then on through its own button. Grow Hair
    takes Braid's default settings (91 strands a guide), so the shares are small here: 3 a guide against 1"""
    scene, own = .03, dict(own_viewport=True, viewport=.005)
    bpy.context.scene.hs_viewport = scene
    name = f"Hair {section}"
    older = [n for n in hair_names() if n != name]
    before = state(older)
    run(section)
    at_share(name, scene, f"{what}, off")
    run(section, **own)
    at_share(name, .005, f"{what}, Grow Hair")
    grow._remove_hair([bpy.data.objects[name]])
    run(section, bpy.ops.hair_shapes.cover_hair, guides=3, children=300, **own)
    at_share(name, .005, f"{what}, its own button")
    check(state(older) == before and f32(bpy.context.scene.hs_viewport) == f32(scene),
          f"{what}: the scene's share and the older hair as they were")
    bpy.context.scene.hs_viewport = SCENE


def roped_bun():
    if "Roped" not in bpy.data.objects:
        base = at(HEAD, math.radians(40), -math.pi * .8)
        bun = hs.bun_shape("Roped", "BALL", base, (base - CENTRE).normalized(), scalp=bpy.data.objects["Head"])
        hs.bun_braid.cover(bun, "ROPE")
    return bpy.data.objects["Roped"]


def test_covered():
    print("4. A roped bun")
    follows(roped_bun().users_collection[0].name, "roped bun")


def live_braid():
    if "Braid" in bpy.data.collections:
        return
    cu = bpy.data.curves.new("Path", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(5)
    for k, p in enumerate(sp.points):
        p.co = (*at(HEAD + .006, math.radians(-10 - 10 * k), math.pi / 4), 1.)
    path = bpy.data.objects.new("Path", cu)
    sc = bpy.context.scene
    sc.collection.objects.link(path)
    hs.braid_live("Braid", path, scalp=sc.hs_cap, head=sc.hs_surface, collection="Braid", tubes=False)


def test_braid():
    print("4. A live braid")
    live_braid()
    follows("Braid", "live braid")


def test_ends():
    print("5. Shares 0 and 1, Light Preview off")
    sc = bpy.context.scene
    both = ("Hair Drawn", "Strays Drawn")
    run("Drawn", **SET)
    for v in (0., 1.):
        sc.hs_viewport = SCENE                                      # (writes to all hair: the old hair has an update waiting)
        run("Drawn", **SET, own_viewport=True, viewport=v)
        check(all(len(seen(n)) == len(seen_new(n)) + 1 and seen(n)[0][1] == f32(SCENE) for n in both),
              f"share {v:g}: the old hair's waiting update, at the scene's share, told apart from the new hair")
        for n in both:
            at_share(n, v, f"share {v:g}")
    # control: made at the scene's share and set to its own afterwards, what the option is there to avoid, is caught
    run("Drawn", **SET, own_viewport=True, viewport=0.)
    with watched():
        assert bpy.ops.hair_shapes.grow_hair(section="Drawn", **SET) == {"FINISHED"}
        for n in both:
            ob = bpy.data.objects[n]
            (inputs(ob).get("Viewport") or inputs(ob)["Viewport Amount"]).value = 0.
            ob.update_tag()
    for n, want in zip(both, (SCENE, .1)):
        got = seen_new(n)
        check(not all_at(n, 0.) and [s for _n, s in got] == [f32(want), 0.], f"control: {n}, share 0 set too late, is "
                                                                             f"caught {got}")
    sc.hs_light_preview = False
    run("Drawn", **SET, **ON)
    at_share("Hair Drawn", OWN, "Light Preview off")
    check(shown(bpy.data.objects["Hair Drawn"], OWN) == 12, "Light Preview off: Layer 1's 12 strands a guide at least")
    sc.hs_light_preview = True


def test_all():
    print("6. All sections")
    run("Drawn", **SET)
    run("Locks", **CLUMPS)
    group("New", math.pi / 2 + .6)
    before = state(hair_names())
    run(grow.ALL, **SET, **ON)
    made = sorted(set(hair_names()) - set(before))
    check(made == ["Hair New", "Strays New"], f"only the section without hair grew: {made}")
    for n in made:
        at_share(n, OWN, "All sections")
    check(state(before) == before, f"the {len(before)} others kept theirs, their share too")


def test_editing():
    print("7. Editing afterwards")
    run("Locks", **CLUMPS, **ON)
    ob, lock = bpy.data.objects["Hair Locks"], bpy.data.objects["Locks 0"]
    was = points(ob)
    with watched():
        lock.location.z -= .01
    got = seen("Hair Locks")
    check(points(ob)[0] == was[0] and points(ob)[1] != was[1] and {s for _n, s in got} == {f32(OWN)},
          f"a moved lock is followed at the own share {got}")
    hs.use_material(ob, hs.hair_material("M_Own"))
    run("Locks", **CLUMPS, **ON)
    check(hs.hair_material_of(bpy.data.objects["Hair Locks"]).name == "M_Own", "grown again it keeps its own material")
    run("Locks", **CLUMPS)
    at_share("Hair Locks", SCENE, "grown again without the option")
    run("Locks", **CLUMPS, **ON)
    bpy.context.scene.hs_viewport = .2
    check({f32(share_of(bpy.data.objects[n])) for n in hair_names()} == {f32(.2)},
          "the scene's slider still sets all hair, this one too")
    bpy.context.scene.hs_viewport = SCENE


def test_waiting():
    print("8. A waiting Build Meshes preview")
    gid = group("Waiting", -math.pi / 4)
    root = bpy.data.objects["Hair Shapes hair"]
    with bpy.context.temp_override(active_object=root, object=root):
        assert bpy.ops.hairmesh.convert() == {"FINISHED"}
    bpy.context.view_layer.update()
    P = session.get_project(root)
    assert P.conv
    before, objects = state(hair_names()), sorted(o.name for o in bpy.data.objects)
    conv = repr(P.conv)
    try:
        r = bpy.ops.hair_shapes.grow_hair(section="Waiting", **SET, **ON)
        said = ""
    except RuntimeError as e:
        r, said = {"CANCELLED"}, str(e)
    check(r == {"CANCELLED"} and "Confirm or Cancel it first" in said, f"refused: {said.strip()[:90]!r}")
    check(repr(session.get_project(root).conv) == conv and sorted(o.name for o in bpy.data.objects) == objects
          and state(before) == before and f32(bpy.context.scene.hs_viewport) == f32(SCENE),
          "the preview, the objects, the hair and the scene's share as they were")
    with bpy.context.temp_override(active_object=root, object=root):
        assert bpy.ops.hairmesh.confirm_conversion() == {"FINISHED"}
    tokens = sorted(o["hairmesh_token"] for o in grow.mesh_objects(root, session.get_project(root), gid))
    run("Waiting", **SET, **ON)
    at_share("Hair Waiting", OWN, "confirmed")
    check(sorted(o["hairmesh_token"] for o in grow.mesh_objects(root, session.get_project(root), gid)) == tokens,
          "confirmed: its meshes not built again")


class Button:
    pass


class Layout:
    """a stand-in layout: the properties drawn (and whether they are enabled) and the operator buttons"""
    def __init__(self, props, buttons):
        self.props, self.buttons, self.enabled = props, buttons, True

    def _sub(self, *_a, **_k):
        return Layout(self.props, self.buttons)

    row = column = box = _sub

    def label(self, **_k):
        pass

    def prop(self, _data, name, **_k):
        self.props[name] = self.enabled

    def operator(self, idname, **_k):
        return self.buttons.setdefault(idname, Button())

    def operator_menu_enum(self, idname, _prop, **_k):
        return self.operator(idname)


def test_panel():
    print("9. The panel, the redo panel and the operators' defaults")
    sc = bpy.context.scene
    live_braid()
    bun, braid = roped_bun(), bpy.data.collections["Braid"]
    for hair in (hs.bun_braid.hair_of(bun), hs.grown_from(braid)):
        grow._remove_hair(hair)
    shaped = ((bun, bun.users_collection[0].name, "hair_shapes.cover_hair"),
              (next(o for o in braid.objects if o.type == "CURVE"), "Braid", "hair_shapes.grow_hair"))
    for on in (False, True):
        sc.hs_grow_own_viewport, sc.hs_grow_viewport = on, OWN
        props, buttons = {}, {}
        grow.draw_grow(bpy.context, Layout(props, buttons))
        b = buttons["hair_shapes.grow_hair"]
        check((b.own_viewport, f32(b.viewport)) == (on, f32(OWN)) and props["hs_grow_viewport"] is on
              and "hs_grow_own_viewport" in props, f"4 Grow Hair, {'on' if on else 'off'}: handed to its button")
        for ob, section, idname in shaped:
            buttons.clear()
            addon._hair_rows(bpy.context, Layout({}, buttons), ob)
            b = buttons[idname]
            check((b.section, b.own_viewport, f32(b.viewport)) == (section, on, f32(OWN)),
                  f"the Grow Hair button of {ob.name}, {'on' if on else 'off'} ({idname})")
        op = Button()
        for k, p in addon.grow.HS_OT_grow_hair.__annotations__.items():
            setattr(op, k, p.keywords.get("default"))
        op.own_viewport = on
        props.clear()
        grow.draw_operator(Layout(props, {}), op, bpy.context)
        check(props.get("own_viewport") is True and props.get("viewport") is on,
              f"redo panel, {'on' if on else 'off'}: the option, and its share {'live' if on else 'greyed out'}")
    for name in ("grow_hair", "cover_hair"):
        p = getattr(bpy.ops.hair_shapes, name).get_rna_type().properties
        check(p["own_viewport"].default is False and p["own_viewport"].is_skip_save and p["viewport"].is_skip_save,
              f"{name}: off by default, not kept for the next use")
    sc.hs_grow_own_viewport = False


def test_cost():
    print("Cost: one drawn section, 12 x 24, 16 points, the scene's share .1 against .018")
    group("Wide", -math.pi / 4, [.3 * k for k in range(-3, 4)])
    rows = {}
    for what, kw in (("off", {}), ("on", ON)) * 3:
        t = time.perf_counter()
        run("Wide", **{**SET, "density": 4, "points": 16, "strays": False}, **kw)
        rows.setdefault(what, []).append((time.perf_counter() - t, sum(n for n, _s in seen("Hair Wide"))))
    guides = hs.strand_counts(["Hair Wide"], quiet=True)["objects"]["Hair Wide"]["guides"]
    for what, r in rows.items():                                    # (the first builds its meshes: the fastest of three)
        print(f"   {what}: {min(x[0] for x in r):.2f} s; {r[-1][1]} strands of {guides} guides made in all its evaluations")
    check(guides >= 100 and rows["on"][-1][1] * 4 < rows["off"][-1][1], "on: under a quarter of the strands are made")


PARTS = ("sections", "covered", "braid", "ends", "all", "editing", "waiting", "panel", "cost")
asked = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else PARTS
assert asked and set(asked) <= set(PARTS), f"parts: {' '.join(PARTS)}"
setup()
for part in asked:
    globals()[f"test_{part}"]()
addon.unregister()
check(not hasattr(bpy.types.Scene, "hs_grow_own_viewport") and not hasattr(bpy.types.Scene, "hs_grow_viewport"),
      "unregistered: the scene settings are gone")
if FAILS:
    print(f"grow_share: {len(FAILS)} FAILED")
    for f in FAILS:
        print("  - " + f)
    sys.exit(1)
print(f"grow_share: all passed ({' '.join(asked)})")
