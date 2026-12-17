# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/hidden.py.

A hair cap, a tie and a collision proxy are hidden most of the time. An object that is hidden when a file opens has
not been evaluated: its matrix_world is identity and closest_point_on_mesh() raises 'has no evaluated mesh data'.
The tools that read such objects must give the same answers as in the session that made them."""
import math
import os
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import hair_shapes as hs
import shape_tools as shapes

HEAD_CENTRE = Vector((.3, -.2, 1.5))     # off the origin: an identity matrix puts everything in the wrong place
HEAD_RADIUS = .09
CAP_RADIUS = .092
TIE_CENTRE = HEAD_CENTRE + Vector((.11, 0., .02))
BODY_CENTRE = HEAD_CENTRE + Vector((.12, 0., -.17))
BODY_RADIUS = .06
CLEAR = .005


def sphere(name, radius, centre, parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, location=centre, segments=48, ring_count=24)
    ob = bpy.context.active_object
    ob.name = ob.data.name = name
    if parent is not None:
        bpy.context.view_layer.update()
        ob.parent = parent
        ob.matrix_parent_inverse = parent.matrix_world.inverted()
    return ob


def build():
    """a head, on it a cap (disabled in viewports) and a tie (its eye off), and a body in a hidden collection"""
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    head = sphere("Head", HEAD_RADIUS, HEAD_CENTRE)
    cap = sphere("Cap", CAP_RADIUS, HEAD_CENTRE, head)
    existing = cap.data.color_attributes.new("Paint", "FLOAT_COLOR", "POINT")
    existing.data[0].color = (.125, .375, .625, 1.)
    cap.data.color_attributes.active_color = existing
    sphere("Outer", CAP_RADIUS + .01, HEAD_CENTRE)
    hs.lock("Upright", [HEAD_CENTRE + Vector((0., 0., CAP_RADIUS + z)) for z in (0., .01, .03)],
            radii=.0001, collection="Root check")
    hs.hair("Test hair", collection="Root check", guides=4, children=0, trim=0, noise=0, frizz=0, clump=0)
    bpy.ops.mesh.primitive_torus_add(major_radius=.012, minor_radius=.003, location=TIE_CENTRE)
    tie = bpy.context.active_object
    tie.name = "Tie"
    tie.rotation_euler = (0., -math.pi / 2, 0.)
    bpy.context.view_layer.update()
    tie.parent = head
    tie.matrix_parent_inverse = head.matrix_world.inverted()
    body = sphere("Body", BODY_RADIUS, BODY_CENTRE)
    away = bpy.data.collections.new("Away")
    bpy.context.scene.collection.children.link(away)
    for col in list(body.users_collection):
        col.objects.unlink(body)
    away.objects.link(body)
    bpy.context.view_layer.update()
    cap.hide_viewport = True
    tie.hide_set(True)
    bpy.context.view_layer.layer_collection.children["Away"].hide_viewport = True
    bpy.context.view_layer.update()


def test_coverage():
    cap, shell = bpy.data.objects["Cap"], bpy.data.objects["Outer"]
    attrs = cap.data.color_attributes
    before = (list(attrs.keys()), attrs.active_color.name, tuple(attrs["Paint"].data[0].color))
    assert hs.coverage(cap, [shell], name=None) == {"bare": 0., "patches": []}
    bare = hs.coverage(cap, [], name=None)
    assert bare["bare"] == 1. and len(bare["patches"]) == 1
    centre = Vector(bare["patches"][0][1])
    assert (centre - HEAD_CENTRE).length < 1e-4, centre
    assert (list(attrs.keys()), attrs.active_color.name, tuple(attrs["Paint"].data[0].color)) == before
    assert cap.hide_viewport and not cap.visible_get()
    hair = bpy.data.objects["Test hair"]
    checked = hs.report([hair], surface=cap, cap=cap)[hair.name]
    assert checked["checked"] and not checked["inside"] and not checked["off_cap"], checked
    assert checked["root_gap_p95_m"] < .001, checked


def lines():
    """a lock that hangs from the tie straight down through the body"""
    out = []
    for i in range(6):
        a = math.tau * i / 6
        top = TIE_CENTRE + Vector((.02 + .008 * math.cos(a), .008 * math.sin(a), -.01))
        out.append([top + Vector((0., 0., -.01 * k)) for k in range(30)])
    return out


def answers():
    """what the tools say about the cap, the tie and the body: numbers only, to compare before and after reopening"""
    oc, flow = shapes._mods()[1]('blender.ops_curves'), shapes._mods()[1]('blender.flow')
    head, cap, tie, body = (bpy.data.objects[n] for n in ("Head", "Cap", "Tie", "Body"))
    out = []
    p = HEAD_CENTRE + Vector((.2, .03, .01))
    q, n = oc._surface(cap, p)
    out += [*q, *n, *oc._hit(cap, p, Vector((-1., 0., 0.)))]
    out += [oc.head_gap(cap, p), oc._surface_gap(cap, p), *hs._nearest_on(cap, p)]
    c, a, r, foot = oc.tie_frame(tie, cap)
    out += [*c, *a, r, *foot]
    down = [TIE_CENTRE + Vector((.03, 0., -.01 * k)) for k in range(1, 12)]
    up = [TIE_CENTRE + Vector((.03, 0., .01 * k)) for k in range(1, 12)]
    for l in shapes.tie_lines([down[::-1] + up], tie):
        out += [*l[0], *l[-1], len(l)]
    for l in shapes.through_tie(lines(), tie, cap):
        out += [*l[0], *l[1], len(l)]
    for l in oc.rest_on(lines(), body, CLEAR, 0.):
        out += [x for p in l for x in p]
    tris = np.array([[0, 1, 2], [0, 2, 1]])
    pts = np.array([tuple(HEAD_CENTRE + Vector(v)) for v in ((.2, 0., 0.), (.2, .01, 0.), (.2, 0., .01))])
    out += [float(k) for k in flow._outside(pts, None, tris, cap)]
    proxy = shapes.collision_proxy(body, angle=0.)
    out += [*proxy.matrix_world.translation, len(proxy.data.vertices)]
    bpy.data.objects.remove(proxy)
    return out


def test_facts():
    """the answers are the right ones, not only the same ones"""
    oc = shapes._mods()[1]('blender.ops_curves')
    cap, tie, body = (bpy.data.objects[n] for n in ("Cap", "Tie", "Body"))
    q, n = oc._surface(cap, HEAD_CENTRE + Vector((.2, 0., 0.)))
    assert (q - HEAD_CENTRE - Vector((CAP_RADIUS, 0., 0.))).length < 1e-3 and n.x > .99
    c, a, _r, foot = oc.tie_frame(tie, cap)
    assert (c - TIE_CENTRE).length < 1e-6 and a.x > .99
    assert abs((foot - HEAD_CENTRE).length - CAP_RADIUS) < 1e-3
    for l in shapes.through_tie(lines(), tie, cap):
        assert abs((l[0] - HEAD_CENTRE).length - CAP_RADIUS) < 1e-3     # rooted on the cap
    old = lines()
    assert min((p - BODY_CENTRE).length for l in old for p in l) < BODY_RADIUS - .02
    for l in oc.rest_on(old, body, CLEAR, 0.):
        assert min((p - BODY_CENTRE).length for p in l) > BODY_RADIUS + .9 * CLEAR - 1e-3   # laid on the body where it is


build()
test_coverage()
test_facts()
before = answers()
path = os.path.join(tempfile.mkdtemp(), "hidden.blend")
bpy.ops.wm.save_as_mainfile(filepath=path)
bpy.ops.wm.open_mainfile(filepath=path)
cap, tie, body = (bpy.data.objects[n] for n in ("Cap", "Tie", "Body"))
assert not cap.visible_get() and not tie.visible_get() and not body.visible_get()
stale = [ob.name for ob in (cap, tie, body) if np.allclose(np.array(ob.matrix_world), np.eye(4), atol=1e-6)]
try:
    cap.closest_point_on_mesh(Vector())
    unasked = False
except RuntimeError:
    unasked = True
print(f"after reopening: identity matrix_world on {stale or 'none'}; the cap's mesh "
      f"{'is not there to ask' if unasked else 'answers'}")
test_coverage()
test_facts()
after = answers()
assert len(before) == len(after)
assert max(abs(a - b) for a, b in zip(before, after)) < 1e-5, max(abs(a - b) for a, b in zip(before, after))
os.remove(path)
print("Hidden checks passed")
