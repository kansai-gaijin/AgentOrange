# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/density.py."""
import contextlib
import importlib
import io
import math
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import hair_shapes as hs


def visible(ob):
    return len(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.curves)


def make(mode):
    layers = dict(layer1=3, layer2=8, viewport=0.125)
    ob = hs.hair(mode, guides=4, points=11, trim=0, noise=0, clump=0, frizz=0,
                 children=23, viewport=0.125, layers=layers if mode == "Layered" else None)
    if mode == "Switched":
        hs.strand_layers(ob, **layers)
    return ob


def test_counts(mode):
    ob = make(mode)
    md, inputs = next(hs._children(ob))
    preview = visible(ob)
    assert 0 < preview < 264
    assert hs._render_strands(ob) == 264 and visible(ob) == preview
    assert inputs["viewport"].value == 0.125
    # Render-only child generator and a failure while reading evaluated geometry.
    md.show_viewport = False
    assert visible(ob) == 11 and hs._render_strands(ob) == 264
    assert hs.report([ob])[ob.name]["strands"] == 11
    check = hs.report([ob.name], render_density=True)[ob.name]
    assert check["strands"] == check["checked"] == 264
    assert not md.show_viewport and inputs["viewport"].value == 0.125 and visible(ob) == 11
    try:
        with hs._at_render_density(ob):
            assert md.show_viewport and inputs["viewport"].value == 1
            raise ValueError("test")
    except ValueError:
        pass
    assert not md.show_viewport and inputs["viewport"].value == 0.125 and visible(ob) == 11
    md.show_viewport = True

    baked = hs.bake(ob)
    assert len(baked.data.curves) == 264 and not baked.modifiers
    assert hs.unbake(baked) == ob and visible(ob) == preview
    if bpy.app.build_options.alembic:
        with tempfile.TemporaryDirectory() as directory:
            out = hs.export_groom(ob, str(Path(directory) / "groom.abc"), guides=True)
            assert out["strands"] == 264 and out["guides"] == 11 and Path(out["path"]).stat().st_size
        assert visible(ob) == preview
    assert hs.game_budget(ob, 132) == (264, 132)
    if mode != "Duplicate":
        assert inputs["first"].value == 3 and inputs["second"].value == 4
    assert hs.game_budget(ob, 22) == (132, 22)
    if mode != "Duplicate":
        assert inputs["first"].value == 2 and inputs["second"].value == 1
    assert hs.game_budget(ob, 1) == (22, 11)
    assert inputs["viewport"].value == 0.125
    if mode == "Switched":
        old = ob.modifiers["Duplicate Hair Curves"]
        assert not old.show_viewport and not old.show_render


def test_flyaways():
    # The loose strands stay in this section. Moving a strand starts above its root, even with Root Fade off.
    layers = dict(layer1=3, layer2=8, root_share=1., root_fade=0., viewport=1., seed=17)
    ob = hs.hair("Loose", guides=4, points=11, trim=0, noise=0, frizz=0, layers=layers)
    count = len(bpy.data.objects)

    def positions(share, wander=.01):
        hs.strand_layers(ob, **layers, flyaways=share, flyaway_wander=wander)
        data = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        assert len(data.curves) == 264 and len(bpy.data.objects) == count
        assert data.attributes.get("hs_streak") is not None
        pos = data.attributes["position"].data
        return [[pos[i].vector.copy() for i in range(c.first_point_index, c.first_point_index + len(c.points))]
                for c in data.curves]

    base = positions(0.)
    some = positions(.25)
    assert positions(1., 0.) == base and positions(.25) == some
    changed = 0
    for before, after, all_loose in zip(base, some, positions(1.)):
        assert before[0] == after[0] == all_loose[0]
        assert before[-1] != all_loose[-1]
        assert after == before or after == all_loose
        changed += after != before
    assert 10 < changed < 140, changed


def test_root_taper():
    ob = hs.hair("Soft edge", guides=4, points=41, trim=0, noise=0, frizz=0, children=0, clump=0,
                 strand_radius=.00006, fade=.2, root_taper=.009)
    assert ob.modifiers[-1].name == "Root Taper"

    def profile(length, variation=0.):
        hs.taper_roots(ob, length, root=.2, variation=variation)
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        pos, rad = ev.attributes["position"].data, ev.attributes["radius"].data
        return [p.vector.copy() for p in pos], [r.value for r in rad], [c.first_point_index for c in ev.curves]

    p, full, starts = profile(0.)
    q, soft, other = profile(.009)
    assert p == q and starts == other and len(starts) == 11
    assert len([m for m in ob.modifiers if m.name.startswith("Root Taper")]) == 1
    for i in starts:
        assert full[i] > 0. and abs(soft[i] / full[i] - .2) < 1e-5
        assert .2 < soft[i + 1] / full[i + 1] < 1.
        assert soft[i + 5:i + 41] == full[i + 5:i + 41]
        assert soft[i + 40] < soft[i + 35]
    r, varied, _ = profile(.009, .6)
    assert r == p and varied != soft and profile(0.)[1] == full


