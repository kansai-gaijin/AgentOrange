# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/reference_cache.py.

The reference trees (1.2.176) on made-up meshes: a ball head, a ball round it standing in for the large sculpt, and
small rings beside it standing in for ties. The tests lower the size limits (pick.REF_SMALL_TRIS and the others) so
that a ball of a few thousand triangles counts as large and the rings as small. Strokes traced in turn on the large
ball and two rings build each tree once, where one tree at a time (1.2.175) built one for every stroke, and trace the
same points. The trees stay under their bounds, and edits, undone edits, a swapped or deleted mesh, explicit clears
and a new file never leave a stale tree."""
import math
import sys
import time
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import shape_tools as shapes

_, get = shapes._mods()
pick = get('blender.pick')
LIMITS = (pick.REF_SMALL_TRIS, pick.REF_SMALL_BUDGET, pick.REF_SMALL_COUNT)
BUILDS = []                                                         # the mesh of every tree built, in order


def counting_builds():
    """count every tree built, and check that no two large trees are ever kept at once"""
    built = pick._build_tree

    def build(me):
        if pick._tris(pick._ref_counts(me)) > pick.REF_SMALL_TRIS:
            assert not any(e.large for e in pick._refs.values()), "a second large tree was built beside the first"
        BUILDS.append(me.name)
        return built(me)
    pick._build_tree = build


def limits(small=1000, budget=1000, count=8):
    pick.REF_SMALL_TRIS, pick.REF_SMALL_BUDGET, pick.REF_SMALL_COUNT = small, budget, count


def ball(name, radius, u=32, v=16, at=(0., 0., 0.)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=radius, matrix=Matrix.Translation(at))
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def ring_mesh(name, major=.02, minor=.004, n=24, m=8, jitter=0., triangles=False):
    """a torus round Y (its hole along the rays), as a tie stands; jitter bends its quads out of their planes"""
    a = np.arange(n) * (math.tau / n)
    b = np.arange(m) * (math.tau / m)
    r = major + minor * np.cos(b)
    co = np.stack([np.outer(np.cos(a), r), np.tile(minor * np.sin(b), (n, 1)), np.outer(np.sin(a), r)], axis=-1)
    co = co.reshape(-1, 3)
    if jitter:
        co = co + np.random.default_rng(7).uniform(-jitter, jitter, co.shape)
    i, j = np.meshgrid(np.arange(n), np.arange(m), indexing='ij')
    quads = np.stack([((i + di) % n) * m + (j + dj) % m for di, dj in ((0, 0), (0, 1), (1, 1), (1, 0))], axis=-1)
    me = bpy.data.meshes.new(name)
    me.from_pydata(co.tolist(), [], quads.reshape(-1, 4).tolist())
    me.update()
    if triangles:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.to_mesh(me)
        bm.free()
        me.update()
    return me


def ring(name, x, **kw):
    ob = bpy.data.objects.new(name, ring_mesh(name, **kw))
    ob.location = (x, 0., 0.)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def ball_rays(x=-.02):
    return [((x, -1., z), (0., 1., 0.)) for z in (.08, .06, .04, .02, 0.)]


def ring_rays(x, dz=0.):
    return [((x + .02 * math.cos(t), -1., .02 * math.sin(t) + dz), (0., 1., 0.)) for t in (.3, .6, .9, 1.2, 1.5)]


def trace(ob, rays):
    return [tuple(p) for p in shapes.reference_path(ob, rays, depth=.002)]


def check_bounds():
    kept = list(pick._refs.values())
    small = [e for e in kept if not e.large]
    assert sum(e.large for e in kept) <= 1, pick.reference_trees()
    assert len(small) <= pick.REF_SMALL_COUNT, pick.reference_trees()
    assert sum(e.tris for e in small) <= pick.REF_SMALL_BUDGET, pick.reference_trees()


def scene():
    head = ball("Head", .09)
    bpy.context.view_layer.update()
    shapes.project(head, "Reference cache test", attach_head=False)
    sculpt = ball("Sculpt", .12, u=64, v=32)                        # 3,968 triangles: large under the test's limits
    a = ring("Tie A", .2)                                           # 384 triangles each: small
    b = ring("Tie B", -.2, major=.021)
    bpy.context.view_layer.update()
    return head, sculpt, a, b


def test_interleaved(sculpt, a, b):
    """one large ball and two rings in turn: each tree built once, and the points traced one tree at a time"""
    order = [(sculpt, ball_rays()), (a, ring_rays(.2)), (b, ring_rays(-.2))] * 4
    results = {}
    for name, (small, budget, count) in (("one at a time", (0, 0, 0)), ("kept", (1000, 1000, 8))):
        limits(small, budget, count)                               # (small 0: every tree is large, kept one at a time as up to 1.2.175)
        shapes.forget_references()
        BUILDS.clear()
        t = time.perf_counter()
        got = [trace(ob, rays) for ob, rays in order]
        took = time.perf_counter() - t
        results[name] = (got, list(BUILDS), took, shapes.reference_trees())
        check_bounds()
        print(f"{name}: {len(BUILDS)} trees built for {len(order)} strokes, {took * 1000:.1f} ms")
    old, new = results["one at a time"], results["kept"]
    assert len(old[1]) == len(order), old[1]                        # (every stroke built its tree again)
    assert new[1] == ["Sculpt", "Tie A", "Tie B"], new[1]
    assert old[0] == new[0], "the strokes traced on kept trees differ"
    fresh = []
    for ob, rays in order:                                          # (every stroke on a tree built for it alone)
        shapes.forget_references()
        fresh.append(trace(ob, rays))
    assert fresh == new[0]
    assert old[3] == [("Tie B", 384, "large")], old[3]
    assert new[3] == [("Sculpt", 3968, "large"), ("Tie A", 384, "small"), ("Tie B", 384, "small")], new[3]


def test_bounds(sculpt):
    """the small trees stay within their count and their triangles, the least recently used going first; a new large
    tree replaces the large one, which goes before the new one is built"""
    limits(1000, 1000, 2)
    shapes.forget_references()
    rings = [ring(f"Ring {k}", .3 + .1 * k) for k in range(4)]
    other = ball("Sculpt 2", .13, u=48, v=24, at=(0., 0., 0.))   # 2,208 triangles: large too
    bpy.context.view_layer.update()

    def names():
        return [n for n, _t, _k in shapes.reference_trees()]
    trace(sculpt, ball_rays())
    trace(rings[0], ring_rays(.3))
    trace(rings[1], ring_rays(.4))
    assert names() == ["Sculpt", "Ring 0", "Ring 1"], names()
    check_bounds()
    trace(rings[2], ring_rays(.5))                                  # (1,152 triangles: over the budget, Ring 0 goes)
    assert names() == ["Sculpt", "Ring 1", "Ring 2"], names()
    check_bounds()
    trace(rings[1], ring_rays(.4))                                  # (used again: now Ring 2 is the oldest)
    trace(rings[3], ring_rays(.6))
    assert names() == ["Sculpt", "Ring 1", "Ring 3"], names()
    limits(1000, 100000, 2)
    trace(rings[0], ring_rays(.3))                                  # (the count alone: Ring 1 goes)
    assert names() == ["Sculpt", "Ring 3", "Ring 0"], names()
    check_bounds()
    BUILDS.clear()
    trace(other, [((-.02, -1., z), (0., 1., 0.)) for z in (.08, .04, 0.)])
    assert BUILDS == ["Sculpt 2"] and names() == ["Ring 3", "Ring 0", "Sculpt 2"], (BUILDS, names())
    check_bounds()
    BUILDS.clear()
    trace(sculpt, ball_rays())                                      # (two large meshes in turn: built each time, as before)
    assert BUILDS == ["Sculpt"] and names() == ["Ring 3", "Ring 0", "Sculpt"], (BUILDS, names())
    for ob in rings + [other]:
        me = ob.data
        bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(me)


def test_edits(sculpt, a, b):
    """an edit is traced as the mesh is now, with Blender told or not; an undone edit comes back; a topology change
    with the same counts is seen; a swapped mesh, a deleted mesh, clears and hiding; moving the object builds nothing"""
    limits(1000, 1000, 8)
    shapes.forget_references()
    rays = ring_rays(.2)
    before = trace(a, rays)
    trace(sculpt, ball_rays())
    me = a.data
    co = np.empty(3 * len(me.vertices), np.float32)
    me.attributes['position'].data.foreach_get('vector', co)
    kept = co.copy()

    def fresh(ob, r):
        shapes.forget_references(ob)
        got = trace(ob, r)
        return got

    for told in (True, False):                                      # (me.update() or not: a script's edit)
        co[1::3] = kept[1::3] + .003                                # (along the rays: each point .003 further)
        me.attributes['position'].data.foreach_set('vector', co)
        if told:
            me.update()
            bpy.context.view_layer.update()
        BUILDS.clear()
        stale = pick.ref_stats['stale']
        got = trace(a, rays)
        assert BUILDS == ["Tie A"] and pick.ref_stats['stale'] == stale + 1, BUILDS
        assert all(abs(p[1] - q[1] - .003) < 1e-4 for p, q in zip(got, before)), (got, before)   # (Depth is toward the head)
        assert got == fresh(a, rays)
        me.attributes['position'].data.foreach_set('vector', kept)   # (as an undo brings it back: in place)
        if told:
            me.update()
        BUILDS.clear()
        assert trace(a, rays) == before and BUILDS == ["Tie A"], BUILDS
    BUILDS.clear()
    assert trace(sculpt, ball_rays()) and BUILDS == [], BUILDS     # (the large tree stayed through all of it)

    # faces changed, every count and position kept: an edge of a bent ring turned
    bent = ring("Bent", .2, jitter=.0006, triangles=True)
    bpy.context.view_layer.update()
    rays = ring_rays(.2)
    first = trace(bent, rays)
    me = bent.data
    tree = pick.reference_bvh(bent)
    hit = tree.ray_cast(bent.matrix_world.inverted() @ Vector(rays[2][0]), Vector(rays[2][1]))
    counts = pick._ref_counts(me)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    edge = next(e for e in bm.faces[hit[2]].edges if len(e.link_faces) == 2)
    bmesh.ops.rotate_edges(bm, edges=[edge], use_ccw=False)
    bm.to_mesh(me)
    bm.free()
    me.update()
    assert pick._ref_counts(me) == counts
    BUILDS.clear()
    turned = trace(bent, rays)
    assert BUILDS == ["Bent"], BUILDS
    assert turned != first and turned == fresh(bent, rays)

    # a mesh swapped under the object (Tie B's ring is a little wider), and deleted
    rays = ring_rays(.2)
    a.data = b.data
    bpy.context.view_layer.update()
    swapped = trace(a, rays)
    assert swapped == fresh(a, rays) and swapped != before
    a.data = bpy.data.meshes["Tie A"]
    assert trace(a, rays) == before
    gone = bent.data
    bpy.data.objects.remove(bent)
    bpy.data.meshes.remove(gone)
    BUILDS.clear()
    trace(b, ring_rays(-.2))                                        # (the next stroke: the deleted mesh's tree goes)
    assert BUILDS == [] and "Bent" not in [n for n, _t, _k in shapes.reference_trees()], shapes.reference_trees()
    root, _P = shapes._current()
    Ray, V3 = get('core.raycast').Ray, get('core.vec3').V3
    ray = Ray(V3(0., 0., 1.), V3(0., 0., -1.))
    assert pick.reference_hit(root, None, ray) is None              # (no reference, or not a mesh: no hit, as before)
    assert pick.reference_hit(root, root, ray) is None

    # hidden, disabled, moved: the same tree, the same points (moved with the object)
    shapes.forget_references()
    shown = trace(a, rays)
    BUILDS.clear()
    a.hide_set(True)
    assert trace(a, rays) == shown
    a.hide_set(False)
    a.hide_viewport = True
    bpy.context.view_layer.update()
    assert trace(a, rays) == shown
    a.hide_viewport = False
    a.location.z += .01
    bpy.context.view_layer.update()
    moved = trace(a, ring_rays(.2, dz=.01))
    assert BUILDS == [], BUILDS
    assert moved == fresh(a, ring_rays(.2, dz=.01))                 # (the kept tree, the object's new place)
    assert all((Vector(p) - Vector(q) - Vector((0, 0, .01))).length < 5e-4 for p, q in zip(moved, shown)), (moved, shown)
    a.location.z -= .01
    bpy.context.view_layer.update()

    # the old calls: reference_bvh, reference_span
    tree = pick.reference_bvh(a)
    assert tree is pick.reference_bvh(a) and tree.ray_cast(Vector((.02, -1., 0.)), Vector((0., 1., 0.)))[0] is not None
    xyz = np.array([v.co for v in a.data.vertices])
    assert abs(pick.reference_span(a) - float(np.linalg.norm(xyz.max(0) - xyz.min(0)))) < 1e-6

    # explicit clears
    trace(b, ring_rays(-.2))
    assert shapes.forget_references(a) == 1 and shapes.forget_references(a.data) == 0
    assert shapes.forget_references() == 1 and shapes.reference_trees() == []
    trace(a, rays)
    pick.clear_caches()                                             # (the add-on off, or a file loaded)
    assert shapes.reference_trees() == []


def test_new_file(a):
    """a new file drops every tree (load_post: live._on_load, pick.clear_caches)"""
    trace(a, ring_rays(.2))
    assert shapes.reference_trees()
    bpy.ops.wm.read_homefile(use_empty=True)
    assert pick._refs == {} and shapes.reference_trees() == []


def peak_mb():
    try:
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + \
                [(n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                                "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                                "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
        c = Counters()
        c.cb = ctypes.sizeof(c)
        current = ctypes.windll.kernel32.GetCurrentProcess
        current.restype = wintypes.HANDLE
        info = ctypes.windll.psapi.GetProcessMemoryInfo
        info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        info(current(), ctypes.byref(c), c.cb)
        return c.PeakWorkingSetSize / 2 ** 20
    except Exception:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


if __name__ == "__main__":
    counting_builds()
    try:
        _head, sculpt, a, b = scene()
        test_interleaved(sculpt, a, b)
        test_bounds(sculpt)
        test_edits(sculpt, a, b)
        test_new_file(a)
    finally:
        pick.REF_SMALL_TRIS, pick.REF_SMALL_BUDGET, pick.REF_SMALL_COUNT = LIMITS
    print(f"Reference cache checks passed (peak {peak_mb():.0f} MB)")
