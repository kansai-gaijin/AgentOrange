# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/reference.py."""
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import shape_tools as shapes


def test_fit():
    ref = bpy.context.active_object
    ref.matrix_world = Matrix.Translation((0.5, -1.2, 0.9)) @ Matrix.Rotation(-0.6, 4, 'Y')
    bpy.context.view_layer.update()
    before = ref.matrix_world.copy()
    move = Matrix.Translation((0.4, 0.8, 0.3)) @ Matrix.Rotation(0.54, 4, 'X') @ Matrix.Scale(0.35, 4)
    points = [before @ ref.data.vertices[i].co for i in (0, 1, 3, 6)]
    target = [move @ p for p in points]
    fitted, info = shapes.fit_reference(ref, points, target)
    bpy.context.view_layer.update()
    assert fitted.data == ref.data and ref.matrix_world == before
    assert fitted.hide_get() and fitted.hide_render and bpy.context.active_object == ref
    assert abs(info['scale'] - 0.35) < 1e-6 and info['rms_mm'] < 0.001
    for v in ref.data.vertices:
        assert (fitted.matrix_world @ v.co - move @ before @ v.co).length < 1e-5
    count = len(bpy.data.objects)
    for p in (points[:2], points[:3], [points[0]] * 4, [Vector((i, i, i)) for i in range(4)]):
        try:
            shapes.fit_reference(ref, p, target)
        except ValueError:
            continue
        raise AssertionError("Accepted incomplete or collinear landmarks")
    assert len(bpy.data.objects) == count


def test_trace():
    head = bpy.context.active_object
    head.matrix_world = Matrix.Identity(4)
    bpy.context.view_layer.update()
    original = head.matrix_world.copy(), head.parent, dict(head.items())
    shapes.project(head, "Projection test", attach_head=False)
    assert (head.matrix_world, head.parent, dict(head.items())) == original
    ref = bpy.data.objects.new("Reference", head.data)
    bpy.context.scene.collection.objects.link(ref)
    ref.matrix_world = Matrix.Translation((0, 0, .2)) @ head.matrix_world
    bpy.context.view_layer.update()
    rays = [((x, 0, 3), (0, 0, -1)) for x in (-.5, -.25, -.24, 0., .5)]
    pts = shapes.reference_path(ref, rays, depth=.02, rise=.1)
    assert len(pts) == len(rays)
    assert abs(pts[0].z - 1.) < 1e-5 and abs(pts[-1].z - 1.18) < 1e-5
    assert all(abs(p.x - ray[0][0]) < 1e-5 for p, ray in zip(pts, rays))
    limited = shapes.reference_path(ref, rays, depth=.02, max_height=.09)
    assert all(abs(p.z - 1.09) < .001 for p in limited)
    cap = bpy.data.objects.new("Scalp", head.data)
    bpy.context.scene.collection.objects.link(cap)
    cap.location.z = -.04
    cap.hide_set(True)
    bpy.context.view_layer.update()
    limited = shapes.reference_path(ref, rays, depth=.02, max_height=.09, rise=.1, cap=cap)
    assert abs(limited[0].z - .96) < .001
    flow = shapes.reference_path(ref, rays)
    placed = shapes.place_flow(flow, cap=cap, depth=.02, rise=.1)
    assert len(placed) == len(flow)
    assert abs(placed[0].z - .96) < .001 and abs(placed[-1].z - 1.18) < .001
    raised = [p.copy() for p in flow]
    raised[2].z += .05
    eased = shapes.place_flow(raised, relax=2)
    assert len(eased) == len(raised) and flow[0] == eased[0] and flow[-1] == eased[-1]
    assert flow[2].z < eased[2].z < raised[2].z
    assert all(abs(p.z - 1.05) < .001 for p in limited[1:])
    try:
        shapes.reference_path(ref, rays + [((20, 0, 3), (0, 0, -1))])
    except ValueError as e:
        assert 'Ray 5' in str(e)
    else:
        raise AssertionError("A missed sample was dropped")
    _, get = shapes._mods()
    pick = get('blender.pick')
    parent = bpy.data.objects.new("Reference frame", None)
    parent.location = (1., 2., 3.)
    ref.parent = parent
    ref.matrix_parent_inverse = Matrix.Translation((-1., 0., 0.))
    # Neither of the new parent transforms has been evaluated by Blender.
    assert (pick.reference_matrix(ref).translation - Vector((0., 2., 3.2))).length < 1e-5
    _, project = shapes._current()
    vectors = [get('core.vec3').V3(*p) for p in pts]
    stroke = get('core.freehand').strokeCurve(project, vectors, keep_all=True)
    assert len(stroke.anchors) == len(rays)


