# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/density.py."""
import sys
import tempfile
from pathlib import Path

import bpy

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


hs.lock("Lock", [(0, 0, 0), (0, 0.003, -0.05), (0, 0, -0.1)])
for kind in ("Duplicate", "Layered", "Switched"):
    test_counts(kind)
test_mixed()
test_filtered()
test_section_roots()
print("Render-density checks passed")