def test_tie():
    old = bpy.data.materials.new("Hair elastic")
    a = hs.tie("Elastic", (0., 0., 0.), (0., 1., 0.))
    b = hs.tie("Second elastic", (0., 0., .1), (0., 1., 0.))
    mat = a.active_material
    assert mat == b.active_material and mat != old
    assert all(f.use_smooth for f in a.data.polygons) and a.data.uv_layers.active
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    assert shader.inputs["Normal"].is_linked
    assert shader.inputs["Base Color"].default_value[:] == mat.diffuse_color[:] == a.color[:]
    colour = (.125, .25, .5)
    custom = hs.tie_material("Plain", colour=colour, ribs=0)
    c = hs.tie("Custom", (0., 0., 0.), (1., 0., 0.), material=custom)
    assert c.active_material == custom and c.color[:3] == colour
    assert not any(n.type == "BUMP" for n in custom.node_tree.nodes)
    # The torus: a cord of the given thickness round the ring, faces outward, UVs within the unit square.
    radius, thickness = .007, .0016
    for v in a.data.vertices:
        on_ring = Vector((v.co.x, v.co.y, 0.)).normalized() * radius
        assert abs((v.co - on_ring).length - thickness) < 1e-6
    for f in a.data.polygons:
        on_ring = Vector((f.center.x, f.center.y, 0.)).normalized() * radius
        assert f.normal.dot(f.center - on_ring) > 0.
    uv = [d.uv for d in a.data.uv_layers.active.data]
    assert min(min(p) for p in uv) == 0. and max(max(p) for p in uv) == 1.
    # A tie is built as data: the selection, the active object and a mesh being edited stay as they are.
    bpy.ops.mesh.primitive_cube_add(location=(.3, 0., 0.))
    cube = bpy.context.active_object
    bpy.ops.object.mode_set(mode='EDIT')
    axis = Vector((1., 0., 1.)).normalized()
    d = hs.tie("While editing", (0., 0., .2), axis, parent=cube)
    assert bpy.context.active_object == cube and cube.mode == 'EDIT' and cube.select_get() and not d.select_get()
    bpy.ops.object.mode_set(mode='OBJECT')
    assert len(cube.data.vertices) == 8 and len(d.data.vertices) == 48 * 16
    # With a parent the tie follows it, shares its collection, and still stands where it was asked.
    bpy.context.view_layer.update()
    assert d.parent == cube and d.users_collection == cube.users_collection
    assert (d.matrix_world.translation - Vector((0., 0., .2))).length < 1e-6
    assert (d.matrix_world.to_3x3() @ Vector((0., 0., 1.)) - axis).length < 1e-6
    hidden = bpy.data.collections.new("Hidden reference")
    bpy.context.scene.collection.children.link(hidden)
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children[hidden.name]
    assert hs.tie("Loose", (0., 0., 0.), (0., 0., 1.)).users_collection == (hidden,)
    assert hs.tie("Held", (0., 0., 0.), (0., 0., 1.), parent=cube).users_collection == cube.users_collection
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection


def test_mixed():
    a, b = make("Layered"), make("Duplicate")
    fixed = hs.hair("Fixed", guides=4, children=0, clump=0, trim=0)
    assert hs.game_budget([a, b, fixed], 275, widen=False) == (539, 275)
    assert "hs_radius" not in a and "hs_radius" not in b
    guides = hs.bake_guides(a)
    assert len(guides.data.curves) == 11
    baked = hs.bake(guides)
    assert len(baked.data.curves) == 132
    assert hs.unbake(baked) == guides
    assert hs.unbake(guides) == a


