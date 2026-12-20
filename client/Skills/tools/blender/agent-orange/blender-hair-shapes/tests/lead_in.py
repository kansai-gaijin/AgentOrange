# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/lead_in.py.

Lead In (1.2.171) on a made-up head: a ball 9 cm across, its hair cap a ball 0.3 mm bigger, and two sculpts round
it, one 2.5 cm off the head (a high, full crown) and one 4 mm off it (hair laid flat). Two strokes start either side
of a part on top of the head and run down the sides; Root Rise draws each one's start down to the cap over 8 mm,
which leaves a V the depth of the hair between them. Lead In roots each on the cap under its first point and bends
up into the trace over a few millimetres, every traced point past the bend where it was traced."""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import shape_tools as shapes

CENTRE = Vector((0., 0., 1.5))
HEAD = .09
CAP = HEAD + .0003
HIGH = .025                                                          # the full crown's sculpt, this far off the head
LOW = .004                                                           # the flat one
R = .003                                                             # Lead In's radius
STEP = .003                                                          # the traced points, this far apart on the sculpt


def ball(name, radius, rings=96):
    """a ball with its poles front and back (on Y), so its rings run over the top of the head and down the sides. The
    head and cap get faces 1.5 mm across, as a scanned scalp's are: on faces 6 mm across the closest point of the cap
    to hair 25 mm over it is a corner of a face, not the point under it"""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=rings, v_segments=rings // 2, radius=radius,
                              matrix=Matrix.Translation(CENTRE) @ Matrix.Rotation(math.pi / 2, 4, 'X'))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def rays(side, half, off, count=30, y=0.):
    """rays onto a sculpt `off` over the head: a stroke from `half` beside a part over the top down one side (`y`
    along the part: tilted that far forward)"""
    out = []
    for k in range(count):
        a = side * (half / (HEAD + off) + k * STEP / (HEAD + off))
        d = Vector((math.sin(a), y / (HEAD + off), math.cos(a))).normalized()
        out.append((CENTRE + .4 * d, -d))
    return out


def off_cap(cap, p):
    return (p - CENTRE).length - CAP


def along(points):
    s = [0.]
    for a, b in zip(points, points[1:]):
        s.append(s[-1] + (b - a).length)
    return s


def height_at(cap, points, x):
    """how far over the cap a stroke lies where it first gets `x` out from the middle of the head"""
    for a, b in zip(points, points[1:]):
        if abs(a.x) <= x <= abs(b.x):
            t = (x - abs(a.x)) / max(abs(b.x) - abs(a.x), 1e-12)
            return off_cap(cap, a.lerp(b, t))
    return off_cap(cap, points[-1])


def turns(points):
    """the angle in degrees between each pair of neighbouring segments"""
    out = []
    for a, b, c in zip(points, points[1:], points[2:]):
        u, v = b - a, c - b
        if u.length > 1e-9 and v.length > 1e-9:
            out.append(math.degrees(u.angle(v)))
    return out


def test_default(sculpt, cap):
    """lead_in=0 places a stroke as before, Root Rise or not"""
    for rise in (0., .008):
        a = shapes.reference_path(sculpt, rays(-1, .0007, HIGH), rise=rise, max_height=.03, cap=cap)
        b = shapes.reference_path(sculpt, rays(-1, .0007, HIGH), rise=rise, max_height=.03, cap=cap, lead_in=0.)
        assert a == b


def test_high(sculpt, cap):
    """a stroke off a full crown: the root on the cap under the first point, the bend no wider than R, every traced
    point past it as traced, nothing over the trace and no kink"""
    ray = rays(-1, .0007, HIGH)
    plain = shapes.reference_path(sculpt, ray, max_height=.03, cap=cap)
    rose = shapes.reference_path(sculpt, ray, rise=.008, max_height=.03, cap=cap)
    rep = []
    got = shapes.reference_path(sculpt, ray, max_height=.03, cap=cap, lead_in=R, report=rep)
    did = rep[0]
    assert did["root"] == "lead_in" and abs(did["radius"] - R) < 1e-6 and did["left"] == 0., did
    assert abs(did["root_from"] - off_cap(cap, plain[0])) < 2e-4, (did, off_cap(cap, plain[0]))
    # the root: on the cap right under the first traced point
    assert abs(off_cap(cap, got[0])) < 2e-4 and (got[0] - CENTRE).angle(plain[0] - CENTRE) < 3e-3, (got[0], plain[0])
    # every traced point kept; those past the bend exactly where they were traced
    s = along(plain)
    kept = sum(1 for v in s if v >= R)
    assert len(got) == len(plain) + did["added"], (len(got), len(plain), did)
    assert got[-kept:] == plain[-kept:]
    assert did["lowered"] == len(plain) - kept and did["lowered_max"] <= R + 1e-6, did
    # nothing in the lead over the trace's height, and it climbs all the way up without a dip
    lead = got[:len(got) - kept + 1]
    heights = [off_cap(cap, p) for p in lead]
    top = off_cap(cap, plain[0])
    assert max(heights) <= top + 1e-4, (heights, top)
    assert all(b >= a - 1e-4 for a, b in zip(heights, heights[1:])), heights
    # no kink on the way up, the bend or into the trace
    assert max(turns(got[:len(got) - kept + 3])) < 25., turns(got)
    # the V between two strokes: how high the hair stands 1 to 6 mm out from the part
    near = [height_at(cap, got, .0007 + k * .001) for k in range(1, 7)]
    risen = [height_at(cap, rose, .0007 + k * .001) for k in range(1, 7)]
    print("Lead In heights", [round(h * 1000, 1) for h in near], "Root Rise", [round(h * 1000, 1) for h in risen])
    assert min(near) > .9 * top and risen[2] < .5 * top, (near, risen, top)
    return got


def test_part(sculpt, cap):
    """strokes either side of a part 1.4 mm wide and of one 1 cm wide stay on their sides, roots that far apart"""
    for half in (.0007, .005):
        left = shapes.reference_path(sculpt, rays(-1, half, HIGH), max_height=.03, cap=cap, lead_in=R)
        right = shapes.reference_path(sculpt, rays(1, half, HIGH), max_height=.03, cap=cap, lead_in=R)
        assert max(p.x for p in left) < 0. < min(p.x for p in right), half
        gap = (right[0] - left[0]).length
        assert abs(gap - 2 * half * CAP / (HEAD + HIGH)) < .0004, (half, gap)
        for a, b in zip(left, right):
            assert abs(a.x + b.x) < 1e-5 and abs(a.z - b.z) < 1e-5     # mirror images


def test_low(sculpt, cap):
    """hair 4 mm thick: the bend's radius no more than half its height"""
    rep = []
    plain = shapes.reference_path(sculpt, rays(-1, .0007, LOW), cap=cap)
    got = shapes.reference_path(sculpt, rays(-1, .0007, LOW), cap=cap, lead_in=R, report=rep)
    did = rep[0]
    assert did["radius"] <= .5 * did["root_from"] + 1e-6, did
    assert abs(off_cap(cap, got[0])) < 2e-4 and did["left"] == 0., did
    kept = sum(1 for v in along(plain) if v >= did["radius"])
    assert got[-kept:] == plain[-kept:]
    assert max(turns(got[:len(got) - kept + 3])) < 25., turns(got)


