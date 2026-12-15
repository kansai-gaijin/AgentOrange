# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/density.py."""
import sys
import tempfile
from pathlib import Path

import bpy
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
    live = {ob: next(hs._children(ob))[1] for ob in (regular, filtered)}
    visibility = [m.show_viewport for m in regular.modifiers]
    assert hs._layer_guide_counts(live) == {regular: 11}
    assert visibility == [m.show_viewport for m in regular.modifiers]
    original = hs._render_strands(filtered)
    assert 0 < original < 264
    before, after = hs.game_budget([regular, filtered], (264 + original) // 2)
    assert before == 264 + original
    assert after == hs._render_strands(regular) + hs._render_strands(filtered)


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
    assert hs.report([baked], shapes=second.name)[baked.name]["backwards"] > 0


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
test_full_report()
test_section_roots()
test_open_edge()
test_split_skin()
print("Render-density checks passed")
