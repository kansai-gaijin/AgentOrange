# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/flow.py."""
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import shape_tools as shapes


def panels():
    # Two separate strips with identical topology. Both are flat, one has very little contrast.
    me = bpy.data.meshes.new("Panels")
    me.from_pydata([(x + dx, 0, z) for x in (0., .08)
                    for dx, z in ((0., 0.), (.04, 0.), (.04, .1), (0., .1))], [],
                   [(0, 1, 2, 3), (4, 5, 6, 7)])
    ob = bpy.data.objects.new("Reference", me)
    bpy.context.scene.collection.objects.link(ob)
    uv = me.uv_layers.new()
    for i, corner in enumerate(uv.data):
        corner.uv = (.25 if i < 4 else .75, .5)
    img = bpy.data.images.new("Two colours", width=2, height=1)
    img.pixels[:] = [.05, .04, .08, 1., .05, .74, .08, 1.]
    mat = bpy.data.materials.new("Base")
    mat.use_nodes = True
    mat.node_tree.nodes.new('ShaderNodeTexImage').image = img
    me.materials.append(mat)
    bpy.context.view_layer.update()
    ob.location = (1., 0., 0.)   # not yet evaluated
    return ob


def test_sampling(ref):
    opts = dict(texture=False, step=.002, spacing=.012, include_streaks=False, hair_samples=[0])
    lines, info = shapes.flow_lines(ref, **opts, keep_all=True)
    assert info["faces"] == 1 and info["covered"] > .9 and lines
    assert all(1. <= p.x <= 1.041 for line in lines for p in line)
    assert min(map(len, lines)) > 45
    spaced, _ = shapes.flow_lines(ref, **opts, anchor_gap=.025)
    assert len(lines) == len(spaced)
    for a, b in zip(lines, spaced):
        assert len(b) == 5 and (a[0] - b[0]).length < 1e-6 and (a[-1] - b[-1]).length < 1e-6
    _, both = shapes.flow_lines(ref, **dict(opts, hair_samples=[0, 1]))
    assert both["faces"] == 2
    rejected, short = shapes.flow_lines(ref, **opts, min_length=.2)
    assert not rejected and short["covered"] == 0 and short["why"]
    for bad in ([], [-1], [2]):
        try:
            shapes.flow_lines(ref, **dict(opts, hair_samples=bad))
        except ValueError as e:
            assert "hair face" in str(e)
        else:
            raise AssertionError("Accepted a missing colour sample")


def test_distances():
    flow = shapes._mods()[1]("blender.flow")
    points = [Vector((0, 0, 0)), Vector((0, 1, 0)), Vector((1, 1, 0))]
    dd = flow._distances(points, [(0., .25, 0.), (.75, 1., 0.), (1., 1., 0.)])
    assert list(dd) == [.25, .25, 0.]


def test_active_face(ref):
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = ref
    ref.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    import bmesh
    bm = bmesh.from_edit_mesh(ref.data)
    bm.faces.ensure_lookup_table()
    bm.faces[1].select_set(True)
    bm.faces.active = bm.faces[1]
    bmesh.update_edit_mesh(ref.data)
    opts = dict(mask_source='COLOR', keep_all=True, texture=False, spacing=.012)
    assert bpy.ops.hairmesh.flow_curves(min_length=.2, **opts) == {'CANCELLED'}
    assert ref.mode == 'EDIT'
    assert bpy.ops.hairmesh.flow_curves(**opts) == {'FINISHED'}
    curves = bpy.context.active_object.data.splines
    assert curves and all(len(s.points) > 45 for s in curves)
    assert all(p.co.x > 1.075 for s in curves for p in s.points)


if __name__ == "__main__":
    reference = panels()
    test_sampling(reference)
    test_distances()
    test_active_face(reference)
    print("Flow checks passed")
