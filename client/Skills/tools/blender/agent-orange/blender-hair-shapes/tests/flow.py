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


def test_guided(ref):
    field = shapes.flow_field(ref, texture=False, hair_only=False)
    pins = [(1.01, 0., .011), (1.02, .001, .066), (1.03, 0., .082)]
    lines, info = shapes.flow_lines(field, guides=[pins], step=.004)
    assert len(lines) == 1 and info['guided'] and info["covered"] is None
    line = lines[0]
    assert len(line) > 18 and (line[0] - Vector(pins[0])).length < 1e-6
    assert (line[-1] - Vector(pins[-1])).length < 1e-6
    assert min((p - Vector((1.02, 0., .066))).length for p in line) < 1e-6
    assert max(abs(p.y) for p in line) < 1e-6
    # Repeating the trace with the other end first must keep its direction.
    reverse, _ = shapes.flow_lines(field, guides=[pins[::-1]], step=.004)
    assert (reverse[0][0] - line[-1]).length < 1e-6
    auto, info = shapes.flow_lines(field, spacing=.012)
    assert auto and not info.get("guided") and info["covered"] > .9
    for bad in ([pins[0]], [pins[0], pins[0]], [pins[0], (1.06, 0., .05)], [pins[0], (1.09, 0., .05)]):
        try:
            shapes.flow_lines(field, guides=[bad], reach=.005)
        except ValueError as e:
            assert 'Guide 1' in str(e)
        else:
            raise AssertionError("Accepted a missing pin or bridged a gap")
    guide = shapes._mods()[1]('blender.flow').curve_object([line], 'Pins')
    bpy.ops.object.select_all(action='DESELECT')
    guide.select_set(True)
    ref.select_set(True)
    bpy.context.view_layer.objects.active = ref
    result = bpy.ops.hairmesh.flow_curves(guided=True, texture=False, hair_only=False, step=.002)
    assert result == {'FINISHED'} and len(bpy.context.active_object.data.splines[0].points) >= len(line)


def test_conform():
    import numpy as np
    flow = shapes._mods()[1]('blender.flow')
    # Two sloping panels meeting at a ridge above the straight chord.
    xyz = np.array([(x, y, z) for x, z in ((0., 0.), (.01, .004), (.02, 0.)) for y in (0., .01)])
    tri = np.array([(0, 2, 3), (0, 3, 1), (2, 4, 5), (2, 5, 3)])
    field = flow.Field(xyz, tri, np.tile((1., 0., 0.), (6, 1)))
    pins = [(.001, .005, .0004), (.019, .005, .0004)]
    full, soft = [field.guided(pins, .01, 0., .01, weight) for weight in (1., .3)]
    assert len(full) == len(soft) == 3 and full[0] == soft[0] and full[2] == soft[2]
    assert full[1].z > soft[1].z > .0004
    try:
        field.guided(pins, .01, 0., .001, 0.)
    except ValueError as e:
        assert 'Snap Distance' in str(e)
    else:
        raise AssertionError("A relaxed span ignored Snap Distance")


if __name__ == "__main__":
    reference = panels()
    test_sampling(reference)
    test_distances()
    test_active_face(reference)
    test_guided(reference)
    test_conform()
    print("Flow checks passed")
