# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --offline-mode -t 1 --python-exit-code 1 -P tests/light_preview.py.

Strand Layers' Light Preview (1.2.177, group version 4). The viewport shows at least one second-layer copy of every
first-layer copy, so at a low share it can't show fewer than Layer 1 strands a guide: Layer 1 = 11 and Layer 2 = 4 at
share 0.1 show 11 of 44 a guide (25 %). With Light Preview on, where round(Layer 2 x share) is 0, it shows round(Layer
1 x Layer 2 x share) first-layer copies a guide, one at least, each with one copy.

Made-up hair only: one curve lock, 4 guides per lock, small layer counts. Checked here, on evaluated geometry:
1. Version 4 with Light Preview off is version 3, point for point and hs_streak for hs_streak, at every share; with it
   on, at share 1 (what the render evaluates), it is version 3 too. Version 3 here is built by the builder's own
   version 3 path, whose fingerprint is checked against LAYERS_V3_PRINT (the group as 1.2.89 to 1.2.176 built it).
2. With it on, every strand the viewport shows is one the render makes, every guide keeps at least one, and a strand
   shown at a share is shown at every higher share. Its count is guides x _shown_per_guide() over a grid of Layer
   counts and shares.
3. strand_counts() reads it in place, with the stand-in's numbers; render_density() and bake() and report() at
   render density give the full count.
4. light_preview() moves one hair from version 3 to 4 keeping every input, an attribute input, a driver and a
   keyframe; other hair on the version 3 group, and hair in another collection, are left exactly as they were; turning
   it off, the refusals (nothing changed on any hair), a save and reload.
5. hair(), strand_layers() and the scene's Light Preview for New Hair; the Settings panel row.
Prints the time of a few evaluations with it on and off."""
import importlib
import os
import sys
import tempfile
import time
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
addon = importlib.import_module("scripts")
addon.register()
hs = addon.hs

LAY = dict(layer1=11, layer2=4, viewport=0.1, flyaways=0.3, seed=5)
SHARES = (0., .01, .03, .05, .0625, .1, .11, .124, .125, .2, .25, .3, .3125, .5, .7, 1.)


def evaluated(ob):
    """(positions per curve as bytes, hs_streak per curve, curve count) of the evaluated hair"""
    data = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    n = len(data.curves)
    offs = np.zeros(n + 1, np.int32)
    data.curve_offset_data.foreach_get("value", offs)
    pos = np.zeros(len(data.points) * 3, np.float32)
    data.attributes["position"].data.foreach_get("vector", pos)
    pos = pos.reshape(-1, 3)
    streak = np.zeros(n, np.int32)
    if n and "hs_streak" in data.attributes:
        data.attributes["hs_streak"].data.foreach_get("value", streak)
    return [pos[offs[c]:offs[c + 1]].tobytes() for c in range(n)], streak.tolist(), n


def layers_md(ob):
    return next(m for m in ob.modifiers if m.type == "NODES" and m.node_group and m.node_group.name.startswith(hs.LAYERS))


def share(ob, value):
    hs._set_inputs(layers_md(ob), {"Viewport": value})
    ob.update_tag()


def light(ob, on):
    hs._set_inputs(layers_md(ob), {hs.LIGHT: on})
    ob.update_tag()


def v3_group():
    """Strand Layers version 3, as the add-on built it up to 1.2.176."""
    ng = hs.new_group(hs.LAYERS, version=3)
    hs._layers_build(ng, light=False)
    assert hs._layers_print(ng) == hs.LAYERS_V3_PRINT, hs._layers_print(ng)
    return ng


def hair(name, collection="HairShapes", **kw):
    args = dict(guides=4, points=11, trim=0, noise=0, frizz=0, clump=0, children=0, layers=dict(LAY))
    args.update(kw)
    return hs.hair(name, collection, **args)


def on_v3(ob, group):
    """Put ob's Strand Layers on `group` (version 3), keeping its values (the identifiers are the same)."""
    md = layers_md(ob)
    kept = hs._layer_inputs(md)
    md.node_group = group
    for ident, (_n, _k, props) in kept.items():
        held = getattr(md.properties.inputs, ident, None)
        if held is not None:
            held.value = props["value"]
    ob.update_tag()


def test_v3_match(old_group):
    print("1. version 4 off == version 3; on == version 3 at share 1")
    old, new = hair("Old"), hair("New")
    on_v3(old, old_group)
    assert layers_md(old).node_group == old_group and layers_md(new).node_group.get("hs_version") == 4
    assert not hs._held_input(layers_md(new), hs.LIGHT).value                       # off by default
    for s in SHARES:
        share(old, s), share(new, s)
        a, b = evaluated(old), evaluated(new)
        assert a == b, s
    share(old, 1.), share(new, 1.)
    full = evaluated(old)
    assert full[2] == 11 * 44
    light(new, True)
    assert evaluated(new) == full
    for ob in (old, new):
        assert hs._render_strands(ob) == 11 * 44
    return old, new, full