def test_through():
    """Follow the outer faces of a layered lock from either view, even at a long orthographic distance."""
    import bmesh
    data = bpy.data.meshes.new("Layers")
    bm = bmesh.new()
    for z in (-.5, .5):
        bmesh.ops.create_cube(bm, size=2., matrix=Matrix.Translation((0, 0, z)))
    bm.to_mesh(data)
    bm.free()
    ref = bpy.data.objects.new("Lock", data)
    bpy.context.scene.collection.objects.link(ref)
    ref.location = (3., 0., 2.)
    ref.scale = (.6, 1.2, .4)
    ref.hide_set(True)
    bpy.context.view_layer.update()
    rays = [((x, 0., 500.), (0., 0., -2.)) for x in (2.8, 3., 3.2)]
    for t in (0., .25, .5, 1.):
        front = shapes.reference_path(ref, rays, through=t)
        back = shapes.reference_path(ref, [((p[0], 0., -5.), (0., 0., 1.)) for p, d in rays], through=1. - t)
        assert len(front) == len(back) == len(rays)
        for a, b, (p, d) in zip(front, back, rays):
            assert (a - Vector((p[0], 0., 2.6 - 1.2 * t))).length < .0001, a
            assert (a - b).length < .0001
    for t in (-.1, 1.01, float("nan")):
        try:
            shapes.reference_path(ref, rays, through=t)
        except ValueError as e:
            assert "Through Reference" in str(e)
        else:
            raise AssertionError("Accepted an invalid depth fraction")