def test_filtered():
    regular, filtered = make("Layered"), make("Layered")
    hs._modifier(filtered, hs.keep_share_group(), {"Share": 0.4, "Seed": 3})
    visibility = [m.show_viewport for ob in (regular, filtered) for m in ob.modifiers]
    counts = hs.strand_counts([regular, filtered], quiet=True)
    assert counts["objects"][regular.name]["strands"] == 264 and counts["uncounted"] == [filtered.name]
    assert visibility == [m.show_viewport for ob in (regular, filtered) for m in ob.modifiers]
    original = hs._render_strands(filtered)
    assert 0 < original < 264
    before, after = hs.game_budget([regular, filtered], (264 + original) // 2)
    assert before == 264 + original
    assert after == hs._render_strands(regular) + hs._render_strands(filtered)


def state(obs):
    """What counting, and a block at render density, must leave as they found it."""
    layer = bpy.context.view_layer
    return [(ob.hide_viewport, ob.hide_render, ob.name in layer.objects and ob.hide_get(), ob.users_collection,
             [(m.name, m.show_viewport, m.show_render) for m in ob.modifiers],
             [sorted((k, s.value) for k, s in inputs.items()) for _md, inputs in hs._children(ob)])
            for ob in obs], len(bpy.data.objects), len(bpy.data.hair_curves)


def passes(ob, name="Custom"):
    """A modifier the add-on doesn't know (it passes the strands on as they are)."""
    ng = bpy.data.node_groups.get("Passes on") or bpy.data.node_groups.new("Passes on", "GeometryNodeTree")
    if not ng.nodes:
        for way in ("INPUT", "OUTPUT"):
            ng.interface.new_socket("Geometry", in_out=way, socket_type="NodeSocketGeometry")
        ng.links.new(ng.nodes.new("NodeGroupInput").outputs[0], ng.nodes.new("NodeGroupOutput").inputs[0])
        ng.is_modifier = True
    md = ob.modifiers.new(name, "NODES")
    md.node_group = ng
    return md


def set_share(ob, share):
    for _md, inputs in hs._children(ob):
        inputs["viewport"].value = share
    ob.update_tag()


def test_strand_counts():
    """Made-up hair: 11 guides, 24 strands a guide (3 x 8 layers, or 23 children), viewport share 0.125."""
    layered, duplicate = make("Layered"), make("Duplicate")
    bare = hs.hair("Bare", guides=4, children=0, clump=0, trim=0)
    usual = hs.hair("Usual", guides=4)                                # every default modifier of hair()
    baked = hs.bake(make("Layered"))
    render_only = make("Layered")
    next(hs._children(render_only))[0].show_viewport = False
    off, eye, away = make("Layered"), make("Duplicate"), make("Layered")
    off.hide_viewport = True                                          # disabled in viewports
    eye.hide_set(True)
    aside = bpy.data.collections.new("Left out")                      # a collection excluded from the view layer
    bpy.context.scene.collection.children.link(aside)
    for home in away.users_collection:
        home.objects.unlink(away)
    aside.objects.link(away)
    bpy.context.view_layer.layer_collection.children[aside.name].exclude = True
    filtered, custom, early = make("Layered"), make("Duplicate"), make("Layered")
    hs._modifier(filtered, hs.keep_share_group(), {"Share": 0.4, "Seed": 3})
    passes(custom)
    hs._modifier(early, hs.keep_share_group(), {"Share": 0.5, "Seed": 3})
    early.modifiers.move(len(early.modifiers) - 1, 1)                 # thins the guides, before the children
    foreign = hs.bake(make("Layered"))
    passes(foreign, "Made elsewhere")
    # Hair whose guides are its own curves: combed guides with live children, a bake that follows its surface,
    # and curves with only modifiers that keep every strand.
    combed = hs.bake_guides(make("Layered"))
    bpy.ops.mesh.primitive_plane_add(size=1.0)
    following = hs.bake(make("Duplicate"), bpy.context.active_object)
    hs.follow(following)
    loose = hs.bake(make("Layered"))
    hs._modifier(loose, hs._assets()["Set Hair Curve Profile"], {"Radius": 0.0001})
    counted = [layered, duplicate, bare, usual, baked, render_only, off, eye, away, combed, following, loose]
    everything = counted + [filtered, custom, early, foreign]
    assert visible(off) == 0 and visible(away) == 0                   # in place they evaluate to nothing
    before = state(everything)
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        got = hs.strand_counts(everything)
    assert state(everything) == before
    info = got["objects"]
    for ob in (layered, duplicate, off, eye, away):
        assert info[ob.name] == {"guides": 11, "per_guide": 24, "strands": 264, "share": 0.125, "shown": 33}, info[ob.name]
    assert visible(layered) == visible(duplicate) == 33
    assert info[render_only.name] == {"guides": 11, "per_guide": 24, "strands": 264, "share": 0.125, "shown": 11}
    assert visible(render_only) == 11
    assert info[bare.name] == {"guides": 11, "per_guide": 1, "strands": 11, "share": None, "shown": 11}
    assert info[baked.name] == {"guides": None, "per_guide": None, "strands": 264, "share": None, "shown": 264}
    assert info[combed.name] == {"guides": 11, "per_guide": 24, "strands": 264, "share": 0.125, "shown": 33}
    assert [m.name for m in following.modifiers] == ["Follow Surface"] and loose.modifiers
    for ob in (following, loose):
        assert info[ob.name] == {"guides": 264, "per_guide": 1, "strands": 264, "share": None, "shown": 264}, info[ob.name]
    usual_children = next(hs._children(usual))[1]
    per = 1 + usual_children["amount"].value
    assert len(usual.modifiers) > 4 and info[usual.name]["strands"] == 11 * per
    # The counts are what evaluating every child gives (hair that evaluates to nothing in place aside).
    for ob in counted:
        if ob not in (off, away):
            assert info[ob.name]["strands"] == hs._render_strands(ob), ob.name
    assert state(everything) == before
    # Filtered hair is not given a number it may not have.
    assert got["uncounted"] == [filtered.name, custom.name, early.name, foreign.name]
    assert got["strands"] == sum(info[ob.name]["strands"] for ob in counted)
    assert got["shown"] == sum(info[ob.name]["shown"] for ob in counted)
    assert info[filtered.name]["strands"] is None and info[filtered.name]["at_most"] == 264
    assert "removes strands" in info[filtered.name]["why"]
    assert info[early.name]["strands"] is None and info[early.name]["at_most"] == 264
    assert info[custom.name]["strands"] is None and "at_most" not in info[custom.name]
    assert "Custom can change the strand count" in info[custom.name]["why"]
    assert info[foreign.name]["strands"] is None and "at_most" not in info[foreign.name]
    assert "Made elsewhere can change the strand count" in info[foreign.name]["why"]
    slow = hs.strand_counts(everything, evaluate=True, quiet=True)
    assert state(everything) == before and not slow["uncounted"]
    for ob in (filtered, custom, early, foreign):
        n = slow["objects"][ob.name]["strands"]
        assert n == hs._render_strands(ob) and slow["objects"][ob.name]["why"], ob.name
    assert 0 < slow["objects"][filtered.name]["strands"] < 264 and 0 < slow["objects"][early.name]["strands"] < 264
    assert slow["objects"][custom.name]["strands"] == slow["objects"][foreign.name]["strands"] == 264
    assert slow["strands"] == got["strands"] + sum(slow["objects"][ob.name]["strands"]
                                                   for ob in (filtered, custom, early, foreign))
    # The table: a heading, the biggest first, the uncounted with their reason, and the total.
    lines = said.getvalue().splitlines()
    assert lines[0].startswith("STRAND COUNTS") and usual.name in lines[2], lines[:3]
    assert any(filtered.name in line and "not counted" in line and "at most 264" in line for line in lines)
    assert f"{got['strands']:,} strands in 12 object(s), 4 not counted" in lines[-1], lines[-1]
    # Names and collections, as report() takes them; other objects in a collection are skipped.
    some = bpy.data.collections.new("Some hair")
    bpy.context.scene.collection.children.link(some)
    some.objects.link(layered)
    some.objects.link(hs.tie("In the way", (0., 0., 0.), (0., 1., 0.)))
    assert hs.strand_counts(some.name, quiet=True)["strands"] == hs.strand_counts(layered.name, quiet=True)["strands"] == 264
    assert hs.strand_counts([some, layered], quiet=True)["strands"] == 264
    some.objects.unlink(layered)
    # What the viewport shows at other shares, as the nodes round it.
    for share in (0., .0625, .1, .19, .3, .3125, .5, .56, .9, .95, 1.):
        for ob in (layered, duplicate):
            set_share(ob, share)
            now = hs.strand_counts(ob, quiet=True)["objects"][ob.name]
            assert now["shown"] == visible(ob) and now["strands"] == 264, (ob.name, share, now, visible(ob))


def test_in_place():
    """1.2.173: hair shown in viewports whose viewport runs the stack that renders has its guides read off its own
    strands, evaluated again first, with the stand-in's numbers; anything else is counted on a stand-in, as before.
    Counting one section then evaluates only that section: removing a stand-in re-evaluated every hair object."""
    import time
    stood = []
    real = hs._stand_in_counts

    def recording(obs, guides=True):
        stood.extend(ob.name for ob in obs)
        return real(obs, guides)

    evaluated = []

    def on_update(scene, depsgraph):
        for u in depsgraph.updates:
            if isinstance(u.id, bpy.types.Object) and u.id.type == "CURVES" and u.is_updated_geometry:
                evaluated.append(u.id.name)

    def both(obs):
        """(in place, on stand-ins), and which objects went to a stand-in in place"""
        stood.clear()
        fast = hs.strand_counts(obs, quiet=True)
        went = list(stood)
        slow = hs.strand_counts(obs, quiet=True, in_place=False)
        return fast, slow, went

    def agrees(obs, stand=(), what=""):
        fast, slow, went = both(obs)
        assert fast == slow, (what, fast, slow)
        assert sorted(went) == sorted(ob.name for ob in stand), (what, went)
        return fast

    def core_input(ob, name, value):
        hs._set_inputs(ob.modifiers["Shapes to Hair"], {name: value})

    hs._stand_in_counts = recording
    try:
        layered, duplicate, switched = make("Layered"), make("Duplicate"), make("Switched")
        usual = hs.hair("Usual", guides=4)                                # every default modifier of hair()
        group = [layered, duplicate, switched, usual]
        before = state(group)
        got = agrees(group, what="the usual stacks")
        assert state(group) == before
        for ob in (layered, duplicate, switched):
            assert got["objects"][ob.name] == {"guides": 11, "per_guide": 24, "strands": 264, "share": 0.125,
                                               "shown": 33}, got["objects"][ob.name]
        # every share as the nodes round it, in single precision
        for share in (0., .01, .0625, .1, .125, .19, .3, .3125, .333, .5, .56, .7, .9, .95, .99, 1.):
            for ob in group:
                set_share(ob, share)
            got = agrees(group, what=f"share {share}")
            for ob in group:
                assert got["objects"][ob.name]["shown"] == visible(ob), (ob.name, share)
        for ob in group:
            set_share(ob, .125)
        # live edits: the counts follow the settings and the section, read again each time
        hs.strand_layers(layered, layer1=5, layer2=3, viewport=.2)
        got = agrees(group, what="new layers")
        assert got["objects"][layered.name]["per_guide"] == 15 and got["objects"][layered.name]["strands"] == 165
        for ob in group:
            core_input(ob, "Guides per Lock", 6)
        got = agrees(group, what="more guides")
        g = got["objects"][duplicate.name]["guides"]
        assert g > 11 and all(got["objects"][ob.name]["guides"] == g for ob in group), got
        more = hs.lock("Another", [(.02, 0, 0), (.02, .003, -.05), (.02, 0, -.1)])
        got = agrees(group, what="a lock added to the section")
        assert all(got["objects"][ob.name]["guides"] == 2 * g for ob in group), got
        more.data.splines[0].points[2].co = (.02, .01, -.14, 1.)
        agrees(group, what="a lock moved")
        bpy.data.objects.remove(more)
        got = agrees(group, what="the lock removed")
        assert all(got["objects"][ob.name]["guides"] == g for ob in group), got
        for ob in group:
            core_input(ob, "Guides per Lock", 4)
        assert agrees(group)["objects"][layered.name]["guides"] == 11
        # what goes to a stand-in: the viewport would not run the stack that renders, or the object isn't evaluated
        md = next(hs._children(duplicate))[0]
        md.show_viewport = False                                      # children only in renders
        got = agrees(group, [duplicate], "children only in renders")
        assert got["objects"][duplicate.name]["shown"] == 11 and got["objects"][duplicate.name]["strands"] == 264
        md.show_viewport = True
        cut = hs._modifier(usual, hs.keep_share_group(), {"Share": 0.4, "Seed": 3})
        cut.show_render = False                                       # thins the viewport only
        assert visible(usual) < 11 * (1 + next(hs._children(usual))[1]["amount"].value)
        got = agrees(group, [usual], "a filter in viewports only")
        assert got["objects"][usual.name]["strands"] == 11 * got["objects"][usual.name]["per_guide"]
        cut.show_render = True                                        # a filter that renders: not counted, as before
        got = agrees(group, [usual], "a filter")
        assert usual.name in got["uncounted"] and got["objects"][usual.name]["at_most"] > 0
        usual.modifiers.remove(cut)
        layered.hide_viewport = True
        agrees(group, [layered], "disabled in viewports")
        layered.hide_viewport = False
        layered.hide_set(True)                                        # the eye: still evaluated, read in place
        agrees(group, (), "the eye off")
        layered.hide_set(False)
        aside = bpy.data.collections.new("Aside")
        bpy.context.scene.collection.children.link(aside)
        homes = list(switched.users_collection)
        for home in homes:
            home.objects.unlink(switched)
        aside.objects.link(switched)
        lc = bpy.context.view_layer.layer_collection.children[aside.name]
        lc.exclude = True
        agrees(group, [switched], "in an excluded collection")
        lc.exclude = False
        aside.hide_viewport = True
        agrees(group, [switched], "in a collection disabled in viewports")
        aside.hide_viewport = False
        lc.hide_viewport = True
        agrees(group, (), "in a collection with its eye off")
        lc.hide_viewport = False
        old = next(hs._children(layered))[0]
        newer = old.node_group
        older = newer.copy()
        older["hs_version"] = 2                                       # a version _shown_per_guide was not checked on
        old.node_group = older
        agrees(group, [layered], "an older Strand Layers")
        old.node_group = newer
        bpy.data.node_groups.remove(older)
        for ob in bpy.context.scene.objects:
            ob.select_set(ob == layered)
        bpy.context.view_layer.objects.active = layered
        bpy.ops.object.mode_set(mode="EDIT")
        agrees(group, [layered], "in Edit Mode")
        bpy.ops.object.mode_set(mode="OBJECT")
        # strands that don't divide evenly by what a guide shows are never read in place
        plans = {ob: hs._count_plan(ob) for ob in group}
        keep = hs._shown_per_guide
        hs._shown_per_guide = lambda inputs, share: 7
        try:
            assert hs._in_place_guides(group, plans) == {}
        finally:
            hs._shown_per_guide = keep
        assert set(hs._in_place_guides(group, plans)) == set(group)
        assert state(group)[1:] == before[1:]                         # no object or hair data left behind
        # evaluations: in place, counting one section evaluates that section alone, each time
        bpy.app.handlers.depsgraph_update_post.append(on_update)
        try:
            bpy.context.evaluated_depsgraph_get()
            rows = {}
            for way in (True, False):
                evaluated.clear()
                t = time.perf_counter()
                for _ in range(3):
                    hs.strand_counts([layered], quiet=True, in_place=way)
                    bpy.context.evaluated_depsgraph_get()                # the update the next step would make
                rows[way] = (time.perf_counter() - t, list(evaluated))
        finally:
            bpy.app.handlers.depsgraph_update_post.remove(on_update)
        # the other section hair that is shown (it reads the section's collection)
        others = [ob.name for ob in bpy.data.objects if ob.type == "CURVES" and ob != layered and ob.visible_get()
                  and ob.modifiers and hs._count_plan(ob) is not None and hs._count_plan(ob)["core"]]
        fast, slow = rows[True][1], rows[False][1]
        assert len(others) >= 3 and fast == [layered.name] * 3, (others, fast)
        assert all(slow.count(n) >= 3 for n in others), (others, slow)
        print(f"in place: 3 counts {rows[True][0]:.3f}s, {len(fast)} evaluations; on stand-ins {rows[False][0]:.3f}s, "
              f"{len(slow)} evaluations ({len(others)} other section hair objects shown)")
        for home in homes:
            home.objects.link(switched)
        aside.objects.unlink(switched)
        bpy.data.collections.remove(aside)
    finally:
        hs._stand_in_counts = real


def test_render_density():
    """Made-up hair again. Shares are found from the counts; what shows is then read off the evaluated hair."""
    assert hs.RENDER_DENSITY_STRANDS == 100000
    a, b = make("Layered"), make("Duplicate")
    bare = hs.hair("Still", guides=4, children=0, clump=0, trim=0)
    render_only = make("Layered")
    maker = next(hs._children(render_only))[0]
    maker.show_viewport = False
    off = make("Layered")
    off.hide_viewport = True
    obs = [a, b, bare, render_only, off]
    seen = [a, b, bare, render_only]
    before = state(obs)
    assert sum(visible(ob) for ob in seen) == 33 + 33 + 11 + 11
    with hs.render_density(obs) as shown:
        assert shown == {"share": 1.0, "strands": 1067, "render_strands": 1067, "full": True}, shown
        assert sum(visible(ob) for ob in seen) == 264 * 3 + 11 and maker.show_viewport
        assert off.hide_viewport and visible(off) == 0                # hidden hair stays hidden
    assert state(obs) == before and sum(visible(ob) for ob in seen) == 88
    # Restored when the block fails.
    try:
        with hs.render_density(obs):
            assert next(hs._children(a))[1]["viewport"].value == 1
            raise KeyError("test")
    except KeyError:
        pass
    assert state(obs) == before and sum(visible(ob) for ob in seen) == 88
    # The guard: the highest share that shows no more than max_strands, one share for all. At the lowest
    # share the layered hair shows 3 strands a guide and the other one: 33 + 11 + 11 here.
    three = [a, b, bare]
    before = state(three)
    for limit in (538, 400, 300, 123, 56, 55):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), hs.render_density(three, max_strands=limit) as shown:
            on = sum(visible(ob) for ob in three)
            assert shown["strands"] == on <= limit and shown["render_strands"] == 539, (limit, shown, on)
            assert not shown["full"] and 0 <= shown["share"] < 1
            assert abs(next(hs._children(a))[1]["viewport"].value - shown["share"]) < 1e-7
            for ob in (a, b):                                         # the next share up is over the limit
                set_share(ob, float(np.nextafter(np.float32(shown["share"]), np.float32(2))))
            assert sum(visible(ob) for ob in three) > limit, (limit, shown)
        assert state(three) == before
        assert "NOT full density" in said.getvalue() and f"{shown['share']:.3f}" in said.getvalue(), said.getvalue()
    said = io.StringIO()
    with contextlib.redirect_stdout(said), hs.render_density(three, max_strands=539) as shown:
        assert shown["full"] and shown["share"] == 1 and sum(visible(ob) for ob in three) == 539
    assert "share 1, all 539 strands" in said.getvalue(), said.getvalue()
    for wrong in (54, 0):
        try:
            with hs.render_density(three, max_strands=wrong):
                raise AssertionError("no share fits")
        except ValueError as e:
            assert "lowest share" in str(e)
        assert state(three) == before
    # Hair that can't be counted: refused under a guard, shown as it is without one.
    custom, filtered = make("Layered"), make("Layered")
    passes(custom)
    hs._modifier(filtered, hs.keep_share_group(), {"Share": 0.4, "Seed": 3})
    before = state([a, custom, filtered])
    try:
        with hs.render_density([a, custom]):
            raise AssertionError("not counted")
    except ValueError as e:
        assert custom.name in str(e)
    assert state([a, custom, filtered]) == before
    with hs.render_density([a, custom], max_strands=None) as shown:
        assert shown == {"share": 1.0, "strands": None, "render_strands": None, "full": True}
        assert visible(a) == visible(custom) == 264
    # Keep Share and Clear Of count as if they removed nothing: never more shows than was said.
    with hs.render_density([a, filtered], max_strands=300) as shown:
        assert visible(a) + visible(filtered) <= shown["strands"] <= 300 and shown["render_strands"] == 528
    assert state([a, custom, filtered]) == before
    # The default guard, on hair with more strands than it lets through: counted, not evaluated, until the block.
    big = hs.hair("Big", guides=4, points=11, trim=0, noise=0, clump=0, frizz=0,
                  layers=dict(layer1=100, layer2=200, viewport=.01))
    assert hs.strand_counts(big, quiet=True)["strands"] == 220000
    with hs.render_density(big) as shown:
        assert shown["strands"] == visible(big) == 99000 and shown["render_strands"] == 220000 and not shown["full"]
    assert visible(big) == 2200