def test_subset(new, full):
    print("2. with it on: strands the render makes, every guide, nested by share")
    index = {b: i for i, b in enumerate(full[0])}
    per = 44
    before = None
    for s in SHARES:
        share(new, s)
        shown, streak, n = evaluated(new)
        _md, inputs = next(hs._children(new))
        assert n == 11 * hs._shown_per_guide(inputs, s), (s, n)
        at = [index.get(b) for b in shown]
        assert None not in at, s
        assert len(set(at)) == n
        assert [full[1][i] for i in at] == streak, s                              # the render's hs_streak too
        assert {i // per for i in at} == set(range(11)), s                         # every guide keeps a strand
        assert all(sum(1 for i in at if i // per == g) == n // 11 for g in range(11))
        if before is not None:
            assert before <= set(at), s                                           # shown at a lower share: still shown
        before = set(at)
    share(new, .1)
    assert evaluated(new)[2] == 11 * 4                                            # 4 a guide, not 11
    share(new, 0.)
    assert evaluated(new)[2] == 11                                                # one a guide
    light(new, False)
    assert evaluated(new)[2] == 11 * 11                                           # off: Layer 1 a guide, as before
    light(new, True)
    share(new, .1)


def test_grid():
    print("2b. count = guides x _shown_per_guide over Layer counts and shares, on and off")
    ob = hair("Grid", layers=dict(layer1=1, layer2=1))
    md = layers_md(ob)
    checked = 0
    for l1 in (1, 2, 3, 7, 11, 30):
        for l2 in (1, 2, 3, 4, 10, 24):
            for s in (0., 1 / 48, .02, 1 / 24, .05, .0625, .1, 1 / 9, .125, .15, .2, .249, .25, .3, .5, .75, 1.):
                for on in (False, True):
                    hs._set_inputs(md, {"Layer 1": l1, "Layer 2": l2, "Viewport": s, hs.LIGHT: on})
                    ob.update_tag()
                    _m, inputs = next(hs._children(ob))
                    want = 11 * hs._shown_per_guide(inputs, s)
                    got = evaluated(ob)[2]
                    assert got == want, (l1, l2, s, on, got, want)
                    if on:
                        assert 11 <= got <= 11 * l1 * max(1, l2) and got <= 11 * hs._shown_per_guide(
                            {k: v for k, v in inputs.items() if k != "light"}, s)
                    checked += 1
    print(f"   {checked} combinations")
    bpy.data.objects.remove(ob)


def test_counts(new):
    print("3. counts in place, render density, bake, report")
    stood = []
    real = hs._stand_in_counts

    def recording(obs, guides=True):
        stood.extend(ob.name for ob in obs)
        return real(obs, guides)

    hs._stand_in_counts = recording
    try:
        for s in SHARES:
            share(new, s)
            stood.clear()
            fast = hs.strand_counts([new], quiet=True)
            assert not stood, s
            slow = hs.strand_counts([new], quiet=True, in_place=False)
            assert fast == slow, (s, fast, slow)
            info = fast["objects"][new.name]
            assert info["guides"] == 11 and info["strands"] == 11 * 44 and info["light"] is True
            assert info["shown"] == evaluated(new)[2], s
    finally:
        hs._stand_in_counts = real
    light(new, False)
    assert "light" not in hs.strand_counts([new], quiet=True)["objects"][new.name]
    light(new, True)
    share(new, .1)
    with hs.render_density([new]) as got:
        assert got["full"] and got["strands"] == 11 * 44 and evaluated(new)[2] == 11 * 44
    assert evaluated(new)[2] == 11 * 4
    with hs.render_density([new], max_strands=30) as got:                      # a guard under 3 a guide
        assert not got["full"] and got["strands"] <= 30 and evaluated(new)[2] == got["strands"]
    with hs.render_density([new], max_strands=11) as got:                      # one a guide: share 0 fits now
        assert got["strands"] == 11 == evaluated(new)[2]
    try:
        with hs.render_density([new], max_strands=10):
            raise AssertionError("one a guide is 11")
    except ValueError:
        pass
    assert evaluated(new)[2] == 11 * 4 and hs._held_input(layers_md(new), "Viewport").value == np.float32(.1)
    rep = hs.report([new], render_density=True)[new.name]
    assert rep["strands"] == rep["checked"] == 11 * 44, rep
    full = sorted(evaluated_full(new))
    baked = hs.bake(new)
    assert len(baked.data.curves) == 11 * 44
    assert hs.unbake(baked) == new and evaluated(new)[2] == 11 * 4
    assert full == sorted(evaluated_full(new))


def evaluated_full(ob):
    share(ob, 1.)
    out = evaluated(ob)[0]
    share(ob, .1)
    return out


def snapshot(ob):
    md = layers_md(ob)
    return md.node_group, hs._layer_inputs(md), evaluated(ob)


def test_migration(old_group):
    print("4. light_preview() on one hair of a version 3 group")
    for o in list(bpy.data.objects):
        if o.type == "CURVES":
            bpy.data.objects.remove(o)
    target, mate = hair("Target"), hair("Mate")
    hs.lock("Elsewhere lock", [(.05, 0, 0), (.05, .003, -.05), (.05, 0, -.1)], collection="Elsewhere")
    elsewhere = hair("Elsewhere", collection="Elsewhere")
    for ob in (target, mate, elsewhere):
        on_v3(ob, old_group)
        share(ob, .1)
    md = layers_md(target)
    hs._set_inputs(md, {"Layer 1": 5, "Wander 1": .0101, "Seed": 9, "Flyaways": .2})
    ident = {i.name: i.identifier for i in old_group.interface.items_tree if getattr(i, "in_out", "") == "INPUT"}
    held = getattr(md.properties.inputs, ident["Clumping"])
    kinds = [e.identifier for e in held.bl_rna.properties["type"].enum_items]
    attr = next(k for k in kinds if "ATTRIBUTE" in k)
    held.type, held.attribute_name = attr, "my_clumping"                         # an input read from an attribute
    path = getattr(md.properties.inputs, ident["Wander 2"]).path_from_id("value")
    fc = target.driver_add(path)
    fc.driver.expression = "0.0031"
    rpath = getattr(md.properties.inputs, ident["Root Share"]).path_from_id("value")
    getattr(md.properties.inputs, ident["Root Share"]).value = .25
    target.keyframe_insert(rpath, frame=1)
    bpy.context.view_layer.update()
    kept = snapshot(target)
    others = {ob.name: snapshot(ob) for ob in (mate, elsewhere)}
    full_before = evaluated_full(target)
    print_before = hs._layers_print(old_group)

    assert hs.light_preview(target, on=False) == {target.name: "unchanged"}
    assert layers_md(target).node_group == old_group
    assert hs.light_preview([target]) == {target.name: "on"}
    md = layers_md(target)
    new = md.node_group
    assert new != old_group and new.get("hs_version") == hs.LAYERS_VERSION and hs.is_group(new, hs.LAYERS)
    assert old_group.name == hs.LAYERS and hs._layers_print(old_group) == print_before   # kept, not renamed or edited
    assert hs._held_input(md, hs.LIGHT).value is True
    after = hs._layer_inputs(md)
    assert {k: v for k, v in after.items() if v[0] != hs.LIGHT} == kept[1], (after, kept[1])
    assert getattr(md.properties.inputs, ident["Clumping"]).attribute_name == "my_clumping"
    drv = target.animation_data.drivers.find(path)
    assert drv is not None and drv.driver.is_valid and target.path_resolve(path) == np.float32(.0031)
    assert target.animation_data.action is not None
    assert any(c.data_path == rpath for c in hs_fcurves(target))
    assert target.path_resolve(rpath) == np.float32(.25)
    for ob in (mate, elsewhere):                                                 # the other hair: as it was
        assert snapshot(ob) == others[ob.name], ob.name
    assert evaluated_full(target) == full_before                                 # renders the same
    assert evaluated(target)[2] < kept[2][2]                                     # Layer 1 = 5, L2 = 4: 2 a guide, not 5
    assert evaluated(target)[2] == 11 * 2
    assert hs.light_preview(target) == {target.name: "on"}                      # again: nothing more
    assert hs.light_preview(target, on=False) == {target.name: "off"} and evaluated(target)[2] == 11 * 5
    assert layers_md(target).node_group == new
    assert hs.light_preview(target) == {target.name: "on"} and evaluated(target)[2] == 11 * 2

    print("4b. refusals change nothing")
    plain = hair("Plain", layers=None, children=3)                               # Duplicate, no Strand Layers
    head = bpy.data.objects.new("Head mesh", bpy.data.meshes.new("Head mesh"))
    bpy.context.scene.collection.objects.link(head)
    edited = old_group.copy()
    edited.nodes.new("ShaderNodeMath")
    older = old_group.copy()
    older["hs_version"] = 2
    two = hair("Two")
    hs._modifier(two, hs.layers_group(), {}, name="Strand Layers 2")
    cases = {"mate on an edited group": (mate, edited), "mate on version 2": (mate, older)}
    for what, (ob, group) in cases.items():
        layers_md(ob).node_group = group
        before = snapshot(mate)
        try:
            hs.light_preview([mate])
            raise AssertionError(what)
        except ValueError as e:
            print("   refused:", str(e)[:120])
        assert snapshot(mate) == before, what
        layers_md(ob).node_group = old_group
    for bad in (plain, head, two):
        try:
            hs.light_preview([mate, bad])
            raise AssertionError(bad.name)
        except ValueError as e:
            print("   refused:", str(e)[:120])
        assert snapshot(mate) == others[mate.name] and layers_md(mate).node_group == old_group
    layers_md(mate).node_group = edited
    assert hs.light_preview(mate, force=True) == {mate.name: "on"}              # edited: only when forced
    assert layers_md(mate).node_group == new
    for ob in (plain, two, head):
        bpy.data.objects.remove(ob)
    for g in (edited, older):
        bpy.data.node_groups.remove(g)

    print("4c. save and reload")
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "light.blend")
        bpy.ops.wm.save_as_mainfile(filepath=f)
        bpy.ops.wm.open_mainfile(filepath=f)
    target, elsewhere = bpy.data.objects["Target"], bpy.data.objects["Elsewhere"]
    old_group = bpy.data.node_groups[hs.LAYERS]
    assert old_group.get("hs_version") == 3 and hs._layers_print(old_group) == hs.LAYERS_V3_PRINT
    assert layers_md(elsewhere).node_group == old_group
    assert hs._held_input(layers_md(target), hs.LIGHT).value is True and evaluated(target)[2] == 11 * 2
    assert hs.layers_group() == layers_md(target).node_group                    # reused, no third group
    assert len([g for g in bpy.data.node_groups if g.name.startswith(hs.LAYERS)]) == 2
    assert hs.light_preview(elsewhere) == {"Elsewhere": "on"} and layers_md(elsewhere).node_group == hs.layers_group()


def hs_fcurves(ob):
    """F-curves of an object's action, in a layered (5.x) or a plain action."""
    act = ob.animation_data.action
    if hasattr(act, "layers") and len(act.layers):
        out = []
        for layer in act.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    out += list(bag.fcurves)
        return out
    return list(act.fcurves)


def test_api_and_ui():
    print("5. hair(), strand_layers(), the scene toggle, the Settings row")
    ob = hair("Api")
    md = layers_md(ob)
    assert hs._held_input(md, hs.LIGHT).value is False
    hs.strand_layers(ob, **LAY)                                                   # light=None keeps
    assert hs._held_input(md, hs.LIGHT).value is False
    hs.strand_layers(ob, **LAY, light=True)
    assert hs._held_input(md, hs.LIGHT).value is True
    hs.strand_layers(ob, **LAY)
    assert hs._held_input(md, hs.LIGHT).value is True
    lit = hair("Lit", light=True)
    assert hs._held_input(layers_md(lit), hs.LIGHT).value is True
    assert hs._held_input(layers_md(hair("Dict", layers=dict(LAY, light=True), light=False)), hs.LIGHT).value is True
    assert hs.hair("NoLayers", "HairShapes", guides=4, points=11, light=True).modifiers.get("Strand Layers") is None
    sc = bpy.context.scene
    assert sc.hs_light_preview is False
    assert any(r[0] == hs.LIGHT for r in addon.SETTINGS["HS Strand Layers"])
    # the scene's Viewport slider sets the share on light hair too; the toggle is left as it is
    sc.hs_viewport = 0.0
    assert hs._held_input(layers_md(lit), "Viewport").value == 0.0 and evaluated(lit)[2] == 11
    assert hs._held_input(layers_md(lit), hs.LIGHT).value is True
    sc.hs_viewport = 0.1


def test_time():
    print("6. time")
    ob = hair("Timed", guides=16, points=16)
    rows = {}
    for on in (False, True):
        light(ob, on)
        share(ob, .1)
        t = time.perf_counter()
        for _ in range(5):
            ob.update_tag()
            n = evaluated(ob)[2]
        rows[on] = (n, (time.perf_counter() - t) / 5)
    share(ob, 1.)
    t = time.perf_counter()
    ob.update_tag()
    full = evaluated(ob)[2]
    tf = time.perf_counter() - t
    print(f"   share 0.1, Layer 1 x 2 = 11 x 4: off {rows[False][0]} strands {rows[False][1] * 1000:.1f} ms, "
          f"on {rows[True][0]} strands {rows[True][1] * 1000:.1f} ms; render count {full} ({tf * 1000:.1f} ms)")
    assert rows[True][0] * 2 < rows[False][0]


hs.lock("Lock", [(0, 0, 0), (0, 0.003, -0.05), (0, 0, -0.1)])
group3 = v3_group()                                                              # an older file's group, plain name
assert group3.name == hs.LAYERS
_old, _new, _full = test_v3_match(group3)
assert hs.layers_group().name == hs.LAYERS + ".001" and group3.name == hs.LAYERS
test_subset(_new, _full)
test_counts(_new)
test_grid()
test_api_and_ui()
test_time()
test_migration(group3)
print("Light Preview checks passed")