def test_smooth_depth():
    """An isolated ridge moves along the ray. The stroke, point count and both ends stay put."""
    import bmesh
    data = bpy.data.meshes.new("Ridged mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.)
    bmesh.ops.create_cube(bm, size=.2, matrix=Matrix.Translation((0., 0., 1.)))
    bm.to_mesh(data)
    bm.free()
    ref = bpy.data.objects.new("Ridge", data)
    bpy.context.scene.collection.objects.link(ref)
    ref.location.z = .2
    rays = [((x, 0., 4.), (0., 0., -2.)) for x in (-.5, -.25, 0., .25, .5)]
    raw = shapes.reference_path(ref, rays)
    smooth = shapes.reference_path(ref, rays, smooth_depth=4)
    assert len(smooth) == len(raw) == len(rays)
    assert raw[0] == smooth[0] and raw[-1] == smooth[-1]
    assert 1.2 < smooth[2].z < raw[2].z - .04
    assert all(a.xy == b.xy for a, b in zip(raw, smooth))
    raised = shapes.reference_path(ref, rays, smooth_depth=4, rise=.01, depth=.02)
    assert abs(raised[0].z - 1.) < 1e-5 and abs(raised[2].z - smooth[2].z + .02) < 1e-5
    _, get = shapes._mods()
    V = get("core.vec3").V3
    fair = get("core.freehand").smoothDepth
    points = [V(x, 0., x * 2.) for x in (0., .01, .35, .36, 1.)]
    ds = [V(0., 0., -1.) for _ in points]
    result = fair(points, ds, [1.] * 5, 12)
    assert all(a.distanceTo(b) < 1e-8 for a, b in zip(points, result))
    points[2].z = 40.
    assert fair(points, ds, [1., 1., None, 1., 1.], 3) == points
    ds[2] = V(1., 0., 0.)
    assert fair(points, ds, [1.] * 5, 3) == points
    limit = get("core.freehand").limitDepthSlope
    assert limit(points, ds, [1.] * 5, 2.) == points
    ds[2] = ds[1]
    assert limit(points, ds, [1., 1., None, 1., 1.], 2.) == points


def test_view_clearance():
    """The lock goes over the visible shoulder on either side. Ease the push past its outline."""
    ref = bpy.data.objects.new("Wider than head", bpy.data.objects['Cube'].data)
    bpy.context.scene.collection.objects.link(ref)
    ref.scale = (2., 1., .9)
    bpy.context.view_layer.update()
    for side in (-1, 1):
        rays = [((x, 0., side * 4.), (0., 0., -side)) for x in (0., .4, .8, .99, 1.02, 1.8)]
        raw = shapes.reference_path(ref, rays)
        moved = shapes.reference_path(ref, rays, clearance=.03)
        assert all(abs(p.z * side - .9) < 1e-5 for p in raw)
        assert all(abs(p.z * side - 1.03) < 1e-5 for p in moved[:4])
        assert .9 < moved[4].z * side < 1.03
        assert moved[-1] == raw[-1]
        assert all(a.xy == b.xy for a, b in zip(raw, moved))
        rooted = shapes.reference_path(ref, rays, clearance=.03, rise=.02, depth=.01)
        assert abs(rooted[0].z * side - 1.) < 1e-5
        assert abs(rooted[1].z * side - 1.02) < 1e-5
    try:
        shapes.reference_path(ref, rays, clearance=.01, max_height=.02)
    except ValueError as e:
        assert "Max Height" in str(e)
    else:
        raise AssertionError("Accepted conflicting height and view constraints")

    # At the head's outline the reference switches to a sheet much farther away.
    data = bpy.data.meshes.new("Step")
    data.from_pydata([(x, y, z) for a, b, z in ((0., 1., .9), (1., 2., .4))
                      for x, y in ((a, -1.), (b, -1.), (b, 1.), (a, 1.))], [],
                     [(0, 1, 2, 3), (4, 5, 6, 7)])
    step = bpy.data.objects.new("Step", data)
    bpy.context.scene.collection.objects.link(step)
    bpy.context.view_layer.update()
    rays = [((x, 0., 4.), (0., 0., -1.)) for x in (.8, .99, 1.01, 1.12, 1.8)]
    raw = shapes.reference_path(step, rays)
    moved = shapes.reference_path(step, rays, clearance=.03)
    assert abs(raw[2].z - .4) < 1e-5
    assert moved[1].z > moved[2].z > 1.0
    assert moved[2].z > moved[3].z > moved[4].z and moved[-1] == raw[-1]
    assert all(a.xy == b.xy for a, b in zip(raw, moved))

    # Keep the projected path across a depth discontinuity, even when the last hit is on the far side.
    limited = shapes.reference_path(step, rays[:-1], depth_slope=1.)
    assert len(limited) == 4 and all(a.xy == b.xy for a, b in zip(raw, limited))
    assert all(abs(v.z - z) < 1e-5 for v, z in zip(limited, [.9, .9, .88, .77]))
    reverse = shapes.reference_path(step, reversed(rays[:-1]), depth_slope=1.)
    assert all((a - b).length < 1e-5 for a, b in zip(limited, reversed(reverse)))
    smooth = shapes.reference_path(step, rays[:-1], depth_slope=1., smooth_depth=4)
    assert smooth[-1] == limited[-1] and smooth[0] == limited[0]
    for value in (-1., 101., float('nan')):
        try:
            shapes.reference_path(step, rays, depth_slope=value)
        except ValueError as e:
            assert 'Depth Slope' in str(e)
        else:
            raise AssertionError("Accepted invalid slope")

    # Looking into an opening, the far wall faces away. Stay level with the near lip.
    from mathutils.bvhtree import BVHTree
    _, get = shapes._mods()
    distance = get("blender.ops_draw")._clearance_distance
    bvh = BVHTree.FromPolygons([(x, y, z) for high, z in ((0., 1.), (1., -1.))
                                for x, y in ((-1., -1.), (high, -1.), (high, 1.), (-1., 1.))],
                               [(0, 1, 2, 3), (7, 6, 5, 4)])
    direction = Vector((0., 0., -1.))
    assert abs(distance(bvh, Vector((.05, 0., 4.)), direction, 4., .03) - 3.) < 1e-5
    assert abs(distance(bvh, Vector((.8, 0., 4.)), direction, 4., .03) - 5.) < 1e-5
    # A point outside the silhouette can have a negative nearest-face gap at an open rim.
    # Once the ray is clear, lifting it should move only by the requested depth.
    V = get("core.vec3").V3
    _, project = shapes._current()
    pts, ns, gaps = [V(1.2, 0., .4)], [V(1., 0., 0.)], [-.2]
    under = lambda p: (V(1., 0., 0.), -.2)
    get("blender.ops_draw").adjust_reference(project, pts, ns, gaps, [V(0., 0., -1.)], under, 0, 0., .03)
    assert gaps == [.2] and ns[0].x == -1.


def test_open_rim():
    """A whole projected lock can pass outside a cut edge without hitting any head faces."""
    from types import SimpleNamespace
    _, get = shapes._mods()
    pick, draw = get("blender.pick"), get("blender.ops_draw")
    V = get("core.vec3").V3
    _, closed = shapes._current()
    assert pick.head_rim(closed) is None
    head = SimpleNamespace(id=91)
    tm = SimpleNamespace(pos=[V(x, y, 1.) for x, y in ((-1., -1.), (1., -1.), (1., 1.), (-1., 1.))],
                         index=[0, 1, 2, 0, 2, 3])
    project = SimpleNamespace(S=SimpleNamespace(scale=2.), head=head,
                              _memo={'head_trimesh': ((id(head), head.id), tm)})
    edges = pick.head_rim(project)
    assert len(edges[0]) == 4 and pick.head_rim(project) is edges
    assert not pick.rim_clearance(edges, (0., 0., .9), (0., 0., -1.), .02)
    # Two separate triangles that meet along their full diagonal are still a sheet.
    split = SimpleNamespace(pos=[tm.pos[i] for i in tm.index], index=list(range(6)))
    split_project = SimpleNamespace(head=head, _memo={'head_trimesh': ((id(head), head.id), split)})
    rim = pick.head_rim(split_project)
    assert len(rim[0]) == 4 and not pick.rim_clearance(rim, (0., 0., .9), (0., 0., -1.), .02)
    # A real slit is open even if narrower than the intended clearance.
    split.pos[3] = V(-1., -.9999, 1.)
    split_project._memo.pop("head_rim")
    assert len(pick.head_rim(split_project)[0]) == 6
    pts = [V(1.02, y, .9) for y in (-.25, 0., .25)]
    directions = [V(0., 0., -1.)] * len(pts)
    moved = draw.clear_reference(project, pts, directions, [-.1] * len(pts), .02)
    assert len(moved) == len(pts)
    for a, b in zip(pts, moved):
        assert (a.x, a.y) == (b.x, b.y) and abs(b.z - 1.02) < 1e-6
    push = pick.rim_clearance
    assert 0. < push(edges, (1.06, 0., .9), (0., 0., -1.), .02) < .12
    assert not push(edges, (1.09, 0., .9), (0., 0., -1.), .02)
    assert not push(edges, (1.01, 0., 1.03), (0., 0., -1.), .02)
    assert not push(edges, (1.01, 0., .9), (0., 0., 1.), .02)
    assert abs(push(edges, (1.01, 0., 1.), (0., 1., 0.), .02) - 1.02) < 1e-6


def test_past_cap_edge():
    """A side lock can pass the hairline and then fall below the open scalp."""
    me = bpy.data.meshes.new("Open scalp")
    me.from_pydata([(-.5, -.5, 1.), (.5, -.5, 1.), (.5, .5, 1.), (-.5, .5, 1.)], [], [(0, 1, 2, 3)])
    cap = bpy.data.objects.new("Open scalp", me)
    bpy.context.scene.collection.objects.link(cap)
    bpy.context.view_layer.update()
    line = [Vector(p) for p in ((0., 0., 1.1), (.25, 0., 1.1), (.6, 0., 1.), (.7, 0., .94), (.9, .9, .7))]
    placed = shapes.place_flow(line, cap=cap, rise=.05)
    assert len(placed) == len(line) and abs(placed[0].z - 1.) < 1e-5
    assert all((a - b).length < 1e-5 for a, b in zip(line[1:], placed[1:])), placed
    # Root Rise still lands on the boundary. The shared diagonal remains part of the scalp.
    outside = shapes.place_flow(line[::-1], cap=cap, rise=.05)
    assert (outside[0] - Vector((.5, .5, 1.))).length < 1e-5
    below = shapes.place_flow([line[0], Vector((.1, .1, .96))], cap=cap, rise=.05)
    assert abs(below[-1].z - 1.) < 1e-5


def test_narrow_roots():
    """Retain a fan's closely spaced, distinct columns through conversion."""
    import math
    with shapes.batch():
        for closed in (False, True):
            group = shapes.group("Ring" if closed else "Fan")
            curves = []
            for i in range(7):
                angle = math.tau * i / 7
                x, y = (math.cos(angle), math.sin(angle)) if closed else (i - 3, 0)
                line = [(x * width, y * width, 1 + h) for h, width in
                        [(0, .0006), (.14, .012), (.27, .035), (.44, .065)]]
                curves.append(shapes.curve(group, line))
            shapes.walls(curves, closed=closed, segs=6, bulge=0)
    meshes = shapes.convert(groups=['Fan', 'Ring'])
    assert len(meshes) == 2
    for ob in meshes:
        segments = (7 if ob.get('hairmesh_group') == 'Ring' else 6) * 6
        assert ob['hs_roots'] == segments, (ob.name, ob['hs_roots'])
        me = ob.data
        assert all(len(f.vertices) == 4 for f in me.polygons)
        assert sum(v.value == 1 for v in me.attributes['hs_row'].data) == segments + (ob['hairmesh_group'] == 'Fan')


def test_subset_conversion():
    """Temporary ticks restore even on cancellation, without rebuilding existing locks."""
    _, get = shapes._mods()
    live = get("blender.live")
    root, project = shapes._current()
    step = project.settings.step
    old = {k: [v.co[:] for v in col.objects[0].data.vertices] for k, col in shapes.sections().items()}
    with shapes.batch():
        with shapes.batch():
            group = shapes.group("Alongside", loop_step=.01)
            ids = [shapes.curve(group, [(x, 0., 1.), (x, .1, 1.1), (x, .1, 1.2)]) for x in (.2, .21)]
            shapes.walls(ids)
    assert project.settings.step == step and project.items[group].conv['step'] == .01
    original = list(project.settings.convChecked)
    builds = live.builds.get(root.name, 0)
    shapes.convert([group])
    assert project.settings.convChecked == original
    assert live.builds.get(root.name, 0) == builds
    for k, points in old.items():
        assert points == [v.co[:] for v in shapes.sections()[k].objects[0].data.vertices]
    try:
        shapes.convert([])
    except RuntimeError:
        pass
    else:
        raise AssertionError("Converted an empty selection")
    assert shapes._current()[1].settings.convChecked == original


def test_convert_before_idle():
    """Converting a new batch while the viewport is waiting for its idle rebuild needs fresh rows."""
    from unittest.mock import patch
    _, get = shapes._mods()
    root, project = shapes._current()
    live = get("blender.live")
    live.grids(root, project)

    def defer(context, current):
        live._lazy.add(current.name)
        return True

    with patch.object(live, "defer_walls", defer), shapes.batch():
        group = shapes.group("Before idle", loop_step=.01)
        ids = [shapes.curve(group, [(x, 0., 1.), (x, .05, 1.1), (x, .1, 1.2)]) for x in (.3, .31, .32)]
        walls = shapes.walls(ids, segs=4)
    assert root.name in live._lazy
    assert not set(walls).intersection(live.grids(root, project)[0])
    shapes.convert([group])
    ob = shapes.sections()["Before idle"].objects[0]
    assert ob.data.polygons and ob["hs_roots"] == 8, (len(ob.data.polygons), ob["hs_roots"])
    assert root.name not in live._lazy


def test_shared_trunk():
    from types import SimpleNamespace
    _, get = shapes._mods()
    model, edit, walls = (get("core." + name) for name in ("model", "edit", "walls"))
    p = model.Project()
    a, b, c, d, e, f = [SimpleNamespace(id=i) for i in range(6)]
    curves = []
    for anchors in ([a, b, c], [b, c, d, e], [a, f, e], [d, e, f]):
        item = edit.makeCurve(p, None)
        item.anchors = list(anchors)
        curves.append(item)
    assert walls.trunkMates(p, curves[0]) == [curves[0], curves[1], curves[3]]


def test_reference_view():
    """Hair Studio (1.2.139): Look Through aims the studio's reference view at a reference camera of its own (a local
    camera) and leaves the main view, its camera and the scene's camera alone, from the reference view's header
    and from the sidebar (reference_view=True). Its header offers Front, 45, Side and Back of the views loaded."""
    import ref_views
    import studio
    ref_views.register()
    studio.register()
    try:
        scene = bpy.context.scene
        scene_cam = scene.camera
        ws, appended = studio.open_studio(bpy.context)
        assert appended
        screen = studio.studio_screen(ws)
        main, ref = studio.split_views(screen)
        assert studio.split_views(screen)[1] == ref and main != ref
        assert ref_views.studio_buttons(scene) == []                # none loaded: the header offers Load instead
        coll = bpy.data.collections.new(ref_views.COLL)
        scene.collection.children.link(coll)
        cams = {}
        for a in (0, 45, -90, 180):
            cam = bpy.data.objects.new("Ref " + ref_views.NAMES[a], bpy.data.cameras.new("Ref " + ref_views.NAMES[a]))
            coll.objects.link(cam)
            cam[ref_views.ANGLE_KEY] = a
            ref_views.place(cam, Vector((0, 0, 1.5)), scene)
            cams[a] = cam
        labels = [(label, ob.name) for label, ob in ref_views.studio_buttons(scene)]
        assert labels == [("Front", "Ref Front"), ("45", "Ref Front 45"), ("Side", "Ref Right"), ("Back", "Ref Back")], labels
        main_sp = main.spaces.active
        # (a view without a camera of its own shows the scene's camera in .camera: Blender keeps it in step)
        before = (main_sp.use_local_camera, main_sp.region_3d.view_perspective, tuple(main_sp.region_3d.view_matrix.col[3]))

        def look(area, cam, **kw):
            region = next(r for r in area.regions if r.type == "WINDOW")
            with bpy.context.temp_override(workspace=ws, screen=screen, area=area, region=region,
                                           space_data=area.spaces.active):
                return bpy.ops.hair_shapes.ref_look(camera=cam.name, **kw)

        def main_untouched():
            now = (main_sp.use_local_camera, main_sp.region_3d.view_perspective, tuple(main_sp.region_3d.view_matrix.col[3]))
            assert now == before, (now, before)
            assert main_sp.camera in (None, scene_cam) and scene.camera == scene_cam

        assert look(ref, cams[45]) == {"FINISHED"}                   # a header button: in the reference view itself
        sp = ref.spaces.active
        assert sp.use_local_camera and sp.camera == cams[45] and sp.region_3d.view_perspective == "CAMERA"
        assert sp.overlay.show_overlays
        main_untouched()
        assert look(main, cams[180], reference_view=True) == {"FINISHED"}   # the sidebar's button, from the main view
        assert sp.camera == cams[180]
        main_untouched()
        assert look(main, cams[0]) == {"FINISHED"}                   # as before 1.2.139: this view looks through it
        assert main_sp.camera == cams[0] and main_sp.use_local_camera and scene.camera == scene_cam
        assert sp.camera == cams[180]
    finally:
        studio.unregister()
        ref_views.unregister()


if __name__ == "__main__":
    test_fit()
    test_trace()
    test_through()
    test_smooth_depth()
    test_view_clearance()
    test_open_rim()
    test_past_cap_edge()
    test_narrow_roots()
    test_subset_conversion()
    test_convert_before_idle()
    test_shared_trunk()
    test_reference_view()
    print("Reference checks passed")
