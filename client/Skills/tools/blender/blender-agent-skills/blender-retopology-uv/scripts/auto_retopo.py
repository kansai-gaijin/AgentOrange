"""Make a low-poly retopo copy of a dense mesh (sculpt/scan/AI-generated) at a triangle budget.

Methods: quadriflow (clean quads; needs manifold input - auto voxel-remesh first),
decimate (fast, keeps UVs/shape; triangles), planar (hard-surface: dissolve flat areas).
The result is shrinkwrapped back onto the source and named <source>_low.
Usage:
  blender -b f.blend -P auto_retopo.py -- --objects Sculpt [--method quadriflow|decimate|planar]
      [--tris 10000] [--voxel 0] [--symmetry] [--save out.blend]
  MCP: import auto_retopo; print(auto_retopo.run(objects=["Sculpt"], tris=8000))
--tris is the triangle budget (quadriflow targets tris/2 quads).
"""
import math
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402


def _ctx(ob):
    return bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob],
                                     selected_editable_objects=[ob])


def _apply_all(ob):
    for name in [m.name for m in ob.modifiers]:  # names: applied modifiers are freed
        with _ctx(ob):
            bpy.ops.object.modifier_apply(modifier=name)


def _quadriflow_check(me):
    """Blender's own test before QuadriFlow (object_remesh.cc). It refuses a mesh with any edge used by more than two faces,
    any face flipped against its neighbour, any wire edge, or any edge shorter than 1e-4 in every axis. Returns those counts
    (all zero = QuadriFlow will run)."""
    import numpy as np
    ev = np.empty(len(me.edges) * 2, "i")
    me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(-1, 2)
    co = np.empty(len(me.vertices) * 3, "f")
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    cv = np.empty(len(me.loops), "i")
    me.loops.foreach_get("vertex_index", cv)
    ce = np.empty(len(me.loops), "i")
    me.loops.foreach_get("edge_index", ce)
    nf = np.bincount(ce, minlength=len(ev))
    order = np.argsort(ce, kind="stable")
    e_s, v_s = ce[order], cv[order]
    pair = (e_s[1:] == e_s[:-1]) & (nf[e_s[1:]] == 2)
    flips = int((pair & (v_s[1:] == v_s[:-1])).sum())
    short = int((np.abs(co[ev[:, 0]] - co[ev[:, 1]]) <= 1e-4).all(1).sum())
    return {"over_two_faces": int((nf > 2).sum()), "flipped": flips, "wire": int((nf == 0).sum()), "too_short": short}


def _prep_for_quadriflow(ob):
    """The voxel remesher's output is closed and manifold but keeps a few edges shorter than 1e-4 (QuadriFlow refuses even
    one). Two light smoothing passes spread most of them; what is left is collapsed, and the loose edges that leaves are
    dropped. Merging by distance instead breaks the surface (edges with three faces, flips)."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for _ in range(2):
        bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bmesh.ops.dissolve_degenerate(bm, dist=1.5e-4, edges=list(bm.edges))
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context="EDGES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_edges], context="VERTS")
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def run(objects=None, method="quadriflow", tris=10000, voxel=0.0, symmetry=False, **_):
    bx.object_mode()
    out = {}
    for src in bx.objects(objects):
        low = src.copy()
        low.data = src.data.copy()
        low.name = low.data.name = f"{src.name}_low"
        for c in src.users_collection:
            c.objects.link(low)
        _apply_all(low)
        before = len(low.data.polygons)
        tris_before = bx.mesh_tris(low, evaluated=False)
        faces = max(tris // 2, 4)
        if method == "quadriflow":
            # Quadriflow needs a closed manifold: voxel remesh first (size from target density; also
            # keeps dense sculpts fast). Some meshes make 5.3 reject the voxel output, so retry on the
            # untouched source mesh before giving up.
            qf = dict(mode="FACES", target_faces=faces, use_mesh_symmetry=symmetry,
                      use_preserve_sharp=True, seed=0)
            orig = low.data.copy()
            area = sum(p.area for p in low.data.polygons) * max(low.scale) ** 2
            low.data.remesh_voxel_size = voxel or max(math.sqrt(area / max(faces * 4, 1)), 1e-4)
            with _ctx(low):
                bpy.ops.object.voxel_remesh()
            _prep_for_quadriflow(low)
            why = _quadriflow_check(low.data)
            with _ctx(low):
                res = bpy.ops.object.quadriflow_remesh(**qf)
            if res != {"FINISHED"}:
                remeshed, low.data = low.data, orig
                orig.name = remeshed.name
                bpy.data.meshes.remove(remeshed)
                with _ctx(low):
                    res = bpy.ops.object.quadriflow_remesh(**qf)
            else:
                bpy.data.meshes.remove(orig)
            if res != {"FINISHED"}:
                raise RuntimeError(f"quadriflow refused the voxel remesh {why} and the source "
                                   f"{_quadriflow_check(low.data)} (Blender's manifold test); try --voxel larger")
        elif method == "decimate":
            d = low.modifiers.new("Decimate", "DECIMATE")
            d.decimate_type = "COLLAPSE"
            d.ratio = min(1.0, tris / max(tris_before, 1))
            d.use_symmetry = symmetry
            d.use_collapse_triangulate = False
            _apply_all(low)
        elif method == "planar":
            d = low.modifiers.new("Decimate", "DECIMATE")
            d.decimate_type = "DISSOLVE"
            d.angle_limit = math.radians(5)
            d.delimit = {"SEAM", "SHARP", "MATERIAL", "UV"}
            _apply_all(low)
        if method != "planar":
            sw = low.modifiers.new("Shrinkwrap", "SHRINKWRAP")
            sw.target, sw.wrap_method, sw.wrap_mode = src, "PROJECT", "ON_SURFACE"
            sw.use_negative_direction = sw.use_positive_direction = True
            # without a limit a vertex whose normal misses the near surface jumps to a far one: needle spikes on thin
            # parts (cords, straps, fingers). The low is already within about a voxel of the source.
            vox = getattr(low.data, "remesh_voxel_size", 0.0) if method == "quadriflow" else 0.0
            sw.project_limit = 4 * vox if vox > 0 else 0.02 * src.dimensions.length
            _apply_all(low)
        src.hide_set(True)
        src.hide_render = True
        out[src.name] = {"low": low.name, "faces_before": before, "faces_after": len(low.data.polygons),
                         "tris_after": bx.mesh_tris(low, evaluated=False),
                         "uvs_kept": bool(low.data.uv_layers) and method != "quadriflow"}
    return {"ok": True, "method": method, "objects": out,
            "next": "check edge flow (look wireframe), unwrap (uv_pack.py), bake (blender-texture-baking)"}


if __name__ == "__main__":
    p = bx.add_common(bx.parser(__doc__))
    p.add_argument("--method", default="quadriflow", choices=["quadriflow", "decimate", "planar"])
    p.add_argument("--tris", type=int, default=10000)
    p.add_argument("--voxel", type=float, default=0.0)
    p.add_argument("--symmetry", action="store_true")
    bx.cli(run, p)