def test_pictures():
    """The add-on's pictures are renders: they show every child, whatever the viewport share."""
    ob = make("Layered")
    inputs = next(hs._children(ob))[1]
    cam = bpy.data.objects.new("Side", bpy.data.cameras.new("Side"))
    bpy.context.scene.collection.objects.link(cam)
    cam.data.type, cam.data.ortho_scale = "ORTHO", .03
    cam.location, cam.rotation_euler = (0., -1., -.05), (math.pi / 2, 0., 0.)

    def picture():
        return hs._flat(cam, {ob.name: (1., 1., 1.)}, (300, 300), alone=True)

    at_working_share = picture()
    assert visible(ob) == 33
    set_share(ob, 1.)
    assert visible(ob) == 264 and np.array_equal(picture(), at_working_share)
    set_share(ob, .125)
    inputs["second"].value = 1                                        # fewer children do change the picture
    ob.update_tag()
    assert picture()[..., 3].sum() < .9 * at_working_share[..., 3].sum()
    inputs["second"].value = 8
    ob.update_tag()
    said = io.StringIO()
    with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(said):
        got = hs.look(cam, directory, hair_objects=[ob])
        assert got["strands"] == 264 and Path(got["pictures"][cam.name]).stat().st_size
        hs.sections(cam, {"Hair": [ob]}, str(Path(directory) / "sections.png"))
    assert said.getvalue().rstrip().endswith("viewport share 1, whatever share the viewport is set to)"), said.getvalue()
    assert "every child shows whatever the viewport share: 264 strands" in said.getvalue(), said.getvalue()
    assert visible(ob) == 33