def test_flow(sculpt, cap):
    """place_flow() and place_sheet() take lead_in too"""
    line = shapes.reference_path(sculpt, rays(-1, .0007, HIGH), max_height=.03, cap=cap)
    rep = []
    got = shapes.place_flow(line, cap=cap, lead_in=R, report=rep)
    assert rep[0]["root"] == "lead_in" and rep[0]["added"] > 0 and abs(off_cap(cap, got[0])) < 2e-4, rep
    mirror = [Vector((-p.x, p.y, p.z)) for p in line]
    out, info = shapes.place_sheet([line, mirror], cap=cap, lead_in=R)
    assert len(out) == 2 and info["lead_in"] == 2 and info["through"] == 0 and len(info["lines"]) == 2, info
    assert 0. < info["moved_max"] <= R + 1e-6 and info["rises"] == 0, info
    # flow_group(placement=) places each sheet so: lines as if traced off the sculpt, one sheet of four
    flow = shapes._mods()[1]('blender.flow')
    sheet = [shapes.reference_path(sculpt, rays(-1, .0007, HIGH, 20, y), max_height=.03, cap=cap)
             for y in (-.006, -.002, .002, .006)]
    trace = flow.trace
    flow.trace = lambda *a, **k: ([list(l) for l in sheet], {"lines": len(sheet)})
    try:
        got = shapes.flow_group(None, "Lead group", segs=2, root_end="HIGHER", root_gap=0.,
                                placement=dict(cap=cap, lead_in=R))
    finally:
        flow.trace = trace
    assert len(got["curves"]) == 4 and got["lead_in"] == 4 and got["through"] == 0, got
    project = shapes._current()[1]
    coords = shapes._mods()[1]('blender.coords')
    for c in got["curves"]:
        root = Vector(coords.to_blender(project.items[c].anchors[0].pos))
        assert abs(off_cap(cap, root)) < 2e-4, (c, off_cap(cap, root))
    shapes.delete(["Lead group"])


def test_errors(sculpt, cap):
    ray = rays(-1, .0007, HIGH)
    for kw in (dict(lead_in=-.001), dict(lead_in=.06), dict(lead_in=R, rise=.008),
               dict(lead_in=R, root_on_cap=True)):
        try:
            shapes.reference_path(sculpt, ray, cap=cap, **kw)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Accepted {kw}")
        try:
            shapes.place_flow([Vector(o + .3 * d) for o, d in ray], cap=cap, **kw)
        except ValueError:
            pass
        else:
            raise AssertionError(f"place_flow accepted {kw}")
    line = [Vector(o + .3 * d) for o, d in ray]
    try:
        shapes.place_sheet([line, line], cap=cap, lead_in=R, off_skin=.002)
    except TypeError:
        pass
    else:
        raise AssertionError("Took a Root On Cap setting with lead_in")


if __name__ == "__main__":
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    head = ball("Head", HEAD, 384)
    cap = ball("Cap", CAP, 384)
    high = ball("High", HEAD + HIGH)
    low = ball("Low", HEAD + LOW)
    bpy.context.view_layer.update()
    shapes.project(head, "Lead in test")
    test_default(high, cap)
    test_high(high, cap)
    test_part(high, cap)
    test_low(low, cap)
    test_flow(high, cap)
    test_errors(high, cap)
    print("Lead in checks passed")