def test_panel():
    """The Count Strands button of the Hair panel."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    addon = importlib.import_module("scripts")
    addon.register()
    try:
        ob = make("Layered")
        for other in bpy.context.selected_objects:
            other.select_set(False)
        assert not bpy.ops.hair_shapes.strand_counts.poll()
        ob.select_set(True)
        before = state([ob])
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            assert bpy.ops.hair_shapes.strand_counts() == {"FINISHED"}
        assert state([ob]) == before and f"264      11    24        33  0.125  {ob.name}" in said.getvalue()
    finally:
        addon.unregister()


def test_full_report():
    # Even at full viewport density the quick report samples large sections.
    dense = hs.hair("Dense", guides=4, points=11, trim=0, noise=0, clump=0, frizz=0,
                    layers=dict(layer1=10, layer2=80, viewport=1.))
    fine = make("Layered")
    preview = visible(fine)
    quick = hs.report([dense])[dense.name]
    assert quick["checked"] < quick["strands"] == 8800
    full = hs.report([fine, dense], render_density=True)
    for ob, n in [(fine, 264), (dense, 8800)]:
        assert full[ob.name]["strands"] == full[ob.name]["checked"] == n
    assert visible(fine) == preview
    # No remaining strands, so no position attribute is required.
    hs._modifier(fine, hs.keep_share_group(), {"Share": 0., "Seed": 3})
    empty = hs.report([fine], render_density=True)[fine.name]
    assert empty["checked"] == empty["strands"] == 0


def test_section_roots():
    # The second lock starts at the first one's narrow tip. Comparing against the entire
    # grouping would count the first lock's outer guides as growing backwards.
    parent = bpy.data.collections.new("Two sections")
    first = bpy.data.collections.new("First")
    second = bpy.data.collections.new("Second")
    parent.children.link(first)
    parent.children.link(second)
    bpy.context.scene.collection.children.link(parent)
    hs.lock("Short", [(0, 0, 0), (0, 0, -.025), (0, 0, -.05)], collection=first.name)
    hs.lock("Next", [(0, 0, -.05), (0, 0, -.07), (0, 0, -.09)], collection=second.name)
    ob = hs.hair("Short hair", collection=first.name, guides=4, children=0, trim=0, noise=0, frizz=0, clump=0)
    first.name = "Renamed"
    assert hs.grown_from(first) == [ob] and not hs.grown_from(second)
    assert hs.report([ob], shapes=parent.name)[ob.name]["backwards"] == 0
    guides = hs.bake_guides(ob)
    baked = hs.bake(guides)
    assert hs.report([baked], shapes=parent)[baked.name]["backwards"] == 0
    # Without a source, the specified collection is authoritative.
    del baked["hs_source"]
    assert hs.report([baked], shapes=first.name)[baked.name]["backwards"] == 0
    # Up to 1.2.174 the wrong collection gave backwards > 0: the strands' tips lie at the second lock's root. No lock
    # of it lies along them, so their direction is untested, not wrong (1.2.175, tests/direction.py).
    wrong = hs.report([baked], shapes=second.name)[baked.name]
    assert wrong["backwards"] is None and wrong["direction"].startswith("untested: no lock of"), wrong


def test_open_edge():
    """A lock above a flat surface dips through it and then continues past its cut edge."""
    sheet = bpy.data.meshes.new("Sheet")
    sheet.from_pydata([(i * .05, j * .05, 0.) for j in (-1, 0, 1) for i in (-2, -1, 0, 1, 2)], [],
                      [(i, i + 1, i + 6, i + 5) for i in range(10) if i % 5 < 4])
    head = bpy.data.objects.new("Sheet", sheet)
    bpy.context.scene.collection.objects.link(head)
    hs.lock("Edge", [(0., 0., .001), (.04, 0., -.01), (.08, 0., .002), (.105, 0., -.014)],
            radii=.0001, collection="Edge section")
    ob = hs.hair("Edge hair", collection="Edge section", parent=head, guides=4, points=48,
                 children=0, trim=0, noise=0, frizz=0, clump=0)
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    pos = ev.attributes["position"].data
    assert len(ev.curves) > 0
    for curve in ev.curves:
        first = curve.first_point_index
        pts = [pos[i].vector.copy() for i in range(first, first + len(curve.points))]
        # Keep the root and the dip on the surface, and the overhanging tip below it.
        assert abs(pts[0].z - .0005) < 1e-5
        assert min(p.z for p in pts if .03 < p.x < .05) > .0004
        assert pts[-1].x > .104 and pts[-1].z < -.013

    # A closed mesh has no open edges. Its entire surface still protects the body.
    bpy.ops.mesh.primitive_cube_add(size=.2, location=(0., 0., -.1))
    closed = bpy.context.active_object
    other = hs.hair("Closed", collection="Edge section", parent=closed, guides=4, points=48,
                    children=0, trim=0, noise=0, frizz=0, clump=0)
    result = hs.report([other], closed, shapes="Edge section")[other.name]
    assert result["strands"] > 0 and not result["inside"]


def test_split_skin():
    """Hair crosses a split down the middle of the scalp, then hangs off a real open edge."""
    me = bpy.data.meshes.new("Split surface")
    me.from_pydata([(x, y, 0.) for y in (-.05, 0., 0., .05) for x in (-.1, .1)], [],
                   [(0, 1, 3, 2), (4, 5, 7, 6)])
    head = bpy.data.objects.new("Split surface", me)
    bpy.context.scene.collection.objects.link(head)
    hs.lock("Across seam", [(-.06, 0., .001), (.0, 0., -.007), (.08, 0., .002), (.11, 0., -.012)],
            radii=.0001, collection="Split section")
    ob = hs.hair("Over seam", collection="Split section", parent=head, guides=4, points=45,
                 children=0, trim=0, noise=0, frizz=0, clump=0)
    md = ob.modifiers["Keep Out Of Head"]
    md.show_viewport = False
    raw = hs.report([ob], head)[ob.name]
    assert raw["inside"] == raw["strands"] > 0, raw
    md.show_viewport = True
    fixed = hs.report([ob], head)[ob.name]
    assert not fixed["inside"], fixed
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    for curve in ev.curves:
        pts = [p.position.copy() for p in curve.points]
        assert min(p.z for p in pts if abs(p.x) < .02) > .0004
        assert pts[-1].x > .109 and pts[-1].z < -.011
    assert len(me.vertices) == 8 and len(me.polygons) == 2

    # Upgrade in place, even when other hair still uses the previous group.
    original = md.node_group
    older = original.copy()
    older["hs_version"] = 3
    md.node_group = older
    ids = {i.name: i.identifier for i in older.interface.items_tree if getattr(i, "in_out", "") == "INPUT"}
    values = {"Head": head, "Cap": head, "Avoid": None, "Margin": .0007, "Reach": .024}
    for name, value in values.items():
        getattr(md.properties.inputs, ids[name]).value = value
    order = list(ob.modifiers)
    assert hs.update_keep_out(ob) == 1 and hs.update_keep_out([ob]) == 0
    assert md.node_group == original and older["hs_version"] == 3 and list(ob.modifiers) == order
    for name, value in values.items():
        got = getattr(md.properties.inputs, ids[name]).value
        assert abs(got - value) < 1e-8 if isinstance(value, float) else got == value


hs.lock("Lock", [(0, 0, 0), (0, 0.003, -0.05), (0, 0, -0.1)])
for kind in ("Duplicate", "Layered", "Switched"):
    test_counts(kind)
test_flyaways()
test_root_taper()
test_tie()
test_mixed()
test_filtered()
test_strand_counts()
test_in_place()
test_render_density()
test_pictures()
test_full_report()
test_section_roots()
test_open_edge()
test_split_skin()
test_panel()
print("Render-density checks passed")
